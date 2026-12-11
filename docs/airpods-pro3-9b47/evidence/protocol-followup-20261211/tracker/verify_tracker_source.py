#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded tracker proof against the exact private 9B47 RKOF image.

Standard library only. Does not read a device or access the network.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    raw = a.rkof.read_bytes()
    image = spec['image']
    assert len(raw) == image['bytes']
    assert hashlib.sha256(raw).hexdigest() == image['sha256']
    for r in spec['regions']:
        value = raw[r['start']:r['end']]
        assert value.hex() == r['hex'], r['name']
        assert hashlib.sha256(value).hexdigest() == r['sha256'], r['name']
    for w in spec['words']:
        assert struct.unpack_from('<I', raw, w['offset'])[0] == w['u32'], w['name']
    for s in spec['strings']:
        expected = s['text'].encode() + b'\0'
        assert raw[s['offset']:s['offset'] + len(expected)] == expected, s['text']
    result = {'status': 'pass', 'image_sha256': image['sha256'],
              'bounded_regions': len(spec['regions']),
              'binding_words': len(spec['words']), 'strings': len(spec['strings']),
              'scope': 'source bytes and bindings; not live behavior or closed-loop convergence'}
    text = json.dumps(result, indent=2) + '\n'
    if a.out:
        a.out.write_text(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
