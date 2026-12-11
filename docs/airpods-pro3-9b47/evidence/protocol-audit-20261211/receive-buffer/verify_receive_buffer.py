#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 ReceiveBuffer dispatch, width and validation evidence.

Standard library only. Reads the supplied RKOF image without changing it.
The exhaustive comparison is a source-derived branch model, not firmware
execution, a radio experiment or a guarantee of accepted end-to-end settings.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent


def thumb_direct_branch(image, off):
    h1, h2 = struct.unpack_from('<HH', image, off)
    assert h1 & 0xf800 == 0xf000
    assert h2 & 0xd000 in (0x9000, 0xd000)
    s = h1 >> 10 & 1
    j1, j2 = h2 >> 13 & 1, h2 >> 11 & 1
    i1, i2 = 1 ^ (j1 ^ s), 1 ^ (j2 ^ s)
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3ff) << 12) | ((h2 & 0x7ff) << 1)
    if s:
        imm -= 1 << 25
    return off + 4 + imm


def conditional_branch(image, off, wide=False):
    if not wide:
        h1, = struct.unpack_from('<H', image, off)
        assert h1 & 0xf000 == 0xd000
        imm = h1 & 0xff
        if imm & 0x80:
            imm -= 0x100
        return (h1 >> 8 & 15), off + 4 + imm * 2
    h1, h2 = struct.unpack_from('<HH', image, off)
    assert h1 & 0xf800 == 0xf000 and h2 & 0xd000 == 0x8000
    imm = ((h1 >> 10 & 1) << 20) | ((h2 >> 11 & 1) << 19) | ((h2 >> 13 & 1) << 18)
    imm |= (h1 & 0x3f) << 12 | (h2 & 0x7ff) << 1
    if imm & (1 << 20):
        imm -= 1 << 21
    return (h1 >> 6 & 15), off + 4 + imm


def cmp_modified_immediate(image, off):
    h1, h2 = struct.unpack_from('<HH', image, off)
    # CMP (immediate), T2; this evidence uses the rotated-immediate form.
    assert h1 & 0xfbf0 == 0xf1b0 and h2 & 0x8f00 == 0x0f00
    imm12 = (h1 >> 10 & 1) << 11 | (h2 >> 12 & 7) << 8 | (h2 & 0xff)
    assert imm12 >> 10 != 0
    value = 0x80 | (imm12 & 0x7f)
    rotate = imm12 >> 7
    return h1 & 15, ((value >> rotate) | (value << (32 - rotate))) & 0xffffffff


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    image = args.rkof.read_bytes()
    assert len(image) == spec['source']['bytes']
    assert hashlib.sha256(image).hexdigest() == spec['source']['sha256']
    for row in spec['regions']:
        lo, hi = int(row['start'], 16), int(row['end_exclusive'], 16)
        assert hashlib.sha256(image[lo:hi]).hexdigest() == row['sha256'], row['label']
    for row in spec['anchors']:
        off, data = int(row['offset'], 16), bytes.fromhex(row['bytes'])
        assert image[off:off + len(data)] == data, row['label']
    for row in spec['direct_branches']:
        assert thumb_direct_branch(image, int(row['offset'], 16)) == int(row['target'], 16), row
    for row in spec.get('literal_words', []):
        assert struct.unpack_from('<I', image, int(row['offset'], 16))[0] == int(row['value'], 16), row

    opcode_table = 0x792c2
    opcode_entry, = struct.unpack_from('<H', image, opcode_table + 2 * (9 - 1))
    assert opcode_table + 2 * opcode_entry == 0x79bfc
    assert conditional_branch(image, 0x79c08, wide=True) == (0, 0x7a044)
    assert conditional_branch(image, 0x79c12, wide=True) == (1, 0x7a206)
    # Exact anchors cover CMP r8,#4 and CMP r8,#7 before those branches.
    assert image[0x79c04:0x79c08] == bytes.fromhex('b8f1040f')
    assert image[0x79c0e:0x79c12] == bytes.fromhex('b8f1070f')
    # Installed callback pointer and deferred handler pointer, Thumb bit set.
    assert struct.unpack_from('<I', image, 0xe2bd8)[0] == 0xe2d4d
    assert struct.unpack_from('<I', image, 0xe2d7c)[0] == 0x9640d

    table_base = 0x9643c
    entry, = struct.unpack_from('<H', image, table_base + 2 * (0x0b - 1))
    assert table_base + 2 * entry == 0x9691a
    load, = struct.unpack_from('<H', image, 0x9691a)
    assert load & 0xf800 == 0x8800  # LDRH T1
    assert (load & 7, load >> 3 & 7, (load >> 6 & 31) * 2) == (6, 4, 12)
    lower_cmp, = struct.unpack_from('<H', image, 0x9691e)
    assert lower_cmp & 0xf800 == 0x2800 and lower_cmp >> 8 & 7 == 6
    lower = lower_cmp & 0xff
    assert conditional_branch(image, 0x96920) == (3, 0x9692a)  # unsigned LO
    reg, upper = cmp_modified_immediate(image, 0x96922)
    assert reg == 6
    assert conditional_branch(image, 0x96926, wide=True) == (9, 0x96e74)  # unsigned LS
    assert (lower, upper) == (15, 1000)

    # Exhaust all halfword values. This models only the pinned validation block.
    accepted = [value for value in range(65536) if value >= lower and value <= upper]
    assert accepted == list(range(15, 1001))
    examples = []
    for value in (0, 14, 15, 150, 255, 256, 1000, 1001, 65535):
        examples.append({'requested_u16': value, 'canonical_value_bytes': struct.pack('<I', value).hex(' '), 'reaches_target_setter': value in accepted})

    def body_model(body):
        # Source-derived model of opcode9 only, excluding connection and queue gates.
        assert body[:2] == b'\x09\x00'
        assert body[2] == 0x0b
        if len(body) == 4:
            value = body[3]
        elif len(body) == 7:
            value = int.from_bytes(body[3:7], 'little')
        else:
            return None
        return {'control_id': body[2], 'normalized_u32': value, 'target_u16': value & 0xffff, 'reaches_target_setter': lower <= (value & 0xffff) <= upper}

    body_examples = []
    for payload in ('09000b0f', '09000b0f000000', '09000b00010000', '09000be8030000', '09000be803', '09000b0f00ffff'):
        body = bytes.fromhex(payload)
        body_examples.append({'body_hex': body.hex(' '), 'body_bytes': len(body), 'result': body_model(body)})
    assert body_examples[0]['result']['target_u16'] == 15
    assert body_examples[2]['result']['target_u16'] == 256
    assert body_examples[4]['result'] is None
    assert body_examples[5]['result']['normalized_u32'] == 0xffff000f
    assert body_examples[5]['result']['target_u16'] == 15
    result = {
        'all_passed': True,
        'source_sha256': spec['source']['sha256'],
        'bounded_regions': len(spec['regions']),
        'byte_anchors': len(spec['anchors']),
        'direct_branches': len(spec['direct_branches']),
        'literal_words': len(spec.get('literal_words', [])),
        'aacp_opcode': '0x0009',
        'opcode_dispatch_target': '0x79bfc',
        'parser_body_lengths': [4, 7],
        'parser_body_lengths_include': '2-byte opcode, 1-byte control ID, then 1 or 4 value bytes',
        'control_id': '0x0b',
        'dispatch_target': '0x9691a',
        'local_value_width_bits': 16,
        'inclusive_validation_minimum': lower,
        'inclusive_validation_maximum': upper,
        'halfword_values_checked': 65536,
        'halfword_values_reaching_setter': len(accepted),
        'examples': examples,
        'parser_model_examples': body_examples,
        'firmware_executed': False,
        'device_requests': 0,
        'limitations': ['Source-derived local branch model only.', 'Does not establish wire acknowledgement behavior or successful property storage.', 'Does not measure playback latency or controller stability.'],
    }
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
