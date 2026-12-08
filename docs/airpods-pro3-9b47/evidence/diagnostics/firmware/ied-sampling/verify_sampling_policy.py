#!/usr/bin/env python3
"""Bounded, read-only 9B47 TABLETOP source-policy verification.

Pins the image, parses its fwsg initialized-DATA mapping, verifies policy rows,
code anchors, direct branches, virtual-method bindings and native selector
targets. Optional Capstone output is restricted to the listed code ranges.
This verifies the receipts for the accompanying manual dataflow analysis; it
does not execute the firmware or establish a captured device's runtime state.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

RTPF_SHA='5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'
NAMES=['DISABLED','IN_EAR','IN_EAR_DETECT','TABLETOP','IN_CASE_LID_CLOSED',
       'IN_CASE_LID_OPEN','OFF_EAR','POCKET','IN_EAR_MAYBE','IN_EAR_TWO_LEDS']
EXPECTED_ACCEL=[(0,0),(2,20000),(2,20000),(1,0),(0,0),(0,0),
                (2,20000),(2,20000),(2,20000),(2,20000)]
EXPECTED_OPTICAL=[(0,0,65535,65535),(1,31250,65535,0),(1,31250,65535,65535),
                  (0,0,65535,65535),(0,0,65535,65535),
                  (1,31250,65535,65535),(1,31250,65535,65535),
                  (1,31250,65535,65535),(1,31250,65535,65535),(1,31250,65535,65535)]
REGIONS=[
 ('Accel adapter policy/vtable installation',0x37f0,0x3816),
 ('Kadabra adapter policy/vtable installation',0x3826,0x3844),
 ('Raw-state to policy-row selector',0x2938,0x295a),
 ('DWR-mask nonzero predicate',0x2cae,0x2cb8),
 ('State-change/hint guard and row selection',0x3d88,0x3da6),
 ('Apply chosen row to each of two adapters',0x3df8,0x3e10),
 ('Adapter state-method virtual helper',0x2ec4a,0x2ec52),
 ('Kadabra twelve-byte row comparison/apply',0x5468,0x54f8),
 ('Kadabra non-mode1 skips current/interval configuration',0x4f48,0x4f58),
 ('Kadabra mode1 current-limit submission',0x4f58,0x4f88),
 ('Kadabra interval and unconditional report-mode submission',0x4faa,0x5002),
 ('Accel eight-byte policy-row comparison/apply',0x5804,0x586a),
 ('Accel native interval selection and submission',0x5a78,0x5adc),
 ('Accel native callback zero-interval rejection',0x5af0,0x5b06),
 ('Accel generic mode1 conditional input gate',0x586a,0x5884),
 ('Named Kadabra native callback registration',0x2da44,0x2da5a),
 ('Registry stores native SET/GET callback pair',0x1657a,0x1658e),
 ('Native feature writer invokes registered SET callback',0x16660,0x1669c),
 ('Kadabra callback forwards ordinary native feature writes',0x239ac,0x239b4),
 ('Kadabra native selector dispatch',0x736c,0x73aa),
 ('Kadabra native feature table dispatch instruction',0x73ea,0x73ee),
 ('Native SET50 requires one data byte and calls mode setter',0x76e8,0x7706),
 ('Report-mode0 dispatches StopScan;1 dispatches StartScan',0x7310,0x734e),
 ('Kadabra FSM event logging and transition dispatch',0x67ce,0x6816),
 ('Native SET52 rejects interval0',0x7616,0x7648),
 ('E9/EA worker chooses collection methods',0x4090,0x40b8),
 ('E9 statistics start/reset; no source-policy calls',0x2a12,0x2ac8),
]
ANCHORS={
 0x380e:'026512492bf0e8ff',
 0x383c:'02650a492bf0d1ff',
 0x293e:'007a082801d0012807d1',
 0x2952:'0920d0bd207ad0bd',
 0x2cae:'c068002818bf01207047',
 0x3d9a:'016890f80890096a88470546',
 0x3e02:'206a50f826002af01fff',
 0x2ec4a:'0168ca6829461047',
 0x5472:'026d01eb410101ac02eb8101224691e8680068c2',
 0x54e0:'01684a6a21469047',
 0x4f48:'502007f80a0c2878012807f8090c46d1',
 0x4fee:'5021022311f035fb',
 0x580e:'52f8310002ebc10149688342',
 0x5856:'20686946026a20469047',
 0x5a7e:'08684968022818bf0021',
 0x5a90:'c4f8b010',
 0x5ac4:'002007f80d0cd4f8ac0010f0c7fd',
 0x5afc:'d1f8b010002900f01c81',
 0x5874:'406d78b30c46012802d1607e012829d1',
 0x239ac:'1048006fe3f7dcbc',
 0x76e8:'bbf1010f40f0068231784846',
 0x7330:'022100e003212046fff740fa84f83050',
 0x7632:'00f06382',
 0x40a6:'20692b9a0168002a0cbf096bc96a8847',
}
WORDS={
 0x3854:0x20a02200,0x3858:0x20a001a0,0x385c:0x30ed4,
 0x3860:0x20a022b8,0x3864:0x20a001f0,0x3868:0x30ea4,
 0x30d30:0x20a02200,0x30d34:0x20a022b8,
 0x30db8:0x2939,0x30de0:0x2caf,0x30dc4:0x2a13,0x30dc8:0x2ac9,
 0x30eb8:0x5469,0x30ed0:0x4f31,0x30ee8:0x5805,0x30efc:0x5a79,
 0x2dcf8:0x36737,0x2dd10:0x2397d,0x2dd14:0x239f5,
 0x6828:0x31068,0x31070:0x3520e,0x31074:0x35228,
 0x4f14:0x36737,0x5a64:0x35854,
}
CALLS=[
 (0x3806,0x2f8d4),(0x3812,0x2f7e6),(0x3834,0x2f8d4),(0x3840,0x2f7e6),
 (0x3e08,0x2ec4a),(0x4f82,0x16660),(0x4fd8,0x16660),(0x4ff2,0x16660),
 (0x5ace,0x16660),(0x2da48,0x164f4),(0x2da56,0x16538),
 (0x239b0,0x736c),(0x7702,0x7310),(0x7314,0x2f798),(0x7338,0x67bc),
]

def sha(b):return hashlib.sha256(b).hexdigest()

def branch_target(b,at):
    hi,lo=struct.unpack_from('<HH',b,at)
    assert hi&0xf800==0xf000 and lo&0xd000 in (0x9000,0xd000)
    s=(hi>>10)&1;j1=(lo>>13)&1;j2=(lo>>11)&1
    val=(s<<24)|((1^(j1^s))<<23)|((1^(j2^s))<<22)|((hi&1023)<<12)|((lo&2047)<<1)
    if s:val-=1<<25
    return at+4+val

def cstr(b,at):return b[at:b.index(0,at)].decode('ascii')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rtpf',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--disassemble',action='store_true')
    a=p.parse_args();b=a.rtpf.read_bytes()
    assert len(b)==238176 and sha(b)==RTPF_SHA
    magic,version,table,count=struct.unpack_from('<4sIII',b,len(b)-32)
    assert (magic,version,table,count)==(b'fwsg',1,0x3a200,2)
    segments=[]
    for i in range(count):
        vm,off,filesz,memsz,flags,name=struct.unpack_from('<QIIII8s',b,table+i*32)
        assert off+filesz<=len(b)
        segments.append({'name':name.rstrip(b'\0').decode(),'vm_address':vm,'file_offset':off,
                         'file_bytes':filesz,'memory_bytes':memsz,'flags_word':flags})
    data=next(x for x in segments if x['name']=='__DATA')
    assert (data['vm_address'],data['file_offset'],data['file_bytes'])==(0x20a00000,0x38000,0x21ec)
    def mapped(address,length):
        offset=address-data['vm_address']
        assert 0<=offset and offset+length<=data['file_bytes']
        return data['file_offset']+offset
    accel_at=mapped(0x20a001a0,80);optical_at=mapped(0x20a001f0,120)
    accel=[struct.unpack_from('<II',b,accel_at+8*i) for i in range(10)]
    optical=[struct.unpack_from('<BxxxIHH',b,optical_at+12*i) for i in range(10)]
    assert accel==EXPECTED_ACCEL and optical==EXPECTED_OPTICAL
    for i,name in enumerate(NAMES):assert cstr(b,struct.unpack_from('<I',b,0x30e10+4*i)[0])==name
    for at,h in ANCHORS.items():
        v=bytes.fromhex(h);assert b[at:at+len(v)]==v,('anchor',hex(at),b[at:at+len(v)].hex())
    for at,v in WORDS.items():assert struct.unpack_from('<I',b,at)[0]==v,('word',hex(at))
    for at,target in CALLS:assert branch_target(b,at)==target,('branch',hex(at))
    selectors={}
    for rid,target in [(0x50,0x76e8),(0x52,0x7616)]:
        entry=0x73ee+2*(rid-0x40)
        actual=0x73ee+2*struct.unpack_from('<H',b,entry)[0]
        assert actual==target
        selectors[f'{rid:02x}']={'entry_file_offset':hex(entry),'target_file_offset':hex(target)}
    assert cstr(b,0x35228)=='kKadabraFSMEventStopScan'
    assert cstr(b,0x3520e)=='kkadabraFSMEventStartScan'
    assert cstr(b,0x36737)=='kadabra' and cstr(b,0x35854)=='accel'
    assert 'report mode not set' in cstr(b,0x34cc3)
    assert 'report interval not set' in cstr(b,0x34c6e)
    rows=[]
    for i,name in enumerate(NAMES):
        rows.append({'policy_index':i,'firmware_name':name,'accel_mode_u32':accel[i][0],
            'accel_interval_native_u32':accel[i][1],'optical_report_mode_u8':optical[i][0],
            'optical_interval_native_u32':optical[i][1],
            'optical_current_control_words_u16':list(optical[i][2:]),
            'accel_row_file_offset':hex(accel_at+8*i),'optical_row_file_offset':hex(optical_at+12*i)})
    result={
        'scope':'bounded new static TABLETOP sampling-policy trace; no firmware execution or device writes',
        'source':{'image':'rtpf.bin','bytes':len(b),'sha256':sha(b)},
        'mapping':{'footer_file_offset':hex(len(b)-32),'footer_hex':b[-32:].hex(),'segment_table_file_offset':hex(table),
            'segments':segments,'mapped_policy_tables':{'accel':hex(accel_at),'optical':hex(optical_at)}},
        'initialized_policy_rows':rows,
        'row_selector':{'method':'0x2938 via algorithm vtable+0x20',
            'rule':'raw state except IN_EAR1 or IN_EAR_MAYBE8 with nonzero DWR mask at algorithm+0x0c selects row9',
            'tabletop_always_selects_row3_in_this_selector':True,
            'does_not_change_raw_state_returned_by_get_d9_or_state_event':True},
        'native_selector_targets':selectors,
        'tabletop_optical_chain':[
            'state-change/hint path selects3 at0x3da2; adapter loop0x3e02 uses vtable+0x0c',
            'Kadabra vtable0x30eac+0x0c ->0x5468 reads12-byte row3 and calls vtable+0x24 ->0x4f30',
            'report mode0 skips SET48/SET52 and submits report5000 through0x16660',
            'named kadabra registration binds SET callback0x2397c; forwards ordinary features to0x736c',
            'SET50 table target0x76e8 requires1data byte and tails to0x7310',
            'mode0 (when changed) dispatches event3 at0x7334–0x7338 ->0x67bc',
            'event table0x31068+3*4 names kKadabraFSMEventStopScan',
        ],
        'tabletop_accel_chain':[
            'Accel vtable0x30edc+0x0c ->0x5804 reads8-byte row3:mode1,interval0',
            'vtable+0x20 ->0x5a78 selects native requested interval only for mode2; other modes force0',
            'a changed interval stores adapter+0xb0 and submits report0000000000 through0x16660',
            'native callback0x5af0 immediately returns when adapter+0xb0==0',
            'generic adapter mode1 path0x586a only accepts inputs with byte0x19==1; no physical interpretation of that byte asserted',
        ],
        'e9_relation':{'worker':'0x4090–0x40b8','start_method':'0x2a12','collection_flag':'algorithm+0x920',
            'overrides_source_policy':False,'forces_source_sampling':False,
            'reason':'worker directly invokes start/reset on existing algorithm; start only resets statistics and sets collection flag'},
        'internal_native_payloads':{
            'tabletop_kadabra_report_mode':'5000','tabletop_accel_requested_interval':'0000000000',
            'optical_active_mode':'5001','optical_active_interval_if_changed':'52127a0000',
            'accel_active_interval_if_changed':'00204e0000',
            'tabletop_does_not_send':'5200000000',
            'note':'These are firmware-internal service writes, not AACP opcodes or newly proposed host commands.'},
        'capture_relation':{'observed':'new capture reports TABLETOP before E9 and on later D9; returned optical extrema remain reset seeds',
            'interpretation':'consistent with initialized TABLETOP source policy remaining in effect while E9 opens only statistics collection',
            'not_observed':'actual internal mode/interval writes, return statuses, runtime table contents or physical sensor power'},
        'limits':[
            'Policy tables are initialized defaults in writable RAM, not a runtime readback from the capture.',
            'Interval values20000 and31250 remain native words; no physical time unit or frequency is assigned.',
            'Current control words are raw u16 fields; no LED identity, physical current unit or special0xffff interpretation is assigned.',
            'StopScan is a concrete native FSM event; physical power-off or successful hardware completion is not established.',
            'The accel gate belongs to this IED adapter; it does not prove global accelerometer inactivity.',
            'Mode1 generic accel input gate is preserved; TABLETOP does not justify claiming all motion detection is disabled.',
            'No new active host request or state override is proposed.',
        ],
        'regions':[{'label':label,'start':hex(start),'end_exclusive':hex(end),'sha256':sha(b[start:end])} for label,start,end in REGIONS],
        'verification':{'anchors':len(ANCHORS),'pointer_words':len(WORDS),'direct_branches':len(CALLS),
            'state_names':10,'native_selector_targets':2,'policy_rows':10,'all_passed':True},
    }
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'sampling-policy-evidence.json').write_text(json.dumps(result,indent=2)+'\n')
    if a.disassemble:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN)
        with (a.out/'bounded-proof.txt').open('w') as f:
            f.write('RTPF SHA256 '+RTPF_SHA+'\nOffsets are file offsets. Literal/table bytes below are printed as data.\n')
            for label,start,end in REGIONS:
                f.write(f'\n{label}: {start:#x}..{end:#x}\n')
                ins=list(md.disasm(b[start:end],start));assert sum(len(i.bytes) for i in ins)==end-start,label
                for i in ins:f.write(f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:12} {i.op_str}\n')
            f.write('\nInitialized policies (data):\n')
            for r in rows:f.write(json.dumps(r)+'\n')
            f.write('\nRelevant pointer words (data):\n')
            for at,v in WORDS.items():f.write(f'{at:08x}: {v:08x}\n')
            f.write('\nfwsg segment rows (data):\n'+b[table:table+count*32].hex()+'\n')
            f.write('\nNative selector target data:\n'+json.dumps(selectors)+'\n')
            f.write('\nEvent strings:\n'+cstr(b,0x3520e)+'\n'+cstr(b,0x35228)+'\n')
    print(json.dumps(result['verification']))

if __name__=='__main__':main()
