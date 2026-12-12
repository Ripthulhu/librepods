#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary correction-notification service and channel-queue replay.

Only source-backed client 0x6d / channel6, selector5 and the earlier sixteen-byte
payload are used. The positive case stops before flush scheduling executes.
No device, network, malformed input, final wire message or delivery claim.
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
CHANNEL_STATE = 0x200524a0
APP_STATE = 0x200523f8
CHANNEL = 6
SELECTOR = 5
FLUSH = 0x36b7c
NEW_CONTROLLED = {0x1a10dc, 0x418ac, 0x3c614, FLUSH}


def require(value, label):
    if not value:
        raise AssertionError(label)


def load_baseline(evidence_root=None):
    if evidence_root is None:
        evidence_root = next((p for p in HERE.parents if (p/BASE_PATH).is_file()), None)
    if evidence_root is None:
        raise FileNotFoundError('Supply --evidence-root')
    for path, digest in [(BASE_PATH, BASE_SHA), (RECEIPT_PATH, RECEIPT_SHA)]:
        require(hashlib.sha256((evidence_root/path).read_bytes()).hexdigest() == digest, 'Pinned baseline '+path)
    spec = importlib.util.spec_from_file_location('notification_queue_baseline', evidence_root/BASE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.verify_payload_evidence(evidence_root)
    receipt = json.loads((evidence_root/RECEIPT_PATH).read_text())
    case = next(v for v in receipt['cases'] if v['case'] == 'active_payload_copy_reaches_transport')
    boundary = next(v for v in case['drain']['calls'] if v['operation'] == 'outgoing_transport_boundary')
    require(boundary['selector'] == SELECTOR and boundary['header'] == '371d03' and
            boundary['length'] == 16 and boundary['payload'] == module.PAYLOAD.hex(), 'Earlier boundary input')
    return module


def replay_type(base):
    class Replay(base.Replay):
        def __init__(self, firmware, ready=5, registered=True):
            self.next_allocation = 0x201a0000
            self.allocations = []
            self.linked_queue = 0
            self.correction_message = 0
            self.transport_payload_pointer = 0
            self.lower_result = None
            self.critical_depth = 0
            super().__init__(firmware)
            # Source-installed service/table identity; construction is separate.
            self.w32(SERVICE_MANAGER+0x50, SERVICE)
            self.w32(SERVICE, SERVICE_VTABLE)
            self.w32(SERVICE+0x7c, 0)  # Optional observation interface absent.
            # Client0x6d maps to channel6 in the installed registration adapter.
            # The prior boundary-only fixture's handle0x0123 is not reused here.
            self.u.mem_write(base.OBJECT+8, struct.pack('<H', CHANNEL))
            self.w8(APP_STATE+4, ready)
            self.w32(0x20051b48+0xc, 0)  # Explicit ordinary admission-state input.
            # Original linked-list context check takes its nonzero-byte branch.
            self.w8(0x20114008+0x31, 1)
            self.channel_queue_initialization = self.invoke(0x6e540, 0, 0)
            self.linked_queue = int(self.channel_queue_initialization['returned'], 0)
            require(self.linked_queue in [v['address_value'] for v in self.allocations], 'Original queue constructor result')
            self.w32(CHANNEL_STATE+12*CHANNEL+0x18, 0x233134)
            self.w32(CHANNEL_STATE+12*CHANNEL+0x1c, self.linked_queue if registered else 0)
            self.u.mem_write(base.INPUT+0x40, bytes.fromhex('371d03'))
            self.u.mem_write(base.INPUT+0x60, base.PAYLOAD)

        def hook(self, u, at, size, data):
            self.coverage[at] = size
            args = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
            if at == base.TRANSPORT:
                length = self.r32(u.reg_read(UC_ARM_REG_SP))
                require(args[0] == CHANNEL and args[1] == SELECTOR and length == 16, 'Only normal channel6 selector5 input')
                require(bytes(u.mem_read(args[2], 3)).hex() == '371d03', 'Original local header')
                self.transport_payload_pointer = args[3]
                self.calls.append({'operation': 'original_outgoing_wrapper', 'entry': hex(at), 'channel': CHANNEL,
                                   'selector': SELECTOR, 'header': '371d03', 'length': length})
            elif at == 0xeff50:
                require(args[0] == SERVICE and args[1] == CHANNEL and args[2] == SELECTOR, 'Installed service slot')
                self.calls.append({'operation': 'original_installed_service', 'entry': hex(at), 'service': hex(args[0])})
            elif at == 0x37300:
                descriptor = bytes(u.mem_read(args[2], 3)).hex()
                length = self.r32(u.reg_read(UC_ARM_REG_SP))
                require(args[:2] == [CHANNEL, SELECTOR] and descriptor == '031322' and length == 16,
                        'Original header translation and channel input')
                self.calls.append({'operation': 'original_channel_submission', 'entry': hex(at),
                                   'channel': args[0], 'selector': args[1], 'descriptor': descriptor,
                                   'length': length, 'payload': bytes(u.mem_read(args[3], length)).hex()})
            elif at == 0x373ac:
                self.lower_result = args[0]
                self.calls.append({'operation': 'original_channel_return', 'status': hex(args[0])})
            elif at == 0x1a10dc and args[0] != (base.CAPACITY+1)*(base.RECORD_SIZE+1):
                require(args[0] in (8, 16, 20, 80), 'Selected finite allocation sizes')
                ptr = self.next_allocation
                self.next_allocation += 0x100
                self.u.mem_write(ptr, bytes(args[0]))
                row = {'operation': 'controlled_allocator', 'bytes': args[0], 'address': hex(ptr), 'address_value': ptr}
                self.allocations.append(row)
                self.calls.append({k: v for k, v in row.items() if k != 'address_value'})
                self.ret(ptr)
            elif at == 0x418ac:
                self.critical_depth += 1
                self.calls.append({'operation': 'controlled_critical_section_enter', 'depth': self.critical_depth})
                self.ret(0)
            elif at == 0x3c614:
                self.calls.append({'operation': 'controlled_diagnostic_sink', 'id': hex(args[0])})
                self.ret(0)
            elif at == 0x6e666:
                require(args[0] == self.linked_queue and args[2] == 4, 'Original channel queue append')
                self.correction_message = args[1]
                self.calls.append({'operation': 'original_channel_queue_append', 'queue': hex(args[0]),
                                   'message': hex(args[1]), 'node_argument': args[2]})
            elif at == FLUSH:
                require(args[0] == 0, 'Source requests immediate flush scheduling')
                self.calls.append({'operation': 'flush_schedule_boundary', 'entry': hex(at), 'delay_argument': args[0]})
                self.stop_boundary = at
                u.emu_stop()
            elif at in (0x41990, 0x3bcd4, 0x2456c, 0x1cc820):
                raise AssertionError('Unmodeled or excluded path '+hex(at))
            else:
                super().hook(u, at, size, data)

        def message_snapshot(self):
            if not self.correction_message:
                return None
            p = self.correction_message
            vector = p+8
            count = self.u.mem_read(vector+2, 1)[0]
            segments = []
            for n in range(count):
                s = vector+12+n*12
                kind = self.u.mem_read(s, 1)[0]
                length = struct.unpack('<H', self.u.mem_read(s+2, 2))[0]
                ptr = s+4 if kind == 3 else self.r32(s+4)
                segments.append({'kind': kind, 'length': length, 'payload': bytes(self.u.mem_read(ptr, length)).hex()})
            return {'message': hex(p), 'channel': self.u.mem_read(p, 1)[0], 'selector': self.u.mem_read(p+1, 1)[0],
                    'descriptor': bytes(self.u.mem_read(p+2, 3)).hex(), 'segment_count': count,
                    'logical_length': struct.unpack('<H', self.u.mem_read(p+12, 2))[0],
                    'segments': segments, 'logical_bytes': ''.join(s['payload'] for s in segments),
                    'channel_queue_count': self.r32(self.linked_queue+0x10),
                    'queue_head_message': hex(self.r32(self.r32(self.linked_queue+8)))}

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
            self.u.emu_start(entry | 1, base.STOP+2, count=200000)
            pc = self.u.reg_read(UC_ARM_REG_PC)
            require(pc in (base.STOP, FLUSH), 'Original return or declared flush boundary')
            return {'entry': hex(entry), 'terminal_pc': hex(pc),
                    'returned': None if self.stop_boundary else hex(self.u.reg_read(UC_ARM_REG_R0)),
                    'calls': list(self.calls), 'after': self.snapshot(), 'message': self.message_snapshot()}
    return Replay


def suite(firmware, base):
    Replay = replay_type(base)
    rows, coverage = [], {}
    for name, ready, registered in [
        ('connected_channel6_queues_copy_stops_before_flush', 5, True),
        ('ordinary_provider_not_ready_returns_failure', 4, True),
        ('ordinary_channel_unregistered_returns_failure', 5, False),
    ]:
        r = Replay(firmware, ready, registered)
        row = {'case': name, 'inputs': {'client': '0x6d', 'channel': CHANNEL, 'selector': SELECTOR,
                                       'provider_state': ready, 'registered_queue': registered,
                                       'local_header': '371d03', 'payload': base.PAYLOAD.hex()},
               'channel_queue_initialization': r.channel_queue_initialization}
        if ready == 5 and registered:
            row['producer_enqueue'] = r.invoke(0x13b46c, base.MANAGER, SELECTOR, base.INPUT, 16)
            r.u.mem_write(base.INPUT, b'\xa5'*16)
            call = r.invoke(0x142b60, base.OBJECT)
            require(call['returned'] is None and call['terminal_pc'] == hex(FLUSH), 'No flush return supplied')
            expected = bytes([CHANNEL, SELECTOR])+base.PAYLOAD
            require(call['message']['logical_bytes'] == expected.hex() and call['message']['logical_length'] == 18,
                    'Original message builder appends channel/selector and selected payload')
            require(call['message']['descriptor'] == '031322' and call['message']['channel_queue_count'] == 1,
                    'Original descriptor and linked queue')
            require(call['after']['selector5_credit'] == 0, 'Prior consumer credit consumed')
            require([v['kind'] for v in call['message']['segments']] == [3, 0], 'Header inline / payload copied allocation')
            before = call['message']
            r.u.mem_write(r.transport_payload_pointer, b'\xb6'*16)
            after = r.message_snapshot()
            require(before == after, 'Queued lower message retains its copied payload after producer storage reuse')
            row['payload_storage_reuse_control'] = {'earlier_input_overwritten': True,
                                                    'consumer_stack_payload_overwritten_after_boundary': True,
                                                    'lower_message_unchanged': True}
        else:
            call = r.invoke(base.TRANSPORT, CHANNEL, SELECTOR, base.INPUT+0x40, base.INPUT+0x60, stack_words=(16,))
            expected_error = 0xe14 if ready == 4 else 0xe1d
            require(call['returned'] == '0x1' and r.lower_result == expected_error, 'Original failure becomes nonzero adapter status')
            require(call['message'] is None and r.r32(r.linked_queue+0x10) == 0, 'No message queued on original normal gate')
            row['lower_original_error'] = hex(expected_error)
        row['call'] = call
        rows.append(row)
        coverage.update(r.coverage)
    controlled = (base.CONTROLLED-{base.TRANSPORT}) | NEW_CONTROLLED
    reached = sorted(at for at in coverage if at < len(firmware) and at not in controlled)
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE, 'fixture_count': len(rows),
              'unicorn_version': unicorn.__version__,
              'dependencies': [{'path': BASE_PATH, 'sha256': BASE_SHA}, {'path': RECEIPT_PATH, 'sha256': RECEIPT_SHA},
                               {'path': base.PAYLOAD_EVIDENCE, 'sha256': base.PAYLOAD_EVIDENCE_SHA}],
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
              'controlled_entries': [hex(v) for v in sorted(controlled)], 'cases': rows,
              'limits': [
                  'Only source-backed client0x6d/channel6, selector5, localheader371d03 and the pinned sixteen-byte periodic input are exercised.',
                  'Source-installed service/table and registered channel descriptor identities are seeded. Full boot and client registration are not replayed here.',
                  'The earlier boundary-only handle0x0123 is replaced by source-backed channel6; it is not asserted valid for this lower implementation.',
                  'Provider/admission state and the linked-list execution-context byte are explicit compatible inputs. Heap allocation and critical-section entry remain controlled.',
                  'Original header translation, admission checks, message segment construction/copy and linked-queue push execute. Diagnostic output is controlled in the two normal negative controls.',
                  'Positive case stops before flush scheduling0x36b7c executes, with no supplied return. Critical-section release and outer notification drain completion are not reached.',
                  'Logical bytes0605 plus payload are an internal message body, not a complete final wire packet. Host/inter-bud destination and physical delivery remain unresolved.',
                  'Negative controls call the ordinary wrapper directly and return original nonzero adapter status; no parent consumer or credit-rearm completion is invented.',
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
