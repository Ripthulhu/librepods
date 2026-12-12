#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary service16 UTP-over-AAP carrier framing and send prefix.

Original application registration, connection lookup, outer header, vector,
priority queue and common send execute. Compatible established connection state
is explicit. Stops before the L2CAP interface executes; no transmission result.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import unicorn
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
PAYLOAD_PATH = 'audio-service-periodic-20261212/periodic-update/replay-results.json'
PAYLOAD_SHA = '226d52e0510ecd9d21091e35c8b518ab6bd890ac86090ddf59f8d9719c744f50'
PAYLOAD = struct.pack('<4I', 215000, 0, 48, 0)
FRAME = bytes.fromhex('03000605') + PAYLOAD
MODULE = 0x2005df88
SERVICE = 0x10
CID = 0x40
HANDLE = (SERVICE << 16) | CID
LINK = MODULE+8
COMMON = MODULE+0x150
CALLBACKS = 0x2000b740
ACL = 0x201b1000
FIXTURE_ADDRESS = bytes.fromhex('010203040506')
CONFIG = 0x20187000
FRAME_PTR = 0x20187100
FRAGMENT = 0x20187200
DESCRIPTOR = FRAGMENT+0x10
STACK = 0x201fe000
STOP = 0x2ff000
LOWER = 0x668c0
CONTROLLED = {0x1a10dc, 0x1a1334, 0x1bd2c0, 0x418ac, 0x41990, 0x4bdac, LOWER}


def require(value, label):
    if not value:
        raise AssertionError(label)


def verify_payload(evidence_root=None):
    if evidence_root is None:
        evidence_root = next((p for p in HERE.parents if (p/PAYLOAD_PATH).is_file()), None)
    if evidence_root is None:
        raise FileNotFoundError('Supply --evidence-root')
    path = evidence_root/PAYLOAD_PATH
    require(hashlib.sha256(path.read_bytes()).hexdigest() == PAYLOAD_SHA, 'Earlier periodic receipt')
    row = next(c for c in json.loads(path.read_text())['cases'] if c['case'] == 'positive_residual')
    call = next(c for c in row['scan']['calls'] if c['operation'] == 'controlled_notification_sink')
    require(call['id'] == 5 and call['length'] == 16 and call['payload'] == PAYLOAD.hex(), 'Earlier original payload')


class Replay:
    def __init__(self, firmware, ready=True):
        require(struct.unpack_from('<8I', firmware, 0x26dc60)[:4] ==
                (0x20000000, 0, 0x260000, 0xdc28), 'Source initialized DATA mapping')
        self.u = unicorn.Uc(unicorn.UC_ARCH_ARM, unicorn.UC_MODE_THUMB)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.mem_write(0x20000000, firmware[0x260000:0x26dc28])
        self.w32(0x200001dc, 0xa1b2c3d4)
        self.w32(MODULE+0x314, 1)
        self.w32(MODULE+0x308, 1)
        self.w8(0x20114008+0x31, 1)
        self.coverage = {}
        self.calls = []
        self.allocations = []
        self.freed_nodes = []
        self.next_allocation = 0x201a4000
        self.tx_record = 0
        self.critical_depth = 0
        self.stop_boundary = None
        self.u.hook_add(unicorn.UC_HOOK_CODE, self.hook)
        self.u.mem_write(CONFIG, struct.pack('<IHHH8s', CALLBACKS, SERVICE, 1, 1, bytes(8)))
        self.registration = self.invoke(0x4d15c, CONFIG)
        require(self.registration['returned'] == '0x0' and self.r16(MODULE) == SERVICE and
                self.r32(MODULE+4) == CALLBACKS, 'Original service16 registration')
        # Explicit compatible existing-link fields. The application connection
        # lifecycle, peer selection and lower connection establishment are open.
        self.u.mem_write(LINK, FIXTURE_ADDRESS)
        self.w16(LINK+6, CID)
        self.w16(LINK+8, 0x400)
        self.w16(COMMON, CID)
        self.w32(COMMON+8, 1)
        self.queue_initializations = []
        for offset in (0xc, 0x10, 0x14, 0x18):
            call = self.invoke(0x6e540, 0, 0)
            self.w32(COMMON+offset, int(call['returned'], 0))
            self.queue_initializations.append(call)
        self.w32(0x20114478+0x2c, ACL)
        self.u.mem_write(ACL+0x34, FIXTURE_ADDRESS)
        self.w8(ACL+0x3a, 1)
        self.u.mem_write(FRAME_PTR, FRAME)
        self.u.mem_write(FRAGMENT, bytes(20))
        self.w8(FRAGMENT, 3)
        self.w32(FRAGMENT+4, FRAME_PTR)
        self.w16(FRAGMENT+8, len(FRAME))
        self.u.mem_write(DESCRIPTOR, bytes.fromhex('1322'))
        if not ready:
            self.w32(MODULE+0x308, 0)

    def w8(self, at, value): self.u.mem_write(at, bytes([value]))
    def w16(self, at, value): self.u.mem_write(at, struct.pack('<H', value))
    def w32(self, at, value): self.u.mem_write(at, struct.pack('<I', value))
    def r16(self, at): return struct.unpack('<H', self.u.mem_read(at, 2))[0]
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
            require(args[0] in (8, 20, 112), 'Finite selected allocation sizes')
            ptr = self.next_allocation
            self.next_allocation += 0x100
            self.u.mem_write(ptr, bytes(args[0]))
            self.allocations.append({'address': hex(ptr), 'bytes': args[0]})
            self.calls.append({'operation': 'controlled_allocator', **self.allocations[-1]})
            if args[0] == 112:
                require(not self.tx_record, 'Only one selected transmit record')
                self.tx_record = ptr
            self.ret(ptr)
        elif at == 0x1a1334:
            require({'address': hex(args[0]), 'bytes': 8} in self.allocations and args[0] not in self.freed_nodes,
                    'Original queue pop releases one allocated node')
            self.freed_nodes.append(args[0])
            self.calls.append({'operation': 'controlled_queue_node_free', 'address': hex(args[0])})
            self.ret(0)
        elif at == 0x1bd2c0:
            require(args[0] == 0x20001d48, 'Selected timestamp interface')
            self.calls.append({'operation': 'controlled_timestamp', 'low': 1000000, 'high': 0})
            u.reg_write(UC_ARM_REG_R1, 0)
            self.ret(1000000)
        elif at in (0x418ac, 0x41990):
            self.critical_depth += 1 if at == 0x418ac else -1
            require(self.critical_depth in (0, 1), 'Balanced selected critical interfaces')
            self.calls.append({'operation': 'controlled_critical_enter' if at == 0x418ac else 'controlled_critical_exit',
                               'depth': self.critical_depth})
            self.ret(0)
        elif at == 0x4bdac:
            require(u.reg_read(UC_ARM_REG_R4) == self.tx_record and u.reg_read(UC_ARM_REG_R6) == COMMON and
                    u.reg_read(UC_ARM_REG_R8) == 0x22 and u.reg_read(UC_ARM_REG_R9) == ACL,
                    'Diagnostic-only interval preserves live send inputs')
            self.calls.append({'operation': 'diagnostic_skip', 'from': hex(at), 'resume': '0x4be92'})
            u.reg_write(UC_ARM_REG_PC, 0x4be93)
        elif at == LOWER:
            sp = u.reg_read(UC_ARM_REG_SP)
            require(args == [0x4c095, CID, ACL, self.tx_record+0xc], 'Original L2CAP interface arguments')
            self.calls.append({'operation': 'l2cap_send_boundary', 'entry': hex(at),
                               'callback': hex(args[0]), 'channel_identifier': args[1],
                               'acl_context': hex(args[2]), 'vector': hex(args[3]),
                               'stack_flag0': self.r32(sp), 'stack_flag1': self.r32(sp+4)})
            self.stop_boundary = at
            u.emu_stop()
        elif at in (0x2456c, 0x3bcd4, 0x1ccdac, 0x4d12c, 0x3c614):
            raise AssertionError('Excluded runtime or invalid-input branch '+hex(at))

    def snapshot(self):
        if not self.tx_record:
            return None
        p = self.tx_record
        vector = p+0xc
        count = self.u.mem_read(vector+2, 1)[0]
        segments = []
        for n in range(count):
            s = vector+12+n*12
            kind = self.u.mem_read(s, 1)[0]
            length = self.r16(s+2)
            ptr = s+4 if kind == 3 else self.r32(s+4)
            segments.append({'kind': kind, 'length': length, 'pointer': hex(ptr),
                             'bytes': bytes(self.u.mem_read(ptr, length)).hex()})
        return {'record': hex(p), 'lower_channel': self.r16(p), 'service': self.r16(p+2),
                'outer_type': self.r16(p+0xa), 'original_length': self.r16(p+0x48),
                'original_frame_pointer': hex(self.r32(p+0x4c)), 'completion_cookie': hex(self.r32(p+0x60)),
                'completion_callback': hex(self.r32(p+0x68)), 'descriptor': bytes(self.u.mem_read(p+0x50, 2)).hex(),
                'vector_length': self.r16(vector+4), 'segments': segments,
                'logical_bytes': ''.join(s['bytes'] for s in segments), 'critical_depth': self.critical_depth}

    def invoke(self, entry, *args, stack_words=()):
        self.calls = []
        self.stop_boundary = None
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.mem_write(STACK, bytes(32))
        for i, value in enumerate(stack_words): self.w32(STACK+i*4, value)
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), list(args)+[0]*4):
            self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(entry | 1, STOP+2, count=200000)
        pc = self.u.reg_read(UC_ARM_REG_PC)
        require(pc in (STOP, LOWER), 'Original return or declared lower boundary')
        return {'entry': hex(entry), 'terminal_pc': hex(pc),
                'returned': None if self.stop_boundary else hex(self.u.reg_read(UC_ARM_REG_R0)),
                'calls': list(self.calls), 'transmit_record': self.snapshot()}


def suite(firmware):
    rows, coverage = [], {}
    for name, ready in [('service16_frame_reaches_l2cap', True), ('inactive_carrier_returns_original_error', False)]:
        r = Replay(firmware, ready)
        allocation_count = len(r.allocations)
        call = r.invoke(0x4d2f0, HANDLE, FRAME_PTR, len(FRAME), 1, stack_words=(DESCRIPTOR, FRAGMENT))
        if ready:
            require(call['returned'] is None and call['terminal_pc'] == hex(LOWER), 'No lower return supplied')
            require(call['transmit_record']['logical_bytes'] == (bytes.fromhex('04001000')+FRAME).hex(),
                    'Original type4/service16 header plus unchanged twenty-byte UTP frame')
            require(call['transmit_record']['vector_length'] == 24 and
                    call['transmit_record']['completion_cookie'] == hex(FRAGMENT) and
                    call['transmit_record']['completion_callback'] == '0x4cd49', 'Original vector and completion binding')
            require(call['transmit_record']['critical_depth'] == 0, 'Critical section exited before lower send')
        else:
            require(call['returned'] == '0x79' and call['transmit_record'] is None and
                    len(r.allocations) == allocation_count, 'Unready module rejects before message allocation')
        rows.append({'case': name, 'inputs': {'service': SERVICE, 'composite_handle': hex(HANDLE),
                                            'lower_channel': CID, 'carrier_ready': ready, 'frame': FRAME.hex(),
                                            'descriptor': '1322', 'compatible_link_mtu': 1024,
                                            'peer_address_is_synthetic': True},
                     'registration': r.registration, 'queue_initializations': r.queue_initializations, 'send': call})
        coverage.update(r.coverage)
    reached = sorted(at for at in coverage if at < len(firmware) and at not in CONTROLLED)
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
              'fixture_count': len(rows), 'unicorn_version': unicorn.__version__,
              'dependencies': [{'path': PAYLOAD_PATH, 'sha256': PAYLOAD_SHA}],
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
              'controlled_entries': [hex(v) for v in sorted(CONTROLLED)], 'cases': rows,
              'limits': [
                  'Only selected ordinary UTP service16 with twenty-byte frame, valid descriptor1322 and compatible existing connection state is exercised.',
                  'Original application service registration executes in an already-initialized, already-active lower module. Cold initialization and PSM registration are source-verified separately, not replayed here.',
                  'Initialized callback DATA is copied using the pinned image segment descriptor. Existing link fields, synthetic peer address, ACL list and lower channel0x40 are explicit compatible fixtures.',
                  'Original connection lookups, transmit object/header/vector construction, linked queues, priority selection and ACL lookup execute.',
                  'Heap allocation, queue-node release, timestamp and critical entry/exit remain controlled. One diagnostics-only service16 statistics block is skipped with live send inputs preserved.',
                  'Positive fixture stops before L2CAP send0x668c0 with no substitute return, lower acceptance, radio transmission or completion.',
                  'Type4/service16 is separate from ordinary type4/service4 AACP opcodes. Shared PSM0x1001 and the UTP source name do not establish that the chosen peer is the phone.',
                  'The frame payload is an explicit input matching the companion ordinary drain evidence, with original periodic payload provenance pinned. Full scheduling-to-radio continuity is not claimed.',
              ]}
    return result, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned private image')
    verify_payload(args.evidence_root)
    result, _ = suite(firmware)
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out: args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
