#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline original-instruction replay of 9B47 ReceiveBuffer active-target routing.

Synthetic peer, stream and state-machine fixtures; no device/network access.
Queues are recorded and selected work is explicitly delivered. This is not a
running scheduler, radio capture or validated acoustic recovery experiment.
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

SIZE = 2546848
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
REQUEST, APP, APP_LIST, APP_NODE = 0x20180000, 0x20181000, 0x20181100, 0x20181200
PEER, CONFIG_MANAGER, CONFIG_NODE = 0x20182000, 0x20183000, 0x20183100
WORK, WORK_TABLE, WORK_COPY = 0x20184000, 0x20184100, 0x20184200
STREAM, LIST_NODE, SYNC = 0x20185000, 0x20185100, 0x20186000
LIST, CLOCK, INTERFACE = 0x20074bc0, 0x200742e8, 0x2011598c
SEQUENCE, LRS, GRAPH, GRAPH_TABLE = 0x20076388, 0x20081e50, 0x20187000, 0x20187100
QUEUE, QUEUE_TABLE, MESSAGE, INPUT = 0x20188000, 0x20188100, 0x20189000, 0x2018a000
STACK, END, SUBMIT, POST, GRAPH_SET = 0x202fe000, 0x2f0000, 0x2f0100, 0x2f0200, 0x2f0300
PEER_ADDRESS = bytes.fromhex('112233445566')
HANDLE, STREAM_ID = 0x3344, 0x7101
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]


class Replay:
    def __init__(self, firmware, value=15, flags=2, old_target=150,
                 storage_status=0, missing_peer=False, stream_match=True,
                 active_stream=True, sync_present=True, stream_pending=False,
                 config_present=True):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.mem_write(0x20000000, firmware[0x260000:0x26dc28])
        self.events, self.visited, self.queue, self.work = [], set(), [], []
        self.steps, self.allocations = 0, 0
        self.storage_status, self.old_target = storage_status, old_target
        self.stop_reason = 'returned'
        self.u.mem_write(REQUEST, PEER_ADDRESS)
        self.w8(REQUEST + 6, 0x0b)
        self.w32(REQUEST + 0x0c, value)
        self.u.mem_write(0x20071968, PEER_ADDRESS)
        self.w32(0x20071968 + 8, 1)
        self.w32(0x200618b4 + 4, flags)
        self.w32(0x20114570 + 0x3c, APP)
        self.w32(APP + 0x0c, APP_LIST)
        self.w32(APP_LIST + 8, 0 if missing_peer else APP_NODE)
        self.w32(APP_NODE, PEER)
        self.w32(APP_NODE + 4, 0)
        self.u.mem_write(APP + 0x5c, firmware[0x238fc0:0x23900c])
        self.u.mem_write(PEER, PEER_ADDRESS)
        self.w16(PEER + 8, 1)
        self.w16(PEER + 0x5c, HANDLE)
        self.w8(0x20114008 + 0x31, 1)
        self.w32(0x20114cb8 + 0x64, WORK)
        self.w32(0x201189b4 + 0x38, WORK_TABLE)
        self.w32(WORK_TABLE + 0x10, SUBMIT | 1)
        self.w32(0x20114cb8 + 0x44, CONFIG_MANAGER)
        self.w32(CONFIG_MANAGER + 0x2c, CONFIG_NODE if config_present else 0)
        self.u.mem_write(CONFIG_NODE + 8, PEER_ADDRESS)
        self.w16(CONFIG_NODE + 0x0e, HANDLE)
        self.w8(CONFIG_NODE + 0x10, 2)
        self.w16(CONFIG_NODE + 0x12, old_target)
        self.w8(CONFIG_NODE + 0x14, 0)
        self.w32(CONFIG_NODE + 0x18, 0)
        self.w32(0x20114cb8 + 0x70, LIST)
        self.w32(LIST, 0x238268)
        self.w32(LIST + 0x70, LIST_NODE)
        self.w32(LIST_NODE, STREAM)
        self.w32(STREAM, 0x237d6c)
        self.w16(STREAM + 0x2a, STREAM_ID)
        self.w16(STREAM + 0x3c, HANDLE if stream_match else HANDLE + 1)
        self.w32(STREAM + 0x40, 1 if active_stream else 0)
        self.w32(STREAM + 0x48, SYNC if sync_present else 0)
        self.w32(STREAM + 0xd4, 1)
        self.w32(STREAM + 0xe0, 1 if stream_pending else 0)
        self.w32(SYNC, 0x237a88)
        self.w32(SYNC + 0x88, CLOCK)
        self.w32(SYNC + 0x9c, STREAM)
        self.w32(CLOCK, 0x2373f8)
        self.w32(CLOCK + 0x40, INTERFACE)
        self.w16(CLOCK + 0x44, 0x4455)
        self.w32(INTERFACE, 0x238b48)
        self.w32(SEQUENCE, 0x23c198)
        self.w32(SEQUENCE + 0x174, GRAPH)
        self.w32(GRAPH, GRAPH_TABLE)
        self.w32(GRAPH_TABLE + 0x34, GRAPH_SET | 1)
        self.w32(LRS, 0x23e1fc)
        self.w32(LRS + 0x1c8, old_target * 1000)
        for obj, descriptor, state in ((SYNC, 0x23a394, 18), (CLOCK, 0x23954c, 1)):
            self.w32(obj + 4, descriptor)
            self.w32(obj + 8, 0)  # Optional state-engine observer absent.
            self.w8(obj + 0x10, state)
            self.w32(obj + 0x14, obj)
        for obj in (CONFIG_MANAGER, STREAM, SYNC, CLOCK):
            self.w32(obj + 0x1c, QUEUE)
        self.w32(QUEUE, QUEUE_TABLE)
        self.w32(QUEUE_TABLE + 0x10, POST | 1)
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w8(self, a, v): self.u.mem_write(a, bytes([v]))
    def w16(self, a, v): self.u.mem_write(a, struct.pack('<H', v))
    def w32(self, a, v): self.u.mem_write(a, struct.pack('<I', v))
    def r8(self, a): return self.u.mem_read(a, 1)[0]
    def r16(self, a): return struct.unpack('<H', self.u.mem_read(a, 2))[0]
    def r32(self, a): return struct.unpack('<I', self.u.mem_read(a, 4))[0]
    def regs(self): return [self.u.reg_read(r) for r in REGS]

    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value & 0xffffffff)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, at, size, _):
        self.steps += 1
        self.visited.add(at)
        r0, r1, r2, r3 = self.regs()
        if at in (0x3c614, 0x3c54c, 0xdf86c, 0xdf82c, 0x10d36c,
                  0x1c9c1c, 0x1cfa42, 0x1ca8f2):
            self.ret(0)
        elif at in (0x418ac, 0x41990):
            self.events.append({'stub': 'Bluetooth context lock/unlock', 'pc': hex(at)})
            self.ret(0)
        elif at == 0x1cdbfc:
            self.events.append({'observation': 'host storage/controller range diagnostic',
                                'log_id': hex(r0)})
            self.ret(0)
        elif at == 0xa2204:
            assert r0 == REQUEST and r1 == 2 and r3 == 20
            data = bytearray(20)
            struct.pack_into('<H', data, 4, self.old_target)
            u.mem_write(r2, bytes(data))
            self.events.append({'stub': 'peer property read', 'property': 2,
                                'old_target': self.old_target, 'status': self.storage_status})
            self.ret(self.storage_status)
        elif at == 0xa2b24:
            assert r0 == REQUEST and r1 == 2 and r3 == 20
            self.events.append({'stub': 'peer property write', 'property': 2,
                                'target': self.r16(r2 + 4)})
            self.ret(0)
        elif at == 0x8f234:
            self.events.append({'stub': 'category peer query returns zero'})
            self.ret(0)
        elif at == 0x980e4:
            self.events.append({'stub': 'category change notification', 'reason': hex(r0)})
            self.ret(0)
        elif at == 0xdd330:
            self.events.append({'stub': 'optional E2 transport gate disabled'})
            self.ret(0)
        elif at == 0x783b0:
            self.events.append({'stub': 'controller descriptor query fails', 'status': 1})
            self.ret(1)
        elif at == 0x11216c:
            self.events.append({'observation': 'installed active-target callback',
                                'handle': r0, 'target': r1})
        elif at == SUBMIT:
            assert r3 == 0x0b and (r2 & ~1) == 0x1121d4
            payload = bytes(u.mem_read(r1, 4))
            self.work.append((r2 & ~1, payload))
            self.events.append({'boundary': 'asynchronous audio work queued',
                                'operation': hex(r3), 'callback': hex(r2 & ~1),
                                'payload_hex': payload.hex()})
            self.ret(0)
        elif at == 0x810b0:
            assert r1 == 0x112269 and r3 == 4
            self.events.append({'stub': 'secondary notification queued',
                                'callback': hex(r1 & ~1),
                                'payload_hex': bytes(u.mem_read(r2, r3)).hex()})
            self.ret(0)
        elif at == 0xfcbd0:
            ptr = MESSAGE + self.allocations * 0x80
            self.allocations += 1
            self.events.append({'stub': 'successful message allocation'})
            self.ret(ptr)
        elif at == POST:
            payload = bytes(u.mem_read(r2, 0x30))
            message = self.r16(r2 + 4)
            self.queue.append((r1, r2, message))
            self.events.append({'boundary': 'message queued', 'recipient': hex(r1),
                                'message': hex(message), 'target_word_at8': self.r32(r2 + 8),
                                'payload_hex': payload.hex()})
            self.ret(0)
        elif at == GRAPH_SET:
            length = self.r32(u.reg_read(UC_ARM_REG_SP))
            assert r1 == 0x6c72734d and r2 == 0x207 and length == 4
            self.events.append({'stub': 'graph component lookup', 'component': 'lrsM',
                                'property': hex(r2), 'target_us': self.r32(r3)})
            for reg, value in zip(REGS, (LRS, r2, r3, length)):
                u.reg_write(reg, value)
            u.reg_write(UC_ARM_REG_PC, self.r32(0x23e1fc + 0x4c))
        elif at == 0x12c5f6:
            self.events.append({'boundary': 'LRS target stored before generic bookkeeping',
                                'target_us': self.r32(LRS + 0x1c8)})
            self.stop_reason = 'LRS store boundary'
            u.emu_stop()
        elif at in (0x10ae1c, 0x10ae9c, 0x10af1c, 0x10af84, 0x7f13a):
            raise AssertionError(f'Unexpected lifecycle/transition {at:#x}')
        elif at in (0x2456c, 0x3bcd4):
            raise AssertionError(f'Firmware assertion at {at:#x}; regs={self.regs()}')

    def run(self, start, args):
        before = self.steps
        self.stop_reason = 'returned'
        for reg, value in zip(REGS, args): self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, END | 1)
        self.u.emu_start(start | 1, END, count=50000)
        assert self.steps - before < 50000, f'Instruction budget exhausted at {self.u.reg_read(UC_ARM_REG_PC):#x}'
        expected_pc = 0x12c5f6 if self.stop_reason == 'LRS store boundary' else END
        assert self.u.reg_read(UC_ARM_REG_PC) == expected_pc, 'Unexpected replay endpoint'
        return {'instructions': self.steps-before, 'stop': self.stop_reason,
                'return_register': self.u.reg_read(UC_ARM_REG_R0)}


def case(firmware, name, value, **kw):
    r = Replay(firmware, value=value, **kw)
    stages = [{'stage': 'normalized host control handler', **r.run(0x9640c, (REQUEST, 0, 0, 0))}]
    for callback, payload in list(r.work):
        r.u.mem_write(WORK_COPY, payload)
        stages.append({'stage': 'explicitly delivered queued audio callback',
                       **r.run(callback, (WORK_COPY, 0, 0, 0))})
    for recipient, ptr, message in list(r.queue):
        if recipient == SYNC and message == 0x111:
            stages.append({'stage': 'explicitly delivered sync target message',
                           **r.run(0x807d4, (recipient, ptr, 0, 0))})
    for recipient, ptr, message in list(r.queue):
        if recipient == CLOCK and message == 0x103:
            stages.append({'stage': 'explicitly delivered clock target message',
                           **r.run(0x807d4, (recipient, ptr, 0, 0))})
    return {'name': name, 'input_u32': value, 'effective_u16': value & 0xffff,
            'fixture_changes': kw, 'stages': stages,
            'stored_config_target': r.r16(CONFIG_NODE + 0x12),
            'lrs_target_us': r.r32(LRS + 0x1c8),
            'sync_state_after': r.r8(SYNC + 0x10),
            'clock_state_after': r.r8(CLOCK + 0x10),
            'events': r.events}, r


def main():
    if not __debug__:
        raise SystemExit('Run without -O/-OO: replay assertions are required.')
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--rkof', required=True, type=Path)
    ap.add_argument('--out', type=Path)
    a = ap.parse_args()
    firmware = a.rkof.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    cases, coverage = [], set()
    scenarios = [(f'host value {n}', n, {}) for n in (0, 14, 15, 150, 1000, 1001, 65535, 65536, 65551, 0xffffffff)]
    scenarios += [
        ('peer flag bit1 clear', 1001, {'flags': 0}),
        ('different peer flag set', 1001, {'flags': 1}),
        ('application peer missing', 1001, {'missing_peer': True}),
        ('stream identity mismatch', 1001, {'stream_match': False}),
        ('no active stream', 1001, {'active_stream': False}),
        ('sync object absent', 1001, {'sync_present': False}),
        ('optional stream field present', 1001, {'stream_pending': True}),
        ('configuration record missing', 1001, {'config_present': False}),
        ('unchanged stored target', 15, {'old_target': 15}),
        ('storage read failure still forwards', 15, {'storage_status': 0x1234}),
    ]
    for name, value, changes in scenarios:
        result, r = case(firmware, name, value, **changes)
        target = value & 0xffff
        expected = target >= 15 and changes.get('flags', 2) & 2 and not changes.get('missing_peer', False)
        assert bool(r.work) == bool(expected), name
        active = expected and all(changes.get(k, True) for k in ('stream_match', 'active_stream', 'sync_present', 'config_present')) and not changes.get('stream_pending', False)
        assert result['lrs_target_us'] == (target * 1000 if active else changes.get('old_target', 150) * 1000), name
        assert result['sync_state_after'] == 18 and result['clock_state_after'] == 1, name
        stored = [e for e in result['events'] if e.get('stub') == 'peer property write']
        assert bool(stored) == (15 <= target <= 1000 and changes.get('old_target', 150) != target and changes.get('storage_status', 0) in (0, -2)), name
        cases.append(result)
        coverage.update(r.visited)
    out = {'result': 'PASS', 'image': {'bytes': SIZE, 'sha256': SHA},
           'unicorn': unicorn.__version__, 'fixture_count': len(cases),
           'unique_instruction_addresses': len(coverage), 'cases': cases}
    if a.out: a.out.write_text(json.dumps(out, indent=2)+'\n')
    else: print(json.dumps(out, indent=2))


if __name__ == '__main__':
    main()
