#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 microphone firmware evidence without device/network access."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

IMAGE_SHA256 = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
IMAGE_BYTES = 2546848
HERE = Path(__file__).resolve().parent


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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    data = args.rkof.read_bytes()
    assert len(data) == IMAGE_BYTES, 'wrong RKOF length'
    assert hashlib.sha256(data).hexdigest() == IMAGE_SHA256, 'wrong RKOF image'
    evidence = json.loads((HERE / 'microphone-evidence.json').read_text())
    assert evidence['image']['sha256'] == IMAGE_SHA256
    assert evidence['image']['bytes'] == IMAGE_BYTES

    for row in evidence['regions']:
        start, end = int(row['start'], 0), int(row['end_exclusive'], 0)
        assert 0 <= start < end <= len(data), row['label']
        region = data[start:end]
        assert region.hex() == row['bytes_hex'], row['label']
        assert hashlib.sha256(region).hexdigest() == row['sha256'], row['label']
    for row in evidence['words']:
        actual = struct.unpack_from('<I', data, int(row['offset'], 0))[0]
        assert actual == int(row['value'], 0), row
    for row in evidence['direct_branches']:
        assert direct_thumb_target(data, int(row['offset'], 0)) == int(row['target'], 0), row
    for row in evidence['strings']:
        offset, expected = int(row['offset'], 0), row['value'].encode() + b'\0'
        assert data[offset:offset + len(expected)] == expected, row

    factory = evidence['tables']['factory']
    base = int(factory['base'], 0)
    assert factory['entry_size'] == 2
    assert [row['index'] for row in factory['entries']] == [8, 9]
    for row in factory['entries']:
        entry = struct.unpack_from('<H', data, base + row['index'] * 2)[0]
        assert entry == int(row['entry'], 0)
        assert base + entry * 2 == int(row['target'], 0)
    translator = evidence['tables']['codec_82']
    base = int(translator['base'], 0)
    entry = data[base + translator['index']]
    assert entry == int(translator['entry'], 0)
    assert base + entry * 2 == int(translator['target'], 0)
    assert data[int(translator['target'], 0):int(translator['target'], 0) + 2] == bytes.fromhex('0522')

    # Independent constant extraction for the constructor/descriptor quantities.
    assert data[0x106312:0x106314] == bytes.fromhex('0420')  # MOVS r0, #4
    assert data[0x108698:0x10869a] == bytes.fromhex('4e20')  # MOVS r0, #78
    assert data[0x10c07e:0x10c080] == bytes.fromhex('b421')  # MOVS r1, #180
    assert data[0x10c074:0x10c078] == bytes.fromhex('45f6c051')  # MOVW r1, #24000
    assert data[0x106910:0x106912] == bytes.fromhex('0220')  # HAOS count 2
    assert data[0x106914:0x106916] == bytes.fromhex('ee20')  # HAOS capacity 238
    amp = evidence['observations']['amp']
    assert amp['configured_aus'] == 4 and amp['maximum_au_bytes'] == 78
    assert amp['native_header_bytes'] == 12
    assert amp['native_capacity_bytes'] == 12 + 4 * (5 + 78) == 344
    assert amp['samples_per_au'] == 180 and amp['rate_hz'] == 24000
    assert 4 * 180 * 1000 / 24000 == amp['derived_source_batch_ms'] == 30

    result = {
        'verified': True,
        'image_sha256': IMAGE_SHA256,
        'bounded_regions': len(evidence['regions']),
        'words': len(evidence['words']),
        'direct_branches': len(evidence['direct_branches']),
        'strings': len(evidence['strings']),
        'switch_entries': len(factory['entries']) + 1,
        'amp_aus_per_native_packet': 4,
        'derived_source_audio_ms_per_batch': 30,
        'emulated_or_executed_firmware': False,
        'hardware_requests': 0,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
