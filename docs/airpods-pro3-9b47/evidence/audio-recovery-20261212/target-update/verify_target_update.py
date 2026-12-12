#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 target-update source and state inheritance (stdlib only)."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def branch_target(blob, at):
    a, b = struct.unpack_from('<HH', blob, at)
    require(a & 0xf800 == 0xf000 and b & 0xd000 in (0x9000, 0xd000), 'Thumb branch')
    s, j1, j2 = (a >> 10) & 1, (b >> 13) & 1, (b >> 11) & 1
    delta = (s << 24) | ((1 ^ (j1 ^ s)) << 23) | ((1 ^ (j2 ^ s)) << 22)
    delta |= ((a & 0x3ff) << 12) | ((b & 0x7ff) << 1)
    return at + 4 + delta - ((1 << 25) if s else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rkof', required=True, type=Path)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    blob = args.rkof.read_bytes()
    require(len(blob) == SIZE and hashlib.sha256(blob).hexdigest() == SHA, 'pinned RKOF identity')
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    require(spec['image'] == {'bytes': SIZE, 'sha256': SHA}, 'spec identity')
    u16 = lambda at: struct.unpack_from('<H', blob, at)[0]
    u32 = lambda at: struct.unpack_from('<I', blob, at)[0]
    for row in spec['regions'] + spec['data_regions']:
        a, z = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(hashlib.sha256(blob[a:z]).hexdigest() == row['sha256'], row['label'])
    for row in spec['literal_words']:
        require(u32(int(row['offset'], 0)) == int(row['value'], 0), str(row))
    for row in spec['direct_branches']:
        require(branch_target(blob, int(row['offset'], 0)) == int(row['target'], 0), str(row))

    bindings = {0x237db8:0x103b23, 0x237e30:0x103f85,
                0x23741c:0xfe2ed, 0x238b60:0x10afa9,
                0x23c2e0:0x1347b1, 0x23e248:0x12c201,
                0x23f3e4:0x1303f1, 0x23ea98:0x12ccb9, 0x23eaa0:0x12cef5,
                0x1d5c4c:0x200771b0, 0x1d5c50:0x23ea60,
                0x13add4:0x13b487, 0x130414:0x131061}
    for at, value in bindings.items():
        require(u32(at) == value, 'installed slot/callback '+hex(at))
    require(0x114808 + 2*u16(0x114810) == 0x114bc2, 'sync action4')
    require(0x113aa6 + 2*blob[0x113aa9] == 0x113b78, 'clock action3')
    require(0x12c21c + 2*u16(0x12c242) == 0x12c5bc, 'property0x207 switch')
    machines = {'sync': (0x239bb8, 0x23a058, 148, 17, 0x23a394, 0x1147f1),
                'clock': (0x2394bc, 0x239504, 9, 3, 0x23954c, 0x113a95)}
    target_states, inherited = [], {}
    for name, (base, trans, count, event, descriptor, action) in machines.items():
        require(tuple(u32(descriptor+4*i) for i in range(3)) == (base, trans, action), name+' descriptor')
        require(blob[descriptor+0x13] == 0, name+' target transitions are not guarded')
        records = []
        for i in range(count):
            at = base + 8*i
            first, n = u16(at), blob[at+7]
            rows = [list(blob[trans+3*j:trans+3*j+3]) for j in range(first, first+n)]
            record = {'machine':name, 'state':i, 'record':hex(at), 'first_transition':first,
                      'entry':blob[at+2], 'exit':blob[at+3], 'parent':blob[at+4],
                      'child':blob[at+5], 'depth':blob[at+6], 'rows':rows}
            records.append(record)
            if any(r[1] == event for r in rows):
                target_states.append(record)
        inherited[name] = []
        for start in range(count):
            i, seen = start, set()
            while i != 255:
                require(i < count and i not in seen, 'valid acyclic state ancestry')
                seen.add(i)
                matches = [r for r in records[i]['rows'] if r[1] == event]
                if matches:
                    require(matches == [[4 if name == 'sync' else 3, event, 255]], 'target action without destination')
                    inherited[name].append(start)
                    break
                i = records[i]['parent']
    require(target_states == spec['target_event_states'], 'target event declarations')
    require([r['state'] for r in target_states if r['machine']=='sync'] == [18,57], 'sync target parents')
    require(inherited['sync'] == list(range(18,35))+list(range(57,82)), 'sync inherited target states')
    require(inherited['clock'] == [1,2,3,4,5,6], 'clock inherited target states')
    report = {'rkof_sha256':SHA, 'code_regions_verified':len(spec['regions']),
              'data_regions_verified':len(spec['data_regions']),
              'literal_words_verified':len(spec['literal_words']),
              'direct_branches_verified':len(spec['direct_branches']),
              'target_event_declarations': target_states,
              'handled_states':inherited, 'result':'pass',
              'closed_boundary':'internal stream target API through sync/clock no-transition actions to LRS target property and getter',
              'unresolved':['host ReceiveBuffer/Game Mode or AVDTP ingress',
                            'production state reachability and scheduler ordering',
                            'generic property bookkeeping and physical latency/stability']}
    output = json.dumps(report, indent=2)+'\n'
    if args.out:
        args.out.write_text(output)
    else:
        print(output, end='')


if __name__ == '__main__':
    main()
