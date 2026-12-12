#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary channel6 completion and correction-credit replay.

Original client registration, selected connection-field storage, completion
dispatch, callback lookup and boolean rearm execute. The carrier supplies an
explicit compatible completion record; carrier scheduling/delivery is excluded.
Only selector5 with the separately pinned sixteen-byte periodic payload is used.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct

import unicorn
from unicorn.arm_const import *

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848
BASE_PATH = 'audio-reset-pll-notifications-20261212/notification-queue/replay_notification_queue.py'
BASE_SHA = '754899f76398e67f65e06bcbe3966b1d5182a1d0d6005044b3143ef3b1042c5f'
RECEIPT_PATH = 'audio-reset-pll-notifications-20261212/notification-queue/replay-results.json'
RECEIPT_SHA = '4817d48b92bd54d63a358ec79741b5e909921ba7c8bd8aaa7d821425a06cfb1b'
SERVICE = 0x200cbfb0
SERVICE_VTABLE = 0x2330d0
SERVICE_MANAGER = 0x20114b44
LOOKUP_MANAGER = 0x20114c3c
CHANNEL_STATE = 0x200524a0
CALLBACKS = 0x240fcc
CHANNEL_CALLBACKS = 0x233134
CLIENT = 0x6d
CHANNEL = 6
SELECTOR = 5
RECORD = 0x201a0100
CHANNEL_QUEUE = 0x201a0000
FLUSH = 0x36b7c
NEW_CONTROLLED = {0x1a10dc, 0x1a43d0, 0x1a43f6, 0x418ac, 0x41990,
                  0x3c614, 0x1bd2c0, 0x6f09c, 0x1a1334, 0x1429d2, FLUSH}


def require(value, label):
    if not value:
        raise AssertionError(label)


def load_baseline(evidence_root=None):
    if evidence_root is None:
        evidence_root = next((p for p in HERE.parents if (p/BASE_PATH).is_file()), None)
    if evidence_root is None:
        raise FileNotFoundError('Supply --evidence-root')
    for path, digest in [(BASE_PATH, BASE_SHA), (RECEIPT_PATH, RECEIPT_SHA)]:
        require(hashlib.sha256((evidence_root/path).read_bytes()).hexdigest() == digest,
                'Pinned baseline '+path)
    spec = importlib.util.spec_from_file_location('notification_queue_credit_baseline', evidence_root/BASE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.verify_payload_evidence(evidence_root)
    data = json.loads((evidence_root/RECEIPT_PATH).read_text())
    case = next(v for v in data['cases'] if v['case'] == 'active_payload_copy_reaches_transport')
    require(case['drain']['after']['selector5_credit'] == 0, 'Earlier original consumer consumes credit')
    return module


def replay_type(base):
    class Replay(base.Replay):
        def __init__(self, firmware, initial_credit=0):
            self.critical_depth = 0
            self.mutex_depth = 0
            self.released_record = False
            self.released_buffer = False
            super().__init__(firmware)
            self.w32(SERVICE_MANAGER+0x50, SERVICE)
            self.w32(SERVICE, SERVICE_VTABLE)
            self.w32(LOOKUP_MANAGER+0xc, SERVICE)
            self.w32(0x20114db0+0x10, base.OBJECT)
            # Compatible constructed-client sentinel. Registration below copies
            # the original callback table; it is not seeded into the record.
            self.w8(SERVICE+0x30, 0x6f)
            self.u.mem_write(base.OBJECT+8, struct.pack('<H', CHANNEL))
            self.registration = self.invoke(0xddae4, CLIENT, CALLBACKS)
            require(self.registration['returned'] == '0x0', 'Original client/channel registration')
            require(bytes(self.u.mem_read(SERVICE+0x38, 28)) == bytes(self.u.mem_read(CALLBACKS, 28)),
                    'Original registration copied seven callback words')
            require(self.r32(CHANNEL_STATE+12*CHANNEL+0x18) == CHANNEL_CALLBACKS and
                    self.r32(CHANNEL_STATE+12*CHANNEL+0x1c) == CHANNEL_QUEUE,
                    'Original channel registration installs callback table and queue')
            self.connection_fields = self.invoke(0xdda58, SERVICE, CLIENT, CHANNEL, 0)
            require(self.connection_fields['returned'] == hex(SERVICE+0x38), 'Original selected connection-field store')
            require(struct.unpack('<H', self.u.mem_read(SERVICE+0x32, 2))[0] == CHANNEL,
                    'Original record stores normal channel6 lookup identifier')
            self.w32(base.OBJECT+0x124, initial_credit)
            # Explicit completion-event input. The unreplayed carrier owns the
            # message lifecycle; no queue-to-radio-to-completion continuity is
            # fabricated. Only the fields consumed by this dispatcher are used.
            self.u.mem_write(RECORD, bytes(80))
            self.w8(RECORD, CHANNEL)
            self.w8(RECORD+1, SELECTOR)
            self.u.mem_write(RECORD+2, bytes.fromhex('031322'))
            self.w32(RECORD+0x44, base.INPUT)
            self.u.mem_write(RECORD+0x48, struct.pack('<H', 16))
            self.u.mem_write(base.INPUT, base.PAYLOAD)
            self.w32(CHANNEL_STATE+8, 0)

        def hook(self, u, at, size, data):
            self.coverage[at] = size
            args = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
            sp = u.reg_read(UC_ARM_REG_SP)
            if at == 0x1a10dc and args[0] == 20:
                self.u.mem_write(CHANNEL_QUEUE, bytes(20))
                self.calls.append({'operation': 'controlled_channel_queue_allocator', 'bytes': 20,
                                   'address': hex(CHANNEL_QUEUE)})
                self.ret(CHANNEL_QUEUE)
            elif at in (0x1a43d0, 0x1a43f6):
                require(args[0] == SERVICE+0x80, 'Selected client registry mutex')
                self.mutex_depth += 1 if at == 0x1a43d0 else -1
                require(self.mutex_depth in (0, 1), 'Balanced finite mutex interfaces')
                self.calls.append({'operation': 'controlled_mutex_acquire' if at == 0x1a43d0 else 'controlled_mutex_release',
                                   'mutex': hex(args[0]), 'depth': self.mutex_depth})
                self.ret(0)
            elif at in (0x418ac, 0x41990):
                self.critical_depth += 1 if at == 0x418ac else -1
                require(self.critical_depth in (0, 1), 'Balanced finite critical interfaces')
                self.calls.append({'operation': 'controlled_critical_enter' if at == 0x418ac else 'controlled_critical_exit',
                                   'depth': self.critical_depth})
                self.ret(0)
            elif at == 0x3c614:
                self.calls.append({'operation': 'controlled_diagnostic_sink', 'id': hex(args[0])})
                self.ret(0)
            elif at == 0x1bd2c0:
                self.calls.append({'operation': 'controlled_timestamp', 'timer': hex(args[0]),
                                   'low': '0x12345678', 'high': '0x0'})
                u.reg_write(UC_ARM_REG_R1, 0)
                self.ret(0x12345678)
            elif at == 0x6f09c:
                require(args[0] == RECORD+8, 'Selected completion buffer cleanup interface')
                self.released_buffer = True
                self.calls.append({'operation': 'controlled_buffer_cleanup', 'buffer': hex(args[0])})
                self.ret(0)
            elif at == 0x1a1334:
                require(args[0] == RECORD and self.released_buffer and not self.released_record,
                        'One normal completion record release after buffer cleanup')
                self.released_record = True
                self.calls.append({'operation': 'controlled_record_free', 'record': hex(args[0])})
                self.ret(0)
            elif at == 0xf017c:
                require(args[:2] == [CHANNEL, SELECTOR] and args[3] == 16, 'Installed channel6 completion arguments')
                self.calls.append({'operation': 'original_installed_completion', 'entry': hex(at),
                                   'channel': args[0], 'selector': args[1], 'payload_pointer': hex(args[2]),
                                   'length': args[3], 'status': self.r32(sp), 'additional_flag': self.r32(sp+4)})
            elif at == 0x142958:
                require(args[:2] == [CHANNEL, SELECTOR] and args[2] == base.INPUT and args[3] == 16,
                        'Registered application callback arguments')
                self.calls.append({'operation': 'original_registered_credit_callback', 'entry': hex(at),
                                   'channel': args[0], 'selector': args[1], 'length': args[3],
                                   'normalized_status': self.r32(sp)})
            elif at == 0x1429ac:
                require(args[:2] == [base.OBJECT, SELECTOR], 'Original selected credit rearm')
                self.calls.append({'operation': 'original_credit_rearm', 'entry': hex(at),
                                   'credit_before': self.r32(base.OBJECT+0x124)})
            elif at == 0x1429d2:
                require(u.reg_read(UC_ARM_REG_R6) == base.OBJECT+0x110 and u.reg_read(UC_ARM_REG_R4) == SELECTOR,
                        'Diagnostic-only skip retains live credit destination')
                self.calls.append({'operation': 'diagnostic_skip', 'from': hex(at), 'resume': '0x1429ee'})
                u.reg_write(UC_ARM_REG_PC, 0x1429ef)
            elif at == FLUSH:
                require(args[0] == 0 and self.released_record, 'Original post-completion immediate flush request')
                self.calls.append({'operation': 'flush_schedule_boundary', 'entry': hex(at), 'delay_argument': args[0]})
                self.stop_boundary = at
                u.emu_stop()
            elif at in (0x1cc820, 0xdf82c, 0x3bcd4):
                raise AssertionError('Excluded invalid setup or lookup path '+hex(at))
            else:
                super().hook(u, at, size, data)

        def credit_snapshot(self):
            return {'credits': [self.r32(base.OBJECT+0x110+i*4) for i in range(14)],
                    'registered_client': self.u.mem_read(SERVICE+0x30, 1)[0],
                    'registered_channel': struct.unpack('<H', self.u.mem_read(SERVICE+0x32, 2))[0],
                    'registered_completion_callback': hex(self.r32(SERVICE+0x44)),
                    'channel_completion_callback': hex(self.r32(CHANNEL_CALLBACKS+0x10)),
                    'last_completion_channel': self.u.mem_read(CHANNEL_STATE+0x90, 1)[0],
                    'last_completion_selector': self.u.mem_read(CHANNEL_STATE+0x91, 1)[0],
                    'completion_timestamp_low': hex(self.r32(CHANNEL_STATE+0x98)),
                    'completion_timestamp_high': hex(self.r32(CHANNEL_STATE+0x9c)),
                    'buffer_cleanup_observed': self.released_buffer, 'record_free_observed': self.released_record,
                    'mutex_depth': self.mutex_depth, 'critical_depth': self.critical_depth}

        def invoke(self, entry, *args, stack_words=()):
            self.calls = []
            self.stop_boundary = None
            self.u.reg_write(UC_ARM_REG_SP, base.STACK)
            self.u.mem_write(base.STACK, bytes(32))
            for i, value in enumerate(stack_words):
                self.w32(base.STACK+i*4, value)
            for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3), list(args)+[0]*4):
                self.u.reg_write(reg, value)
            self.u.reg_write(UC_ARM_REG_LR, base.STOP | 1)
            self.u.emu_start(entry | 1, base.STOP+2, count=100000)
            pc = self.u.reg_read(UC_ARM_REG_PC)
            require(pc in (base.STOP, FLUSH), 'Original return or declared post-completion flush boundary')
            return {'entry': hex(entry), 'terminal_pc': hex(pc),
                    'returned': None if self.stop_boundary else hex(self.u.reg_read(UC_ARM_REG_R0)),
                    'calls': list(self.calls), 'after': self.credit_snapshot()}
    return Replay


def suite(firmware, base):
    Replay = replay_type(base)
    rows, coverage = [], {}
    for name, status in [('zero_status_completion_rearms_credit', 0), ('nonzero_status_completion_rearms_credit', 1)]:
        r = Replay(firmware, initial_credit=0)
        before = r.credit_snapshot()
        call = r.invoke(0x36a94, status, RECORD)
        require(call['returned'] is None and call['terminal_pc'] == hex(FLUSH), 'No flush return invented')
        require(call['after']['credits'] == [1]*14, 'Only consumed selector5 credit restored to one')
        callbacks = [v for v in call['calls'] if v['operation'] == 'original_registered_credit_callback']
        require(len(callbacks) == 1 and callbacks[0]['normalized_status'] == int(status != 0),
                'Original callback receives normalized completion status')
        require(r.released_buffer and r.released_record and r.mutex_depth == 0 and r.critical_depth == 0,
                'Selected cleanup interfaces and balanced registry synchronization')
        require(call['after']['last_completion_channel'] == CHANNEL and
                call['after']['last_completion_selector'] == SELECTOR and
                call['after']['completion_timestamp_low'] == '0x12345678', 'Original completion bookkeeping')
        require(bytes(r.u.mem_read(base.INPUT, 16)) == base.PAYLOAD, 'Credit path retains payload')
        rows.append({'case': name, 'inputs': {'channel': CHANNEL, 'selector': SELECTOR, 'status': status,
                                             'length': 16, 'payload': base.PAYLOAD.hex()},
                     'registration': r.registration, 'connection_fields': r.connection_fields,
                     'before': before, 'completion': call})
        coverage.update(r.coverage)
    r = Replay(firmware, initial_credit=1)
    calls = [r.invoke(0xf017c, CHANNEL, SELECTOR, base.INPUT, 16, stack_words=(0, 0)) for _ in range(2)]
    require(all(v['terminal_pc'] == hex(base.STOP) and v['after']['credits'] == [1]*14 for v in calls),
            'Repeated installed callback preserves boolean one without accumulating credits')
    require(not r.released_record and not r.released_buffer, 'Direct callback control does not fabricate carrier cleanup')
    require(all(sum(c['operation'] == 'diagnostic_skip' for c in v['calls']) == 1 for v in calls),
            'Already-rearmed diagnostic-only path identified')
    rows.append({'case': 'already_rearmed_callback_stays_boolean',
                 'inputs': {'channel': CHANNEL, 'selector': SELECTOR, 'initial_credit': 1,
                            'direct_callback_invocations': 2, 'carrier_completion_lifecycle_replayed': False},
                 'registration': r.registration, 'connection_fields': r.connection_fields, 'callbacks': calls})
    coverage.update(r.coverage)
    controlled = base.CONTROLLED | NEW_CONTROLLED
    reached = sorted(at for at in coverage if at < len(firmware) and at not in controlled)
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
              'fixture_count': len(rows), 'unicorn_version': unicorn.__version__,
              'dependencies': [{'path': BASE_PATH, 'sha256': BASE_SHA}, {'path': RECEIPT_PATH, 'sha256': RECEIPT_SHA},
                               {'path': base.PAYLOAD_EVIDENCE, 'sha256': base.PAYLOAD_EVIDENCE_SHA}],
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
              'controlled_entries': [hex(v) for v in sorted(controlled)], 'cases': rows,
              'limits': [
                  'Only ordinary client0x6d/channel6, selector5 and the pinned sixteen-byte payload are used. No external device, malformed input or general parser exercise.',
                  'Service/vtable and singleton manager pointers, constructed-client sentinel and compatible completion record are explicit fixture bindings; full boot and carrier lifecycle are not replayed.',
                  'Original ddae4/eff04/dd980 registration copies the real seven-word application callback table. Original channel registration installs its descriptor and constructs its queue.',
                  'Original dda58 stores channel6 in the client record. This selected connection-field operation does not replay the full connection callback or event lifecycle.',
                  'The earlier original consumer proves credit consumption; these completion fixtures supply the compatible consumed state instead of inventing a queue-to-radio-to-completion transition.',
                  'Registry mutexes, critical entry/exit, allocation, timestamp, buffer cleanup, record free and notification guard are explicit controlled interfaces.',
                  'Completion status0 and nonzero1 both reach the same original credit store. The lower status meaning and final delivery outcome remain unclassified.',
                  'Positive completion cases stop before post-completion flush scheduling0x36b7c, with no supplied return. Optional state+8 flush callback is absent in these fixtures.',
                  'The already-rearmed case invokes the installed callback directly twice; it does not assert duplicate carrier completion is a valid lifecycle or free a record twice.',
                  'One diagnostic-only already-credit block is skipped with its live destination preserved. Logging effects are excluded.',
                  'A restored credit means eligibility to submit another report. It is not proof of host receipt, a required host application ACK, physical PLL correction or notification delivery.',
              ]}
    return result, coverage


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    require(len(firmware) == SIZE and hashlib.sha256(firmware).hexdigest() == SHA, 'Pinned private image')
    base = load_baseline(args.evidence_root)
    result, _ = suite(firmware, base)
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
