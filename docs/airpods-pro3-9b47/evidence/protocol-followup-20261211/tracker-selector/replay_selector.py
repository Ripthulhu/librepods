#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the PLL/ASRC selector transformation to HeadsetLRS setup entry.

Start at either already-selected callback branch with explicit synthetic
registers/global field. Original helper, API, formatter and property-switch
instructions run. Graph lookup alone is controlled: it resolves lrsM to the
source-proven installed HeadsetLRS object. Stop before setup mutates trackers.
No device, logging, queued callback, clock adjustment or physical stream runs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (UC_CPU_ARM_CORTEX_A15, UC_ARM_REG_R0,
    UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4,
    UC_ARM_REG_R8, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
SEQ = 0x20076388
LRS = 0x20081e50
STATE = 0x20118154
GRAPH = 0x20190000
VTABLE = 0x20191000
PROPERTY = 0x2f0100
STOP = 0x2f0000
SP = 0x202fe000


def run(firmware, kind, request_type):
    u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
    u.mem_map(0, 0x300000)
    u.mem_write(0, firmware)
    u.mem_map(0x20000000, 0x300000)
    def w32(p, v): u.mem_write(p, struct.pack('<I', v))
    def r32(p): return struct.unpack('<I', u.mem_read(p, 4))[0]
    w32(SEQ, 0x23c198)
    w32(SEQ + 0x174, GRAPH)
    w32(LRS, 0x23e1fc)
    w32(STATE + 0x1c, kind)
    w32(GRAPH, VTABLE)
    w32(VTABLE + 0x34, PROPERTY | 1)
    result = {'raw_clock_field': kind, 'callback_request_type': request_type,
              'stubbed_boundary': 'graph property lookup resolves lrsM to installed LRS object'}
    steps = 0
    def hook(uc, address, size, data):
        nonlocal steps
        steps += 1
        if address == PROPERTY:
            component, prop = uc.reg_read(UC_ARM_REG_R1), uc.reg_read(UC_ARM_REG_R2)
            payload = uc.reg_read(UC_ARM_REG_R3)
            width = r32(uc.reg_read(UC_ARM_REG_SP))
            assert (component, prop, width) == (0x6c72734d, 0x200, 24)
            result['property_call'] = {'component': hex(component), 'property': hex(prop), 'bytes': width}
            result['payload_words'] = list(struct.unpack('<6I', uc.mem_read(payload, 24)))
            # Controlled lookup boundary; original installed property method runs.
            uc.reg_write(UC_ARM_REG_R0, LRS)
            uc.reg_write(UC_ARM_REG_R1, prop)
            uc.reg_write(UC_ARM_REG_R2, payload)
            uc.reg_write(UC_ARM_REG_R3, width)
            uc.reg_write(UC_ARM_REG_PC, r32(0x23e1fc + 0x4c))
        elif address == 0x13aaa0:
            assert uc.reg_read(UC_ARM_REG_R0) == LRS
            words = list(struct.unpack('<6I', uc.mem_read(uc.reg_read(UC_ARM_REG_R1), 24)))
            expected = [0x61, 250, 5000, request_type + 1, int(kind == 1), STATE + 0x28]
            assert words == expected, (words, expected)
            assert words == result['payload_words']
            result['setup_input_words'] = words
            result['selected_profile'] = 'PLL' if words[4] else 'ASRC'
            uc.emu_stop()
        elif address in (0x2456c, 0x1cc83e):
            raise AssertionError(f'Unexpected error branch at 0x{address:x}')
    u.hook_add(UC_HOOK_CODE, hook)
    u.reg_write(UC_ARM_REG_SP, SP)
    u.reg_write(UC_ARM_REG_LR, STOP | 1)
    u.reg_write(UC_ARM_REG_R4, STATE)
    u.reg_write(UC_ARM_REG_R8, 0)  # Explicit synthetic channel selection.
    entry = 0x10b12a if request_type == 0 else 0x10b11e
    u.emu_start(entry | 1, STOP, count=20000)
    assert u.reg_read(UC_ARM_REG_PC) == 0x13aaa0
    result['instructions'] = steps
    result['entry'] = hex(entry)
    result['stop'] = 'HeadsetLRSClientManager setup entry, before executing setup'
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    b = a.rkof.read_bytes()
    assert len(b) == SIZE and hashlib.sha256(b).hexdigest() == SHA
    result = {'image_sha256': SHA, 'unicorn_version': unicorn.__version__,
              'scope': 'explicit branch entry to original setup entry; controlled graph lookup',
              'cases': [run(b, kind, request_type) for request_type in (0, 1)
                        for kind in (0, 1, 2, 0xffffffff)]}
    text = json.dumps(result, indent=2) + '\n'
    if a.out: a.out.write_text(text)
    else: print(text, end='')


if __name__ == '__main__':
    main()
