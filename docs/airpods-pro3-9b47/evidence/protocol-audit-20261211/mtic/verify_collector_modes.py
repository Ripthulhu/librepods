#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify pinned 9B47 collection-mode branches and cache-copy evidence.

Offline, read-only. Uses Python standard library. Requires the user's original
RKOF image; this package contains no complete firmware or captured telemetry.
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
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    data = a.rkof.read_bytes()
    assert len(data) == SIZE, 'wrong RKOF length'
    assert hashlib.sha256(data).hexdigest() == SHA, 'wrong RKOF SHA-256'
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    assert spec['image'] == {'bytes': SIZE, 'sha256': SHA}
    for r in spec['regions']:
        start, end = int(r['start'], 0), int(r['end_exclusive'], 0)
        assert 0 <= start < end <= len(data)
        assert hashlib.sha256(data[start:end]).hexdigest() == r['sha256'], r['label']
    for r in spec['words']:
        assert struct.unpack_from('<I', data, int(r['offset'], 0))[0] == int(r['value'], 0), r['label']
    for r in spec['anchors']:
        offset = int(r['offset'], 0)
        raw = bytes.fromhex(r['hex'])
        assert data[offset:offset + len(raw)] == raw, r['meaning']

    # These are format arithmetic derived from the verified copy instructions,
    # not a firmware emulator. The separate replay executes those instructions.
    raw4 = [0x10000 + i for i in range(1, 15)]
    raw5 = [0x10001, 0x20002, 0x30003, 0x4ffff, 0x50002]
    mode4 = [raw4[8] & 0xffff, raw4[9] & 0xffff,
             (raw4[10] + raw4[11]) & 0xffff, 0]
    mode5 = [raw5[1] & 0xffff, raw5[2] & 0xffff,
             (raw5[3] + raw5[4]) & 0xffff, 0]
    assert mode4 == [9, 10, 23, 0]
    assert mode5 == [2, 3, 1, 0]
    # Existing DSP-to-MTIC proof establishes native body offset 0x51.
    assert [0x51 + 4 + 2*i for i in range(4)] == [0x55,0x57,0x59,0x5b]
    assert [0x51 + 0xe + 2*i for i in range(4)] == [0x5f,0x61,0x63,0x65]
    result = {
        'image_sha256': SHA,
        'verified_regions': len(spec['regions']),
        'verified_words': len(spec['words']),
        'verified_instruction_anchors': len(spec['anchors']),
        'verified': True,
        'scope': 'static branches/copy proof; no device session or audio-row delivery',
        'source_derived_examples': {'mode4': mode4, 'mode5': mode5},
        'mode4_and_mode5_plc_cache_slots': [0,0,0,0],
        'known_mode_discriminator_in_delivered_record': False,
        'discriminator_limit': 'not established by this pass; absence from the complete record is not proved',
    }
    text = json.dumps(result, indent=2) + '\n'
    if a.out:
        a.out.write_text(text)
    else:
        print(text, end='')

if __name__ == '__main__':
    main()
