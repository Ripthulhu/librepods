#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline replay of bounded 9B47 target-update paths, without device access.

Original message adapters, state-machine lookup/inheritance, action dispatch,
payload construction, installed virtual calls, LRS target store/getter and
calculator target-change branch execute. Synthetic state starts do not prove
production reachability or Bluetooth/AVDTP/host-command equivalence.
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
    UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R7, UC_ARM_REG_SP,
    UC_ARM_REG_LR, UC_ARM_REG_PC,
)

SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
STREAM, SYNC = 0x20180000, 0x20181000
MANAGER, INTERFACE = 0x200742e8, 0x2011598c
SEQUENCE, LRS, CONTEXT = 0x20076388, 0x20081e50, 0x20118154
QUEUE, QUEUE_TABLE = 0x20183000, 0x20183100
MESSAGE, INPUT, RESULT, CALCULATOR = 0x20184000, 0x20185000, 0x20186000, 0x20187000
GRAPH, GRAPH_TABLE = 0x20188000, 0x20189000
STACK, END, POST, GRAPH_SET = 0x202fe000, 0x2f0000, 0x2f0100, 0x2f0200
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
LIFECYCLE_IMPL = {0x10ae1c: 'pause', 0x10ae9c: 'resume',
                  0x10af1c: 'enable', 0x10af84: 'disable'}


class Replay:
    def __init__(self, firmware, lower_chain=False, calculator=False):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Execution profile only, not a recovered AirPods CPU-model claim.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.w32(STREAM, 0x237d6c)
        self.w32(STREAM + 0x48, SYNC)
        self.w32(SYNC, 0x237a88)
        self.w32(SYNC + 0x88, MANAGER)
        self.w32(SYNC + 0x9c, STREAM)
        self.w32(MANAGER, 0x2373f8)
        self.w32(MANAGER + 0x40, INTERFACE)
        self.w16(MANAGER + 0x44, 0x3344)
        self.w32(INTERFACE, 0x238b48)
        self.w32(SEQUENCE, 0x23c198)
        self.w32(SEQUENCE + 0x174, GRAPH)
        self.w32(GRAPH, GRAPH_TABLE)
        self.w32(GRAPH_TABLE + 0x34, GRAPH_SET | 1)
        self.w32(LRS, 0x23e1fc)
        self.w32(LRS + 0x1c8, 150000)
        for obj, descriptor in ((SYNC, 0x23a394), (MANAGER, 0x23954c)):
            self.w32(obj + 4, descriptor)
            self.w32(obj + 8, 0)  # Optional engine callback is absent in this fixture.
            self.w32(obj + 0x14, obj)
        for obj in (STREAM, SYNC, MANAGER):
            self.w32(obj + 0x1c, QUEUE)
        self.w32(QUEUE, QUEUE_TABLE)
        self.w32(QUEUE_TABLE + 0x10, POST | 1)
        self.events = []
        self.steps = 0
        self.lower_chain = lower_chain
        self.calculator = calculator
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, at, value):
        self.u.mem_write(at, struct.pack('<I', value))

    def w16(self, at, value):
        self.u.mem_write(at, struct.pack('<H', value))

    def r32(self, at):
        return struct.unpack('<I', self.u.mem_read(at, 4))[0]

    def r16(self, at):
        return struct.unpack('<H', self.u.mem_read(at, 2))[0]

    def r8(self, at):
        return bytes(self.u.mem_read(at, 1))[0]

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
            self.events.append({'stub': 'recording asynchronous queue',
                                'recipient': hex(u.reg_read(UC_ARM_REG_R1)),
                                'message': hex(self.r16(msg + 4)),
                                'target_us': self.r32(msg + 8)})
            self.ret(0)
        elif address in LIFECYCLE_IMPL:
            raise AssertionError('Unexpected lifecycle operation: ' + LIFECYCLE_IMPL[address])
        elif address == 0x10afa8 and not self.lower_chain:
            self.events.append({'stub': 'record target implementation and return success',
                                'implementation': hex(address),
                                'handle': u.reg_read(UC_ARM_REG_R1),
                                'target_us': u.reg_read(UC_ARM_REG_R2)})
            self.ret(0)
        elif address == GRAPH_SET:
            component, prop, data = [u.reg_read(r) for r in REGS[1:]]
            length = self.r32(u.reg_read(UC_ARM_REG_SP))
            assert component == 0x6c72734d and prop == 0x207 and length == 4
            self.events.append({'stub': 'graph component lookup', 'component': 'lrsM',
                                'property': hex(prop), 'bytes': length,
                                'target_us': self.r32(data)})
            # Tail dispatch to the installed property setter; preserve caller LR.
            for reg, value in zip(REGS, (LRS, prop, data, length)):
                u.reg_write(reg, value)
            u.reg_write(UC_ARM_REG_PC, self.r32(0x23e1fc + 0x4c))
        elif address in (0x1c9c1c, 0x1cfa42, 0x1ca8f2, 0x1cae82):
            # Logging only on the selected, hash-pinned target branches.
            self.events.append({'stub': 'logging helper', 'pc': hex(address)})
            self.ret(0)
        elif address == 0x12c5f6:
            self.events.append({'boundary': 'LRS target stored, before generic property bookkeeping',
                                'target_us': self.r32(LRS + 0x1c8),
                                'pc': hex(address)})
            u.emu_stop()
        elif address == 0x12d000 and self.calculator:
            self.events.append({'boundary': 'calculator changed-target branch complete',
                                'target_ticks': self.r32(CALCULATOR + 0x128),
                                'pc': hex(address)})
            u.emu_stop()
        elif address in (0x2456c, 0x1cc83e, 0x7f13a):
            raise AssertionError(f'Unexpected assertion or state transition at {address:#x}')

    def run(self, address, arguments, stack_word=0):
        for reg, value in zip(REGS, arguments):
            self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, END | 1)
        self.w32(STACK, stack_word)
        self.u.emu_start(address | 1, END, count=20000)
        assert self.steps < 20000, 'instruction budget exhausted'
        return {'instructions': self.steps, 'r0_at_stop': self.u.reg_read(UC_ARM_REG_R0),
                'returned_to_caller': self.u.reg_read(UC_ARM_REG_PC) == END,
                'events': self.events}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rkof', required=True, type=Path)
    ap.add_argument('--out', type=Path)
    args = ap.parse_args()
    firmware = args.rkof.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    cases = []
    for target, sync, pending in ((15, True, False), (150, True, False),
                                   (1000, True, False), (15, False, False),
                                   (15, True, True)):
        r = Replay(firmware)
        if not sync:
            r.w32(STREAM + 0x48, 0)
        if pending:
            r.w32(STREAM + 0xe0, 0x20199000)
        result = r.run(0x103b22, (STREAM, target, 0, 0))
        posts = [e for e in result['events'] if 'message' in e]
        assert len(posts) == int(sync and not pending)
        if posts:
            assert posts[0]['message'] == '0x111' and posts[0]['recipient'] == hex(SYNC)
            assert posts[0]['target_us'] == target * 1000
        cases.append({'scope': 'A2DP stream target virtual', 'target_ms': target,
                      'sync_present': sync, 'stream_e0_nonzero': pending, **result})

    handled = {}
    for name, obj, count, msg in (('sync', SYNC, 148, 0x111),
                                   ('clock', MANAGER, 9, 0x103)):
        handled[name] = []
        for state in range(count):
            r = Replay(firmware)
            r.u.mem_write(obj + 0x10, bytes([state]))
            r.w16(INPUT + 4, msg)
            r.w32(INPUT + 8, 15000)
            result = r.run(0x807d4, (obj, INPUT, 0, 0))
            assert r.r8(obj + 0x10) == state, (name, state, 'changed state')
            effects = [e for e in result['events'] if 'message' in e or 'implementation' in e]
            assert len(effects) <= 1
            assert result['returned_to_caller'] and result['r0_at_stop'] == len(effects)
            if effects:
                handled[name].append(state)
                assert effects[0]['target_us'] == 15000
                if name == 'sync':
                    assert effects[0]['message'] == '0x103'
                    assert effects[0]['recipient'] == hex(MANAGER)
            cases.append({'scope': name + ' original message adapter and state engine',
                          'state_before': state, 'state_after': r.r8(obj + 0x10),
                          'target_us': 15000, **result})
    assert handled['clock'] == [1, 2, 3, 4, 5, 6]

    for target in (15, 150, 1000):
        r = Replay(firmware, lower_chain=True)
        r.w32(CONTEXT + 0x18, 0)
        r.u.mem_write(CONTEXT + 0x14, b'\x00')
        r.w32(INPUT + 8, target * 1000)
        result = r.run(0x113a94, (MANAGER, 3, 0, 0), INPUT)
        assert result['events'][-1].get('target_us') == target * 1000
        assert result['events'][-1].get('boundary', '').startswith('LRS target stored')
        cases.append({'scope': 'clock action through installed LRS target store',
                      'target_ms': target, **result})
        getter = r.run(0x13b486, (LRS, RESULT, 0, 0))
        assert r.r32(RESULT) == target
        cases.append({'scope': 'installed target getter, subsequent independent call',
                      'target_us': target * 1000, 'returned_ms': r.r32(RESULT)})

    for target in (15, 150, 1000):
        r = Replay(firmware, calculator=True)
        r.u.mem_write(CALCULATOR + 0x120, bytes(range(0x54)))
        r.w32(CALCULATOR + 0x128, 99 * 12288)
        before = bytes(r.u.mem_read(CALCULATOR + 0x120, 0x54))
        r.w32(STACK + 0x50, target)
        r.w32(STACK + 0x54, 0x20034398)
        r.u.reg_write(UC_ARM_REG_R4, CALCULATOR)
        r.u.reg_write(UC_ARM_REG_R7, STACK + 0x100)
        result = r.run(0x12cfce, (0, 0, 0, 0))
        after = bytes(r.u.mem_read(CALCULATOR + 0x120, 0x54))
        expected = bytearray(before)
        struct.pack_into('<I', expected, 8, target * 12288)
        assert after == expected
        cases.append({'scope': 'calculator changed-target branch only',
                      'target_ms': target, 'changed_object_field': '+0x128',
                      'unchanged_checked_range_except_target': '+0x120..+0x173', **result})

    output = {'rkof_sha256': SHA, 'unicorn_version': unicorn.__version__,
              'case_count': len(cases), 'state_engine_cases': 157,
              'handled_states': handled, 'result': 'pass',
              'not_tested': ['host ReceiveBuffer/Game Mode or AVDTP ingress',
                             'production reachability of synthetic state starts',
                             'optional state-engine callback side effects; object+8 is zero in fixtures',
                             'scheduler ordering or other concurrently arriving messages',
                             'generic property bookkeeping after the LRS target store',
                             'whole PI update, hardware, acoustic performance'],
              'cases': cases}
    output_text = json.dumps(output, indent=2) + '\n'
    if args.out:
        args.out.write_text(output_text)
    else:
        print(output_text, end='')


if __name__ == '__main__':
    main()
