#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 logging-control and audio-provider peer-gate evidence.

Standard library only. Reads the original RKOF image without modifying or
executing it. No network, Bluetooth access, device commands, or gate overrides.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
RKOF_SIZE = 2546848
RKOF_SHA256 = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def direct_thumb_target(data, offset):
    h1, h2 = struct.unpack_from('<HH', data, offset)
    require(h1 & 0xf800 == 0xf000, 'not a supported Thumb-2 branch')
    require(h2 & 0xd000 in (0x9000, 0xd000), 'not unconditional B.W/BL')
    sign = (h1 >> 10) & 1
    i1 = 1 ^ (((h2 >> 13) & 1) ^ sign)
    i2 = 1 ^ (((h2 >> 11) & 1) ^ sign)
    delta = (sign << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3ff) << 12) | ((h2 & 0x7ff) << 1)
    if sign:
        delta -= 1 << 25
    return offset + 4 + delta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence directory')
    data = args.rkof.read_bytes()
    require(len(data) == RKOF_SIZE, 'wrong RKOF length')
    require(hashlib.sha256(data).hexdigest() == RKOF_SHA256, 'wrong RKOF SHA-256')
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    require(spec['images']['rkof'] == {'bytes': RKOF_SIZE, 'sha256': RKOF_SHA256}, 'image identity specification')
    for row in spec['regions']:
        start, end = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(0 <= start < end <= len(data), 'invalid bounded region')
        raw = data[start:end]
        require(raw.hex() == row['bytes_hex'], row['label'] + ' bytes')
        require(hashlib.sha256(raw).hexdigest() == row['sha256'], row['label'] + ' SHA-256')
    for row in spec['direct_branches']:
        require(direct_thumb_target(data, int(row['at'], 0)) == int(row['target'], 0), 'branch ' + row['at'])
    for row in spec['words']:
        actual, = struct.unpack_from('<I', data, int(row['offset'], 0))
        require(actual == int(row['value'], 0), 'literal word ' + row['offset'])
    for row in spec['strings']:
        expected = row['value'].encode() + b'\0'
        offset = int(row['offset'], 0)
        require(data[offset:offset+len(expected)] == expected, 'string ' + row['value'])
    for row in spec['data_anchors']:
        offset = int(row['offset'], 0)
        raw = bytes.fromhex(row['bytes_hex'])
        require(data[offset:offset+len(raw)] == raw, row['label'])
    for row in spec['tables']:
        base = int(row['base'], 0)
        if row['kind'] == 'tbb':
            for index, expected in enumerate(row['targets']):
                require(base + 2 * data[base+index] == int(expected, 0), row['label'] + ' ' + str(row['first_index']+index))
        elif row['kind'] == 'tbh_entry':
            index = row['index']
            relative, = struct.unpack_from('<H', data, base + 2*index)
            require(base + 2*relative == int(row['target'], 0), row['label'])
        else:
            raise ValueError('unsupported table')
    # Explicit anchors for the semantic distinctions highlighted in FINDINGS.
    anchors = [
        (0x794b0, '98f80440'), # intercept discriminator is body byte four
        (0xc5a14, '1888'),     # copies first two command bytes
        (0xc5a1e, 'd3f80200'), # copies remaining four command bytes
        (0xc5f98, '90b3'),     # production predicate == zero SKIPS command 8
        (0xc5fa2, '0220'),     # command 8 writes limited-logging state two
        (0xc5fde, '0228'),     # command 9 only acts in state two
        (0x1d3f2c, '0020'),    # reset helper passes state zero
        (0xc6418, '0024'),     # no setting + predicate nonzero -> state zero
        (0xc6424, '0124'),     # no setting + predicate zero -> state one
        (0xab4ba, 'c875'),     # peer predicate stored in global byte +0x17
        (0xa76de, '0229'),     # source two alternative
        (0xa76e2, '0129'),     # source one alternative
        (0xa76e8, '4c28'),     # source one vendor 0x004c
        (0xa76f6, 'a0f2ac50'), # source two subtract vendor 0x05ac
        (0xe00ae, '0840'),     # provider gate is AND with boolean pointer
    ]
    for offset, raw_hex in anchors:
        raw = bytes.fromhex(raw_hex)
        require(data[offset:offset+len(raw)] == raw, 'semantic anchor ' + hex(offset))
    # RKOF's own DATA segment maps the initialized gate byte, not a BSS guess.
    va, zero, file_offset, initialized, memory_size, flags, name = struct.unpack_from('<IIIIII8s', data, 0x26dc60)
    require((va, zero, file_offset, initialized, memory_size, flags, name) ==
            (0x20000000, 0, 0x260000, 0xdc28, 0x11a220, 0, b'__DATA\0\0'), 'DATA segment mapping')
    gate_va = 0x2000b37c + 0x17
    require(0 <= gate_va - va < initialized, 'gate is initialized DATA')
    gate_file = file_offset + gate_va - va
    require(gate_file == 0x26b393 and data[gate_file] == 1, 'initialized provider gate value')
    result = {
        'all_passed': True,
        'images_verified': ['rkof'],
        'bounded_regions_verified': len(spec['regions']),
        'bounded_code_bytes_verified': sum(int(r['end_exclusive'], 0)-int(r['start'], 0) for r in spec['regions']),
        'direct_branches_verified': len(spec['direct_branches']),
        'literal_words_verified': len(spec['words']),
        'strings_verified': len(spec['strings']),
        'branch_tables_verified': len(spec['tables']),
        'data_anchors_verified': len(spec['data_anchors']),
        'semantic_anchors_verified': len(anchors),
        'derived_facts': {
            'logging_command_8_case': '0xc5f92',
            'logging_command_9_case': '0xc5fdc',
            'logging_state_setting_name': 'log_stat',
            'audio_provider_gate_initialized_byte': 1,
            'audio_provider_gate_ram': hex(gate_va),
            'audio_provider_gate_file': hex(gate_file),
            'accepted_numeric_peer_source_vendor_pairs': [[1, '0x004c'], [2, '0x05ac']],
            'control_id_9_target': '0x97050',
        },
        'logging_commands_proven_to_activate_current_mtic_audio_metric': False,
        'runtime_peer_identity_or_logging_state_observed': False,
        'firmware_emulated_or_executed': False,
        'device_requests_sent': 0,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
