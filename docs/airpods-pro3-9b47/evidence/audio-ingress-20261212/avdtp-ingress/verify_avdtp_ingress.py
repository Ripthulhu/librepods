#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Standard-library verification of bounded 9B47 AVDTP ingress evidence."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848


def require(condition, label):
    if not condition: raise AssertionError(label)


def branch_target(blob, at):
    a, b = struct.unpack_from('<HH', blob, at)
    require(a & 0xf800 == 0xf000 and b & 0xd000 in (0x9000, 0xd000), 'Thumb branch encoding')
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
    for row in spec['regions'] + spec['data_regions']:
        a, z = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(hashlib.sha256(b[a:z]).hexdigest() == row['sha256'], row['label'])
    for row in spec['literal_words']:
        require(u32(int(row['offset'], 0)) == int(row['value'], 0), str(row))
    for row in spec['direct_branches']:
        require(branch_target(b, int(row['offset'], 0)) == int(row['target'], 0), str(row))

    require(u32(0x26dc60) == 0x20000000 and u32(0x26dc68) == 0x260000
            and u32(0x26dc6c) == 0xdc28, 'DATA mapping descriptor')
    require(0x260000 + (0x200029a4 - 0x20000000) == 0x2629a4,
            'core callback initialized-RAM/file mapping')
    bindings = {
        0x98638: 0x20114380, 0x99620: 0x4f611, 0x99624: 0x200029a4,
        0x4f638: 0x4f645, 0x111e3c: 0x20114570, 0x111e40: 0x238fc0,
        0x238fd4: 0x10f599, 0x238fe0: 0x10f625, 0x10f64c: 0x10f9fd,
        0x111628: 0x20074bc0, 0x111638: 0x238260,
        0x238268+0x1c: 0x105571, 0x238268+0x20: 0x1055ad,
        0x111f28: 0x237d64, 0x237d6c+0x48: 0x103aff,
        0x237d6c+0xc4: 0x103f85,
    }
    for at, value in bindings.items(): require(u32(at) == value, 'binding '+hex(at))
    require(b[0x1d14fc:0x1d1500] == bytes.fromhex('08302860'), 'stream-list installs vtable plus8')
    require(b[0x111ebe:0x111ec2] == bytes.fromhex('08302060'), 'A2DP installs vtable plus8')
    require(b[0x1ca1e2:0x1ca1ec] == bytes.fromhex('02464ff4817090807047'), 'message102 constructor')
    require(b[0x807d4:0x807de] == bytes.fromhex('0a4609790430fef708bc'), 'low-byte event adapter')
    for at, word in {0x50336:0x6b03, 0x50402:0x6a84,
                     0x50628:0x6b83, 0x5076e:0x6d42}.items():
        require(u16(at) == word, 'core callback slot load '+hex(at))

    wire = []
    for signal, name, branch, handler, slot, callback in (
            (7, 'Start', 0x4f94c, 0x501b4, 0x30, 0x76b04),
            (8, 'Close', 0x4f944, 0x50350, 0x28, 0x76a48),
            (9, 'Suspend', 0x4f954, 0x50488, 0x38, 0x76c68),
            (10, 'Abort', 0x4f928, 0x50698, 0x54, 0x76f40)):
        require(0x4f8d8 + 2*b[0x4f8d8+signal-1] == branch, name+' signal switch')
        op = u16(branch)
        require(op >> 11 == 9 and (op >> 8) & 7 == 6, 'selected Thumb LDR r6 literal')
        literal = ((branch+4) & ~3) + 4*(op & 255)
        require(u32(literal) == handler | 1, name+' handler pointer')
        require(u32(0x2629a4+slot) == callback | 1, name+' installed callback pointer')
        wire.append({'signal':signal,'name':name,'handler':hex(handler),
                     'callback_slot':hex(slot),'installed_callback':hex(callback)})
    require(0x77c50 + 2*u16(0x77c50+2*(5-1)) == 0x77c80, 'application Start event5')
    require(0x77c50 + 2*u16(0x77c50+2*(6-1)) == 0x77e04, 'application Start event6 continuation')
    require(0x77ade + 2*b[0x77ade+4] == 0x77b18, 'cleanup application state4 branch')

    def decode(base, trans, count):
        records = []
        for state in range(count):
            at = base+8*state
            first, entry, exit, parent, child, depth, num = struct.unpack_from('<H6B',b,at)
            records.append({'state':state,'record':hex(at),'first_transition':first,
                            'entry':entry,'exit':exit,'parent':parent,'child':child,'depth':depth,
                            'rows':[list(b[trans+3*j:trans+3*j+3]) for j in range(first,first+num)]})
        return records
    require(tuple(u32(0x23b330+4*i) for i in range(3)) == (0x23b31c,0x23b324,0x1161ad),
            'stream-list descriptor')
    require(tuple(u32(0x23b308+4*i) for i in range(3)) == (0x23b0dc,0x23b224,0x115e85),
            'shared-stream descriptor')
    require(b[0x23b330+0x13] == 0 and b[0x23b308+0x13] == 0, 'unguarded table declarations')
    ls = decode(0x23b31c,0x23b324,1)
    ss = decode(0x23b0dc,0x23b224,41)
    require(ls == spec['stream_list_states'] and ss == spec['shared_stream_states'], 'decoded table records')
    require(ls[0]['rows'] == [[0,0,255],[1,1,255],[2,2,255]], 'list event2 action2 without transition')
    require([5,2,27] in ss[24]['rows'], 'shared-stream state24 stop row')
    require([255,29,29] in ss[27]['rows'] and [255,30,29] in ss[27]['rows'], 'state27 completion rows')
    require(ss[29]['child'] == 30 and ss[30]['parent'] == 29, 'teardown29 default30')
    require([255,2,39] in ss[5]['rows'] and ss[39]['entry'] == 38, 'earlier stream stop can directly enter late sync stop')
    require(0x115e96 + 2*u16(0x115e96+5*2) == 0x1160a0, 'shared-stream transition action5')
    require(0x115e96 + 2*u16(0x115e96+38*2) == 0x116120, 'shared-stream late action38')
    stop_rows = [{'state':r['state'],'rows':[x for x in r['rows'] if x[1]==2]}
                 for r in ss if any(x[1]==2 for x in r['rows'])]
    report = {'image':spec['image'],'result':'pass',
              'code_regions':len(spec['regions']),
              'code_bytes':sum(int(r['end_exclusive'],0)-int(r['start'],0) for r in spec['regions']),
              'data_regions':len(spec['data_regions']),
              'data_bytes':sum(int(r['end_exclusive'],0)-int(r['start'],0) for r in spec['data_regions']),
              'direct_branches':len(spec['direct_branches']),
              'literal_words':len(spec['literal_words']),
              'wire_dispatch':wire,'shared_stream_event2_declarations':stop_rows,
              'closed_boundary':'registered PSM19 receive parser to installed app callbacks; selected cleanup to audio work, list message102 and shared-stream message102/event2',
              'remaining_boundaries':[
                  'Complete transport, connection setup, fragmentation, and production object reachability.',
                  'Start policy callback identity/approval path; no Start-to-internal-resume equivalence.',
                  'Response transmission, media-channel shutdown and asynchronous teardown completion.',
                  'Stream-state action effects and optional HSM observer side effects are outside the table replay.'
              ]}
    rendered = json.dumps(report,indent=2)+'\n'
    if args.out: args.out.write_text(rendered)
    else: print(rendered,end='')


if __name__ == '__main__': main()
