#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 controller-tunnel evidence; standard library only.

Reads original images without modifying or executing them. No network or device
access. Derived packet examples describe compiled framing; they are not captured
traffic, a probe implementation, or proof of retail-device acceptance.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
IDENTITIES = {
    'rkof': (2546848, '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'),
    'acib': (1066208, 'c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047'),
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def direct_thumb_target(data, offset):
    h1, h2 = struct.unpack_from('<HH', data, offset)
    require(h1 & 0xf800 == 0xf000, 'not supported Thumb-2 branch')
    require(h2 & 0xd000 in (0x9000, 0xd000), 'not unconditional B.W/BL')
    sign = (h1 >> 10) & 1
    i1 = 1 ^ (((h2 >> 13) & 1) ^ sign)
    i2 = 1 ^ (((h2 >> 11) & 1) ^ sign)
    delta = (sign << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3ff) << 12) | ((h2 & 0x7ff) << 1)
    if sign:
        delta -= 1 << 25
    return offset + 4 + delta


def source_derived_examples():
    examples = []
    for opcode, data_bytes in ((0xfe09, 74), (0xfe0b, 244)):
        internal_id = (opcode + 0x400) & 0xffff
        request_body = struct.pack('<BHH', 1, opcode, 0)
        # Opcode, modern 32-bit selector, length, then five-byte request body.
        request = struct.pack('<HIH', 0x17, 8, len(request_body)) + request_body
        response_body_bytes = 5 + data_bytes
        response_prefix = struct.pack('<HIHBHH', 0x17, 8, response_body_bytes, 2, opcode, data_bytes)
        require((0xfc00 | internal_id) & 0xffff == opcode, 'vendor command round trip')
        require((internal_id - 0x400) & 0xffff == opcode, 'callback opcode round trip')
        examples.append({
            'opcode': hex(opcode), 'internal_id': hex(internal_id),
            'modern_aacp_request_without_lower_transport_header': request.hex(),
            'modern_aacp_response_prefix_without_lower_transport_header': response_prefix.hex(),
            'returned_data_bytes': data_bytes,
            'response_inner_body_bytes': response_body_bytes,
            'response_aacp_bytes_without_lower_transport_header': 8 + response_body_bytes,
            'captured_or_transmitted': False,
        })
    return examples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--acib', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence directory')
    images = {}
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    for name, (size, sha) in IDENTITIES.items():
        data = getattr(args, name).read_bytes()
        require(len(data) == size and hashlib.sha256(data).hexdigest() == sha, 'wrong ' + name + ' image')
        require(spec['images'][name] == {'bytes': size, 'sha256': sha}, 'image identity specification')
        images[name] = data
    for row in spec['regions']:
        start, end = int(row['start'], 0), int(row['end_exclusive'], 0)
        data = images[row['image']]
        require(0 <= start < end <= len(data), 'invalid region')
        region = data[start:end]
        require(region.hex() == row['bytes_hex'], row['label'] + ' bytes')
        require(hashlib.sha256(region).hexdigest() == row['sha256'], row['label'] + ' hash')
    for row in spec['direct_branches']:
        target = direct_thumb_target(images[row['image']], int(row['at'], 0))
        require(target == int(row['target'], 0), 'branch ' + row['at'])
    for row in spec['words']:
        value, = struct.unpack_from('<I', images[row['image']], int(row['offset'], 0))
        require(value == int(row['value'], 0), row['label'])
    for row in spec['strings']:
        expected = row['value'].encode() + b'\0'
        at = int(row['offset'], 0)
        require(images[row['image']][at:at + len(expected)] == expected, row['value'])
    require(set(spec['tables']) == {'0xfe09', '0xfe0b'}, 'controller table cases')
    for key, row in spec['tables'].items():
        opcode = int(key, 0)
        flags_id, event, callback = struct.unpack_from('<HHI', images['rkof'], int(row['offset'], 0))
        require(flags_id == int(row['flags_id'], 0), 'descriptor flags/id')
        require(event == int(row['event'], 0) == 0, 'descriptor event')
        require(callback == int(row['callback'], 0) == 0x2fc71, 'normal completion handler')
        internal_id = (opcode + 0x400) & 0xffff
        require(flags_id & 0x3ff == int(row['internal_id'], 0) == internal_id, 'request ID mapping')
        require(flags_id & 0xc00 == 0x400, 'command complete descriptor class')
    # Explicit, pinned control-flow instructions for the important gates.
    for offset, raw in (
        (0x79416, '40f0ba80'),  # nonzero production-related helper skips tunnel
        (0x79430, '68d1'),      # inner message type must equal one
        (0x2fe00, '0ed2'),      # raw command payload rejects >=193
        (0x7a36e, 'd6b3'),      # no response serialization with zero returned bytes
        (0x7a3ca, '0821'),      # outgoing selector eight
        (0x7a510, '1720'),      # outgoing AACP opcode 0x17
    ):
        require(images['rkof'][offset:offset + len(bytes.fromhex(raw))] == bytes.fromhex(raw), 'gate anchor ' + hex(offset))
    result = {
        'all_passed': True,
        'images_verified': list(IDENTITIES),
        'bounded_regions_verified': len(spec['regions']),
        'direct_branches_verified': len(spec['direct_branches']),
        'literal_words_verified': len(spec['words']),
        'command_descriptors_verified': len(spec['tables']),
        'gate_anchors_verified': 6,
        'source_derived_packet_examples': source_derived_examples(),
        'retail_acceptance_established': False,
        'firmware_emulated_or_executed': False,
        'device_requests_sent': 0,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
