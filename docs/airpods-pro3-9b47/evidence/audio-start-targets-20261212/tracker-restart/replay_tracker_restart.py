#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Original 9B47 tracker reconfiguration/start and retained completion replay.

Reuses the pinned original workloop/scheduler fixtures. No device is contacted.
See FINDINGS.md for initialized object assumptions and controlled boundaries.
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
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
DEPENDENCIES = {
    'workloop': ('audio-ingress-20261212/workloop-queue/replay_workloop.py',
                 '71d553144408d183524b0915d531def067f3cec6dbbb78c6b663504a3ce8e524'),
    'scheduler': ('audio-lifecycle-20261211/pll/replay_scheduler.py',
                  '28329feca1e19826b7e2205c60814984e647738b43af336462c75172e7c18c2d'),
}
WATCH = {0x1303f0: 'public_static_configuration', 0x13041c: 'public_dynamic_configuration',
         0x131060: 'static_configuration_callback', 0x130f58: 'dynamic_configuration_callback',
         0x141698: 'concrete_static_configuration', 0x1301b4: 'public_start',
         0x1414f0: 'perform_start', 0x12ce04: 'pi_initialize',
         0x131228: 'start_preoperation', 0x130350: 'public_resume',
         0x131148: 'resume_preoperation', 0x131f80: 'perform_resume',
         0x12cee2: 'pi_resume_noop', 0x141094: 'workloop_attach'}


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def load_dependency(name, path=None):
    relative, sha = DEPENDENCIES[name]
    if path is None:
        path = next((p/relative for p in HERE.parents if (p/relative).is_file()), None)
    if path is None:
        raise FileNotFoundError(f'Supply --{name}-baseline')
    require(hashlib.sha256(path.read_bytes()).hexdigest() == sha, f'{name} dependency identity')
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('restart_' + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def replay_type(queue, scheduler):
    class Replay(queue.replay_type(scheduler)):
        def __init__(self, firmware, state='updt', pending_dynamic=True):
            self.all_visited = set()
            super().__init__(firmware, state, pending_dynamic)
            # A previously configured source tracker: the original event
            # constructors/attachment ran in the parent harness. Static setup
            # establishes this once-only flag; ordinary stop does not clear it.
            self.w8(scheduler.TRACKER + 0x39, 1)
            self.w32(scheduler.TRACKER + 0x18, scheduler.TRACKER + 0x78)
            self.static_input = scheduler.OUT + 0x100
            self.dynamic_input = scheduler.OUT + 0x140
            config = (queue.WORKLOOP, self.calculator, 0x61, 0x13b46d,
                      0x20185000, 5, 0x13b487, 0x20185000, 100, 0, 0, 0)
            self.u.mem_write(self.static_input, struct.pack('<12I', *config))
            self.u.mem_write(scheduler.TRACKER + 0x78, struct.pack('<12I', *config))
            self.u.mem_write(self.dynamic_input, struct.pack('<6I', *queue.PENDING_CONFIG))
            self.w32(self.calculator + 0x118, 1050000)
            self.u.mem_write(self.calculator + 0x11c, struct.pack('<H', 1000))
            self.w32(self.calculator + 0x120, 3333)
            self.w32(self.calculator + 0x124, 19)
            self.w32(self.calculator + 0x128, 0x12345678)
            self.w32(self.calculator + 0x12c, 0x11223344)
            self.u.mem_write(self.calculator + 6, struct.pack('<H', 5))
            self.u.mem_write(self.calculator + 0x168, struct.pack('<f', 125.25))
            self.u.mem_write(self.calculator + 0x170, struct.pack('<f', -17.5))

        def hook(self, u, at, size, data):
            self.all_visited.add(at)
            if at in WATCH:
                self.calls.append({'operation': WATCH[at], 'state': self.state()})
            # Match the earlier lifecycle fixture's two diagnostic-only skips;
            # all PI coefficient/state writes between them execute unchanged.
            if at == 0x12ce10:
                self.local_steps += 1
                self.visited.add(at)
                u.reg_write(UC_ARM_REG_R4, u.reg_read(UC_ARM_REG_R0))
                u.reg_write(UC_ARM_REG_R8, 0x20034398)
                self.log_skips.append({'from': hex(at), 'resume': '0x12ce2a'})
                u.reg_write(UC_ARM_REG_PC, 0x12ce2b)
                return
            if at == 0x12ce70:
                self.local_steps += 1
                self.visited.add(at)
                self.log_skips.append({'from': hex(at), 'resume': '0x12ceaa'})
                u.reg_write(UC_ARM_REG_PC, 0x12ceab)
                return
            if at == 0x130e7c:
                self.local_steps += 1
                self.visited.add(at)
                self.log_skips.append({'from': hex(at), 'resume': '0x130e10'})
                u.reg_write(UC_ARM_REG_PC, 0x130e11)
                return
            super().hook(u, at, size, data)

        def snapshot(self):
            result = super().snapshot()
            result.update({
                'configured_source_flag': self.r8(scheduler.TRACKER + 0x39),
                'pi_integral': struct.unpack('<f', self.u.mem_read(self.calculator + 0x168, 4))[0],
                'pi_counter': self.r32(self.calculator + 0x124),
                'pi_scaled_residual': struct.unpack('<f', self.u.mem_read(self.calculator + 0x170, 4))[0],
                'pi_history_index': struct.unpack('<H', self.u.mem_read(self.calculator + 6, 2))[0],
                'pi_target_reference_bits': [hex(self.r32(self.calculator + x)) for x in (0x128, 0x12c)],
            })
            return result

        def configure_and_start(self):
            static = self.invoke(0x1303f0, scheduler.TRACKER, self.static_input, 48)
            require(static['return'] == '0x0' and self.state() == 'conf', 'Static configuration enters conf')
            require(not queue.ops(static, 'workloop_attach'), 'Previously configured tracker retains source ownership')
            dynamic = self.invoke(0x13041c, scheduler.TRACKER, self.dynamic_input, 24)
            require(dynamic['return'] == '0x0' and self.state() == 'redy', 'Dynamic configuration enters redy')
            started = self.invoke(0x1301b4)
            require(started['return'] == '0x0' and self.state() == 'runn', 'Original start enters runn')
            require(len(queue.ops(started, 'pi_initialize')) == 1, 'Real PI initializer executes once')
            require(started['after']['pi_integral'] == 0 and started['after']['pi_counter'] == 0,
                    'Initializer resets integral/counter')
            require(started['after']['pi_history_index'] == 5 and
                    started['after']['pi_target_reference_bits'] == ['0x12345678', '0x11223344'],
                    'Initializer retains selected target/reference words and history index')
            return {'static_configuration': static, 'dynamic_configuration': dynamic, 'start': started}

    return Replay


def suite(queue, scheduler, firmware):
    Replay = replay_type(queue, scheduler)
    rows = []
    visited = set()

    for pre_scan in (False, True):
        r = Replay(firmware)
        irq = r.invoke(0x164a14, scheduler.LRS)
        stopped = r.invoke(0x1302f8)
        require(stopped['return'] == '0x0' and r.state() == 'idle', 'Cancel-stop succeeds')
        require(stopped['after']['sources'][0]['pending'] == 1 and
                all(s['enabled'] == 0 for s in stopped['after']['sources']), 'Pending completion retained disabled')
        skipped = r.scan() if pre_scan else None
        if skipped:
            require(not queue.ops(skipped, 'original_workloop_callback'), 'Stopped scan skips retained work')
        restart = r.configure_and_start()
        require(restart['start']['after']['sources'][0]['pending'] == 1 and
                all(s['enabled'] == 1 for s in restart['start']['after']['sources']), 'Restart enables retained pending work')
        require(restart['start']['after']['request_words'] == [0, 0, 0, 0], 'Restart does not resubmit cleared request')
        require(len(queue.ops(restart['start'], 'original_wake')) == 1, 'Start wakes original owner for pending source')
        scan = r.scan()
        queue.check_rejected(scan, 'runn')
        require(scan['after']['pi_integral'] == 0 and scan['after']['pi_counter'] == 0,
                'Rejected retained completion does not run calculator update')
        require(scan['after']['pending_dynamic'] == 0 and
                scan['after']['active_dynamic_words'] == list(queue.PENDING_CONFIG),
                'Reconfiguration applied pending record before start')
        rows.append({'case': 'cancel_stop_reconfigure_start_retained_completion' + ('_with_stopped_scan' if pre_scan else ''),
                     'interrupt': irq, 'stop': stopped, 'stopped_scan': skipped,
                     'restart': restart, 'scan': scan})
        visited.update(r.all_visited)

    r = Replay(firmware)
    irq = r.invoke(0x164a14, scheduler.LRS)
    stopped = r.invoke(0x1302f8)
    direct_start = r.invoke(0x1301b4)
    require(direct_start['return'] == '0xe00002e2' and r.state() == 'idle', 'Start directly from idle is rejected')
    require(not queue.ops(direct_start, 'perform_start') and
            all(s['enabled'] == 0 for s in direct_start['after']['sources']), 'Rejected direct start leaves sources disabled')
    rows.append({'case': 'cancel_stop_then_start_without_reconfiguration_is_rejected',
                 'interrupt': irq, 'stop': stopped, 'start': direct_start})
    visited.update(r.all_visited)

    for pre_scan in (False, True):
        r = Replay(firmware)
        irq = r.invoke(0x164a14, scheduler.LRS)
        paused = r.invoke(0x130324)
        require(paused['return'] == '0x0' and r.state() == 'paus', 'Cancel-pause succeeds')
        paused_scan = r.scan() if pre_scan else None
        if paused_scan:
            queue.check_rejected(paused_scan, 'paus')
        resumed = r.invoke(0x130350)
        require(resumed['return'] == '0x0' and r.state() == 'runn' and
                not queue.ops(resumed, 'pi_initialize'), 'Resume changes state without PI initialization')
        require(resumed['after']['pi_integral'] == 125.25 and resumed['after']['pi_counter'] == 19,
                'Pause/resume retains selected PI history')
        scan = None if pre_scan else r.scan()
        if scan:
            queue.check_rejected(scan, 'runn')
        require(r.snapshot()['sources'][0]['pending'] == 0, 'Pending completion consumed exactly once')
        rows.append({'case': 'cancel_pause_resume' + ('_scan_before_resume' if pre_scan else '_scan_after_resume'),
                     'interrupt': irq, 'pause': paused, 'paused_scan': paused_scan,
                     'resume': resumed, 'resumed_scan': scan})
        visited.update(r.all_visited)

    return {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
            'dependency_sha256': {k: v[1] for k, v in DEPENDENCIES.items()},
            'unicorn_version': unicorn.__version__, 'fixtures': len(rows), 'cases': rows,
            'limits': [
                'Ordered original-instruction replay of local public APIs; not complete host START or owner bootstrap.',
                'Previously configured tracker and PI history are supplied; constructors/attachment use the earlier original-code fixture.',
                'Static, dynamic and start ordering matches the selected source branch of LRS setup; companion reader is outside this replay.',
                'Source pending/enabled/list/scanner logic and PI initialization execute original instructions.',
                'Synthetic workloop owner, no real thread, scheduler contention, radio or acoustic output.',
                'Hardware/PLL/clock/guard replies and null reporter/completion hooks retain the pinned baseline boundaries.',
                'Only the first completion source is signalled; no new tracker update is interleaved before its retained callback.',
            ]}, visited


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--workloop-baseline', type=Path)
    p.add_argument('--scheduler-baseline', type=Path)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    fw = args.rkof.read_bytes()
    require(len(fw) == SIZE and hashlib.sha256(fw).hexdigest() == SHA, 'Pinned private image')
    result, _ = suite(load_dependency('workloop', args.workloop_baseline),
                      load_dependency('scheduler', args.scheduler_baseline), fw)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'cases'}, indent=2))


if __name__ == '__main__':
    main()
