#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary audp disable after the last-LP LRS reset.

No device or network I/O. Source-resolved PLL slot30 executes without replacing
its return. The connected graph stops before the next unbound pmgr native body.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_R1

HERE = Path(__file__).resolve().parent
BASELINE = 'audio-reset-pll-notifications-20261212/lrs-reset/replay_lrs_reset.py'
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
PLL, GUARD, BUS = 0x2001126c, 0x20011260, 0x2000e798


def load_baselines(evidence_root, spec):
    for relative, pin in spec['baseline_files'].items():
        assert hashlib.sha256((evidence_root/relative).read_bytes()).hexdigest() == pin, relative
    path = evidence_root/BASELINE
    loader = importlib.util.spec_from_file_location('pinned_lrs_reset', path)
    reset = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(reset)
    service, base = reset.load_baselines(evidence_root, json.loads(path.with_name('proof-spec.json').read_text()))
    return reset, service, base


def replay_class(reset, service, base):
    parent = reset.replay_class(service, base)

    class AudpReplay(parent):
        def __init__(self, blob, pll_enabled=1, **inputs):
            self.audp_entries, self.audp_returns, self.audp_log_skips = [], [], []
            self.audp_seen, self.audp_graph_seen = {}, {}
            self.next_native, self.after_audp = [], None
            super().__init__(blob, **inputs)
            # Source constructor/boot identities. Full constructor registration
            # is not replayed. Saved arithmetic fields use the already-published
            # nominal initialized PLL control as an explicit compatible seed.
            for at, value in ((base.AUDP+0x28, PLL), (PLL, 0x242158),
                (PLL+8, base.four('apll')), (PLL+12, base.four('apll')),
                (PLL+0x1c, GUARD), (PLL+0x20, 40000000), (PLL+0x3c, BUS),
                (GUARD, service.GUARD_VT)):
                self.w32(at, value)
            self.w8(PLL+0x10, 1)
            self.w8(PLL+0x11, pll_enabled)
            for off, value in ((0x24, 8.000000093488779e-7), (0x28, 12288000.0),
                               (0x2c, 9.830400466918945), (0x34, -0.1696000099182129)):
                self.uc.mem_write(PLL+off, struct.pack('<f', value))
            self.uc.mem_write(PLL+0x30, bytes((2, 16, 10)))
            self.w8(PLL+0x38, 1)
            self.audp_before = self.pll_snapshot()

        def pll_snapshot(self):
            return {'object': hex(PLL), 'vtable': hex(self.r32(PLL)),
                    'guard': hex(self.r32(PLL+0x1c)), 'register_bus': hex(self.r32(PLL+0x3c)),
                    'enabled_11': self.r8(PLL+0x11), 'changed_38': self.r8(PLL+0x38),
                    'saved_arithmetic_20_3b': bytes(self.uc.mem_read(PLL+0x20, 0x1c)).hex()}

        def finish_phase(self, pc):
            if self.phase == 'audp_disable':
                self.audp_returns.append({'at': hex(pc),
                    'status': hex(self.uc.reg_read(UC_ARM_REG_R0)), 'pll': self.pll_snapshot()})
                self.phase = None
                self.after_audp = self.pll_snapshot()
            else:
                super().finish_phase(pc)

        def hook(self, u, pc, size, data):
            args = [u.reg_read(r) for r in base.REGS]
            if not self.phase and pc == 0x1670ac and args[0] == PLL:
                self.phase, self.phase_return = 'audp_disable', u.reg_read(UC_ARM_REG_LR)&~1
                assert args[1] == 0
                self.audp_entries.append({'entry': hex(pc), 'object': hex(args[0]),
                    'argument1': args[1], 'caller_return': hex(self.phase_return),
                    'pll': self.pll_snapshot()})
            if self.phase == 'audp_disable' and pc != self.phase_return:
                if pc < self.firmware_bytes:
                    self.audp_seen[pc] = size
                if pc == service.GUARD_INTERFACE:
                    self.mark(pc, size)
                    assert args[0] == GUARD and args[1] in (0, 1)
                    self.operations.append({'phase': self.phase, 'operation': 'guard_mode',
                        'object': hex(GUARD), 'enabled': args[1], 'status': '0x0'})
                    self.ret(0)
                    return
                if pc in (0x161f08, 0x166148, 0x166196, 0x1661e8, 0x166270):
                    raise AssertionError(('Unexpected PLL reset/register operation', hex(pc)))
            if self.after_audp is not None and not self.phase:
                if pc < self.firmware_bytes:
                    self.audp_graph_seen[pc] = size
                skips = {0x1388e0: 0x1388fe}
                if pc in skips:
                    self.mark(pc, size)
                    self.audp_log_skips.append({'from': hex(pc), 'resume': hex(skips[pc])})
                    self.jump(skips[pc])
                    return
                if pc == 0x1b7124 and (u.reg_read(UC_ARM_REG_LR)&~1) == 0x138906:
                    self.mark(pc, size)
                    self.audp_log_skips.append({'interface': hex(pc),
                        'caller': hex(u.reg_read(UC_ARM_REG_LR)&~1), 'return_supplied': '0x0'})
                    self.ret(0)
                    return
                if pc == 0x12d304:
                    self.mark(pc, size)
                    assert args[0] == base.PMGR
                    self.next_native.append({'resource': 'pmgr', 'entry': hex(pc),
                        'object': hex(args[0]), 'requester': base.fourname(args[1]),
                        'operation': hex(args[2]), 'caller_return': hex(u.reg_read(UC_ARM_REG_LR)&~1),
                        'body_executed': False, 'return_supplied': False})
                    raise base.ReachedBoundary('pmgr native operation')
            super().hook(u, pc, size, data)

        def receipt(self, connected):
            return {**super().receipt(connected), 'remaining_boundary': self.next_native,
                    'pll_before': self.audp_before, 'pll_after': self.pll_snapshot(),
                    'audp_disable_entries': self.audp_entries, 'audp_disable_returns': self.audp_returns,
                    'audp_diagnostic_regions_bypassed': self.audp_log_skips,
                    'audp_source_hook_addresses': len(self.audp_seen),
                    'post_audp_source_hook_addresses': len(self.audp_graph_seen)}
    return AudpReplay


def suite(blob, reset, service, base):
    cls = replay_class(reset, service, base)
    cases, seen = [], {}
    matrix = [('connected_prior_cancel_error', {}, True),
              ('connected_prior_cancel_success', {'cancel': 0}, True),
              ('isolated_enabled_pll_disable', {}, False),
              ('isolated_already_disabled_pll_disable', {'pll_enabled': 0}, False)]
    for label, inputs, connected in matrix:
        m = cls(blob, **inputs)
        if connected:
            try:
                m.advance_last_lp()
                raise AssertionError('Expected next pmgr native operation boundary')
            except base.ReachedBoundary as exc:
                assert str(exc) == 'pmgr native operation'
            assert m.state_attempts == ['pwrd']
            assert [v['child'] for v in m.prechecks] == ['audp', 'lrs0', 'pmgr']
            assert [v['child'] for v in m.child_calls] == ['lrs0', 'audp', 'pmgr']
            assert m.snapshot() == m.after_lower
            assert m.snapshot()['state'] == ('idle' if inputs.get('cancel') == 0 else 'updt')
            assert m.r8(base.LP+0x10) == 5 and m.r8(base.BT+0x10) == 16
            assert not any(v['type'] == '0x105' and v['recipient'] == 'lp_provider' for v in m.messages)
            assert m.next_native and not m.lower_boundaries
            graph = m.component_snapshot()
            assert (graph['current_C8'], graph['intermediate_C9']) == ('runn', 'pwrd')
            for name in ('lrs0', 'audp'):
                r = graph['resources'][name]
                assert (r['current_64'], r['aggregate_target_65'], r['client_votes']['lrsM']) == ('pwrd',)*3
            r = graph['resources']['pmgr']
            assert (r['current_64'], r['aggregate_target_65'], r['client_votes']['lrsM']) == ('runn','pwrd','pwrd')
            assert all(pc in m.all_seen for pc in (0x1388fe, 0x138912, 0x13894c))
        else:
            assert m.run(0x1670ac, (PLL, 0)) == 0
            assert not m.next_native and not m.graph_requests
            assert m.snapshot() == m.tracker_before
        assert len(m.audp_entries) == len(m.audp_returns) == 1
        assert m.audp_returns[0]['status'] == '0x0'
        assert m.pll_snapshot() == {**m.audp_before, 'enabled_11': 0}
        assert all(pc in m.audp_seen for pc in (0x1670ac, 0x166ea8, 0x166eaa, 0x1670e4))
        assert 0x161f08 not in m.all_seen
        ops = [v for v in m.operations if v['phase'] == 'audp_disable']
        assert [(v['operation'],v['enabled']) for v in ops] == [('guard_mode',1),('guard_mode',0)]
        cases.append({'case': label, 'connected_last_lp': connected,
                      'fixture_inputs': inputs, **m.receipt(connected)})
        seen.update(m.all_seen)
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
    reset, service, base = load_baselines(a.evidence_root, spec)
    cases, seen = suite(blob, reset, service, base)
    result = {'result': 'PASS', 'rkof_sha256': SHA, 'case_count': len(cases),
              'baseline_files': spec['baseline_files'],
              'coverage': service.coverage(seen, spec, a.evidence_root),
              'controlled_boundaries': spec['controlled_boundaries'], 'cases': cases}
    encoded = json.dumps(result, indent=2)+'\n'
    if a.out:
        a.out.write_text(encoded)
    else:
        print(encoded, end='')
    print('PASS:', len(cases), 'ordinary audp PLL-disable fixtures')


if __name__ == '__main__':
    main()
