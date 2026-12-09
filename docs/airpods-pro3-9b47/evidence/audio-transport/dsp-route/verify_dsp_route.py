#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 receiver diagnostics -> native MTIC/UARP evidence.

Standard library only. Reads the two supplied firmware images without executing
them. Exact image and bounded-region hashes pin the inspected implementation;
table entries, direct branches and selected instruction constants are checked
independently. The layout calculation is a source-derived model, not emulation
and not proof that an audio-quality row occurred in a live capture.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

if not __debug__:
    raise SystemExit('Verification requires assertions; run Python without -O or -OO.')

HERE = Path(__file__).resolve().parent
IMAGES = {
    'rkof': (2546848, '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'),
    'sbd1': (1582080, 'c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf'),
}


def direct_thumb_target(data, offset):
    h1, h2 = struct.unpack_from('<HH', data, offset)
    assert h1 & 0xf800 == 0xf000, 'not a supported Thumb branch'
    assert h2 & 0xd000 in (0x9000, 0xd000), 'not BL/B.W'
    sign = (h1 >> 10) & 1
    j1, j2 = (h2 >> 13) & 1, (h2 >> 11) & 1
    distance = ((sign << 24) | ((1 ^ (j1 ^ sign)) << 23)
                | ((1 ^ (j2 ^ sign)) << 22) | ((h1 & 0x3ff) << 12)
                | ((h2 & 0x7ff) << 1))
    if sign:
        distance -= 1 << 25
    return offset + 4 + distance


def movz_w(data, offset, register):
    word, = struct.unpack_from('<I', data, offset)
    assert word & 0xffe00000 == 0x52800000
    assert word & 31 == register
    return (word >> 5) & 0xffff


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--sbd1', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence package')
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    images = {}
    for name, (size, sha) in IMAGES.items():
        data = getattr(args, name).read_bytes()
        assert len(data) == size, f'wrong {name} length'
        assert hashlib.sha256(data).hexdigest() == sha, f'wrong {name} identity'
        assert spec['images'][name] == {'bytes': size, 'sha256': sha}
        images[name] = data
    for row in spec['regions']:
        data = images[row['image']]
        start, end = int(row['start'], 0), int(row['end_exclusive'], 0)
        assert 0 <= start < end <= len(data)
        assert hashlib.sha256(data[start:end]).hexdigest() == row['sha256'], row['label']
    data = images['rkof']
    for row in spec['words']:
        actual = struct.unpack_from('<I', data, int(row['offset'], 0))[0]
        assert actual == int(row['value'], 0), row
    for row in spec['thumb_branches']:
        assert direct_thumb_target(data, int(row['offset'], 0)) == int(row['target'], 0), row
    for row in spec['strings']:
        start = int(row['offset'], 0)
        value = row['value'].encode() + b'\0'
        assert data[start:start + len(value)] == value, row

    # Actual SBD1 relative halfword dispatch, followed by decoder MOVZ w1.
    switch = spec['proxy_switch']
    table, base_id, target_base = [int(switch[k], 0) for k in ('table', 'base_id', 'target_base')]
    for row in switch['entries']:
        prop = int(row['proxy'], 0)
        entry = struct.unpack_from('<H', images['sbd1'], table + (prop - base_id) * 2)[0]
        target = target_base + entry * 4
        assert target == int(row['target'], 0)
        assert movz_w(images['sbd1'], target + 8, 1) == int(row['decoder_property'], 0)
    assert movz_w(images['sbd1'], 0xf1e18, 1) == 0x263
    assert movz_w(images['sbd1'], 0xf1e54, 1) == 0x262
    assert movz_w(images['sbd1'], 0x9beb8, 2) == 8

    # Constructor and installed adaptation, not the legacy-looking caller ID.
    anchors = [
        (0x17f0a6, '1121'),             # native logger ID = 0x11
        (0x17f0aa, '4ff4b973'),         # native logger body length = 0x172
        (0xe00c0, '02f11d01'),         # installed adapter reads caller P+0x1d
        (0xe0086, '4ff4b972'),         # copy exactly 0x172 bytes
        (0x8ff28, '1e21'),             # caller's old subtype argument = 0x1e
        (0x8fee2, '1d31'),             # native metric copy destination P+0x1d
        (0x10a8ec, '8260'),            # native record PLC second word +8
        (0x10a8f2, '4160'),            # native record PLC first word +4
        (0x10a8fa, 'c0f81220'),         # native record GAP second word +0x12
        (0x10a8fe, 'c0f80e10'),         # native record GAP first word +0xe
        (0xd1f7c, '0bf15b05'),         # native allocation body+0x5b
        (0xd1f98, 'c6f85680'),         # combined ID/version at native entry+0x56
        (0xd1fbc, '06f15b00'),         # native body destination entry+0x5b
        (0xf8c34, 'a0f10a02'),         # described MTIC length entry length-10
        (0xd4b68, '06eb0900'),         # reader computes entry+requested offset
        (0xd4b6c, '00f10a06'),         # reader skips 10 native bytes
        (0xeeace, 'e06a'),            # inspect optional asset descriptor reader +0x2c
        (0xeeada, '002818bf0146'),     # retain default only when optional reader is zero
        (0x81b5a, '00213822'),        # clear full 0x38-byte descriptor, including +0x2c
        (0xf8b0c, '0021'),            # scheduler zero value
        (0xf8b20, 'c8f82411'),        # descriptor+0x2c = parent+0x124 remains zero
        (0x8fe80, '0a88'),             # assembly event code is halfword
        (0x8fe8a, '44f25313'),         # assembly event code 0x4153
        (0x8fe92, '8978'),             # event subtype byte at +2
        (0x8fe94, '41f00201'),         # OR subtype with 2
        (0x8fe98, '1729'),             # compare to 0x17
        (0x11199e, '4822'),            # native metrics record length 0x48
        (0xd6a34, '00ba7047'),         # REV32 metadata type
    ]
    for at, value in anchors:
        expected = bytes.fromhex(value)
        assert data[at:at + len(expected)] == expected, hex(at)

    version = struct.unpack_from('<H', data, 0x24282c + 2 * 0x11)[0]
    assert version == 1
    combined_type = (0x11 << 16) | version
    assert combined_type == 0x00110001
    assert combined_type.to_bytes(4, 'big').hex() == '00110001'
    obs = spec['observations']
    assert obs['native_metric_id'] == 17
    assert obs['native_metric_version'] == version
    assert obs['metric_body_bytes'] == 370
    assert obs['native_entry_prefix_bytes'] == 91
    assert obs['serialized_entry_skip_bytes'] == 10
    assert obs['mtic_payload_bytes'] == 370 + 91 - 10 == 451
    assert obs['mtic_quality_body_offset'] == 91 - 10 == 81
    assert obs['plc_histogram_offset'] == 81 + 4 == 85
    assert obs['gap_histogram_offset'] == 81 + 14 == 95
    assert obs['copied_histogram_bins'] == 4
    assert obs['reserved_fifth_bin_written_by_callback'] is False
    # Exact event predicate, with no invented semantic event name.
    subtypes = [n for n in range(256) if n | 2 == 0x17]
    assert subtypes == obs['assembly_event_low_byte_variants'] == [0x15, 0x17]

    result = {
        'verified': True,
        'images': spec['images'],
        'bounded_regions': len(spec['regions']),
        'pointer_words': len(spec['words']),
        'direct_thumb_branches': len(spec['thumb_branches']),
        'source_strings': len(spec['strings']),
        'proxy_switch_entries': len(switch['entries']),
        'semantic_instruction_anchors': len(anchors),
        'installed_export_route': 'native MTIC UARP asset',
        'native_metric_id': 17,
        'native_metric_version': 1,
        'combined_metadata_value_hex': '0x00110001',
        'mtic_payload_bytes': 451,
        'plc_histogram_first_four_u16le_offsets': [85, 87, 89, 91],
        'gap_histogram_first_four_u16le_offsets': [95, 97, 99, 101],
        'assembly_event_code': '0x4153',
        'assembly_event_subtypes': ['0x15', '0x17'],
        'lower_aacp_opcode_proven_here': False,
        'live_audio_quality_row_proven_here': False,
        'firmware_executed': False,
        'hardware_requests': 0,
        'layout_is_source_derived_not_emulation': True,
        'assertions_required': True,
        'output_inside_package_rejected': True,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
