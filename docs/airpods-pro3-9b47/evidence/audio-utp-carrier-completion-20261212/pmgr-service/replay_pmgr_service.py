#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary pmgr stage6a and graph-pwrd continuation.

No device or network I/O. Original pmgr and generic resource instructions
execute. Connected cases stop before the next LRS configuration-removal body.
No lower power-service success, configuration return or completion is supplied.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_PC

HERE = Path(__file__).resolve().parent
BASELINE = 'audio-channel-credit-disable-20261212/audp-service/replay_audp_service.py'
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
POWER_LIST = 0x20115f60
POWER_OBJECTS = (0x2000e7d4, 0x2000e818, 0x2000e85c, 0x2000e8a0)
CHANGE_FLAG = 0x20195000


def load_baselines(evidence_root, spec):
    for relative, pin in spec['baseline_files'].items():
        assert hashlib.sha256((evidence_root/relative).read_bytes()).hexdigest() == pin, relative
    path = evidence_root/BASELINE
    loader = importlib.util.spec_from_file_location('pinned_audp_service', path)
    audp = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(audp)
    reset, service, base = audp.load_baselines(evidence_root, json.loads(path.with_name('proof-spec.json').read_text()))
    return audp, reset, service, base


def replay_class(audp, reset, service, base):
    parent = audp.replay_class(reset, service, base)

    class PmgrReplay(parent):
        def __init__(self, blob, **inputs):
            self.pmgr_entries, self.pmgr_returns, self.configuration_boundary = [], [], []
            self.pmgr_seen, self.after_pmgr_seen = {}, {}
            self.pmgr_change_pointer = 0
            super().__init__(blob, **inputs)
            # Source bootstrap installs this count, list location and order.
            # The objects' internals are deliberately not seeded: op0x6a must
            # not call them. Their enable/disable operations remain unexecuted.
            self.w32(base.PMGR+0x28, len(POWER_OBJECTS))
            self.w32(base.PMGR+0x2c, POWER_LIST)
            for index, obj in enumerate(POWER_OBJECTS):
                self.w32(POWER_LIST+4*index, obj)
            self.pmgr_binding_before = self.power_binding()

        def power_binding(self):
            return {'resource': hex(base.PMGR), 'count_28': self.r32(base.PMGR+0x28),
                    'list_2c': hex(self.r32(base.PMGR+0x2c)),
                    'objects_in_source_order': [hex(self.r32(POWER_LIST+4*index))
                                                for index in range(len(POWER_OBJECTS))]}

        def finish_phase(self, pc):
            if self.phase == 'pmgr_native':
                self.pmgr_returns.append({'at': hex(pc),
                    'status': hex(self.uc.reg_read(UC_ARM_REG_R0)),
                    'change_flag': self.r8(self.pmgr_change_pointer),
                    'component': self.component_snapshot()})
                self.phase = None
            else:
                super().finish_phase(pc)

        def hook(self, u, pc, size, data):
            args = [u.reg_read(r) for r in base.REGS]
            if not self.phase and pc == 0x12d304:
                assert args[0] == base.PMGR and args[1] == base.four('lrsM')
                assert args[2] == 0x6a and args[3] != 0
                self.phase, self.phase_return = 'pmgr_native', u.reg_read(UC_ARM_REG_LR)&~1
                self.pmgr_change_pointer = args[3]
                self.pmgr_entries.append({'entry': hex(pc), 'object': hex(args[0]),
                    'requester': base.fourname(args[1]), 'operation': hex(args[2]),
                    'caller_return': hex(self.phase_return), 'change_flag': self.r8(args[3]),
                    'component': self.component_snapshot()})
                self.lower_dispatch.append({'entry': hex(pc), 'object': hex(args[0]),
                    'requester': base.fourname(args[1]), 'operation': hex(args[2])})
            if self.phase == 'pmgr_native' and pc != self.phase_return:
                if pc < self.firmware_bytes:
                    self.pmgr_seen[pc] = size
                if pc in (0x1670ac, 0x15eab8, 0x12d518):
                    raise AssertionError(('Operation6a must not invoke power/state services', hex(pc)))
            if self.pmgr_returns and not self.phase:
                if pc < self.firmware_bytes:
                    self.after_pmgr_seen[pc] = size
                if pc == 0x1629a8:
                    self.mark(pc, size)
                    assert args[0] == service.LRS and args[1] == 0
                    self.configuration_boundary.append({'resource': 'lrs0',
                        'entry': hex(pc), 'object': hex(args[0]), 'requested_configuration': args[1],
                        'caller_return': hex(u.reg_read(UC_ARM_REG_LR)&~1),
                        'configuration_20_24_28': [self.r32(service.LRS+off) for off in (0x20,0x24,0x28)],
                        'enabled_11': self.r8(service.LRS+0x11),
                        'initialized_3d': self.r8(service.LRS+0x3d),
                        'body_executed': False, 'return_supplied': False})
                    raise base.ReachedBoundary('LRS configuration removal')
            super().hook(u, pc, size, data)

        def receipt(self, connected):
            return {**super().receipt(connected), 'remaining_boundary': self.configuration_boundary,
                    'pmgr_source_binding_before': self.pmgr_binding_before,
                    'pmgr_source_binding_after': self.power_binding(),
                    'pmgr_native_entries': self.pmgr_entries, 'pmgr_native_returns': self.pmgr_returns,
                    'pmgr_source_hook_addresses': len(self.pmgr_seen),
                    'post_pmgr_source_hook_addresses': len(self.after_pmgr_seen)}
    return PmgrReplay


def suite(blob, audp, reset, service, base):
    cls = replay_class(audp, reset, service, base)
    cases, seen = [], {}
    for label, inputs in (('connected_prior_cancel_error', {}),
                          ('connected_prior_cancel_success', {'cancel': 0})):
        m = cls(blob, **inputs)
        try:
            m.advance_last_lp()
            raise AssertionError('Expected LRS configuration-removal boundary')
        except base.ReachedBoundary as exc:
            assert str(exc) == 'LRS configuration removal'
        assert m.state_attempts == ['pwrd', 'pw1 ']
        assert [v['child'] for v in m.prechecks] == ['audp', 'lrs0', 'pmgr']*2
        assert [(v['child'],v['state']) for v in m.child_calls] == [
            ('lrs0','pwrd'), ('audp','pwrd'), ('pmgr','pwrd'), ('lrs0','pw1 ')]
        assert m.snapshot() == m.after_lower
        assert m.snapshot()['state'] == ('idle' if inputs.get('cancel') == 0 else 'updt')
        assert m.r8(base.LP+0x10) == 5 and m.r8(base.BT+0x10) == 16
        assert not any(v['type'] == '0x105' and v['recipient'] == 'lp_provider' for v in m.messages)
        assert not m.next_native and not m.lower_boundaries
        assert m.configuration_boundary == [{'resource':'lrs0', 'entry':'0x1629a8',
            'object':hex(service.LRS), 'requested_configuration':0, 'caller_return':'0x128d08',
            'configuration_20_24_28':[1,12288000,1], 'enabled_11':0, 'initialized_3d':1,
            'body_executed':False, 'return_supplied':False}]
        graph = m.component_snapshot()
        assert (graph['current_C8'], graph['intermediate_C9']) == ('pwrd','pw1 ')
        for name in ('audp','pmgr'):
            r = graph['resources'][name]
            assert (r['current_64'],r['aggregate_target_65'],r['client_votes']['lrsM']) == ('pwrd',)*3
        r = graph['resources']['lrs0']
        assert (r['current_64'],r['aggregate_target_65'],r['client_votes']['lrsM']) == ('pwrd','pw1 ','pw1 ')
        assert m.pll_snapshot() == {**m.audp_before,'enabled_11':0}
        check_native(m)
        cases.append({'case':label, 'connected_last_lp':True, 'fixture_inputs':inputs,
                      **m.receipt(True)})
        seen.update(m.all_seen)

    # A valid independent caller supplies writable change-flag storage, matching
    # the connected caller's stack-byte argument. Native code must not receive
    # a null output pointer. The repeat request tests original no-change routing.
    m = cls(blob)
    m.w8(CHANGE_FLAG, 1)
    first = m.run(0x15bcb8, (base.PMGR,base.four('lrsM'),base.four('pwrd'),CHANGE_FLAG))
    first_flag, first_graph = m.r8(CHANGE_FLAG), m.component_snapshot()
    assert first == 0 and first_flag == 0
    check_native(m)
    m.w8(CHANGE_FLAG, 1)
    second = m.run(0x15bcb8, (base.PMGR,base.four('lrsM'),base.four('pwrd'),CHANGE_FLAG))
    assert second == 0 and m.r8(CHANGE_FLAG) == 0 and m.component_snapshot() == first_graph
    assert len(m.pmgr_entries) == len(m.pmgr_returns) == 1
    assert not m.configuration_boundary and not m.graph_requests
    assert m.snapshot() == m.tracker_before
    cases.append({'case':'isolated_pmgr_pwrd_request_then_repeat', 'connected_last_lp':False,
        'fixture_inputs':{'requester':'lrsM','requested_state':'pwrd','change_flag_initial':1},
        'first_return':hex(first), 'first_change_flag':first_flag,
        'repeat_return':hex(second), 'repeat_change_flag':m.r8(CHANGE_FLAG),
        'repeat_did_not_reenter_pmgr_native':True, **m.receipt(False)})
    seen.update(m.all_seen)
    return cases, seen


def check_native(m):
    assert len(m.pmgr_entries) == len(m.pmgr_returns) == 1
    assert m.pmgr_entries[0]['operation'] == '0x6a'
    assert m.pmgr_returns[0]['status'] == '0x0' and m.pmgr_returns[0]['change_flag'] == 0
    assert m.power_binding() == m.pmgr_binding_before
    assert all(pc in m.pmgr_seen for pc in (0x12d304,0x12d312,0x12d316,0x12d408,0x12d416,0x15bf18))
    assert not any(pc in m.pmgr_seen for pc in (0x12d31c,0x12d34c,0x12d37c,0x12d3b8,0x1670ac))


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
    audp, reset, service, base = load_baselines(a.evidence_root, spec)
    cases, seen = suite(blob,audp,reset,service,base)
    result = {'result':'PASS', 'rkof_sha256':SHA, 'case_count':len(cases),
              'baseline_files':spec['baseline_files'],
              'coverage':service.coverage(seen,spec,a.evidence_root),
              'controlled_boundaries':spec['controlled_boundaries'], 'cases':cases}
    encoded = json.dumps(result,indent=2)+'\n'
    if a.out:
        a.out.write_text(encoded)
    else:
        print(encoded,end='')
    print('PASS:',len(cases),'pmgr stage6a / graph-pwrd fixtures')


if __name__ == '__main__':
    main()
