#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay original 9B47 tracker limit and setup instructions offline.

Requires Unicorn. The frequency getter supplies a controlled readback and the
scheduled-adjustment/update-complete methods record calls without hardware or
scheduler activity. Setup stops before manager operations; two unrelated
preparation methods are stubbed. No device or network access occurs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A15, UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC,
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP,
    UC_ARM_REG_LR, UC_ARM_REG_PC,
)

SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
OBJ = 0x20076f00
MANAGER = 0x20180000
CONFIG = 0x20181000
VTABLE = 0x20182000
TIME = 0x20183000
SP = 0x202fe000
STOP = 0x2f0000
PREPARE = 0x2f0100
STAMP = (0x12345678, 0x23456789)


def signed(v):
    return v - (1 << 32) if v >= 1 << 31 else v


class Replay:
    def __init__(self, firmware, frequency=12288000):
        self.frequency = frequency
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # An execution profile, not a claim about the physical CPU model.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xf << 20)
        self.u.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.steps = 0
        self.calls = []
        self.boundaries = []
        self.setup_result = None
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, a, v):
        self.u.mem_write(a, struct.pack('<I', v & 0xffffffff))

    def r32(self, a):
        return struct.unpack('<I', self.u.mem_read(a, 4))[0]

    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, a, size, data):
        self.steps += 1
        if a == STOP:
            u.emu_stop()
        elif a == 0x162430:
            u.mem_write(u.reg_read(UC_ARM_REG_R1), struct.pack('<f', self.frequency))
            self.boundaries.append('PLL frequency readback supplies controlled float')
            self.ret()
        elif a == 0x141154:
            p = u.reg_read(UC_ARM_REG_R2)
            self.calls.append({'method': 'scheduled adjustment',
                               'signed_argument': signed(u.reg_read(UC_ARM_REG_R1)),
                               'time_words': list(struct.unpack('<2I', u.mem_read(p, 8)))})
            self.boundaries.append('scheduled adjustment records arguments; returns success')
            self.ret()
        elif a == 0x13098c:
            self.calls.append({'method': 'update complete'})
            self.boundaries.append('update-complete state machine records call; returns success')
            self.ret()
        elif a in (0x1c9c1c, 0x1c9eb2, 0x1c9c5e):
            self.boundaries.append(f'error logging helper 0x{a:x} suppressed')
            self.ret()
        elif a in (PREPARE, 0x13b440):
            self.boundaries.append(f'pre-setup preparation 0x{a:x} returns success')
            self.ret()
        elif a == 0x13aba6:
            p = u.reg_read(UC_ARM_REG_SP) + 0x60
            self.setup_result = list(struct.unpack('<6I', u.mem_read(p, 24)))
            u.emu_stop()

    def execute(self, entry):
        self.u.reg_write(UC_ARM_REG_SP, SP)
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(entry | 1, STOP + 2, count=20000)
        assert self.u.reg_read(UC_ARM_REG_PC) in (STOP, 0x13aba6)

    def clamp(self, name, request, deviation, previous, step_cap, total_cap,
              expected, state=0x75706474):
        self.frequency = 12288000 + deviation
        self.w32(OBJ, 0x23f3a8)  # Actual installed A2DPSourceTracker table.
        self.w32(OBJ + 0x1c, OBJ + 0x108)
        self.w32(OBJ + 0x110, state)
        self.w32(OBJ + 0x6c, previous)
        self.w32(OBJ + 0xb4, step_cap)
        self.w32(OBJ + 0xb8, total_cap)
        self.w32(OBJ + 0x21c, 0x2001126c)
        self.u.mem_write(TIME, struct.pack('<2I', *STAMP))
        self.u.reg_write(UC_ARM_REG_R0, OBJ)
        self.u.reg_write(UC_ARM_REG_R1, request & 0xffffffff)
        self.u.reg_write(UC_ARM_REG_R2, TIME)
        self.execute(0x141810)
        result = {
            'name': name, 'input_request': request, 'readback_deviation': deviation,
            'previous_step': previous, 'step_cap': step_cap, 'total_cap': total_cap,
            'state_fourcc_value': f'0x{state:08x}',
            'stored_request': signed(self.r32(OBJ + 0x68)),
            'stored_step': signed(self.r32(OBJ + 0x6c)),
            'return': f'0x{self.u.reg_read(UC_ARM_REG_R0):08x}',
            'calls': self.calls, 'instructions': self.steps,
            'controlled_boundaries': self.boundaries,
        }
        actual = (result['stored_request'], result['stored_step'],
                  self.calls[0].get('signed_argument') if self.calls else None,
                  self.calls[0]['method'] if self.calls else None, result['return'])
        assert actual == expected, (name, actual, expected)
        if self.calls and self.calls[0]['method'] == 'scheduled adjustment':
            assert self.calls[0]['time_words'] == list(STAMP)
        return result

    def setup(self, selector, expected):
        self.w32(MANAGER, VTABLE)
        self.w32(VTABLE + 0xc8, PREPARE | 1)
        # Controlled fields used by the setup block; these are synthetic inputs.
        self.w32(MANAGER + 0x58, 0x11223344)
        self.u.mem_write(CONFIG, struct.pack('<5I', 1, 25, 100, 1, selector))
        self.u.reg_write(UC_ARM_REG_R0, MANAGER)
        self.u.reg_write(UC_ARM_REG_R1, CONFIG)
        self.execute(0x13aaa0)
        assert self.setup_result == expected, (selector, self.setup_result, expected)
        return {'raw_setup_selector': selector, 'dynamic_config_u32': self.setup_result,
                'instructions': self.steps, 'controlled_boundaries': self.boundaries,
                'stop': 'before setup argument+0x0c path selection and configuration delivery'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    firmware = a.rkof.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    scheduled = 'scheduled adjustment'
    complete = 'update complete'
    ok = '0x00000000'
    # Expected outcomes are explicit boundary examples, not a second clamp implementation.
    fixtures = [
        ('small positive', 1, 0, 0, 122, 921, (1, 1, 1, scheduled, ok)),
        ('step positive', 500, 0, 0, 122, 921, (500, 122, 122, scheduled, ok)),
        ('step negative', -500, 0, 0, 122, 921, (-500, -122, -122, scheduled, ok)),
        ('positive total bound', 500, 900, 1, 122, 921, (21, 21, 921, scheduled, ok)),
        ('negative total bound', -500, -900, -1, 122, 921, (-21, -21, -921, scheduled, ok)),
        ('positive bound becomes zero', 100, 921, 1, 122, 921, (0, 0, None, complete, ok)),
        ('negative bound becomes zero', -100, -921, -1, 122, 921, (0, 0, None, complete, ok)),
        ('outlying readback corrected', -10, 1000, 1, 122, 921, (-79, -79, 921, scheduled, ok)),
        ('zero input with outlying readback', 0, 1000, 1, 122, 921, (-79, -79, 921, scheduled, ok)),
        ('direct zero at baseline', 0, 0, 0, 122, 921, (0, 0, None, complete, ok)),
        ('no previous step', 20, 900, 0, 122, 921, (20, 20, 20, scheduled, ok)),
        ('previous step exists', 20, 900, 1, 122, 921, (20, 20, 920, scheduled, ok)),
        ('larger step boundary', 614, 0, 0, 614, 122880, (614, 614, 614, scheduled, ok)),
        ('larger step exceeded', 1000, 0, 0, 614, 122880, (1000, 614, 614, scheduled, ok)),
        ('larger total boundary', 1000, 122800, 1, 614, 122880, (80, 80, 122880, scheduled, ok)),
        ('zero total cap', 100, 0, 0, 614, 0, (0, 0, None, complete, ok)),
    ]
    results = [Replay(firmware).clamp(*v) for v in fixtures]
    for state in (0x70617570, 0x73747570):
        results.append(Replay(firmware).clamp('other allowed state', 1, 0, 0, 122, 921,
                                             (1, 1, 1, scheduled, ok), state))
    results.append(Replay(firmware).clamp('rejected state', 1, 0, 0, 122, 921,
                                         (0, 0, None, None, '0xe00002c9'), 0))
    setups = [Replay(firmware).setup(k, v) for k, v in [
        (0, [100, 100, 10, 122, 921, 0]),
        (1, [100, 500, 10, 614, 122880, 1]),
        (2, [100, 500, 10, 614, 0, 2]),
    ]]
    output = {'image_sha256': SHA, 'unicorn_version': unicorn.__version__,
              'scope': 'bounded tracker and setup execution, not closed-loop or live audio',
              'clamp_cases': results, 'setup_cases': setups}
    text = json.dumps(output, indent=2) + '\n'
    if a.out:
        a.out.write_text(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
