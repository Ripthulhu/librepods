#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ordered original-instruction replay of 9B47 completion after cancellation.

This is not a concurrent scheduler or evidence that these orderings occur on a
device. An original interrupt handler signals a controlled event queue; selected
tracker methods run before the queued workloop callback is explicitly delivered.
See FINDINGS.md for the synthetic objects, controlled hardware and callback limits.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys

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
    spec = importlib.util.spec_from_file_location('late_event_scheduler_baseline', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay_type(base):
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
            self.held_events = 0
            self.local_steps = 0

        def hook(self, u, at, size, data):
            self.local_steps += 1
            self.visited.add(at)
            if at in (0x14101c, 0x141032):
                self.calls.append({'operation': 'controlled_reader_reference', 'entry': hex(at)})
                self.ret(0)
                return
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
            if at == base.FAKE_SIGNAL:
                self.held_events += 1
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
                    'active_dynamic_words': list(struct.unpack('<6I', self.u.mem_read(base.TRACKER + 0xa8, 24))),
                    'held_events': self.held_events}

        def invoke(self, entry, object_address=None, deliver_held=False):
            before = self.snapshot()
            if deliver_held:
                require(self.held_events == 1, 'Exactly one held signal must precede delivery')
                self.held_events -= 1
            self.calls, self.visited, self.log_skips = [], set(), []
            self.steps = self.local_steps = 0
            self.u.reg_write(UC_ARM_REG_SP, base.SP)
            for reg, value in [(UC_ARM_REG_R0, base.TRACKER if object_address is None else object_address),
                               (UC_ARM_REG_R1, 0), (UC_ARM_REG_R2, 0), (UC_ARM_REG_R3, base.OUT),
                               (UC_ARM_REG_LR, base.STOP | 1)]:
                self.u.reg_write(reg, value)
            self.u.emu_start(entry | 1, base.STOP + 2, count=200000)
            require(self.u.reg_read(UC_ARM_REG_PC) == base.STOP, 'Replay returned normally')
            return {'entry': hex(entry), 'return': hex(self.u.reg_read(UC_ARM_REG_R0)),
                    'before': before, 'after': self.snapshot(), 'calls': list(self.calls),
                    'scheduler_submission_visited': bool({0x141154, 0x163040} & self.visited),
                    'logging_skips': list(self.log_skips), 'instructions': self.local_steps}

    return Replay


def operations(row, name):
    return [c for c in row['calls'] if c['operation'] == name]


def check_no_rearm(row):
    require(not row['scheduler_submission_visited'], 'No tracker or LRS submission visited')
    require(not operations(row, 'register_write') and not operations(row, 'register_masked_write'),
            'Workloop delivered no trigger-register writes')


def check_rejected_event(row, state):
    require(row['return'] == '0x0' and row['after']['tracker_state'] == state, 'Rejected callback preserves state')
    require(row['after']['request_words'] == [10000, 0, 0, 0], 'Time advances before state rejection')
    errors = operations(row, 'error_report')
    require(len(errors) == 1 and errors[0]['error'] == '0xe00002c9', 'State error is reported')
    require(not operations(row, 'original_update_complete'), 'Rejected state does not complete an update')
    require(not operations(row, 'controlled_pll_get'), 'Rejected state does not read PLL')
    require(row['after']['pending_dynamic'] == row['before']['pending_dynamic'] and
            row['after']['active_dynamic_words'] == row['before']['active_dynamic_words'],
            'Rejected callback neither applies nor clears pending configuration')
    check_no_rearm(row)


def suite(base, firmware):
    Replay = replay_type(base)
    rows = []
    for operation, entry, expected in [('cancel_stop', 0x1302f8, 'idle'), ('cancel_pause', 0x130324, 'paus')]:
        replay = Replay(firmware, pending_dynamic=True)
        interrupt = replay.invoke(0x164a14, base.LRS)
        require(interrupt['after']['lrs_state'] == 3 and interrupt['after']['held_events'] == 1,
                'Original interrupt signals the held event')
        require(len(operations(interrupt, 'completion_callback')) == 1, 'Original tracker callback was invoked')
        require(interrupt['after']['tracker_state'] == 'updt' and
                not operations(interrupt, 'original_update_complete'), 'Signal is held before workloop execution')
        cancelled = replay.invoke(entry)
        require(cancelled['return'] == '0x0' and cancelled['after']['tracker_state'] == expected,
                'Successful public cancellation commits its state')
        require(cancelled['after']['request_words'] == [0, 0, 0, 0], 'Cancellation zeroes request bookkeeping')
        require(cancelled['after']['pending_dynamic'] == 1, 'Successful cancellation retains pending config in this path')
        delivered = replay.invoke(0x141446, deliver_held=True)
        check_rejected_event(delivered, expected)
        require(delivered['after']['held_events'] == 0, 'One held event consumed')
        rows.append({'case': 'interrupt_then_' + operation + '_then_held_workloop',
                     'interrupt': interrupt, 'cancel': cancelled, 'event': delivered})

    expected_states = {'idle': 'idle', 'paus': 'paus', 'runn': 'runn',
                       'updt': 'runn', 'paup': 'paus', 'stup': 'idle'}
    for state, expected in expected_states.items():
        replay = Replay(firmware, state=state)
        replay.w8(base.LRS + 0x2c, 3)
        for offset in range(0x60, 0x70, 4):
            replay.w32(base.TRACKER + offset, 0)
        event = replay.invoke(0x141446)
        if state in ('idle', 'paus', 'runn'):
            check_rejected_event(event, state)
        else:
            require(event['return'] == '0x0' and event['after']['tracker_state'] == expected,
                    'Accepted zero request takes original completion transition')
            require(event['after']['request_words'] == [10000, 0, 0, 0], 'Completion leaves advanced time')
            require(len(operations(event, 'original_update_complete')) == 1, 'Actual completion executes')
            require(len(operations(event, 'controlled_pll_get')) == 1, 'Nominal readback supplied')
            require(not operations(event, 'error_report'), 'Nominal accepted completion has no error')
            check_no_rearm(event)
        rows.append({'case': 'direct_zero_word_callback_in_' + state, 'event': event})

    for operation, entry, failure in [('cancel_stop', 0x1302f8, 'irq_disable'),
                                      ('cancel_pause', 0x130324, 'trigger_clear')]:
        replay = Replay(firmware, pending_dynamic=True)
        if failure == 'irq_disable':
            replay.irq_disable_status = base.ERROR
        else:
            replay.write_failure = ('register_write', 4, 4)
        cancelled = replay.invoke(entry)
        require(cancelled['return'] == hex(base.ERROR), 'Public cancellation returns hardware error')
        require(cancelled['after']['tracker_state'] == 'updt' and cancelled['after']['lrs_state'] == 2,
                'Failed cancellation leaves updating state and active scheduler marker')
        require(cancelled['after']['request_words'] == [0, 0, 0, 0], 'Failure occurs after bookkeeping clear')
        require(cancelled['after']['pending_dynamic'] == 1, 'Failed cancellation retains pending configuration')
        require(not operations(cancelled, 'original_stop_or_pause'), 'Failure skips requested stop/pause')
        replay.irq_disable_status, replay.write_failure = 0, None
        interrupt = replay.invoke(0x164a14, base.LRS)
        require(interrupt['after']['lrs_state'] == 3 and interrupt['after']['held_events'] == 1,
                'Subsequently presented original interrupt succeeds and signals')
        event = replay.invoke(0x141446, deliver_held=True)
        require(event['return'] == '0x0' and event['after']['tracker_state'] == 'runn',
                'Failed cancellation did not commit stop/pause; zero completion returns to running')
        require(event['after']['request_words'] == [10000, 0, 0, 0], 'Cleared request completes without rearm')
        require(event['after']['pending_dynamic'] == 0 and
                event['after']['active_dynamic_words'] == list(PENDING_CONFIG),
                'Original dynamic apply clears flag and copies full pending record')
        require(len(operations(event, 'installed_calculator_dynamic_noop')) == 1,
                'Installed calculator configuration callback executes')
        require(len(operations(event, 'original_update_complete')) == 1 and
                len(operations(event, 'controlled_pll_get')) == 1,
                'Original completion follows nominal frequency readback')
        require(not operations(event, 'error_report'), 'Accepted completion under nominal readback has no error')
        check_no_rearm(event)
        rows.append({'case': operation + '_failure_then_presented_interrupt_then_workloop',
                     'injected_failure': failure, 'cancel': cancelled, 'interrupt': interrupt, 'event': event})
    return {'source_sha256': SHA, 'source_bytes': SIZE, 'baseline_sha256': BASELINE_SHA,
            'scope': 'Ordered original-instruction fixtures; controlled signal queue and hardware replies; not a race simulation.',
            'controls': {'pll_readback': NOMINAL, 'ordinary_pll_setter_result': 0,
                         'error_reporter_callback': 'null', 'tracker_completion_hooks': 'null',
                         'dynamic_config_cases': 'Original flag, installed callback and copy are executed in the two failure sequences.'},
            'all_passed': True, 'case_count': len(rows), 'cases': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned RKOF image')
    result = suite(load_baseline(args.baseline), firmware)
    encoded = json.dumps(result, indent=2) + '\n'
    if args.out:
        args.out.write_text(encoded)
    else:
        print(encoded, end='')
    print(json.dumps({'result': 'PASS', 'cases': result['case_count']}))


if __name__ == '__main__':
    main()
