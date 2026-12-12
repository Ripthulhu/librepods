#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Original 9B47 reporter and installed disable callbacks; no device I/O.

Extends the published lifecycle replay (explicit --lifecycle-dir). The input
image stays unchanged. OS/message allocation/queue and bounded string formatting
are controlled. See FINDINGS.md for the closed and still-open boundaries.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

p=argparse.ArgumentParser(description=__doc__)
p.add_argument('--rkof',type=Path,required=True)
p.add_argument('--lifecycle-dir',type=Path,default=Path(__file__).resolve().parents[2]/'audio-lifecycle-20261211'/'tracker')
p.add_argument('--out',type=Path)
a=p.parse_args()
spec=json.loads((Path(__file__).resolve().parent/'proof-spec.json').read_text())
for filename,pin in spec['baseline_scripts'].items():
 if hashlib.sha256((a.lifecycle_dir/filename).read_bytes()).hexdigest()!=pin:
  raise SystemExit('Baseline replay identity mismatch: '+filename)
sys.path.insert(0,str(a.lifecycle_dir.resolve()))
from replay_routing import RouteReplay,GLOBAL,OWNER
from replay_lifecycle import SHA,OBJ,OUT,REGS,END,STACK
from unicorn.arm_const import *

REPORT_GLOBAL=0x20116A70
REPORT_OBJ=0x20115F10
RING=0x20075E58
CLOCK=0x200742E8
QUEUE=0x201F3000
QUEUE_VT=0x201F3100
QUEUE_SEND=0x2E0300
MESSAGE=0x201F2000
ERROR=0xE00002BC
HANDLE=0x1234

class RecoveryReplay(RouteReplay):
 def __init__(self,blob,**kwargs):
  super().__init__(blob,**kwargs)
  self.callbacks=[]; self.messages=[]; self.notifications=[]; self.report_entries=[]
  self.message_allocations=0
  self.w32(REPORT_GLOBAL+0x14,REPORT_OBJ)
  self.w32(REPORT_OBJ,0x23EC3C)
  self.w32(REPORT_OBJ+4,RING)
  self.w32(REPORT_OBJ+8,20)
  self.w32(REPORT_OBJ+0xC,0)
  self.w32(GLOBAL+0x20,0x12D64D)
  self.w32(GLOBAL+8,0x10B1F5)
  self.w32(GLOBAL+0x28,2)
  self.uc.mem_write(GLOBAL,struct.pack('<H',HANDLE))
  self.w32(0x20114CB8+0x10,CLOCK)
  self.w32(CLOCK+0x1C,QUEUE)
  self.uc.mem_write(CLOCK+0x44,struct.pack('<H',HANDLE))
  self.uc.mem_write(CLOCK+0x48,struct.pack('<H',0x5678))
  self.w32(QUEUE,QUEUE_VT)
  self.w32(QUEUE_VT+0x10,QUEUE_SEND|1)
 def cstring(self,addr,limit=256):
  if not addr:return ''
  return bytes(self.uc.mem_read(addr,limit)).split(b'\0')[0].decode('ascii')
 def ring(self):
  count=self.r32(REPORT_OBJ+0xC); out=[]
  for i in range(min(count,20)):
   slot=RING+48*i
   out.append({'slot':i,'line':self.r32(slot),'error':hex(self.r32(slot+4)),
               'timestamp_words':[hex(self.r32(slot+8)),hex(self.r32(slot+12))],
               'source':self.cstring(slot+16,32)})
  return out
 def hook(self,uc,pc,size,data):
  # The real logger, ring arithmetic and atomic counter are executed. This is
  # only the snprintf('%s') formatting boundary, and does not control recovery.
  if pc==0x1A1D1E:
   dest,n,fmt,src=[uc.reg_read(r) for r in REGS]
   assert self.cstring(fmt)=='%s' and n==32
   raw=self.cstring(src).encode('ascii')
   uc.mem_write(dest,raw[:n-1]+b'\0'); self.ret(len(raw)); return
  if pc==0x12D658:
   self.jump(0x12D670); return # diagnostic formatting only; r4 already saved
  if pc==0xFCBD0:
   self.message_allocations+=1
   msg=MESSAGE+0x40*self.message_allocations
   uc.mem_write(msg,b'\0'*0x40)
   self.ret(msg); return
  if pc==QUEUE_SEND:
   q,recipient,msg=[uc.reg_read(r) for r in REGS[:3]]
   assert q==QUEUE and recipient==CLOCK
   raw=bytes(uc.mem_read(msg,12))
   self.messages.append({'address':hex(msg),'recipient':hex(recipient),'bytes':raw.hex(),
                         'type':hex(struct.unpack_from('<H',raw,4)[0]),
                         'u16_at_6':hex(struct.unpack_from('<H',raw,6)[0]),
                         'u32_at_8':hex(struct.unpack_from('<I',raw,8)[0]),
                         'count_at_send':self.r32(GLOBAL+0x28),
                         'request_type_at_send':self.r32(GLOBAL+0x18),
                         'tracker_state_at_send':self.snapshot()['state']})
   self.ret(); return
  if pc==0xFE334:
   # Stops at the existing subscriber notification API, outside this closure.
   obj,code,handle=[uc.reg_read(r) for r in REGS[:3]]
   self.notifications.append({'object':hex(obj),'code':code,'handle':hex(handle)})
   self.ret(); return
  if pc==0x2456C:
   raise AssertionError('unexpected firmware assertion')
  if pc==0x12D64C:
   self.callbacks.append({'callback':hex(pc),'context':hex(uc.reg_read(UC_ARM_REG_R0)),
                         'count_before':self.r32(GLOBAL+0x28),
                         'request_type':self.r32(GLOBAL+0x18),
                         'tracker_state':self.snapshot()['state']})
  if pc==0x132D10:
   self.report_entries.append({'source':self.cstring(uc.reg_read(UC_ARM_REG_R0)),
                              'line':uc.reg_read(UC_ARM_REG_R1),
                              'error':hex(uc.reg_read(UC_ARM_REG_R2))})
  super().hook(uc,pc,size,data)
  if pc==0x132D10 and self.events[-1]=='error_reporter_with_null_callback':
   self.events[-1]='error_reporter_with_installed_crashlog'
 def run_action(self,action,msg):
  for reg,value in zip(REGS,[CLOCK,action,0,0]):self.uc.reg_write(reg,value)
  self.uc.reg_write(UC_ARM_REG_SP,STACK)
  self.uc.reg_write(UC_ARM_REG_LR,END|1)
  self.w32(STACK,msg)
  self.uc.emu_start(0x113A95,END,count=200000)
  assert self.uc.reg_read(UC_ARM_REG_PC)==END

def suite(blob):
 rows=[]
 m=RecoveryReplay(blob)
 # Bounded bootstrap fragments; predecessor register/stack values are supplied
 # from source-proven bootstrap loads, not a whole-startup execution.
 m.w32(REPORT_GLOBAL+0x14,0)
 m.w32(REPORT_OBJ,0)
 m.uc.reg_write(UC_ARM_REG_SP,STACK)
 m.w32(STACK+0xA0,0x20115EF0)
 m.uc.reg_write(UC_ARM_REG_R10,0x201153E8)
 m.uc.reg_write(UC_ARM_REG_R8,0x23F7C0)
 m.uc.emu_start(0x1D537D,0x1D53B0,count=1000)
 assert m.r32(REPORT_GLOBAL+0x14)==REPORT_OBJ
 assert m.r32(REPORT_OBJ)==0x23EC3C
 m.uc.reg_write(UC_ARM_REG_R0,GLOBAL)
 m.uc.reg_write(UC_ARM_REG_R4,1)
 m.uc.reg_write(UC_ARM_REG_R10,0)
 m.uc.emu_start(0x1105FD,0x110628,count=1000)
 assert m.r32(GLOBAL+0x20)==0x12D64D and m.r32(GLOBAL+8)==0x10B1F5
 assert m.r32(GLOBAL+0x28)==0 and m.r32(GLOBAL+0x18)==4
 rows.append({'case':'bootstrap_fragments_install_reporter_and_completion',
              'reporter_object':hex(m.r32(REPORT_GLOBAL+0x14)),
              'reporter_vtable':hex(m.r32(REPORT_OBJ)),
              'disable_completion':hex(m.r32(GLOBAL+0x20)),
              'manager_completion':hex(m.r32(GLOBAL+8)),
              'instructions':m.steps})
 # Exercise registered reporter directly and its circular slot calculation.
 m=RecoveryReplay(blob)
 m.w32(REPORT_OBJ+0xC,19)
 for i in range(3):
  m.run(0x132D10,(0x252C67,499+i,ERROR+i))
 assert m.r32(REPORT_OBJ+0xC)==22
 ring=m.ring()
 assert ring[19]['line']==499 and ring[0]['line']==500 and ring[1]['line']==501
 assert ring[0]['source']=='HeadsetLRSClientManager.cpp'
 assert not m.callbacks and not m.messages and not m.notifications
 rows.append({'case':'installed_reporter_wraps_ring_without_clock_callbacks','reports':m.report_entries,
              'counter':m.r32(REPORT_OBJ+0xC),'written_slots':[ring[19],ring[0],ring[1]],
              'instructions':m.steps})
 for label,error in [('installed_disable_success',0),('installed_disable_cancel_error',ERROR)]:
  m=RecoveryReplay(blob,state='updt',cancel_result=error)
  before=m.snapshot()
  result=m.run(0x10B024,(OUT+0x40,))
  assert result==0
  assert [x['count_before'] for x in m.callbacks]==[2,1]
  assert m.r32(GLOBAL+0x28)==0 and m.r32(GLOBAL+0x18)==4
  assert m.r32(OWNER+0x258)==0
  assert len(m.messages)==1 and m.messages[0]['type']=='0x105'
  assert m.messages[0]['u16_at_6']==hex(HANDLE) and m.messages[0]['u32_at_8']=='0x0'
  assert m.snapshot()['state']==('updt' if error else 'idle')
  assert len(m.report_entries)==(2 if error else 0)
  if error:
   assert m.snapshot()['pending_update_words']==['0x0']*4
   assert 'perform_stop' not in m.events
  first=int(m.messages[0]['address'],16)
  # Deliver the queued completion into installed action 6. State-table reachability
  # is separately source-checked; OS/state-engine scheduling is not executed here.
  m.run_action(6,first)
  assert len(m.messages)==2 and m.messages[1]['type']=='0x109'
  # State 6 accepts event 9 -> state 0, action 12. Execute that installed action.
  m.run_action(12,int(m.messages[1]['address'],16))
  assert m.notifications==[{'object':hex(CLOCK+0x30),'code':7,'handle':'0x5678'}]
  assert m.snapshot()['state']==('updt' if error else 'idle')
  rows.append({'case':label,'return':result,'before':before,'after':m.snapshot(),
               'completion_callbacks':m.callbacks,'messages':m.messages,
               'subscriber_notifications':m.notifications,'report_entries':m.report_entries,
               'crashlog':m.ring(),'events':m.events,'instructions':m.steps})
 return {'firmware_sha256':SHA,'cases':rows,'case_count':len(rows),'all_passed':True,
         'boundaries':{'baseline':'published tracker replay_lifecycle.py and replay_routing.py',
                       'controlled':'clock timestamp, locks, scheduler result, companion reader, hardware-register helper, graph lookup, snprintf, allocator, asynchronous queue',
                       'completion':'installed callbacks through clock action 6 and action 12; state table is checked separately, engine scheduling not replayed',
                       'stops_at':'subscriber notification API 0xfe334; listeners and real hardware not executed'}}
blob=a.rkof.read_bytes()
if len(blob)!=2546848 or hashlib.sha256(blob).hexdigest()!=SHA:
 raise SystemExit('RKOF identity mismatch')
r=suite(blob); out=json.dumps(r,indent=2)+'\n'
if a.out:a.out.write_text(out)
else:print(out,end='')
print('PASS:',r['case_count'],'installed reporter/disable callback sequences')
