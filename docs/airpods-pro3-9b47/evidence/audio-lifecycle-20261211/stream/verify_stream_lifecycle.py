#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 stream-to-clock evidence (Python standard library)."""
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
    require(spec['image'] == {'bytes': SIZE, 'sha256': SHA}, 'spec image identity')
    u16 = lambda at: struct.unpack_from('<H', blob, at)[0]
    u32 = lambda at: struct.unpack_from('<I', blob, at)[0]
    tbh = lambda base, i: base + 2*u16(base+2*i)
    tbb = lambda base, i: base + 2*blob[base+i]
    for row in spec['regions'] + spec['data_regions']:
        a, z = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(hashlib.sha256(blob[a:z]).hexdigest() == row['sha256'], row['label'])
    for row in spec['literal_words']:
        require(u32(int(row['offset'], 0)) == int(row['value'], 0), str(row))
    for row in spec['direct_branches']:
        require(branch_target(blob, int(row['offset'], 0)) == int(row['target'], 0), str(row))

    bases = {'clock': (0x2394bc, 0x239504), 'sync': (0x239bb8, 0x23a058),
             'stream': (0x23b0dc, 0x23b224)}
    def state(machine, index):
        base, trans = bases[machine]
        a = base + 8*index
        first, count = u16(a), blob[a+7]
        return {'machine': machine, 'state': index, 'record': hex(a),
                'first_transition': first, 'entry': blob[a+2], 'exit': blob[a+3],
                'parent': blob[a+4], 'child': blob[a+5], 'depth': blob[a+6],
                'rows': [list(blob[trans+3*i:trans+3*i+3])
                         for i in range(first, first+count)]}
    for row in spec['selected_states']:
        require(state(row['machine'], row['state']) == row, 'selected state '+str(row))

    # Installed identities, not merely plausible class-name string matches.
    require(u32(0x106c6c) == 0x23a394 and u32(0x106c70) == 0x237a80,
            'A2DP sync constructor descriptor and vtable prefix')
    require(tuple(u32(0x23a394+4*i) for i in range(3)) ==
            (0x239bb8, 0x23a058, 0x1147f1), 'A2DP sync descriptor')
    require(u32(0x106c58) == 0x200742e8, 'sync clock-manager binding')
    require(u32(0x1105ec) == 0x2011598c and u32(0x1105f0)+8 == 0x238b48,
            'clock implementation bootstrap pointers')
    require(u32(0x110a58) == 0x200742e8 and u32(0x110a60) == 0x23954c
            and u32(0x110a68)+8 == 0x2373f8, 'clock manager bootstrap pointers')
    require(tuple(u32(0x23954c+4*i) for i in range(3)) ==
            (0x2394bc, 0x239504, 0x113a95), 'clock manager descriptor')
    require(tbh(0x1061cc, 2) == 0x106420, 'A2DP type2 factory branch')

    # Shared stream start/stop cross the sync interface at different methods.
    require(state('stream', 5)['entry'] == 14 and tbh(0x115e96,14) == 0x115fb4,
            'shared stream start action')
    require(state('stream', 39)['entry'] == 38 and tbh(0x115e96,38) == 0x116120,
            'shared stream late-stop action')
    require(u32(0x237a88+0xc) == 0x1021a5 and u32(0x237a88+0x14) == 0x102205,
            'installed sync start and stop methods')

    # The sync machine uses request type0 and type1 for separate tracking paths.
    require(tbh(0x114808,27) == 0x114c14 and tbh(0x114808,50) == 0x114c7a,
            'sync clock enable actions')
    require(tbh(0x114808,42) == 0x114c24, 'sync clock disable action')
    require(state('sync',19)['entry'] == 32 and state('sync',19)['exit'] == 33,
            'sync state19 pause/resume entry/exit')
    require(state('sync',66)['entry'] == 44 and state('sync',66)['exit'] == 45,
            'sync state66 pause/resume entry/exit')
    require(tbh(0x114808,32) == 0x1148e2 and tbh(0x114808,33) == 0x1148da,
            'sync state19 clock-method routing')
    require(tbh(0x114808,44) == 0x11488a and tbh(0x114808,45) == 0x114b9c,
            'sync state66 clock-method routing')
    for i in (45,82,105,113,131):
        require(state('sync',i)['entry'] == 42, f'sync state{i} disables tracker')
    require([255,1,45] in state('sync',10)['rows'], 'active early-sync stop reaches disable')
    require(state('sync',45)['rows'] == [[255,24,46]], 'disable completion wait')

    manager_methods = {0x14:0xfe215, 0x18:0xfe241, 0x1c:0xfe26d, 0x20:0xfe2a5}
    for offset, target in manager_methods.items():
        require(u32(0x2373f8+offset) == target, 'clock manager virtual method')
    impl_methods = {8:0x10ae1d, 12:0x10ae9d, 16:0x10af1d, 20:0x10af85}
    for offset, target in impl_methods.items():
        require(u32(0x238b48+offset) == target, 'clock implementation virtual method')
    require([0,0,1] in state('clock',0)['rows'], 'enable event0 enters clock state1')
    require([10,7,5] in state('clock',4)['rows'], 'pause event7 enters clock state5')
    require([11,8,4] in state('clock',5)['rows'], 'resume event8 returns clock state4')
    for i in (4,5):
        require([9,1,6] in state('clock',i)['rows'], 'disable event1 leaves active clock branch')
    for action, target in {0:0x113abc,9:0x113b42,10:0x113b8e,11:0x113b86}.items():
        require(tbb(0x113aa6,action) == target, 'clock manager action table')
    report = {'rkof_sha256': SHA, 'code_regions_verified': len(spec['regions']),
              'data_regions_verified': len(spec['data_regions']),
              'selected_states_verified': len(spec['selected_states']),
              'direct_branches_verified': len(spec['direct_branches']),
              'result': 'pass',
              'closed_boundary': 'shared stream → A2DP sync → clock manager → installed implementation',
              'unresolved': ['AVDTP wire Start/Suspend/Stop mapping', 'UI pause mapping',
                             'all-path asynchronous state reachability', 'live recovery']}
    output = json.dumps(report, indent=2)+'\n'
    if args.out:
        args.out.write_text(output)
    else:
        print(output, end='')


if __name__ == '__main__':
    main()
