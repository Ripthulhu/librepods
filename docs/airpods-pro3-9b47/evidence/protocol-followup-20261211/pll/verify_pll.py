#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 PLL setup, conversion and reset evidence.

Python standard library only. Source bytes are read without modification.
This static verifier does not execute firmware or contact hardware.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent


def branch_wide(image, at):
    first,second=struct.unpack_from('<HH',image,at)
    assert first&0xf800==0xf000 and second&0xd000 in (0x9000,0xd000)
    sign=first>>10&1
    i1=1^((second>>13&1)^sign)
    i2=1^((second>>11&1)^sign)
    imm=sign<<24|i1<<23|i2<<22|(first&0x3ff)<<12|(second&0x7ff)<<1
    if sign:imm-=1<<25
    return at+4+imm


def branch_conditional(image, at):
    word,=struct.unpack_from('<H',image,at)
    assert word&0xf000==0xd000
    imm=word&255
    if imm&128:imm-=256
    return word>>8&15,at+4+imm*2


def branch_short(image, at):
    word,=struct.unpack_from('<H',image,at)
    assert word&0xf800==0xe000
    imm=word&0x7ff
    if imm&0x400:imm-=0x800
    return at+4+imm*2


def cbnz(image, at):
    word,=struct.unpack_from('<H',image,at)
    assert word&0xfd00==0xb900
    displacement=((word>>3)&31)*2+((word>>9)&1)*64
    return word&7,at+4+displacement


def mov_imm(image,at,top=False):
    first,second=struct.unpack_from('<HH',image,at)
    assert first&0xfbf0==(0xf2c0 if top else 0xf240) and second&0x8000==0
    return (second>>8)&15,(first&15)<<12|(first>>10&1)<<11|(second>>12&7)<<8|(second&255)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof',type=Path,required=True)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    spec=json.loads((HERE/'proof-spec.json').read_text())
    image=a.rkof.read_bytes()
    assert len(image)==spec['image']['bytes']
    assert hashlib.sha256(image).hexdigest()==spec['image']['sha256']
    for row in spec['regions']:
        start,end=int(row['start'],16),int(row['end_exclusive'],16)
        assert hashlib.sha256(image[start:end]).hexdigest()==row['sha256'],row['label']
    for row in spec['anchors']:
        at=int(row['at'],16);expected=bytes.fromhex(row['bytes'])
        assert image[at:at+len(expected)]==expected,row['label']
    for row in spec['words']:
        assert struct.unpack_from('<I',image,int(row['at'],16))[0]==int(row['value'],16),row
    for row in spec['strings']:
        at=int(row['at'],16)
        expected=row['value'].encode('ascii')+b'\0'
        assert image[at:at+len(expected)]==expected,row
    for row in spec['direct_branches']:
        assert branch_wide(image,int(row['at'],16))==int(row['target'],16),row
    low_reg,low=mov_imm(image,0x62f6)
    high_reg,high=mov_imm(image,0x62fe,top=True)
    assert low_reg==high_reg==6
    reference=low|(high<<16)
    assert reference==40000000
    object_low_reg,object_low=mov_imm(image,0x62da)
    object_high_reg,object_high=mov_imm(image,0x62e2,top=True)
    assert object_low_reg==object_high_reg==5
    object_address=(object_low|(object_high<<16))+0xc
    assert object_address==0x2001126c
    table=0x242158
    slots={0x28:0x161c89,0x34:0x161f09,0x58:0x1663dd,0x60:0x1664d9,
           0x64:0x166571,0x68:0x1665fd,0x6c:0x166651,0x70:0x16669d}
    for offset,pointer in slots.items():assert struct.unpack_from('<I',image,table+offset)[0]==pointer
    assert list(image[0x24214c:0x242150])==[1,16,32,64]
    assert branch_conditional(image,0x1621c2)==(12,0x1621da) # greater than +1
    assert branch_conditional(image,0x1621d0)==(10,0x1621da) # inverse difference >=1
    assert cbnz(image,0x16206a)==(0,0x1620e4) # conversion failure before set fraction
    assert cbnz(image,0x161f20)==(0,0x161f2e) # reset setter failure
    assert branch_short(image,0x161f48)==0x161f28 # failure rejoins constant-zero return
    assert image[0x161f28:0x161f2a].hex()=='0020'
    assert struct.unpack_from('<f',image,0x16644c)[0]==2**24
    assert struct.unpack_from('<f',image,0x16655c)[0]==2**24
    assert struct.unpack_from('<f',image,0x1665e4)[0]==-2**-24
    assert struct.unpack_from('<f',image,0x1665e8)[0]==0
    assert struct.unpack_from('<f',image,0x1665ec)[0]==2**-24
    result={'all_passed':True,'image_sha256':spec['image']['sha256'],
        'bounded_regions':len(spec['regions']),'instruction_anchors':len(spec['anchors']),
        'literal_words':len(spec['words']),'direct_branches':len(spec['direct_branches']),
        'named_strings':len(spec['strings']),
        'bounded_bytes':sum(int(r['end_exclusive'],16)-int(r['start'],16) for r in spec['regions']),
        'bootstrap_reference_frequency_integer':reference,
        'bootstrap_runtime_object':hex(object_address),
        'installed_vtable':'0x242158','installed_method_slots':{hex(k):hex(v) for k,v in slots.items()},
        'output_divider_lookup':[1,16,32,64],
        'finite_fraction_interval':'-1 < f <= 1',
        'range_error':'0xe00002e8','not_initialized_error':'0xe00002d8',
        'reset_failure_rejoins_zero_return':True,
        'fraction_encoding_scale':2**24,
        'dma_prepared_register_address':'0x4246e020',
        'firmware_executed':False,'device_requests':0,
        'limits':['This verifies the selected source evidence, not whole-firmware behavior.',
                  'The companion replay supplies controlled divider accessors and bypasses logging/locks.',
                  'No hardware state, clock convergence, audible cause, host command or pause/reset equivalence is established.']}
    text=json.dumps(result,indent=2)+'\n'
    if a.out:a.out.write_text(text)
    print(text,end='')


if __name__=='__main__':main()
