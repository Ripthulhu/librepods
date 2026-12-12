#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 ReceiveBuffer/controller evidence with Python stdlib."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
PINS = {
    'rkof': (2546848, '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'),
    'acib': (1066208, 'c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047'),
}


def require(value, label):
    if not value:
        raise AssertionError(label)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--acib', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    images = {}
    for name, pin in PINS.items():
        b = getattr(a, name).read_bytes()
        require((len(b), hashlib.sha256(b).hexdigest()) == pin, name + ' identity')
        require(spec['images'][name] == {'bytes': pin[0], 'sha256': pin[1]}, name + ' spec identity')
        images[name] = b
    for row in spec['regions']:
        b = images[row['image']]
        start, end = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(end - start == row['bytes'], row['label'] + ' size')
        require(hashlib.sha256(b[start:end]).hexdigest() == row['sha256'], row['label'] + ' hash')
    for row in spec['words']:
        v = struct.unpack_from('<I', images[row['image']], int(row['offset'], 0))[0]
        require(v == int(row['value'], 0), row['label'])
    for row in spec['anchors']:
        x = bytes.fromhex(row['bytes'])
        start = int(row['offset'], 0)
        require(images[row['image']][start:start + len(x)] == x, row['label'])

    r, c = images['rkof'], images['acib']
    u16 = lambda b, at: struct.unpack_from('<H', b, at)[0]
    u32 = lambda b, at: struct.unpack_from('<I', b, at)[0]
    keys = [u16(c, 0xf1d50 + 2 * i) for i in range(35)]
    handlers = [u32(c, 0xf1cc4 + 4 * i) for i in range(35)]
    require(all((x & 0x3fff) < (y & 0x3fff) for x, y in zip(keys, keys[1:])), 'Alternate table order')
    index = keys.index(0xfc35)
    require(index == 32 and handlers[index] == 0x1f9f9, 'FC35 table handler')
    # Original dispatcher chooses this table when uint16(opcode + 0x3f0) < 0x8d.
    selected = [op for op in range(65536) if ((op + 0x3f0) & 0xffff) < 0x8d]
    require(selected == list(range(0xfc10, 0xfc9d)), 'Alternate table opcode window')
    require(u16(r, 0x22ae1c) == 0x435 and u32(r, 0x22ae20) == 0x2fc71, 'RKOF op35 metadata')
    require((u32(r, 0x2fc18) | 0x35) & 0xffff == 0xfc35, 'RKOF opcode construction')
    require(u32(c, 0x13088) == 0x1000b494, 'Controller monitor base')
    require(u32(c, 0xf7f8c) == 0x80080149, 'Time API0x8c registered wrapper')
    result = {
        'result': 'PASS', 'images': spec['images'],
        'bounded_regions': len(spec['regions']),
        'bounded_bytes': sum(row['bytes'] for row in spec['regions']),
        'code_regions': sum(row['kind'] == 'code' for row in spec['regions']),
        'data_regions': sum(row['kind'] == 'data' for row in spec['regions']),
        'literal_words': len(spec['words']), 'instruction_anchors': len(spec['anchors']),
        'alternate_dispatch_entries': 35, 'alternate_window': ['0xfc10', '0xfc9c'],
        'controller_command': '0xfc35', 'table_index': index, 'handler': '0x1f9f8',
    }
    out = json.dumps(result, indent=2) + '\n'
    if a.out:
        a.out.write_text(out)
    else:
        print(out, end='')


if __name__ == '__main__':
    main()
