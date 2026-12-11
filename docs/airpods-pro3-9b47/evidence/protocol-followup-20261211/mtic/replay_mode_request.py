#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the 9B47 audio-mode callback and installed sequence getter.

Offline and read-only; requires the original pinned RKOF and Unicorn 2.x.
The original callback, its switch, real getter, 28-byte memcpy, and setter
wrapper execute. Stop at installed setter entry: no graph application, queued
completion or transport is simulated. A second bounded execution runs only
the setter's copy block, with explicitly supplied registers.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A15, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R8,
    UC_ARM_REG_R11, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
SEQ = 0x20076388
REQUEST = 0x20180000
LOG = 0x20181000
STACK = 0x202fe000
STOP = 0x2f0000
INITIAL = (0x12345678, 0x10203040, 0x11223344, 0x55667788,
           0x9900aabb, 0xccddeeff, 0xdeadbeef)


class Replay:
    def __init__(self, firmware, request_type, gate):
        self.request_type = request_type
        self.gate = gate
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Execution profile only, not a claim about AirPods' CPU model.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.w32(SEQ, 0x23c198)
        self.u.mem_write(SEQ + 0x124, struct.pack('<7I', *INITIAL))
        self.u.mem_write(REQUEST, struct.pack('<2I', 0x77777777, request_type))
        self.w32(0x20034398, LOG)
        self.steps = 0
        self.stubbed = []
        self.result = None
        self.phase = 'callback'
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, address, value):
        self.u.mem_write(address, struct.pack('<I', value))

    def ret(self, value=None):
        if value is not None:
            self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, address, size, data):
        self.steps += 1
        if address == 0x12643c:
            # Scoped-lock constructor: furnish the destructor's no-lock tag.
            self.w32(u.reg_read(UC_ARM_REG_R0) + 4, 0xe00002c5)
            self.stubbed.append('sequence scoped lock acquires no live lock')
            self.ret(0)
        elif address == 0x159c44:
            self.stubbed.append('optional log-record lookup returns null')
            self.ret(0)
        elif address == 0x10dcc8:
            self.stubbed.append(f'audio request type 2 gate returns {self.gate}')
            self.ret(self.gate)
        elif address == 0x135258:
            assert self.phase == 'callback'
            assert u.reg_read(UC_ARM_REG_R0) == SEQ
            self.record_pointer = u.reg_read(UC_ARM_REG_R1)
            words = list(struct.unpack('<7I', u.mem_read(self.record_pointer, 28)))
            self.result = {'outcome': 'installed_setter_entered', 'record_words': words}
            u.emu_stop()
        elif address in (0x10a860, 0x10a874):
            assert self.phase == 'callback'
            self.result = {'outcome': 'assertion_branch', 'branch': hex(address)}
            u.emu_stop()
        elif address == 0x1353d2 and self.phase == 'copy_block':
            u.emu_stop()
        elif address in (0x2456c, 0x1cc83e, 0x1d339e):
            raise AssertionError(f'Unexpected error path: 0x{address:x}')

    def run(self):
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_R0, REQUEST)
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(0x10a7bd, STOP, count=20000)
        assert self.result is not None
        callback_steps = self.steps
        copy_steps = 0
        expected = {0: 0, 1: 1, 2: 3, 3: 4, 4: 5, 5: 6, 7: 0,
                    0xffffffff: 0}
        if self.request_type == 6 or (self.request_type == 2 and not self.gate):
            assert self.result['outcome'] == 'assertion_branch'
            assert self.result['branch'] == ('0x10a874' if self.request_type == 6 else '0x10a860')
        else:
            assert self.result['record_words'] == [expected[self.request_type], *INITIAL[1:]]
            # No mutations have been made by the stopped setter yet.
            assert bytes(self.u.mem_read(SEQ + 0x124, 28)) == struct.pack('<7I', *INITIAL)
            # Separate bounded replay of the exact accepted-copy instructions.
            self.phase = 'copy_block'
            self.u.reg_write(UC_ARM_REG_R8, SEQ + 0x124)
            self.u.reg_write(UC_ARM_REG_R11, self.record_pointer)
            self.u.emu_start(0x1353cb, STOP, count=20000)
            assert self.u.reg_read(UC_ARM_REG_PC) == 0x1353d2
            copied = list(struct.unpack('<7I', self.u.mem_read(SEQ + 0x124, 28)))
            assert copied == self.result['record_words']
            self.result['copy_block_result'] = copied
            copy_steps = self.steps - callback_steps
        return {'request_type': self.request_type, 'controlled_type2_gate': self.gate,
                'callback_instruction_steps': callback_steps,
                'separate_copy_block_instruction_steps': copy_steps,
                'stubbed_boundaries': self.stubbed, **self.result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    cases = [(i, 1) for i in range(8)] + [(0xffffffff, 1), (2, 0)]
    result = {
        'image_sha256': SHA, 'unicorn_version': unicorn.__version__,
        'scope': 'callback/getter/setter-wrapper to setter entry, then isolated accepted-copy block',
        'not_tested': ['complete setter validation', 'graph application',
                       'completion-event creation', 'physical receiver activity', 'MTIC delivery'],
        'cases': [Replay(firmware, kind, gate).run() for kind, gate in cases],
    }
    output = json.dumps(result, indent=2) + '\n'
    if args.out:
        args.out.write_text(output)
    else:
        print(output, end='')


if __name__ == '__main__':
    main()
