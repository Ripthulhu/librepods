#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the published audio-enablement evidence and supplied original sources.

Standard library only. Inputs are read-only; there is no device/network access
or app/firmware execution. Without original inputs this checks package integrity.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CHECKS = (
    ('app-audit', 'verify_app_audit.py', ('repo',), 'all_passed'),
    ('audio-trigger', 'verify_audio_trigger.py', ('rkof',), 'verified'),
    ('mtic-state', 'verify_mtic_state.py', ('rkof',), 'verified'),
    ('peer-gate', 'verify_peer_gate.py', ('rkof', 'repo'), 'all_passed'),
    ('solicitation', 'verify_solicitation.py', ('rkof',), 'all_passed'),
    ('capture', 'verify_enablement_capture.py', ('capture',), 'all_passed'),
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_entries(root, rows):
    require(isinstance(rows, list), 'missing manifest file list')
    seen = set()
    for row in rows:
        relative = row.get('path', row.get('file', row.get('name')))
        require(isinstance(relative, str), 'missing manifest path')
        require(not Path(relative).is_absolute(), 'absolute manifest path')
        path = (root / relative).resolve()
        require(path.is_relative_to(root), 'manifest path escapes directory')
        require(relative not in seen, 'duplicate manifest entry: ' + relative)
        seen.add(relative)
        data = path.read_bytes()
        require(len(data) == row['bytes'], 'size mismatch: ' + relative)
        require(hashlib.sha256(data).hexdigest() == row['sha256'],
                'hash mismatch: ' + relative)
    return seen


def file_set(root):
    return {path.relative_to(root).as_posix()
            for path in root.rglob('*') if path.is_file()}


def main():
    if not __debug__:
        raise RuntimeError('Run without -O or PYTHONOPTIMIZE')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('rkof', 'repo', 'capture', 'out'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside the evidence package')

    manifest = json.loads((HERE / 'MANIFEST.json').read_text())
    published = check_entries(HERE, manifest['files'])
    require(file_set(HERE) == published | {'MANIFEST.json'},
            'publication file set differs from manifest')
    nested_counts = {}
    for group, _, _, _ in CHECKS:
        root = HERE / group
        nested = json.loads((root / 'MANIFEST.json').read_text())
        payload = check_entries(root, nested.get('files', nested.get('payload_allowlist')))
        require({group + '/' + name for name in payload} <= published,
                'nested payload absent from top manifest: ' + group)
        require(file_set(root) == payload | {'MANIFEST.json'},
                'nested publication file set differs: ' + group)
        nested_counts[group] = len(payload)

    result = {
        'all_passed': True,
        'manifest_files_verified': len(published),
        'nested_payloads_verified': nested_counts,
        'source_checks': {},
        'skipped': [],
        'app_or_firmware_emulated_or_executed': False,
        'device_requests_sent': 0,
    }
    for group, script, inputs, success_key in CHECKS:
        missing = [key for key in inputs if not getattr(args, key)]
        if missing:
            result['skipped'].append({'group': group, 'missing_inputs': missing})
            continue
        command = [sys.executable, '-B', str(HERE / group / script)]
        for key in inputs:
            command += ['--' + key, str(getattr(args, key).resolve())]
        if args.out:
            command += ['--out', str(args.out.resolve() / group)]
        run = subprocess.run(command, cwd=HERE, check=True,
                             capture_output=True, text=True)
        checked = json.loads(run.stdout)
        require(checked.get(success_key) is True, 'source verifier failed: ' + group)
        recorded = json.loads((HERE / group / 'verification.json').read_text())
        require(checked == recorded, 'source result differs from published receipt: ' + group)
        result['source_checks'][group] = checked
    result['all_source_checks_run'] = not result['skipped']
    result['validation_scope'] = ('package_integrity_and_supplied_source_checks'
                                  if result['source_checks'] else 'package_integrity_only')
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification-summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
