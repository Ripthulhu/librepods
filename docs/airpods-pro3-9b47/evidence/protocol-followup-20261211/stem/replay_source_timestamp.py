#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline replay of pinned 9B47 SCM timestamp callback and Mando reuse.

Requires Unicorn 2.1.4 and the original private RTPF image. Synthetic ring data,
not a live device capture. Runs the real decoder and callback instructions;
only ring availability/consumption/ack virtual hardware services are stubbed.
"""
import argparse, hashlib, json, struct
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *
SHA='5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'
SIZE=238176
CTRL=0x21000000;VT=0x21000100;PORT=0x21000200;CFG=0x21000300
FUNCTOR=0x21000400;CTX=0x20a1bdf0;TABLE=0x21000600;DESC=0x21000700
RING=0x21000800;RAW=0x21000900;STACK=0x2101e000
COUNT=0x2100f000;CONSUME=0x2100f010;ACK=0x2100f020;STOP=0x2100f100
REGS=[UC_ARM_REG_R0,UC_ARM_REG_R1,UC_ARM_REG_R2,UC_ARM_REG_R3]

def run(b, high,low):
 u=Uc(UC_ARCH_ARM,UC_MODE_THUMB|UC_MODE_MCLASS)
 u.mem_map(0,0x40000);u.mem_write(0,b)
 u.mem_map(0x20a00000,0x60000)
 u.mem_write(0x20a00000,b[0x38000:])
 u.mem_map(0x21000000,0x20000)
 def w(a,v):u.mem_write(a,struct.pack('<I',v&0xffffffff))
 def rd(a):return struct.unpack('<I',u.mem_read(a,4))[0]
 def ret(v=0):u.reg_write(UC_ARM_REG_R0,v);u.reg_write(UC_ARM_REG_PC,u.reg_read(UC_ARM_REG_LR))
 for addr in [COUNT,CONSUME,ACK,STOP]:u.mem_write(addr,b'\x70\x47')
 for a,v in [(CTRL,VT),(CTRL+0x88,TABLE),(TABLE+4,DESC),(VT+0x24,COUNT|1),(VT+0x28,CONSUME|1),(VT+0x38,ACK|1),
              (PORT,0),(PORT+0xc,CFG),(PORT+0x20,FUNCTOR),(FUNCTOR,0x32300),(FUNCTOR+4,0x25b8b),(FUNCTOR+8,0),(FUNCTOR+0xc,CTX),
              (DESC+0x14,RING),(DESC+0x1c,32),(DESC+0x20,16),(DESC+0x24,0),(DESC+0x28,2),(DESC+0x2c,0),(DESC+0x34,0),
              (RING+4,high),(RING+8,low)]:w(a,v)
 u.mem_write(DESC+0x5d,b'\x04')
 visits=[];services=[]
 def hook(uc,addr,size,_):
  if addr in (0x17d22,0xc938,0xca42,0x25b6a,0x25b8a,0x25ae8):visits.append(hex(addr))
  if addr==COUNT:
   w(uc.reg_read(UC_ARM_REG_R2),2);services.append('available_words=2');ret()
  elif addr==CONSUME:
   services.append('consume_words='+str(uc.reg_read(UC_ARM_REG_R2)));ret()
  elif addr==ACK:services.append('ack');ret()
  elif addr==STOP:uc.emu_stop()
 u.hook_add(UC_HOOK_CODE,hook)
 def call(pc,args=(),extra=()):
  for reg in REGS:u.reg_write(reg,0)
  for reg,v in zip(REGS,args):u.reg_write(reg,v)
  u.reg_write(UC_ARM_REG_SP,STACK);u.reg_write(UC_ARM_REG_LR,STOP|1)
  for i,v in enumerate(extra):w(STACK+4*i,v)
  u.emu_start(pc|1,STOP,count=10000)
  assert u.reg_read(UC_ARM_REG_PC)==STOP,(hex(pc),hex(u.reg_read(UC_ARM_REG_PC)))
 call(0x17d22,[CTRL,1,PORT])
 saved=[rd(CTX+0x50),rd(CTX+0x54)]
 assert saved==[low,high&0x1fffffff],saved
 # The later data-read callback receives a deliberately different timestamp.
 # Its implementation must copy the earlier saved pair instead of these args.
 u.mem_write(RAW,bytes(range(24)))
 call(0x25ae8,[CTX,CTRL,0,RAW],[0x11111111,0x22222222])
 copied=[rd(0x20a2fbf8+0x50),rd(0x20a2fbf8+0x54)]
 assert copied==saved,(saved,copied)
 assert all(x in visits for x in ['0x17d22','0xc938','0xca42','0x25b6a','0x25b8a','0x25ae8'])
 return {'ring_order_words':[hex(high),hex(low)],'context_low_high':[hex(x)for x in saved],
         'later_read_callback_timestamp_low_high':['0x11111111','0x22222222'],
         'shared_mando_low_high':[hex(x)for x in copied],'executed_entries':visits,'stubbed_hardware_services':services}

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rtpf',type=Path,required=True);p.add_argument('--out',type=Path)
 a=p.parse_args();b=a.rtpf.read_bytes();assert len(b)==SIZE;assert hashlib.sha256(b).hexdigest()==SHA
 cases=[run(b,h,l)for h,l in [(0xe1234567,0x89abcdef),(0x20000001,0xffffffff),(0xffffffff,0),(0,0)]]
 report={'pass':True,'image_sha256':SHA,'kind':'synthetic bounded machine-code replay; no live capture','cases':cases,
         'limits':['The ring contents and channel descriptor are synthetic; availability/consume/ack operations are stubs.',
                   'The physical timestamp source, unit and relationship to the report-header clock are not established.',
                   'No claim that 61 retained bits are all significant hardware counter bits.']}
 s=json.dumps(report,indent=2)+'\n'
 if a.out:a.out.write_text(s)
 else:print(s,end='')
if __name__=='__main__':main()
