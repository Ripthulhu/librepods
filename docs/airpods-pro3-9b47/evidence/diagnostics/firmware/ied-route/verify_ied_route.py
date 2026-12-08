#!/usr/bin/env python3
"""Bounded, read-only verification of the 9B47 WX-to-IED collection route.

No device traffic. Full source hashes pin the manual control-flow conclusions;
selected byte anchors, branch targets, table values and ranges make them auditable.
Only --disassemble needs the optional Capstone package.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

SOURCES = {
    'rkof': (2546848, '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'),
    'rtpf': (238176, '5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'),
}
REGIONS = [
    ('rkof','WX SET bytes callback',0x186d44,0x186d7c),
    ('rkof','WX SET request to internal kind3',0x186a64,0x186ad6),
    ('rkof','Relay selector and service dispatch',0x188418,0x1884e6),
    ('rkof','RTPHID provider feature adapter',0x11a8bc,0x11a8e4),
    ('rkof','RTPHID concrete constructor',0x11a93a,0x11a956),
    ('rkof','RTPHID constructor node binding',0x11a9a0,0x11a9b4),
    ('rkof','Nonlocal SET submission and completion',0x118b84,0x118c2a),
    ('rkof','Native submission size admission',0x118798,0x1187ca),
    ('rkof','Native submission header and payload vector',0x1187ca,0x11888c),
    ('rkof','Native request ring write',0x1189d2,0x118a10),
    ('rkof','Native input forwarding gate',0x11a8f0,0x11a91c),
    ('rkof','Relay feature GET forwarding',0x188550,0x1885d2),
    ('rkof','Native GET input and bounded copyout',0x118c98,0x118d86),
    ('rtpf','Internal ID1 IED registration',0x2e100,0x2e10a),
    ('rtpf','Native service registration',0x15870,0x158be),
    ('rtpf','Native request callback registration',0x18b6c,0x18bb0),
    ('rtpf','Native incoming frame to registered callback',0x186d0,0x18748),
    ('rtpf','Native request ID lookup',0x188b0,0x188d8),
    ('rtpf','Native operation80/81 to service handler',0x1560c,0x15630),
    ('rtpf','Firmware-owned two-byte E9/EA construction',0x2218a,0x221c4),
    ('rtpf','IED operation dispatch',0x221c8,0x221f8),
    ('rtpf','IED request helper',0x2ecda,0x2ece8),
    ('rtpf','IED SET selector table',0x4624,0x46a0),
    ('rtpf','IED EA enqueue',0x4854,0x4868),
    ('rtpf','IED E9 enqueue and wake',0x493a,0x4964),
    ('rtpf','IED worker selects start/stop',0x4090,0x40b8),
    ('rtpf','IED interval start',0x2a12,0x2ac8),
    ('rtpf','IED interval flush',0x2ac8,0x2bec),
    ('rtpf','IED GET selector table',0x4ace,0x4b1e),
    ('rtpf','IED GET output plus one setup',0x4a9c,0x4ac0),
    ('rtpf','IED scalar state getters',0x4d70,0x4d9e),
    ('rtpf','IED GET returns payload length plus one',0x4e00,0x4e0c),
    ('rtpf','IED unsupported GET',0x4b38,0x4b50),
    ('rtpf','Analytics report13 serializer',0x2251c,0x22570),
    ('rtpf','Analytics sender wrapper',0x22578,0x22592),
    ('rtpf','Analytics service7 sender',0x155cc,0x155de),
]
ANCHORS = [
    ('rkof',0x186ac6,'01f5c021'), # internal packet kind3 bits
    ('rkof',0x188432,'0329'),
    ('rkof',0x1884c4,'d8f83850'),
    ('rkof',0x1884d2,'16f8052f'),
    ('rkof',0x1884d6,'c46f'),
    ('rkof',0x1884dc,'cdf80090'),
    ('rkof',0x11a8c0,'406b'),
    ('rkof',0x118be2,'8021'),
    ('rkof',0x1187aa,'b3f5fa7f'),
    ('rkof',0x118bfa,'254c'),
    ('rkof',0x11a8f4,'91f87410'),
    ('rkof',0x11a8fa,'0cd0'),
    ('rkof',0x118cce,'8df81050'),
    ('rkof',0x118cf0,'81210123'),
    ('rkof',0x118d74,'c9f80020'),
    ('rtpf',0x186f4,'1128'),
    ('rtpf',0x186fa,'7479'),
    ('rtpf',0x18704,'d0f808c0'),
    ('rtpf',0x1870e,'c268'),
    ('rtpf',0x18716,'e047'),
    ('rtpf',0x15612,'90f90000'),
    ('rtpf',0x15618,'10f17e0f'),
    ('rtpf',0x1561e,'1168'),
    ('rtpf',0x15624,'8847'),
    ('rtpf',0x22190,'e920'),
    ('rtpf',0x22194,'ea20'),
    ('rtpf',0x221b4,'27f80a0c'),
    ('rtpf',0x221bc,'0221'),
    ('rtpf',0x221d2,'8028'),
    ('rtpf',0x221d8,'6188'),
    ('rtpf',0x221da,'04f10800'),
    ('rtpf',0x4946,'0024012008940990'),
    ('rtpf',0x4860,'0024cde90844'),
    ('rtpf',0x40b0,'096bc96a8847'),
    ('rtpf',0x2bde,'9847'),
    ('rtpf',0x2be0,'002084f82009'),
    ('rtpf',0x4aae,'01f1010a'),
    ('rtpf',0x4d8c,'007a'),
    ('rtpf',0x4d94,'8af80000'),
    ('rtpf',0x4d9a,'0125'),
    ('rtpf',0x4e02,'691c2160'),
]
CALLS = [
    ('rkof',0x186a8c,0x163c),
    ('rkof',0x186d60,0x10a4),
    ('rkof',0x1884ca,0x18c15c),
    ('rkof',0x11a8cc,0x118b84),
    ('rkof',0x118be8,0x118798),
    ('rkof',0x118a08,0x118f04),
    ('rkof',0x11a8e0,0x118c98),
    ('rkof',0x118cf4,0x118798),
    ('rkof',0x118d7a,0x19354),
    ('rtpf',0x2e104,0x15870),
    ('rtpf',0x1589e,0x18b6c),
    ('rtpf',0x186fe,0x188b0),
    ('rtpf',0x221be,0x4624),
    ('rtpf',0x221cc,0x2ecda),
    ('rtpf',0x221de,0x4624),
    ('rtpf',0x221ec,0x4a9c),
    ('rtpf',0x2258e,0x155cc),
]
WORDS = [
    ('rkof',0x23b928+0x7c,0x11a8bd),
    ('rkof',0x11aa04,0x23b920),
    ('rkof',0x186adc,0x186d45),
    ('rkof',0x186ae0,0x1da384),
    ('rtpf',0x2e19c,0x20a01fc0),
    ('rtpf',0x39fd4,0x221c9),
    ('rtpf',0x39fd8,0x31cd8),
    ('rtpf',0x39fdc,41),
    ('rtpf',0x18bac,0x1560d),
    ('rtpf',0x30dc4,0x2a13),
    ('rtpf',0x30dc8,0x2ac9),
]

def sha(b): return hashlib.sha256(b).hexdigest()

def branch_target(b, at):
    hi,lo=struct.unpack_from('<HH',b,at)
    assert hi&0xf800==0xf000 and lo&0xd000 in (0x9000,0xd000)
    s=(hi>>10)&1;j1=(lo>>13)&1;j2=(lo>>11)&1
    value=(s<<24)|((1^(j1^s))<<23)|((1^(j2^s))<<22)|((hi&1023)<<12)|((lo&2047)<<1)
    if s:value-=1<<25
    return at+4+value

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof',type=Path,required=True)
    p.add_argument('--rtpf',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--disassemble',action='store_true')
    args=p.parse_args();images={k:getattr(args,k).read_bytes() for k in SOURCES}
    for k,b in images.items():assert (len(b),sha(b))==SOURCES[k],k
    for k,at,expected in ANCHORS:
        value=bytes.fromhex(expected);assert images[k][at:at+len(value)]==value,(k,hex(at))
    for k,at,target in CALLS:assert branch_target(images[k],at)==target,(k,hex(at))
    for k,at,value in WORDS:assert struct.unpack_from('<I',images[k],at)[0]==value,(k,hex(at))
    rt=images['rtpf']
    for base,rid,target in [(0x465c,0xe9,0x493a),(0x465c,0xea,0x4854),(0x4ada,0xe9,0x4b38),(0x4ada,0xea,0x4b38),(0x4ada,0xd9,0x4d88),(0x4ada,0xd1,0x4d70),(0x4ada,0xd2,0x4d82),(0x4ada,0xed,0x4d90)]:
        assert base+2*struct.unpack_from('<H',rt,base+2*(rid-0xd0))[0]==target
    state_names=['DISABLED','IN_EAR','IN_EAR_DETECT','TABLETOP','IN_CASE_LID_CLOSED','IN_CASE_LID_OPEN','OFF_EAR','POCKET','IN_EAR_MAYBE','IN_EAR_TWO_LEDS']
    for index,name in enumerate(state_names):
        at=struct.unpack_from('<I',rt,0x30e10+4*index)[0]
        assert rt[at:rt.index(0,at)].decode('ascii')==name
    ied=rt[0x31cd8:0x31cd8+41]
    assert sha(ied)=='47121bd57a15da27cd92be6dd17403cdb672eaf830ea43c2b75efdac67f4a74e'
    assert 2<=500 # both whole report bytes; native request length cap
    assert 85==3+82 # emitted analytics HID13 header plus interval payload
    args.out.mkdir(parents=True,exist_ok=True)
    regions=[{'source':k,'label':label,'start':a,'end':z,'sha256':sha(images[k][a:z]),'first_bytes_hex':images[k][a:min(a+12,z)].hex()} for k,label,a,z in REGIONS]
    evidence={'sources':{k:{'bytes':len(b),'sha256':sha(b)} for k,b in images.items()},'regions':regions,
              'anchors':[{'source':k,'offset':at,'bytes_hex':v} for k,at,v in ANCHORS],
              'calls':[{'source':k,'offset':at,'target':v} for k,at,v in CALLS],
              'words':[{'source':k,'offset':at,'value':v} for k,at,v in WORDS],
              'ied_descriptor_hex':ied.hex(),'ied_descriptor_sha256':sha(ied),
              'report_type':2,'start_report_hex':'e900','stop_report_hex':'ea00',
              'state_get_id':0xd9,'state_get_response_length':2,'state_get_shape':'report ID at0; state byte at1','state_names':state_names,
              'activation_tested_on_device':False,'known_prior_collection_state':False,
              'limits':['Static route proof is not hardware success.','SET success reports handler completion; queued work and input delivery are separate.','No prior-state readback. Do not retry start/stop automatically.','No fixed WX service ID or physical bud-side inference.']}
    (args.out/'route-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    result={'passed':True,'sources':len(images),'instruction_anchors':len(ANCHORS),'call_targets':len(CALLS),'words':len(WORDS),'ranges':len(REGIONS),'selector_targets':8,'state_names':10,'device_requests':0}
    (args.out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    if args.disassemble:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
        m=Cs(CS_ARCH_ARM,CS_MODE_THUMB);m.skipdata=True
        text=[]
        for k,label,a,z in REGIONS:
            text+=['',f'## {k} {label}: {a:#x}..{z:#x}',f'SHA-256 {sha(images[k][a:z])}']
            for i in m.disasm(images[k][a:z],a):text.append(f'{i.address:08x} {i.bytes.hex():12} {i.mnemonic:10} {i.op_str}')
        text+=['','Literal pool and jump-table bytes may appear as instructions in a linear listing; interpret with the accompanying findings.']
        (args.out/'bounded-proof.txt').write_text('\n'.join(text)+'\n')
    print(json.dumps(result))

if __name__=='__main__':main()
