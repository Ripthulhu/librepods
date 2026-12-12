#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite 9B47 LRS disable continuation from the last-LP graph request.

Original LRS cancellation, disable dispatch, guard wrappers and selected register
callers execute. Register/IRQ/guard interfaces receive explicit fixture inputs.
Connected cases stop before the next generic reset body, without a return.
No device or network I/O.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_SP

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
LRS, GUARD, PORT, IRQ_INFO, BUS = 0x20011008, 0x20010ff0, 0x200110e0, 0x200110a8, 0x2000e708
GUARD_VT, GUARD_INTERFACE = 0x20190000, 0x2e0600
ERROR, PRIOR_ERROR = 0xe00002d6, 0xe00002bc
BASELINE = 'audio-teardown-ordering-20261212/lp-idle-effects/replay_lp_idle.py'


def load_baseline(evidence_root, spec):
    for relative, pin in spec['baseline_files'].items():
        assert hashlib.sha256((evidence_root/relative).read_bytes()).hexdigest() == pin, relative
    path = evidence_root/BASELINE
    loader = importlib.util.spec_from_file_location('pinned_lp_idle', path)
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    module.load_baselines(evidence_root, json.loads(path.with_name('proof-spec.json').read_text()))
    return module


def replay_class(base):
    class ServiceReplay(base.replay_class()):
        def __init__(self, blob, cancel=PRIOR_ERROR, state=2, enabled=1, irq=1,
                     late_irq=0, clear_error=0):
            self.phase, self.phase_return = None, 0
            self.operations, self.service_entries, self.service_returns, self.log_skips = [], [], [], []
            self.late_irq, self.clear_error = late_irq, clear_error
            super().__init__(blob, cancel=cancel)
            # Source object identities and constructor/boot relationships.
            # The ready/current configuration is an explicit compatible seed;
            # this does not replay the complete boot or configuration lifecycle.
            for at, value in ((base.LRS0+0x28, LRS), (base.OBJ+0x218, LRS),
                (LRS, 0x241ea0), (LRS+8, 0x6c726230), (LRS+12, 0x6c727320),
                (LRS+0x1c, GUARD), (LRS+0x20, 1), (LRS+0x24, 12288000),
                (LRS+0x28, 1), (LRS+0x30, PORT), (LRS+0x34, IRQ_INFO),
                (LRS+0x38, 1), (LRS+0x90, BUS), (GUARD, GUARD_VT),
                (GUARD_VT+8, GUARD_INTERFACE|1)):
                self.w32(at, value)
            for at, value in ((LRS+0x11, enabled), (LRS+0x2c, state),
                (LRS+0x3c, 3), (LRS+0x3d, 1), (PORT+0x1c, irq)):
                self.w8(at, value)
            # Opaque sentinel record, not a valid submission or wire-format claim.
            self.uc.mem_write(LRS+0x50, bytes(range(64)))
            self.service_before = self.service_snapshot()
            self.tracker_before = self.snapshot()

        def service_snapshot(self):
            return {'enabled_11': self.r8(LRS+0x11), 'trigger_state_2c': self.r8(LRS+0x2c),
                    'initialized_3d': self.r8(LRS+0x3d), 'irq_enabled': self.r8(PORT+0x1c),
                    'stored_record': bytes(self.uc.mem_read(LRS+0x50, 64)).hex(),
                    'configuration_20_24_28': [self.r32(LRS+x) for x in (0x20, 0x24, 0x28)]}

        def finish_phase(self, pc):
            self.service_returns.append({'phase': self.phase, 'at': hex(pc),
                'status': hex(self.uc.reg_read(UC_ARM_REG_R0)), 'service': self.service_snapshot()})
            self.phase = None

        def run(self, address, args=()):
            result = super().run(address, args)
            if self.phase and self.phase_return == base.END:
                self.finish_phase(base.END)
            return result

        def hook(self, u, pc, size, data):
            if self.phase and pc == self.phase_return:
                self.finish_phase(pc)
            if not self.phase and pc in (0x162850, 0x1670ac) and u.reg_read(UC_ARM_REG_R0) == LRS:
                self.phase = 'initial_tracker_cancel' if pc == 0x162850 else 'lrs_disable'
                self.phase_return = u.reg_read(UC_ARM_REG_LR)&~1
                self.service_entries.append({'phase': self.phase, 'entry': hex(pc),
                    'argument1': u.reg_read(UC_ARM_REG_R1), 'service': self.service_snapshot()})
            if self.phase:
                # Supersedes the earlier whole-cancellation stub: original
                # 0x162850 and 0x1625f8 execute in this machine.
                self.steps += 1
                self.visited.add(pc)
                if pc < self.firmware_bytes:
                    self.all_seen[pc] = size
                    self.runtime_seen[pc] = size
                args = [u.reg_read(r) for r in base.REGS]
                if pc == 0x162850:
                    self.scheduler_cancel_calls += 1
                if pc == GUARD_INTERFACE:
                    assert args[0] == GUARD and args[1] in (0, 1)
                    self.operations.append({'phase': self.phase, 'operation': 'guard_mode',
                                            'enabled': args[1], 'status': '0x0'})
                    self.ret(0)
                elif pc == 0x1644b8:
                    assert args[0] == PORT and args[1] == 0
                    status = self.cancel_result if self.phase == 'initial_tracker_cancel' else self.late_irq
                    self.operations.append({'phase': self.phase, 'operation': 'irq_enable',
                                            'enabled': 0, 'status': hex(status)})
                    if not status:
                        self.w8(PORT+0x1c, 0)
                    self.ret(status)
                elif pc in (0x166148, 0x1cadcc, 0x1cf3b8):
                    assert args[0] == BUS
                    sp = u.reg_read(UC_ARM_REG_SP)
                    value = args[1] if pc == 0x1cadcc else self.r32(sp+(4 if pc == 0x1cf3b8 else 0))
                    status = self.clear_error if (args[2], value) == (4, 4) and self.phase != 'initial_tracker_cancel' else 0
                    row = {'phase': self.phase, 'operation': 'register_masked_write' if pc == 0x1cf3b8 else 'register_write',
                           'entry': hex(pc), 'object': hex(args[0]), 'offset': hex(args[2]),
                           'value': value, 'status': hex(status)}
                    if pc == 0x1cf3b8:
                        row['mask'] = hex(args[1])
                    self.operations.append(row)
                    self.ret(status)
                elif pc in (0x162800, 0x1627b2, 0x1627c6):
                    # Preserve original error computation/save and return code;
                    # bypass only the selected diagnostic-formatting portions.
                    target = {0x162800: 0x1626f4, 0x1627b2: 0x1627b8, 0x1627c6: 0x1626f4}[pc]
                    self.log_skips.append({'from': hex(pc), 'resume': hex(target)})
                    self.jump(target)
                elif pc in (0x2456c, 0x1c9226, 0x1c9c1c):
                    raise AssertionError(('unmodeled service/assertion', hex(pc)))
                return
            super().hook(u, pc, size, data)

        def continuation_receipt(self, connected):
            return {'service_before': self.service_before, 'service_after': self.service_snapshot(),
                'tracker_before': self.tracker_before,
                'tracker_after_initial_cancel': self.after_lower if connected else None,
                'tracker_after': self.snapshot(), 'service_entries': self.service_entries,
                'service_returns': self.service_returns, 'controlled_interface_calls': self.operations,
                'diagnostic_regions_bypassed': self.log_skips,
                'component_before_graph': self.before_graph if connected else None,
                'component_after_graph': self.component_snapshot() if connected else None,
                'component_state_attempts': self.state_attempts, 'child_prechecks': self.prechecks,
                'child_state_calls': self.child_calls, 'lower_resource_dispatch': self.lower_dispatch,
                'remaining_boundary': self.lower_boundaries,
                'lp_state': self.r8(base.LP+0x10), 'bt_state': self.r8(base.BT+0x10),
                'lp_105_queued': any(m['type'] == '0x105' and m['recipient'] == 'lp_provider' for m in self.messages),
                'initial_cancel_and_nested_clear_calls': self.scheduler_cancel_calls,
                'terminal_pc': hex(self.uc.reg_read(UC_ARM_REG_PC))}
    return ServiceReplay


def suite(blob, base):
    cls = replay_class(base)
    cases, seen = [], {}
    matrix = [
        ('connected_initial_irq_failure_then_disable_success', {}, True, 0),
        ('connected_initial_cancel_success_then_disable_success', {'cancel': 0}, True, 0),
        ('completed_trigger_disable', {'state': 3, 'irq': 0}, False, 0),
        ('already_disabled_rejected', {'state': 0, 'enabled': 0, 'irq': 0}, False, 0xe00002e2),
        ('active_disable_irq_error', {'late_irq': ERROR}, False, ERROR),
        ('active_disable_clear_error', {'clear_error': ERROR}, False, ERROR),
    ]
    for label, inputs, connected, expected in matrix:
        machine = cls(blob, **inputs)
        if connected:
            try:
                machine.advance_last_lp()
                raise AssertionError('Expected next reset boundary')
            except base.ReachedBoundary as exc:
                assert str(exc) == 'lower LRS service'
            assert machine.lower_boundaries == [{'entry': '0x1670f6', 'object': hex(LRS),
                'argument1': '0x0', 'body_executed': False, 'return_supplied': False}]
            assert machine.state_attempts == ['pwrd']
            assert [v['child'] for v in machine.prechecks] == ['audp', 'lrs0', 'pmgr']
            assert [v['child'] for v in machine.child_calls] == ['lrs0']
            graph = machine.component_snapshot()
            assert (graph['current_C8'], graph['intermediate_C9']) == ('runn', 'pwrd')
            assert graph['resources']['lrs0']['current_64'] == 'runn'
            assert graph['resources']['lrs0']['aggregate_target_65'] == 'pwrd'
            assert machine.r8(base.LP+0x10) == 5 and machine.r8(base.BT+0x10) == 16
            assert not any(m['type'] == '0x105' and m['recipient'] == 'lp_provider' for m in machine.messages)
            assert machine.snapshot() == machine.after_lower
            assert machine.snapshot()['state'] == ('idle' if inputs.get('cancel') == 0 else 'updt')
            assert machine.service_returns[0]['status'] == ('0x0' if inputs.get('cancel') == 0 else hex(PRIOR_ERROR))
            assert machine.service_returns[-1]['status'] == '0x0'
        else:
            assert machine.run(0x1670ac, (LRS, 0)) == expected
            assert machine.snapshot() == machine.tracker_before
            assert machine.service_returns[-1]['status'] == hex(expected)
            assert not machine.lower_boundaries and not machine.graph_requests
        final = machine.service_snapshot()
        assert final['stored_record'] == machine.service_before['stored_record']
        assert final['configuration_20_24_28'] == [1, 12288000, 1]
        ops = [v for v in machine.operations if v['phase'] == 'lrs_disable' and v['operation'] != 'guard_mode']
        if not expected:
            assert (final['enabled_11'], final['trigger_state_2c'], final['irq_enabled']) == (0, 0, 0)
            assert [(v['offset'], v['value']) for v in ops if v['operation'].startswith('register')][-2:] == [('0x4', 6), ('0x0', 0)]
        elif label == 'already_disabled_rejected':
            assert final == machine.service_before and not ops
        else:
            assert (final['enabled_11'], final['trigger_state_2c']) == (1, 2)
            assert final['irq_enabled'] == (1 if inputs.get('late_irq') else 0)
            assert ops[-1]['status'] == hex(ERROR)
            assert len(ops) == (1 if inputs.get('late_irq') else 2)
        assert all(pc in machine.all_seen for pc in (0x1670ac, 0x1625f8, 0x168300, 0x16834c))
        cases.append({'case': label, 'connected_last_lp': connected, 'fixture_overrides': inputs,
                      **machine.continuation_receipt(connected)})
        seen.update(machine.all_seen)
    return cases, seen


def coverage(seen, spec, evidence_root):
    local = [(int(r['start'], 0), int(r['end_exclusive'], 0)) for r in spec['regions'] if r['kind'] == 'code']
    inherited = []
    for relative in spec['baseline_files']:
        if relative.endswith('proof-spec.json'):
            other = json.loads((evidence_root/relative).read_text())
            inherited += [(int(r['start'], 0), int(r['end_exclusive'], 0)) for r in other['regions'] if r.get('kind', 'code') == 'code']
    within = lambda pc, n, intervals: any(a <= pc and pc+n <= z for a, z in intervals)
    own = {pc for pc, n in seen.items() if within(pc, n, local)}
    old = {pc for pc, n in seen.items() if pc not in own and within(pc, n, inherited)}
    missing = set(seen)-own-old
    assert not missing, sorted(hex(pc) for pc in missing)
    return {'source_hook_addresses': len(seen), 'local_region_covered': len(own),
            'pinned_baseline_region_covered': len(old), 'uncovered': 0,
            'note': 'Includes constructors and intercepted entries; not a retired-instruction count.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--evidence-root', type=Path, default=HERE.parents[1])
    p.add_argument('--out', type=Path)
    a = p.parse_args()
    assert __debug__, 'Run without -O/-OO; assertions are required.'
    blob = a.rkof.read_bytes()
    assert len(blob) == SIZE and hashlib.sha256(blob).hexdigest() == SHA
    spec = json.loads((HERE/'proof-spec.json').read_text())
    base = load_baseline(a.evidence_root, spec)
    cases, seen = suite(blob, base)
    result = {'result': 'PASS', 'rkof_sha256': SHA, 'case_count': len(cases),
              'baseline_files': spec['baseline_files'], 'coverage': coverage(seen, spec, a.evidence_root),
              'controlled_boundaries': spec['controlled_boundaries'], 'cases': cases}
    text = json.dumps(result, indent=2)+'\n'
    if a.out:
        a.out.write_text(text)
    else:
        print(text, end='')
    print('PASS:', len(cases), 'LRS disable/last-LP continuation fixtures')


if __name__ == '__main__':
    main()
