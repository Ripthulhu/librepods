#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite single-thread replay of installed 9B47 event-source/workloop code.

Source, list, wake/mutex fast paths and one-pass scanning run original code.
No actual thread is launched. See FINDINGS.md for all controlled boundaries.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys
import unicorn

from unicorn.arm_const import *

SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
BASELINE_SHA = '28329feca1e19826b7e2205c60814984e647738b43af336462c75172e7c18c2d'
HERE = Path(__file__).resolve().parent
NOMINAL = 12288000
ACTIVE_CONFIG = (1000, 10, 10, 122, 921, 0)
PENDING_CONFIG = (1000, 15, 10, 122, 921, 0)


def four(s):
    return int.from_bytes(s.encode('ascii'), 'big')


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def load_baseline(path):
    if path is None:
        candidates = [p/'audio-lifecycle-20261211/pll/replay_scheduler.py'
                      for p in HERE.parents]
        path = next((p for p in candidates if p.is_file()), None)
    if path is None or not path.is_file():
        raise FileNotFoundError('Supply --baseline pointing to the published lifecycle PLL replay')
    require(hashlib.sha256(path.read_bytes()).hexdigest() == BASELINE_SHA,
            'Baseline scheduler replay identity')
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('workloop_scheduler_baseline', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def tracker_replay_type(base):
    class Replay(base.Replay):
        def __init__(self, firmware, state='updt', pending_dynamic=False):
            super().__init__(firmware)
            self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xf << 20)
            self.u.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
            self.state_object = base.TRACKER + 0x108
            self.calculator = base.TRACKER + 0x2b0
            self.w32(base.TRACKER + 0x1c, self.state_object)
            self.w32(self.state_object, 0x240e44)
            self.w32(self.state_object + 4, four('runn'))
            self.w32(self.state_object + 8, four(state))
            self.u.mem_write(self.state_object + 0x14, b'\x00\x0a')
            self.w32(self.state_object + 0x18, self.state_object + 0x20)
            self.w32(base.TRACKER + 0x7c, self.calculator)
            self.w32(self.calculator, 0x23ea68)
            self.w32(self.calculator + 0x10, base.TRACKER)
            self.w32(base.TRACKER + 0x21c, 0x2001126c)
            self.w32(base.TRACKER + 0xc, base.TRACKER + 0xc0)
            self.w32(base.TRACKER + 0x10, base.TRACKER + 0xa8)
            self.u.mem_write(base.TRACKER + 0xa8, struct.pack('<6I', *ACTIVE_CONFIG))
            self.u.mem_write(base.TRACKER + 0xc0, struct.pack('<6I', *PENDING_CONFIG))
            self.w8(base.TRACKER + 0x14, int(pending_dynamic))
            self.w64(base.TRACKER + 0x60, 110000)
            self.w32(base.TRACKER + 0x68, 275)
            self.w32(base.TRACKER + 0x6c, 125)
            self.u.mem_write(base.LRS + 0x50, bytes(self.u.mem_read(base.OUT, 0x40)))
            self.w8(base.LRS + 0x2c, 2)
            self.history_clock = 0
            self.local_steps = 0

        def hook(self, u, at, size, data):
            self.local_steps += 1
            self.visited.add(at)
            if at == 0x162034:
                require(u.reg_read(UC_ARM_REG_S0) == 0, 'Only ordinary baseline adjustment expected')
                self.calls.append({'operation': 'controlled_ordinary_pll_adjust', 's0_bits': 0})
                self.ret(0)
                return
            if at == 0x162430:
                self.w32(u.reg_read(UC_ARM_REG_R1), struct.unpack('<I', struct.pack('<f', NOMINAL))[0])
                self.calls.append({'operation': 'controlled_pll_get', 'frequency': NOMINAL})
                self.ret(0)
                return
            if at == 0x126428:
                self.history_clock += 1
                u.reg_write(UC_ARM_REG_R1, 0)
                self.ret(self.history_clock)
                return
            if at == 0x141810:
                self.calls.append({'operation': 'original_next_step', 'state': self.state(),
                                   'remaining': u.reg_read(UC_ARM_REG_R1)})
            if at == 0x13098c:
                self.calls.append({'operation': 'original_update_complete', 'state': self.state()})
            if at == 0x130b20:
                self.calls.append({'operation': 'original_apply_dynamic',
                                   'pending_flag': self.r8(base.TRACKER + 0x14)})
            if at == 0x12cee6:
                self.calls.append({'operation': 'installed_calculator_dynamic_noop'})
            if at in (0x141588, 0x141614):
                self.calls.append({'operation': 'original_stop_or_pause', 'entry': hex(at)})
            skips = {0x141904: 0x141916, 0x130eb2: 0x130e10}
            if at in skips:
                self.log_skips.append({'from': hex(at), 'resume': hex(skips[at])})
                u.reg_write(UC_ARM_REG_PC, skips[at] | 1)
                return
            super().hook(u, at, size, data)

        def state(self):
            return self.r32(self.state_object + 8).to_bytes(4, 'big').decode('ascii')

        def snapshot(self):
            return {'tracker_state': self.state(), 'lrs_state': self.r8(base.LRS + 0x2c),
                    'request_words': [self.r32(base.TRACKER + x) for x in range(0x60, 0x70, 4)],
                    'pending_dynamic': self.r8(base.TRACKER + 0x14),
                    'active_dynamic_words': list(struct.unpack('<6I', self.u.mem_read(base.TRACKER + 0xa8, 24)))}

    return Replay


WORKLOOP = 0x20182000  # Synthetic instance, not a claimed production owner.
C_LOOP = WORKLOOP + 4
THREAD = 0x20184000
NAME = 0x20184100
CURRENT_THREAD = 0x2000b270


def replay_type(base):
    class QueueReplay(tracker_replay_type(base)):
        def __init__(self, firmware, state='updt', pending_dynamic=False):
            super().__init__(firmware, state, pending_dynamic)
            self.event = base.TRACKER + 0x268
            self.second_event = base.TRACKER + 0x288
            self.w32(base.TRACKER + 0x40, self.event)
            self.w32(base.TRACKER + 0x3c, self.second_event)
            self.w32(CURRENT_THREAD, THREAD)
            self.u.mem_write(NAME, b'synthetic-workloop\x00')
            self.setup_rows = []
            for entry, obj in ((0x159308, WORKLOOP), (0x1593b4, self.event), (0x1593b4, self.second_event)):
                self.setup_rows.append(self.invoke(entry, obj))
            self.setup_rows.append(self.invoke(0x159198, WORKLOOP, NAME, 0, 0x1000, stack_words=(15, 0)))
            self.setup_rows.append(self.invoke(0x140fe8))
            self.setup_rows.append(self.invoke(0x141094, base.TRACKER, WORKLOOP))
            require(all(r['return'] == '0x0' for r in self.setup_rows[3:]), 'Original initialization and attach succeed')
            require(self.r32(WORKLOOP) == 0x241114 and self.r32(WORKLOOP + 0x24) == C_LOOP,
                    'Installed workloop wrapper and embedded C object')
            for event, callback in ((self.event, 0x141447), (self.second_event, 0x14144f)):
                require(self.r32(event) == 0x241144 and self.r8(event + 4) == 1 and
                        self.r8(event + 5) == 0 and self.r8(event + 6) == 15 and
                        self.r32(event + 8) == base.TRACKER and self.r32(event + 0xc) == callback and
                        self.r32(event + 0x10) == C_LOOP and self.r32(event + 0x14) == 0,
                        'Original constructor/init/add install expected callback and owner')
            require(self.list_nodes() == [self.event + 4, self.second_event + 4], 'Both sources attached once')
            self.w64(base.TRACKER + 0x60, 110000)
            self.w32(base.TRACKER + 0x68, 275)
            self.w32(base.TRACKER + 0x6c, 125)

        def hook(self, u, at, size, data):
            r0, r1, r2, r3 = [u.reg_read(r) for r in
                              (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
            if at == 0x1bc438:
                require(r0 == NAME and r1 == 0x1bdc8d and r2 == C_LOOP and r3 == 0,
                        'Controlled thread creator receives original entry/context')
                self.calls.append({'operation': 'controlled_thread_create', 'entry': hex(r1),
                                   'context': hex(r2), 'returned_handle': hex(THREAD)})
                self.local_steps += 1
                self.ret(THREAD)
                return
            if at in (0x1bbc90, 0x1d9ba4, 0x1d9a60, 0x1bdca4, 0x1bd068):
                raise AssertionError(f'Excluded RTK scheduling/contended path {at:#x}')
            if at == base.FAKE_SIGNAL:
                raise AssertionError('Old synthetic workloop signalling must never execute')
            if at == 0x1bbb90:
                require(r0 == C_LOOP + 0xc and self.r32(r0) in (0, 1), 'Wake uses no-waiter fast path')
                self.calls.append({'operation': 'original_wake', 'word_before': self.r32(r0)})
            if at == 0x1bbcf0:
                require(r0 == C_LOOP + 0xc and self.r32(r0) == 1, 'Scan starts after real pending wake')
                self.calls.append({'operation': 'original_consume_wake', 'word_before': 1})
            if at in (0x1bcaf8, 0x1bca20):
                require(r0 == C_LOOP + 4, 'RTK mutex belongs to synthetic workloop')
                self.calls.append({'operation': 'original_mutex_fast_path', 'entry': hex(at),
                                   'word_before': hex(self.r32(r0))})
            if at in (0x159330, 0x159338, 0x159340, 0x159384):
                self.calls.append({'operation': 'original_event_api', 'entry': hex(at), 'object': hex(r0)})
            if at in (0x14101c, 0x141032):
                self.calls.append({'operation': 'original_tracker_source_gate', 'entry': hex(at)})
            if at == 0x141446:
                require(r0 == base.TRACKER and self.r8(self.event + 5) == 0,
                        'Scanner consumes pending before original tracker callback')
                self.calls.append({'operation': 'original_workloop_callback', 'state': self.state(),
                                   'pending_at_entry': self.r8(self.event + 5),
                                   'payload': bytes(u.mem_read(base.TRACKER + 0x48, 24)).hex()})
            if at == 0x14144e:
                raise AssertionError('Second source is not signalled in this bounded suite')
            super().hook(u, at, size, data)

        def list_nodes(self):
            result = []
            node = self.r32(C_LOOP + 0x18)
            while node:
                require(node not in result and len(result) < 3, 'Finite acyclic event list')
                result.append(node)
                node = self.r32(node + 0x14)
            return result

        def snapshot(self):
            result = super().snapshot()
            result.update({'payload': bytes(self.u.mem_read(base.TRACKER + 0x48, 24)).hex(),
                           'tracker_workloop': hex(self.r32(base.TRACKER + 0x70)),
                           'sources': [{'object': hex(e), 'enabled': self.r8(e + 4), 'pending': self.r8(e + 5),
                                        'owner': hex(self.r32(e + 0x10))} for e in (self.event, self.second_event)],
                           'workloop': {'wake_word': self.r32(C_LOOP + 0xc), 'mutex_depth': self.r32(C_LOOP + 8),
                                        'scanning': self.r8(C_LOOP + 0x12), 'list': [hex(n) for n in self.list_nodes()]}})
            return result

        def invoke(self, entry, r0=None, r1=0, r2=0, r3=0, stack_words=()):
            before = self.snapshot()
            self.calls, self.visited, self.log_skips = [], set(), []
            self.steps = self.local_steps = 0
            self.u.reg_write(UC_ARM_REG_SP, base.SP)
            self.u.mem_write(base.SP, bytes(32))
            for index, value in enumerate(stack_words):
                self.w32(base.SP + index * 4, value)
            for reg, value in [(UC_ARM_REG_R0, base.TRACKER if r0 is None else r0),
                               (UC_ARM_REG_R1, r1), (UC_ARM_REG_R2, r2), (UC_ARM_REG_R3, r3),
                               (UC_ARM_REG_LR, base.STOP | 1)]:
                self.u.reg_write(reg, value)
            self.u.emu_start(entry | 1, base.STOP + 2, count=200000)
            require(self.u.reg_read(UC_ARM_REG_PC) == base.STOP, 'Replay returned normally')
            return {'entry': hex(entry), 'return': hex(self.u.reg_read(UC_ARM_REG_R0)),
                    'before': before, 'after': self.snapshot(), 'calls': list(self.calls),
                    'scheduler_submission_visited': bool({0x141154, 0x163040} & self.visited),
                    'logging_skips': list(self.log_skips), 'instructions': self.local_steps}

        def scan(self):
            require(self.r32(C_LOOP + 0xc) == 1, 'Present pending wake to original scanner')
            row = self.invoke(0x159290, WORKLOOP, 1)
            require(row['return'] == '0x0' and row['after']['workloop']['wake_word'] == 0 and
                    row['after']['workloop']['mutex_depth'] == 0 and row['after']['workloop']['scanning'] == 0,
                    'One-pass wrapper consumes wake and releases lock')
            require(len(ops(row, 'original_consume_wake')) == 1, 'One pending wake consumed')
            require(not row['scheduler_submission_visited'], 'No tracker or LRS rearm')
            return row

    return QueueReplay


def ops(row, name):
    return [v for v in row['calls'] if v['operation'] == name]


def check_rejected(row, state):
    require(row['after']['tracker_state'] == state and row['after']['request_words'] == [10000, 0, 0, 0],
            'Rejected callback preserves state and advances schedule bookkeeping')
    require(len(ops(row, 'original_workloop_callback')) == 1 and
            [v['error'] for v in ops(row, 'error_report')] == ['0xe00002c9'], 'One callback reports state error')
    require(not ops(row, 'original_update_complete') and not ops(row, 'controlled_pll_get'),
            'Rejected callback neither completes nor reads PLL')
    require(row['after']['sources'][0]['pending'] == 0, 'Zero-returning callback stays consumed')
    require(not row['scheduler_submission_visited'] and not ops(row, 'register_write') and
            not ops(row, 'register_masked_write'), 'Callback does not rearm trigger')


def suite(base, firmware):
    Replay = replay_type(base)
    rows = []
    replay = Replay(firmware, state='runn')
    rows.append({'case': 'original_constructors_init_and_tracker_attach',
                 'setup': replay.setup_rows, 'after': replay.snapshot()})

    def zero_requests(replay):
        for offset in range(0x60, 0x70, 4):
            replay.w32(base.TRACKER + offset, 0)

    replay = Replay(firmware, state='runn')
    zero_requests(replay)
    signals = []
    for words in ((11, 12, 13, 14, 15, 16), (21, 22, 23, 24, 25, 26)):
        payload = struct.pack('<6I', *words)
        replay.u.mem_write(base.OUT, payload)
        row = replay.invoke(0x1413d4, base.TRACKER, base.OUT)
        require(row['return'] == '0x0' and row['after']['sources'][0]['pending'] == 1 and
                row['after']['payload'] == payload.hex(), 'Each original signal stores supplied payload')
        require(len(ops(row, 'original_wake')) == 1, 'Each enabled attached signal reaches wake')
        signals.append(row)
    scan = replay.scan()
    check_rejected(scan, 'runn')
    require(ops(scan, 'original_workloop_callback')[0]['payload'] == payload.hex(), 'Coalesced callback sees last payload')
    rows.append({'case': 'two_tracker_signals_coalesce_with_last_stored_payload', 'signals': signals, 'scan': scan})

    replay = Replay(firmware, state='runn')
    disabled = replay.invoke(0x159338, replay.event)
    payload = struct.pack('<6I', 31, 32, 33, 34, 35, 36)
    replay.u.mem_write(base.OUT, payload)
    signal = replay.invoke(0x1413d4, base.TRACKER, base.OUT)
    require(signal['return'] == '0xe00002d8' and signal['after']['sources'][0]['pending'] == 0 and
            signal['after']['workloop']['wake_word'] == 0 and not ops(signal, 'original_wake'),
            'Disabled source rejects before pending/wake mutation')
    require(signal['after']['payload'] == payload.hex(), 'Payload store precedes disabled-source rejection')
    rows.append({'case': 'disabled_signal_rejected_after_tracker_payload_store', 'disable': disabled, 'signal': signal})

    replay = Replay(firmware, state='runn')
    zero_requests(replay)
    signal = replay.invoke(0x159340, replay.event)
    disabled = replay.invoke(0x159338, replay.event)
    suppressed = replay.scan()
    require(not ops(suppressed, 'original_workloop_callback') and suppressed['after']['sources'][0]['pending'] == 1 and
            suppressed['after']['request_words'] == [0, 0, 0, 0], 'Disabled scan retains pending without callback')
    enabled = replay.invoke(0x159330, replay.event)
    require(len(ops(enabled, 'original_wake')) == 1 and enabled['after']['sources'][0]['pending'] == 1,
            'Re-enable wakes retained pending source')
    delivered = replay.scan()
    check_rejected(delivered, 'runn')
    rows.append({'case': 'disable_suppresses_pending_until_reenable', 'signal': signal, 'disable': disabled,
                 'suppressed_scan': suppressed, 'enable': enabled, 'delivered_scan': delivered})

    replay = Replay(firmware, state='runn')
    zero_requests(replay)
    signal = replay.invoke(0x159340, replay.event)
    cleared = replay.invoke(0x159384, replay.event)
    scan = replay.scan()
    require(not ops(scan, 'original_workloop_callback') and scan['after']['sources'][0]['pending'] == 0 and
            scan['after']['sources'][0]['enabled'] == 1, 'Explicit clear consumes pending without disable')
    rows.append({'case': 'explicit_clear_suppresses_pending_callback', 'signal': signal, 'clear': cleared, 'scan': scan})

    replay = Replay(firmware, state='runn')
    zero_requests(replay)
    signal = replay.invoke(0x159340, replay.event)
    detached = replay.invoke(0x141130)
    require(detached['return'] == '0x0' and detached['after']['tracker_workloop'] == '0x0' and
            detached['after']['workloop']['list'] == [] and
            all(s['owner'] == '0x0' and s['enabled'] == 1 for s in detached['after']['sources']) and
            detached['after']['sources'][0]['pending'] == 1, 'Detach unlinks both sources and preserves pending')
    skipped = replay.scan()
    require(not ops(skipped, 'original_workloop_callback'), 'Detached source absent from scan')
    attached = replay.invoke(0x141094, base.TRACKER, WORKLOOP)
    require(attached['return'] == '0x0' and len(ops(attached, 'original_wake')) == 1, 'Re-add wakes retained pending')
    scan = replay.scan()
    check_rejected(scan, 'runn')
    rows.append({'case': 'tracker_detach_retains_pending_readd_delivers', 'signal': signal, 'detach': detached,
                 'detached_scan': skipped, 'reattach': attached, 'scan': scan})

    for operation, entry, expected in [('cancel_stop', 0x1302f8, 'idle'), ('cancel_pause', 0x130324, 'paus')]:
        replay = Replay(firmware, pending_dynamic=True)
        interrupt = replay.invoke(0x164a14, base.LRS)
        require(interrupt['after']['sources'][0]['pending'] == 1 and interrupt['after']['workloop']['wake_word'] == 1 and
                len(ops(interrupt, 'completion_callback')) == 1 and len(ops(interrupt, 'original_wake')) == 1,
                'Actual interrupt invokes tracker and original source signal')
        cancelled = replay.invoke(entry)
        require(cancelled['return'] == '0x0' and cancelled['after']['tracker_state'] == expected and
                cancelled['after']['request_words'] == [0, 0, 0, 0] and cancelled['after']['sources'][0]['pending'] == 1,
                'Successful cancellation changes state/bookkeeping without clearing pending')
        scan = replay.scan()
        if operation == 'cancel_stop':
            require(all(s['enabled'] == 0 for s in cancelled['after']['sources']) and
                    len([v for v in ops(cancelled, 'original_event_api') if v['entry'] == '0x159338']) == 2,
                    'Actual stop disables both sources')
            require(not ops(scan, 'original_workloop_callback') and scan['after']['sources'][0]['pending'] == 1 and
                    scan['after']['tracker_state'] == 'idle' and scan['after']['request_words'] == [0, 0, 0, 0] and
                    not ops(scan, 'error_report'), 'Stop-before-scan suppresses but does not drain pending completion')
        else:
            require(all(s['enabled'] == 1 for s in cancelled['after']['sources']) and not ops(cancelled, 'original_event_api'),
                    'Actual pause leaves sources enabled')
            check_rejected(scan, 'paus')
        require(scan['after']['pending_dynamic'] == 1 and scan['after']['active_dynamic_words'] == list(ACTIVE_CONFIG),
                'Suppressed/rejected completion does not apply pending configuration')
        rows.append({'case': 'interrupt_then_' + operation + '_then_original_scan',
                     'interrupt': interrupt, 'cancel': cancelled, 'scan': scan})

    for operation, entry, failure in [('cancel_stop', 0x1302f8, 'irq_disable'), ('cancel_pause', 0x130324, 'trigger_clear')]:
        replay = Replay(firmware, pending_dynamic=True)
        if failure == 'irq_disable':
            replay.irq_disable_status = base.ERROR
        else:
            replay.write_failure = ('register_write', 4, 4)
        cancelled = replay.invoke(entry)
        require(cancelled['return'] == hex(base.ERROR) and cancelled['after']['tracker_state'] == 'updt' and
                cancelled['after']['request_words'] == [0, 0, 0, 0] and
                all(s['enabled'] == 1 and s['pending'] == 0 for s in cancelled['after']['sources']),
                'Failed cancellation leaves sources enabled and tracker updating after bookkeeping clear')
        replay.irq_disable_status, replay.write_failure = 0, None
        interrupt = replay.invoke(0x164a14, base.LRS)
        require(interrupt['after']['sources'][0]['pending'] == 1 and len(ops(interrupt, 'original_wake')) == 1,
                'Subsequently presented original interrupt signals real source')
        scan = replay.scan()
        require(scan['after']['tracker_state'] == 'runn' and scan['after']['sources'][0]['pending'] == 0 and
                len(ops(scan, 'original_workloop_callback')) == 1 and len(ops(scan, 'original_update_complete')) == 1 and
                not ops(scan, 'error_report') and len(ops(scan, 'controlled_pll_get')) == 1 and
                scan['after']['request_words'] == [10000, 0, 0, 0],
                'Original completion consumes source and returns to running under nominal PLL readback')
        require(scan['after']['pending_dynamic'] == 0 and scan['after']['active_dynamic_words'] == list(PENDING_CONFIG) and
                len(ops(scan, 'installed_calculator_dynamic_noop')) == 1, 'Completion applies pending dynamic record')
        rows.append({'case': operation + '_failure_then_presented_interrupt_then_original_scan',
                     'injected_failure': failure, 'cancel': cancelled, 'interrupt': interrupt, 'scan': scan})

    return {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE, 'baseline_sha256': BASELINE_SHA,
            'unicorn_version': unicorn.__version__, 'fixtures': len(rows), 'cases': rows,
            'limits': ['Ordered single-thread replay, not an observed interrupt/workloop race.',
                       'Synthetic initialized owner and returned thread handle; no thread launched.',
                       'Original wake/mutex fast paths only: no blocked waiters, contention or scheduling.',
                       'Baseline hardware, clocks and tracker guard locks remain controlled.',
                       'Source callbacks, enable/disable, pending/list operations and scanner are not stubbed.',
                       'Second source attached/enabled/disabled/removed but never signalled; stats pointers null.',
                       'Global error reporter and optional tracker completion callbacks remain null.',
                       'Production ordering, SMP visibility, in-flight callback cancellation and audible recovery unproved.']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned private image')
    result = suite(load_baseline(args.baseline), firmware)
    encoded = json.dumps(result, indent=2) + '\n'
    if args.out:
        args.out.write_text(encoded)
    print(json.dumps({k: v for k, v in result.items() if k != 'cases'}, indent=2))


if __name__ == '__main__':
    main()
