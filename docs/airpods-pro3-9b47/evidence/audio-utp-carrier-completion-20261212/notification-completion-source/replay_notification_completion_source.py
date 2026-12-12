#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary local-completion event to correction-credit continuation.

Original scheduled-event wrappers, pending-callback consumption, service lookup,
fragment completion and channel completion execute. Compatible scheduled events
and outstanding record state are supplied explicitly; transmission, radio ACKs
and the scheduler itself are not emulated. No device or network access.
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
CREDIT_PATH = 'audio-channel-credit-disable-20261212/notification-credit/replay_notification_credit.py'
CREDIT_SHA = 'e3b77a7441594d8a9352da2dfce007a1bca57450066b7c5c6c2b1b20a3a43e7b'
CREDIT_RECEIPT_PATH = 'audio-channel-credit-disable-20261212/notification-credit/replay-results.json'
CREDIT_RECEIPT_SHA = 'd0f853d594fe65949c663f09c079711da03a3be5ddfed9c1771baa578dde15b4'
REGISTRY = 0x2005df88
CALLBACKS_RAM = 0x2000b740
CALLBACKS_FILE = 0x26b740
CARRIER_GLOBAL = 0x20114380
CARRIER = 0x201a0400
TX_RECORD = 0x201a0800
TX_VECTOR = TX_RECORD + 0xc
FRAGMENT = 0x201a1000
FRAME = 0x201a1100
LOWER_CHANNEL = 0x201a1400
LOWER_GLOBAL = 0x20114478
LOWER_CONFIG = 0x20114188
EVENT = 0x201a1600
EVENT_DATA = EVENT + 0x20
CID = 0x40
SERVICE_ID = 0x10
COMPOSITE_HANDLE = (SERVICE_ID << 16) | CID
SEND_CONTEXT = REGISTRY + 0x150


def require(value, label):
    if not value:
        raise AssertionError(label)


def load_baseline(evidence_root=None):
    if evidence_root is None:
        evidence_root = next((p for p in HERE.parents if (p/CREDIT_PATH).is_file()), None)
    if evidence_root is None:
        raise FileNotFoundError('Supply --evidence-root')
    for path, digest in [(CREDIT_PATH, CREDIT_SHA), (CREDIT_RECEIPT_PATH, CREDIT_RECEIPT_SHA)]:
        require(hashlib.sha256((evidence_root/path).read_bytes()).hexdigest() == digest,
                'Pinned credit dependency '+path)
    spec = importlib.util.spec_from_file_location('notification_credit_completion_source_baseline',
                                                 evidence_root/CREDIT_PATH)
    credit = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(credit)
    return credit, credit.load_baseline(evidence_root)


def replay_type(credit, base):
    Parent = credit.replay_type(base)

    class Replay(Parent):
        def __init__(self, firmware, event_kind):
            self.event_kind = event_kind
            super().__init__(firmware, initial_credit=0)
            self.frame = bytes.fromhex('03000605') + base.PAYLOAD
            # Source-backed initialized DATA callback table; only this selected
            # table is copied. Complete firmware DATA relocation is not replayed.
            self.u.mem_write(CALLBACKS_RAM, firmware[CALLBACKS_FILE:CALLBACKS_FILE+20])
            require(self.r32(CALLBACKS_RAM+8) == 0x489e9, 'Original registered application completion')
            # Compatible service16 registration/connection fields matching the
            # source registration and selected normal send. Full setup is outside
            # these completion fixtures; callback contents come from the image.
            self.u.mem_write(REGISTRY, bytes(0x328))
            self.w16(REGISTRY, SERVICE_ID)
            self.w32(REGISTRY+4, CALLBACKS_RAM)
            self.u.mem_write(REGISTRY+8, bytes.fromhex('020304050607'))
            self.w16(REGISTRY+0xe, CID)
            self.w16(REGISTRY+0x10, 0x400)
            self.w16(SEND_CONTEXT, CID)
            self.w32(SEND_CONTEXT+8, 0)
            self.u.mem_write(CARRIER, bytes(0x38))
            self.w32(CARRIER_GLOBAL+0x40, CARRIER)
            self.w32(CARRIER+0x20, 0x22b584)
            # Source-shaped outstanding transmit record. The original submitter
            # stores callback+0x68, fragment cookie+0x60, frame+0x4c, length+0x48,
            # type4+0xa and the vector-owner backlink+0x14.
            self.u.mem_write(TX_RECORD, bytes(0x70))
            self.w32(TX_RECORD, COMPOSITE_HANDLE)
            self.w16(TX_RECORD+0xa, 4)
            self.w16(TX_VECTOR, 2)
            self.w16(TX_VECTOR+4, len(self.frame)+4)
            self.w32(TX_VECTOR+8, TX_RECORD)
            self.w16(TX_RECORD+0x48, len(self.frame))
            self.w32(TX_RECORD+0x4c, FRAME)
            self.w16(TX_RECORD+0x50, 0x2213)
            self.w32(TX_RECORD+0x60, FRAGMENT)
            self.w32(TX_RECORD+0x64, SEND_CONTEXT)
            self.w32(TX_RECORD+0x68, 0x4cd49)
            self.u.mem_write(FRAGMENT, bytes(20))
            self.w8(FRAGMENT, 3)
            self.w32(FRAGMENT+4, FRAME)
            self.w16(FRAGMENT+8, len(self.frame))
            self.w32(FRAGMENT+0xc, credit.RECORD)
            self.w16(FRAGMENT+0x10, 0x2213)
            self.u.mem_write(FRAME, self.frame)
            # Source-shaped lower channel and normal pending-callback fields.
            # CID0x40 selects the original short-CID linear lookup.
            self.u.mem_write(LOWER_CHANNEL, bytes(0x98))
            self.w32(LOWER_CHANNEL, 2)
            self.w16(LOWER_CHANNEL+4, CID)
            self.w16(LOWER_CONFIG+0x6a, 1)
            self.w32(LOWER_GLOBAL+0x64, LOWER_CHANNEL)
            self.u.mem_write(EVENT, bytes(0x40))
            self.w32(EVENT+4, EVENT_DATA)
            self.w16(EVENT_DATA, CID)
            if event_kind == 'local_availability':
                self.w16(LOWER_CHANNEL+0x10, len(self.frame)+4)
                self.w32(LOWER_CHANNEL+0x14, 0x4c095)
                self.w32(LOWER_CHANNEL+0x18, TX_VECTOR)
            elif event_kind == 'local_send_error':
                # This is the ordinary local error-event layout built by
                # 0x4bece..0x4bef0. 0x19a is the source busy/full result; it is
                # supplied here, not manufactured by an emulated radio.
                self.w32(EVENT_DATA+4, TX_VECTOR)
                self.w16(EVENT_DATA+8, 0)
                self.w32(EVENT_DATA+0xc, 0x19a)
            else:
                raise ValueError(event_kind)

        def w16(self, at, value):
            self.u.mem_write(at, struct.pack('<H', value))

        def hook(self, u, at, size, data):
            args = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
            sp = u.reg_read(UC_ARM_REG_SP)
            if at == 0x4c094:
                require(args[0] == CID and args[1] == TX_VECTOR,
                        'Original scheduled event enters installed transmit completion')
                self.calls.append({'operation': 'original_transmit_completion', 'entry': hex(at),
                                   'cid': args[0], 'vector': hex(args[1]),
                                   'event_length': args[2], 'status': args[3]})
            elif at == 0x4cd48:
                require(args[0] == CID and args[1] == TX_VECTOR,
                        'Original tx-record callback lookup')
                self.calls.append({'operation': 'original_service_completion', 'entry': hex(at),
                                   'callback_from_record': hex(self.r32(TX_RECORD+0x68)),
                                   'status': args[3], 'send_context_available': self.r32(SEND_CONTEXT+8)})
            elif at == 0x489e8:
                require(args[:3] == [COMPOSITE_HANDLE, FRAME, len(self.frame)] and self.r32(sp) == FRAGMENT,
                        'Original registered service callback reconstructs fragment completion ABI')
                self.calls.append({'operation': 'original_fragment_completion', 'entry': hex(at),
                                   'composite_handle': hex(args[0]), 'frame': hex(args[1]),
                                   'length': args[2], 'status': args[3], 'fragment_cookie': hex(self.r32(sp))})
            elif at == 0x36a94:
                require(args[1] == credit.RECORD, 'Original fragment cookie reaches channel completion')
                self.calls.append({'operation': 'original_channel_completion', 'entry': hex(at),
                                   'status': args[0], 'message': hex(args[1])})
            super().hook(u, at, size, data)

        def completion_snapshot(self):
            return {'lower_pending_callback': hex(self.r32(LOWER_CHANNEL+0x14)),
                    'lower_pending_vector': hex(self.r32(LOWER_CHANNEL+0x18)),
                    'lower_pending_length': struct.unpack('<H', self.u.mem_read(LOWER_CHANNEL+0x10, 2))[0],
                    'send_context_available': self.r32(SEND_CONTEXT+8),
                    'credit': self.r32(base.OBJECT+0x124),
                    'frame': bytes(self.u.mem_read(FRAME, len(self.frame))).hex(),
                    'upper_credit_callback': hex(self.r32(credit.SERVICE+0x44)),
                    'registered_service_callback': hex(self.r32(CALLBACKS_RAM+8)),
                    'outer_fragment_cleanup_reached': 0x48a80 in self.coverage,
                    'outer_transmit_record_cleanup_reached': 0x4c0b6 in self.coverage}
    return Replay


def suite(firmware, credit, base):
    Replay = replay_type(credit, base)
    rows, coverage = [], {}
    for name, kind, entry, status in [
        ('scheduled_local_availability_constructs_zero_status', 'local_availability', 0x66b2c, 0),
        ('scheduled_local_send_error_forwards_busy_status', 'local_send_error', 0x4c0ce, 0x19a),
    ]:
        r = Replay(firmware, kind)
        before = r.completion_snapshot()
        call = r.invoke(entry, EVENT)
        after = r.completion_snapshot()
        require(call['returned'] is None and call['terminal_pc'] == hex(credit.FLUSH),
                'Stop before original channel flush scheduling, no return supplied')
        for operation, key in [('original_transmit_completion', 'status'),
                               ('original_service_completion', 'status'),
                               ('original_fragment_completion', 'status'),
                               ('original_channel_completion', 'status')]:
            observed = [c for c in call['calls'] if c['operation'] == operation]
            require(len(observed) == 1 and observed[0][key] == status, operation+' preserves source status')
        callbacks = [c for c in call['calls'] if c['operation'] == 'original_registered_credit_callback']
        require(len(callbacks) == 1 and callbacks[0]['normalized_status'] == int(status != 0),
                'Original callback receives normalized status')
        require(after['credit'] == 1 and call['after']['credits'] == [1]*14,
                'Exactly the consumed selector5 credit is restored')
        require(after['send_context_available'] == 1, 'Original outer completion updates its local queue flag')
        require((after['lower_pending_callback'], after['lower_pending_vector'], after['lower_pending_length']) ==
                ('0x0', '0x0', 0), 'No pending callback remains')
        require(r.released_record and r.released_buffer and r.critical_depth == r.mutex_depth == 0,
                'Inherited channel-message cleanup and balanced runtime interfaces')
        require(after['frame'] == before['frame'], 'Completion leaves selected frame bytes unchanged')
        require(not after['outer_fragment_cleanup_reached'] and not after['outer_transmit_record_cleanup_reached'],
                'Stop inside inner completion before either outer cleanup executes')
        rows.append({'case': name, 'inputs': {'event_kind': kind, 'entry': hex(entry),
                                            'cid': CID, 'service': SERVICE_ID,
                                            'composite_handle': hex(COMPOSITE_HANDLE),
                                            'frame_length': len(r.frame), 'event_status': status,
                                            'transmission_lifecycle_replayed': False},
                     'registration': r.registration, 'connection_fields': r.connection_fields,
                     'before': before, 'completion': call, 'after': after})
        coverage.update(r.coverage)
    controlled = base.CONTROLLED | credit.NEW_CONTROLLED
    reached = sorted(at for at in coverage if at < len(firmware) and at not in controlled)
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE,
              'fixture_count': len(rows), 'unicorn_version': unicorn.__version__,
              'dependencies': [{'path': CREDIT_PATH, 'sha256': CREDIT_SHA},
                               {'path': CREDIT_RECEIPT_PATH, 'sha256': CREDIT_RECEIPT_SHA},
                               {'path': credit.BASE_PATH, 'sha256': credit.BASE_SHA},
                               {'path': credit.RECEIPT_PATH, 'sha256': credit.RECEIPT_SHA},
                               {'path': base.PAYLOAD_EVIDENCE, 'sha256': base.PAYLOAD_EVIDENCE_SHA}],
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
              'executed_firmware_addresses': [hex(v) for v in reached],
              'controlled_entries': [hex(v) for v in sorted(controlled)], 'cases': rows,
              'limits': [
                  'Only the ordinary source-shaped service16/internal-channel6/selector5 notification is used; no malformed inputs or external device actions.',
                  'Scheduled events and outstanding transmit, fragment and lower-channel state are explicit inputs. The scheduler, successful submission, radio transmission and peer delivery are not fabricated.',
                  'The zero-status scheduled wrapper executes original pending-callback lookup, clearing and status construction; the local-error scheduled wrapper forwards the supplied source busy/full status0x19a.',
                  'Source-backed initialized DATA callback words and compatible registered service16/connection fields are supplied; full bootstrap and lower-service registration do not execute in this continuation.',
                  'Inherited original application/channel6 registration and selected connection-field storage execute under the pinned runtime controls.',
                  'All completion dispatchers, original service lookup and original boolean credit store execute. The only controlled interfaces are the inherited registry, guard, critical, allocation, time, diagnostics and inner-message cleanup interfaces.',
                  'Both cases stop before original channel flush scheduling0x36b7c. The outer fragment and transmit-record callbacks have not returned, and their later cleanup is not claimed.',
                  'A restored credit means eligibility, not receipt, peer ACK, physical PLL correction or a new host command. The source zero-status path includes local queue-capacity notification.',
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
    credit, base = load_baseline(args.evidence_root)
    result, _ = suite(firmware, credit, base)
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
