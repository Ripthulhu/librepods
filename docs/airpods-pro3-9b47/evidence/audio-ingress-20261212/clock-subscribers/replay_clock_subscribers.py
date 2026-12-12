#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded 9B47 clock notification -> installed A2DP subscriber continuation.

Original code, broker registration/filtering, listeners, state engines and
message builders execute. Queue deliveries and object starting states are
explicit fixtures. This script sends no device requests.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--rkof', required=True, type=Path)
p.add_argument('--lifecycle-dir', type=Path, default=HERE.parents[1]/'audio-lifecycle-20261211'/'tracker')
p.add_argument('--out', type=Path)
a = p.parse_args()
if not __debug__:
    raise SystemExit('Run without -O/-OO: replay assertions are required.')
spec = json.loads((HERE/'proof-spec.json').read_text())
for filename,pin in spec['baseline_scripts'].items():
    if hashlib.sha256((a.lifecycle_dir/filename).read_bytes()).hexdigest()!=pin:
        raise SystemExit('Baseline identity mismatch: '+filename)
sys.path.insert(0, str(a.lifecycle_dir.resolve()))
from replay_routing import RouteReplay, GLOBAL, OWNER
from replay_lifecycle import SHA, OBJ, OUT, REGS, END, STACK
from unicorn.arm_const import *

REPORT_GLOBAL, REPORT_OBJ, RING = 0x20116a70, 0x20115f10, 0x20075e58
CLOCK, BROKER, BT, BTA = 0x200742e8, 0x20074200, 0x20074840, 0x200747b0
STREAM, SYNC = 0x20180000, 0x20181000
QUEUE, QUEUE_VT, MESSAGE = 0x201f3000, 0x201f3100, 0x201f2000
LOGGER, LOGGER_VT, BC_PUBLISHER = 0x201f3200, 0x201f3300, 0x201f3400
ST_PUBLISHER = 0x201f3500
SEND, OBSERVER = 0x2e0300, 0x2e0400
ERROR, HANDLE, GENERATION, BT_HANDLE = 0xe00002bc, 0x1234, 0x5678, 0x2222
NAMES = {CLOCK:'clock', SYNC:'sync', STREAM:'stream', BT:'bt_clock', BTA:'bt_clock_alt'}


class SubscriberReplay(RouteReplay):
    def __init__(self, blob, cancel_result=ERROR, other_bt_client=True):
        super().__init__(blob, state='updt', cancel_result=cancel_result)
        self.messages, self.notifications, self.actions, self.reports = [], [], [], []
        self.observers, self.deliveries, self.visited = [], [], set()
        self.allocation_count = 0
        self.scheduler_cancel_calls = 0
        self.w32(REPORT_GLOBAL+0x14, REPORT_OBJ)
        self.w32(REPORT_OBJ, 0x23ec3c)
        self.w32(REPORT_OBJ+4, RING)
        self.w32(REPORT_OBJ+8, 20)
        self.w32(GLOBAL+0x20, 0x12d64d)
        self.w32(GLOBAL+8, 0x10b1f5)
        self.w32(GLOBAL+0x28, 2)
        self.w16(GLOBAL, HANDLE)
        self.w32(0x20114cb8+0x10, CLOCK)
        self.w16(CLOCK+0x44, HANDLE)
        self.w16(CLOCK+0x48, GENERATION)
        self.w8(CLOCK+0x46, 2)
        self.w32(QUEUE, QUEUE_VT)
        self.w32(QUEUE_VT+0x10, SEND|1)
        self.w32(LOGGER, LOGGER_VT)
        self.w32(LOGGER_VT+0xc, OBSERVER|1)
        for obj, vt, descriptor, state, observer in (
            (CLOCK,0x2373f8,0x23954c,6,0x807ff),
            (SYNC,0x237a88,0x23a394,45,0x807ff),
            (STREAM,0x237d6c,0x23b308,39,0x1047bd),
            (BT,0x237308,0x23940c,9,0xfdb95),
        ):
            self.w32(obj,vt)
            self.w32(obj+4,descriptor)
            self.w32(obj+8,observer)
            self.w8(obj+0x10,state)
            self.w32(obj+0x14,obj)
            self.w32(obj+0x1c,QUEUE)
            self.w32(obj+0x24,LOGGER)
        self.w32(SYNC+0x88,CLOCK)
        self.w32(SYNC+0x84,BT)
        self.w32(SYNC+0x80,BTA)
        self.w32(SYNC+0x9c,STREAM)
        self.w16(SYNC+0xb0,GENERATION)
        self.w16(SYNC+0xae,BT_HANDLE)
        self.w16(SYNC+0xac,0x4444)
        self.w8(BTA+0x30,0xa0)
        self.w32(STREAM+0x48,SYNC)
        self.w32(STREAM+0x30,ST_PUBLISHER)
        self.w16(STREAM+0x2a,0x55aa)
        self.w32(BT+0x34,BC_PUBLISHER)
        self.w8(BT+0x30,0x40)
        self.w16(BT+0x74,3)
        for i,handle in enumerate((BT_HANDLE,0x3333 if other_bt_client else 0xffff,0xffff)):
            self.w16(BT+0x60+4*i,handle)
            self.w8(BT+0x62+4*i,0)
        # Original broker and publisher constructors allocate namespace mask bits.
        self.run(0x80508,(BROKER,))
        for publisher,namespace in ((CLOCK+0x30,0x4354),(BC_PUBLISHER,0x4243),(ST_PUBLISHER,0x5354)):
            self.run(0x80538,(publisher,BROKER,namespace))
        # Original factory registration fragment installs listener table, links
        # it into this broker, and subscribes the selected sync object to UT/BC/CT.
        self.uc.reg_write(UC_ARM_REG_R4,SYNC)
        self.uc.reg_write(UC_ARM_REG_SP,STACK)
        self.uc.emu_start(0x106aed,0x106b30,count=10000)
        assert self.uc.reg_read(UC_ARM_REG_PC)==0x106b30
        assert self.r32(SYNC+0x60)==0x237ad4
        assert self.r32(SYNC+0x78)==SYNC and self.r32(BROKER+4)==SYNC+0x60
        self.setup_instructions=self.steps
        self.events=[]; self.visited=set()

    def w8(self,at,value): self.uc.mem_write(at,bytes([value]))
    def w16(self,at,value): self.uc.mem_write(at,struct.pack('<H',value))
    def r8(self,at): return bytes(self.uc.mem_read(at,1))[0]
    def r16(self,at): return struct.unpack('<H',self.uc.mem_read(at,2))[0]
    def cstring(self,at,n=256): return bytes(self.uc.mem_read(at,n)).split(b'\0')[0].decode('ascii')

    def hook(self,u,pc,size,data):
        self.visited.add(pc)
        if pc==0x162850:
            self.scheduler_cancel_calls+=1
        if pc==0x1a1d1e:
            dest,n,fmt,src=[u.reg_read(r) for r in REGS]
            assert n==32 and self.cstring(fmt)=='%s'
            raw=self.cstring(src).encode();u.mem_write(dest,raw[:31]+b'\0');self.ret(len(raw));return
        if pc==0x12d658:
            self.jump(0x12d670);return
        if pc==0xfcbd0:
            self.allocation_count+=1
            msg=MESSAGE+0x40*self.allocation_count
            u.mem_write(msg,b'\0'*0x40)
            self.ret(msg);return
        if pc==SEND:
            q,recipient,msg=[u.reg_read(r) for r in REGS[:3]]
            assert q==QUEUE and recipient in NAMES
            raw=bytes(u.mem_read(msg,16))
            self.messages.append({'address':hex(msg),'recipient':NAMES[recipient],
                'recipient_address':hex(recipient),'type':hex(self.r16(msg+4)),
                'bytes':raw.hex(),'delivered':False,'tracker_state':self.snapshot()['state']})
            self.ret();return
        if pc==OBSERVER:
            # Installed state-engine observer wrappers execute; their downstream
            # observer/logging interface is explicitly a recording success stub.
            self.observers.append({'args':[hex(u.reg_read(r)) for r in REGS]})
            self.ret();return
        if pc==0x1ccb50:
            # ST5 diagnostic formatter only; notification is issued afterward.
            self.ret();return
        if pc in (0xfe334,0xfda98,0x1044b4):
            obj,code,handle=[u.reg_read(r) for r in REGS[:3]]
            self.notifications.append({'namespace':hex({0xfe334:0x4354,0xfda98:0x4243,0x1044b4:0x5354}[pc]),
                'code':code,'handle':hex(handle),'publisher':hex(obj),
                'tracker_state':self.snapshot()['state']})
        if pc in (0x113a94,0x1147f0,0x113618,0x115e84):
            obj,action,engine,event=[u.reg_read(r) for r in REGS]
            self.actions.append({'object':NAMES.get(obj,hex(obj)),'action':action,'event':event})
        if pc==0x132d10:
            self.reports.append({'source':self.cstring(u.reg_read(UC_ARM_REG_R0)),
                'line':u.reg_read(UC_ARM_REG_R1),'error':hex(u.reg_read(UC_ARM_REG_R2))})
        if pc==0x2456c: raise AssertionError('unexpected firmware assertion')
        super().hook(u,pc,size,data)
        if pc==0x132d10 and self.events[-1]=='error_reporter_with_null_callback':
            self.events[-1]='error_reporter_with_installed_crashlog'

    def deliver(self,recipient,kind):
        matches=[m for m in self.messages if not m['delivered'] and m['recipient']==recipient and m['type']==hex(kind)]
        assert len(matches)==1,(recipient,hex(kind),matches)
        msg=matches[0];msg['delivered']=True
        obj=int(msg['recipient_address'],16)
        before=self.r8(obj+0x10)
        result=self.run(0x807d4,(obj,int(msg['address'],16)))
        record={'recipient':recipient,'message':hex(kind),'state_before':before,'state_after':self.r8(obj+0x10),'handled':result}
        self.deliveries.append(record)
        return record

    def receipt(self):
        return {'tracker':self.snapshot(),'clock_state':self.r8(CLOCK+0x10),
            'sync_state':self.r8(SYNC+0x10),'stream_state':self.r8(STREAM+0x10),
            'bt_state':self.r8(BT+0x10),
            'bt_sessions':[[hex(self.r16(BT+0x60+4*i)),self.r8(BT+0x62+4*i)] for i in range(3)],
            'messages':self.messages,'notifications':self.notifications,'actions':self.actions,
            'deliveries':self.deliveries,'reports':self.reports,'events':self.events,
            'scheduler_cancel_calls':self.scheduler_cancel_calls,
            'observer_calls':len(self.observers),'setup_instructions':self.setup_instructions,'instructions':self.steps}


def suite(blob):
    cases=[]
    for label,error,other in (('cancel_success_other_bt_client',0,True),
                              ('cancel_failure_other_bt_client',ERROR,True),
                              ('cancel_failure_last_bt_client',ERROR,False)):
        m=SubscriberReplay(blob,cancel_result=error,other_bt_client=other)
        assert m.run(0x10b024,(OUT+0x40,))==0
        after_lower=m.snapshot()
        assert after_lower['state']==('updt' if error else 'idle')
        assert m.r32(GLOBAL+0x28)==0 and m.r32(GLOBAL+0x18)==4 and m.r32(OWNER+0x258)==0
        assert m.deliver('clock',0x105)['state_after']==6
        assert m.deliver('clock',0x109)['state_after']==0
        assert m.r16(CLOCK+0x44)==0xffff
        assert [(n['namespace'],n['code']) for n in m.notifications]==[('0x4354',7),('0x4354',6)]
        assert m.deliver('sync',0x118)['state_after']==46
        assert m.deliver('sync',0x11e)=={'recipient':'sync','message':'0x11e','state_before':46,'state_after':46,'handled':0}
        assert m.deliver('bt_clock',0x102)['state_after']==9
        if other:
            assert m.deliver('sync',0x117)['state_after']==109
            assert m.deliver('stream',0x126)['state_after']==40
            assert [(n['namespace'],n['code']) for n in m.notifications]==[('0x4354',7),('0x4354',6),('0x4243',1),('0x5354',5)]
            assert all(x['delivered'] for x in m.messages)
            assert m.r16(BT+0x60)==0xffff and m.r16(BT+0x64)==0x3333
        else:
            pending=[(x['recipient'],x['type']) for x in m.messages if not x['delivered']]
            assert pending==[('bt_clock','0x105')]
            assert m.r16(BT+0x60)==BT_HANDLE and m.r8(BT+0x62)==1
            assert m.r8(SYNC+0x10)==46 and m.r8(STREAM+0x10)==39
        assert m.snapshot()==after_lower
        assert m.scheduler_cancel_calls==1
        assert len(m.reports)==(2 if error else 0)
        if error: assert 'perform_stop' not in m.events and 'pi_initialize' not in m.events
        cases.append({'case':label,'other_bt_client':other,'after_lower_cancellation':after_lower,**m.receipt()})

    m=SubscriberReplay(blob)
    m.run(0xfe334,(CLOCK+0x30,7,GENERATION+1))
    assert m.messages==[] and m.r8(SYNC+0x10)==45
    cases.append({'case':'clock_code7_wrong_generation_ignored',**m.receipt()})

    m=SubscriberReplay(blob)
    m.w8(SYNC+0x10,91)
    m.w8(CLOCK+0x10,0)
    m.run(0xfe334,(CLOCK+0x30,6,GENERATION+1))
    assert m.deliver('sync',0x11e)['state_after']==89
    posts=[x for x in m.messages if not x['delivered']]
    assert len(posts)==1 and (posts[0]['recipient'],posts[0]['type'])==('clock','0x100')
    raw=bytes.fromhex(posts[0]['bytes'])
    assert struct.unpack_from('<I',raw,8)[0]==1 and raw[12]==0xa0
    assert m.r16(SYNC+0xb0)==2
    cases.append({'case':'clock_code6_waiting_sync_requests_type1_enable',
                  'new_request_type':1,'new_generation':2,'new_provider_byte':'0xa0',**m.receipt()})
    return {'rkof_sha256':SHA,'result':'pass','case_count':len(cases),
        'baseline_scripts':spec['baseline_scripts'],
        'controlled_boundaries':[
            'Inherited tracker fixture: locks, deterministic timestamps, reader references, companion-reader success, ordinary PLL status, scheduler-cancel status, graph lookup, LRS raw register helper and stated diagnostic formatting skips.',
            'Successful message allocation and a recording queue. Seven deliveries are explicitly selected in complete teardown sequences; five in the last-BT-client sequence; one in the code6 waiting-state case.',
            'Installed observer wrappers execute; downstream object+0x24 observer interface returns success without production effects.',
            'The selected A2DP listener is registered by the original factory fragment. Other live broker subscribers and ST5 listeners are absent.',
            'Clock state6, sync45, shared-stream39 and BT-clock9 are seeded as compatible waiting states. Their production reachability and concurrent lifetime are not established.',
            'The secondary code6 fixture starts sync91 and clock0; the resulting type1 clock-enable request is recorded but not delivered.',
            'BT session records are synthetic. Last-client cleanup stops with BT message0x105 queued; its backend and hardware continuation do not execute.',
            'No live firmware boot, IRQ concurrency, radio behavior, host command or audible output is exercised.'
        ],'cases':cases}


blob=a.rkof.read_bytes()
assert len(blob)==2546848 and hashlib.sha256(blob).hexdigest()==SHA
result=suite(blob)
out=json.dumps(result,indent=2)+'\n'
if a.out:a.out.write_text(out)
else:print(out,end='')
print('PASS:',result['case_count'],'clock subscriber sequences')
