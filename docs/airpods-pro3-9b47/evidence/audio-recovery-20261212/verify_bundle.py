#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check 9B47 recovery evidence; optionally reproduce against private RKOF.

No network or device I/O. Reproduction writes only temporary output and compares
it with the committed receipts. The preceding lifecycle scripts are hash-pinned
dependencies, not copied into this bundle.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
LIFECYCLE = HERE.parent / 'audio-lifecycle-20261211'


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def read(relative):
    return json.loads((HERE / relative).read_text())


def canonical(value):
    if isinstance(value, dict):
        return {k: canonical(v) for k, v in value.items() if k != 'unicorn_version'}
    if isinstance(value, list):
        return [canonical(v) for v in value]
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', type=Path)
    parser.add_argument('--replay', action='store_true')
    args = parser.parse_args()
    if args.replay and not args.rkof:
        parser.error('--replay requires --rkof')
    manifest = read('manifest.json')
    require(manifest['image'] == {'name': 'rkof.bin', 'bytes': SIZE, 'sha256': SHA},
            'Input identity')
    expected = set()
    for row in manifest['files']:
        path = (HERE / row['path']).resolve()
        require(path.is_relative_to(HERE), 'Manifest path remains within bundle')
        require(row['path'] not in expected, 'Unique manifest path')
        expected.add(row['path'])
        data = path.read_bytes()
        require(len(data) == row['bytes'] and hashlib.sha256(data).hexdigest() == row['sha256'],
                row['path'])
    actual = {str(p.relative_to(HERE)) for p in HERE.rglob('*')
              if p.is_file() and p.name != 'manifest.json' and '__pycache__' not in p.parts}
    require(actual == expected, 'Manifest covers exact bundle file set')
    counts = {}
    for part, count, status_key, status in [
        ('callbacks', 4, 'all_passed', True),
        ('late-events', 10, 'all_passed', True),
        ('target-update', 171, 'result', 'pass'),
    ]:
        receipt = read(part + '/replay-results.json')
        require(receipt[status_key] == status, part + ' recorded success')
        require(receipt['case_count'] == len(receipt['cases']) == count, part + ' fixture count')
        counts[part] = count
    require(read('target-update/replay-results.json')['state_engine_cases'] == 157,
            'Target state-engine fixture count')
    for name, pin in read('callbacks/proof-spec.json')['baseline_scripts'].items():
        require(hashlib.sha256((LIFECYCLE / 'tracker' / name).read_bytes()).hexdigest() == pin,
                'Callback dependency: ' + name)
    require(hashlib.sha256((LIFECYCLE / 'pll' / 'replay_scheduler.py').read_bytes()).hexdigest()
            == read('late-events/replay-results.json')['baseline_sha256'],
            'Late-event scheduler dependency')
    source_checks = [read('callbacks/verification.json'), read('late-events/verification.json'),
                     read('target-update/verification.json')]
    require([x['result'].lower() for x in source_checks] == ['pass'] * 3, 'Recorded source checks')
    require(source_checks[2]['handled_states'] == read('target-update/replay-results.json')['handled_states'],
            'Source-derived and replayed target-handler state sets agree')
    regions = (source_checks[0]['code_regions'] + source_checks[0]['data_regions']
               + source_checks[1]['bounded_regions']
               + source_checks[2]['code_regions_verified'] + source_checks[2]['data_regions_verified'])
    require(regions == 139, 'Declared bounded-region count')
    jobs = []
    if args.rkof:
        source = str(args.rkof.resolve())
        data = args.rkof.read_bytes()
        require(len(data) == SIZE and hashlib.sha256(data).hexdigest() == SHA, 'Private RKOF identity')
        jobs += [
            ('callbacks/verify_source.py', ['--rkof', source, '--lifecycle-dir', str(LIFECYCLE / 'tracker')], 'callbacks/verification.json'),
            ('late-events/verify_source.py', ['--rkof', source], 'late-events/verification.json'),
            ('target-update/verify_target_update.py', ['--rkof', source], 'target-update/verification.json'),
        ]
    if args.replay:
        jobs += [
            ('callbacks/replay_recovery_callbacks.py', ['--rkof', source], 'callbacks/replay-results.json'),
            ('late-events/replay_late_events.py', ['--rkof', source], 'late-events/replay-results.json'),
            ('target-update/replay_target_update.py', ['--rkof', source], 'target-update/replay-results.json'),
        ]
    with tempfile.TemporaryDirectory(prefix='airpods-recovery-') as temporary:
        def reproduce(job):
            script, arguments, receipt = job
            output = Path(temporary) / receipt.replace('/', '-')
            completed = subprocess.run(
                [sys.executable, str(HERE / script), *arguments, '--out', str(output)],
                capture_output=True, text=True, timeout=60,
                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'},
            )
            require(completed.returncode == 0,
                    script + ': ' + completed.stderr[-3000:] + completed.stdout[-1000:])
            require(canonical(json.loads(output.read_text())) == canonical(read(receipt)),
                    'Receipt reproduced: ' + script)
            return script
        with ThreadPoolExecutor(max_workers=3) as executor:
            reproduced = list(executor.map(reproduce, jobs))
    print(json.dumps({'result': 'PASS', 'files_verified': len(expected),
                      'bounded_regions': regions, 'fixture_counts': counts,
                      'total_fixtures': sum(counts.values()), 'reproduced': reproduced}, indent=2))


if __name__ == '__main__':
    main()
