#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify published lifecycle evidence and optionally replay private firmware.

No network or device I/O. Source/replay results are written to a temporary
folder, compared with committed receipts, and removed on completion.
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
PINS = {
    'rkof.bin': '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd',
    'sbd1.bin': 'c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf',
}


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def read(relative):
    return json.loads((HERE / relative).read_text())


def canonical(value):
    if isinstance(value, dict):
        return {k: canonical(v) for k, v in value.items() if k not in ('unicorn', 'unicorn_version')}
    if isinstance(value, list):
        return [canonical(v) for v in value]
    return value


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', type=Path)
    p.add_argument('--sbd1', type=Path)
    p.add_argument('--replay', action='store_true')
    a = p.parse_args()
    if a.replay and not (a.rkof and a.sbd1):
        p.error('--replay requires both --rkof and --sbd1')
    manifest = read('manifest.json')
    require(manifest['firmware_sha256'] == PINS, 'manifest input identity')
    for r in manifest['files']:
        path = (HERE / r['path']).resolve()
        require(path.is_relative_to(HERE), 'relative manifest path')
        b = path.read_bytes()
        require(len(b) == r['bytes'] and hashlib.sha256(b).hexdigest() == r['sha256'], r['path'])
    actual_files = {str(f.relative_to(HERE)) for f in HERE.rglob('*')
                    if f.is_file() and f.name != 'manifest.json' and '__pycache__' not in f.parts}
    require(actual_files == {r['path'] for r in manifest['files']}, 'manifest file coverage')
    tr = read('tracker/source-verification.json')
    pl = read('pll/verification.json')
    st = read('stream/verification.json')
    gr = read('graph/verification.json')
    require(tr['bounded_regions'] == 72 and tr['transitions'] == 59, 'tracker source counts')
    require(st['code_regions_verified'] == 46 and st['data_regions_verified'] == 76, 'stream source counts')
    require(gr['bounded_regions'] == 30, 'graph source count')
    specifications = [read(f'{part}/proof-spec.json') for part in ('tracker','pll','stream','graph')]
    region_count = sum(len(s['regions']) + len(s.get('data_regions', [])) for s in specifications)
    require(region_count == 244, 'total bounded regions')
    lr = read('tracker/replay-lifecycle.json')
    rr = read('tracker/replay-routing.json')
    pr = read('pll/replay-results.json')
    sr = read('stream/replay-results.json')
    g = read('graph/replay-results.json')
    counts = {
        'accepted_tracker_edges': lr['lookup_replay']['accepted_edges'],
        'rejected_tracker_commands': lr['lookup_replay']['rejected_commands'],
        'tracker_sequences': len(lr['cases']),
        'interface_sequences': len(rr['source_path_routing_cases']),
        'scheduler_cases': len(pr['cases']), 'stream_cases': sr['case_count'],
        'graph_node_cases': len(g['node_request_cases']),
        'graph_state_cases': len(g['state_step_cases']),
    }
    require(list(counts.values()) == [59, 10, 12, 4, 21, 11, 12, 12], 'replay case counts')
    require(pr['all_passed'] is True and g['passed'] == 24, 'replay result status')
    for spec in specifications[:3]:
        require(spec['image']['sha256'] == PINS['rkof.bin'], 'RKOF spec pin')
    require(specifications[3]['image']['sha256'] == PINS['sbd1.bin'], 'SBD1 spec pin')
    jobs = []
    if a.rkof:
        source = str(a.rkof.resolve())
        jobs += [
            ('tracker/verify_source.py', ['--rkof', source], '--output', 'tracker/source-verification.json'),
            ('pll/verify_scheduler.py', ['--rkof', source], '--out', 'pll/verification.json'),
            ('stream/verify_stream_lifecycle.py', ['--rkof', source], '--out', 'stream/verification.json'),
        ]
    if a.sbd1:
        source_dsp = str(a.sbd1.resolve())
        jobs.append(('graph/verify_graph.py', ['--sbd1', source_dsp], '--output', 'graph/verification.json'))
    if a.replay:
        jobs += [
            ('tracker/replay_lifecycle.py', ['--rkof', source], '--output', 'tracker/replay-lifecycle.json'),
            ('tracker/replay_routing.py', ['--rkof', source], '--output', 'tracker/replay-routing.json'),
            ('pll/replay_scheduler.py', ['--rkof', source], '--out', 'pll/replay-results.json'),
            ('stream/replay_stream_lifecycle.py', ['--rkof', source], '--out', 'stream/replay-results.json'),
            ('graph/replay_node_requests.py', [source_dsp], '--output', 'graph/replay-results.json'),
        ]
    with tempfile.TemporaryDirectory(prefix='airpods-lifecycle-') as tmp:
        def run(job):
            script, args, flag, receipt = job
            out = Path(tmp) / receipt.replace('/', '-')
            done = subprocess.run([sys.executable, str(HERE/script), *args, flag, str(out)],
                                  capture_output=True, text=True, timeout=60,
                                  env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
            if done.returncode:
                raise RuntimeError(f'{script} failed: {done.stderr[-4000:]} {done.stdout[-1000:]}')
            result = json.loads(out.read_text())
            require(canonical(result) == canonical(read(receipt)), 'receipt reproduction: '+script)
            return script
        with ThreadPoolExecutor(max_workers=4) as pool:
            reproduced = list(pool.map(run, jobs))
    print(json.dumps({'result': 'PASS', 'files_verified': len(manifest['files']),
                      'bounded_regions': region_count, 'fixture_counts': counts,
                      'total_fixtures': sum(counts.values()), 'reproduced': reproduced}, indent=2))


if __name__ == '__main__':
    main()
