#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline replay of unmodified 9B47 collector and quality-cache callback.

Requires Unicorn. No device or network access. The graph property API and
sequence mode API supply controlled values; locks and stream-completion delivery
are stubbed. All mode branches, summation, narrowing and cache copies execute
from the pinned firmware. This is not a capture of a delivered MTIC asset.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A15, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
SEQ = 0x20076388
GRAPH = 0x20180000
VTABLE = 0x20181000
CACHE = 0x20182000
REQUEST = 0x20183000
LOCK = 0x20184000
OWNER = 0x20185000
STOP = 0x2f0000
PROPERTY = 0x2f0100
SP = 0x202fe000


class Replay:
    def __init__(self, firmware, mode):
        self.mode = mode
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Execution profile only, not a claim about AirPods' CPU model.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.mem_write(CACHE, b'\xa5' * 0x48)
        self.w32(SEQ, 0x23c198)
        self.w32(SEQ + 0x174, GRAPH)
        self.w32(SEQ + 0x16c, 0x5a5a1234)
        self.w32(GRAPH, VTABLE)
        self.w32(VTABLE + 0x2c, PROPERTY | 1)
        self.w32(VTABLE + 0x30, (PROPERTY + 0x100) | 1)
        self.w32(REQUEST, LOCK)
        self.w32(REQUEST + 4, CACHE)
        self.u.mem_write(REQUEST + 8, struct.pack('<H', 0x1234))
        self.w32(REQUEST + 0xa, OWNER)
        self.w32(OWNER + 8, 0)
        self.steps = 0
        self.calls = []
        self.stubbed = []
        self.collector_output = None
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, a, v):
        self.u.mem_write(a, struct.pack('<I', v))

    def r32(self, a):
        return struct.unpack('<I', self.u.mem_read(a, 4))[0]

    def ret(self, value=None):
        if value is not None:
            self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, a, size, data):
        self.steps += 1
        if a == STOP:
            u.emu_stop()
        elif a == 0x135cec:
            self.collector_output = u.reg_read(UC_ARM_REG_R1)
        elif a == 0x13bdc0:
            out = u.reg_read(UC_ARM_REG_R0)
            u.mem_write(out, struct.pack('<7I', self.mode, 0, 0, 0, 0, 0, 0))
            self.stubbed.append('mode API returns controlled 28-byte record')
            self.ret(0)
        elif a in (PROPERTY, PROPERTY + 0x100):
            component = u.reg_read(UC_ARM_REG_R1)
            prop = u.reg_read(UC_ARM_REG_R2)
            dst = u.reg_read(UC_ARM_REG_R3)
            length_ptr = self.r32(u.reg_read(UC_ARM_REG_SP))
            requested = self.r32(length_ptr) if a == PROPERTY else 4
            # Values deliberately exceed 16 bits where narrowing matters.
            if prop == 0x132:
                words = ([0x10000 + i for i in range(1, 15)] if self.mode == 4
                         else [0x10001, 0x20002, 0x30003, 0x4ffff, 0x50002])
                raw = struct.pack('<' + 'I' * len(words), *words)
            elif prop == 0x1b4:
                raw = struct.pack('<4H', 11, 22, 33, 44)
            elif prop == 0x1b3:
                raw = struct.pack('<4H', 55, 66, 77, 88)
            else:
                raw = struct.pack('<I', 0xabc00000 | prop)
            assert len(raw) == requested, (hex(prop), requested, len(raw))
            u.mem_write(dst, raw)
            self.calls.append({'component': f'0x{component:08x}',
                               'property': f'0x{prop:x}', 'bytes': requested,
                               'controlled_reply_hex': raw.hex()})
            self.ret(0)
        elif a in (0x1ccd78, 0x1cd32e):
            self.stubbed.append(f'lock/unlock helper 0x{a:x}')
            self.ret()
        elif a == 0x1cec8e:
            self.stubbed.append('stream completion lookup returns controlled object')
            self.ret(0x20186000)
        elif a == 0x1ce434:
            self.stubbed.append('completion allocator returns controlled buffer')
            self.ret(0x20186100)
        elif a == 0x1c8c08:
            self.stubbed.append('completion delivery suppressed')
            self.ret(0)
        elif a in (0x2456c, 0x1cc83e):
            raise AssertionError(f'Unexpected assertion/error path at 0x{a:x}')

    def run(self):
        self.u.reg_write(UC_ARM_REG_SP, SP)
        self.u.reg_write(UC_ARM_REG_R0, REQUEST)
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(0x10a8bd, STOP + 2, count=20000)
        assert self.u.reg_read(UC_ARM_REG_PC) == STOP, hex(self.u.reg_read(UC_ARM_REG_PC))
        cache = bytes(self.u.mem_read(CACHE, 0x48))
        out = bytes(self.u.mem_read(self.collector_output, 0x34))
        plc = list(struct.unpack_from('<4H', cache, 4))
        gap = list(struct.unpack_from('<4H', cache, 0xe))
        expected = {0: ([55,66,77,88], [11,22,33,44]),
                    4: ([0,0,0,0], [9,10,23,0]),
                    5: ([0,0,0,0], [2,3,1,0])}[self.mode]
        assert (plc, gap) == expected, (self.mode, plc, gap)
        assert cache[0xc:0xe] == b'\xa5\xa5'
        assert cache[0x16:0x18] == b'\xa5\xa5'
        assert 0x5a5a1234 == struct.unpack_from('<I',out,0x30)[0]
        assert b'\x34\x12\x5a\x5a' not in cache
        return {'mode': self.mode, 'instructions': self.steps,
                'property_calls': self.calls, 'stubbed_boundaries': self.stubbed,
                'quality_cache_0x04_u16': plc, 'quality_cache_0x0e_u16': gap,
                'derived_mtic_0x55_u16': plc, 'derived_mtic_0x5f_u16': gap,
                'collector_output_hex': out.hex(), 'quality_cache_hex': cache.hex(),
                'unwritten_cache_slots_retain_sentinel': ['0x0c', '0x16'],
                'collector_field_0x30_copied_to_cache': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    firmware = a.rkof.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    result = {'image_sha256': SHA, 'unicorn_version': unicorn.__version__,
              'scope': 'actual collector + callback with controlled providers; not asset delivery',
              'cases': [Replay(firmware, m).run() for m in (0, 4, 5)]}
    text = json.dumps(result, indent=2) + '\n'
    if a.out:
        a.out.write_text(text)
    else:
        print(text, end='')

if __name__ == '__main__':
    main()
