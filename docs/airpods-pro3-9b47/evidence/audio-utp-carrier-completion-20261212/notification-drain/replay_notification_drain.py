#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite ordinary channel6 scheduling, drain and single-frame construction.

Original queue, scheduling and framing instructions execute with explicitly
controlled heap, timer, clock and synchronization interfaces. Timer callbacks
are delivered explicitly. The positive cases stop before 0x4d2f0 executes.
Only the pinned ordinary selector5 / sixteen-byte periodic input is used.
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
BASE_PATH = 'audio-channel-credit-disable-20261212/notification-transport/replay_notification_transport.py'
BASE_SHA = '9f5bd106995e31a694063ad42908abb70c9e68b1c26c0c8a354742ff930cc8ec'
RECEIPT_PATH = 'audio-channel-credit-disable-20261212/notification-transport/replay-results.json'
RECEIPT_SHA = 'f6b35c97a605b7476536d28972b2251010d27278fb23ba66222fc1c266c8b0ec'
FLUSH_STATE = 0x20114304
CARRIER_HOLDER = 0x20114380
CARRIER = 0x201b0000
CONNECTION_HANDLE = 0x00100040
MTU = 0x400
FLUSH_CALLBACK = 0x36c6c
CARRIER_CALLBACK = 0x490fc
NEXT_INTERFACE = 0x4d2f0
NEW_CONTROLLED = {0x41990, 0x1bcaf8, 0x1bca20, 0x41cec, 0x3c188, 0x1a1334, NEXT_INTERFACE}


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
    spec = importlib.util.spec_from_file_location('notification_transport_baseline', evidence_root/BASE_PATH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.queue_base = module.load_baseline(evidence_root)
    receipt = json.loads((evidence_root/RECEIPT_PATH).read_text())
    case = next(v for v in receipt['cases'] if v['case'] == 'connected_channel6_queues_copy_stops_before_flush')
    message = case['call']['message']
    require(case['call']['terminal_pc'] == '0x36b7c' and case['call']['returned'] is None and
            message['channel'] == 6 and message['selector'] == 5 and message['descriptor'] == '031322' and
            message['logical_bytes'] == '0605'+module.queue_base.PAYLOAD.hex(), 'Pinned prior boundary and body')
    return module


def replay_type(transport):
    base = transport.queue_base
    Parent = transport.replay_type(base)

    class Replay(Parent):
        def __init__(self, firmware):
            self.carrier_queue = 0
            self.fragment_record = 0
            self.freed = set()
            self.mutex_depth = {}
            self.timers = {}
            self.next_timer = 0x201b1000
            self.timer_deliveries = []
            self.frame_boundary = None
            super().__init__(firmware)

        def w16(self, at, value):
            self.u.mem_write(at, struct.pack('<H', value))

        def r16(self, at):
            return struct.unpack('<H', self.u.mem_read(at, 2))[0]

        def initialize_carrier(self):
            # Source layout/installed callback identity are supplied; full boot,
            # link establishment and negotiated MTU are outside this replay.
            # Run this after the upper enqueue to retain its original addresses.
            self.u.mem_write(CARRIER, bytes(0x38))
            self.w32(CARRIER_HOLDER+0x40, CARRIER)
            self.w32(CARRIER, 0)
            self.w16(CARRIER+0x10, MTU)
            self.w32(CARRIER+0x1c, CONNECTION_HANDLE)
            self.w32(CARRIER+0x20, 0x22b584)
            call = self.invoke(0x1cb32c)
            self.carrier_queue = int(call['returned'], 0)
            self.w32(CARRIER+0x30, self.carrier_queue)
            require(self.carrier_queue in [v['address_value'] for v in self.allocations], 'Original carrier queue allocation')
            return call

        def hook(self, u, at, size, data):
            self.coverage[at] = size
            args = [u.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
            if at == transport.FLUSH:
                require(args[0] == 0, 'Selected immediate source flush request')
                self.calls.append({'operation': 'original_flush_scheduler', 'entry': hex(at), 'delay': args[0]})
            elif at == 0x41990:
                require(self.critical_depth == 1, 'Matching inherited critical-section entry')
                self.critical_depth -= 1
                self.calls.append({'operation': 'controlled_critical_section_release', 'depth': self.critical_depth})
                self.ret(0)
            elif at in (0x1bcaf8, 0x1bca20):
                require(args[0] in (FLUSH_STATE+0xc, CARRIER_HOLDER+0x44), 'Selected scheduler mutex')
                depth = self.mutex_depth.get(args[0], 0)
                entering = at == 0x1bcaf8
                require(depth == (0 if entering else 1), 'Finite balanced scheduler mutex interface')
                self.mutex_depth[args[0]] = 1 if entering else 0
                self.calls.append({'operation': 'controlled_mutex_enter' if entering else 'controlled_mutex_release',
                                   'mutex': hex(args[0]), 'depth': self.mutex_depth[args[0]]})
                self.ret(0)
            elif at == 0x41cec:
                self.u.mem_write(args[0], struct.pack('<IhH', 1, 234, 0))
                self.calls.append({'operation': 'controlled_clock', 'seconds': 1, 'subsecond': 234,
                                   'computed_milliseconds': 1234})
                self.ret(0)
            elif at == 0x3c188:
                allowed = {FLUSH_CALLBACK | 1: FLUSH_STATE+0x10,
                           CARRIER_CALLBACK | 1: CARRIER_HOLDER+0x48}
                require(args[0] in allowed and args[1:3] == [0, 0] and args[3] == allowed[args[0]],
                        'Source-installed immediate callback and output handle')
                require(self.r32(args[3]) == 0, 'No existing timer handle')
                handle = self.next_timer
                self.next_timer += 0x10
                event = {'callback': hex(args[0]), 'context': args[1], 'delay': args[2],
                         'handle_word': hex(args[3]), 'handle': hex(handle)}
                self.timers[handle] = dict(event)
                self.w32(args[3], handle)
                self.calls.append({'operation': 'controlled_timer_registration', **event})
                self.ret(0)
            elif at == 0x1a1334:
                require(args[0] in [v['address_value'] for v in self.allocations] and args[0] not in self.freed,
                        'Free only a live allocation created by this finite replay')
                allocation = next(v for v in self.allocations if v['address_value'] == args[0])
                require(allocation['bytes'] == 8, 'This continuation frees only original linked-list nodes')
                self.freed.add(args[0])
                self.calls.append({'operation': 'controlled_allocator_free', 'address': hex(args[0]), 'bytes': 8})
                self.ret(0)
            elif at == 0x6e666 and self.carrier_queue and args[0] == self.carrier_queue:
                require(args[2] == 4, 'Original fragment queue append convention')
                self.fragment_record = args[1]
                self.calls.append({'operation': 'original_carrier_queue_append', 'queue': hex(args[0]),
                                   'fragment_record': hex(args[1]), 'node_argument': args[2]})
            elif at == 0x48efc:
                descriptor = self.r32(u.reg_read(UC_ARM_REG_SP))
                require(args == [3, 18, self.correction_message+8, self.correction_message] and
                        bytes(u.mem_read(descriptor, 2)).hex() == '1322', 'Original single-frame builder input')
                self.calls.append({'operation': 'original_frame_builder', 'entry': hex(at), 'mode': 3,
                                   'body_bytes': 18, 'message': hex(args[3]), 'descriptor': '1322'})
            elif at in (FLUSH_CALLBACK, 0x4903c, CARRIER_CALLBACK):
                self.calls.append({'operation': 'original_callback_or_scheduler', 'entry': hex(at)})
            elif at == NEXT_INTERFACE:
                sp = u.reg_read(UC_ARM_REG_SP)
                descriptor, context = self.r32(sp), self.r32(sp+4)
                require(args[0] == CONNECTION_HANDLE and args[1] == self.r32(self.fragment_record+4) and
                        args[2:] == [20, 1] and descriptor == self.fragment_record+0x10 and
                        context == self.fragment_record, 'Exact ordinary downstream call ABI')
                frame = bytes(u.mem_read(args[1], args[2])).hex()
                require(frame == '03000605'+base.PAYLOAD.hex(), 'Original constructed frame at downstream boundary')
                self.frame_boundary = {'operation': 'carrier_submission_boundary', 'entry': hex(at),
                                       'connection_handle': hex(args[0]), 'frame_buffer': hex(args[1]),
                                       'length': args[2], 'argument3': args[3], 'descriptor': bytes(u.mem_read(descriptor, 2)).hex(),
                                       'fragment_record': hex(context), 'original_channel_message': hex(self.r32(context+0xc)),
                                       'frame': frame}
                self.calls.append(dict(self.frame_boundary))
                self.stop_boundary = at
                u.emu_stop()
            elif at in (0x3c338, 0x3c45c, 0x1ccdac, 0x2456c, 0x489e8):
                raise AssertionError('Outside selected scheduling/framing continuation '+hex(at))
            else:
                super().hook(u, at, size, data)

        def message_snapshot(self):
            value = super().message_snapshot()
            if value is not None:
                # The segment-copy routine advances its cursor and decreases
                # remaining length; physical segment storage remains present.
                value['remaining_logical_length'] = value.pop('logical_length')
                value['stored_segment_bytes'] = value.pop('logical_bytes')
                value['cursor_segment_index'] = self.u.mem_read(self.correction_message+9, 1)[0]
                value['cursor_byte_offset'] = self.r16(self.correction_message+14)
                if not self.r32(self.linked_queue+8):
                    value['queue_head_message'] = '0x0'
            return value

        def frame_snapshot(self):
            if not self.fragment_record:
                return None
            p = self.fragment_record
            buffer, length = self.r32(p+4), self.r16(p+8)
            return {'fragment_record': hex(p), 'mode': self.u.mem_read(p, 1)[0],
                    'frame_buffer': hex(buffer), 'length': length, 'frame': bytes(self.u.mem_read(buffer, length)).hex(),
                    'original_channel_message': hex(self.r32(p+0xc)), 'descriptor': bytes(self.u.mem_read(p+0x10, 2)).hex()}

        def continuation_snapshot(self):
            return {'critical_depth': self.critical_depth,
                    'scheduler_mutex_depths': {hex(k): v for k, v in sorted(self.mutex_depth.items())},
                    'source_timer': hex(self.r32(FLUSH_STATE+0x10)), 'source_deadline': hex(self.r32(FLUSH_STATE+0x14)),
                    'carrier_timer': hex(self.r32(CARRIER_HOLDER+0x48)), 'carrier_deadline': hex(self.r32(CARRIER_HOLDER+0x4c)),
                    'channel_queue_count': self.r32(self.linked_queue+0x10) if self.linked_queue else None,
                    'channel_queued_body_bytes': self.r16(transport.CHANNEL_STATE),
                    'carrier_queue_count': self.r32(self.carrier_queue+0x10) if self.carrier_queue else None,
                    'freed_list_nodes': [hex(v) for v in sorted(self.freed)]}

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
            require(pc in (base.STOP, NEXT_INTERFACE), 'Original return or declared carrier interface')
            return {'entry': hex(entry), 'terminal_pc': hex(pc),
                    'returned': None if self.stop_boundary else hex(self.u.reg_read(UC_ARM_REG_R0)),
                    'calls': list(self.calls), 'after': self.snapshot(), 'message': self.message_snapshot(),
                    'continuation': self.continuation_snapshot(), 'frame': self.frame_snapshot()}

        def deliver_timer(self, handle_word):
            handle = self.r32(handle_word)
            require(handle in self.timers and handle not in self.timer_deliveries, 'Deliver a registered timer once')
            event = self.timers[handle]
            require(int(event['handle_word'], 0) == handle_word, 'Timer owner identity')
            self.timer_deliveries.append(handle)
            result = self.invoke(int(event['callback'], 0) & ~1, event['context'])
            result['explicit_timer_delivery'] = dict(event)
            require(self.r32(handle_word) == 0, 'Original callback clears its own timer handle')
            return result
    return Replay


def suite(firmware, transport):
    base = transport.queue_base
    Replay = replay_type(transport)
    rows, coverage = [], {}
    for name in ('connected_single_frame_reaches_carrier_interface', 'same_deadline_reuses_original_timer',
                 'empty_channel_drain_does_not_frame'):
        r = Replay(firmware)
        empty = name.startswith('empty_')
        row = {'case': name, 'inputs': {'client': '0x6d', 'channel': 6, 'selector': 5,
                                       'payload': base.PAYLOAD.hex(), 'carrier_route_word': 0,
                                       'carrier_mtu': MTU, 'connection_handle': hex(CONNECTION_HANDLE),
                                       'clock_milliseconds': 1234, 'empty_channel_queue': empty},
               'channel_queue_initialization': r.channel_queue_initialization}
        if empty:
            row['schedule'] = r.invoke(transport.FLUSH, 0)
        else:
            row['producer_enqueue'] = r.invoke(0x13b46c, base.MANAGER, 5, base.INPUT, 16)
            r.u.mem_write(base.INPUT, b'\xa5'*16)
            row['upper_consumer'] = r.invoke(0x142b60, base.OBJECT)
            require(row['upper_consumer']['returned'] == '0x0' and r.critical_depth == 0 and
                    r.r32(r.linked_queue+0x10) == 1, 'Original upper consumer returns with balanced critical interface')
            require(r.r32(base.OBJECT+0x124) == 0, 'Selector5 credit consumed before framing')
            require(r.correction_message == 0x201a0100, 'Prior original message allocation remains unchanged')
            r.u.mem_write(r.transport_payload_pointer, b'\xb6'*16)
            row['input_storage_reused_before_frame'] = True
        require(len(r.timers) == 1 and r.r32(FLUSH_STATE+0x10), 'Source scheduler registers exactly one callback')
        if name == 'same_deadline_reuses_original_timer':
            old_timer = r.r32(FLUSH_STATE+0x10)
            row['second_schedule'] = r.invoke(transport.FLUSH, 0)
            require(r.r32(FLUSH_STATE+0x10) == old_timer and len(r.timers) == 1, 'Same deadline retains existing timer')
            require(not any(v['operation'] == 'controlled_timer_registration' for v in row['second_schedule']['calls']),
                    'Original duplicate schedule path does not register a new callback')
        row['carrier_queue_initialization'] = r.initialize_carrier()
        row['source_timer_delivery'] = r.deliver_timer(FLUSH_STATE+0x10)
        require(r.r32(r.linked_queue+0x10) == 0 and r.r16(transport.CHANNEL_STATE) == 0, 'Original channel queue drained')
        require(all(v == 0 for v in r.mutex_depth.values()), 'Scheduler mutex interfaces balanced')
        if empty:
            require(r.fragment_record == 0 and r.r32(r.carrier_queue+0x10) == 0 and len(r.timers) == 1,
                    'Empty normal drain builds no frame or carrier timer')
        else:
            frame = r.frame_snapshot()
            require(frame['frame'] == '03000605'+base.PAYLOAD.hex() and frame['length'] == 20 and
                    frame['mode'] == 3 and frame['original_channel_message'] == hex(r.correction_message),
                    'Original single frame and completion context')
            require(r.r32(r.carrier_queue+0x10) == 1 and len(r.timers) == 2, 'Original fragment queue and scheduled carrier callback')
            payload_allocation = next(v['address_value'] for v in r.allocations if v['bytes'] == 16)
            r.u.mem_write(payload_allocation, b'\xc7'*16)
            require(r.frame_snapshot() == frame, 'Frame owns copy after original message payload storage reuse')
            row['frame_copy_survives_message_payload_reuse'] = True
            row['carrier_timer_delivery'] = r.deliver_timer(CARRIER_HOLDER+0x48)
            require(row['carrier_timer_delivery']['returned'] is None and
                    row['carrier_timer_delivery']['terminal_pc'] == hex(NEXT_INTERFACE), 'No downstream return supplied')
            require(r.r32(r.carrier_queue+0x10) == 0 and len(r.freed) == 2, 'Original consumers removed both list nodes')
            require(r.r32(base.OBJECT+0x124) == 0 and r.critical_depth == 0, 'No completion or credit rearm invented')
        row['final'] = r.continuation_snapshot()
        rows.append(row)
        coverage.update(r.coverage)
    controlled = (base.CONTROLLED-{base.TRANSPORT}) | (transport.NEW_CONTROLLED-{transport.FLUSH}) | NEW_CONTROLLED
    reached = sorted(at for at in coverage if at < len(firmware) and at not in controlled)
    dependencies = [{'path': BASE_PATH, 'sha256': BASE_SHA}, {'path': RECEIPT_PATH, 'sha256': RECEIPT_SHA},
                    {'path': transport.BASE_PATH, 'sha256': transport.BASE_SHA},
                    {'path': transport.RECEIPT_PATH, 'sha256': transport.RECEIPT_SHA},
                    {'path': base.PAYLOAD_EVIDENCE, 'sha256': base.PAYLOAD_EVIDENCE_SHA}]
    result = {'result': 'PASS', 'source_sha256': SHA, 'source_bytes': SIZE, 'fixture_count': len(rows),
              'unicorn_version': unicorn.__version__, 'dependencies': dependencies,
              'executed_firmware_address_count': len(reached),
              'executed_firmware_address_sha256': hashlib.sha256(','.join(hex(x) for x in reached).encode()).hexdigest(),
              'controlled_entries': [hex(v) for v in sorted(controlled)], 'cases': rows,
              'limits': [
                  'Only the pinned normal client0x6d/channel6/selector5 sixteen-byte periodic input and an empty-queue control are used.',
                  'The earlier service/channel replay is imported with exact module and receipt hashes; its own queue/payload dependencies are verified recursively.',
                  'Source-installed service and callback identities, provider/admission inputs, carrier route0, MTU1024 and composite connection handle0x00100040 are supplied compatible fixture state; full boot and connection establishment are not replayed.',
                  'Original source scheduler, timer-reset callbacks, queue peeks/pops, segment copy, single-frame builder, carrier scheduler and unaggregated carrier drain execute.',
                  'Timer registration, a fixed compatible clock, scheduler mutexes, heap allocation/free and inherited guard/event/critical-section interfaces are controlled explicitly. The matching critical-section release is observed and balanced.',
                  'Both registered timer callbacks are delivered explicitly in source order. No scheduler timing, concurrency or real asynchronous execution claim is made.',
                  'The inherited diagnostic-skip hooks are retained but are not reached by these three fixtures; no diagnostic block is skipped in this continuation.',
                  'The positive cases stop immediately before0x4d2f0, after the fragment has been removed from the carrier queue. No return, transport delivery, completion callback or selector-credit restoration is fabricated.',
                  'The 20-byte result is the ordinary inner frame passed to the next service interface. This package alone does not establish a final L2CAP packet, host/inter-bud destination, AACP opcode or enable command.',
                  'Fragmentation, aggregation, other channel families and malformed inputs are outside this finite continuation.',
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
    transport = load_baseline(args.evidence_root)
    result, _ = suite(firmware, transport)
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
