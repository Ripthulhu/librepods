#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only Mach-O helpers from the published audio-transport host verifier."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

if not __debug__:
    raise SystemExit('Verification requires assertions; do not run Python with -O or -OO.')

HERE = Path(__file__).resolve().parent
IMAGE_SHA256 = '5b90a9cb1f1b79cbc195476f0eeaecf2c9ffb47a7591465d8952693767cbf377'


class Image:
    def __init__(self, path):
        self.data = b = path.read_bytes()
        assert b[:4] == b'\xcf\xfa\xed\xfe', 'expected a thin 64-bit little-endian Mach-O'
        self.segments = []
        self.stubs = []
        self.pointer_formats = {}
        self.symtab = self.dysymtab = None
        fixups = None
        p = 32
        for _ in range(struct.unpack_from('<I', b, 16)[0]):
            cmd, size = struct.unpack_from('<II', b, p)
            assert size >= 8 and p + size <= len(b)
            if cmd == 0x19:
                name = b[p+8:p+24].split(b'\0')[0].decode()
                vm, vs, off, fs = struct.unpack_from('<QQQQ', b, p+24)
                self.segments.append((name, vm, vs, off, fs))
                count = struct.unpack_from('<I', b, p+64)[0]
                for i in range(count):
                    s = p + 72 + 80*i
                    sn = b[s:s+16].split(b'\0')[0].decode()
                    va, sz = struct.unpack_from('<QQ', b, s+32)
                    r1, r2 = struct.unpack_from('<II', b, s+68)
                    if r2 and 'stub' in sn:
                        self.stubs.append((va, sz, r1, r2))
            elif cmd == 2:
                self.symtab = struct.unpack_from('<IIII', b, p+8)
            elif cmd == 11:
                self.dysymtab = struct.unpack_from('<18I', b, p+8)
            elif cmd == 0x80000034:
                fixups = struct.unpack_from('<II', b, p+8)
            p += size
        self.base = next(vm for name,vm,_,_,_ in self.segments if name == '__TEXT')
        assert fixups is not None
        f, fsize = fixups
        starts = f + struct.unpack_from('<7I', b, f)[1]
        count = struct.unpack_from('<I', b, starts)[0]
        assert count == len(self.segments)
        for i in range(count):
            rel = struct.unpack_from('<I', b, starts+4+4*i)[0]
            if rel:
                _, page_size, fmt, seg_offset, _, _ = struct.unpack_from('<IHHQIH', b, starts+rel)
                assert page_size == 16384
                assert self.segments[i][1] == self.base + seg_offset
                self.pointer_formats[i] = fmt

    def offset(self, vm):
        for _,va,_,off,size in self.segments:
            if va <= vm < va + size:
                return off + vm - va
        raise ValueError(f'no file-backed mapping for {vm:#x}')

    def u32(self, vm):
        return struct.unpack_from('<I', self.data, self.offset(vm))[0]

    def u64(self, vm):
        return struct.unpack_from('<Q', self.data, self.offset(vm))[0]

    def string(self, vm):
        off = self.offset(vm)
        end = self.data.index(0, off)
        return self.data[off:end].decode()

    def rebase(self, vm):
        index = next(i for i,(_,va,size,_,_) in enumerate(self.segments) if va <= vm < va+size)
        assert self.pointer_formats[index] == 12, 'expected DYLD_CHAINED_PTR_ARM64E_USERLAND24'
        raw = self.u64(vm)
        assert not (raw >> 62) & 1, 'bind is not a rebase'
        if raw >> 63:
            return self.base + (raw & 0xffffffff)
        # Unauthenticated ARM64E_USERLAND24 rebase: target43 and high8.
        return (self.base + (raw & ((1 << 43)-1))) | (((raw >> 43) & 255) << 56)

    def imported_symbol(self, stub):
        for va,size,reserved1,width in self.stubs:
            if va <= stub < va+size:
                assert (stub-va) % width == 0
                index = reserved1 + (stub-va)//width
                indirect = struct.unpack_from('<I', self.data, self.dysymtab[12]+index*4)[0]
                assert not indirect & 0xc0000000
                name_index = struct.unpack_from('<I', self.data, self.symtab[0]+indirect*16)[0]
                start = self.symtab[2]+name_index
                end = self.data.index(0, start)
                return self.data[start:end].decode()
        raise ValueError('not an imported stub')


def branch_target(ins, vm):
    assert ins & 0x7c000000 == 0x14000000, 'expected B or BL'
    imm = ins & 0x3ffffff
    if imm & (1 << 25):
        imm -= 1 << 26
    return vm + imm*4


def movz_w(ins):
    assert ins & 0xff800000 == 0x52800000, 'expected MOVZ Wn'
    return ((ins >> 5) & 0xffff) << (((ins >> 21) & 3)*16)

