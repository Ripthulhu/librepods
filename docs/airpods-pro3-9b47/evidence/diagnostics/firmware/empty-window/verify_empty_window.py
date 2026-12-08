#!/usr/bin/env python3
"""Bounded reset/input proof supporting the new capture's unupdated extrema.

No device traffic. Read-only firmware, with proof outputs only in --out.
Optional disassembly requires Capstone; other verification uses stdlib only.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

SHA = '5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'
REGIONS = [
    ('Constructor establishes r6=algorithm+0x524',0x3920,0x3928),
    ('Constructor initializes A/B and ratio seed fields',0x3a06,0x3a56),
    ('Collection start zeros moments and resets extrema',0x2a12,0x2ac8),
    ('Memset helper also sets r5=0',0x2fa7a,0x2fa80),
    ('Optical collection gate, admission and min/max updates',0x1dfe,0x1ece),
    ('Ratio clamp and min/max updates',0x2292,0x22f6),
    ('Flush acceleration mean and n<2 SD path',0x2ac8,0x2b56),
    ('Flush optical extrema and retained B moments',0x2b56,0x2bb8),
]
LITERALS = {0x3c78:-100.,0x3c7c:24565.,0x3c80:-200.,0x3c84:200.}
ANCHORS = {
    0x3924:'04f22456',
    0x3a06:'9d49c6f8a403c6f89c03c6f89403c6f88c03c6f88403c6f87c039548c6f8d813c6f8d013c6f8c813c6f8c013',
    0x3a32:'9449c6f8dc03c6f8d403c6f8cc03c6f8c4038e48c6f8f413c6f8ec13c6f8f803c6f8f003',
    0x2a8c:'d4f8e408c4f8b818d4f81419c4f8ec08d4f8e808c4f81c19c4f8f008d4f8f408c4f8fc08d4f8f808c4f80009',
    0x2abe:'d4f81009c4f81809',
    0x2fa7a:'0025',
    0x1dfe:'9af82009012840f07782',
    0x1e66:'2cf028fe48bf80ed000a',
    0x1e74:'2cf021fec8bf80ed000a',
    0x1eae:'2cf004fe48bf80ed000a',
    0x1ebc:'2cf0fdfdc8bf80ed000a',
    0x22d6:'2cf0f0fb48bf80ed000a',
    0x22e4:'2cf0e9fbc8bf80ed000a',
}

def sha(b):return hashlib.sha256(b).hexdigest()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware',type=Path,required=True)
    p.add_argument('--statistics',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--disassemble',action='store_true')
    a=p.parse_args()
    b=a.firmware.read_bytes()
    assert sha(b)==SHA and len(b)==238176
    for at,v in LITERALS.items():assert struct.unpack_from('<f',b,at)[0]==v
    for at,h in ANCHORS.items():
        value=bytes.fromhex(h)
        assert b[at:at+len(value)]==value,hex(at)
    s=json.loads(a.statistics.read_text())
    vals={x['name']:x['value'] for x in s['ied_intervals'][0]['fields']}
    for prefix in ('channel_a','channel_b'):
        assert vals[prefix+'_minimum']==24565 and vals[prefix+'_maximum']==-100
    assert vals['ratio_a_over_b_minimum']==200 and vals['ratio_a_over_b_maximum']==-200
    result={
        'firmware_sha256':SHA,'byte_anchors_passed':len(ANCHORS),'literal_words_passed':len(LITERALS),
        'constructor_base_register':'r6=algorithm+0x524 from0x3924',
        'seed_flow':[
            {'channel':'A minimum','literal':24565.,'bound_offset':'0x8e4','tracker_offset':'0x8ec','report_offset':3},
            {'channel':'A maximum','literal':-100.,'bound_offset':'0x8e8','tracker_offset':'0x8f0','report_offset':7},
            {'channel':'B minimum','literal':24565.,'bound_offset':'0x8f4','tracker_offset':'0x8fc','report_offset':19},
            {'channel':'B maximum','literal':-100.,'bound_offset':'0x8f8','tracker_offset':'0x900','report_offset':23},
            {'channel':'ratio minimum','literal':200.,'bound_offset':'0x910','tracker_offset':'0x918','report_offset':59},
            {'channel':'ratio maximum','literal':-200.,'bound_offset':'0x914','tracker_offset':'0x91c','report_offset':63},
        ],
        'accepted_optical_update_proof':{
            'collection_gate':'algorithm+0x920==1 at0x1dfe',
            'paired_input_admission':'both channel checks precede0x1e50',
            'a_extrema_update':'0x1e54–0x1e7a',
            'a_running_moments':'0x1e7e–0x1e82 ->0x590a',
            'b_extrema_update':'0x1e92–0x1ec2',
            'b_running_moments':'0x1ec6–0x1eca ->0x590a',
            'ratio_extrema_and_moments':'0x2292–0x22f2',
            'interpretation':'finite inverted seed extrema mean no accepted fresh optical updates in the returned collection state',
        },
        'limits':[
            'This identifies unupdated collection trackers, not the physical reason for missing accepted inputs.',
            'The reviewed collection gate does not by itself prove a TABLETOP-to-hardware-source shutdown policy.',
            'B moments are deliberately outside E9 moment resets and can contain earlier collections.',
            'The wire has no sample counts; zero acceleration mean/SD does not establish an exact sample count.',
            'Population SD is emitted as0when n<2; a zero value is not proof of motionlessness.',
        ],
        'regions':[{'label':label,'start':hex(start),'end_exclusive':hex(end),'sha256':sha(b[start:end])} for label,start,end in REGIONS],
    }
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'empty-window-proof.json').write_text(json.dumps(result,indent=2)+'\n')
    if a.disassemble:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN)
        with (a.out/'bounded-empty-window-proof.txt').open('w') as f:
            f.write('RTPF SHA256 '+SHA+'\nOffsets are file offsets.\n')
            for label,start,end in REGIONS:
                f.write(f'\n{label}: {start:#x}..{end:#x}\n')
                ins=list(md.disasm(b[start:end],start))
                assert sum(len(i.bytes) for i in ins)==end-start,label
                for i in ins:f.write(f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:12} {i.op_str}\n')
            f.write('\nConstructor seed literals (data):\n')
            for at,v in LITERALS.items():f.write(f'{at:08x}: {b[at:at+4].hex()} float32 {v}\n')
    print(json.dumps({'all_passed':True,'byte_anchors':len(ANCHORS),'literals':len(LITERALS)}))

if __name__=='__main__':main()
