#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the bounded 9B47 PLL/ASRC setup-selector source evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    data = a.rkof.read_bytes()
    assert len(data) == SIZE and hashlib.sha256(data).hexdigest() == SHA
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    assert spec['image'] == {'bytes': SIZE, 'sha256': SHA}
    for r in spec['regions']:
        lo, hi = int(r['start'], 0), int(r['end_exclusive'], 0)
        assert 0 <= lo < hi <= len(data)
        assert hashlib.sha256(data[lo:hi]).hexdigest() == r['sha256'], r['label']
    for w in spec['words']:
        assert struct.unpack_from('<I', data, int(w['offset'], 0))[0] == int(w['value'], 0), w['label']
    for x in spec['anchors']:
        off, raw = int(x['offset'], 0), bytes.fromhex(x['hex'])
        assert data[off:off+len(raw)] == raw, x['meaning']
    for x in spec['strings']:
        off, raw = int(x['offset'], 0), x['text'].encode() + b'\0'
        assert data[off:off+len(raw)] == raw, x['text']
    index = 0x200 - 0x1f4
    halfword = struct.unpack_from('<H', data, 0x12c21c + 2*index)[0]
    assert 0x12c21c + 2*halfword == 0x12c56a
    assert 0x23e1fc + 0xa4 == 0x23e2a0
    assert 0x23ffe4 + 0xa4 == 0x240088
    assert 0x23c198 + 0x134 == 0x23c2cc
    assert 0x23c198 + 0xa4 == 0x23c23c  # Distinct eight-byte setter.
    assert 0x6c727330 + 0x1d == 0x6c72734d
    result = {'verified': True, 'image_sha256': SHA,
              'verified_regions': len(spec['regions']),
              'verified_words': len(spec['words']),
              'verified_anchors': len(spec['anchors']),
              'verified_strings': len(spec['strings']),
              'internal_property': '0x200', 'component': 'lrsM / 0x6c72734d',
              'setup_owner': 'HeadsetLRSClientManager',
              'selected_profile': {'0': 'ASRC log branch', '1': 'PLL log branch'},
              'scope': 'one installed producer and setup route; not Game Mode or live audio'}
    text = json.dumps(result, indent=2) + '\n'
    if a.out: a.out.write_text(text)
    else: print(text, end='')


if __name__ == '__main__':
    main()
