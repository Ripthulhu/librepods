#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded 9B47 retained-completion/new-update ordering experiments.

Original local lifecycle, begin-update, cap/step, LRS submission, interrupt and
workloop instructions execute. Correction/time inputs and a PLL preparation
reply are controlled. No claim is made that the interleaving occurs on hardware.
The two-source control stops before the periodic calculator body executes.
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

HERE = Path(__file__).resolve().parent
SIZE = 2546848
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
RESTART_PATH = 'audio-start-targets-20261212/tracker-restart/replay_tracker_restart.py'
RESTART_SHA = '3e67086cfc83296f5a17bf828d89e59b8542cf265d1d3ee99a7a5a77d2b5c8e4'
NOMINAL = 12288000
CALCULATION_BOUNDARY = 0x1419fc
CONTROLLED_ENTRIES = {
    0x162034, 0x162430, 0x1622e4, 0x126428, 0x12643c, 0x1bc438,
    0x1ccd72, 0x16834c, 0x15b428, 0x15b478, 0x168398,
    0x1bd1a4, 0x1bd1cc, 0x163400, 0x1cd786, 0x166148,
    0x1cadcc, 0x1cf3b8, 0x1644b8,
    0x12ce10, 0x12ce70, 0x130e7c, 0x141904, 0x130eb2,
    0x164a82, 0x164c2e, 0x164d16, 0x162974, 0x141388,
    0x1412ec, CALCULATION_BOUNDARY,
}


def require(value, label):
    if not value:
        raise AssertionError(label)


def load_restart(path=None):
    if path is None:
        path = next((p/RESTART_PATH for p in HERE.parents if (p/RESTART_PATH).is_file()), None)
    if path is None:
        raise FileNotFoundError('Supply --restart-baseline')
    require(hashlib.sha256(path.read_bytes()).hexdigest() == RESTART_SHA, 'Restart baseline identity')
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('ordering_restart_baseline', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def ops(row, name):
    return [call for call in row['calls'] if call['operation'] == name]


def replay_type(restart, queue, base):
    class Replay(restart.replay_type(queue, base)):
        def __init__(self, firmware):
            self.coverage = {}
            self.pll_frequency = NOMINAL
            self.stop_at_calculation = False
            super().__init__(firmware)

        def hook(self, u, at, size, data):
            self.coverage[at] = size
            if at == CALCULATION_BOUNDARY and self.stop_at_calculation:
                self.calls.append({'operation': 'periodic_calculation_boundary', 'state': self.state()})
                u.emu_stop()
                return
            if at == 0x14144e:
                # The earlier fixture deliberately excluded this source. Run
                # its original wrapper here; do not invoke its old assertion.
                self.all_visited.add(at)
                self.visited.add(at)
                self.local_steps += 1
                self.calls.append({'operation': 'original_second_workloop_callback', 'state': self.state(),
                                   'first_source_pending': self.r8(self.event + 5),
                                   'second_source_pending': self.r8(self.second_event + 5)})
                return
            if at == 0x162430:
                self.w32(u.reg_read(UC_ARM_REG_R1), struct.unpack('<I', struct.pack('<f', self.pll_frequency))[0])
                self.calls.append({'operation': 'controlled_pll_get', 'frequency': self.pll_frequency})
                self.ret(0)
                return
            if at == 0x1622e4:
                # Opaque controlled preparation output, not an actual encoding
                # of the requested correction or a physical register update.
                self.w32(u.reg_read(UC_ARM_REG_R1), 0x4246e020)
                self.w32(u.reg_read(UC_ARM_REG_R2), 0x00800000)
                self.calls.append({'operation': 'controlled_pll_prepare',
                                   'requested_offset': struct.unpack('<f', struct.pack('<I', u.reg_read(UC_ARM_REG_S0)))[0],
                                   'prepared_address': '0x4246e020', 'prepared_word': '0x800000'})
                self.ret(0)
                return
            if at == 0x1412ec:
                # Submission failure has already been saved in r6. This block
                # only formats the error; retain its actual return branch.
                self.log_skips.append({'from': hex(at), 'resume': '0x1412b0'})
                u.reg_write(UC_ARM_REG_PC, 0x1412b1)
                return
            watch = {0x130850: 'original_begin_update', 0x141154: 'original_prepare_trigger',
                     0x163040: 'original_submit_trigger', 0x1417b0: 'original_periodic_update',
                     0x141988: 'original_update_wrapper'}
            if at in watch:
                self.calls.append({'operation': watch[at], 'state': self.state(),
                                   'lrs_state': self.r8(base.LRS + 0x2c)})
            super().hook(u, at, size, data)

        def snapshot(self):
            row = super().snapshot()
            row['lrs_stored_trigger'] = bytes(self.u.mem_read(base.LRS + 0x50, 0x40)).hex()
            row['controlled_pll_frequency'] = self.pll_frequency
            return row

        def scan(self):
            require(self.r32(queue.C_LOOP + 0xc) == 1, 'Real pending wake before scan')
            row = self.invoke(0x159290, queue.WORKLOOP, 1)
            require(row['return'] == '0x0' and row['after']['workloop']['wake_word'] == 0 and
                    row['after']['workloop']['mutex_depth'] == 0 and
                    row['after']['workloop']['scanning'] == 0, 'One-pass scanner returns and releases owner')
            require(len(ops(row, 'original_consume_wake')) == 1, 'One real wake consumed')
            return row

        def scan_until_calculation(self):
            before = self.snapshot()
            self.calls, self.visited, self.log_skips = [], set(), []
            self.steps = self.local_steps = 0
            self.u.reg_write(UC_ARM_REG_SP, base.SP)
            self.u.mem_write(base.SP, bytes(32))
            for reg, value in ((UC_ARM_REG_R0, queue.WORKLOOP), (UC_ARM_REG_R1, 1),
                               (UC_ARM_REG_R2, 0), (UC_ARM_REG_R3, 0), (UC_ARM_REG_LR, base.STOP | 1)):
                self.u.reg_write(reg, value)
            self.stop_at_calculation = True
            self.u.emu_start(0x159291, base.STOP + 2, count=200000)
            require(self.u.reg_read(UC_ARM_REG_PC) == CALCULATION_BOUNDARY,
                    'Deliberate stop at actual periodic calculation entry')
            return {'entry': '0x159290', 'terminal_pc': hex(CALCULATION_BOUNDARY),
                    'return': None, 'before': before, 'after': self.snapshot(),
                    'calls': list(self.calls), 'logging_skips': list(self.log_skips),
                    'scope': 'Stopped inside second callback; scan and calculator not completed'}

        def prepare_retained(self, pause=False):
            irq = self.invoke(0x164a14, base.LRS)
            require(irq['after']['sources'][0]['pending'] == 1, 'Old real interrupt signals first source')
            if pause:
                ended = self.invoke(0x130324)
                resumed = self.invoke(0x130350)
                require(ended['after']['tracker_state'] == 'paus' and self.state() == 'runn', 'Pause then resume')
                lifecycle = {'pause': ended, 'resume': resumed}
            else:
                ended = self.invoke(0x1302f8)
                require(ended['after']['tracker_state'] == 'idle', 'Successful local cancel-stop')
                lifecycle = {'stop': ended, 'restart': self.configure_and_start()}
            require(self.r8(self.event + 5) == 1 and self.state() == 'runn', 'Retained completion survives lifecycle')
            return {'old_interrupt': irq, 'lifecycle': lifecycle}

        def begin_and_submit(self, correction):
            begin = self.invoke(0x130850)
            require(begin['return'] == '0x0' and self.state() == 'updt', 'Original ustr transition accepts running tracker')
            self.w64(base.OUT + 0x200, 200000)
            step = self.invoke(0x141810, base.TRACKER, correction & 0xffffffff, base.OUT + 0x200)
            require(step['return'] == '0x0' and step['after']['lrs_state'] == 2,
                    'New selected request reaches actual successful LRS arm')
            require(len(ops(step, 'original_submit_trigger')) == 1 and len(ops(step, 'irq_enable')) == 1,
                    'Original submission and controlled IRQ enable executed')
            return {'correction_input': correction, 'scheduled_input': 200000, 'begin': begin, 'step': step}

        def fresh_interrupt(self, correction):
            # Explicit, independent hardware/readback inputs. Preparation above
            # is opaque, so these are not inferred physical PLL consequences.
            applied = min(abs(correction), 122) * (1 if correction > 0 else -1)
            self.pll_frequency = NOMINAL + applied
            self.clock_now, self.converted_irq_time = 200000, 200123
            self.registers[0x18], self.registers[0x1c] = 999, 1111
            row = self.invoke(0x164a14, base.LRS)
            require(row['after']['lrs_state'] == 3 and row['after']['sources'][0]['pending'] == 1,
                    'Fresh interrupt completes current LRS request and signals source')
            return row

    return Replay


def suite(restart, queue, base, firmware):
    Replay = replay_type(restart, queue, base)
    rows, coverage = [], {}

    for correction, pause in ((275, False), (100, False), (-275, False), (275, True)):
        r = Replay(firmware)
        setup = r.prepare_retained(pause)
        old_payload = r.snapshot()['payload']
        new = r.begin_and_submit(correction)
        armed = r.snapshot()['lrs_stored_trigger']
        stale = r.scan()
        require(stale['after']['tracker_state'] == 'runn' and stale['after']['lrs_state'] == 2,
                'Old completion returns software tracker to running while new LRS arm remains active')
        require(stale['after']['sources'][0]['pending'] == 0 and stale['after']['payload'] == old_payload,
                'Consumed old event carries the retained payload')
        require(stale['after']['lrs_stored_trigger'] == armed, 'Old scan does not replace active LRS record')
        first_step = min(abs(correction), 122) * (1 if correction > 0 else -1)
        remaining = correction - first_step
        require(stale['after']['request_words'] ==
                [210000, 0, remaining & 0xffffffff, (first_step if remaining else 0) & 0xffffffff],
                'Old callback advances new request time/remainder before completion')
        require(len(ops(stale, 'original_update_complete')) == 1, 'Original update-complete executes')
        errors = [c['error'] for c in ops(stale, 'error_report')]
        require(errors == ([] if abs(correction) <= 122 else ['0xe00002e2']), 'Selected zero-remaining or busy-submission result')
        require(len(ops(stale, 'original_submit_trigger')) == (0 if abs(correction) <= 122 else 1),
                'Only remaining correction attempts a second arm')
        require(not ops(stale, 'register_write') and not ops(stale, 'register_masked_write') and
                not ops(stale, 'irq_enable'), 'Stale scan performs no new lower register or IRQ operation')
        require(stale['after']['pi_integral'] == (125.25 if pause else 0) and
                stale['after']['pi_counter'] == (19 if pause else 0), 'Selected PI fields retained at this boundary')
        fresh = r.fresh_interrupt(correction)
        late = r.scan()
        require(late['after']['tracker_state'] == 'runn' and late['after']['lrs_state'] == 3 and
                [c['error'] for c in ops(late, 'error_report')] == ['0xe00002c9'], 'Later actual completion rejected in running state')
        require(not ops(late, 'original_update_complete') and not ops(late, 'controlled_pll_get') and
                not ops(late, 'original_submit_trigger'), 'Later rejected event cannot continue correction')
        rows.append({'case': ('pause_resume' if pause else 'stop_reconfigure_start') + '_new_' + str(correction) + '_before_retained_scan',
                     'setup': setup, 'new_update': new, 'retained_scan': stale, 'fresh_interrupt': fresh, 'fresh_scan': late})
        coverage.update(r.coverage)

    for drain_first in (False, True):
        r = Replay(firmware)
        setup = r.prepare_retained()
        old_payload = r.snapshot()['payload']
        drained = r.scan() if drain_first else None
        if drained:
            require([c['error'] for c in ops(drained, 'error_report')] == ['0xe00002c9'], 'Pre-update old scan rejected in runn')
        new = r.begin_and_submit(275)
        fresh = r.fresh_interrupt(275)
        require(fresh['after']['payload'] != old_payload, 'Fresh interrupt replaces old shared payload')
        scan = r.scan()
        require(scan['after']['tracker_state'] == 'updt' and scan['after']['lrs_state'] == 2,
                'Fresh completion continues current correction and rearms')
        require(scan['after']['request_words'] == [210000, 0, 153, 122] and
                len(ops(scan, 'original_submit_trigger')) == 1 and not ops(scan, 'error_report'),
                'Expected remainder and successful original rearm')
        require(len(ops(scan, 'original_workloop_callback')) == 1 and scan['after']['sources'][0]['pending'] == 0,
                'One callback consumes coalesced or sole fresh pending event')
        rows.append({'case': 'drain_old_before_new_update' if drain_first else 'fresh_interrupt_replaces_retained_payload_before_scan',
                     'setup': setup, 'drain': drained, 'new_update': new, 'fresh_interrupt': fresh, 'scan': scan})
        coverage.update(r.coverage)

    r = Replay(firmware)
    setup = r.prepare_retained()
    signal = r.invoke(0x159340, r.second_event)
    require(all(s['pending'] == 1 for s in signal['after']['sources']), 'Both original sources pending before same scan')
    bounded_scan = r.scan_until_calculation()
    operations = [c['operation'] for c in bounded_scan['calls']]
    require(operations.index('original_workloop_callback') < operations.index('original_second_workloop_callback') <
            operations.index('original_begin_update') < operations.index('periodic_calculation_boundary'),
            'Attached source order drains completion before periodic new-update calculation')
    require(ops(bounded_scan, 'original_second_workloop_callback')[0]['first_source_pending'] == 0 and
            bounded_scan['after']['tracker_state'] == 'updt', 'Second source begins new update after old source consumed')
    require([c['error'] for c in ops(bounded_scan, 'error_report')] == ['0xe00002c9'], 'Only the old running-state rejection precedes new begin')
    rows.append({'case': 'both_sources_pending_same_scan_drains_completion_before_periodic_update',
                 'setup': setup, 'second_source_signal': signal, 'bounded_scan': bounded_scan})
    coverage.update(r.coverage)

    reached = sorted(at for at in coverage if at < len(firmware) and at not in CONTROLLED_ENTRIES)
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
              'restart_baseline_sha256': RESTART_SHA,
              'inherited_dependencies': {k: v[1] for k, v in restart.DEPENDENCIES.items()},
              'unicorn_version': unicorn.__version__, 'fixture_count': len(rows), 'cases': rows,
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(
                  ','.join(hex(at) for at in reached).encode()).hexdigest(),
              'limits': [
                  'Ordered local calls; hardware/production reachability of new-update-before-retained-scan is not established.',
                  'New-update cases use real ustr state transition and next-step entry with controlled correction/time inputs; no full PI calculation is run.',
                  'Original scheduler/register/IRQ control flow executes against inherited controlled hardware replies; PLL preparation is opaque and readback values are independent inputs.',
                  'Global error reporter and optional tracker callbacks remain null; real threads, IRQ timing and production contention are not modeled.',
                  'The two-source fixture runs original list/scanner and periodic wrapper but stops at calculator entry; it does not finish that scan.',
                  'With both installed sources already pending, completion is scanned first. This limits inference from the separately ordered experiments.',
                  'No full host restart, physical PLL behavior, audio output or reported-glitch causation is established.',
              ]}
    return result, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--restart-baseline', type=Path)
    parser.add_argument('--workloop-baseline', type=Path)
    parser.add_argument('--scheduler-baseline', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned private image')
    restart = load_restart(args.restart_baseline)
    queue = restart.load_dependency('workloop', args.workloop_baseline)
    base = restart.load_dependency('scheduler', args.scheduler_baseline)
    result, _ = suite(restart, queue, base, firmware)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'cases'}, indent=2))


if __name__ == '__main__':
    main()
