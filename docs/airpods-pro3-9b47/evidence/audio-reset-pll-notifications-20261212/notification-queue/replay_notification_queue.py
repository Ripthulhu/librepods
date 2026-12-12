#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary 9B47 correction notification queue replay.

Only the selected valid selector-5, sixteen-byte record is exercised. Original
queue initialization, copying, atomics, drain and outgoing gates execute under
explicit allocation/synchronization/event interfaces. Stops at the outgoing
transport entry; no device access or claim of delivery.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import unicorn
from unicorn.arm_const import *

SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
HERE = Path(__file__).resolve().parent
PAYLOAD_EVIDENCE = 'audio-service-periodic-20261212/periodic-update/replay-results.json'
PAYLOAD_EVIDENCE_SHA = '226d52e0510ecd9d21091e35c8b518ab6bd890ac86090ddf59f8d9719c744f50'
OBJECT = 0x20076688
MANAGER = 0x20185000
INPUT = 0x20187000
BUFFER = 0x20190000
STACK = 0x201fe000
STOP = 0x2ff000
TRANSPORT = 0xddb18
QUEUE = OBJECT + 0x80
RING = QUEUE + 0xc
RECORD_SIZE = 0x10a
CAPACITY = 20
SELECTOR = 5
PAYLOAD = struct.pack('<4I', 215000, 0, 48, 0)
CONTROLLED = {0x1a10dc, 0x12643c, 0x159340, 0x142dbe, 0x142e30, TRANSPORT}


def require(value, label):
    if not value:
        raise AssertionError(label)


def verify_payload_evidence(evidence_root=None):
    if evidence_root is None:
        evidence_root = next((p for p in HERE.parents if (p/PAYLOAD_EVIDENCE).is_file()), None)
    if evidence_root is None:
        raise FileNotFoundError('Supply --evidence-root')
    path = evidence_root/PAYLOAD_EVIDENCE
    require(hashlib.sha256(path.read_bytes()).hexdigest() == PAYLOAD_EVIDENCE_SHA, 'Earlier periodic receipt identity')
    data = json.loads(path.read_text())
    case = next(v for v in data['cases'] if v['case'] == 'positive_residual')
    notifications = [v for v in case['scan']['calls'] if v['operation'] == 'controlled_notification_sink']
    require(notifications == [{'operation': 'controlled_notification_sink', 'id': SELECTOR,
                               'length': len(PAYLOAD), 'payload': PAYLOAD.hex()}],
            'Selected payload was produced by the separately pinned original periodic replay')


class Replay:
    def __init__(self, firmware, active=1, first_gate=1, second_gate=1, credit=1):
        self.u = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.w32(0x200001dc, 0xa1b2c3d4)
        self.w32(MANAGER + 0xf8, OBJECT)
        self.w32(OBJECT + 4, active)
        self.w8(OBJECT + 1, first_gate)
        self.w8(OBJECT + 2, second_gate)
        self.u.mem_write(OBJECT + 8, struct.pack('<H', 0x123))
        self.u.mem_write(INPUT, PAYLOAD)
        self.coverage = {}
        self.calls = []
        self.stop_boundary = None
        self.u.hook_add(unicorn.UC_HOOK_CODE, self.hook)
        self.initialization = self.invoke(0x15b4d8, QUEUE, CAPACITY, RECORD_SIZE)
        require(self.initialization['returned'] == '0x0', 'Original queue initialization')
        require(self.r32(RING) == BUFFER and self.r32(RING+0xc) == RECORD_SIZE and
                self.r32(RING+0x10) == CAPACITY+1, 'Original queue shape')
        self.credit_initialization = self.invoke(0x142b28, OBJECT)
        require(all(self.r32(OBJECT+0x110+i*4) == 1 for i in range(14)), 'Original fourteen credit initialization')
        if not credit:
            self.w32(OBJECT+0x110+4*SELECTOR, 0)

    def w8(self, at, value): self.u.mem_write(at, bytes([value]))
    def w32(self, at, value): self.u.mem_write(at, struct.pack('<I', value))
    def r32(self, at): return struct.unpack('<I', self.u.mem_read(at, 4))[0]
    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, at, size, data):
        self.coverage[at] = size
        args = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        if at == STOP:
            u.emu_stop()
        elif at == 0x1a10dc:
            require(args[0] == (CAPACITY+1)*(RECORD_SIZE+1), 'Source allocation size')
            self.u.mem_write(BUFFER, b'\xcc'*args[0])
            self.calls.append({'operation': 'controlled_allocator', 'bytes': args[0], 'address': hex(BUFFER)})
            self.ret(BUFFER)
        elif at == 0x12643c:
            require(args[1] == OBJECT+0x148, 'Selected notification guard')
            self.w32(args[0], args[1])
            self.w32(args[0]+4, 0xe00002c5)
            self.calls.append({'operation': 'controlled_guard', 'mutex': hex(args[1])})
            self.ret(args[0])
        elif at == 0x159340:
            require(args[0] == OBJECT+0x60, 'Notification event identity')
            self.calls.append({'operation': 'controlled_event_signal', 'event': hex(args[0])})
            self.ret(0)
        elif at in (0x142dbe, 0x142e30):
            target = {0x142dbe: 0x142dda, 0x142e30: 0x142bb4}[at]
            self.calls.append({'operation': 'diagnostic_skip', 'from': hex(at), 'resume': hex(target)})
            u.reg_write(UC_ARM_REG_PC, target | 1)
        elif at == TRANSPORT:
            length = self.r32(u.reg_read(UC_ARM_REG_SP))
            require(args[1] == SELECTOR and length == 16, 'Only selected normal notification')
            self.calls.append({'operation': 'outgoing_transport_boundary', 'handle': args[0],
                               'selector': args[1], 'header': bytes(u.mem_read(args[2], 3)).hex(),
                               'length': length, 'payload': bytes(u.mem_read(args[3], length)).hex()})
            self.stop_boundary = at
            u.emu_stop()
        elif at == 0x1bbb90:
            require(args[0] in (QUEUE+4, QUEUE+8) and self.r32(args[0]) in (0, 1),
                    'Original queue wake uses no-waiter fast path')
        elif at in (0x1bbc90, 0x191f4):
            raise AssertionError('Excluded runtime path '+hex(at))

    def snapshot(self):
        return {'active': self.r32(OBJECT+4),
                'first_gate': self.u.mem_read(OBJECT+1, 1)[0],
                'second_gate': self.u.mem_read(OBJECT+2, 1)[0],
                'read_index': self.r32(RING+4), 'write_index': self.r32(RING+8),
                'selector5_credit': self.r32(OBJECT+0x124),
                'first_slot_flag': self.u.mem_read(BUFFER, 1)[0],
                'first_slot_record': bytes(self.u.mem_read(BUFFER+1, RECORD_SIZE)).hex()}

    def invoke(self, entry, *args):
        self.calls = []
        self.stop_boundary = None
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.mem_write(STACK, bytes(32))
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), list(args)+[0]*4):
            self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(entry | 1, STOP+2, count=100000)
        pc = self.u.reg_read(UC_ARM_REG_PC)
        require(pc in (STOP, TRANSPORT), 'Returned or stopped at declared transport boundary')
        return {'entry': hex(entry), 'terminal_pc': hex(pc),
                'returned': None if self.stop_boundary else hex(self.u.reg_read(UC_ARM_REG_R0)),
                'calls': list(self.calls), 'after': self.snapshot()}


def suite(firmware):
    cases, coverage = [], {}
    for name, active, gate1, gate2, credit in [
        ('active_payload_copy_reaches_transport', 1, 1, 1, 1),
        ('inactive_does_not_enqueue', 0, 1, 1, 1),
        ('first_gate_clear_drains_without_transport', 1, 0, 1, 1),
        ('second_gate_clear_drains_without_transport', 1, 1, 0, 1),
        ('no_credit_drains_without_transport', 1, 1, 1, 0),
    ]:
        r = Replay(firmware, active, gate1, gate2, credit)
        row = {'case': name, 'inputs': {'active': active, 'first_gate': gate1, 'second_gate': gate2,
                                       'selector5_credit': credit, 'payload': PAYLOAD.hex()},
               'initialization': r.initialization, 'credit_initialization': r.credit_initialization}
        enqueue = r.invoke(0x13b46c, MANAGER, SELECTOR, INPUT, len(PAYLOAD))
        require(enqueue['after']['write_index'] == active, name+' selected active gate')
        signals = [v for v in enqueue['calls'] if v['operation'] == 'controlled_event_signal']
        require(len(signals) == active, name+' signal only after successful enqueue')
        if active:
            expected = struct.pack('<IIH', 3, SELECTOR, 16)+PAYLOAD+bytes(256-len(PAYLOAD))
            require(bytes(r.u.mem_read(BUFFER+1, RECORD_SIZE)) == expected, name+' inline record copied and tail cleared')
        # Demonstrates that the selected consumer sees the queue's copy, even
        # after the producer's input storage has been reused.
        r.u.mem_write(INPUT, b'\xa5'*len(PAYLOAD))
        drained = r.invoke(0x142b60, OBJECT)
        boundary = [v for v in drained['calls'] if v['operation'] == 'outgoing_transport_boundary']
        sends = bool(active and gate1 and gate2 and credit)
        require(len(boundary) == int(sends), name+' outgoing gates')
        require(drained['after']['read_index'] == active, name+' selected record consumed')
        require(drained['after']['selector5_credit'] == (0 if sends else credit), name+' credit transition')
        if sends:
            require(drained['returned'] is None and drained['terminal_pc'] == hex(TRANSPORT), 'No transport return fabricated')
            require(boundary[0] == {'operation': 'outgoing_transport_boundary', 'handle': 0x123,
                                   'selector': SELECTOR, 'header': '371d03', 'length': 16,
                                   'payload': PAYLOAD.hex()}, 'Original outgoing call and retained copy')
        else:
            require(drained['returned'] == '0x0', name+' drain completes without transport')
        row.update({'enqueue': enqueue, 'input_reused_before_drain': True, 'drain': drained})
        cases.append(row)
        coverage.update(r.coverage)
    reached = sorted(at for at in coverage if at < len(firmware) and at not in CONTROLLED)
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
              'fixture_count': len(cases), 'unicorn_version': unicorn.__version__,
              'dependencies': [{'path': PAYLOAD_EVIDENCE, 'sha256': PAYLOAD_EVIDENCE_SHA}],
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
              'controlled_entries': [hex(v) for v in sorted(CONTROLLED)], 'cases': cases,
              'limits': [
                  'Only ordinary selector5 with sixteen-byte payload is exercised; no malformed lengths or external device input.',
                  'Replay starts at the known producer wrapper with a compatible supplied manager pointer; the full periodic calculation is a separately pinned earlier evidence package.',
                  'Original queue initialization, copy, no-waiter atomic fast paths, count/pop and selected consumer branch execute; allocator, guard acquisition and event signal remain controlled.',
                  'Active/connection-enable gate bytes and handle are explicit fixture state; the production connection lifecycle and asynchronous event owner are not replayed.',
                  'Original fourteen-credit initialization executes; the no-credit case supplies an already-consumed selector5 credit.',
                  'Two diagnostic-only blocks on the no-credit branch are skipped; logging effects are excluded.',
                  'Positive fixture stops at original outgoing entry0xddb18 with no substitute return. Transport implementation, peer receipt and final wire encoding remain unexecuted.',
                  'The queued kind3 and selector5 are internal routing fields. This package alone does not establish an AACP opcode or a host-enable command.',
              ]}
    return result, coverage


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    p.add_argument('--evidence-root', type=Path)
    args = p.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned private image')
    verify_payload_evidence(args.evidence_root)
    result, _ = suite(firmware)
    text = json.dumps(result, indent=2)+'\n'
    if args.out: args.out.write_text(text)
    print(text, end='')


if __name__ == '__main__':
    main()
