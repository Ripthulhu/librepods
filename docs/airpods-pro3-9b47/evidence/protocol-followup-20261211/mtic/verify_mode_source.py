#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 mode-writer and receiver-proxy identity evidence.

Standard library only. Requires the original firmware; no device access.
This verifies the pinned source bytes and documented binding/switch arithmetic.
The separate Unicorn replay executes the callback and isolated copy block.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    data = args.rkof.read_bytes()
    assert len(data) == SIZE, 'wrong RKOF length'
    assert hashlib.sha256(data).hexdigest() == SHA, 'wrong RKOF SHA-256'
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    assert spec['image'] == {'bytes': SIZE, 'sha256': SHA}
    for region in spec['regions']:
        lo, hi = int(region['start'], 0), int(region['end_exclusive'], 0)
        assert 0 <= lo < hi <= len(data)
        assert hashlib.sha256(data[lo:hi]).hexdigest() == region['sha256'], region['label']
    for word in spec['words']:
        assert struct.unpack_from('<I', data, int(word['offset'], 0))[0] == int(word['value'], 0), word['label']
    for anchor in spec['anchors']:
        offset, raw = int(anchor['offset'], 0), bytes.fromhex(anchor['hex'])
        assert data[offset:offset + len(raw)] == raw, anchor['meaning']
    for string in spec['strings']:
        offset, raw = int(string['offset'], 0), string['text'].encode() + b'\0'
        assert data[offset:offset + len(raw)] == raw, string['text']

    # TBB targets use PC after the 4-byte TBB instruction, then byte*2.
    targets = [0x10a7da + 2 * value for value in data[0x10a7da:0x10a7e0]]
    assert targets == [0x10a7e0, 0x10a7f0, 0x10a7e8, 0x10a7ec, 0x10a7e4, 0x10a874]
    assert 0x23c198 + 0x1c0 == 0x23c358
    assert 0x23c198 + 0x1c4 == 0x23c35c
    assert 0x23cf64 + 8 + 0x48 == 0x23cfb4
    assert 0x23cff8 + 8 + 0x48 == 0x23d048
    assert 0x64756c6c + 8 == 0x64756c74
    result = {
        'verified': True, 'image_sha256': SHA,
        'verified_regions': len(spec['regions']),
        'verified_words': len(spec['words']),
        'verified_anchors': len(spec['anchors']),
        'verified_strings': len(spec['strings']),
        'request_type_1_through_6_targets': [hex(v) for v in targets],
        'mode4': {'component': '0x64756c6c', 'proxy': 'UllaRxClientMgrProxy.cpp'},
        'mode5': {'component': '0x64756c74', 'proxy': 'UllaLiteRxClientMgrProxy.cpp'},
        'scope': 'source writer/binding proof, not successful live graph application or MTIC delivery',
    }
    text = json.dumps(result, indent=2) + '\n'
    if args.out:
        args.out.write_text(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
