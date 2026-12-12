#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the complete 9B47 UTP carrier, local completion and pmgr stage bundle and optionally reproduce receipts.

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


def transport_contracts():
    """Compare separate finite fixtures; do not imply continuous execution."""
    drain = read(HERE/'notification-drain/replay-results.json')['cases'][0]
    carrier = read(HERE/'notification-carrier/replay-results.json')['cases'][0]
    completions = read(HERE/'notification-completion-source/replay-results.json')['cases']
    boundaries = [call for call in drain['carrier_timer_delivery']['calls']
                  if call['operation'] == 'carrier_submission_boundary']
    require(len(boundaries) == 1, 'One selected drain handoff')
    boundary = boundaries[0]
    inputs = carrier['inputs']
    require(boundary['entry'] == carrier['send']['entry'] == '0x4d2f0',
            'Adjacent carrier interface')
    require(boundary['frame'] == inputs['frame'] and
            boundary['descriptor'] == inputs['descriptor'] and
            boundary['connection_handle'] == inputs['composite_handle'],
            'Drain output matches explicit carrier input')
    frame = bytes.fromhex(boundary['frame'])
    require(len(frame) == boundary['length'] == 20 and frame[:4] == bytes([3, 0, 6, 5]),
            'Selected complete channel6 selector5 frame')
    record = carrier['send']['transmit_record']
    require(record['original_length'] == 20 and record['vector_length'] == 24 and
            record['service'] == inputs['service'] == 16 and
            record['lower_channel'] == inputs['lower_channel'] == 64,
            'Carrier service and lengths')
    require(record['logical_bytes'] == '04001000'+frame.hex() and
            record['segments'][1]['bytes'] == frame.hex() and
            record['segments'][1]['kind'] == 2,
            'Outer envelope references unchanged frame')
    require(carrier['send']['terminal_pc'] == '0x668c0' and
            carrier['send']['returned'] is None,
            'No lower L2CAP result supplied')
    for case in completions:
        event = case['inputs']
        require(event['service'] == inputs['service'] and
                event['cid'] == inputs['lower_channel'] and
                event['composite_handle'] == inputs['composite_handle'] and
                event['frame_length'] == len(frame) and
                case['after']['frame'] == frame.hex(),
                'Compatible completion service/frame input')
        require(event['transmission_lifecycle_replayed'] is False,
                'Separate completion event, not continuous transmission')
    return {'drain_carrier_input_match': True, 'outer_vector_bytes': 24,
            'compatible_completion_cases': len(completions),
            'continuous_transmission_replayed': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', type=Path)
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
    dependencies = {}
    for row in manifest['dependencies']:
        require(row['path'] not in dependencies, 'Unique dependency path')
        dependencies[row['path']] = row['sha256']
        path = (HERE.parent/row['path']).resolve()
        require(path.is_relative_to(HERE.parent), 'Dependency stays within evidence tree')
        require(hashlib.sha256(path.read_bytes()).hexdigest() == row['sha256'], row['path'])
    fixture_counts = {}
    declared_dependencies = {}
    for part in manifest['packages']:
        replay = read(HERE/part['name']/'replay-results.json')
        source = read(HERE/part['name']/'verification.json')
        spec = read(HERE/part['name']/'proof-spec.json')
        for document in (spec, replay):
            rows = document.get('dependencies', [])
            rows += [{'path': path, 'sha256': sha}
                     for path, sha in document.get('baseline_files', {}).items()]
            for row in rows:
                prior = declared_dependencies.setdefault(row['path'], row['sha256'])
                require(prior == row['sha256'], 'Consistent package dependency pin')
        require(len(spec['regions']) == source['bounded_regions'] == part['regions'],
                part['name']+' bounded region count')
        selected_bytes = sum(int(r['end_exclusive'], 0)-int(r['start'], 0) for r in spec['regions'])
        require(selected_bytes == source['bounded_region_bytes'] == part['bytes'],
                part['name']+' bounded byte count')
        require(replay['result'].lower() == source['result'].lower() == 'pass', part['name']+' recorded success')
        require(replay[part['count_key']] == len(replay[part['cases_key']]) == part['fixtures'],
                part['name']+' recorded fixture count')
        fixture_counts[part['name']] = part['fixtures']
        if 'proof_sha256' in source:
            require(hashlib.sha256((HERE/part['name']/'bounded-proof.txt').read_bytes()).hexdigest()
                    == source['proof_sha256'], part['name']+' rendered proof')
    require(declared_dependencies == dependencies, 'Exact union of package dependency pins')
    contracts = transport_contracts()
    jobs = []
    variables = {}
    if a.rkof:
        firmware = a.rkof.resolve()
        data = firmware.read_bytes()
        require(len(data) == SIZE and hashlib.sha256(data).hexdigest() == SHA, 'Private RKOF identity')
        variables['{rkof}'] = str(firmware)
        jobs += [job for job in manifest['reproduction'] if job['kind'] == 'source' or (a.replay and job['kind'] == 'replay')]
    with tempfile.TemporaryDirectory(prefix='airpods-utp-carrier-completion-') as temporary:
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
                      'dependencies_verified': len(dependencies),
                      'transport_contracts': contracts,
                      'reproduced': reproduced}, indent=2))


if __name__ == '__main__':
    main()
