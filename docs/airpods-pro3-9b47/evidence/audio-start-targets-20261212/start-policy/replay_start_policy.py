#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline original-instruction replay of bounded 9B47 START policy segments.

Two distinct segments are replayed: wire START to the installed policy request,
and the installed grant/reject methods to application events/audio-create work.
No policy decision is synthesized between those segments. Runtime objects and
service results are fixtures. There is no device or network access.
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
QUEUE, QUEUE_TABLE, MESSAGE = 0x20188000, 0x20188100, 0x20189000
WORK, WORK_TABLE = 0x2018a000, 0x2018a100
POLICY_TABLE, MANAGER = 0x20117618, 0x200ce9d0
PROVIDER, PEER, CODECS = 0x2018b000, 0x2018b100, 0x2018b200
PACKET = 0x2018c000
STACK, END, POST, SUBMIT = 0x202fe000, 0x2f0000, 0x2f0100, 0x2f0200
CHANNEL, SEID, HANDLE, STREAM_ID = 0x40, 0x0b, 1, 0x7101
PEER_BYTES = bytes.fromhex('020406080a0c')
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
STUBBED = {0x3c614, 0x3c54c, 0x10d36c, 0xdf82c, 0xdf86c,
           0x418ac, 0x41990, 0x87d70, 0xa78e4, 0xa7c74, POST, SUBMIT,
           0x51130, 0x51160, 0x4e250, 0x515c4}


class Replay:
    def __init__(self, firmware, identity=True, property_result=0):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # Execution profile only, not a physical CPU identification.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.mem_write(0x20000000, firmware[0x260000:0x26dc28])
        self.events, self.steps, self.visited = [], 0, set()
        self.stop_reason = 'returned'
        self.allocations = 0
        self.identity, self.property_result = identity, property_result
        self.w32(0x20114380 + 0x60, CORE)
        self.w32(CORE, SEP)
        self.w32(CORE + 4, ENDPOINT)
        self.w32(CORE + 8, CONNECTION)
        self.w32(CORE + 0x0c, 0x200029a4)
        self.w8(CORE + 0x29, 1)
        self.w32(CORE + 0x2c, 0)
        self.w8(SEP + 0x0d, SEID)
        self.w16(CONNECTION + 0x16, CHANNEL)
        self.w32(ENDPOINT + 0x4c, 0x00450044)
        self.w8(ENDPOINT + 0x52, 3)
        self.w8(ENDPOINT + 0x53, 0)
        self.w8(ENDPOINT + 0x54, 0)
        self.w32(SEP + 4, CODECS)
        self.w8(SEP + 0x13, 1)
        self.u.mem_write(CODECS, bytes.fromhex('0700020000000000'))
        self.w32(0x20114570 + 0x3c, APP)
        self.w32(APP, POLICY_TABLE)
        self.w32(APP + 4, 0)
        self.w32(APP + 0x0c, APP_LIST)
        self.w32(APP_LIST + 8, APP_NODE)
        self.w32(APP_NODE, CONTEXT)
        self.w32(APP_NODE + 4, 0)
        self.u.mem_write(APP + 0x5c, firmware[0x238fc0:0x23900c])
        self.u.mem_write(CONTEXT, PEER_BYTES)
        self.u.mem_write(PEER, PEER_BYTES)
        self.w16(CONTEXT + 8, HANDLE)
        self.w8(CONTEXT + 0x0a, 1)
        self.w32(CONTEXT + 0x0c, 1)
        self.w8(CONTEXT + 0x13, 7)
        self.w8(CONTEXT + 0x1a, 2)
        self.w32(CONTEXT + 0x1c, 0x10203040)
        self.w32(CONTEXT + 0x20, 0x50607080)
        self.w16(CONTEXT + 0x5c, 0x1234)
        self.w8(CONTEXT + 0x5e, 0)
        self.w16(CONTEXT + 0x60, STREAM_ID)
        self.w16(CONTEXT + 0x64, 0x4567)
        self.w32(CONTEXT + 0x68, 0x0e)
        self.w32(0x200523f8 + 0x18, 1)
        self.w8(0x20114008 + 0x31, 1)
        self.w32(0x20114cb8 + 0x64, WORK)
        self.w32(0x201189b4 + 0x38, WORK_TABLE)
        self.w32(WORK_TABLE + 0x10, SUBMIT | 1)
        self.w32(0x201148d4 + 0x38, MANAGER)
        self.w32(MANAGER + 0x1c, QUEUE)
        self.w32(QUEUE, QUEUE_TABLE)
        self.w32(QUEUE_TABLE + 0x10, POST | 1)
        self.w32(PROVIDER, 0x2327c4)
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
        if address in (0x3c614, 0x3c54c, 0x10d36c, 0xdf82c, 0xdf86c):
            self.ret(0)
        elif address in (0x3bcd4, 0x2456c):
            raise AssertionError(f'Unexpected firmware assertion {address:#x}')
        elif address in (0x418ac, 0x41990):
            self.events.append({'stub': 'application synchronization boundary', 'pc': hex(address)})
            self.ret(0)
        elif address == 0x87d70:
            ptr = MESSAGE + self.allocations * 0x40
            self.allocations += 1
            self.events.append({'stub': 'successful allocation', 'size': r0, 'pointer': hex(ptr)})
            self.ret(ptr)
        elif address == 0xa78e4:
            self.events.append({'stub': 'peer identity prerequisite query', 'return': 0})
            self.ret(0)
        elif address == 0xa7c74:
            self.w16(r1, 0x0f if self.identity else 0x01)
            self.w16(r2, 0x1200)
            self.events.append({'stub': 'peer identity query', 'vendor': self.r16(r1),
                                'product': self.r16(r2), 'return': 1})
            self.ret(1)
        elif address == 0x76b04:
            self.events.append({'observation': 'installed AVDTP START callback',
                                'pc': hex(address), 'transaction': r0,
                                'handles': [self.r16(r1+2*i) for i in range(r2)]})
        elif address == 0xa0168:
            self.events.append({'observation': 'installed START policy callback',
                                'pc': hex(address), 'peer_hex': bytes(u.mem_read(r0, 6)).hex()})
        elif address in (0xe17f0, 0xe1810):
            self.events.append({'observation': 'installed policy completion method',
                                'pc': hex(address), 'grant': address == 0xe17f0,
                                'peer_hex': bytes(u.mem_read(r1, 6)).hex()})
        elif address == 0xf1df4:
            self.events.append({'observation': 'policy manager table action',
                                'action': r1, 'event': r3, 'state': self.r8(MANAGER+0x10)})
        elif address == 0x77c2c:
            event = self.r16(r0+8)
            self.events.append({'observation': 'application event', 'event': event,
                                'status_word': hex(self.r32(r0+0x0c)),
                                'handle': self.r16(r0+0x1e),
                                'transaction': self.r8(r0+0x20)})
            if event == 9:
                self.stop('application error event9; error handler not executed')
        elif address == 0x10f598:
            self.events.append({'observation': 'installed audio-create API', 'pc': hex(address),
                                'session_handle': r0, 'config_hex': bytes(u.mem_read(r1, 20)).hex(),
                                'output_stream_id_pointer': hex(r2)})
        elif address == POST:
            self.events.append({'boundary': 'policy manager message queue', 'recipient': hex(r1),
                                'message_id': hex(self.r16(r2+4)),
                                'peer_hex': bytes(u.mem_read(r2+6, 6)).hex(),
                                'category': self.r8(r2+0x0c), 'flag': self.r8(r2+0x0d),
                                'vtable': hex(self.r32(r2))})
            self.stop('policy message queued; arbitration not executed')
        elif address == SUBMIT:
            entry = {'boundary': 'asynchronous audio work submission', 'operation': hex(r3),
                     'callback': hex(r2 & ~1)}
            if r3 == 0x29:
                entry.update({'peer_hex': bytes(u.mem_read(self.r32(r1), 6)).hex(),
                              'property_boolean': self.r8(r1+4),
                              'stub_return': self.property_result})
                self.events.append(entry)
                self.ret(self.property_result)
            elif r3 == 0x11:
                entry.update({'session_handle': self.r16(r1),
                              'config_hex': bytes(u.mem_read(self.r32(r1+4), 20)).hex(),
                              'output_stream_id_pointer': hex(self.r32(r1+8))})
                self.events.append(entry)
                self.stop('audio-create work queued; scheduler and creation callback not executed')
            else:
                raise AssertionError(f'Unexpected audio work operation {r3:#x}')
        elif address in (0x51130, 0x51160, 0x4e250, 0x515c4):
            sp = u.reg_read(UC_ARM_REG_SP)
            self.events.append({'boundary': 'response construction', 'pc': hex(address),
                                'arguments': [r0, r1, r2, r3],
                                'stack_words': [self.r32(sp), self.r32(sp+4)]})
            self.stop('response construction not executed')

    def run(self, start, args):
        before = self.steps
        self.stop_reason = 'returned'
        for reg, value in zip(REGS, args): self.u.reg_write(reg, value)
        self.u.reg_write(UC_ARM_REG_SP, STACK)
        self.u.reg_write(UC_ARM_REG_LR, END | 1)
        self.u.emu_start(start | 1, END, count=20000)
        assert self.steps-before < 20000, 'Instruction budget exhausted'
        return {'emulator_steps': self.steps-before, 'stop': self.stop_reason,
                'return_register': self.u.reg_read(UC_ARM_REG_R0),
                'endpoint_state': self.r8(ENDPOINT+0x52),
                'application_state': self.r8(CONTEXT+0x0a),
                'audio_state': self.r8(CONTEXT+0x5e),
                'transaction_saved': self.r8(CONTEXT+0x13),
                'events': list(self.events)}


def all_cases(firmware):
    cases, coverage = [], set()
    def save(name, scope, result, r, fixture=None):
        cases.append({'name': name, 'scope': scope, 'fixture_changes': fixture or {}, **result})
        coverage.update(r.visited)
    for enabled in (1, 0):
        r = Replay(firmware)
        r.run(0xe1ec4, [enabled])
        assert r.r32(POLICY_TABLE+0x0c) == (0xa0169 if enabled else 0)
        r.events.clear()
        r.w8(CONTEXT+0x0a, 0)
        r.u.mem_write(PACKET, bytes([0x70, 7, SEID << 2]))
        result = r.run(0x4f644, [CHANNEL, PACKET, 3])
        events = result['events']
        assert result['application_state'] == 1 and result['transaction_saved'] == 7
        assert r.r16(CONTEXT+0x64) == 0
        if enabled:
            request = events[-1]
            assert request['message_id'] == '0x116' and request['category'] == request['flag'] == 0
            assert request['peer_hex'] == PEER_BYTES.hex() and request['recipient'] == hex(MANAGER)
            assert request['vtable'] == '0x22f3dc'
            assert not any(e.get('event') in (6, 7) for e in events)
        else:
            assert any(e.get('event') == 7 for e in events)
            assert not any(e.get('boundary') == 'policy manager message queue' for e in events)
        save('wire START with '+('enabled' if enabled else 'disabled')+' policy table',
             'initializer and raw single-packet receive to policy/response boundary', result, r,
             {'enabled_initializer_argument': enabled, 'wire_hex': '70072c'})
    # A separate, explicitly selected arbitration-state fixture. Deliver the
    # original request made above through the actual message adapter and HSM.
    # State 13 inherits state 12's event22/action23 rejection row. This does not
    # establish that production arbitration is in state 13 on an arbitrary START.
    r = Replay(firmware)
    r.run(0xe1ec4, [1])
    r.events.clear()
    r.w8(CONTEXT+0x0a, 0)
    r.u.mem_write(PACKET, bytes([0x70, 7, SEID << 2]))
    r.run(0x4f644, [CHANNEL, PACKET, 3])
    r.w32(MANAGER+4, 0x23403c)
    r.w32(MANAGER+8, 0)
    r.w8(MANAGER+0x10, 13)
    r.w32(MANAGER+0x14, MANAGER)
    r.w32(MANAGER+0x7c, PROVIDER)
    result = r.run(0x807d4, [MANAGER, MESSAGE])
    assert any(e.get('action') == 23 and e.get('event') == 22 for e in result['events'])
    assert any(e.get('pc') == '0xe1810' for e in result['events'])
    assert [e['event'] for e in result['events'] if e.get('observation') == 'application event'] == [5, 7]
    assert result['events'][-1]['pc'] == '0x515c4'
    assert result['events'][-1]['stack_words'][0] == 0x13
    assert result['application_state'] == 1 and not any(e.get('operation') for e in result['events'])
    save('queued START delivered to selected manager state13',
         'raw request followed by explicit message delivery in synthetic arbitration state13',
         result, r, {'manager_state': 13, 'observer': 'absent', 'wire_hex': '70072c'})
    for grant in (True, False):
        for identity in ((True, False) if grant else (False,)):
            for property_result in ((0, 0x85) if grant and identity else (0,)):
                r = Replay(firmware, identity, property_result)
                method = r.r32(0x2327c4+(0x0c if grant else 0x10)) & ~1
                result = r.run(method, [PROVIDER, PEER])
                events = result['events']
                assert any(e.get('event') == (6 if grant else 7) for e in events)
                if grant:
                    assert result['application_state'] == 2 and result['audio_state'] == 1
                    work = [e for e in events if e.get('boundary') == 'asynchronous audio work submission']
                    assert [e['operation'] for e in work] == ['0x29', '0x11']
                    assert work[0]['property_boolean'] == int(identity)
                    assert work[1]['callback'] == '0x10fb08'
                    assert work[1]['session_handle'] == 0x1234
                    assert work[1]['output_stream_id_pointer'] == hex(CONTEXT+0x60)
                    assert work[1]['config_hex'] == '0200000040302010807060504000440045000700'
                else:
                    assert result['application_state'] == 1 and result['audio_state'] == 0
                    assert events[-1]['pc'] == '0x515c4'
                    assert events[-1]['arguments'][0] == 7 and events[-1]['stack_words'][0] == 0x13
                    assert not any(e.get('operation') for e in events)
                save(('grant' if grant else 'reject')+f' identity={identity} property_return={property_result:#x}',
                     'installed completion method; policy arbitration is a separate unresolved boundary',
                     result, r, {'identity_query_matches': identity, 'property_work_return': property_result})
    for label, change in (
            ('missing peer', {'peer': '020406080aff'}),
            ('application state0', {'application_state': 0}),
            ('application state2', {'application_state': 2}),
            ('invalid transaction', {'transaction': 255}),
            ('audio state1', {'audio_state': 1}),
            ('audio state2', {'audio_state': 2}),
            ('audio state3', {'audio_state': 3}),
            ('audio state4', {'audio_state': 4}),
            ('audio state5', {'audio_state': 5}),
            ('no matching codec', {'codec': 3}),
            ('invalid endpoint association', {'endpoint_connection': 255})):
        r = Replay(firmware)
        for field, value in change.items():
            if field == 'peer': r.u.mem_write(PEER, bytes.fromhex(value))
            elif field == 'application_state': r.w8(CONTEXT+0x0a, value)
            elif field == 'transaction': r.w8(CONTEXT+0x13, value)
            elif field == 'audio_state': r.w8(CONTEXT+0x5e, value)
            elif field == 'codec': r.w8(CODECS+2, value)
            elif field == 'endpoint_connection': r.w8(ENDPOINT+0x53, value)
        result = r.run(0xe17f0, [PROVIDER, PEER])
        created = any(e.get('operation') == '0x11' for e in result['events'])
        assert created == (label == 'audio state4'), label
        if label == 'missing peer': assert result['return_register'] == 0x78
        elif label.startswith('application state'): assert result['return_register'] == 0x85
        elif label == 'invalid transaction':
            assert result['return_register'] == 0 and result['application_state'] == 1
            assert result['audio_state'] == 0 and result['stop'] == 'returned'
            assert [e['event'] for e in result['events'] if 'event' in e] == [6]
        elif label.startswith('audio state') and label != 'audio state4':
            err = next(e for e in result['events'] if e.get('event') == 9)
            assert err['status_word'] == ('0xf41' if label == 'audio state5' else '0xf3e')
        elif label == 'no matching codec':
            assert result['events'][-1]['status_word'] == '0xf4c' and result['audio_state'] == 0
        elif label == 'invalid endpoint association':
            assert result['events'][-1]['status_word'] == '0x78' and result['audio_state'] == 0
        save('grant guard: '+label, 'installed grant with changed synthetic application/endpoint state',
             result, r, change)
    return cases, coverage


def main():
    if not __debug__:
        raise SystemExit('Run without -O/-OO: replay assertions are required.')
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('firmware', type=Path)
    ap.add_argument('--output', type=Path)
    args = ap.parse_args()
    firmware = args.firmware.read_bytes()
    assert len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA
    cases, coverage = all_cases(firmware)
    result = {'image': {'bytes': SIZE, 'sha256': SHA}, 'result': 'pass',
              'unicorn_version': unicorn.__version__, 'case_count': len(cases),
              'distinct_reached_addresses': len(coverage),
              'firmware_addresses_substituted': [hex(a) for a in sorted(coverage & STUBBED) if a < 0x270000],
              'scope': 'Separate original-code START-request and grant/reject-completion segments; selected manager state13 rejection.',
              'unresolved': ['General policy-state reachability and arbitration from request 0x116 to grant selection.',
                             'Audio scheduler, create callback 0x10fb08, stream start, and tracker setup/reset.',
                             'Response construction/transmission and concurrent lock behavior.'],
              'cases': cases}
    rendered = json.dumps(result, indent=2)+'\n'
    if args.output: args.output.write_text(rendered)
    else: print(rendered, end='')


if __name__ == '__main__': main()
