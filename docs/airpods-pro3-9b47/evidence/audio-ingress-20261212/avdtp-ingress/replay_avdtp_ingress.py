#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded, offline original-instruction replay of 9B47 AVDTP ingress.

No device or network access. The three-byte inputs are synthetic AVDTP
signaling payloads. Runtime endpoint, connection, application and stream
objects are fixtures, not a reconstruction of a running device.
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
CORE, SEP, ENDPOINT, CONNECTION = 0x20180000, 0x20181000, 0x20182000, 0x20183000
APP, APP_LIST, APP_NODE, CONTEXT = 0x20184000, 0x20185000, 0x20185100, 0x20186000
STREAM, LIST = 0x20187000, 0x20074bc0
QUEUE, QUEUE_TABLE, MESSAGE = 0x20188000, 0x20188100, 0x20189000
WORK, WORK_TABLE = 0x2018a000, 0x2018a100
POLICY_TABLE, POLICY_CONTEXT = 0x2018b000, 0x2018b100
PACKET, INPUT, LIST_NODE = 0x2018c000, 0x2018d000, 0x2018e000
STACK, END, POST, SUBMIT, POLICY = 0x202fe000, 0x2f0000, 0x2f0100, 0x2f0200, 0x2f0300
CHANNEL, SEID, HANDLE, STREAM_ID = 0x40, 0x0b, 1, 0x7101
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
SIGNALS = {7: 'Start', 8: 'Close', 9: 'Suspend', 10: 'Abort'}
CALLBACKS = {0x76b04: (7, True), 0x76a48: (8, False),
             0x76c68: (9, True), 0x76f40: (10, False)}


class Replay:
    def __init__(self, firmware, mode='wire'):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Execution profile only; not a claim about the physical CPU model.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.mem_write(0x20000000, firmware[0x260000:0x26dc28])
        self.mode = mode
        self.events, self.steps, self.visited = [], 0, set()
        self.stop_reason = 'returned'
        self.allocations = 0
        self.w32(0x20114380 + 0x60, CORE)
        self.w32(CORE, SEP)
        self.w32(CORE + 4, ENDPOINT)
        self.w32(CORE + 8, CONNECTION)
        self.w32(CORE + 0x0c, 0x200029a4)
        self.w8(CORE + 0x29, 1)
        self.w32(CORE + 0x2c, 0)  # Actual bootstrap default; app sends response.
        self.w8(SEP + 0x0d, SEID)
        self.w16(CONNECTION + 0x16, CHANNEL)
        self.w16(ENDPOINT + 0x4c, 0x44)  # Existing media channel for Close branch.
        self.w8(ENDPOINT + 0x52, 4)
        self.w8(ENDPOINT + 0x53, 0)
        self.w8(ENDPOINT + 0x54, 0)
        self.w32(0x20114570 + 0x3c, APP)
        self.w32(APP, POLICY_TABLE)
        self.w32(APP + 4, POLICY_CONTEXT)
        self.w32(POLICY_TABLE + 0x0c, POLICY | 1)
        self.w32(APP + 0x0c, APP_LIST)
        self.w32(APP_LIST + 8, APP_NODE)
        self.w32(APP_NODE, CONTEXT)
        self.w32(APP_NODE + 4, 0)
        self.u.mem_write(APP + 0x5c, firmware[0x238fc0:0x23900c])
        self.w16(CONTEXT + 8, HANDLE)
        self.w8(CONTEXT + 0x0a, 4)
        self.w32(CONTEXT + 0x0c, 1)
        self.w16(CONTEXT + 0x5c, 0x1234)
        self.w8(CONTEXT + 0x5e, 2)
        self.w16(CONTEXT + 0x60, STREAM_ID)
        self.w16(CONTEXT + 0x64, 0x4567)
        self.w32(0x200523f8 + 0x18, 1)  # App enabled.
        self.w8(0x20114008 + 0x31, 1)  # Established execution-context guard.
        self.w32(0x20114cb8 + 0x64, WORK)
        self.w32(0x201189b4 + 0x38, WORK_TABLE)
        self.w32(WORK_TABLE + 0x10, SUBMIT | 1)
        self.w32(0x20114cb8 + 0x70, LIST)
        self.w32(LIST, 0x238268)
        self.w32(LIST + 0x70, LIST_NODE)
        self.w32(LIST_NODE, STREAM)
        self.w32(LIST_NODE + 0x0c, 0)
        self.w32(STREAM, 0x237d6c)
        self.w16(STREAM + 0x2a, STREAM_ID)
        self.w32(STREAM + 0xe0, 0)  # Optional pending/child stream absent.
        for obj, descriptor in ((LIST, 0x23b330), (STREAM, 0x23b308)):
            self.w32(obj + 4, descriptor)
            self.w32(obj + 8, 0)  # Optional HSM observer absent.
            self.w8(obj + 0x10, 0)
            self.w32(obj + 0x14, obj)
            self.w32(obj + 0x1c, QUEUE)
        self.w32(QUEUE, QUEUE_TABLE)
        self.w32(QUEUE_TABLE + 0x10, POST | 1)
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w8(self, at, n): self.u.mem_write(at, bytes([n]))
    def w16(self, at, n): self.u.mem_write(at, struct.pack('<H', n))
    def w32(self, at, n): self.u.mem_write(at, struct.pack('<I', n))
    def r8(self, at): return self.u.mem_read(at, 1)[0]
    def r16(self, at): return struct.unpack('<H', self.u.mem_read(at, 2))[0]
    def r32(self, at): return struct.unpack('<I', self.u.mem_read(at, 4))[0]
    def regs(self): return [self.u.reg_read(r) for r in REGS]

    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def stop(self, why):
        self.stop_reason = why
        self.u.emu_stop()

    def hook(self, u, address, size, _):
        self.steps += 1
        self.visited.add(address)
        r0, r1, r2, r3 = self.regs()
        if address in (0x3c614, 0x3c54c, 0x10d36c):
            self.ret(0)  # Logging backend only; argument helpers execute.
        elif address in (0x3bcd4, 0x2456c):
            raise AssertionError(f'Unexpected firmware assertion {address:#x}')
        elif address in CALLBACKS:
            signal, array = CALLBACKS[address]
            self.events.append({'observation': 'installed AVDTP callback',
                                'signal': signal, 'name': SIGNALS[signal],
                                'pc': hex(address), 'transaction': r0,
                                'handles': [self.r16(r1+2*i) for i in range(r2)]
                                if array else [r1],
                                'count': r2 if array else 1})
        elif address == 0x77c2c:
            self.events.append({'observation': 'application event',
                                'event': self.r16(r0+8),
                                'handle': self.r16(r0+0x1e),
                                'transaction': self.r8(r0+0x20)})
        elif address == 0x77ab8:
            self.events.append({'observation': 'application cleanup',
                                'context': hex(r0), 'reason': r1, 'flag': r2})
        elif address == SUBMIT:
            self.events.append({'boundary': 'asynchronous audio work submission',
                                'work': hex(r0), 'operation': hex(r3),
                                'callback': hex(r2 & ~1), 'stream_id': self.r16(r1)})
            self.stop('audio work submitted; scheduler not executed')
        elif address == POLICY:
            self.events.append({'boundary': 'application Start policy callback',
                                'context': hex(r0), 'policy_context': hex(r1)})
            self.stop('Start policy callback; no approval synthesized')
        elif address in (0x51130, 0x51160, 0x4e250, 0x515c4):
            sp = u.reg_read(UC_ARM_REG_SP)
            self.events.append({'boundary': 'response construction', 'pc': hex(address),
                                'arguments': [r0, r1, r2, r3],
                                'stack_words': [self.r32(sp), self.r32(sp+4)]})
            self.stop('response construction not executed')
        elif address == 0xfcbd0:
            ptr = MESSAGE + self.allocations * 0x40
            self.allocations += 1
            self.events.append({'stub': 'successful message allocation', 'message_ptr': hex(ptr)})
            self.ret(ptr)
        elif address == POST:
            self.events.append({'boundary': 'message queue', 'recipient': hex(r1),
                                'message': hex(self.r16(r2+4)),
                                'payload_halfword': self.r16(r2+6)})
            if self.mode == 'list_dispatch':
                self.stop('shared stream stop message queued; notification tail not executed')
            else:
                self.ret(0)
        elif address == 0x115e84 and self.mode == 'stream_table':
            self.events.append({'stub': 'record shared stream action without side effects',
                                'action': r1, 'event': r3})
            self.ret(0)

    def run(self, start, args, stack_word=0):
        for reg, value in zip(REGS, args): self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, END | 1)
        self.w32(STACK, stack_word)
        self.u.emu_start(start | 1, END, count=20000)
        assert self.steps < 20000, 'Instruction budget exhausted'
        return {'instructions': self.steps, 'stop': self.stop_reason,
                'return_register': self.u.reg_read(UC_ARM_REG_R0),
                'endpoint_state': self.r8(ENDPOINT+0x52),
                'application_state': self.r8(CONTEXT+0x0a),
                'audio_state': self.r8(CONTEXT+0x5e),
                'transaction_saved': self.r8(CONTEXT+0x13),
                'stream_state': self.r8(STREAM+0x10),
                'events': self.events}


def wire_case(firmware, signal, label, name=None, **changes):
    r = Replay(firmware)
    if signal == 7:
        r.w8(ENDPOINT+0x52, 3)
        r.w8(CONTEXT+0x0a, 0)
        r.w8(CONTEXT+0x5e, 0)
    for key, value in changes.items():
        if key == 'endpoint_state': r.w8(ENDPOINT+0x52, value)
        elif key == 'audio_state': r.w8(CONTEXT+0x5e, value)
        elif key == 'app_state': r.w8(CONTEXT+0x0a, value)
        elif key == 'enabled': r.w32(0x200523f8+0x18, value)
        elif key not in ('wire_seid', 'empty_payload'): raise ValueError(key)
    packet = bytes([label << 4, signal])
    if not changes.get('empty_payload'):
        packet += bytes([changes.get('wire_seid', SEID) << 2])
    r.u.mem_write(PACKET, packet)
    result = r.run(0x4f644, [CHANNEL, PACKET, len(packet)])
    return {'scope': 'raw single-packet signaling receive',
            'name': name or f'{SIGNALS[signal]} transaction {label}',
            'signal': signal, 'payload_hex': packet.hex(), 'fixture_changes': changes,
            **result}, r


def main():
    if not __debug__:
        raise SystemExit('Run without -O/-OO: replay assertions are required.')
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('firmware', type=Path)
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    firmware = args.firmware.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    cases, coverage = [], set()
    for signal in SIGNALS:
        for label in (0, 1, 7, 15):
            case, r = wire_case(firmware, signal, label)
            callbacks = [e for e in case['events'] if e.get('observation') == 'installed AVDTP callback']
            assert len(callbacks) == 1 and callbacks[0]['signal'] == signal
            assert callbacks[0]['transaction'] == label and callbacks[0]['handles'] == [HANDLE]
            if signal == 7:
                assert case['stop'].startswith('Start policy')
                assert case['application_state'] == 1 and case['transaction_saved'] == label
                assert r.r16(CONTEXT+0x64) == 0
                assert case['events'][-2]['event'] == 5
            else:
                assert case['stop'].startswith('audio work submitted')
                assert case['application_state'] == 0 and case['audio_state'] == 4
                assert case['events'][-1]['operation'] == '0x17'
                assert case['events'][-1]['callback'] == '0x10f9fc'
                assert case['events'][-1]['stream_id'] == STREAM_ID
                assert 0x10ae1c not in r.visited and 0x10ae9c not in r.visited
            cases.append(case); coverage.update(r.visited)
    for audio_state in (1, 3, 0, 4):
        case, r = wire_case(firmware, 9, 5, f'Suspend audio state {audio_state}', audio_state=audio_state)
        submitted = any(e.get('boundary') == 'asynchronous audio work submission' for e in case['events'])
        assert submitted == (audio_state in (1, 3))
        cases.append(case); coverage.update(r.visited)
    for signal, state in ((7, 4), (8, 2), (9, 3)):
        case, r = wire_case(firmware, signal, 3, f'{SIGNALS[signal]} invalid endpoint state', endpoint_state=state)
        assert not any(e.get('observation') == 'installed AVDTP callback' for e in case['events'])
        assert case['stop'].startswith('response construction')
        cases.append(case); coverage.update(r.visited)
    for signal in (7, 8, 9, 10):
        case, r = wire_case(firmware, signal, 2, f'{SIGNALS[signal]} unknown endpoint', wire_seid=SEID+1)
        assert not any(e.get('observation') == 'installed AVDTP callback' for e in case['events'])
        cases.append(case); coverage.update(r.visited)
    for signal in (7, 9):
        case, r = wire_case(firmware, signal, 4, f'{SIGNALS[signal]} empty endpoint payload', empty_payload=True)
        assert not any(e.get('observation') == 'installed AVDTP callback' for e in case['events'])
        cases.append(case); coverage.update(r.visited)
    case, r = wire_case(firmware, 9, 9, 'Suspend application disabled', enabled=0)
    assert not any(e.get('boundary') == 'asynchronous audio work submission' for e in case['events'])
    cases.append(case); coverage.update(r.visited)

    r = Replay(firmware, 'work_callback')
    r.w16(INPUT, STREAM_ID)
    case = r.run(0x10f9fc, [INPUT])
    queue = [e for e in case['events'] if e.get('boundary') == 'message queue']
    assert len(queue) == 1 and queue[0]['recipient'] == hex(LIST)
    assert queue[0]['message'] == '0x102' and queue[0]['payload_halfword'] == STREAM_ID
    cases.append({'scope': 'segmented audio work callback', **case}); coverage.update(r.visited)
    r = Replay(firmware, 'work_callback')
    r.w16(INPUT, STREAM_ID+1)
    case = r.run(0x10f9fc, [INPUT])
    assert not any(e.get('boundary') == 'message queue' for e in case['events'])
    cases.append({'scope': 'audio work callback unknown stream ID', **case}); coverage.update(r.visited)

    r = Replay(firmware, 'list_dispatch')
    r.w16(INPUT+4, 0x102); r.w16(INPUT+6, STREAM_ID)
    case = r.run(0x807d4, [LIST, INPUT])
    queue = [e for e in case['events'] if e.get('boundary') == 'message queue']
    assert len(queue) == 1 and queue[0]['recipient'] == hex(STREAM)
    assert queue[0]['message'] == '0x102'
    assert all(pc in r.visited for pc in (0x1161ac, 0x116264, 0x103afe, 0x104190))
    cases.append({'scope': 'segmented stream-list dispatch', **case}); coverage.update(r.visited)

    def expected_destination(start, event):
        state = start
        while state != 255:
            base = 0x23b0dc + state*8
            first = struct.unpack_from('<H', firmware, base)[0]
            for j in range(firmware[base+7]):
                action, ev, dest = firmware[0x23b224+3*(first+j):0x23b224+3*(first+j)+3]
                if ev == event:
                    while dest != 255 and firmware[0x23b0dc+dest*8+5] != 255:
                        dest = firmware[0x23b0dc+dest*8+5]
                    return start if dest == 255 else dest
            state = firmware[base+4]
        return start
    for state in range(41):
        r = Replay(firmware, 'stream_table')
        r.w8(STREAM+0x10, state); r.w16(INPUT+4, 0x102)
        case = r.run(0x807d4, [STREAM, INPUT])
        assert case['stream_state'] == expected_destination(state, 2)
        cases.append({'scope': 'shared stream event2 table replay; actions recorded only',
                      'start_state': state, **case}); coverage.update(r.visited)
    for event in (29, 30):
        r = Replay(firmware, 'stream_table')
        r.w8(STREAM+0x10, 27); r.w16(INPUT+4, 0x100+event)
        case = r.run(0x807d4, [STREAM, INPUT])
        assert case['stream_state'] == 30
        cases.append({'scope': 'shared stream state27 completion table replay; actions recorded only',
                      'event': event, **case}); coverage.update(r.visited)

    report = {'firmware': {'bytes': SIZE, 'sha256': SHA}, 'unicorn': unicorn.__version__,
              'result': 'pass', 'case_count': len(cases), 'cases': cases,
              'unique_executed_instruction_addresses': len(coverage),
              'boundaries': [
                  'Single complete AVDTP command payloads; L2CAP/channel establishment and fragmentation are not executed.',
                  'Endpoint/channel and app-context lookups execute against synthetic objects; their production lifetime and reachability are not established.',
                  'Logging backends and successful message allocation are substituted; work submission and queue delivery are segmented.',
                  'Incoming Start stops at its application policy callback. Approval and audio creation are not synthesized.',
                  'Close uses an existing media-channel fixture; successful teardown stops before response construction and media-channel shutdown.',
                  'Stream-list dispatch executes installed action and virtual methods, stopping when shared stream message102 is queued, before the notification tail.',
                  'Shared stream state tests execute the original HSM but record actions without side effects; they do not prove asynchronous teardown completion.',
                  'Optional HSM callback object+8/engine+4 is zero; production callbacks can run before handled actions and on unhandled events.'
              ]}
    rendered = json.dumps(report, indent=2)+'\n'
    if args.output: args.output.write_text(rendered)
    else: print(rendered, end='')


if __name__ == '__main__': main()
