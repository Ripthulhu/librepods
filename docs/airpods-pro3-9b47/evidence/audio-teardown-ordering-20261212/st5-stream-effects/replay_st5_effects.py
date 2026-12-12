#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Original 9B47 ST5 application-context retirement and notification replay.

Extends the hash-pinned Bluetooth-completion fixture. It executes lower A2DP/HFP
API bodies and app receiver, stopping policy delivery at its queue. The final
analytics interface is recorded with a controlled return. No device I/O.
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
PINS = {
    'completion': ('audio-start-targets-20261212/bt-completion/replay_bt_completion.py', 'fadc27b49f1bfa43f34d78775dee6e1cb604d93dd1049e5de9d921cc0c9b3a69'),
    'subscribers': ('audio-ingress-20261212/clock-subscribers/replay_clock_subscribers.py', '01dfc7b0fcd8f978b28d2b6f806aa1844dda49746b7356ce16aacd85e6474fab'),
    'routing': ('audio-lifecycle-20261211/tracker/replay_routing.py', '1803c84d832acb4d9cb22179029c317a34159426907cd30bcbcef07b73ea49a4'),
    'lifecycle': ('audio-lifecycle-20261211/tracker/replay_lifecycle.py', '71262318f94d308959321c45b183e15bcd4ed2b9007e00a3bb46cf10a3aadc6e'),
}
APP, APP_LIST, APP_NODE, A2DP_CONTEXT = 0x20190000, 0x20190100, 0x20190200, 0x20190300
HFP_APP, HFP_LIST, HFP_NODE, HFP_CONTEXT = 0x20191000, 0x20191100, 0x20191200, 0x20191300
EXPORTER, EXPORT_VT, EXPORT_ENTRY = 0x20191400, 0x20191500, 0x2e0600
MANAGER = 0x200ce9d0


def require(value, label):
    if not value:
        raise AssertionError(label)


def declarations(tree, class_names):
    return [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)) or
            (isinstance(n, ast.Assign) and all(x.id.isupper() for t in n.targets
             for x in ast.walk(t) if isinstance(x, ast.Name))) or
            (isinstance(n, ast.ClassDef) and n.name in class_names)]


def load_baselines(evidence=None):
    if evidence is None:
        evidence = next((p for p in HERE.parents if (p/PINS['completion'][0]).is_file()), None)
    if evidence is None:
        raise FileNotFoundError('Supply --evidence-root')
    for label, (relative, sha) in PINS.items():
        require(hashlib.sha256((evidence/relative).read_bytes()).hexdigest() == sha, label+' identity')
    sys.dont_write_bytecode = True
    sys.path.insert(0, str((evidence/PINS['lifecycle'][0]).parent))
    path = evidence/PINS['subscribers'][0]
    namespace = {'__file__': str(path), '__name__': 'pinned_st5_subscribers'}
    exec(compile(ast.Module(body=declarations(ast.parse(path.read_text()), {'SubscriberReplay'}),
                           type_ignores=[]), 'pinned_st5_subscribers', 'exec'), namespace)
    path = evidence/PINS['completion'][0]
    namespace['__file__'] = str(path)
    exec(compile(ast.Module(body=declarations(ast.parse(path.read_text()), {'ReachedBoundary', 'CompletionReplay'}),
                           type_ignores=[]), 'pinned_st5_completion', 'exec'), namespace)
    return namespace


def replay_type(b):
    CompletionReplay = b['CompletionReplay']
    REGS, STREAM, QUEUE, MESSAGE, SEND = [b[k] for k in ('REGS','STREAM','QUEUE','MESSAGE','SEND')]
    from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_SP
    b['NAMES'][MANAGER] = 'app_policy_manager'

    class Replay(CompletionReplay):
        def __init__(self, firmware, *, kind=2, match=True, ready=True, audio_state=4, cancel_result=None):
            self.coverage, self.executed_coverage, self.controlled_entries = {}, {}, set()
            self.executed_api_entries, self.app_records, self.analytics = [], [], []
            self.context_kind = kind
            super().__init__(firmware, cancel_result=b['ERROR'] if cancel_result is None else cancel_result)
            self.w32(0x20114570+0x3c, APP)
            self.w32(APP+0xc, APP_LIST)
            self.w32(APP_LIST+8, APP_NODE)
            self.w32(APP_NODE, A2DP_CONTEXT)
            self.w32(APP_NODE+4, 0)
            self.w32(0x20114570+0x60, HFP_APP)
            self.w32(HFP_APP+0x1c, HFP_LIST)
            self.w32(HFP_LIST+8, HFP_NODE)
            self.w32(HFP_NODE, HFP_CONTEXT)
            self.w32(HFP_NODE+4, 0)
            self.uc.mem_write(A2DP_CONTEXT, bytes([0xa5])*0x70)
            self.uc.mem_write(HFP_CONTEXT, bytes([0x5a])*0x30)
            self.w16(A2DP_CONTEXT+0x60, 0x55aa if match else 0x55ab)
            self.w8(A2DP_CONTEXT+0x5e, audio_state)
            self.w32(HFP_CONTEXT+0x1c, 0xa5a50000 | (0x55aa if match else 0x55ab))
            self.w8(HFP_CONTEXT+0x1a, audio_state)
            self.w32(0x200523f8+0x18, int(ready))
            self.w32(0x20114668+0x34, 1)
            self.w32(0x201148d4+0x38, MANAGER)
            self.w32(MANAGER+0x1c, QUEUE)
            self.w32(0x20116ae8+0x58, EXPORTER)
            self.w32(EXPORTER, EXPORT_VT)
            self.w32(EXPORT_VT+0xc, EXPORT_ENTRY|1)
            if kind == 1:
                self.w32(STREAM, 0x238090)
            self.api_before = self.application_snapshot()

        def application_snapshot(self):
            return {'a2dp_context_hex': bytes(self.uc.mem_read(A2DP_CONTEXT, 0x70)).hex(),
                    'a2dp_audio_state': self.r8(A2DP_CONTEXT+0x5e),
                    'a2dp_stream_id': hex(self.r16(A2DP_CONTEXT+0x60)),
                    'hfp_context_hex': bytes(self.uc.mem_read(HFP_CONTEXT, 0x30)).hex(),
                    'hfp_audio_state': self.r8(HFP_CONTEXT+0x1a),
                    'hfp_stream_word': hex(self.r32(HFP_CONTEXT+0x1c))}

        def hook(self, u, pc, size, data):
            self.coverage[pc] = size
            self.handle_hook(u, pc, size, data)
            from unicorn.arm_const import UC_ARM_REG_PC
            if u.reg_read(UC_ARM_REG_PC) == pc:
                self.executed_coverage[pc] = size
            else:
                self.controlled_entries.add(pc)

        def handle_hook(self, u, pc, size, data):
            if pc in (0x789f4, 0x7d4ec):
                self.visited.add(pc)
                self.steps += 1
                args = [u.reg_read(r) for r in REGS]
                require(args == [0x55aa, 1, 0, 0], 'Actual ST5 lower API arguments')
                self.lower_stream_calls.append({'entry': hex(pc), 'args': [hex(v) for v in args], 'body_executed': True})
                self.executed_api_entries.append(pc)
                return
            if pc == 0x8f988:
                self.visited.add(pc)
                self.steps += 1
                record = u.reg_read(UC_ARM_REG_R0)
                self.app_events.append({'event': self.r32(record), 'stream_id': hex(self.r16(record+4))})
                self.app_records.append({'bytes': bytes(u.mem_read(record, 12)).hex(),
                                         'application_contexts': self.application_snapshot()})
                return
            if pc in (0x418ac, 0x41990, 0xdf86c):
                self.ret(0)
                return
            if pc == 0x87d70:
                require(u.reg_read(UC_ARM_REG_R0) == 16, 'App receiver allocates 16-byte message')
                self.allocation_count += 1
                address = MESSAGE+0x40*self.allocation_count
                u.mem_write(address, bytes(0x40))
                self.ret(address)
                return
            if pc == EXPORT_ENTRY:
                obj, record, length, fourth = [u.reg_read(r) for r in REGS]
                require(obj == EXPORTER and length == 16, 'App receiver analytics record shape')
                self.analytics.append({'namespace': hex(self.r16(record)),
                                       'bytes': bytes(u.mem_read(record, length)).hex(),
                                       'fourth_argument': hex(fourth), 'controlled_return': 0})
                self.ret(0)
                return
            super().hook(u, pc, size, data)

        def finish_selected(self, connected):
            if connected:
                self.start_last_bt()
                self.run(0x10ac20, (1, 0xffff, 0))
                require(self.deliver('bt_clock', 0x107)['state_after'] == 16, 'BT completion waits for LP')
                require(self.deliver('lp_provider', 0x102)['state_after'] == 3, 'Another LP client remains')
                require(self.deliver('bt_clock', 0x109)['state_after'] == 0, 'BT final completion')
                require(self.deliver('sync', 0x117)['state_after'] == 109, 'Sync completion')
                require(self.deliver('stream', 0x126)['state_after'] == 40, 'Shared stream ST5')
            else:
                self.after_lower = self.snapshot()
                self.run(0x1044b4, (b['ST_PUBLISHER'], 5, 0x55aa))
            require(self.callback(0x10ed00) == 0, 'Original audio-manager callback returns')
            require(len(self.executed_api_entries) == 1, 'One selected lower API body executes')
            require(self.snapshot() == self.after_lower, 'Checked tracker snapshot unchanged by selected consumers')
            require(bytes(self.uc.mem_read(b['METRICS']+0x24,72)) == self.metrics_before, 'Metrics cache unchanged')

    return Replay


def suite(b, firmware):
    Replay = replay_type(b)
    cases, coverage, controlled = [], {}, set()
    fixtures = [
        ('a2dp_connected_cancel_failure', 2, True, True, 4, True, b['ERROR']),
        ('a2dp_connected_cancel_success', 2, True, True, 4, True, 0),
        ('a2dp_unexpected_audio_state_still_clears', 2, True, True, 2, False, b['ERROR']),
        ('a2dp_stream_id_mismatch_keeps_context', 2, False, True, 4, False, b['ERROR']),
        ('a2dp_lower_api_not_ready_keeps_context', 2, True, False, 4, False, b['ERROR']),
        ('hfp_selected_st5_clears_full_stream_word', 1, True, True, 4, False, b['ERROR']),
        ('hfp_stream_id_mismatch_keeps_context', 1, False, True, 4, False, b['ERROR']),
        ('hfp_lower_api_not_ready_keeps_context', 1, True, False, 4, False, b['ERROR']),
    ]
    for name, kind, match, ready, audio_state, connected, cancel in fixtures:
        m = Replay(firmware, kind=kind, match=match, ready=ready, audio_state=audio_state, cancel_result=cancel)
        m.finish_selected(connected)
        after = m.application_snapshot()
        expected = bytearray.fromhex(m.api_before['a2dp_context_hex' if kind == 2 else 'hfp_context_hex'])
        if match and ready:
            if kind == 2:
                expected[0x5e] = 0
                expected[0x60:0x62] = b'\0\0'
            else:
                expected[0x1a] = 0
                expected[0x1c:0x20] = bytes(4)
        actual = after['a2dp_context_hex' if kind == 2 else 'hfp_context_hex']
        require(actual == expected.hex(), 'Only exact selected retirement fields change')
        other = 'hfp_context_hex' if kind == 2 else 'a2dp_context_hex'
        require(after[other] == m.api_before[other], 'Other class context remains untouched')
        event = 5 if kind == 2 else 9
        require(m.app_events == [{'event': event, 'stream_id': '0x55aa'}], 'App notification retains stopped stream ID')
        policy = [row for row in m.messages if row['recipient'] == 'app_policy_manager']
        require(len(policy) == 1 and policy[0]['type'] == '0x10c' and not policy[0]['delivered'], 'Actual app receiver queues one undelivered completion message')
        raw = bytes.fromhex(policy[0]['bytes'])
        require(struct.unpack_from('<H',raw,12)[0] == (0 if kind == 2 else 1) and
                struct.unpack_from('<H',raw,14)[0] == 0x55aa, 'Message retains link type and stream ID')
        require(len(m.analytics) == 1 and m.analytics[0]['namespace'] == '0x4158', 'Selected analytics boundary reached')
        require(m.app_records[0]['application_contexts'] == after, 'Retirement occurs before app receiver')
        cases.append({'case': name, 'connected_to_previous_bt_teardown': connected,
                      'fixture': {'kind': kind, 'matching_id': match, 'lower_api_ready': ready, 'initial_audio_state': audio_state},
                      'application_before': m.api_before, 'application_after': after,
                      'application_records': m.app_records, 'analytics_boundary': m.analytics,
                      'after_lower': m.after_lower, **m.receipt()})
        coverage.update(m.executed_coverage)
        controlled.update(m.controlled_entries)
    return {'result': 'PASS', 'rkof_sha256': SHA, 'fixture_count': len(cases),
            'baseline_scripts': {k:v[1] for k,v in PINS.items()},
            'controlled_entry_addresses': [hex(v) for v in sorted(controlled)],
            'executed_firmware_addresses': len([v for v in coverage if v < len(firmware)]), 'cases': cases,
            'limits': [
                'Synthetic application lists, contexts and readiness gates; original lookup and matched API bodies execute.',
                'Two A2DP fixtures extend original last-BT/other-LP teardown; isolated A2DP/HFP controls do not establish another complete lifecycle.',
                'Message allocation, registry lookup and explicitly listed entry points remain controlled. The exact semantics of new controlled entries 0x418ac, 0x41990 and 0xdf86c are not independently established here; inherited hardware boundaries remain.',
                'Original app receiver queues policy message0x10c. That message is not delivered; analytics export receives a controlled return.',
                'Checked tracker fields and metrics remain unchanged before the undelivered policy and controlled analytics effects.',
                'No host reset command, full policy/link teardown, MTIC transport, physical audio behavior or glitch causation is established.'
            ]}, coverage


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--evidence-root', type=Path)
    p.add_argument('--out', type=Path)
    args = p.parse_args()
    require(__debug__, 'Run without -O or -OO')
    blob = args.rkof.read_bytes()
    require(len(blob) == SIZE and hashlib.sha256(blob).hexdigest() == SHA, 'Pinned private image')
    result, _ = suite(load_baselines(args.evidence_root), blob)
    if args.out:
        args.out.write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'cases'}, indent=2))


if __name__ == '__main__':
    main()
