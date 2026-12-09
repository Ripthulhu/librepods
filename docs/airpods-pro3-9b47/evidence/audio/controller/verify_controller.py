#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 controller evidence against exact supplied images.

Standard library only. Does not execute firmware, contact a device or use a
network. Byte/branch/table checks support the separately reviewed disassembly;
they do not prove whole-program semantics or live controller availability.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
PINNED = {
    'rkof': (2546848, '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'),
    'acib': (1066208, 'c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047'),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def u16(data, offset):
    return struct.unpack_from('<H', data, offset)[0]


def u32(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def thumb_bl(data, offset):
    hi, lo = struct.unpack_from('<HH', data, offset)
    require(hi & 0xf800 == 0xf000 and lo & 0xd000 == 0xd000,
            f'not Thumb BL at {offset:#x}')
    sign = (hi >> 10) & 1
    i1 = 1 ^ ((lo >> 13) & 1) ^ sign
    i2 = 1 ^ ((lo >> 11) & 1) ^ sign
    immediate = ((sign << 24) | (i1 << 23) | (i2 << 22) |
                 ((hi & 0x3ff) << 12) | ((lo & 0x7ff) << 1))
    if sign:
        immediate -= 1 << 25
    return offset + 4 + immediate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--acib', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    evidence = json.loads((HERE / 'controller-evidence.json').read_text())
    images = {}
    for name, (size, digest) in PINNED.items():
        data = getattr(args, name).read_bytes()
        require(len(data) == size and hashlib.sha256(data).hexdigest() == digest,
                f'wrong {name} image')
        require(evidence['images'][name] == {'bytes': size, 'sha256': digest},
                f'wrong {name} provenance')
        images[name] = data
    for row in evidence['regions']:
        data = images[row['image']][row['start']:row['end']]
        require(data.hex() == row['hex'] and hashlib.sha256(data).hexdigest() == row['sha256'],
                row['label'])
    for row in evidence['calls']:
        require(thumb_bl(images[row['image']], row['offset']) == row['target'],
                f'call {row["image"]}:{row["offset"]:#x}')
    for row in evidence['words']:
        require(u32(images[row['image']], row['offset']) == row['value'], 'literal word')
    for row in evidence['strings']:
        expected = row['value'].encode('ascii') + b'\0'
        require(images[row['image']][row['offset']:row['offset']+len(expected)] == expected,
                'literal name')

    dispatch = evidence['controller_dispatch']
    require(dispatch['keys'] == 0xf1928 and dispatch['handlers'] == 0xf1230 and
            dispatch['count'] == 0x1be and dispatch['comparison_mask'] == 0x3fff,
            'controller dispatch declaration')
    keys = [u16(images['acib'], 0xf1928 + 2*i) & 0x3fff for i in range(0x1be)]
    require(all(a < b for a,b in zip(keys, keys[1:])), 'controller keys not strictly sorted')
    for row in dispatch['entries']:
        matches = [i for i,k in enumerate(keys) if k == row['opcode'] & 0x3fff]
        require(matches == [row['index']], 'controller selector is not unique')
        require(u32(images['acib'], 0xf1230 + 4*row['index']) == row['handler'] | 1,
                'controller handler pointer')

    row = evidence['aacp_perf_stats']
    require(row == {'opcode':0x50, 'table':0x792c2, 'base_opcode':1,
                    'entry_offset':0x79360, 'entry':0x169, 'target':0x79594},
            'AACP table declaration')
    require(u16(images['rkof'], 0x792c2 + 2*(0x50-1)) == 0x169,
            'AACP PERF_STATS dispatch entry')
    require(0x792c2 + 2*0x169 == 0x79594, 'AACP default destination')

    # Independent shape checks, not a firmware emulator or a measured packet.
    ring = evidence['error_ring']
    require(ring['record_count'] == 30 and ring['record_bytes'] == 8 and
            ring['payload_bytes'] == 30*8+4 and ring['cursor_offset'] == 240 and
            ring['pending_count_offset'] == 241, 'ring dimensions')
    require(evidence['sink_stats']['payload_bytes'] == 74 and
            evidence['sink_stats']['cleared_bytes'] == 0x6c, 'sink summary dimensions')
    result = {'all_passed': True, 'images': len(images),
              'bounded_regions': len(evidence['regions']),
              'direct_calls': len(evidence['calls']), 'words': len(evidence['words']),
              'controller_selectors': len(dispatch['entries']),
              'aacp_perf_stats_case': 'default in the reviewed receiver',
              'device_requests_sent': 0}
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
