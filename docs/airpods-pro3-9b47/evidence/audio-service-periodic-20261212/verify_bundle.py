#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the complete 9B47 LRS service, periodic-update and Android contract bundle and optionally reproduce receipts.

No network/device I/O. Private-source output is temporary; committed receipts
are compared rather than overwritten. Prior script dependencies are hash-pinned.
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
SIZE = 2546848
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(value, label):
    if not value:
        raise AssertionError(label)


def read(path):
    return json.loads(path.read_text())


def canonical(value):
    if isinstance(value, dict):
        return {k: canonical(v) for k, v in value.items()
                if k not in ('unicorn', 'unicorn_version')}
    if isinstance(value, list):
        return [canonical(v) for v in value]
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', type=Path)
    p.add_argument('--repo', type=Path, help='Local Git repository containing the pinned Android source commit')
    p.add_argument('--replay', action='store_true')
    a = p.parse_args()
    if a.replay and not a.rkof:
        p.error('--replay requires --rkof')
    manifest = read(HERE/'manifest.json')
    require(manifest['image'] == {'name': 'rkof.bin', 'bytes': SIZE, 'sha256': SHA}, 'Input identity')
    expected = set()
    for row in manifest['files']:
        path = (HERE/row['path']).resolve()
        require(path.is_relative_to(HERE), 'File stays within bundle')
        require(row['path'] not in expected, 'Unique manifest path')
        expected.add(row['path'])
        data = path.read_bytes()
        require(len(data) == row['bytes'] and hashlib.sha256(data).hexdigest() == row['sha256'], row['path'])
    actual = {str(f.relative_to(HERE)) for f in HERE.rglob('*')
              if f.is_file() and f.name != 'manifest.json' and '__pycache__' not in f.parts}
    require(actual == expected, 'Exact manifest file set')
    for row in manifest['dependencies']:
        path = (HERE.parent/row['path']).resolve()
        require(path.is_relative_to(HERE.parent), 'Dependency stays within evidence tree')
        require(hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256'], row['path'])
    fixture_counts = {}
    for part in manifest['packages']:
        replay = read(HERE/part['name']/'replay-results.json')
        source = read(HERE/part['name']/'verification.json')
        require(replay['result'].lower() == source['result'].lower() == 'pass', part['name']+' recorded success')
        require(replay[part['count_key']] == len(replay[part['cases_key']]) == part['fixtures'],
                part['name']+' recorded fixture count')
        fixture_counts[part['name']] = part['fixtures']
        if 'proof_sha256' in source:
            require(hashlib.sha256((HERE/part['name']/'bounded-proof.txt').read_bytes()).hexdigest()
                    == source['proof_sha256'], part['name']+' rendered proof')
    source_audits = {}
    for audit in manifest.get('source_audits', []):
        receipt = read(HERE/audit['name']/'verification.json')
        require(receipt['result'] == 'PASS', audit['name']+' recorded success')
        for key in ('commit', 'source_files', 'excerpts', 'selected_lines', 'selected_bytes'):
            require(receipt[key] == audit[key], audit['name']+' '+key)
        require(receipt['executed_firmware_fixtures'] == 0 and receipt['app_runtime_tests'] == 0,
                audit['name']+' static-only scope')
        source_audits[audit['name']] = {k:audit[k] for k in ('source_files', 'excerpts', 'selected_lines', 'selected_bytes')}
    jobs = []
    variables = {}
    if a.rkof:
        firmware = a.rkof.resolve()
        data = firmware.read_bytes()
        require(len(data) == SIZE and hashlib.sha256(data).hexdigest() == SHA, 'Private RKOF identity')
        variables['{rkof}'] = str(firmware)
        jobs += [job for job in manifest['reproduction'] if job['kind'] == 'source' or (a.replay and job['kind'] == 'replay')]
    if a.repo:
        variables['{repo}'] = str(a.repo.resolve())
        jobs += [job for job in manifest['reproduction'] if job['kind'] == 'repository']
    with tempfile.TemporaryDirectory(prefix='airpods-service-periodic-') as temporary:
        def reproduce(job):
            script = (HERE/job['script']).resolve()
            require(script.is_relative_to(HERE) and script.suffix == '.py', 'Bounded script path')
            output = Path(temporary)/job['receipt'].replace('/', '-')
            args = [variables.get(value, value) for value in job['arguments']]
            require(not any(value.startswith('{') for value in args), 'All reproduction variables supplied')
            completed = subprocess.run(
                [sys.executable, str(script), *args, job['output_argument'], str(output)],
                capture_output=True, text=True, timeout=60,
                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'},
            )
            require(completed.returncode == 0,
                    job['script']+': '+completed.stderr[-3000:]+completed.stdout[-1000:])
            require(canonical(read(output)) == canonical(read(HERE/job['receipt'])),
                    'Reproduced receipt '+job['script'])
            return job['script']
        with ThreadPoolExecutor(max_workers=4) as executor:
            reproduced = list(executor.map(reproduce, jobs))
    print(json.dumps({'result': 'PASS', 'files_verified': len(expected),
                      'bounded_regions': sum(p['regions'] for p in manifest['packages']),
                      'bounded_bytes': sum(p['bytes'] for p in manifest['packages']),
                      'fixture_counts': fixture_counts,
                      'total_fixtures': sum(fixture_counts.values()),
                      'source_audits': source_audits,
                      'reproduced': reproduced}, indent=2))


if __name__ == '__main__':
    main()
