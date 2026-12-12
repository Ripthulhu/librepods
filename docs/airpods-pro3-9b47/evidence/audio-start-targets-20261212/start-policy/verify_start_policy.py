#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Standard-library verification of bounded 9B47 START-policy evidence."""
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
    for text in spec['executed_firmware_addresses']:
        at = int(text, 0)
        require(any(int(r['start'], 0) <= at < int(r['end_exclusive'], 0)
                    for r in spec['regions']), 'reached source covered: '+text)

    bindings = {
        0x985c0: 0x20114570, 0x99324: 0x201175f8,
        0xe1ef8: 0x201175f8, 0xe1f08: 0xa0169,
        0xa01b4: 0x201148d4, 0xa01bc: 0x22f3d4, 0xa01c0: 0x200ce9d0,
        0x17d8dc: 0x201148d4, 0x180890: 0x2327bc, 0x180894: 0x200ce9d0,
        0x180898: 0x807ff, 0x18089c: 0x23403c,
        0x2327c4+0x0c: 0xe17f1, 0x2327c4+0x10: 0xe1811,
        0x238fd4: 0x10f599, 0x10f5c0: 0x10fb09, 0x11236c: 0x112371,
        0x111e3c: 0x20114570, 0x111e40: 0x238fc0,
        0x9eebc: 0x233650,
    }
    for at, value in bindings.items(): require(u32(at) == value, 'binding '+hex(at))
    fingerprints = {
        0xe1eda: 'c162',                 # table storage base +0x2c = table +0x0c
        0x9923c: '20304c608c600860',     # table +0x20, application +0
        0x1804a8: '083044f8200f',        # provider vtable plus8
        0x1804dc: 'ec67',               # provider into manager +0x7c
        0x18062e: '8563',               # manager published at registry +0x38
        0x1cbac0: '02464ff48b7090807047',# message id 0x116
        0xa018a: '00209081',            # category and flag bytes zero
        0x807d4: '0a4609790430fef708bc', # message low byte → HSM event
        0xe1804: '20460121',            # grant bool 1
        0xe1810: '08460021',            # reject bool 0
        0x112346: '2923',               # property operation 0x29
        0x10f5a0: '1123',               # create operation 0x11
        0x1d1a50: '94f84520',           # child policy flag +0x45
        0x1d1a5a: '012a7047',           # compare flag with 1
        0xf1d5a: 'ca6831469047',        # provider virtual +0x0c(peer)
        0xf3418: '01680a693146',        # provider virtual +0x10(peer)
        0x11239a: '01f0bf0201f04001',   # property mask 0x40
    }
    for at, value in fingerprints.items():
        require(b[at:at+len(bytes.fromhex(value))] == bytes.fromhex(value), 'fingerprint '+hex(at))
    require(0x77c50 + 2*u16(0x77c50+2*(5-1)) == 0x77c80, 'application event5')
    require(0x77c50 + 2*u16(0x77c50+2*(6-1)) == 0x77e04, 'application event6')
    require(0x77c50 + 2*u16(0x77c50+2*(7-1)) == 0x77e4e, 'application event7')
    require(tuple(u32(0x23403c+4*i) for i in range(3)) == (0x233664,0x233904,0xf1df5),
            'policy manager descriptor')
    require(tuple(u32(0x233650+4*i) for i in range(3)) == (0x233564,0x2335ec,0xf19d1),
            'policy child descriptor')
    require(b[0x233650+0x12] == 1, 'child initial state1')
    require(b[0x23403c+0x13] == b[0x233650+0x13] == 0, 'unguarded table declarations')

    def decode(base, trans, count):
        records = []
        for state in range(count):
            at = base+8*state
            first, entry, exit, parent, child, depth, num = struct.unpack_from('<H6B',b,at)
            records.append({'state':state,'record':hex(at),'first_transition':first,
                            'entry':entry,'exit':exit,'parent':parent,'child':child,'depth':depth,
                            'rows':[list(b[trans+3*j:trans+3*j+3]) for j in range(first,first+num)]})
        return records
    manager = decode(0x233664,0x233904,84)
    child = decode(0x233564,0x2335ec,17)
    require(manager == spec['manager_states'] and child == spec['child_states'], 'decoded state records')
    require(spec['transition_row_order'] == ['action','event','target'], 'row interpretation')
    require([11,22,12] in manager[8]['rows'], 'manager state8 request22 routes action11 to state12')
    require([23,22,255] in manager[12]['rows'] and manager[13]['parent'] == 12,
            'manager state13 inherits request22 rejection action23')
    require([40,85,17] in manager[16]['rows'], 'manager state16 event85 construction action40')
    require(child[1]['entry'] == 8, 'child initial entry action8')
    require(0xf1e0e+2*u16(0xf1e0e+2*23) == 0xf2456, 'manager action23 branch')
    require(0xf1e0e+2*u16(0xf1e0e+2*40) == 0xf21ce, 'manager action40 branch')
    require(0xf19e6+2*u16(0xf19e6+2*8) == 0xf1ad2, 'child action8 branch')
    require(0xf1ae0+2*b[0xf1ae0] == 0xf1ae6, 'child action8 category0')
    require(0xf2476+2*u16(0xf2476) == 0xf2482, 'manager action23 category0')

    report = {'image':spec['image'],'result':'pass',
              'code_regions':len(spec['regions']),
              'code_bytes':sum(int(r['end_exclusive'],0)-int(r['start'],0) for r in spec['regions']),
              'data_regions':len(spec['data_regions']),
              'data_bytes':sum(int(r['end_exclusive'],0)-int(r['start'],0) for r in spec['data_regions']),
              'direct_branches':len(spec['direct_branches']),
              'literal_words':len(spec['literal_words']),
              'reached_source_addresses_covered':len(spec['executed_firmware_addresses']),
              'bindings':{'START_policy_callback':'0xa0168','policy_request':'0x116',
                          'manager_descriptor':'0x23403c','grant_method':'0xe17f0',
                          'reject_method':'0xe1810','audio_create_work':'0x11',
                          'audio_create_callback':'0x10fb08'},
              'closed_boundaries':[
                  'Enabled policy initializer and installed START callback build policy request 0x116.',
                  'Selected manager state13 inherits action23 and routes category0 to the installed reject method.',
                  'Installed grant/reject methods create application events6/7; selected grant creates audio work0x11.'
              ],
              'remaining_boundaries':[
                  'General policy-state reachability and complete arbitration selecting grant.',
                  'Static child-construction/grant route is not an executed policy approval in this package.',
                  'Audio scheduler, create callback, stream start, and tracker setup/reset.',
                  'Response construction/transmission, device state, concurrency and hardware behavior.'
              ]}
    rendered = json.dumps(report,indent=2)+'\n'
    if args.out: args.out.write_text(rendered)
    else: print(rendered,end='')


if __name__ == '__main__': main()
