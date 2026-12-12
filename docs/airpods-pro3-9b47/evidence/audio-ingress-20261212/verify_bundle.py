#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify 9B47 ingress/recovery evidence and optionally reproduce private-source runs.

No network/device I/O. Outputs are temporary; committed receipts are compared,
not overwritten. Prior lifecycle replay dependencies remain hash-pinned.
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
LIFECYCLE = HERE.parent / 'audio-lifecycle-20261211'
PINS = {
    'rkof': (2546848, '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'),
    'acib': (1066208, 'c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047'),
}


def require(value, label):
    if not value:
        raise AssertionError(label)


def read(name):
    return json.loads((HERE / name).read_text())


def canonical(value):
    if isinstance(value, dict):
        return {k: canonical(v) for k, v in value.items() if k not in ('unicorn', 'unicorn_version')}
    if isinstance(value, list):
        return [canonical(v) for v in value]
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', type=Path)
    p.add_argument('--acib', type=Path)
    p.add_argument('--replay', action='store_true')
    a = p.parse_args()
    if bool(a.rkof) != bool(a.acib) or (a.replay and not a.rkof):
        p.error('Private-source verification/replay requires both --rkof and --acib')
    manifest = read('manifest.json')
    require(manifest['images'] == {n: {'bytes': v[0], 'sha256': v[1]} for n, v in PINS.items()}, 'Input identities')
    expected = set()
    for row in manifest['files']:
        path = (HERE / row['path']).resolve()
        require(path.is_relative_to(HERE), 'Manifest path within bundle')
        require(row['path'] not in expected, 'Unique manifest path')
        expected.add(row['path'])
        b = path.read_bytes()
        require(len(b) == row['bytes'] and hashlib.sha256(b).hexdigest() == row['sha256'], row['path'])
    actual = {str(f.relative_to(HERE)) for f in HERE.rglob('*')
              if f.is_file() and f.name != 'manifest.json' and '__pycache__' not in f.parts}
    require(actual == expected, 'Exact manifest file set')

    parts = ['avdtp-ingress', 'workloop-queue', 'clock-subscribers', 'receive-buffer-controller']
    recorded = {part: read(part + '/replay-results.json') for part in parts}
    counts = {}
    for part, count, count_key, cases_key in [
        ('avdtp-ingress', 76, 'case_count', 'cases'),
        ('workloop-queue', 10, 'fixtures', 'cases'),
        ('clock-subscribers', 5, 'case_count', 'cases'),
        ('receive-buffer-controller', 25, 'fixture_count', 'fixtures'),
    ]:
        receipt = recorded[part]
        require(receipt['result'].lower() == 'pass', part + ' recorded success')
        require(receipt[count_key] == len(receipt[cases_key]) == count, part + ' fixture count')
        counts[part] = count
    checks = {part: read(part + '/verification.json') for part in parts}
    require(all(v['result'].lower() == 'pass' for v in checks.values()), 'Recorded source checks')
    regions = {
        'avdtp-ingress': checks['avdtp-ingress']['code_regions'] + checks['avdtp-ingress']['data_regions'],
        'workloop-queue': checks['workloop-queue']['bounded_regions'],
        'clock-subscribers': checks['clock-subscribers']['code_regions'] + checks['clock-subscribers']['data_regions'],
        'receive-buffer-controller': checks['receive-buffer-controller']['bounded_regions'],
    }
    require(list(regions.values()) == [205, 44, 109, 42], 'Bounded source counts')
    require(hashlib.sha256((HERE / 'workloop-queue/bounded-proof.txt').read_bytes()).hexdigest()
            == checks['workloop-queue']['proof_sha256'], 'Workloop rendered proof receipt')
    require(hashlib.sha256((LIFECYCLE / 'pll/replay_scheduler.py').read_bytes()).hexdigest()
            == recorded['workloop-queue']['baseline_sha256'], 'Workloop baseline')
    for name, pin in recorded['clock-subscribers']['baseline_scripts'].items():
        require(hashlib.sha256((LIFECYCLE / 'tracker' / name).read_bytes()).hexdigest() == pin,
                'Subscriber baseline ' + name)
    jobs = []
    if a.rkof:
        sources = {}
        for name, pin in PINS.items():
            path = getattr(a, name).resolve()
            b = path.read_bytes()
            require((len(b), hashlib.sha256(b).hexdigest()) == pin, 'Private ' + name + ' identity')
            sources[name] = str(path)
        rargs = ['--rkof', sources['rkof']]
        cargs = rargs + ['--acib', sources['acib']]
        jobs += [
            ('avdtp-ingress/verify_avdtp_ingress.py', rargs, 'avdtp-ingress/verification.json', '--out'),
            ('workloop-queue/verify_source.py', rargs, 'workloop-queue/verification.json', '--out'),
            ('clock-subscribers/verify_source.py', rargs + ['--lifecycle-dir', str(LIFECYCLE / 'tracker')], 'clock-subscribers/verification.json', '--out'),
            ('receive-buffer-controller/verify_source.py', cargs, 'receive-buffer-controller/verification.json', '--out'),
        ]
        if a.replay:
            jobs += [
                ('avdtp-ingress/replay_avdtp_ingress.py', [sources['rkof']], 'avdtp-ingress/replay-results.json', '--output'),
                ('workloop-queue/replay_workloop.py', rargs, 'workloop-queue/replay-results.json', '--out'),
                ('clock-subscribers/replay_clock_subscribers.py', rargs, 'clock-subscribers/replay-results.json', '--out'),
                ('receive-buffer-controller/replay_receive_buffer_controller.py', cargs, 'receive-buffer-controller/replay-results.json', '--out'),
            ]
    with tempfile.TemporaryDirectory(prefix='airpods-ingress-') as temporary:
        def reproduce(job):
            script, arguments, receipt, output_arg = job
            output = Path(temporary) / receipt.replace('/', '-')
            completed = subprocess.run(
                [sys.executable, str(HERE / script), *arguments, output_arg, str(output)],
                capture_output=True, text=True, timeout=60,
                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'},
            )
            require(completed.returncode == 0, script + ': ' + completed.stderr[-3000:] + completed.stdout[-1000:])
            require(canonical(json.loads(output.read_text())) == canonical(read(receipt)), 'Receipt reproduced: ' + script)
            return script
        with ThreadPoolExecutor(max_workers=4) as executor:
            reproduced = list(executor.map(reproduce, jobs))
    print(json.dumps({'result': 'PASS', 'files_verified': len(expected),
                      'bounded_regions': sum(regions.values()), 'fixture_counts': counts,
                      'total_fixtures': sum(counts.values()), 'reproduced': reproduced}, indent=2))


if __name__ == '__main__':
    main()
