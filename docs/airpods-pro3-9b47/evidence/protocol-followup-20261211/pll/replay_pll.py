#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded instruction replay of 9B47 PLL setup, correction and reset.

Hardware divider accessors and DMA-pair preparation use controlled replies. Lock/unlock
are suppressed; explicitly listed logging-only regions are bypassed. All
field initialization, float arithmetic, range conditions, result stores and
return decisions run as original instructions. No device or network I/O.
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
SIZE = 2546848
OBJ = 0x20180000
OUT = 0x20181000
SP = 0x202fe000
STOP = 0x2f0000


def f32(v):
    return struct.unpack("<f", struct.pack("<f", v))[0]


def fbits(v):
    return struct.unpack("<I", struct.pack("<f", v))[0]


class Replay:
    def __init__(self, firmware):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xf << 20)
        self.u.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        self.w32(OBJ, 0x242158)
        self.w32(OBJ + 0x1c, 0x20182000)
        self.w32(OBJ + 0x20, 40000000)
        self.integer = 10
        self.fraction = 0.25
        self.refdiv = 2
        self.outdiv = 16
        self.setter_status = 0
        self.dma_status = 0
        self.integer_status = 0
        self.steps = 0
        self.calls = []
        self.log_skips = []
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, at, value):
        self.u.mem_write(at, struct.pack("<I", value))

    def rf(self, at):
        return struct.unpack("<f", self.u.mem_read(at, 4))[0]

    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, at, size, data):
        self.steps += 1
        if at == STOP:
            u.emu_stop()
            return
        if at in (0x168300, 0x16834c):
            self.ret(0)
        elif at in (0x166650, 0x16669c, 0x1665fc, 0x166570):
            dst = u.reg_read(UC_ARM_REG_R1)
            if at == 0x1665fc and self.integer_status:
                self.calls.append({"accessor": "integer", "status": self.integer_status})
                self.ret(self.integer_status)
                return
            if at == 0x166570:
                u.mem_write(dst, struct.pack("<f", self.fraction))
                kind, value = "fraction", self.fraction
            else:
                kind, value = {0x166650:("reference_divider",self.refdiv),
                               0x16669c:("output_divider",self.outdiv),
                               0x1665fc:("integer",self.integer)}[at]
                self.w32(dst,value)
            self.calls.append({"accessor": kind, "value": value, "status": 0})
            self.ret(0)
        elif at == 0x1663dc:
            value = struct.unpack("<f", struct.pack("<I", u.reg_read(UC_ARM_REG_S0)))[0]
            self.calls.append({"accessor": "set_fraction", "value": value,
                               "status": self.setter_status})
            if not self.setter_status:
                self.fraction = value
            self.ret(self.setter_status)
        elif at == 0x1664d8:
            value = struct.unpack("<f", struct.pack("<I", u.reg_read(UC_ARM_REG_S0)))[0]
            self.calls.append({"accessor": "prepare_dma_fraction", "value": value,
                               "status": self.dma_status,
                               "synthetic_address": "0x12345678"})
            if not self.dma_status:
                self.w32(u.reg_read(UC_ARM_REG_R1), 0x12345678)
                self.w32(u.reg_read(UC_ARM_REG_R2), fbits(value))
            self.ret(self.dma_status)
        else:
            # Skip only formatting/logging and its temporary logger registers.
            # Error literals and original return branches execute separately.
            skip = {
                0x161d3e:0x161d5c, 0x161d8e:0x161db8,
                0x1621da:0x16227c, 0x16227e:0x162298,
                0x1622a4:0x162298,
                0x1620e6:0x16209e, 0x162100:0x16209e,
                0x16211a:0x16209e,
                0x1620b0:0x1620b6, 0x1620b8:0x16209e,
                0x1620ca:0x1620d0, 0x1620d2:0x16209e,
                0x161f30:0x161f48,
                0x16239e:0x162356, 0x1623b8:0x162356,
            }
            if at in skip:
                self.log_skips.append({"from":hex(at),"resume":hex(skip[at])})
                u.reg_write(UC_ARM_REG_PC, skip[at] | 1)
            elif at in (0x2456c, 0x1cc83e):
                raise AssertionError(f"Unexpected assertion path {at:#x}")

    def run(self, entry, adjustment=0, output=OUT):
        self.steps = 0
        self.calls = []
        self.log_skips = []
        self.u.reg_write(UC_ARM_REG_SP, SP)
        self.u.reg_write(UC_ARM_REG_R0, OBJ)
        self.u.reg_write(UC_ARM_REG_R1, output)
        self.u.reg_write(UC_ARM_REG_R2, output + 4)
        self.u.reg_write(UC_ARM_REG_R8, 0x20183000)
        self.u.reg_write(UC_ARM_REG_S0, fbits(adjustment))
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.mem_write(OUT, b"\xa5"*8)
        self.u.emu_start(entry | 1, STOP + 2, count=20000)
        assert self.u.reg_read(UC_ARM_REG_PC) == STOP, hex(self.u.reg_read(UC_ARM_REG_PC))
        return {"entry":hex(entry),"adjustment":adjustment,
                "return":f"0x{self.u.reg_read(UC_ARM_REG_R0):08x}",
                "steps":self.steps,"calls":self.calls,"logging_regions_bypassed":self.log_skips,
                "scale":self.rf(OBJ+0x24),"nominal_frequency":self.rf(OBJ+0x28),
                "baseline_divider":self.rf(OBJ+0x2c),"saved_fraction":self.rf(OBJ+0x34),
                "changed_flag":self.u.mem_read(OBJ+0x38,1)[0],
                "controlled_current_fraction":self.fraction,
                "output_hex":bytes(self.u.mem_read(OUT,8)).hex()}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof",type=Path,required=True)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    firmware=a.rkof.read_bytes()
    assert len(firmware)==SIZE and hashlib.sha256(firmware).hexdigest()==SHA
    r=Replay(firmware)
    rows=[]
    def add(name,entry,adjustment=0):
        row=r.run(entry,adjustment);row["case"]=name;rows.append(row);return row
    init=add("initialize",0x161c88)
    assert init["return"]=="0x00000000"
    assert init["scale"]==f32(f32(2*16)/40000000)
    assert init["baseline_divider"]==10.25 and init["saved_fraction"]==0.25
    assert init["nominal_frequency"]==f32(10.25/init["scale"])
    positive=add("offset_from_baseline",0x162034,100000)
    repeat=add("same_offset_again",0x162034,100000)
    assert positive["return"]==repeat["return"]=="0x00000000"
    assert positive["controlled_current_fraction"]==repeat["controlled_current_fraction"]
    frequency=add("compute_frequency_after_offset",0x162430)
    measured=struct.unpack("<f",bytes.fromhex(frequency["output_hex"])[:4])[0]
    assert frequency["return"]=="0x00000000"
    assert abs(measured-(init["nominal_frequency"]+100000))<=4
    r.u.mem_write(OBJ+0x38,b"\0")
    zero=add("zero_is_normal_baseline_request",0x162034,0)
    assert zero["controlled_current_fraction"]==0.25 and zero["changed_flag"]==1
    assert any(c["accessor"]=="set_fraction" for c in zero["calls"])
    hi=add("positive_endpoint",0x162034,937500)
    assert hi["return"]=="0x00000000" and hi["controlled_current_fraction"]==1
    for name,value in [("above_positive_endpoint",937516),("negative_endpoint",-1562500)]:
        row=add(name,0x162034,value)
        assert row["return"]=="0xe00002e8"
        assert not any(c["accessor"]=="set_fraction" for c in row["calls"])
    near=add("inside_negative_endpoint",0x162034,-1562484)
    assert near["return"]=="0x00000000" and -1<near["controlled_current_fraction"]<0
    r.setter_status=0xe00002d6
    failed=add("reset_setter_failure",0x161f08)
    assert failed["return"]=="0x00000000" and failed["changed_flag"]==1
    assert failed["controlled_current_fraction"]==near["controlled_current_fraction"]
    r.setter_status=0
    restored=add("reset_success",0x161f08)
    assert restored["return"]=="0x00000000" and restored["changed_flag"]==0
    assert restored["controlled_current_fraction"]==0.25
    r.setter_status=0xe00002d6
    failed=add("direct_setter_failure",0x162034,100000)
    assert failed["return"]=="0xe00002d6" and failed["changed_flag"]==0
    r.setter_status=0
    r.integer_status=0xe00002d6
    failed=add("current_integer_read_failure",0x162034,100000)
    assert failed["return"]=="0xe00002d6"
    assert not any(c["accessor"]=="set_fraction" for c in failed["calls"])
    r.integer_status=0
    prepared=add("dma_offset_prepares_pair",0x1622e4,100000)
    assert prepared["return"]=="0x00000000" and prepared["changed_flag"]==1
    assert prepared["controlled_current_fraction"]==0.25
    assert any(c["accessor"]=="prepare_dma_fraction" and c["value"]==positive["controlled_current_fraction"] for c in prepared["calls"])
    r.u.mem_write(OBJ+0x38,b"\0")
    zero=add("dma_zero_is_normal_baseline_request",0x1622e4,0)
    assert zero["return"]=="0x00000000" and zero["changed_flag"]==1
    assert any(c["accessor"]=="prepare_dma_fraction" and c["value"]==0.25 for c in zero["calls"])
    failed=add("dma_range_failure_skips_pair_preparation",0x1622e4,937516)
    assert failed["return"]=="0xe00002e8"
    assert not any(c["accessor"]=="prepare_dma_fraction" for c in failed["calls"])
    r.dma_status=0xe00002d6
    failed=add("dma_pair_preparation_failure",0x1622e4,100000)
    assert failed["return"]=="0xe00002d6"
    assert failed["output_hex"]=="a5"*8
    r.dma_status=0
    r.w32(OBJ+0x24,0)
    unready=add("zero_scale_is_not_initialized",0x162034,100000)
    assert unready["return"]=="0xe00002d8" and not unready["calls"]
    result={"source_sha256":SHA,"unicorn_version":unicorn.__version__,
            "all_passed":True,"scope":"bounded instruction replay with controlled divider accessors and disclosed lock/log substitutions; no hardware validation", "cases":rows}
    text=json.dumps(result,indent=2)+"\n"
    if a.out:a.out.write_text(text)
    else:print(text,end="")


if __name__=="__main__":main()
