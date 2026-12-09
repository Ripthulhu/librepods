#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded UARP MTIC solicitation dispatch against original 9B47 RKOF.

Standard library only. Does not execute firmware or access devices/network.
Byte/branch verification does not substitute for observing runtime behavior.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
RKOF_SIZE = 2546848
RKOF_SHA256 = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def branch_target(data, offset):
    h1, h2 = struct.unpack_from('<HH', data, offset)
    require(h1 & 0xf800 == 0xf000 and h2 & 0xd000 in (0x9000, 0xd000), 'not B.W/BL')
    sign = (h1 >> 10) & 1
    i1 = 1 ^ (((h2 >> 13) & 1) ^ sign)
    i2 = 1 ^ (((h2 >> 11) & 1) ^ sign)
    delta = (sign << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3ff) << 12) | ((h2 & 0x7ff) << 1)
    return offset + 4 + delta - ((1 << 25) if sign else 0)


def main():
    if not __debug__:
        raise RuntimeError('Run without -O or PYTHONOPTIMIZE')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence directory')
    data = args.rkof.read_bytes()
    identity = {'bytes': RKOF_SIZE, 'sha256': RKOF_SHA256}
    require(len(data) == RKOF_SIZE and hashlib.sha256(data).hexdigest() == RKOF_SHA256, 'wrong RKOF')
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    require(spec['image'] == identity, 'wrong specification identity')
    for row in spec['regions']:
        start, end = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(0 <= start < end <= len(data), 'bad bounded region')
        raw = data[start:end]
        require(raw.hex() == row['bytes_hex'], row['label'] + ' bytes')
        require(hashlib.sha256(raw).hexdigest() == row['sha256'], row['label'] + ' hash')
    for row in spec['direct_branches']:
        require(branch_target(data, int(row['at'], 0)) == int(row['target'], 0), 'branch ' + row['at'])
    for row in spec['words']:
        require(struct.unpack_from('<I', data, int(row['offset'], 0))[0] == int(row['value'], 0), 'literal word')
    for row in spec['strings']:
        p = int(row['offset'], 0)
        require(data[p:p+len(row['value'])+1] == row['value'].encode() + b'\0', 'tag literal')
    for row in spec['tables']:
        base = int(row['base'], 0)
        p = base + 2 * row['index']
        require(p == int(row['entry_offset'], 0), 'table index')
        value = struct.unpack_from('<H', data, p)[0]
        require(value == row['halfword'] and base + 2 * value == int(row['target'], 0), 'table target')
    # Explicit relationships used by the prose, in addition to region hashes.
    require(0x2c + (0x110 - 0x98) == 0xa4, 'installed callback slot')
    anchors = [
        (0x11e4e6, 'baf1040f'),  # minimum body length four
        (0x11e4f6, '1222'),      # acknowledgement message type 0x12
        (0x11e53c, 'd9f8a430'),  # callback slot +0xa4
        (0x16f99e, '4490'),      # callback table stack +0x110
        (0xd50e6, '1620'),      # MTIC -> internal work type 0x16
        (0xd553c, '0128'),      # work queue readiness byte must equal one
        (0xd5558, '0420'),      # wake worker with event four
        (0x85912, '0478'),      # outer event byte
        (0x869de, '481e'),      # work type minus one
        (0x1ca63c, '0246'),     # retain event allocation pointer
    ]
    for p, expected in anchors:
        raw = bytes.fromhex(expected)
        require(data[p:p+len(raw)] == raw, 'semantic anchor ' + hex(p))
    result = {
        'all_passed': True,
        'rkof_sha256': RKOF_SHA256,
        'bounded_regions_verified': len(spec['regions']),
        'bounded_code_bytes_verified': sum(int(r['end_exclusive'], 0)-int(r['start'], 0) for r in spec['regions']),
        'direct_branches_verified': len(spec['direct_branches']),
        'literal_words_verified': len(spec['words']),
        'tag_literals_verified': len(spec['strings']),
        'dispatch_tables_verified': len(spec['tables']),
        'semantic_anchors_verified': len(anchors),
        'route': {'uarp_type': '0x11', 'body': 'MTIC', 'acknowledgement_type': '0x12',
                  'registered_callback': '0x8204c', 'platform_handler': '0xd5090',
                  'internal_work_type': '0x16', 'logger_event': '0x105'},
        'runtime_solicitation_or_target_audio_metric_observed': False,
        'firmware_emulated_or_executed': False,
        'device_requests_sent': 0,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
