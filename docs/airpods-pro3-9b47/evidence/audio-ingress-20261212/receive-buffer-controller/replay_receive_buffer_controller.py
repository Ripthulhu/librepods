#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded original-instruction replay of 9B47 ReceiveBuffer's controller arm.

Synthetic RAM, controlled queue/API/log boundaries; no radio or device access.
See FINDINGS.md for the distinction between the segmented RKOF and ACIB runs.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import *

PINS = {
    'rkof': (2546848, '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'),
    'acib': (1066208, 'c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047'),
}
STACK = 0x21010000
STOP = 0x21000f00
BASE = 0x1000b494
NODE = 0x10030000
PACKET = 0x10030100
INNER = 0x10030200
CONNECTION = 0x10003468 + 2 * 0x4d0
SLOT = BASE + 2 * 0xc4


def require(value, label):
    if not value:
        raise AssertionError(label)


class Replay:
    def __init__(self, firmware, name):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB | (UC_MODE_MCLASS if name == 'acib' else 0))
        self.u.mem_map(0, (len(firmware) + 0xfff) & ~0xfff)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x10000000, 0x40000)
        self.u.mem_map(0x20000000, 0x200000)
        self.u.mem_map(0x21000000, 0x20000)
        self.u.mem_map(0x52160000, 0x1000)
        self.hooks = {}
        self.visited = set()
        self.events = []
        self.steps = 0
        self.stopped = False
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def r(self, reg):
        return self.u.reg_read(reg)

    def w8(self, at, n):
        self.u.mem_write(at, bytes([n]))

    def w16(self, at, n):
        self.u.mem_write(at, struct.pack('<H', n))

    def w32(self, at, n):
        self.u.mem_write(at, struct.pack('<I', n & 0xffffffff))

    def r8(self, at):
        return self.u.mem_read(at, 1)[0]

    def r16(self, at):
        return struct.unpack('<H', self.u.mem_read(at, 2))[0]

    def r32(self, at):
        return struct.unpack('<I', self.u.mem_read(at, 4))[0]

    def ret(self, value=None):
        if value is not None:
            self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.r(UC_ARM_REG_LR))

    def stop(self):
        self.stopped = True
        self.u.emu_stop()

    def hook(self, u, at, size, data):
        self.steps += 1
        self.visited.add(at)
        if at == STOP:
            self.stop()
        elif at in self.hooks:
            self.hooks[at](self)

    def run(self, entry, regs=None):
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        for reg, value in (regs or {}).items():
            self.u.reg_write(reg, value)
        self.stopped = False
        self.u.emu_start(entry | 1, STOP + 2, count=100000)
        require(self.stopped, 'Replay reached an explicit boundary')


def rkof_segments(firmware, target):
    r = Replay(firmware, 'rkof')
    captured = {}

    def enqueue(s):
        captured.update(operation=s.r(UC_ARM_REG_R0), length=s.r(UC_ARM_REG_R2),
                        payload=bytes(s.u.mem_read(s.r(UC_ARM_REG_R1), 6)).hex(),
                        ordering_callback=hex(s.r(UC_ARM_REG_R3)))
        s.stop()

    r.hooks[0x2fe68] = enqueue
    r.run(0x9707e, {UC_ARM_REG_R5: 0x44, UC_ARM_REG_R8: target, UC_ARM_REG_R9: 1})
    require(captured == {'operation': 0x35, 'length': 6,
                        'payload': struct.pack('<3H', 1, target, 0x44).hex(),
                        'ordering_callback': '0x2fe2d'}, 'RKOF payload construction')

    s = Replay(firmware, 'rkof')
    request = 0x20100000
    s.w16(request + 2, 0x35)
    s.w8(request + 4, 6)
    s.u.mem_write(request + 0x14, bytes.fromhex(captured['payload']))
    transport = {}

    def send(q):
        p = q.r32(q.r(UC_ARM_REG_SP))
        transport.update(command_api=q.r(UC_ARM_REG_R0), opcode=hex(q.r(UC_ARM_REG_R2)),
                         length=q.r(UC_ARM_REG_R3), payload=bytes(q.u.mem_read(p, 6)).hex())
        q.stop()

    s.hooks[0x61af8] = send
    s.run(0x2fbbc, {UC_ARM_REG_R4: 0x35, UC_ARM_REG_R6: request})
    require(transport == {'command_api': 0xbc, 'opcode': '0xfc35', 'length': 6,
                          'payload': captured['payload']}, 'RKOF sender opcode conversion')
    return {'fixture': 'rkof_target_' + str(target), 'payload_builder': captured,
            'sender_segment': transport,
            'boundary': 'Queue/storage/transport are not executed between the two slices.'}


def acib_command(firmware, label, target=15, handle=1, map_index=2, state=2, prior_target=220):
    r = Replay(firmware, 'acib')
    r.u.mem_write(BASE, bytes([0x5a]) * 0x800)
    r.u.mem_write(0x10003294, bytes([0xff]) * 8)
    r.w8(0x10003295, map_index)
    r.w16(CONNECTION + 4, 1)
    r.w8(CONNECTION + 7, 2)
    r.w8(CONNECTION + 0x7c, state)
    r.w16(SLOT + 0xb8, prior_target)
    r.w32(SLOT + 0xbc, 0x12345678)
    r.w32(SLOT + 0xc0, 0x23456789)
    r.w8(BASE + 0x739, 5)
    before = bytes(r.u.mem_read(BASE, 0x800))
    r.w16(NODE + 4, 0)
    r.w16(NODE + 8, 0xfc35)
    r.w8(NODE + 0xa, 6)
    r.u.mem_write(NODE + 0xb, struct.pack('<3H', handle, target, 0x44))
    response = {}

    def ack(s):
        response.update(opcode=hex(s.r(UC_ARM_REG_R1)), status=s.r(UC_ARM_REG_R2))
        s.ret(0)

    r.hooks[0x1fcd8] = ack
    r.hooks[0x7373c] = lambda s: s.ret(0)  # command-buffer release boundary
    r.run(0x18964, {UC_ARM_REG_R0: NODE})
    after = bytes(r.u.mem_read(BASE, 0x800))
    valid = handle == 1 and map_index == 2 and 2 <= state < 18
    require(response == {'opcode': '0xfc35', 'status': 0 if valid else 2}, 'Controller response status')
    require(0x1f9f8 in r.visited, 'Dispatcher selected FC35 handler')
    if valid:
        require(r.r16(SLOT + 0xb8) == target and r.r16(SLOT + 0xba) == 0x44, 'Stores two halfwords')
        require(r.r32(SLOT + 0xbc) == 0 and r.r32(SLOT + 0xc0) == 0, 'Clears timing words')
        require(r.r8(BASE + 0x739) == 0 and bytes(r.u.mem_read(BASE + 0x73c, 64)) == bytes(64), 'Clears shared history')
        expected = bytearray(before)
        struct.pack_into('<HHII', expected, 2 * 0xc4 + 0xb8, target, 0x44, 0, 0)
        expected[0x739] = 0
        expected[0x73c:0x77c] = bytes(64)
        require(after == expected, 'No other stores in 0x800-byte monitored controller block')
    else:
        require(after == before and 0x13058 not in r.visited, 'Invalid connection skips configuration')
    return {'fixture': label, 'requested_value': target, 'prior_value': prior_target,
            'handler': '0x1f9f8', 'response_boundary': response, 'configured': valid,
            'target': r.r16(SLOT + 0xb8), 'selector': r.r16(SLOT + 0xba),
            'last_matching_word': r.r32(SLOT + 0xbc), 'last_diagnostic_word': r.r32(SLOT + 0xc0),
            'history_index': r.r8(BASE + 0x739), 'history_cleared': after[0x73c:0x77c] == bytes(64),
            'original_memset_executed': 0xe4f00 in r.visited}


def gap_slice(firmware, label, target, previous, now, selector=0x44, last_diagnostic=0):
    r = Replay(firmware, 'acib')
    r.w16(SLOT + 0xb8, target)
    r.w16(SLOT + 0xba, 0x44)
    r.w32(SLOT + 0xbc, previous)
    r.w32(SLOT + 0xc0, last_diagnostic)
    r.w32(BASE + 0x714, PACKET)
    r.w32(PACKET + 0x10, INNER)
    r.w16(INNER + 0x14, selector)
    r.w8(BASE + 0x739, 3)
    calls = []

    def time_api(s):
        require(s.r(UC_ARM_REG_R0) == 0x8c, 'Time API selector')
        p = s.r(UC_ARM_REG_R1)
        s.u.mem_write(p, struct.pack('<IIQ', 0, 0, now))
        calls.append('controlled_time_0x8c')
        s.ret(0)

    def link_api(s):
        require(s.r(UC_ARM_REG_R0) == 0x115, 'Diagnostic API selector')
        s.u.mem_write(s.r(UC_ARM_REG_R2), bytes(16))
        calls.append('controlled_diagnostic_0x115')
        s.ret(0)

    def trace(s):
        calls.append('trace_' + hex(s.r(UC_ARM_REG_R0)))
        s.ret(0)

    def error(s):
        calls.append('error_' + hex(s.r(UC_ARM_REG_R1)))
        require(s.r(UC_ARM_REG_R1) == 0x806f, 'Gap diagnostic identity')
        s.ret(0)

    r.hooks = {0x79510: time_api, 0x79454: link_api, 0x742fe: trace,
               0x740a8: error, 0x12f48: lambda s: s.stop()}
    r.run(0x12d74, {UC_ARM_REG_R5: BASE, UC_ARM_REG_R8: SLOT,
                    UC_ARM_REG_R7: STACK + 0x80})
    require(r.r(UC_ARM_REG_PC) == 0x12f48, 'Gap replay reached its exact continuation boundary')
    sampled = target != 0
    matches = selector == 0x44
    gap = sampled and matches and previous != 0 and ((now - previous) & 0xffffffff) // 1000 >= target
    # Original 64-bit divide and signed low-word comparison in the diagnostic throttle.
    quotient = ((now - last_diagnostic) & 0xffffffffffffffff) // 1000
    signed_low = struct.unpack('<i', struct.pack('<I', quotient & 0xffffffff))[0]
    reports = gap and (last_diagnostic == 0 or signed_low >= 0x6acfc1)
    require(('error_0x806f' in calls) == reports, 'Gap comparison/report result')
    require(r.r32(SLOT + 0xbc) == ((now & 0xffffffff) if sampled and matches else previous), 'Matching timestamp update')
    require(r.r32(SLOT + 0xc0) == ((now & 0xffffffff) if gap else last_diagnostic), 'Diagnostic timestamp update')
    require(r.r8(BASE + 0x739) == (4 if sampled else 3), 'History update boundary')
    if sampled:
        require(r.r16(BASE + 0x73c + 3 * 8) == selector, 'History records actual packet selector')
        require(r.r32(BASE + 0x740 + 3 * 8) == (now & 0xffffffff) // 1000, 'History counter scale')
    return {'fixture': label, 'request_threshold': target, 'packet_selector': selector,
            'previous_counter_low': previous, 'current_counter': now,
            'gap_branch_taken': gap, 'error_806f_reached': reports,
            'last_matching_word': r.r32(SLOT + 0xbc), 'last_diagnostic_word': r.r32(SLOT + 0xc0),
            'history_index': r.r8(BASE + 0x739), 'controlled_boundaries': calls,
            'original_u64_divide_executed': 0xe565a in r.visited,
            'stop': '0x12f48 before packet-delivery continuation'}


def error_latch(firmware, label, old_flag=0, old_error=0, opt_in=0):
    r = Replay(firmware, 'acib')
    base = 0x100215f4
    r.w8(base + 0x26, old_flag)
    r.w32(base + 0x34, old_error)
    r.w32(base + 0x28, 0x1234)
    r.w8(base + 0x38, opt_in)
    r.w32(0x52160020, 0x5678)
    calls = []

    def conditional(s):
        calls.append({'entry': '0x7513c', 'r0': s.r(UC_ARM_REG_R0), 'r1': s.r(UC_ARM_REG_R1)})
        s.ret(0)

    r.hooks = {0x7513c: conditional, 0x74364: lambda s: s.stop()}
    r.run(0x74304, {UC_ARM_REG_R0: 0x806f})
    require(r.r(UC_ARM_REG_PC) == 0x74364, 'Latch replay reached its exact generic-error boundary')
    require(r.r8(base + 0x26) == 1, 'Diagnostic flag latched')
    require(r.r32(base + 0x34) == (old_error or 0x806f), 'First diagnostic retained')
    require(r.r32(base + 0x28) == (0x1234 if old_error else 0x5678), 'First diagnostic timestamp retained')
    require(bool(calls) == bool(opt_in and not old_flag), 'Conditional backend boundary')
    return {'fixture': label, 'flag': r.r8(base + 0x26), 'first_error': hex(r.r32(base + 0x34)),
            'first_error_counter': r.r32(base + 0x28), 'conditional_backend_calls': calls,
            'stop': '0x74364; later error handling is not executed'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--acib', required=True, type=Path)
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    inputs = {}
    for name in PINS:
        b = getattr(a, name).read_bytes()
        require((len(b), hashlib.sha256(b).hexdigest()) == PINS[name], name + ' identity')
        inputs[name] = b
    fixtures = [rkof_segments(inputs['rkof'], n) for n in (15, 150, 1000)]
    for args in [('controller_15', 15), ('controller_150', 150), ('controller_1000', 1000)]:
        fixtures.append(acib_command(inputs['acib'], *args))
    fixtures.extend([
        acib_command(inputs['acib'], 'same_value_still_clears', 15, prior_target=15),
        acib_command(inputs['acib'], 'invalid_handle', handle=0x7777),
        acib_command(inputs['acib'], 'unmapped_handle', map_index=0xff),
        acib_command(inputs['acib'], 'inactive_connection', state=1),
    ])
    for n in (15, 150, 1000):
        fixtures.append(gap_slice(inputs['acib'], 'below_' + str(n), n, 1000000, 1000000 + n * 1000 - 1))
        fixtures.append(gap_slice(inputs['acib'], 'at_' + str(n), n, 1000000, 1000000 + n * 1000))
    fixtures.extend([
        gap_slice(inputs['acib'], 'first_sample', 15, 0, 2000000),
        gap_slice(inputs['acib'], 'selector_mismatch', 15, 1000000, 2000000, selector=0x45),
        gap_slice(inputs['acib'], 'threshold_zero_bypass', 0, 1000000, 2000000),
        gap_slice(inputs['acib'], 'recent_diagnostic_throttles', 15, 1000000, 2000000, last_diagnostic=1500000),
        gap_slice(inputs['acib'], 'low_counter_wrap', 15, 0xfffffff0, 0x3a88),
        error_latch(inputs['acib'], 'first_error_latch'),
        error_latch(inputs['acib'], 'existing_error_retained', old_flag=1, old_error=0x8060),
        error_latch(inputs['acib'], 'conditional_backend_boundary', opt_in=1),
        error_latch(inputs['acib'], 'already_latched_skips_backend', old_flag=1, opt_in=1),
    ])
    result = {'result': 'PASS', 'unicorn': unicorn.__version__,
              'inputs': {n: {'bytes': v[0], 'sha256': v[1]} for n, v in PINS.items()},
              'fixture_count': len(fixtures), 'fixtures': fixtures,
              'limits': ['Segmented source replay, not an end-to-end live AACP/HCI transaction.',
                         'Queue scheduling, radio transport, time acquisition and trace/error interfaces are controlled boundaries.',
                         'No source-clock, decoder, audible-output or physical-time-unit claim follows from these slices.']}
    out = json.dumps(result, indent=2) + '\n'
    if a.out:
        a.out.write_text(out)
    else:
        print(out, end='')


if __name__ == '__main__':
    main()
