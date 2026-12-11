#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic replay of pinned RTPF report-header adjustable clock.

All clock and conversion instructions execute from the original private image.
Only MMIO counter values are synthetic. No live hardware, sensor timebase,
or physical-unit/clock-synchronization claim.
"""
import argparse,hashlib,json,struct
from pathlib import Path
from unicorn import Uc,UC_ARCH_ARM,UC_MODE_THUMB,UC_MODE_MCLASS
from unicorn.arm_const import *
SHA='5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'
OBJ=0x20a00700;MMIO=0x44080000;STACK=0x2100e000;STOP=0x2100f100
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3]

def replay(b):
 u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
 u.mem_map(0,0x40000);u.mem_write(0,b)
 u.mem_map(0x20a00000,0x60000);u.mem_write(0x20a00000,b[0x38000:])
 u.mem_map(0x21000000,0x10000);u.mem_write(STOP,b'\x70\x47')
 u.mem_map(MMIO,0x1000)
 def w(a,v):u.mem_write(a,struct.pack('<I',v&0xffffffff))
 def pair(a,v):u.mem_write(a,struct.pack('<Q',v&0xffffffffffffffff))
 def q(a):return struct.unpack('<Q',u.mem_read(a,8))[0]
 def byte(a):return u.mem_read(a,1)[0]
 def call(pc,args=()):
  for reg in REGS:u.reg_write(reg,0)
  for reg,v in zip(REGS,args):u.reg_write(reg,v)
  u.reg_write(UC_ARM_REG_SP,STACK);u.reg_write(UC_ARM_REG_LR,STOP|1)
  u.emu_start(pc|1,STOP,count=10000)
  assert u.reg_read(UC_ARM_REG_PC)==STOP,(hex(pc),hex(u.reg_read(UC_ARM_REG_PC)))
  return u.reg_read(UC_ARM_REG_R0)|(u.reg_read(UC_ARM_REG_R1)<<32)
 def raw(v):pair(MMIO+8,v)
 def read():return call(0x27aa8) # Neo driver adapter -> real clock vtable path
 def state():return {'offset_magnitude':q(OBJ+0x30),'subtract':byte(OBJ+0x54)&1,'backward_hold_enabled':byte(OBJ+0x55)&1,'held_time':q(OBJ+0x40),'hold_raw_start':q(OBJ+0x48)}
 cases=[]
 raw(0xabcd123489abcdef)
 out=read();assert out==0x123489abcdef
 cases.append({'case':'high_mmio_word_masks_to_16_bits','raw_mmio_u64':'0xabcd123489abcdef','header_value':hex(out)})
 raw(2000);pair(OBJ+0x30,123);u.mem_write(OBJ+0x54,b'\x00')
 assert read()==2123
 u.mem_write(OBJ+0x54,b'\x01');assert read()==1877
 cases.append({'case':'signed_offset','raw':2000,'offset_magnitude':123,'add_result':2123,'subtract_result':1877})
 call(0xefa4,[OBJ,3,0,0]);assert q(OBJ+0x30)==0 and byte(OBJ+0x55)==0
 call(0xf094,[OBJ,0,1000,0]);out=read();assert out==1000
 cases.append({'case':'backward_set_without_hold','raw':2000,'requested':1000,'immediate_read':out,'state':state()})
 call(0xefa4,[OBJ,3,0,0]);call(0xefa4,[OBJ,0x3e,1,0])
 call(0xf094,[OBJ,0,1000,0]);heldstate=state()
 readings=[]
 for r,expected in [(2000,2000),(2999,2000),(3000,2000),(3001,2001),(3100,2100)]:
  raw(r);out=read();assert out==expected,(r,out,expected)
  readings.append({'raw':r,'returned':out})
 cases.append({'case':'optional_backward_set_holds_until_raw_elapsed_exceeds_gap','requested':1000,'initial_state':heldstate,'readings':readings,'final_state':state()})
 call(0xefa4,[OBJ,3,0,0]);assert read()==3100
 cases.append({'case':'operation3_clears_adjustment_and_hold','raw':3100,'returned':read(),'state':state()})
 # Exercise both frequency-based conversion methods. Their numerical factors
 # are proved here; the meaning of raw SCM metadata remains open.
 w(OBJ+0x18,2000000);w(OBJ+0x50,0)
 a=call(0xf184,[OBJ,0,1000000,0]);c=call(0xf1a8,[OBJ,0,500000,0])
 assert a==500000 and c==1000000,(a,c)
 cases.append({'case':'reciprocal_frequency_scale_methods','frequency_field':2000000,'slot18_input':1000000,'slot18_result':a,'slot1c_input':500000,'slot1c_result':c})
 return cases

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rtpf',type=Path,required=True);p.add_argument('--out',type=Path)
 a=p.parse_args();b=a.rtpf.read_bytes();assert len(b)==238176;assert hashlib.sha256(b).hexdigest()==SHA
 result={'pass':True,'image_sha256':SHA,'kind':'synthetic bounded machine-code replay; MMIO supplied by harness; no firmware service stubs','cases':replay(b),
 'limits':['Clock configuration/counter values and adjustment requests in these cases are synthetic, not an observed device session.',
 'No evidence here ties the SCM receive-ring metadata to this adjusted header clock or establishes gesture latency.',
 'The high MMIO word mask proves the software read retains 48 bits; it does not prove a specific hardware wrap/reset policy.']}
 s=json.dumps(result,indent=2)+'\n'
 if a.out:a.out.write_text(s)
 else:print(s,end='')
if __name__=='__main__':main()
