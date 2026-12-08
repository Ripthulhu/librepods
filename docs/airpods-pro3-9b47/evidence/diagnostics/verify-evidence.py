#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check this evidence bundle and optionally the supplied firmware images.

No device connection or network access. The original firmware is read-only;
optional generated verification receipts go to --out.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run(relative_script, arguments):
    result = subprocess.run(
        [sys.executable, '-B', str(HERE / relative_script), *map(str, arguments)],
        cwd=HERE, text=True, capture_output=True, check=True,
    )
    return json.loads(result.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rtpf', type=Path)
    parser.add_argument('--rkof', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.rkof and not args.rtpf:
        parser.error('--rkof also requires --rtpf')
    if args.rtpf and not args.out:
        parser.error('firmware verification requires an --out directory')

    manifest = json.loads((HERE / 'MANIFEST.json').read_text())
    seen = set()
    for row in manifest['files']:
        path = (HERE / row['path']).resolve()
        assert path.is_relative_to(HERE), 'manifest path escapes evidence directory'
        assert row['path'] not in seen, 'duplicate manifest entry'
        seen.add(row['path'])
        data = path.read_bytes()
        assert len(data) == row['bytes'], row['path']
        assert hashlib.sha256(data).hexdigest() == row['sha256'], row['path']
    capture = run('verify-capture-receipts.py', [])
    assert capture['all_checks_passed'] is True
    results = {'manifest_files_verified': len(seen), 'capture_receipts': capture, 'firmware': {}}
    skipped = []
    if args.rtpf:
        rtpf = args.rtpf.resolve()
        output = args.out.resolve()
        output.mkdir(parents=True, exist_ok=True)
        commands = [
            ('mapping', 'firmware/data-mapping/verify_mapping.py', ['--rtpf', rtpf, '--out', output / 'mapping']),
            ('sampling', 'firmware/ied-sampling/verify_sampling_policy.py', ['--rtpf', rtpf, '--out', output / 'sampling']),
            ('hints', 'firmware/ied-hints/verify_ied_hints.py', ['--firmware', rtpf, '--out', output / 'hints']),
            ('state', 'firmware/ied-state/verify_state_events.py', ['--firmware', rtpf, '--capture-statistics', HERE / 'firmware/ied-state/capture-statistics-E018.json', '--out', output / 'state']),
            ('empty', 'firmware/empty-window/verify_empty_window.py', ['--firmware', rtpf, '--statistics', HERE / 'firmware/empty-window/capture-statistics-T018.json', '--out', output / 'empty']),
            ('inputs', 'firmware/ied-inputs/verify_ied_inputs_lifecycle.py', ['--rtpf', rtpf, '--out', output / 'inputs']),
            ('analytics', 'firmware/analytics-layout/verify_analytics_diagnostics.py', ['--rtpf', rtpf, '--out', output / 'analytics']),
        ]
        if args.rkof:
            rkof = args.rkof.resolve()
            commands += [
                ('route', 'firmware/ied-route/verify_ied_route.py', ['--rtpf', rtpf, '--rkof', rkof, '--out', output / 'route']),
                ('driver', 'firmware/driver/verify_driver.py', ['--rtpf', rtpf, '--rkof', rkof]),
            ]
        else:
            skipped += ['route: RKOF not supplied', 'driver: RKOF not supplied']
        for name, script, arguments in commands:
            results['firmware'][name] = run(script, arguments)
    else:
        skipped.append('all firmware checks: images not supplied')
    results['skipped'] = skipped
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification-summary.json').write_text(json.dumps(results, indent=2) + '\n')
    print(json.dumps({
        'manifest_files_verified': len(seen),
        'native_capture_receipts_passed': True,
        'firmware_checks_passed': list(results['firmware']),
        'skipped': skipped,
    }, indent=2))


if __name__ == '__main__':
    main()
