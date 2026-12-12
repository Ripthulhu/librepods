#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded clock subscriber source, installed pointers and state routes."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent
SHA='576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE=2546848


def require(condition,label):
    if not condition: raise AssertionError(label)


def branch_target(blob,at):
    first,second=struct.unpack_from('<HH',blob,at)
    require(first&0xf800==0xf000 and second&0xd000 in (0x9000,0xd000),'Thumb branch '+hex(at))
    s,j1,j2=(first>>10)&1,(second>>13)&1,(second>>11)&1
    delta=(s<<24)|((1^(j1^s))<<23)|((1^(j2^s))<<22)|((first&0x3ff)<<12)|((second&0x7ff)<<1)
    return at+4+delta-((1<<25) if s else 0)


def decode_states(blob,base,trans,count):
    out=[]
    for i in range(count):
        at=base+8*i
        first=struct.unpack_from('<H',blob,at)[0]
        rows=[list(blob[trans+3*j:trans+3*j+3]) for j in range(first,first+blob[at+7])]
        out.append({'state':i,'entry':blob[at+2],'exit':blob[at+3],'parent':blob[at+4],
                    'child':blob[at+5],'depth':blob[at+6],'rows':rows})
    return out


def route(records,start,event):
    i,seen=start,set()
    while i!=255:
        require(0<=i<len(records) and i not in seen,'valid state ancestry')
        seen.add(i)
        matches=[row for row in records[i]['rows'] if row[1]==event]
        require(len(matches)<=1,'unguarded event has at most one row')
        if matches:
            action,_,destination=matches[0]
            return {'state':start,'declared_in':i,'action':action,'destination':destination}
        i=records[i]['parent']
    return None


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof',type=Path,required=True)
    p.add_argument('--lifecycle-dir',type=Path,default=HERE.parents[1]/'audio-lifecycle-20261211'/'tracker')
    p.add_argument('--out',type=Path)
    args=p.parse_args()
    blob=args.rkof.read_bytes()
    require(len(blob)==SIZE and hashlib.sha256(blob).hexdigest()==SHA,'pinned RKOF identity')
    spec=json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image']=={'bytes':SIZE,'sha256':SHA},'spec image identity')
    u16=lambda at:struct.unpack_from('<H',blob,at)[0]
    u32=lambda at:struct.unpack_from('<I',blob,at)[0]
    for filename,pin in spec['baseline_scripts'].items():
        require(hashlib.sha256((args.lifecycle_dir/filename).read_bytes()).hexdigest()==pin,'baseline '+filename)
    for row in spec['regions']+spec['data_regions']:
        start,end=int(row['start'],0),int(row['end_exclusive'],0)
        require(hashlib.sha256(blob[start:end]).hexdigest()==row['sha256'],row['label'])
    for row in spec['literal_words']:
        require(u32(int(row['offset'],0))==int(row['value'],0),'word '+row['offset'])
    for row in spec['direct_branches']:
        require(branch_target(blob,int(row['offset'],0))==int(row['target'],0),'branch '+row['offset'])

    require(u32(0x22e4e4)==0x80465 and u32(0x22e4e8)==0x804b5,'installed broker publish/subscribe methods')
    require(u32(0x237adc)==0x1024dd,'selected installed A2DP listener')
    require(0x10255c+2*blob[0x10255c+7]==0x1026aa,'clock code7 event24 and generation gate')
    require(0x10255c+2*blob[0x10255c+6]==0x1026a4,'clock code6 event30 without generation gate')
    require(blob[0x1026aa:0x1026ac]==bytes.fromhex('1825'),'event24 immediate')
    require(blob[0x1026a6:0x1026a8]==bytes.fromhex('1e25'),'event30 immediate')
    require(u32(0x237324)==0xfda61,'installed BT release slot')
    require(u32(0x237dc8)==0x10425d and u32(0x237de8)==0x104391,'installed stream completion and ST5 slots')
    for at,value in ((0x110a5c,0x807ff),(0x102140,0x807ff),(0xfdb84,0xfdb95),(0x1048bc,0x1047bd)):
        require(u32(at)==value,'production observer pointer '+hex(at))

    machines={
        'clock':(0x2394bc,0x239504,9,0x23954c,0x113a95),
        'sync':(0x239bb8,0x23a058,148,0x23a394,0x1147f1),
        'bt':(0x2392cc,0x23936c,20,0x23940c,0x113619),
        'stream':(0x23b0dc,0x23b224,41,0x23b308,0x115e85),
    }
    records={}
    for name,(base,trans,count,descriptor,action) in machines.items():
        require(tuple(u32(descriptor+4*i) for i in range(3))==(base,trans,action),name+' descriptor')
        require(blob[descriptor+0x13]==0,name+' has no guarded rows')
        records[name]=decode_states(blob,base,trans,count)
    clock7_routes=[r for i in range(148) if (r:=route(records['sync'],i,24))]
    clock6_routes=[r for i in range(148) if (r:=route(records['sync'],i,30))]
    require({r['state']:r['destination'] for r in clock7_routes}==
            {45:46,82:83,105:107,106:108,113:115,114:116,131:133,132:134},'all sync event24 routes')
    require(all(r['action']==255 for r in clock7_routes),'event24 routes have no separate transition action')
    require(clock6_routes==[{'state':91,'declared_in':91,'action':255,'destination':89}],'all sync event30 routes')
    require(records['sync'][89]['entry']==50,'code6 destination requests type1 enable')
    require(records['sync'][46]['entry']==43,'code7 destination BT release')
    require(route(records['sync'],46,23)=={'state':46,'declared_in':46,'action':255,'destination':109},'BT completion transition')
    require(records['sync'][109]['entry']==55,'sync terminal entry calls stream completion')
    require(route(records['stream'],39,38)=={'state':39,'declared_in':39,'action':255,'destination':40},'shared stream completion transition')
    require(records['stream'][40]['entry']==39,'shared terminal ST5 entry')
    require(route(records['bt'],9,2)=={'state':9,'declared_in':9,'action':7,'destination':255},'BT selected release action')
    require(route(records['bt'],9,5)=={'state':9,'declared_in':9,'action':255,'destination':11},'BT queued last-client continuation')
    require(records['bt'][11]['entry']==26,'BT last-client next entry')
    require(route(records['clock'],6,5)=={'state':6,'declared_in':1,'action':6,'destination':255},'clock completion event5')
    require(route(records['clock'],6,9)=={'state':6,'declared_in':6,'action':12,'destination':0},'clock completion event9')
    require(records['clock'][0]['entry']==19,'clock state0 entry19')

    actions=[]
    for name,base,width,items in (
        ('clock',0x113aa6,1,{6:0x113b0e,12:0x113aea,19:0x113ad6}),
        ('sync',0x114808,2,{43:0x114920,55:0x114882,50:0x114c7a}),
        ('bt',0x11362e,2,{7:0x1136e0,26:0x113810}),
        ('stream',0x115e96,2,{39:0x115f6c}),
    ):
        for action,target in items.items():
            at=base+width*action
            require(base+2*(blob[at] if width==1 else u16(at))==target,name+' action '+str(action))
            actions.append({'machine':name,'action':action,'target':hex(target)})
    report={'rkof_sha256':SHA,'result':'pass','code_regions':len(spec['regions']),
            'data_regions':len(spec['data_regions']),
            'bounded_bytes':sum(int(r['end_exclusive'],0)-int(r['start'],0) for r in spec['regions']+spec['data_regions']),
            'literal_words':len(spec['literal_words']),'direct_branches':len(spec['direct_branches']),
            'state_records':{name:len(rows) for name,rows in records.items()},
            'clock_code7_sync_event24_routes':clock7_routes,'clock_code6_sync_event30_routes':clock6_routes,
            'selected_action_targets':actions,'baseline_scripts':spec['baseline_scripts']}
    out=json.dumps(report,indent=2)+'\n'
    if args.out:args.out.write_text(out)
    else:print(out,end='')
    print('PASS: clock subscriber source and state routes')


if __name__=='__main__':main()
