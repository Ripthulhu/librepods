#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded Device ID SDP -> 9B47 audio-provider peer-gate evidence.

Standard library only. Reads a pinned firmware image and, optionally, the pinned
LibrePods source files. Does not execute firmware, an identity helper, or device
commands. Byte/branch verification does not observe current runtime state.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
RKOF_SIZE = 2546848
RKOF_SHA256 = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
REPO_COMMIT = 'bc556f1111cf98b838dd7d57e4605353ce15517e'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def direct_thumb_target(data, offset):
    first, second = struct.unpack_from('<HH', data, offset)
    require(first & 0xf800 == 0xf000, 'not a supported Thumb-2 branch')
    require(second & 0xd000 in (0x9000, 0xd000), 'not unconditional B.W/BL')
    sign = (first >> 10) & 1
    i1 = 1 ^ (((second >> 13) & 1) ^ sign)
    i2 = 1 ^ (((second >> 11) & 1) ^ sign)
    delta = (sign << 24) | (i1 << 23) | (i2 << 22) | ((first & 0x3ff) << 12) | ((second & 0x7ff) << 1)
    return offset + 4 + delta - ((1 << 25) if sign else 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--repo', type=Path, help='optional repository source tree for exact-file checks')
    parser.add_argument('--out', type=Path, help='optional receipt directory outside this evidence package')
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence directory')
    data = args.rkof.read_bytes()
    require(len(data) == RKOF_SIZE, 'wrong RKOF length')
    require(hashlib.sha256(data).hexdigest() == RKOF_SHA256, 'wrong RKOF SHA-256')
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    require(spec['images']['rkof'] == {'bytes': RKOF_SIZE, 'sha256': RKOF_SHA256}, 'image identity specification')
    require(spec['repository']['commit'] == REPO_COMMIT, 'repository version specification')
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
    for row in spec['tables']:
        base = int(row['base'], 0)
        if row['kind'] == 'raw':
            raw = bytes.fromhex(row['bytes_hex'])
            require(data[base:base+len(raw)] == raw, row['label'])
        elif row['kind'] == 'byte_entry':
            require(data[base+row['index']] == row['value'], row['label'])
        elif row['kind'] == 'tbb_entry':
            require(base + 2*data[base+row['index']] == int(row['target'], 0), row['label'])
        elif row['kind'] == 'tbh_entry':
            relative, = struct.unpack_from('<H', data, base+2*row['index'])
            require(base + 2*relative == int(row['target'], 0), row['label'])
        else:
            raise ValueError('unsupported table')

    anchors = [
        (0xe887e, '41f2fc10'), # UUID starts at 0x11fc
        (0xe8882, '0421'),     # increment four
        (0xe8888, '0844'),     # 0x11fc+4 = 0x1200
        (0x7ec50, '6080'),     # Device ID attr 0201 -> native vendor +2
        (0x7ec78, '2070'),     # Device ID attr 0205 -> native source +0
        (0xe8bee, '80f81090'), # source -> message +0x10
        (0xe8c0e, 'c2f81200'), # vendor/product -> message +0x12
        (0xe8c42, '40f20b10'), # event 0x10b
        (0x807d6, '0979'),     # state dispatcher uses event low byte 0x0b
        (0xf46ec, '01f1100c'), # message field base +0x10
        (0xf46f0, '09f18001'), # destination manager +0x80
        (0xa9ba4, '287a3076'), # completed +8 source -> global +0x18
        (0xa9b86, 'd5f80a10'), # completed +0xa vendor/product
        (0xa9b90, 'c6f81a10'), # global +0x1a vendor/product
        (0xab48e, '00f1280c'), # peer property base +0x28
        (0xab4a4, '94f84110'), # cached byte peer+0x41
        (0xab4aa, '19b9'),     # positive cache skips vendor predicate
        (0xab4ba, 'c875'),     # store result into global +0x17
        (0xa76de, '0229'),     # source two alternative
        (0xa76e2, '0129'),     # source one alternative
        (0xa76e8, '4c28'),     # source one / vendor 004c
        (0xa76f6, 'a0f2ac50'), # source two / vendor 05ac
        (0xe00ae, '0840'),     # boolean pointer AND global gate
    ]
    for at, expected in anchors:
        raw = bytes.fromhex(expected)
        require(data[at:at+len(raw)] == raw, 'semantic anchor ' + hex(at))

    attrs = [0x0201,0x0202,0x0203,0x0205,0xa000,0xa001,0xafff]
    require([struct.unpack_from('<II',data,0x22e3bc+8*i) for i in range(7)] ==
            [(0x20001,a) for a in attrs], 'requested SDP attributes')
    require([struct.unpack_from('<II',data,0x22e3f4+8*i) for i in range(4)] ==
            [(0x20001,a) for a in attrs[:4]], 'fallback SDP attributes')
    require(struct.unpack_from('<I',data,0x2329fc+2*4)[0] == 0, 'SDP class two becomes property zero')
    start, = struct.unpack_from('<H',data,0x234774+5*8)
    count = data[0x234774+5*8+7]
    require(start == 13 and count == 6, 'peer state five transition range')
    require(data[0x2347cc+3*start:0x2347cc+3*start+3] == b'\x07\x0b\xff', 'event/action mapping')

    segment = struct.unpack_from('<IIIIII8s',data,0x26dc60)
    require(segment == (0x20000000,0,0x260000,0xdc28,0x11a220,0,b'__DATA\0\0'), 'DATA segment mapping')
    gate_va = 0x2000b37c+0x17
    gate_file = segment[2] + gate_va-segment[0]
    require(gate_file == 0x26b393 and data[gate_file] == 1, 'initialized provider gate byte')

    excerpt_count = 0
    for row in spec['source_files']:
        raw = None
        if args.repo:
            raw = (args.repo / row['path']).read_bytes()
            require(len(raw) == row['bytes'], row['path'] + ' length')
            require(hashlib.sha256(raw).hexdigest() == row['sha256'], row['path'] + ' source SHA-256')
        for excerpt in row['excerpts']:
            text = excerpt['text']
            require(hashlib.sha256(text.encode()).hexdigest() == excerpt['sha256'], row['path'] + ' stored excerpt SHA-256')
            if raw is not None:
                lines = raw.decode().splitlines(keepends=True)
                require(''.join(lines[excerpt['first_line']-1:excerpt['last_line']]) == text, row['path'] + ' excerpt content')
            excerpt_count += 1

    result = {
        'all_passed': True,
        'images_verified': ['rkof'],
        'bounded_regions_verified': len(spec['regions']),
        'bounded_code_bytes_verified': sum(int(r['end_exclusive'],0)-int(r['start'],0) for r in spec['regions']),
        'direct_branches_verified': len(spec['direct_branches']),
        'literal_words_verified': len(spec['words']),
        'data_and_branch_tables_verified': len(spec['tables']),
        'semantic_anchors_verified': len(anchors),
        'source_excerpt_digests_verified': excerpt_count,
        'repository_source_files_verified': len(spec['source_files']) if args.repo else 0,
        'repository_source_commit_label': REPO_COMMIT,
        'derived_facts': {
            'remote_sdp_service_uuid': '0x1200',
            'vendor_attribute': '0x0201',
            'vendor_source_attribute': '0x0205',
            'accepted_source_vendor_pairs': [[1,'0x004c'],[2,'0x05ac']],
            'existing_android_identity_pair': [1,'0x004c'],
            'audio_provider_gate_ram': hex(gate_va),
            'audio_provider_initialized_gate_byte': 1,
        },
        'runtime_phone_sdp_identity_observed': False,
        'current_audio_provider_gate_observed': False,
        'metric_export_activation_proven_by_identity_alone': False,
        'firmware_emulated_or_executed': False,
        'device_requests_sent': 0,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
