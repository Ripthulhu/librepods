#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded Pro 3 / 9B47 SCM-to-Mando timestamp and header clock evidence.

Offline, read-only firmware analysis; no device or network operations. Requires
Capstone 5. All addresses are RTPF image offsets except explicit RAM/MMIO values.
The private firmware remains an external input; only bounded excerpts are emitted.
"""
import argparse,hashlib,json,struct
from pathlib import Path
from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_MCLASS
from capstone.arm import ARM_OP_MEM,ARM_REG_PC
HERE=Path(__file__).resolve().parent
SHA='5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'
SIZE=238176

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--rtpf',type=Path,required=True);p.add_argument('--out',type=Path,required=True)
 a=p.parse_args();b=a.rtpf.read_bytes();assert len(b)==SIZE;assert hashlib.sha256(b).hexdigest()==SHA
 spec=json.loads((HERE/'proof-spec.json').read_text());assert spec['image']=={'bytes':SIZE,'sha256':SHA}
 proof=['# Pro 3 / 9B47 RTPF SCM timestamp and adjustable header clock bounded proof',f'# size={SIZE} sha256={SHA}',
        '# Addresses are image offsets; RAM mapping is file0x38000 -> RAM0x20a00000.','']
 md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_MCLASS);md.detail=True
 total=0
 for r in spec['regions']:
  start,end=int(r['start'],0),int(r['end_exclusive'],0);data=b[start:end]
  assert hashlib.sha256(data).hexdigest()==r['sha256'],r['label']
  proof.extend([f"## {r['label']} [{start:#x}, {end:#x})",f"sha256={r['sha256']}"])
  decoded=list(md.disasm(data,start));assert sum(i.size for i in decoded)==len(data),(r['label'],'incomplete disassembly')
  for i in decoded:
   annotation=''
   if i.mnemonic.startswith('ldr'):
    for op in i.operands:
     if op.type==ARM_OP_MEM and op.mem.base==ARM_REG_PC:
      off=((i.address+4)&~3)+op.mem.disp
      if 0<=off<=len(b)-4:annotation=f' ; literal[{off:#x}]={struct.unpack_from("<I",b,off)[0]:#x}'
   proof.append(f'{i.address:08x}  {i.bytes.hex():<10}  {i.mnemonic:<9} {i.op_str}{annotation}')
  total+=len(data);proof.append('')
 for w in spec['words']:
  off=int(w['offset'],0);v=int(w['value'],0)
  assert struct.unpack_from('<I',b,off)[0]==v,w['label']
  proof.append(f"word {off:#x} = {v:#x} ; {w['label']}")
 for s in spec['strings']:
  off=int(s['offset'],0);raw=s['text'].encode()+b'\0';assert b[off:off+len(raw)]==raw
  proof.append(f"string {off:#x} = {s['text']!r}")
 scm14=0xd0e8+2*struct.unpack_from('<H',b,0xd0e8+2*(0x14-1))[0]
 clock3=0xefbc+2*b[0xefbc+3-1]
 assert scm14==0xd310 and clock3==0xf054
 proof.append(f'SCM operation0x14 dispatch: {scm14:#x}; clock operation3 dispatch: {clock3:#x}')
 report={'pass':True,'image':spec['image'],'verified_regions':len(spec['regions']),'bounded_code_bytes':total,'verified_words':len(spec['words']),
 'source_pair_route':['Mando auxiliary SCM channel1 uses initialized timestamp-enabled configuration at RAM0x20a01648.',
  'SCM ring decoder0xc938 reads [high_with_metadata, low], masks high&0x1fffffff, and returns [low, high].',
  'SCM completion0x17d22 invokes callback through0x25b6a; callback0x25b8a saves the pair at Mando wrapper+0x50/+0x54.',
  'Data-read callback0x25ae8 uses the saved pair, not the timestamp argument of that later callback, to update shared Mando state.',
  'Mando thread0x23d64 places the shared pair into message+5/+9, already traced to Neo report01+12/+16.'],
 'header_clock_route':['Header adapter0x27aa8 calls the adjustable clock object at RAM0x20a00700.',
  'Read0xf200 obtains raw low32 plus masked high16 from MMIO0x44080008/0x4408000c and applies software offset.',
  'Optional backward-set hold is gated by object+0x55 bit0; it is initially clear and configurable through operation0x3e.',
  'Initial scale field=1000000; conversion methods use reciprocal factors with constant1000000; header read itself does not call either conversion.'],
 'limits':['No live capture or hardware operations.',
  'The low29 mask on the source high word does not establish a61-bit physical counter.',
  'The physical SCM timestamp source, units, epoch, reset/continuity behavior and relation to the adjusted header clock remain unclosed.',
  'No gesture duration, dispatch latency or radio delay can safely be inferred by subtracting the two report fields from this proof alone.',
  'Header clock offset/hold cases show supported code behavior; they do not prove which adjustment operations occur in an actual session.']}
 a.out.mkdir(parents=True,exist_ok=True)
 (a.out/'bounded-proof.txt').write_text('\n'.join(proof)+'\n')
 (a.out/'verification.json').write_text(json.dumps(report,indent=2)+'\n')
 print(json.dumps({k:report[k]for k in ('pass','verified_regions','bounded_code_bytes','verified_words')}))
if __name__=='__main__':main()
