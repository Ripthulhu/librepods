#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the audio evidence package and optionally the original firmware.

Standard library only. No device or network access. The original images are
read-only. Use an --out directory outside this evidence package for receipts.
Byte checks reproduce evidence identity; they do not prove whole-program
semantics, emulate firmware, or measure audio latency.
"""
import argparse
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys

HERE = Path(__file__).resolve().parent
GROUPS = ('receiver', 'diagnostics', 'microphone', 'controller')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_entries(root, rows):
    seen = set()
    for row in rows:
        relative = row['path']
        path = (root / relative).resolve()
        require(path.is_relative_to(root), 'manifest path escapes its directory')
        require(relative not in seen, 'duplicate manifest entry: ' + relative)
        seen.add(relative)
        data = path.read_bytes()
        require(len(data) == row['bytes'], 'size mismatch: ' + relative)
        require(hashlib.sha256(data).hexdigest() == row['sha256'],
                'hash mismatch: ' + relative)
    return seen


def run(relative_script, arguments):
    result = subprocess.run(
        [sys.executable, '-B', str(HERE / relative_script), *map(str, arguments)],
        cwd=HERE, check=True, capture_output=True, text=True,
    )
    return json.loads(result.stdout)


def main():
    if not __debug__:
        raise RuntimeError('Run without -O or PYTHONOPTIMIZE; child checks use assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', type=Path)
    parser.add_argument('--sbd1', type=Path)
    parser.add_argument('--acib', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.acib and not args.rkof:
        parser.error('--acib also requires --rkof for controller verification')
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside the evidence package')

    manifest = json.loads((HERE / 'MANIFEST.json').read_text())
    top_files = check_entries(HERE, manifest['files'])
    actual_files = {p.relative_to(HERE).as_posix() for p in HERE.rglob('*') if p.is_file()}
    require(actual_files == top_files | {'MANIFEST.json'},
            'evidence file set differs from the publication manifest')
    nested_counts = {}
    for name in GROUPS:
        root = HERE / name
        nested = json.loads((root / 'MANIFEST.json').read_text())
        rows = nested.get('files', nested.get('payload_allowlist'))
        require(isinstance(rows, list), 'missing nested allowlist: ' + name)
        files = check_entries(root, rows)
        require({name + '/' + p for p in files} <= top_files,
                'nested payload missing from publication manifest')
        nested_counts[name] = len(files)

    # This reproduces only the published arithmetic, without executing firmware.
    model = runpy.run_path(str(HERE / 'receiver/verify_clock_controller.py'))
    examples = model['arithmetic_examples']()
    require(examples == json.loads((HERE / 'receiver/arithmetic-examples.json').read_text()),
            'published source-derived arithmetic examples differ')

    commands = []
    skipped = []
    if args.rkof:
        rkof = args.rkof.resolve()
        commands += [
            ('receiver', 'receiver/verify_clock_controller.py', ['--rkof', rkof], 'all_passed'),
            ('microphone', 'microphone/verify_microphone.py', ['--rkof', rkof], 'verified'),
        ]
    else:
        skipped += ['receiver: RKOF not supplied', 'microphone: RKOF not supplied']
    if args.sbd1:
        commands.append(('diagnostics', 'diagnostics/verify_audio_diagnostics.py',
                         ['--sbd1', args.sbd1.resolve()], 'all_checks_passed'))
    else:
        skipped.append('diagnostics: SBD1 not supplied')
    if args.acib:
        commands.append(('controller', 'controller/verify_controller.py',
                         ['--rkof', args.rkof.resolve(), '--acib', args.acib.resolve()],
                         'all_passed'))
    else:
        skipped.append('controller: RKOF and ACIB are required')

    results = {'manifest_files_verified': len(top_files),
               'nested_payloads_verified': nested_counts,
               'source_derived_arithmetic_examples_passed': True,
               'firmware': {}, 'skipped': skipped,
               'firmware_emulated_or_executed': False, 'device_requests_sent': 0}
    for name, script, arguments, success_key in commands:
        if args.out:
            arguments += ['--out', args.out.resolve() / name]
        result = run(script, arguments)
        require(result.get(success_key) is True, name + ' did not report success')
        results['firmware'][name] = result
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification-summary.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps(results, indent=2))


if __name__ == '__main__':
    main()
