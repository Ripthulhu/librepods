#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded gesture branch evidence and pinned public source, offline.

This verifies bytes, branch targets and source provenance. The decision model
is an explicitly limited transcription, not firmware execution or a device test.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
RKOF_SIZE = 2546848
RKOF_SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def direct_target(data, offset):
    a,b=struct.unpack_from('<HH',data,offset)
    require(a & 0xf800 == 0xf000 and b & 0xd000 in (0x9000,0xd000), 'not B.W/BL at '+hex(offset))
    s=(a>>10)&1
    i1=1^(((b>>13)&1)^s)
    i2=1^(((b>>11)&1)^s)
    delta=(s<<24)|(i1<<23)|(i2<<22)|((a&0x3ff)<<12)|((b&0x7ff)<<1)
    return offset+4+delta-((1<<25) if s else 0)


def wire_to_internal(mask):
    return sum((1 << internal) for wire,internal in enumerate((1,2,4,3,5,6)) if mask & (1<<wire))


def general_decision(mask, gesture, button_word=0):
    internal=wire_to_internal(mask)
    if button_word != 0 or internal & (1<<gesture):
        return 'classified callback; bypass native dispatcher'
    if internal & 2 and gesture in (2,4):
        return 'drop; bypass native dispatcher'
    return 'native fallback eligible'


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--repo', required=True, type=Path)
    p.add_argument('--receipt', type=Path)
    args=p.parse_args()
    data=args.rkof.read_bytes()
    require(len(data)==RKOF_SIZE and sha(data)==RKOF_SHA,'wrong RKOF')
    spec=json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image']==dict(bytes=RKOF_SIZE,sha256=RKOF_SHA),'wrong proof identity')
    total=0
    for r in spec['regions']:
        a,z=int(r['start'],0),int(r['end_exclusive'],0)
        require(0<=a<z<=len(data),'invalid region')
        raw=data[a:z]
        require(raw.hex()==r['bytes_hex'] and sha(raw)==r['sha256'],r['label'])
        total+=len(raw)
    for r in spec['direct_branches']:
        require(direct_target(data,int(r['at'],0))==int(r['target'],0),'branch '+r['at'])
    for r in spec['words']:
        require(struct.unpack_from('<I',data,int(r['offset'],0))[0]==int(r['value'],0),'literal '+r['offset'])
    def table(base,index,target):
        require(base+2*struct.unpack_from('<H',data,base+2*index)[0]==target,'table '+hex(base)+'/'+str(index))
    table(0x9643c,0x05-1,0x967e8)
    table(0x9643c,0x39-1,0x964c0)
    for action,target in {1:0x947f0,2:0x94844,12:0x9491c,13:0x948f8,
                          14:0x947c4,15:0x9492e,6:0x947dc,16:0x9494e,23:0x94884}.items():
        table(0x9467c,action-1,target)
    require(data[0x24266c:0x242672]==bytes.fromhex('05 06 08 07 03 04'),'gesture namespace map')
    require(data[0x24d6fa:0x24d6ff]==b'ATA\r\0','ATA string')
    require(data[0x24d6ff:0x24d708]==b'AT+CHUP\r\0','CHUP string')
    # Critical branch predicates / stores; the surrounding regions are also exact.
    anchors={
        0x96594:'0221', 0x965a0:'0422', 0x965aa:'1022', 0x965b4:'0822',
        0x965be:'2022', 0x965c8:'4022', 0x965da:'84f86330', 0x965e8:'84f86450',
        0x96606:'85f86440', 0x967fa:'0561', 0x9464e:'0069', 0x94650:'0028',
        0xe95bc:'1cb9', 0xe95be:'29fa00f1', 0xe95c4:'40d0',
        0xe95f4:'50b1', 0xe95fa:'07e0', 0xe9648:'5fea8971',
        0xe964e:'0228', 0xe9650:'dcd0', 0xe9652:'0428', 0xe9654:'dad0',
        0x16bb48:'0028', 0x16bb74:'19e0', 0x96262:'022a',
        0x7ac70:'1921', 0x7c8f0:'4421', 0x7c90c:'4621',
        0x947d8:'4b21', 0x9493e:'4c21',
    }
    for a,h in anchors.items():
        require(data[a:a+len(bytes.fromhex(h))]==bytes.fromhex(h),'anchor '+hex(a))
    # Model checks are not independent dynamic validation of the firmware.
    require(wire_to_internal(0x3f)==0x7e,'six-bit remap')
    for mask in range(256):
        require(wire_to_internal(mask)==wire_to_internal(mask&0x3f),'upper bits ignored in remap')
        for g in range(1,7):
            require(general_decision(mask,g,2).startswith('classified'),'ButtonSend nonzero precedence')
    require(general_decision(1,2).startswith('drop') and general_decision(1,4).startswith('drop'),'single secondary drop')
    require(general_decision(2,1)=='native fallback eligible','double-only retains single fallback')
    require(general_decision(8,1)=='native fallback eligible','hold-only retains click fallback')
    src=json.loads((HERE/'source-spec.json').read_text())
    for row in src['files']:
        raw=(args.repo/row['path']).read_bytes()
        require(len(raw)==row['bytes'] and sha(raw)==row['sha256'],'source '+row['path'])
        lines=raw.decode().splitlines()
        for ex in row['excerpts']:
            value='\n'.join(lines[ex['start_line']-1:ex['end_line']])+'\n'
            require(value==ex['text'] and sha(value.encode())==ex['sha256'],'source excerpt')
    masks={hex(m):{name:general_decision(m,g) for name,g in [('single',1),('double',2),('triple',4),('hold',3),('up',5),('down',6)]}
           for m in (0,1,2,4,7,8,15,16,32,63)}
    result=dict(all_passed=True,rkof_sha256=RKOF_SHA,bounded_regions=len(spec['regions']),
                bounded_firmware_bytes=total,direct_branches=len(spec['direct_branches']),
                literal_words=len(spec['words']),semantic_anchors=len(anchors),
                source_files=len(src['files']),source_commit=src['commit'],
                model_scope='After general consumer selects a nonzero host context and effective mask; separate swipe-family path is not represented by this model',
                general_path_model=masks,
                firmware_executed_or_emulated=False,device_requests_sent=0,
                live_suppression_capture_performed=False,
                limitations=['No universal absence of other firmware side effects established',
                             'No call or multipoint hardware validation',
                             'No readback protocol or disconnect reset guarantee established'])
    encoded=json.dumps(result,indent=2)+'\n'
    if args.receipt:
        args.receipt.write_text(encoded)
    print(encoded)


if __name__=='__main__':
    main()
