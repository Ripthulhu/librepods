#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary LRS reset after the source-executed last-LP disable.

No device or network I/O. Original reset, selector and register callers execute
with explicit guard/register interface inputs. The connected fixture stops at
the next unresolved ordinary resource operation without supplying a return.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                               UC_ARM_REG_R1, UC_ARM_REG_SP,
                               UC_CPU_ARM_CORTEX_A15)

HERE = Path(__file__).resolve().parent
BASELINE = 'audio-service-periodic-20261212/lp-service/replay_lp_service.py'
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
LRS, BUS = 0x20011008, 0x2000e708
ERROR = 0xe00002d6


def load_baselines(evidence_root, spec):
    for relative, pin in spec['baseline_files'].items():
        assert hashlib.sha256((evidence_root/relative).read_bytes()).hexdigest() == pin, relative
    path = evidence_root/BASELINE
    loader = importlib.util.spec_from_file_location('pinned_lp_service', path)
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    base = module.load_baseline(evidence_root, json.loads(path.with_name('proof-spec.json').read_text()))
    return module, base


def replay_class(service, base):
    parent = service.replay_class(base)

    class ResetReplay(parent):
        def __init__(self, blob, reset_error_at=None, reset_error=ERROR,
                     configured=1, initialized=1, **inputs):
            self.reset_error_at, self.reset_error = reset_error_at, reset_error
            self.reset_before = None
            self.reset_entries, self.reset_log_skips, self.graph_log_skips = [], [], []
            self.next_resource = []
            self.reset_seen = {}
            # Execution profile for the native UDIV arithmetic helper only;
            # this is not an identification of the physical firmware CPU.
            namespace = next(c.__init__.__globals__ for c in parent.__mro__
                             if hasattr(c.__init__, '__globals__') and
                             'Uc' in c.__init__.__globals__)
            factory = namespace['Uc']
            def configured_uc(*args, **kwargs):
                uc = factory(*args, **kwargs)
                uc.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
                return uc
            namespace['Uc'] = configured_uc
            try:
                super().__init__(blob, **inputs)
            finally:
                namespace['Uc'] = factory
            self.w32(LRS+0x20, configured)
            self.w8(LRS+0x3d, initialized)
            self.service_before = self.service_snapshot()

        def mark(self, pc, size):
            self.steps += 1
            self.visited.add(pc)
            if pc < self.firmware_bytes:
                self.all_seen[pc] = self.runtime_seen[pc] = size

        def hook(self, u, pc, size, data):
            if self.reset_before is not None and not self.phase and pc == 0x1670ac:
                assert u.reg_read(UC_ARM_REG_R0) == base.AUDIO_SERVICE
                self.next_resource.append({'resource': 'audp', 'entry': hex(pc),
                    'caller_return': hex(u.reg_read(UC_ARM_REG_LR)&~1),
                    'object': hex(base.AUDIO_SERVICE), 'object_kind': 'inherited named fixture handle',
                    'argument1': hex(u.reg_read(UC_ARM_REG_R1)),
                    'body_executed': False, 'return_supplied': False})
            if self.reset_before is not None and not self.phase and pc in (0x128cc2, 0x128cea):
                # The intervening original ldm restores r4/r5/sb from the
                # native caller's stack. Retain it and the subsequent r6 load.
                target = {0x128cc2: 0x128ce0, 0x128cea: 0x128cee}[pc]
                self.mark(pc, size)
                self.graph_log_skips.append({'from': hex(pc), 'resume': hex(target)})
                self.jump(target)
                return
            if not self.phase and pc == 0x1670f6:
                assert u.reg_read(UC_ARM_REG_R0) == LRS
                self.phase = 'lrs_reset'
                self.phase_return = u.reg_read(UC_ARM_REG_LR)&~1
                self.reset_before = self.service_snapshot()
                self.service_entries.append({'phase': self.phase, 'entry': hex(pc),
                    'argument1': u.reg_read(UC_ARM_REG_R1), 'service': self.reset_before})
            if self.phase == 'lrs_reset' and pc != self.phase_return:
                if pc < self.firmware_bytes:
                    self.reset_seen[pc] = size
                args = [u.reg_read(r) for r in base.REGS]
                if pc in (0x164dc0, 0x1638a8, 0x1652a0, 0x162d04, 0x165042, 0x16534c, 0x165376):
                    row = {'entry': hex(pc), 'object': hex(args[0])}
                    if pc in (0x1638a8, 0x1652a0):
                        row.update(selector=hex(args[1]), input_words=[self.r32(args[2]+off) for off in (0, 4)])
                    elif pc in (0x162d04, 0x165042, 0x16534c, 0x165376):
                        row['input_words'] = args[2:4]
                    self.reset_entries.append(row)
                if pc in (0x166148, 0x1cadcc, 0x1cf3b8, 0x166270):
                    self.mark(pc, size)
                    assert args[0] == BUS
                    sp = u.reg_read(UC_ARM_REG_SP)
                    masked = pc in (0x1cf3b8, 0x166270)
                    value = args[1] if pc == 0x1cadcc else self.r32(sp+(4 if masked else 0))
                    mask = self.r32(sp) if pc == 0x166270 else args[1]
                    status = self.reset_error if args[2] == self.reset_error_at else 0
                    row = {'phase': self.phase,
                           'operation': 'register_masked_write' if masked else 'register_write',
                           'entry': hex(pc), 'object': hex(args[0]), 'offset': hex(args[2]),
                           'value': value, 'status': hex(status)}
                    if masked:
                        row['mask'] = hex(mask)
                    self.operations.append(row)
                    self.ret(status)
                    return
                skips = {0x164e30: 0x164e36, 0x164e42: 0x164e2a,
                         0x164e4a: 0x164e50, 0x164e5a: 0x164e2a,
                         0x164e64: 0x164e2a, 0x164e7c: 0x164e2a,
                         0x164e94: 0x164e2a, 0x164eac: 0x164e2a,
                         0x164ec8: 0x164eda, 0x165302: 0x1652fc,
                         0x165320: 0x165334, 0x1639c6: 0x163950}
                if pc in skips:
                    self.mark(pc, size)
                    self.reset_log_skips.append({'from': hex(pc), 'resume': hex(skips[pc])})
                    self.jump(skips[pc])
                    return
                if pc == 0x1b7124:
                    self.mark(pc, size)
                    self.reset_log_skips.append({'interface': hex(pc), 'return_supplied': '0x0',
                                                'caller': hex(u.reg_read(UC_ARM_REG_LR)&~1)})
                    self.ret(0)
                    return
            super().hook(u, pc, size, data)

        def receipt(self, connected):
            return {**self.continuation_receipt(connected), 'service_before_reset': self.reset_before,
                    'remaining_boundary': self.next_resource,
                    'reset_call_entries': self.reset_entries,
                    'reset_diagnostic_regions_bypassed': self.reset_log_skips,
                    'graph_diagnostic_regions_bypassed': self.graph_log_skips,
                    'reset_source_hook_addresses': len(self.reset_seen)}
    return ResetReplay


def suite(blob, service, base):
    cls = replay_class(service, base)
    cases, seen = [], {}
    default_isolated = {'state': 0, 'enabled': 0, 'irq': 0}
    matrix = [
        ('connected_prior_irq_failure_then_disable_and_reset', {}, True, 0),
        ('connected_prior_cancel_success_then_disable_and_reset', {'cancel': 0}, True, 0),
        ('isolated_disabled_completed_trigger_reset', {'state': 3}, False, 0),
        ('unconfigured_reset_rejected', {'configured': 0}, False, 0xe00002e2),
        ('enabled_reset_rejected', {'state': 2, 'enabled': 1, 'irq': 1}, False, 0xe00002d5),
        ('uninitialized_selector_rejected', {'initialized': 0}, False, 0xe00002d5),
        ('selector_61_first_write_error', {'reset_error_at': 0x40}, False, ERROR),
        ('selector_62_second_write_error', {'reset_error_at': 0x3c}, False, ERROR),
        ('counter_first_word_error', {'reset_error_at': 0x10}, False, ERROR),
        ('counter_commit_mask_error', {'reset_error_at': 4}, False, ERROR),
        ('trigger_control_mask_error', {'reset_error_at': 0}, False, ERROR),
        ('final_time_second_word_error', {'reset_error_at': 8}, False, ERROR),
    ]
    expected_writes = [(0x40, 0, None), (0x38, 0, None), (0x44, 0, None),
                       (0x3c, 0, None), (0x10, 0, None), (0x14, 0, None),
                       (4, 8, 8), (0, 0, 0x1e), (0xc, 0, None), (8, 0, None)]
    for label, inputs, connected, expected in matrix:
        chosen = inputs if connected else {**default_isolated, **inputs}
        machine = cls(blob, **chosen)
        if connected:
            try:
                machine.advance_last_lp()
                raise AssertionError('Expected next audp disable boundary')
            except base.ReachedBoundary as exc:
                assert str(exc) == 'lower LRS service'  # Inherited exception label only.
            assert machine.lower_boundaries == [{'entry': '0x1670ac',
                'object': hex(base.AUDIO_SERVICE), 'argument1': '0x0',
                'body_executed': False, 'return_supplied': False}]
            assert machine.next_resource == [{'resource': 'audp', 'entry': '0x1670ac',
                'caller_return': '0x1388dc', 'object': hex(base.AUDIO_SERVICE),
                'object_kind': 'inherited named fixture handle', 'argument1': '0x0',
                'body_executed': False, 'return_supplied': False}]
            assert machine.state_attempts == ['pwrd']
            assert [v['child'] for v in machine.prechecks] == ['audp', 'lrs0', 'pmgr']
            assert [v['child'] for v in machine.child_calls] == ['lrs0', 'audp']
            assert [v['entry'] for v in machine.lower_dispatch] == ['0x128b84', '0x138800']
            assert all(v['operation'] == '0x6a' for v in machine.lower_dispatch)
            graph = machine.component_snapshot()
            assert (graph['current_C8'], graph['intermediate_C9']) == ('runn', 'pwrd')
            for name, current, aggregate, vote in (
                    ('lrs0', 'pwrd', 'pwrd', 'pwrd'),
                    ('audp', 'runn', 'pwrd', 'pwrd'),
                    ('pmgr', 'runn', 'runn', 'runn')):
                resource = graph['resources'][name]
                assert (resource['current_64'], resource['aggregate_target_65'],
                        resource['client_votes']['lrsM']) == (current, aggregate, vote)
            assert machine.r8(base.LP+0x10) == 5 and machine.r8(base.BT+0x10) == 16
            assert not any(m['type'] == '0x105' and m['recipient'] == 'lp_provider' for m in machine.messages)
            assert machine.snapshot() == machine.after_lower
            assert machine.snapshot()['state'] == ('idle' if inputs.get('cancel') == 0 else 'updt')
            assert [v['status'] for v in machine.service_returns] == [
                '0x0' if inputs.get('cancel') == 0 else '0xe00002bc', '0x0', '0x0']
            assert all(pc in machine.all_seen for pc in (0x128ce0, 0x128ce6, 0x128cee))
        else:
            assert machine.run(0x1670f6, (LRS, 0)) == expected, label
            assert machine.snapshot() == machine.tracker_before
            assert not machine.next_resource and not machine.lower_boundaries and not machine.graph_requests
        assert machine.service_returns[-1]['phase'] == 'lrs_reset'
        assert machine.service_returns[-1]['status'] == hex(expected), label
        assert machine.service_snapshot() == machine.reset_before, label
        ops = [v for v in machine.operations if v['phase'] == 'lrs_reset']
        writes = [v for v in ops if v['operation'].startswith('register')]
        actual = [(int(v['offset'], 0), v['value'], int(v['mask'], 0) if 'mask' in v else None)
                  for v in writes]
        if not expected:
            assert actual == expected_writes, label
            assert all(v['status'] == '0x0' for v in writes)
            assert all(pc in machine.reset_seen for pc in (0x1638a8, 0x1652a0,
                       0x162d04, 0x165042, 0x16534c, 0x165376))
        elif 'reset_error_at' in inputs:
            count = next(ix+1 for ix, row in enumerate(expected_writes)
                         if row[0] == inputs['reset_error_at'])
            assert actual == expected_writes[:count], label
            assert all(v['status'] == '0x0' for v in writes[:-1])
            assert writes[-1]['status'] == hex(ERROR)
        else:
            assert not writes
        guards = [v['enabled'] for v in ops if v['operation'] == 'guard_mode']
        assert guards[0] == 1 and guards[-1] == 0 and sum(guards) == len(guards)//2
        assert all(pc in machine.reset_seen for pc in (0x1670f6, 0x164dc0, 0x168300, 0x16834c))
        cases.append({'case': label, 'connected_last_lp': connected,
                      'fixture_inputs': chosen, 'reset_expected_status': hex(expected),
                      **machine.receipt(connected)})
        seen.update(machine.all_seen)
    return cases, seen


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
    service, base = load_baselines(a.evidence_root, spec)
    cases, seen = suite(blob, service, base)
    result = {'result': 'PASS', 'rkof_sha256': SHA, 'case_count': len(cases),
              'baseline_files': spec['baseline_files'],
              'execution_profile': 'Unicorn Cortex-A15 for UDIV; not a physical CPU claim',
              'coverage': service.coverage(seen, spec, a.evidence_root),
              'controlled_boundaries': spec['controlled_boundaries'], 'cases': cases}
    text = json.dumps(result, indent=2)+'\n'
    if a.out:
        a.out.write_text(text)
    else:
        print(text, end='')
    print('PASS:', len(cases), 'LRS reset/last-LP continuation fixtures')


if __name__ == '__main__':
    main()
