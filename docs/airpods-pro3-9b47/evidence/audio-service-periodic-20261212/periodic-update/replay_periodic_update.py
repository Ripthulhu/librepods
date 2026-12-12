#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary 9B47 periodic-update replay with original PI calculation.

Private image supplied locally. Uses explicit source-count, timing, history,
target, offset-object and interface inputs. No network or device I/O; no claim
of a production scheduling race, physical feedback dynamics, or audible result.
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
ORDERING_PATH = 'audio-teardown-ordering-20261212/restart-ordering/replay_restart_ordering.py'
ORDERING_SHA = 'f12da5f395e2135b92b8baa9a0000d10240b774ffdc532f3a3f1108648e05daf'
NEW_CONTROLLED = {0x14315c, 0x12cf14, 0x12cfe0, 0x12d006, 0x12d09a, 0x141ba6}


def require(value, label):
    if not value:
        raise AssertionError(label)


def load_ordering(evidence_root=None):
    if evidence_root is None:
        evidence_root = next((p for p in HERE.parents if (p/ORDERING_PATH).is_file()), None)
    if evidence_root is None:
        raise FileNotFoundError('Supply --evidence-root')
    path = evidence_root/ORDERING_PATH
    require(hashlib.sha256(path.read_bytes()).hexdigest() == ORDERING_SHA, 'Ordering baseline identity')
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('periodic_ordering_baseline', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    restart = module.load_restart(evidence_root/module.RESTART_PATH)
    queue = restart.load_dependency('workloop', evidence_root/restart.DEPENDENCIES['workloop'][0])
    base = restart.load_dependency('scheduler', evidence_root/restart.DEPENDENCIES['scheduler'][0])
    return module, restart, queue, base


def replay_type(ordering, restart, queue, base):
    Parent = ordering.replay_type(restart, queue, base)
    class Replay(Parent):
        def __init__(self, firmware):
            self.extra_coverage = {}
            self.sample = (200123, 200000, 1000000)
            self.observed = []
            super().__init__(firmware)

        def hook(self, u, at, size, data):
            self.extra_coverage[at] = size
            if at == 0x163400:
                output = u.reg_read(UC_ARM_REG_R2)
                self.u.mem_write(output, struct.pack('<3Q', *self.sample))
                self.calls.append({'operation': 'controlled_clock_sample', 'source': u.reg_read(UC_ARM_REG_R1), 'words': list(self.sample)})
                self.ret(0)
                return
            if at == 0x14315c:
                p = u.reg_read(UC_ARM_REG_R1)
                raw = bytes(u.mem_read(p, 10))
                ident, length, payload = struct.unpack('<IHI', raw)
                self.calls.append({'operation': 'controlled_notification_sink', 'id': ident,
                                   'length': length, 'payload': bytes(u.mem_read(payload, length)).hex()})
                self.ret(0)
                return
            # Diagnostic-only blocks, inspected separately from calculation stores.
            skips = {0x12cf14: 0x12cfce, 0x12cfe0: 0x12cffc,
                     0x12d006: 0x12d020, 0x12d09a: 0x12d0fa,
                     0x141ba6: 0x141bc2}
            if at in skips:
                self.log_skips.append({'from': hex(at), 'resume': hex(skips[at])})
                u.reg_write(UC_ARM_REG_PC, skips[at] | 1)
                return
            if at in (0x1419fc, 0x12ccb8, 0x12cef4, 0x12d128, 0x12ceea, 0x141b4a):
                row = {'entry': hex(at), 'tracker': self.state()}
                if at in (0x12ccb8, 0x12cef4):
                    row['record1'] = list(struct.unpack('<3Q', bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1), 24))))
                    row['record2'] = list(struct.unpack('<3Q', bytes(u.mem_read(u.reg_read(UC_ARM_REG_R2), 24))))
                if at == 0x12d128:
                    row['residual'] = struct.unpack('<f', struct.pack('<I', u.reg_read(UC_ARM_REG_S0)))[0]
                if at == 0x141b4a:
                    row['raw_correction'] = struct.unpack('<i', bytes(u.mem_read(u.reg_read(UC_ARM_REG_SP)+0x50, 4)))[0]
                self.observed.append(row)
            super().hook(u, at, size, data)

        def setup_periodic(self, residual=12288, virgin=False, integral=0.0, reset_hint=False, audio_offset=0):
            # Explicit compatible provider/state inputs. Source field layout is
            # inspected separately; this is not full live-object reconstruction.
            t, c, manager = base.TRACKER, self.calculator, 0x20185000
            self.w8(c+4, 4)
            self.u.mem_write(c+6, struct.pack('<H', 0xffff if virgin else 0))
            self.w32(c+8, c+0x18)
            self.u.mem_write(c+0x18, bytes(4*64))
            self.w32(c+0x124, 0 if virgin else 19)
            self.w32(c+0x128, 150*12288)
            self.w32(c+0x12c, 200)
            self.w32(c+0x170, 0)
            self.u.mem_write(c+0x168, struct.pack('<f', integral))
            self.w32(manager+0x1c8, 15000)
            self.w32(manager+0xf8, 0x20186000)
            self.w32(t+0x2a8, 0x20187000)
            self.w64(0x20187000+8, audio_offset)
            self.w64(t+0x98, 0)
            self.w64(t+0xa0, 0)
            self.w8(t+0xd8, 1)
            self.u.mem_write(t+0xe0, struct.pack('<3Q', 200123, 200000, 1000000+15*12288+residual))
            self.w8(t+0xfd, 0)
            self.w8(t+0x104, int(reset_hint))
    return Replay


def signed(value):
    return struct.unpack('<i', struct.pack('<I', value))[0]


def suite(ordering, restart, queue, base, firmware):
    Replay = replay_type(ordering, restart, queue, base)
    # Inputs and expected boundary values, not a second implementation of the PI.
    fixtures = [
        ('positive_residual', 12288, False, 0.0, False, 0, False, 48, 48, 20, 1, 0.485110878944397),
        ('negative_residual', -12288, False, 0.0, False, 0, False, -48, -48, 20, 1, -0.485110878944397),
        ('zero_raw_becomes_one', 0, False, 0.0, False, 0, False, 0, 1, 20, 1, 0.0),
        ('virgin_history_raw_zero', 12288, True, 0.0, False, 0, False, 0, 1, 1, 0, 0.0),
        ('positive_step_limited', 122880, False, 0.0, False, 0, False, 486, 122, 20, 1, 4.851109),
        ('retained_integral_no_hint', 0, False, 125.25, False, 0, False, 37, 37, 20, 1, 125.25),
        ('hint_resets_counter_only', 0, False, 125.25, True, 0, False, 37, 37, 1, 1, 125.25),
        ('both_sources_pending', 12288, False, 0.0, False, 0, True, 48, 48, 20, 1, 0.485110878944397),
        ('source_count_offset_cancels_residual', 12288, False, 0.0, False, 12288, False, 0, 1, 20, 1, 0.0),
    ]
    cases, coverage = [], {}
    for (name, residual, virgin, integral, hint, offset, retain_old,
         raw_expected, step_expected, counter_expected, index_expected, integral_expected) in fixtures:
        r = Replay(firmware)
        setup = r.prepare_retained()
        drained = None if retain_old else r.scan()
        r.setup_periodic(residual, virgin, integral, hint, offset)
        before = r.snapshot()
        hint_before = r.r8(base.TRACKER+0x104)
        signal = r.invoke(0x159340, r.second_event)
        require(signal['return'] == '0x0' and signal['after']['sources'][1]['pending'] == 1,
                name+' original periodic source signalled')
        result = r.scan()
        observed = r.observed
        residual_rows = [v for v in observed if v['entry'] == '0x12d128']
        output_rows = [v for v in observed if v['entry'] == '0x141b4a']
        require(len(residual_rows) == len(output_rows) == 1, name+' actual calculator runs once')
        require(residual_rows[0]['residual'] == residual-offset, name+' original residual arithmetic')
        require(output_rows[0]['raw_correction'] == raw_expected, name+' original raw PI output')
        after = result['after']
        request = 1 if raw_expected == 0 else raw_expected
        require(after['tracker_state'] == 'updt' and after['lrs_state'] == 2,
                name+' real periodic update leaves correction armed')
        require(after['request_words'] == [215000, 0, request & 0xffffffff, step_expected & 0xffffffff],
                name+' original horizon and cap/step result')
        require(after['pi_counter'] == counter_expected and after['pi_history_index'] == index_expected,
                name+' original counter and history writes')
        require(abs(after['pi_integral']-integral_expected) < 0.000001, name+' original integral update')
        expected_scaled = 0 if virgin else {0: 0, 12288: 1000, -12288: -1000, 122880: 10000}[residual-offset]
        require(after['pi_scaled_residual'] == expected_scaled,
                name+' scaled residual is updated by active PI output or retained by virgin guard')
        require(r.r8(base.TRACKER+0x104) == 0, name+' timing hint consumed or remains clear')
        require(all(v['pending'] == 0 for v in after['sources']), name+' one completed scan consumes sources')
        require(len(queue.ops(result, 'original_submit_trigger')) == 1 and
                len(queue.ops(result, 'irq_enable')) == 1 and
                not queue.ops(result, 'original_update_complete'), name+' one real arm and no software completion')
        hints = [v for v in observed if v['entry'] == '0x12ceea']
        require(len(hints) == int(hint), name+' optional counter-reset method')
        errors = [v['error'] for v in queue.ops(result, 'error_report')]
        require(errors == (['0xe00002c9'] if retain_old else []), name+' selected scan errors')
        notifications = queue.ops(result, 'controlled_notification_sink')
        require(len(notifications) == 1 and notifications[0]['length'] == 16,
                name+' one bounded internal notification')
        notification_words = list(struct.unpack('<4I', bytes.fromhex(notifications[0]['payload'])))
        require(notification_words[:3] == [215000, 0, request & 0xffffffff],
                name+' notification carries pre-limit correction and scheduled value')
        history = bytes(r.u.mem_read(r.calculator+0x18+index_expected*64, 64))
        history_raw = struct.unpack_from('<i', history, 0x38)[0]
        history_residual = struct.unpack_from('<f', history, 0x34)[0]
        require(history_raw == raw_expected and history_residual == residual-offset,
                name+' history retains raw output and residual before downstream remapping/cap')
        periodic_calls = queue.ops(result, 'original_second_workloop_callback')
        require(len(periodic_calls) == 1 and periodic_calls[0]['first_source_pending'] == 0,
                name+' periodic entry sees old completion already consumed')
        if retain_old:
            calls = [v['operation'] for v in result['calls']]
            require(calls.index('original_workloop_callback') < calls.index('original_second_workloop_callback'),
                    'Installed scanner completes old callback before periodic update')
        cases.append({
            'case': name,
            'inputs': {'target_provider_field': 15000, 'returned_target_ms': 15,
                       'configured_schedule_lead': 15, 'sample_record': list(r.sample),
                       'remote_audio_count': 1000000+15*12288+residual,
                       'source_audio_count_offset': offset, 'seeded_integral': integral,
                       'virgin_history': virgin, 'timing_hint': hint_before,
                       'both_sources_pending': retain_old},
            'setup': {'after_local_restart': setup['lifecycle']['restart']['start']['after'],
                      'old_event_drained_before_periodic': not retain_old,
                      'drained_error': [v['error'] for v in queue.ops(drained, 'error_report')] if drained else []},
            'before_signal': before, 'signal': signal, 'scan': result,
            'calculation_observations': observed,
            'history': {'slot': index_expected, 'raw_output': history_raw,
                        'residual': history_residual, 'bytes': history.hex()},
            'notification_u32': notification_words,
        })
        coverage.update(r.extra_coverage)
    controlled = (ordering.CONTROLLED_ENTRIES-{0x1419fc}) | NEW_CONTROLLED
    reached = sorted(at for at in coverage if at < len(firmware) and at not in controlled)
    result = {
        'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
        'fixture_count': len(cases), 'unicorn_version': unicorn.__version__,
        'dependencies': [{'path': ORDERING_PATH, 'sha256': ORDERING_SHA},
                         {'path': ordering.RESTART_PATH, 'sha256': ordering.RESTART_SHA}]+
                        [{'path': p, 'sha256': h} for p,h in restart.DEPENDENCIES.values()],
        'executed_firmware_address_count': len(reached),
        'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
        'controlled_entries': [hex(v) for v in sorted(controlled)],
        'cases': cases,
        'limits': [
            'Finite single-thread execution of ordinary periodic dispatch under supplied samples, state and interface inputs; no live scheduling or physical feedback model.',
            'The four-slot history layout, initialized coefficients and installed vtables follow source; prior history index/counter/integral and remote-reference validity are explicit fixture inputs.',
            'A minimal supplied manager exposes target field15000 through original0x13b486; target15 and separate dynamic scheduling lead15 are independently supplied fields.',
            'Original getter0x131f94 reads a supplied offset object behind tracker+0x2a8; full production owner/bootstrap of that object is not reconstructed.',
            'Clock sample0x163400, PLL preparation/readback, hardware/IRQ and inherited synchronization interfaces remain controlled; original residual/output/history/cap and arm control flow execute.',
            'Original notification wrapper0x13b46c reaches controlled sink0x14315c; internal record consumption and transport remain unexecuted.',
            'Listed diagnostic blocks are skipped; logging and its incidental side effects are outside the execution claim. Global error reporter and optional callbacks remain null.',
            'The both-pending control now completes the original periodic calculation and scanner; it preserves completion-first order and does not establish the separately arranged stale-completion ordering on hardware.',
            'No fresh completion is delivered after the new arm in this package; native values are not measured PLL changes, audio quality or a tested playback fix.',
        ],
    }
    return result, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned private image')
    result, _ = suite(*load_ordering(args.evidence_root), firmware)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'cases'}, indent=2))


if __name__ == '__main__':
    main()
