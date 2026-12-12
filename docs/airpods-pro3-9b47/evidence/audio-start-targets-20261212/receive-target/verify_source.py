#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 ReceiveBuffer active-target evidence, using stdlib only."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
SIZE = 2546848
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def wide_branch(blob, at):
    a, b = struct.unpack_from('<HH', blob, at)
    require(a & 0xf800 == 0xf000 and b & 0xd000 in (0x9000, 0xd000), 'Thumb branch')
    s, j1, j2 = (a >> 10) & 1, (b >> 13) & 1, (b >> 11) & 1
    delta = (s << 24) | ((1 ^ (j1 ^ s)) << 23) | ((1 ^ (j2 ^ s)) << 22)
    delta |= ((a & 0x3ff) << 12) | ((b & 0x7ff) << 1)
    return at + 4 + delta - ((1 << 25) if s else 0)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rkof', required=True, type=Path)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    b = args.rkof.read_bytes()
    require(len(b) == SIZE and hashlib.sha256(b).hexdigest() == SHA, 'pinned RKOF identity')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image'] == {'bytes': SIZE, 'sha256': SHA}, 'spec identity')
    u16 = lambda at: struct.unpack_from('<H', b, at)[0]
    u32 = lambda at: struct.unpack_from('<I', b, at)[0]
    for r in spec['regions'] + spec['data_regions']:
        a,z = int(r['start'],0),int(r['end_exclusive'],0)
        require(hashlib.sha256(b[a:z]).hexdigest() == r['sha256'], r['label'])
    for r in spec['literal_words']:
        require(u32(int(r['offset'],0)) == int(r['value'],0), str(r))
    for r in spec['direct_branches']:
        require(wide_branch(b,int(r['offset'],0)) == int(r['target'],0), str(r))
    for r in spec['anchors']:
        a,x = int(r['offset'],0),bytes.fromhex(r['bytes'])
        require(b[a:a+len(x)] == x,r['label'])
    require(0x9643c+2*u16(0x96450) == 0x9691a,'control0B table entry')
    branch = u16(0x96930)
    require(branch & 0xf800 == 0xe000,'invalid-range short unconditional branch')
    delta = (branch & 0x7ff)*2
    if delta & 0x800: delta -= 0x1000
    require(0x96934+delta == 0x97046,'range diagnostic rejoins active-target tail')
    require(u16(0x112176) == 0x290e,'callback compares target against14')
    branch = u16(0x112178)
    require(branch & 0xff00 == 0xd800,'callback uses unsigned higher')
    require(0x11217c + 2*(branch & 0xff) == 0x112190,'callback accepted dispatch')
    require(u32(0x238fc0+0x30) == 0x11216d,'callback table entry')
    require(0x5c+0x30 == 0x8c,'callback relative field')
    require(u32(0x1121cc) == 0x1121d5,'queued target work callback')
    bindings = {0x238288:0x1055ad,0x23828c:0x1055c5,
                0x237d7c:0x1040c5,0x237d80:0x103ae1,0x237d98:0x103af1,
                0x237db8:0x103b23,0x237e30:0x103f85,
                0x23741c:0xfe2ed,0x238b60:0x10afa9,
                0x23c2e0:0x1347b1,0x23e248:0x12c201}
    for at,v in bindings.items(): require(u32(at)==v,'installed binding '+hex(at))
    selected_rows = {}
    for name,base,trans,state,event,action in (
            ('sync',0x239bb8,0x23a058,18,17,4),
            ('clock',0x2394bc,0x239504,1,3,3)):
        record=base+state*8
        first,n=u16(record),b[record+7]
        rows=[list(b[trans+3*i:trans+3*i+3]) for i in range(first,first+n)]
        matches=[row for row in rows if row[1]==event]
        require(matches==[[action,event,255]],name+' target action only')
        selected_rows[name]={'state':state,'row':matches[0]}
    result={'result':'PASS','image':spec['image'],
            'code_regions':len(spec['regions']),'data_regions':len(spec['data_regions']),
            'bounded_regions':len(spec['regions'])+len(spec['data_regions']),
            'bounded_bytes':sum(int(r['end_exclusive'],0)-int(r['start'],0) for r in spec['regions']+spec['data_regions']),
            'literal_words':len(spec['literal_words']),'direct_branches':len(spec['direct_branches']),
            'instruction_anchors':len(spec['anchors']),
            'host_range_diagnostic_continuation':'0x97046',
            'active_callback_minimum':15,'active_callback_upper_bound':None,
            'selected_action_only_rows':selected_rows}
    out=json.dumps(result,indent=2)+'\n'
    if args.out: args.out.write_text(out)
    else: print(out,end='')


if __name__ == '__main__':
    main()
