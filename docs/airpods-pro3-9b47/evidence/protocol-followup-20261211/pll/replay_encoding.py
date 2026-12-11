#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay original PLL fraction encoders and getter with a controlled register.

Only the register read/write methods are replaced. No hardware access occurs.
The software encoders, getters, and their helper instructions execute unchanged.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import *

SHA = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
OBJ, OUT, SP, STOP = 0x20180000, 0x20181000, 0x202fe000, 0x2f0000


def bits(v):
    return struct.unpack('<I', struct.pack('<f', v))[0]


class Replay:
    def __init__(self, firmware):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xf << 20)
        self.u.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        self.w32(OBJ+0x3c, 0x20182000)
        self.register = 0xa0000000
        self.calls = []
        self.steps = 0
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, at, v):
        self.u.mem_write(at, struct.pack('<I', v))

    def r32(self, at):
        return struct.unpack('<I', self.u.mem_read(at, 4))[0]

    def ret(self):
        self.u.reg_write(UC_ARM_REG_R0, 0)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, at, size, data):
        self.steps += 1
        if at == STOP:
            u.emu_stop()
        elif at == 0x166196:
            # The original helper already placed the destination at stack + 0.
            dst = self.r32(u.reg_read(UC_ARM_REG_SP))
            self.w32(dst, self.register)
            self.calls.append({'method':'controlled_register_read',
                               'offset':hex(u.reg_read(UC_ARM_REG_R2)),
                               'value':hex(self.register)})
            self.ret()
        elif at == 0x1661e8:
            sp = u.reg_read(UC_ARM_REG_SP)
            mask, value = self.r32(sp), self.r32(sp+4)
            self.calls.append({'method':'controlled_register_write',
                               'offset':hex(u.reg_read(UC_ARM_REG_R2)),
                               'mask':hex(mask),'value':hex(value)})
            self.register = (self.register & (~mask & 0xffffffff)) | (value & mask)
            self.ret()

    def run(self, entry, fraction=0):
        self.calls, self.steps = [], 0
        self.u.reg_write(UC_ARM_REG_SP, SP)
        self.u.reg_write(UC_ARM_REG_R0, OBJ)
        self.u.reg_write(UC_ARM_REG_R1, OUT)
        self.u.reg_write(UC_ARM_REG_R2, OUT+4)
        self.u.reg_write(UC_ARM_REG_S0, bits(fraction))
        self.u.reg_write(UC_ARM_REG_LR, STOP|1)
        self.u.mem_write(OUT, b'\xa5'*8)
        self.u.emu_start(entry|1, STOP+2, count=10000)
        assert self.u.reg_read(UC_ARM_REG_PC) == STOP
        result={'entry':hex(entry),'return':hex(self.u.reg_read(UC_ARM_REG_R0)),
                'steps':self.steps,'controlled_calls':self.calls,
                'output_words':[hex(self.r32(OUT)),hex(self.r32(OUT+4))]}
        assert result['return']=='0x0'
        return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof',type=Path,required=True)
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    firmware=a.rkof.read_bytes()
    assert len(firmware)==2546848 and hashlib.sha256(firmware).hexdigest()==SHA
    r=Replay(firmware)
    cases=[]
    values=[0.0,2**-24,0.25,1-2**-24,1.0,-2**-24,-0.25,-1+2**-24,-1.0]
    for fraction in values:
        r.register=0xa0000000
        direct=r.run(0x1663dc,fraction)
        encoded=r.register & 0x01ffffff
        assert len(direct['controlled_calls'])==1
        assert direct['controlled_calls'][0]['method']=='controlled_register_write'
        assert direct['controlled_calls'][0]['mask']=='0x1ffffff'
        r.register=0xa0000000
        dma=r.run(0x1664d8,fraction)
        assert dma['output_words'][0]=='0x4246e020'
        dma_word=int(dma['output_words'][1],16)
        assert dma_word==(0xa0000000|encoded)
        r.register=dma_word
        getter=r.run(0x166570)
        decoded=struct.unpack('<f',struct.pack('<I',int(getter['output_words'][0],16)))[0]
        expected=0.0 if abs(fraction)==1.0 else fraction
        assert decoded==expected,(fraction,encoded,decoded)
        cases.append({'input_fraction':fraction,'encoded_low_25_bits':hex(encoded),
                      'software_readback_fraction':decoded,'direct_encoder':direct,
                      'dma_encoder':dma,'fraction_getter':getter})
    result={'all_passed':True,'source_sha256':SHA,'unicorn_version':unicorn.__version__,
            'scope':'original direct and DMA encoding plus software readback; only register read/write methods are controlled; no hardware validation',
            'cases':cases}
    text=json.dumps(result,indent=2)+'\n'
    if a.out:a.out.write_text(text)
    else:print(text,end='')


if __name__=='__main__':main()
