#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 ST5 context-retirement source and optional rendered proof."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB
from capstone.arm_const import ARM_OP_IMM

HERE=Path(__file__).resolve().parent
SIZE=2546848
SHA='576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(value,label):
    if not value:
        raise AssertionError(label)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof',required=True,type=Path)
    p.add_argument('--out',type=Path)
    p.add_argument('--proof',type=Path)
    a=p.parse_args()
    b=a.rkof.read_bytes()
    require(len(b)==SIZE and hashlib.sha256(b).hexdigest()==SHA,'Pinned private image')
    spec=json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image']=={'name':'rkof.bin','bytes':SIZE,'sha256':SHA},'Declared identity')
    md=Cs(CS_ARCH_ARM,CS_MODE_THUMB);md.detail=True
    lines=['9B47 bounded ST5 application-context retirement evidence','RKOF SHA-256: '+SHA,
           'Addresses are file offsets unless explicitly labeled RAM. Data is not disassembled as code.','']
    instruction_sizes={};total=0
    for row in spec['regions']:
        start,end=int(row['start'],0),int(row['end_exclusive'],0)
        require(0<=start<end<=len(b),row['label']+' bounds')
        raw=b[start:end];total+=len(raw)
        require(hashlib.sha256(raw).hexdigest()==row['sha256'],row['label']+' bytes')
        lines += [f"## {row['label']}: {start:#x}..{end:#x} exclusive, {row['kind']}",'SHA-256: '+row['sha256']]
        if row['kind']=='code':
            ins=list(md.disasm(raw,start))
            require(sum(i.size for i in ins)==len(raw),row['label']+' complete instructions')
            for i in ins:
                instruction_sizes[i.address]=i.size
                lines.append(f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}'.rstrip())
        else:
            require(row['kind']=='data','Data declaration')
            lines += [f'{at:08x} {b[at:min(at+16,end)].hex()}' for at in range(start,end,16)]
        lines.append('')
    for row in spec['words']:
        require(struct.unpack_from('<I',b,int(row['at'],0))[0]==int(row['value'],0),'Pinned word '+row['at'])
    for row in spec['instruction_anchors']:
        at=int(row['at'],0);i=next(md.disasm(b[at:at+4],at))
        require((i.bytes.hex(),i.mnemonic,i.op_str)==(row['bytes'],row['mnemonic'],row['operands']),'Anchor '+row['at'])
    for row in spec['direct_branches']:
        at=int(row['at'],0);i=next(md.disasm(b[at:at+4],at))
        require(i.mnemonic.startswith(('b','cb')) and i.operands[-1].type==ARM_OP_IMM and
                i.operands[-1].imm==int(row['target'],0),'Branch '+row['at'])
    for at,size in spec['reached_instruction_sizes']:
        require(instruction_sizes.get(int(at,0))==size,'Executed instruction coverage '+at)
    decoded={
        'a2dp_reason1_target':hex(0x78a46+2*b[0x78a47]),
        'hfp_reason1_target':hex(0x7d522+2*b[0x7d523]),
        'app5_dispatch':hex(0x8f9dc+2*b[0x8f9e1]),
        'app9_dispatch':hex(0x8f9dc+2*b[0x8f9e5]),
        'a2dp_st5_app_event':struct.unpack_from('<I',b,0x238f78)[0],
        'hfp_st5_app_event':struct.unpack_from('<I',b,0x238f74)[0],
        'app5_analytics_code':hex(struct.unpack_from('<I',b,0x22ed94)[0]),
        'app9_analytics_code':hex(struct.unpack_from('<I',b,0x22eda4)[0]),
    }
    require(decoded=={'a2dp_reason1_target':'0x78a70','hfp_reason1_target':'0x7d556',
                     'app5_dispatch':'0x8fa76','app9_dispatch':'0x8fa8e',
                     'a2dp_st5_app_event':5,'hfp_st5_app_event':9,
                     'app5_analytics_code':'0x20','app9_analytics_code':'0x22'},'Independent switch/table decoding')
    lines += ['## Independently decoded mappings',json.dumps(decoded,indent=2)]
    proof='\n'.join(lines).rstrip()+'\n'
    if a.proof:a.proof.write_text(proof)
    result={'result':'PASS','source_sha256':SHA,'bounded_regions':len(spec['regions']),'bounded_bytes':total,
            'words':len(spec['words']),'instruction_anchors':len(spec['instruction_anchors']),
            'direct_branches':len(spec['direct_branches']),'executed_instructions_covered':len(spec['reached_instruction_sizes']),
            'decoded':decoded,'proof_sha256':hashlib.sha256(proof.encode()).hexdigest()}
    encoded=json.dumps(result,indent=2)+'\n'
    if a.out:a.out.write_text(encoded)
    print(encoded,end='')


if __name__=='__main__':main()
