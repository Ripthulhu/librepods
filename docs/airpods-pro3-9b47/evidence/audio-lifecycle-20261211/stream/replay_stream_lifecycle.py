#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay selected original 9B47 stream/sync/clock-manager dispatch paths.

Offline and read-only. Uses synthetic objects with the firmware's installed
vtables, a successful message allocation, and a recording queue. Stops at the
clock implementation boundary; does not execute DSP or Bluetooth operations.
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
STREAM, SYNC = 0x20180000, 0x20181000
MANAGER, INTERFACE = 0x200742e8, 0x2011598c
QUEUE, QUEUE_TABLE = 0x20183000, 0x20183100
MESSAGE, PROVIDER0, PROVIDER1 = 0x20184000, 0x20185000, 0x20186000
STACK, END, POST = 0x202fe000, 0x2f0000, 0x2f0100
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
IMPLEMENTATION = {
    0x10af1c: 'enable', 0x10af84: 'disable',
    0x10ae1c: 'pause', 0x10ae9c: 'resume',
}


class Replay:
    def __init__(self, firmware):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Execution profile only; not a recovered AirPods CPU-model claim.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.w32(STREAM, 0x237d6c)
        self.w32(STREAM + 0x48, SYNC)
        self.w32(STREAM + 0x40, PROVIDER1)
        self.w32(SYNC, 0x237a88)
        self.w32(SYNC + 0x88, MANAGER)
        self.w32(SYNC + 0x9c, STREAM)
        self.w32(SYNC + 0x84, PROVIDER0)
        self.w32(SYNC + 0x80, PROVIDER1)
        self.w16(SYNC + 0xb0, 2)
        self.u.mem_write(PROVIDER0 + 0x30, b'\x11')
        self.u.mem_write(PROVIDER1 + 0x30, b'\x22')
        self.w32(MANAGER, 0x2373f8)
        self.w32(MANAGER + 0x40, INTERFACE)
        self.w16(MANAGER + 0x44, 0x3344)
        self.u.mem_write(MANAGER + 0x46, b'\x02')
        self.w16(MANAGER + 0x48, 2)
        self.w32(INTERFACE, 0x238b48)
        for obj in (STREAM, SYNC, MANAGER):
            self.w32(obj + 0x1c, QUEUE)
        self.w32(QUEUE, QUEUE_TABLE)
        self.w32(QUEUE_TABLE + 0x10, POST | 1)
        self.events = []
        self.steps = 0
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, address, value):
        self.u.mem_write(address, struct.pack('<I', value))

    def w16(self, address, value):
        self.u.mem_write(address, struct.pack('<H', value))

    def r16(self, address):
        return struct.unpack('<H', self.u.mem_read(address, 2))[0]

    def r32(self, address):
        return struct.unpack('<I', self.u.mem_read(address, 4))[0]

    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, address, size, _):
        self.steps += 1
        if address == 0xfcbd0:
            self.events.append({'stub': 'successful message allocation'})
            self.ret(MESSAGE)
        elif address == POST:
            msg = u.reg_read(UC_ARM_REG_R2)
            self.events.append({
                'stub': 'recording asynchronous queue',
                'recipient': hex(u.reg_read(UC_ARM_REG_R1)),
                'message': hex(self.r16(msg + 4)),
                'payload_6_15': bytes(u.mem_read(msg + 6, 10)).hex(),
            })
            self.ret(0)
        elif address in IMPLEMENTATION:
            self.events.append({
                'boundary': IMPLEMENTATION[address], 'pc': hex(address),
                'arguments': [hex(u.reg_read(r)) for r in REGS],
            })
            u.emu_stop()
        elif address in (0x2456c, 0x1cc83e):
            raise AssertionError(f'Unexpected assertion at {address:#x}')

    def run(self, address, obj, action, message=0):
        for reg, value in zip(REGS, (obj, action, 0, 0)):
            self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, END | 1)
        self.w32(STACK, message)
        self.u.emu_start(address | 1, END, count=20000)
        return {'instructions': self.steps, 'events': self.events}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    cases = []
    for action, expected in ((14, 0x100), (38, 0x101)):
        replay = Replay(firmware)
        result = replay.run(0x115e84, STREAM, action)
        posted = [e for e in result['events'] if 'message' in e]
        assert len(posted) == 1
        assert posted[0]['message'] == hex(expected)
        assert posted[0]['recipient'] == hex(SYNC)
        cases.append({'scope': 'shared stream action', 'action': action, **result})
    for action, expected, endpoint, kind in (
            (27, 0x100, 0x11, 0), (50, 0x100, 0x22, 1),
            (42, 0x101, None, None), (32, 0x107, None, None),
            (33, 0x108, None, None)):
        replay = Replay(firmware)
        result = replay.run(0x1147f0, SYNC, action)
        posted = [e for e in result['events'] if 'message' in e]
        assert len(posted) == 1
        assert posted[0]['message'] == hex(expected)
        assert posted[0]['recipient'] == hex(MANAGER)
        if expected == 0x100:
            assert replay.r32(MESSAGE + 8) == kind
            assert bytes(replay.u.mem_read(MESSAGE + 0xc, 1)) == bytes([endpoint])
            assert replay.r16(MESSAGE + 0xe) == 2
            assert replay.r16(SYNC + 0xb0) == 2
        cases.append({'scope': 'A2DP sync action', 'action': action, **result})
    for action, expected in ((0, 'enable'), (9, 'disable'),
                             (10, 'pause'), (11, 'resume')):
        replay = Replay(firmware)
        replay.w32(MESSAGE + 8, 1)
        replay.u.mem_write(MESSAGE + 0xc, b'\x22')
        replay.w16(MESSAGE + 0xe, 7)
        result = replay.run(0x113a94, MANAGER, action, MESSAGE)
        boundary = result['events'][-1]
        assert boundary['boundary'] == expected
        assert boundary['arguments'][0] == hex(INTERFACE)
        if action in (0, 9):
            assert boundary['arguments'][1] == hex(MANAGER + 0x44)
        else:
            assert boundary['arguments'][1] == hex(0x3344)
        if action == 0:
            assert boundary['arguments'][2:4] == [hex(0x22), hex(1)]
            assert replay.r16(MANAGER + 0x48) == 7
        cases.append({'scope': 'clock manager action', 'action': action, **result})
    output = {
        'rkof_sha256': SHA, 'unicorn_version': unicorn.__version__,
        'case_count': len(cases),
        'scope': 'original dispatch/actions and message construction with synthetic installed objects',
        'not_tested': ['Bluetooth/AVDTP ingress', 'UI pause mapping',
                       'scheduler ordering', 'full state-machine traversal',
                       'implementation methods after the recorded boundary',
                       'live audio recovery'],
        'cases': cases,
    }
    text = json.dumps(output, indent=2) + '\n'
    if args.out:
        args.out.write_text(text)
    else:
        print(text, end='')


if __name__ == '__main__':
    main()
