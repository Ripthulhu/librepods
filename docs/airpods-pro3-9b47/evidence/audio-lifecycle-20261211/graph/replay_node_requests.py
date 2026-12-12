#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Original 9B47 DSP node state aggregation, with controlled lookup/callbacks.

Client/property lookup and notification results are fixture boundaries. Original
instructions update requests, select the maximum state, validate transitions,
dispatch notifications and handle errors. Decoder completion is not simulated;
logging-only skips are listed. No device or network access.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import unicorn
from unicorn import Uc, UC_ARCH_ARM64, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm64_const import *

SHA = 'c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf'
TEXT = 0x01000000
OBJ, CLIENTS, VECTOR = 0x40010000, 0x40011000, 0x40012000
POINTERS, ENTRIES, PROPERTIES = 0x40013000, 0x40014000, 0x40015000
CURRENT_PROPERTY, TARGET_PROPERTY = 0x40016000, 0x40016040
FLAG, LOGGER, LOG_VTABLE = 0x40017000, 0x40018000, 0x40018100
LOG_CALL, STOP, SP = 0x400f0000, 0x400f0100, 0x401f0000


def fourcc(s):
    return int.from_bytes(s.encode('ascii'), 'big')


def label(n):
    return n.to_bytes(4, 'big').decode('ascii', errors='replace')


class Replay:
    def __init__(self, firmware, current, requests, target=None, callback_status=0):
        self.u = Uc(UC_ARCH_ARM64, UC_MODE_ARM)
        self.u.mem_map(TEXT, 0x300000)
        for at in range(0x182340, 0x1823e0, 32):
            vm, _, off, size, _, _, _ = struct.unpack_from('<6I8s', firmware, at)
            if size:
                self.u.mem_write(vm, firmware[off:off+size])
        self.u.mem_map(0x03000000, 0xb0000)
        self.u.mem_map(0x40000000, 0x200000)
        for p in (STOP, LOG_CALL):
            self.u.mem_write(p, bytes.fromhex('c0035fd6'))
        self.client_ids = sorted(requests)
        self.callback_status = callback_status
        self.notifications, self.lookups, self.skipped_logs = [], [], []
        self.steps = 0
        self.w64(OBJ, 0x011527e8)
        self.w64(OBJ + 0x18, PROPERTIES)
        self.w64(OBJ + 0x38, CLIENTS)
        self.w32(OBJ + 0x40, fourcc(current))
        self.w64(CLIENTS + 8, VECTOR)
        self.w64(VECTOR + 8, POINTERS)
        self.w64(VECTOR + 0x18, len(self.client_ids))
        for i, client in enumerate(self.client_ids):
            ptr = ENTRIES + 0x20*i
            self.w64(POINTERS + 8*i, ptr)
            self.w32(ptr, fourcc(requests[client]))
            self.w32(ptr + 4, client)
        self.u.mem_write(CURRENT_PROPERTY, b'\x02')
        self.w64(CURRENT_PROPERTY + 8, OBJ + 0x40)
        self.u.mem_write(TARGET_PROPERTY, b'\x00')
        self.w32(TARGET_PROPERTY + 8, fourcc(target or current))
        self.u.mem_write(FLAG, b'\xa5')
        self.w64(TEXT + 0x14db78, LOGGER)
        self.w64(LOGGER, LOG_VTABLE)
        self.w64(LOG_VTABLE, LOG_CALL)
        self.u.hook_add(UC_HOOK_CODE, self.hook)

    def w32(self, at, n):
        self.u.mem_write(at, struct.pack('<I', n))

    def w64(self, at, n):
        self.u.mem_write(at, struct.pack('<Q', n))

    def r32(self, at):
        return struct.unpack('<I', self.u.mem_read(at, 4))[0]

    def ret(self, value=0):
        self.u.reg_write(UC_ARM64_REG_X0, value)
        self.u.reg_write(UC_ARM64_REG_PC, self.u.reg_read(UC_ARM64_REG_X30))

    def hook(self, u, address, size, data):
        self.steps += 1
        if address == STOP:
            u.emu_stop()
            return
        if address == LOG_CALL:
            self.ret(LOGGER)
            return
        off = address - TEXT
        if off == 0x1fc28:
            client = u.reg_read(UC_ARM64_REG_X1) & 0xffffffff
            assert client in self.client_ids
            self.lookups.append({'kind': 'registered-client', 'id': client})
            u.reg_write(UC_ARM64_REG_X1, self.client_ids.index(client))
            self.ret(VECTOR)
        elif off == 0x1c2cc:
            prop = u.reg_read(UC_ARM64_REG_X1) & 0xffffffff
            assert prop in (0x64, 0x65), hex(prop)
            self.lookups.append({'kind': 'property', 'id': hex(prop)})
            self.ret(CURRENT_PROPERTY if prop == 0x64 else TARGET_PROPERTY)
        elif off == 0x9a2d8:
            assert u.reg_read(UC_ARM64_REG_X0) == OBJ
            self.notifications.append({
                'client': u.reg_read(UC_ARM64_REG_X1) & 0xffffffff,
                'notification': hex(u.reg_read(UC_ARM64_REG_X2) & 0xffffffff),
                'controlled_status': hex(self.callback_status),
            })
            self.ret(self.callback_status)
        else:
            logging_skips = {
                0x20718: 0x20794, 0x20818: 0x208ac, 0x20838: 0x208ac,
                0x20870: 0x208ac, 0x20890: 0x208ac,
            }
            if off in logging_skips:
                self.skipped_logs.append([hex(off), hex(logging_skips[off])])
                u.reg_write(UC_ARM64_REG_PC, TEXT + logging_skips[off])

    def request_values(self):
        return {str(client): label(self.r32(ENTRIES + 0x20*i))
                for i, client in enumerate(self.client_ids)}

    def run(self, name, client, requested, expected):
        before = {
            'current': label(self.r32(OBJ + 0x40)),
            'target': label(self.r32(TARGET_PROPERTY + 8)),
            'requests': self.request_values(),
        }
        for reg, value in (
            (UC_ARM64_REG_SP, SP), (UC_ARM64_REG_X30, STOP),
            (UC_ARM64_REG_X0, OBJ), (UC_ARM64_REG_X1, client),
            (UC_ARM64_REG_X2, fourcc(requested)), (UC_ARM64_REG_X3, FLAG),
        ):
            self.u.reg_write(reg, value)
        try:
            self.u.emu_start(TEXT + 0x20574, STOP + 4, count=50000)
        except unicorn.UcError as exc:
            raise RuntimeError(f'{name}: PC={self.u.reg_read(UC_ARM64_REG_PC):#x}: {exc}') from exc
        assert self.u.reg_read(UC_ARM64_REG_PC) == STOP, name
        result = {
            'name': name, 'before': before, 'request': {'client': client, 'state': requested},
            'return': hex(self.u.reg_read(UC_ARM64_REG_X0) & 0xffffffff),
            'current_after': label(self.r32(OBJ + 0x40)),
            'target_after': label(self.r32(TARGET_PROPERTY + 8)),
            'requests_after': self.request_values(), 'notifications': self.notifications,
            'flag_after': self.u.mem_read(FLAG, 1)[0], 'steps': self.steps,
            'controlled_lookups': self.lookups, 'logging_only_skips': self.skipped_logs,
        }
        actual = (result['return'], result['current_after'], result['target_after'],
                  result['requests_after'][str(client)],
                  [int(item['notification'], 16) for item in self.notifications])
        assert actual == expected, (name, actual, expected)
        result['passed'] = True
        return result

    def helper(self, offset, first, second):
        for reg, value in ((UC_ARM64_REG_SP, SP), (UC_ARM64_REG_X30, STOP),
                           (UC_ARM64_REG_X0, first), (UC_ARM64_REG_X1, second)):
            self.u.reg_write(reg, value)
        self.u.emu_start(TEXT + offset, STOP + 4, count=5000)
        assert self.u.reg_read(UC_ARM64_REG_PC) == STOP
        return self.u.reg_read(UC_ARM64_REG_X0) & 0xffffffff


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('firmware', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    firmware = args.firmware.read_bytes()
    assert hashlib.sha256(firmware).hexdigest() == SHA, 'Wrong firmware image'
    err = 0xe00002d6
    cases = [
        ('single client primes to running', 'prme', {11: 'prme', 22: 'idle'}, None, 0,
         11, 'runn', ('0x0', 'prme', 'runn', 'runn', [5])),
        ('running request is idempotent', 'runn', {11: 'runn', 22: 'idle'}, None, 0,
         11, 'runn', ('0x0', 'runn', 'runn', 'runn', [])),
        ('other running client prevents downward transition', 'runn', {11: 'runn', 22: 'runn'}, None, 0,
         11, 'prme', ('0x0', 'runn', 'runn', 'prme', [])),
        ('resuming client under running aggregate has no notification', 'runn', {11: 'prme', 22: 'runn'}, None, 0,
         11, 'runn', ('0x0', 'runn', 'runn', 'runn', [])),
        ('last running client moves aggregate down to powered', 'runn', {11: 'runn', 22: 'pwrd'}, None, 0,
         11, 'pwrd', ('0x0', 'runn', 'pwrd', 'pwrd', [0x6a])),
        ('lower client request does not change higher aggregate', 'prme', {11: 'prme', 22: 'pwrd'}, None, 0,
         22, 'idle', ('0x0', 'prme', 'prme', 'idle', [])),
        ('upward callback failure restores target and this request', 'prme', {11: 'idle', 22: 'prme'}, None, err,
         11, 'runn', (hex(err), 'prme', 'prme', 'idle', [5])),
        ('downward callback failure commits target to current locally', 'runn', {11: 'runn', 22: 'pwrd'}, None, err,
         11, 'pwrd', (hex(err), 'pwrd', 'pwrd', 'pwrd', [0x6a])),
        ('pending different target rejects after request record update', 'prme', {11: 'runn', 22: 'idle'}, 'runn', 0,
         11, 'prme', ('0xe00002bc', 'prme', 'runn', 'prme', [])),
        ('pending matching target can dispatch again', 'prme', {11: 'runn', 22: 'idle'}, 'runn', 0,
         11, 'runn', ('0x0', 'prme', 'runn', 'runn', [5])),
        ('nonadjacent aggregate rejects after request record update', 'idle', {11: 'idle', 22: 'idle'}, None, 0,
         11, 'runn', ('0xe00002c9', 'idle', 'idle', 'runn', [])),
        ('running downward step skips primed and rejects it', 'runn', {11: 'runn', 22: 'idle'}, None, 0,
         11, 'prme', ('0xe00002c9', 'runn', 'runn', 'prme', [])),
    ]
    results = [Replay(firmware, current, requests, target, status).run(name, client, request, expected)
               for name, current, requests, target, status, client, request, expected in cases]
    walks = []
    for state, up, down, up_note, down_note in (
        ('idle', 'pw0 ', 'undf', 1, 0), ('pw0 ', 'pw1 ', 'idle', 2, 0x6d),
        ('pw1 ', 'pwrd', 'pw0 ', 3, 0x6c), ('pwrd', 'prme', 'pw1 ', 4, 0x6b),
        ('prme', 'runn', 'pwrd', 5, 0x6a), ('runn', 'undf', 'pwrd', 0, 0x6a),
    ):
        for direction, next_state, notification in ((1, up, up_note), (0, down, down_note)):
            replay = Replay(firmware, state, {11: state})
            actual_next = label(replay.helper(0x1f42c, fourcc(state), direction))
            actual_note = replay.helper(0x1fa14, fourcc(state), direction)
            assert (actual_next, actual_note) == (next_state, notification)
            walks.append({'state': state, 'direction': 'up' if direction else 'down',
                          'next': actual_next, 'notification': hex(actual_note), 'passed': True})
    output = {
        'firmware': {'name': 'sbd1.bin', 'sha256': SHA, 'bytes': len(firmware)},
        'unicorn': unicorn.__version__,
        'entry': 'TEXT+0x20574',
        'scope': 'Original node request instructions with synthetic registered clients and property objects.',
        'controlled_boundaries': [
            '0x1fc28: registered client lookup returns synthetic vector and index',
            '0x1c2cc: property lookup returns synthetic typed properties 0x64/0x65',
            '0x9a2d8: installed decoder notification entry records arguments and returns a chosen status',
            'logger virtual call returns fixture logger; listed logging-only instruction ranges are skipped',
        ],
        'limits': [
            'Decoder reset and asynchronous completion instructions are not run in this replay.',
            'A successful callback does not automatically acknowledge target as current in this fixture.',
            'Client IDs are synthetic and are not identified with physical devices or host applications.',
            'Rejected request postconditions describe this local function, not later framework recovery.',
        ],
        'passed': len(results) + len(walks), 'node_request_cases': results, 'state_step_cases': walks,
    }
    encoded = json.dumps(output, indent=2) + '\n'
    if args.output:
        args.output.write_text(encoded)
    print(json.dumps({'passed': len(results) + len(walks), 'output': str(args.output) if args.output else None}))


if __name__ == '__main__':
    main()
