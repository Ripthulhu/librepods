#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify installed 9B47 reporter/completion source, using only stdlib."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE=Path(__file__).resolve().parent
SHA='576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE=2546848

def require(value,label):
 if not value: raise AssertionError(label)

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--rkof',type=Path,required=True)
 p.add_argument('--lifecycle-dir',type=Path)
 p.add_argument('--out',type=Path)
 a=p.parse_args()
 b=a.rkof.read_bytes();s=json.loads((HERE/'proof-spec.json').read_text())
 require(len(b)==SIZE and hashlib.sha256(b).hexdigest()==SHA,'RKOF identity')
 require(s['image']=={'bytes':SIZE,'sha256':SHA},'spec identity')
 for r in s['regions']+s['data_regions']:
  x,z=int(r['start'],0),int(r['end_exclusive'],0)
  require(z-x==r['bytes'] and hashlib.sha256(b[x:z]).hexdigest()==r['sha256'],r['label'])
 u16=lambda x:struct.unpack_from('<H',b,x)[0]
 u32=lambda x:struct.unpack_from('<I',b,x)[0]
 for r in s['words']:require(u32(int(r['offset'],0))==int(r['value'],0),str(r))
 def state(i):
  x=0x2394bc+8*i;first=u16(x);count=b[x+7]
  return dict(index=i,entry=b[x+2],exit=b[x+3],parent=b[x+4],child=b[x+5],depth=b[x+6],rows=[list(b[0x239504+3*j:0x239507+3*j]) for j in range(first,first+count)])
 for r in s['clock_states']:require(state(r['index'])==r,'clock state '+str(r['index']))
 for r in s['actions']:require(0x113aa6+2*b[0x113aa6+r['action']]==int(r['target'],0),'clock action '+str(r['action']))
 require(u32(0x1d536c)+0x20==0x20115f10,'reporter object from predecessor')
 require(u32(0x1d5540)+8==0x23ec3c and u32(0x23ec44)==0x128629,'installed reporter slot')
 require(u32(0x11063c)==0x10b1f5 and u32(0x110644)==0x12d64d,'installed completion pointers')
 require([9,1,6] in state(4)['rows'] and [9,1,6] in state(5)['rows'],'disable enters state6')
 require(state(6)['parent']==1 and [6,5,255] in state(1)['rows'],'completion105 accepted in parent state1')
 require(state(6)['rows']==[[12,9,0]],'derived completion109 action12 enters state0')
 require(0x113aa6+2*b[0x113aa6+6]==0x113b0e,'completion action6')
 require(0x113aa6+2*b[0x113aa6+12]==0x113aea,'completion action12')
 require(state(0)['entry']==19,'state0 later entry boundary')
 deps=[]
 if a.lifecycle_dir:
  for n,pin in s['baseline_scripts'].items():
   require(hashlib.sha256((a.lifecycle_dir/n).read_bytes()).hexdigest()==pin,'baseline '+n)
   deps.append(n)
 result={'result':'PASS','firmware_sha256':SHA,'code_regions':len(s['regions']),
         'data_regions':len(s['data_regions']),'bounded_bytes':sum(r['bytes'] for r in s['regions']+s['data_regions']),
         'literal_words':len(s['words']),'clock_states':len(s['clock_states']),'clock_actions':len(s['actions']),
         'baseline_scripts':deps}
 out=json.dumps(result,indent=2)+'\n'
 if a.out:a.out.write_text(out)
 else:print(out,end='')
if __name__=='__main__':main()
