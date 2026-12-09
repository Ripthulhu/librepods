#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the transport evidence package and optionally its original sources.

Standard library only. Read-only inputs; no device/network access or firmware
execution. Without original inputs this checks package integrity only.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
GROUPS = ('dsp-route', 'host-route', 'controller-route', 'normal-subscription', 'capture')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_entries(root, rows):
    seen = set()
    for row in rows:
        relative = row.get('path', row.get('name'))
        require(isinstance(relative, str), 'missing manifest path')
        path = (root / relative).resolve()
        require(path.is_relative_to(root), 'manifest path escapes directory')
        require(relative not in seen, 'duplicate manifest entry: ' + relative)
        seen.add(relative)
        data = path.read_bytes()
        require(len(data) == row['bytes'], 'size mismatch: ' + relative)
        require(hashlib.sha256(data).hexdigest() == row['sha256'], 'hash mismatch: ' + relative)
    return seen


def main():
    if not __debug__:
        raise RuntimeError('Run without -O or PYTHONOPTIMIZE; source checks use assertions')
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('rkof', 'sbd1', 'acib', 'bluetoothd', 'capture', 'out'):
        parser.add_argument('--' + name, type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside the evidence package')
    if (args.sbd1 or args.acib) and not args.rkof:
        parser.error('--sbd1 and --acib require --rkof for their corresponding groups')
    manifest = json.loads((HERE / 'MANIFEST.json').read_text())
    top_files = check_entries(HERE, manifest['files'])
    actual = {p.relative_to(HERE).as_posix() for p in HERE.rglob('*') if p.is_file()}
    require(actual == top_files | {'MANIFEST.json'}, 'publication file set differs from manifest')
    nested_counts = {}
    for name in GROUPS:
        root = HERE / name
        nested = json.loads((root / 'MANIFEST.json').read_text())
        files = check_entries(root, nested.get('files', nested.get('payload_allowlist')))
        require({name + '/' + p for p in files} <= top_files, 'nested payload absent from top manifest')
        require({p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()} ==
                files | {'MANIFEST.json'}, 'nested file set mismatch: ' + name)
        nested_counts[name] = len(files)

    checks = [
        ('dsp-route', 'dsp-route/verify_dsp_route.py', ('rkof', 'sbd1'), 'verification.json', 'verified'),
        ('host-route', 'host-route/verify_host.py', ('bluetoothd',), 'verification.json', 'verified'),
        ('controller-route', 'controller-route/verify_controller_route.py', ('rkof', 'acib'), 'verification.json', 'all_passed'),
        ('normal-subscription', 'normal-subscription/verify_normal_subscription.py', ('rkof',), 'verification.json', 'all_passed'),
        ('capture-envelope', 'capture/verify_capture.py', ('capture',), None, 'all_passed'),
        ('capture-mtic', 'capture/verify_mtic.py', ('capture',), None, 'all_passed'),
    ]
    result = {'all_passed': True, 'manifest_files_verified': len(top_files),
              'nested_payloads_verified': nested_counts, 'source_checks': {}, 'skipped': [],
              'firmware_emulated_or_executed': False, 'device_requests_sent': 0}
    for name, script, inputs, receipt_name, success_key in checks:
        missing = [key for key in inputs if not getattr(args, key)]
        if missing:
            result['skipped'].append({'group': name, 'missing_inputs': missing})
            continue
        command = [sys.executable, '-B', str(HERE / script)]
        for key in inputs:
            command += ['--' + key, str(getattr(args, key).resolve())]
        if args.out:
            command += ['--out', str(args.out.resolve() / name)]
        run = subprocess.run(command, cwd=HERE, check=True, capture_output=True, text=True)
        checked = json.loads(run.stdout)
        require(checked.get(success_key) is True, 'source verifier failed: ' + name)
        if receipt_name:
            published = json.loads((HERE / Path(script).parent / receipt_name).read_text())
            require(checked == published, 'source result differs from published receipt: ' + name)
        result['source_checks'][name] = checked
    # Capture scripts print a compact summary; compare their full receipts when
    # --out is supplied. No native telemetry data is written by either script.
    if args.capture and args.out:
        for group, receipt in (('capture-envelope', 'capture-evidence.json'),
                               ('capture-mtic', 'mtic-evidence.json')):
            written = json.loads((args.out.resolve() / group / receipt).read_text())
            published = json.loads((HERE / 'capture' / receipt).read_text())
            require(written == published, 'capture receipt differs: ' + group)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification-summary.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
