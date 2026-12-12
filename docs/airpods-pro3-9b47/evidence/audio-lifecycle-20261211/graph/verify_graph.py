#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the finite 9B47 DSP graph evidence against a private SBD1 image."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
SHA = 'c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf'


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sbd1', required=True, type=Path)
    p.add_argument('--output', type=Path)
    a = p.parse_args()
    b = a.sbd1.read_bytes()
    require(len(b) == 1582080 and hashlib.sha256(b).hexdigest() == SHA, 'pinned SBD1')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image']['sha256'] == SHA, 'spec identity')
    for r in spec['regions']:
        start, end = int(r['start'], 0), int(r['end_exclusive'], 0)
        require(hashlib.sha256(b[start:end]).hexdigest() == r['sha256'], r['label'])
    for r in spec['qwords']:
        require(struct.unpack_from('<Q', b, int(r['at'], 0))[0] == int(r['value'], 0), str(r))
    for r in spec['direct_branches']:
        at = int(r['at'], 0)
        instruction = struct.unpack_from('<I', b, at)[0]
        require(instruction & 0x7c000000 == 0x14000000, 'A64 B/BL '+r['at'])
        delta = instruction & 0x3ffffff
        if delta & 0x2000000:
            delta -= 0x4000000
        require(at + 4*delta == int(r['target'], 0), str(r))
    rank_states = [struct.unpack_from('<I', b, 0x103f64+4*i)[0].to_bytes(4, 'big').decode('ascii')
                   for i in range(8)]
    require(rank_states == ['undf', 'err ', 'idle', 'pw0 ', 'pw1 ', 'pwrd', 'prme', 'runn'], 'rank table')
    # The downward selector deliberately substitutes pwrd when rank-1 would be 6/prme.
    require(b[0x1f4c4:0x1f4d4].hex() == '1f190071884c8e52e80eae721301891a', 'downward prme bypass')
    # Verify the original typed getter/setter layout used by the controlled replay.
    require(b[0x1fcc8:0x1fcd0].hex() == 'f3031f2a140100b9', 'client record update')
    require(b[0x20700:0x20710].hex() == '088940f9e103172ae30316aa00013fd6', 'installed notification slot')
    require(b[0x20a6c:0x20a7c].hex() == '49008052680201918900a072090000b9', 'property64 pointer type and node+40 backing')
    require(b[0xf04a4:0xf04a8].hex() == '080400f9', 'property backing pointer store')
    segments = []
    for at in range(0x182340, 0x1823e0, 32):
        vm, zero, off, size, memsize, flags, name = struct.unpack_from('<6I8s', b, at)
        segments.append({'name': name.rstrip(b'\0').decode(), 'vm': hex(vm),
                         'file_offset': hex(off), 'file_bytes': size, 'memory_bytes': memsize})
    require(b[0x1823e0:0x1823e4] == b'fwsg', 'fwsg footer')
    require(segments[0]['vm'] == '0x1000000' and segments[0]['file_offset'] == '0x0', 'TEXT mapping')
    require(segments[2]['vm'] == '0x114e000' and segments[2]['file_offset'] == '0x130000', 'D1DATA mapping')
    report = {'result': 'PASS', 'source_sha256': SHA, 'bounded_regions': len(spec['regions']),
              'direct_branches': len(spec['direct_branches']), 'qwords': len(spec['qwords']),
              'rank_states': rank_states, 'segments': segments,
              'limits': ['Finite source checks do not establish host pause mapping or live hardware behavior.']}
    encoded = json.dumps(report, indent=2)+'\n'
    if a.output:
        a.output.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
