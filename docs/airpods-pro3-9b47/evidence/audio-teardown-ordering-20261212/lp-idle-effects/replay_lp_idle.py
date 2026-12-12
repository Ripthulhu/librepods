#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite 9B47 last-LP generic idle and resource-vote continuation.

No device I/O. Original properties, child prechecks, resource-vote aggregation,
transition ordering and selected LP completion execute. The sole-active-client
fixture stops before the lower LRS service body; it receives no invented success.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
PMGR, LRS0, AUDP = 0x2007e5a4, 0x2007e870, 0x2007ec10
COMPONENT_REGISTRY, REGISTRY_CONTEXT = 0x20186000, 0x20186400
LRS_SERVICE, AUDIO_SERVICE = 0x20187000, 0x20188000
SOURCE_ORDERS = 0x23c9e0
LOWER_BOUNDARIES = (0x1670ac, 0x1629a8, 0x162d04, 0x1670f6, 0x1d16f6)


def four(value):
    return int.from_bytes(value.encode('ascii'), 'big')


def fourname(value):
    return value.to_bytes(4, 'big').decode('ascii')


def extract(path, classes, extra=None):
    """Load only pinned imports, uppercase constants and named replay classes."""
    tree = ast.parse(path.read_text())
    nodes = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) or
             (isinstance(n, ast.Assign) and all(x.id.isupper() for t in n.targets
              for x in ast.walk(t) if isinstance(x, ast.Name))) or
             (isinstance(n, ast.ClassDef) and n.name in classes)]
    namespace = {**(extra or {}), '__file__': str(path)}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), path.name, 'exec'), namespace)
    return namespace


def load_baselines(evidence_root, spec):
    for relative, pin in spec['baseline_files'].items():
        assert hashlib.sha256((evidence_root/relative).read_bytes()).hexdigest() == pin, relative
    life = evidence_root/'audio-lifecycle-20261211'/'tracker'
    sys.path.insert(0, str(life.resolve()))
    subscriber = extract(evidence_root/'audio-ingress-20261212'/'clock-subscribers'/
                         'replay_clock_subscribers.py', {'SubscriberReplay'})
    bt = extract(evidence_root/'audio-start-targets-20261212'/'bt-completion'/
                 'replay_bt_completion.py', {'ReachedBoundary', 'CompletionReplay'}, subscriber)
    # The inherited scripts have no command-line suite execution in this loader.
    for key in ('CompletionReplay', 'ReachedBoundary', 'GRAPH_SEND', 'OWNER', 'OBJ',
                'OUT', 'REGS', 'END', 'STACK', 'LP', 'BT', 'SYNC', 'STREAM',
                'LP_HANDLE', 'ERROR'):
        globals()[key] = bt[key]
    from unicorn.arm_const import UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_PC
    globals().update(UC_ARM_REG_R2=UC_ARM_REG_R2, UC_ARM_REG_SP=UC_ARM_REG_SP,
                     UC_ARM_REG_PC=UC_ARM_REG_PC)


def replay_class():
    class IdleReplay(CompletionReplay):
        def __init__(self, blob, current='runn', held=False, cancel=0xe00002bc):
            self.all_seen, self.runtime_seen = {}, {}
            self.setup = True
            self.current, self.held = current, held
            self.state_attempts, self.prechecks, self.child_calls = [], [], []
            self.lower_dispatch, self.lower_boundaries = [], []
            self.native_graph_return = False
            self.generic_return_observations = []
            self.firmware_bytes = len(blob)
            super().__init__(blob, cancel_result=cancel, other_lp_client=False)
            # Original generic component/property/container constructors, with
            # the exact lrsM member layout and table inputs from bootstrap.
            self.property_map(OWNER+0x274, OWNER+0x51c, OWNER+0x29c, 39, OWNER+0x50c)
            self.run(0x15c3cc, (OWNER, OWNER+0x274, OWNER+0x5bc, OWNER+0x628))
            self.w32(OWNER, 0x23e1fc)
            self.run(0x124100, (OWNER+0x5bc, SOURCE_ORDERS+4))
            for container, table in ((OWNER+0x5e0, SOURCE_ORDERS),
                                     (OWNER+0x604, SOURCE_ORDERS+16)):
                self.run(0x124228, (container,))
                for offset in (4, 8, 12):
                    self.run(0x123fd0, (container, self.r32(table+offset)))
            self.run(0x12413a, (OWNER+0x628,))
            self.run(0x124154, (OWNER+0x628, 6, OWNER+0x5e0))
            self.run(0x124154, (OWNER+0x628, 110, OWNER+0x604))
            self.run(0x15b30c, (OWNER, four('lrsM'), four('lrsm')))
            self.run(0x15ade6, (OWNER+0x274, four(current)))
            self.run(0x15b1bc, (OWNER+0x274, four(current)))
            self.w8(OWNER+0x4c, 0)
            self.w8(OWNER+0x4d, 0)
            self.initialize_children()
            self.before_graph = None
            self.setup_instruction_hooks = self.steps
            self.setup = False

        def property_map(self, obj, buckets, nodes, count, descriptor):
            self.run(0x158dd4, (obj, buckets))
            for ix in range(count):
                self.run(0x158c8c, (nodes+16*ix,))
            # Bootstrap's fixed node pool fields, not an allocation-success stub.
            for at, value in ((obj+0x10, count), (obj+0x14, nodes),
                              (obj+0x18, descriptor), (descriptor, nodes),
                              (descriptor+4, count), (descriptor+8, 16),
                              (descriptor+12, 0xffff)):
                self.w32(at, value)

        def initialize_children(self):
            self.children = [
                ('pmgr', PMGR, 0x23daac, PMGR+0x120, PMGR+0x4c, 'pctr'),
                ('lrs0', LRS0, 0x23db64, LRS0+0x174, LRS0+0x100, 'lrsb'),
                ('audp', AUDP, 0x23dc14, AUDP+0xa8, AUDP+0x34, 'apll')]
            self.run(0x123f2c, (PMGR+0x120,))
            self.property_map(LRS0+0x174, LRS0+0x2fc, LRS0+0x19c, 21, LRS0+0x2ec)
            self.run(0x1244cc, (AUDP+0xa8,))
            self.w32(PMGR+0x4c, 0x23e560)
            self.w32(PMGR+0x50, PMGR+0x90)
            self.run(0x124428, (PMGR+0x90, PMGR+0xa8, PMGR+0xe4, 15))
            for ix in range(15):
                self.w32(PMGR+0x54+4*ix, four('undf'))
                self.run(0x12441c, (PMGR+0x90, self.r32(0x23c6c4+4*ix),
                                   PMGR+0x54+4*ix))
            for clients in (LRS0+0x100, AUDP+0x34):
                self.run(0x124484, (clients, 0x23c700))
            for name, obj, vt, properties, clients, kind in self.children:
                self.run(0x15c024, (obj, properties, clients))
                self.w32(obj, vt)
                self.run(0x15c054, (obj, four(name), four(kind), 0))
                self.w32(obj+0x24, four(self.current))
                self.run(0x15bf64, (properties, four(self.current)))
                # State/eligibility are selected fixtures, not a reconstruction
                # of the live graph. Property4 undf is the original constructor.
                for prop, value in ((0x1f4, 0), (4, four('undf'))):
                    node = self.run(0x158e64, (properties, prop))
                    self.run(0x158cb0, (node, value))
                table = self.r32(clients+4)
                for ix in range(self.r32(table+0xc)):
                    key = self.r32(self.r32(table)+4*ix)
                    pointer = self.r32(self.r32(table+4)+4*ix)
                    state = self.current if key == four('lrsM') else 'idle'
                    if self.held and key == four('anc0' if name == 'pmgr' else 'dl0l'):
                        state = 'runn'
                    self.w32(pointer, four(state))
            for obj, offset, value in ((LRS0, 0x40, four('pwrd')),
                                      (LRS0, 0x44, four('runn')),
                                      (LRS0, 0x38, 12288000), (LRS0, 0x3c, 1),
                                      (AUDP, 0x2c, four('pwrd')),
                                      (AUDP, 0x30, four('runn'))):
                self.w32(obj+offset, value)
            # Named fixture handles: no lower-service internals are seeded or run.
            self.w32(LRS0+0x28, LRS_SERVICE)
            self.w32(AUDP+0x28, AUDIO_SERVICE)
            # Original sorted-map operations on a finite registry containing
            # exactly the three source-installed child objects.
            self.w32(STACK, 0)
            self.w32(STACK+4, 0)
            self.run(0x15c3e4, (COMPONENT_REGISTRY, COMPONENT_REGISTRY+0x100,
                               COMPONENT_REGISTRY+0x200, 3))
            for name, obj, *_ in self.children:
                self.run(0x124154, (COMPONENT_REGISTRY, four(name), obj))
            self.w32(OWNER+0x10, REGISTRY_CONTEXT)
            self.w32(REGISTRY_CONTEXT+8, COMPONENT_REGISTRY)

        def property_value(self, owner, prop):
            properties = self.r32(owner+0xc)
            descriptor = self.r32(properties+0x18)
            nodes, count = self.r32(descriptor), self.r32(descriptor+4)
            matches = [nodes+16*ix for ix in range(count)
                       if self.r16(nodes+16*ix+4) == prop]
            assert len(matches) == 1, (hex(owner), prop, matches)
            node = matches[0]
            kind = self.r8(node)
            if kind == 0:
                return self.r32(node+8)
            if kind == 2:
                return self.r32(self.r32(node+8))
            assert kind == 1
            return bytes(self.uc.mem_read(self.r32(node+8), self.r16(node+2))).hex()

        def component_snapshot(self):
            result = {'current_C8': fourname(self.property_value(OWNER, 0xc8)),
                      'intermediate_C9': fourname(self.property_value(OWNER, 0xc9)),
                      'stored_request_CA': self.property_value(OWNER, 0xca),
                      'recovery_flag': self.r8(OWNER+0x4c), 'resources': {}}
            for name, obj, vt, properties, clients, kind in self.children:
                table = self.r32(clients+4)
                votes = {fourname(self.r32(self.r32(table)+4*ix)):
                         fourname(self.r32(self.r32(self.r32(table+4)+4*ix)))
                         for ix in range(self.r32(table+0xc))}
                result['resources'][name] = {
                    'current_64': fourname(self.property_value(obj, 0x64)),
                    'aggregate_target_65': fourname(self.property_value(obj, 0x65)),
                    'client_votes': votes}
            return result

        def hook(self, u, pc, size, data):
            if pc < self.firmware_bytes:
                self.all_seen[pc] = size
                if not self.setup:
                    self.runtime_seen[pc] = size
            if pc == GRAPH_SEND and u.reg_read(UC_ARM_REG_R2) == 0xca:
                component, prop, payload = [u.reg_read(r) for r in REGS[1:]]
                length = self.r32(u.reg_read(UC_ARM_REG_SP))
                assert (component, prop, length) == (four('lrsM'), 0xca, 40)
                raw = bytes(u.mem_read(payload, length))
                assert struct.unpack_from('<I', raw, 20)[0] == four('idle')
                self.graph_requests.append({'component': 'lrsM', 'property': hex(prop),
                    'bytes': raw.hex(), 'target_state': 'idle', 'executed': True})
                self.before_graph = self.component_snapshot()
                for register, value in zip(REGS, (OWNER, prop, payload, length)):
                    u.reg_write(register, value)
                self.jump(0x12c200)
                return
            if not self.setup:
                args = [u.reg_read(r) for r in REGS]
                if pc in (0x15aae6, 0x12c268) and self.graph_requests:
                    self.generic_return_observations.append({'at': hex(pc), 'return': hex(args[0])})
                if pc == 0x15b0c4:
                    assert args[0] == OWNER
                    self.state_attempts.append(fourname(args[1]))
                if pc in (0x15ba8c, 0x15bcb8):
                    name = next(n for n, obj, *_ in self.children if obj == args[0])
                    assert args[1] == four('lrsM')
                    record = {'child': name, 'requester': 'lrsM', 'state': fourname(args[2])}
                    (self.prechecks if pc == 0x15ba8c else self.child_calls).append(record)
                if pc in (0x128b84, 0x12d304, 0x138800):
                    self.lower_dispatch.append({'entry': hex(pc), 'object': hex(args[0]),
                                                'requester': fourname(args[1]),
                                                'operation': hex(args[2])})
                if pc in LOWER_BOUNDARIES:
                    self.lower_boundaries.append({'entry': hex(pc), 'object': hex(args[0]),
                        'argument1': hex(args[1]), 'body_executed': False,
                        'return_supplied': False})
                    self.boundaries.append('stopped_before_lower_LRS_service_body')
                    raise ReachedBoundary('lower LRS service')
            super().hook(u, pc, size, data)

        def advance_last_lp(self):
            self.start_last_bt()
            self.run(0x10ac20, (1, 0xffff, 0))
            assert self.deliver('bt_clock', 0x107)['state_after'] == 16
            assert self.deliver('lp_provider', 0x102)['state_after'] == 3
            assert self.deliver('lp_provider', 0x104)['state_after'] == 5
            assert self.callback(0x10c360) == 0
            assert self.generic_return_observations == [
                {'at': '0x15aae6', 'return': '0x0'}, {'at': '0x12c268', 'return': '0x0'}]
            self.native_graph_return = True

        def receipt(self):
            return {**super().receipt(), 'initial_component_state': self.current,
                'other_resource_clients_running': self.held,
                'setup_instruction_hooks': self.setup_instruction_hooks,
                'component_before_graph': self.before_graph,
                'component_after_graph': self.component_snapshot(),
                'state_attempts': self.state_attempts, 'child_prechecks': self.prechecks,
                'child_state_calls': self.child_calls, 'lower_resource_dispatch': self.lower_dispatch,
                'lower_service_boundaries': self.lower_boundaries,
                'native_graph_return': self.native_graph_return,
                'generic_return_observations': self.generic_return_observations,
                'source_hook_addresses_including_setup': len(self.all_seen),
                'source_hook_addresses_during_runtime': len(self.runtime_seen)}
    return IdleReplay


def suite(blob):
    cls = replay_class()
    cases, seen = [], {}
    for label, cancel in (('exclusive_resource_votes_cancel_failure', ERROR),
                          ('exclusive_resource_votes_cancel_success', 0)):
        machine = cls(blob, cancel=cancel)
        try:
            machine.advance_last_lp()
            raise AssertionError('Expected lower service boundary')
        except ReachedBoundary as exc:
            assert str(exc) == 'lower LRS service'
        result = machine.component_snapshot()
        assert machine.state_attempts == ['pwrd']
        assert [x['child'] for x in machine.prechecks] == ['audp', 'lrs0', 'pmgr']
        assert [x['child'] for x in machine.child_calls] == ['lrs0']
        assert result['current_C8'] == 'runn' and result['intermediate_C9'] == 'pwrd'
        assert result['resources']['lrs0']['client_votes']['lrsM'] == 'pwrd'
        assert result['resources']['lrs0']['aggregate_target_65'] == 'pwrd'
        assert result['resources']['lrs0']['current_64'] == 'runn'
        assert all(result['resources'][n]['client_votes']['lrsM'] == 'runn'
                   for n in ('audp', 'pmgr'))
        assert machine.lower_dispatch == [{'entry': '0x128b84', 'object': hex(LRS0),
                                           'requester': 'lrsM', 'operation': '0x6a'}]
        assert machine.lower_boundaries == [{'entry': '0x1670ac', 'object': hex(LRS_SERVICE),
            'argument1': '0x0', 'body_executed': False, 'return_supplied': False}]
        assert machine.r8(LP+0x10) == 5 and machine.r8(BT+0x10) == 16
        assert machine.r16(LP+0x44) == LP_HANDLE and machine.r8(LP+0x46) == 1
        assert not any(m['type'] == '0x105' and m['recipient'] == 'lp_provider'
                       for m in machine.messages)
        assert machine.snapshot() == machine.after_lower
        cases.append({'case': label, **machine.receipt()})
        seen.update(machine.all_seen)
    for label, current, held in (('already_idle_native_success', 'idle', False),
                                  ('other_resource_votes_hold_runn_native_success', 'runn', True)):
        machine = cls(blob, current=current, held=held)
        machine.advance_last_lp()
        assert machine.native_graph_return and not machine.lower_boundaries
        assert not machine.lower_dispatch
        assert machine.state_attempts == (['pwrd', 'pw1 ', 'pw0 ', 'idle'] if held else [])
        if held:
            assert [x['child'] for x in machine.prechecks] == ['audp', 'lrs0', 'pmgr']*4
            assert [x['child'] for x in machine.child_calls] == ['lrs0', 'audp', 'pmgr']*4
        result = machine.component_snapshot()
        assert result['current_C8'] == result['intermediate_C9'] == 'idle'
        for name, resource in result['resources'].items():
            assert resource['client_votes']['lrsM'] == 'idle'
            assert resource['current_64'] == resource['aggregate_target_65'] == ('runn' if held else 'idle')
        assert machine.deliver('lp_provider', 0x105)['state_after'] == 0
        assert machine.r16(LP+0x44) == 0xffff and machine.r8(BT+0x10) == 16
        assert machine.new_notifications == [{'namespace': '0x4c50', 'code': 0,
                                               'handle_or_provider': hex(LP_HANDLE)}]
        assert len([m for m in machine.messages if m['recipient'] == 'bt_clock'
                    and m['type'] == '0x109' and not m['delivered']]) == 1
        assert not machine.st_consumers and not machine.app_events
        assert machine.snapshot() == machine.after_lower and machine.snapshot()['state'] == 'updt'
        cases.append({'case': label, **machine.receipt()})
        seen.update(machine.all_seen)
    return cases, seen


def coverage(seen, spec, evidence_root):
    intervals = [(int(r['start'], 0), int(r['end_exclusive'], 0)) for r in spec['regions']
                 if r['kind'] == 'code']
    baseline = []
    for relative in spec['baseline_files']:
        if relative.endswith('proof-spec.json'):
            other = json.loads((evidence_root/relative).read_text())
            for r in other['regions']:
                if r.get('kind', 'code') == 'code':
                    baseline.append((int(r['start'], 0), int(r['end_exclusive'], 0)))
    within = lambda pc, size, rs: any(a <= pc and pc+size <= z for a, z in rs)
    local = [pc for pc, size in seen.items() if within(pc, size, intervals)]
    inherited = [pc for pc, size in seen.items() if pc not in local and within(pc, size, baseline)]
    missing = [pc for pc in seen if pc not in local and pc not in inherited]
    assert not missing, [hex(pc) for pc in missing]
    return {'source_hook_addresses': len(seen), 'local_region_covered': len(local),
            'pinned_baseline_region_covered': len(inherited), 'uncovered': len(missing),
            'note': 'Hook coverage includes setup and intercepted source entry instructions; it is not an instruction-retirement count.'}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--evidence-root', type=Path, default=HERE.parents[1])
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    assert __debug__, 'Run without -O/-OO; assertions are required.'
    blob = args.rkof.read_bytes()
    assert len(blob) == SIZE and hashlib.sha256(blob).hexdigest() == SHA
    spec = json.loads((HERE/'proof-spec.json').read_text())
    load_baselines(args.evidence_root, spec)
    cases, seen = suite(blob)
    result = {'result': 'PASS', 'rkof_sha256': SHA, 'case_count': len(cases),
              'baseline_files': spec['baseline_files'], 'coverage': coverage(seen, spec, args.evidence_root),
              'controlled_boundaries': spec['controlled_boundaries'], 'cases': cases}
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    else:
        print(encoded, end='')
    print('PASS:', len(cases), 'last-LP generic-idle/resource-vote fixtures')


if __name__ == '__main__':
    main()
