#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite 9B47 last-Bluetooth-client completion and selected ST5 consumers.

No device I/O. Original state engines, message builders, broker dispatch,
backend wrappers and selected listeners execute under explicit queue delivery.
The radio command sink, graph lookup, app receiver and stated services are
controlled boundaries. The last-LP-client sequence stops at the graph request.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--rkof', required=True, type=Path)
p.add_argument('--baseline', type=Path, default=HERE.parents[1]/'audio-ingress-20261212'/'clock-subscribers')
p.add_argument('--lifecycle-dir', type=Path, default=HERE.parents[1]/'audio-lifecycle-20261211'/'tracker')
p.add_argument('--out', type=Path)
a = p.parse_args()
if not __debug__:
    raise SystemExit('Run without -O/-OO: replay assertions are required.')
spec = json.loads((HERE/'proof-spec.json').read_text())
for name, pin in spec['baseline_scripts'].items():
    base = a.baseline if name == 'replay_clock_subscribers.py' else a.lifecycle_dir
    assert hashlib.sha256((base/name).read_bytes()).hexdigest() == pin, 'Baseline identity: '+name
sys.path.insert(0, str(a.lifecycle_dir.resolve()))
from replay_routing import GRAPH_SEND, OWNER
from replay_lifecycle import SHA, OBJ, OUT, REGS, END, STACK
from unicorn.arm_const import *

# Import only the pinned baseline's imports, constants and replay class. Its
# command-line parser and old fixture suite are intentionally not executed.
source = ast.parse((a.baseline/'replay_clock_subscribers.py').read_text())
nodes = [n for n in source.body if isinstance(n, (ast.Import, ast.ImportFrom)) or
         (isinstance(n, ast.Assign) and all(x.id.isupper() for t in n.targets for x in ast.walk(t)
                                          if isinstance(x, ast.Name))) or
         (isinstance(n, ast.ClassDef) and n.name == 'SubscriberReplay')]
base = {'__file__': str(a.baseline/'replay_clock_subscribers.py')}
exec(compile(ast.Module(body=nodes, type_ignores=[]), 'pinned_clock_subscriber_baseline', 'exec'), base)
SubscriberReplay = base['SubscriberReplay']
for key in ('CLOCK', 'BROKER', 'BT', 'BTA', 'STREAM', 'SYNC', 'QUEUE', 'QUEUE_VT',
            'MESSAGE', 'LOGGER', 'LOGGER_VT', 'ST_PUBLISHER', 'BC_PUBLISHER',
            'SEND', 'NAMES', 'ERROR', 'GLOBAL', 'HANDLE', 'GENERATION', 'BT_HANDLE'):
    globals()[key] = base[key]

LP, LP_BACKEND, CALLBACK_OWNER = 0x200744f0, 0x20182000, 0x20183000
BT_BACKEND, MAP, LP_HANDLE = 0x20116a58, 0x2000b5d0, 0x22
METRICS, ST_LISTENER = 0x20074e10, 0x20116a40
REGISTRY, REGISTRY_VT, LOOKUP = 0x20074bc0, 0x20184000, 0x2e0500
CALLBACK_DATA = 0x20185000
NAMES[LP] = 'lp_provider'


class ReachedBoundary(Exception):
    pass


class CompletionReplay(SubscriberReplay):
    def __init__(self, blob, cancel_result=ERROR, other_lp_client=True):
        self.callback_queue, self.command_requests, self.app_events = [], [], []
        self.new_notifications, self.st_consumers, self.graph_requests = [], [], []
        self.boundaries, self.lookup_calls, self.lower_stream_calls, self.tracker_at_st5 = [], [], [], []
        self.expected_assert = False
        super().__init__(blob, cancel_result=cancel_result, other_bt_client=False)
        self.w32(BT+0x2c, BT_BACKEND)
        self.w32(BT_BACKEND, 0x238b1c)
        self.w32(BT+0x5c, LP)
        self.w16(BT+0x78, LP_HANDLE)
        # Source DATA gives controller selectors 0/a0 and 1/40. Bootstrap fills
        # only their provider pointers. The source mapping is verified separately.
        self.uc.mem_write(MAP+0x10, blob[0x26b5e0:0x26b5f0])
        self.w32(MAP+0x14, BTA)
        self.w32(MAP+0x1c, BT)
        self.w32(0x20114c3c+0x4c, CALLBACK_OWNER)
        self.w32(CALLBACK_OWNER+0x34, QUEUE)
        for at, val in ((LP, 0x237534), (LP+4, 0x23975c), (LP+8, 0x807ff),
                        (LP+0x14, LP), (LP+0x1c, QUEUE), (LP+0x24, LOGGER),
                        (LP+0x40, LP_BACKEND), (LP_BACKEND, 0x238c44),
                        (LP_BACKEND+4, LP), (LP_BACKEND+8, CALLBACK_OWNER)):
            self.w32(at, val)
        self.w8(LP+0x10, 3)
        self.w16(LP+0x58, 3)
        for i, h in enumerate((LP_HANDLE, 0x33 if other_lp_client else 0xffff, 0xffff)):
            self.w16(LP+0x44+4*i, h)
            self.w8(LP+0x46+4*i, 0)
        self.run(0x80538, (LP+0x30, BROKER, 0x4c50))
        self.register(BT+0x38, 0x2372f4, (0x444d, 0x4c50), BT)
        self.register(METRICS, 0x237588, (0x5354,))
        self.register(ST_LISTENER, 0x238f14, (0x5354,))
        self.w32(REGISTRY, REGISTRY_VT)
        self.w32(REGISTRY_VT+0x20, LOOKUP|1)
        self.w32(METRICS+0x70, REGISTRY)
        self.w32(0x20114cb8+0x70, REGISTRY)
        self.w32(0x201189b4+0x6c, QUEUE)
        self.w32(0x20114cb8+4, 1)  # app-forwarding client readiness, explicit seed
        self.w32(0x2000bea8+0x40, 0x8f989)  # initialized DATA receiver, stubbed at entry
        self.w16(STREAM+0x3c, 1)  # metrics eligibility getter, explicit seed
        self.uc.mem_write(METRICS+0x24, bytes(range(72)))
        self.metrics_before = bytes(self.uc.mem_read(METRICS+0x24, 72))
        self.setup_instructions = self.steps
        self.events = []
        self.visited = set()

    def register(self, listener, vt, namespaces, owner=None):
        # Seed the intrusive list links, as laid out by the pinned constructors;
        # execute the original broker's namespace subscription implementation.
        tail = self.r32(BROKER+8)
        for at, val in ((listener, vt), (listener+4, BROKER), (listener+8, 0),
                        (listener+12, tail), (listener+16, 0), (listener+20, 0),
                        (tail, listener), (BROKER+8, listener+8)):
            self.w32(at, val)
        if owner is not None:
            self.w32(listener+0x18, owner)
        for ns in namespaces:
            self.run(self.r32(self.r32(BROKER)+4)&~1, (BROKER, ns, listener))

    def hook(self, u, pc, size, data):
        if pc == 0x810b0:
            queue, callback, context, length = [u.reg_read(r) for r in REGS]
            assert queue == QUEUE
            assert (callback, length) in ((0x10abfd, 4), (0x10c361, 8), (0x10ed01, 24))
            self.callback_queue.append({'callback': hex(callback&~1),
                'bytes': bytes(u.mem_read(context, length)).hex(), 'delivered': False, 'completed': False})
            self.ret(0)
            return
        if pc == 0x3c614:
            self.ret(0)  # radio command diagnostic output only
            return
        if pc == 0x2fe68:
            operation, context, length, predicate = [u.reg_read(r) for r in REGS]
            assert (operation, length, predicate) == (0x15, 4, 0x304c5)
            raw = bytes(u.mem_read(context, length))
            assert raw == bytes.fromhex('0001ffff')
            self.command_requests.append({'operation': hex(operation), 'bytes': raw.hex(),
                                          'duplicate_predicate': hex(predicate)})
            self.ret(0)
            return
        if pc == GRAPH_SEND and u.reg_read(UC_ARM_REG_R2) == 0xca:
            component, prop, payload = [u.reg_read(r) for r in REGS[1:]]
            length = self.r32(u.reg_read(UC_ARM_REG_SP))
            assert (component, prop, length) == (0x6c72734d, 0xca, 40)
            raw = bytes(u.mem_read(payload, length))
            assert struct.unpack_from('<I', raw, 20)[0] == 0x69646c65
            self.graph_requests.append({'component': 'lrsM', 'property': hex(prop),
                'bytes': raw.hex(), 'target_state': 'idle', 'executed': False})
            self.boundaries.append('stopped_before_graph_state_dispatch')
            raise ReachedBoundary('graph state dispatch')
        if pc == LOOKUP:
            obj, handle = [u.reg_read(r) for r in REGS[:2]]
            assert obj == REGISTRY and handle == self.r16(STREAM+0x2a)
            self.lookup_calls.append(hex(handle))
            self.ret(STREAM)
            return
        if pc == 0x1044b4:
            self.tracker_at_st5.append(self.snapshot())
        if pc in (0xff070, 0x10ea8c):
            listener, notice = [u.reg_read(r) for r in REGS[:2]]
            assert listener == {0xff070: METRICS, 0x10ea8c: ST_LISTENER}[pc]
            assert self.r16(notice) == 0x5354 and self.r32(notice+4) == 5
            self.st_consumers.append(hex(pc))
        if pc in (0x789f4, 0x7d4ec):
            args = [u.reg_read(r) for r in REGS]
            assert args == [0x55aa, 1, 0, 0]
            self.lower_stream_calls.append({'entry': hex(pc), 'args': [hex(v) for v in args],
                                            'controlled_return': 0, 'body_executed': False})
            self.ret(0)
            return
        if pc == 0x8f988:
            record = u.reg_read(UC_ARM_REG_R0)
            self.app_events.append({'event': self.r32(record), 'stream_id': hex(self.r16(record+4))})
            self.ret(0)
            return
        if pc in (0xfee84, 0xfdab0):
            obj, code, handle = [u.reg_read(r) for r in REGS[:3]]
            self.new_notifications.append({'namespace': '0x4c50' if pc == 0xfee84 else '0x4243',
                'code': code, 'handle_or_provider': hex(handle)})
        if pc == 0x1142ac:
            obj, action, engine, event = [u.reg_read(r) for r in REGS]
            self.actions.append({'object': 'lp_provider', 'action': action, 'event': event})
        if pc == 0x2456c and self.expected_assert:
            line = u.reg_read(UC_ARM_REG_R2)
            assert line == 0x13c
            self.boundaries.append('BT11_event8_assertion_line_0x13c')
            raise ReachedBoundary('firmware assertion')
        super().hook(u, pc, size, data)

    def callback(self, address):
        matches = [x for x in self.callback_queue if not x['delivered'] and x['callback'] == hex(address)]
        assert len(matches) == 1, matches
        record = matches[0]
        record['delivered'] = True
        self.uc.mem_write(CALLBACK_DATA, bytes.fromhex(record['bytes']))
        result = self.run(address, (CALLBACK_DATA,))
        record['completed'] = True
        return result

    def start_last_bt(self):
        assert self.run(0x10b024, (OUT+0x40,)) == 0
        self.after_lower = self.snapshot()
        assert self.after_lower['state'] == ('updt' if self.cancel_result else 'idle')
        for name, message, state in (('clock', 0x105, 6), ('clock', 0x109, 0),
                                     ('sync', 0x118, 46), ('sync', 0x11e, 46),
                                     ('bt_clock', 0x102, 9), ('bt_clock', 0x105, 11)):
            assert self.deliver(name, message)['state_after'] == state
        assert self.r8(BT+0x62) == 1 and self.r16(BT+0x60) == BT_HANDLE
        assert self.callback(0x10abfc) == 0
        assert len(self.command_requests) == 1 and not self.st_consumers

    def finish_bt(self):
        assert self.deliver('bt_clock', 0x109)['state_after'] == 0
        assert self.deliver('sync', 0x117)['state_after'] == 109
        assert self.deliver('stream', 0x126)['state_after'] == 40
        assert self.callback(0x10ed00) == 0
        assert self.app_events == [{'event': 5, 'stream_id': '0x55aa'}]
        assert len(self.lower_stream_calls) == 1 and self.lower_stream_calls[0]['entry'] == '0x789f4'
        assert self.st_consumers == ['0xff070', '0x10ea8c']
        assert 0xff0ac in self.visited and 0xff15a in self.visited
        assert 0xff0c0 not in self.visited and 0xff19c not in self.visited
        assert bytes(self.uc.mem_read(METRICS+0x24, 72)) == self.metrics_before
        assert self.r16(BT+0x60) == 0xffff and self.r8(BT+0x62) == 0
        assert self.tracker_at_st5 == [self.after_lower]
        assert [(n['namespace'], n['code']) for n in self.notifications] == [
            ('0x4354', 7), ('0x4354', 6), ('0x4243', 1), ('0x5354', 5)]
        assert [(n['namespace'], n['code']) for n in self.new_notifications] == [('0x4c50', 0), ('0x4243', 4)]
        assert self.snapshot() == self.after_lower
        assert self.scheduler_cancel_calls == 1
        assert all(m['delivered'] for m in self.messages)

    def receipt(self):
        return {**super().receipt(), 'lp_state': self.r8(LP+0x10),
            'lp_sessions': [[hex(self.r16(LP+0x44+4*i)), self.r8(LP+0x46+4*i)] for i in range(3)],
            'callback_queue': self.callback_queue, 'radio_command_boundary': self.command_requests,
            'additional_notifications': self.new_notifications, 'st_consumers': self.st_consumers,
            'app_receiver_boundary': self.app_events, 'stream_lookups': self.lookup_calls,
            'lower_stream_api_boundaries': self.lower_stream_calls,
            'tracker_at_st5_emission': self.tracker_at_st5,
            'metrics_cache_unchanged': bytes(self.uc.mem_read(METRICS+0x24, 72)) == self.metrics_before,
            'graph_state_boundary': self.graph_requests, 'terminal_boundaries': self.boundaries,
            'terminal_pc': hex(self.uc.reg_read(UC_ARM_REG_PC))}


def suite(blob):
    cases = []
    for label, cancel in (('cancel_success_last_bt_other_lp', 0), ('cancel_failure_last_bt_other_lp', ERROR)):
        m = CompletionReplay(blob, cancel_result=cancel)
        m.start_last_bt()
        # Explicit input: the real registered backend-completion function receives
        # status0 for controller1. The lower radio implementation is not emulated.
        m.run(0x10ac20, (1, 0xffff, 0))
        assert m.deliver('bt_clock', 0x107)['state_after'] == 16
        assert m.deliver('lp_provider', 0x102)['state_after'] == 3
        assert m.r16(LP+0x44) == 0xffff and m.r16(LP+0x48) == 0x33
        m.finish_bt()
        assert not m.graph_requests
        assert len(m.reports) == (2 if cancel else 0)
        if cancel:
            assert 'perform_stop' not in m.events and 'pi_initialize' not in m.events
        cases.append({'case': label, 'after_lower': m.after_lower, **m.receipt()})

    m = CompletionReplay(blob)
    m.start_last_bt()
    m.run(0x10ac20, (1, 0xffff, 1))
    m.expected_assert = True
    try:
        m.deliver('bt_clock', 0x108)
        raise AssertionError('Expected original assertion path')
    except ReachedBoundary as e:
        assert str(e) == 'firmware assertion'
    assert m.r8(BT+0x10) == 11 and not m.st_consumers
    assert not any(x['recipient'] == 'lp_provider' for x in m.messages)
    assert m.snapshot() == m.after_lower
    cases.append({'case': 'backend_nonzero_status_assertion_boundary', **m.receipt()})

    m = CompletionReplay(blob, other_lp_client=False)
    m.start_last_bt()
    m.run(0x10ac20, (1, 0xffff, 0))
    assert m.deliver('bt_clock', 0x107)['state_after'] == 16
    assert m.deliver('lp_provider', 0x102)['state_after'] == 3
    assert m.deliver('lp_provider', 0x104)['state_after'] == 5
    try:
        m.callback(0x10c360)
        raise AssertionError('Expected graph dispatch boundary')
    except ReachedBoundary as e:
        assert str(e) == 'graph state dispatch'
    assert m.r8(LP+0x10) == 5 and m.r8(BT+0x10) == 16
    assert m.r8(SYNC+0x10) == 46 and m.r8(STREAM+0x10) == 39
    assert m.r16(LP+0x44) == LP_HANDLE and m.r8(LP+0x46) == 1
    assert not m.st_consumers and not m.app_events
    assert m.snapshot() == m.after_lower
    cases.append({'case': 'last_lp_client_stops_before_generic_lrs_idle_dispatch', **m.receipt()})

    m = CompletionReplay(blob)
    m.start_last_bt()
    m.run(0x10ac20, (1, 0xffff, 0))
    assert m.deliver('bt_clock', 0x107)['state_after'] == 16
    before = len(m.messages)
    m.run(0xfee84, (LP+0x30, 0, LP_HANDLE+1))
    assert len(m.messages) == before and m.r8(BT+0x10) == 16
    assert not m.st_consumers
    cases.append({'case': 'wrong_lp_completion_handle_does_not_finish_bt', **m.receipt()})

    m = CompletionReplay(blob)
    m.w32(STREAM, 0x238090)  # installed HFP class, otherwise same selected stream ID
    before = m.snapshot()
    m.run(0x1044b4, (ST_PUBLISHER, 5, 0x55aa))
    assert m.callback(0x10ed00) == 0
    assert m.app_events == [{'event': 9, 'stream_id': '0x55aa'}]
    assert len(m.lower_stream_calls) == 1 and m.lower_stream_calls[0]['entry'] == '0x7d4ec'
    assert m.st_consumers == ['0xff070', '0x10ea8c']
    assert bytes(m.uc.mem_read(METRICS+0x24, 72)) == m.metrics_before
    assert m.snapshot() == before and m.tracker_at_st5 == [before] and not m.messages
    cases.append({'case': 'hfp_st5_selected_consumers_only', **m.receipt()})
    return {'result': 'PASS', 'rkof_sha256': SHA, 'case_count': len(cases),
            'baseline_scripts': spec['baseline_scripts'],
            'controlled_boundaries': [
                'Pinned tracker/subscriber baseline: synthetic compatible waiting states; successful allocation; recording queues; locks and deterministic history timestamps; companion-reader and PLL interfaces; scheduler cancellation result; LRS property graph lookup; diagnostic formatting skips.',
                'BT controller mapping bytes and provider pointers follow the source DATA and bootstrap. Completion status0 or1 is explicitly supplied to the registered callback; the radio request sink records internal operation0x15 without executing radio firmware.',
                'LP starts in state3 with explicit synthetic client records. Last-LP-client execution stops before generic lrsM property0xca dispatch; no graph idle success or subsequent LP completion is fabricated.',
                'Listener list links are seeded using source layouts and installed vtables. Original broker namespace subscription and dispatch run. Only selected sync, BT, metrics and audio-manager listeners are present.',
                'Stream registry lookup returns the selected stream. Metrics eligibility u16+0x3c=1 and app-forwarding readiness are explicit seeds. Metrics cache contains nonzero sentinels.',
                'Audio-manager ST5 calls lower A2DP0x789f4 or HFP0x7d4ec. Their bodies are not run; controlled return0 permits testing later app-event mapping. The real installed app-receiver address0x8f988 is also a recording boundary.',
                'Single-thread ordered simulation only. No radio execution, concurrent lifetime, complete graph lifecycle, lower stream-API effects, app-manager/link continuation, MTIC export, audible playback or hardware recovery claim.'
            ], 'cases': cases}


blob = a.rkof.read_bytes()
assert len(blob) == 2546848 and hashlib.sha256(blob).hexdigest() == SHA
result = suite(blob)
encoded = json.dumps(result, indent=2)+'\n'
if a.out:
    a.out.write_text(encoded)
else:
    print(encoded, end='')
print('PASS:', result['case_count'], 'BT completion / selected ST5 fixtures')
