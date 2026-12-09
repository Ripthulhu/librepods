#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify pinned iOS host transport evidence with stdlib only. No device I/O."""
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bluetoothd', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out is not None:
        output = args.out.resolve()
        if output == HERE or HERE in output.parents:
            parser.error('--out must be outside the evidence package directory')
    image = Image(args.bluetoothd)
    b = image.data
    assert hashlib.sha256(b).hexdigest() == IMAGE_SHA256, 'wrong bluetoothd source image'
    e = json.loads((HERE/'host-evidence.json').read_text())
    assert e['image']['sha256'] == IMAGE_SHA256
    assert len(b) == e['image']['bytes']
    for row in e['regions']:
        start, end = int(row['vm_start'],0), int(row['vm_end_exclusive'],0)
        off = image.offset(start)
        assert off == int(row['file_offset'],0), row['label']
        raw = b[off:off+end-start]
        assert raw.hex() == row['bytes_hex'], row['label']
        assert hashlib.sha256(raw).hexdigest() == row['sha256'], row['label']
    for row in e['direct_branches']:
        vm = int(row['vm'],0)
        assert branch_target(image.u32(vm),vm) == int(row['target_vm'],0), row
    for row in e['chained_rebases']:
        vm = int(row['vm'],0)
        assert image.u64(vm) == int(row['raw_word'],0), row
        assert bool(image.u64(vm) >> 63) == row['authenticated'], row
        assert image.rebase(vm) == int(row['target_vm'],0), row
    for row in e['strings']:
        assert row['value'], row
        assert image.string(int(row['vm'],0)) == row['value'], row
    for row in e['switches']:
        a = int(row['table_vm'],0)+row['index']*4
        delta = struct.unpack_from('<i',b,image.offset(a))[0]
        assert delta == row['signed_offset'], row
        assert int(row['relative_base_vm'],0)+delta == int(row['target_vm'],0), row
    for row in e['imports']:
        assert image.imported_symbol(int(row['stub_vm'],0)) == row['name'], row
    table = e['legacy_analytics_lengths']
    lengths = []
    for version, value in table['after_four_byte_record_prefix'].items():
        vm = int(table['table_vm'],0)+int(version)*table['version_stride_bytes']+table['subtype']*2
        assert struct.unpack_from('<H',b,image.offset(vm))[0] == value
        lengths.append(value)
    assert lengths == [0]*10 + [105,381]
    for row in e['legacy_log_commands']:
        slot = int(row['pointer_vm'],0)
        assert image.u64(slot) == int(row['raw_word'],0)
        assert image.rebase(slot) == int(row['name_vm'],0)
        assert image.string(int(row['name_vm'],0)) == row['name']

    # Independently decode the opcode/count immediates that drive the main claims.
    assert movz_w(image.u32(0x100263e2c)) == 0x4f
    assert movz_w(image.u32(0x1002625cc)) == 0x17
    assert movz_w(image.u32(0x100568760)) == 0x200
    assert movz_w(image.u32(0x100568764)) == 6
    for offset_site,count_site,width_site,expected_offset in [
        (0x100152a74,0x100152a78,0x100152a7c,0x21),
        (0x100152a9c,0x100152aa0,0x100152aa4,0x2b),
        (0x100152ac0,0x100152ac4,0x100152ac8,0x35),
        (0x100152ae4,0x100152ae8,0x100152aec,0x3f),
    ]:
        ins=image.u32(offset_site)
        assert ins & 0xffc00000 == 0x91000000, 'expected ADD Xd, Xn, #imm'
        assert (ins >> 10) & 0xfff == expected_offset
        assert movz_w(image.u32(count_site)) == 5
        assert movz_w(image.u32(width_site)) == 2
    result = {
        'verified': True, 'image_sha256': IMAGE_SHA256,
        'bounded_regions':len(e['regions']), 'direct_branches':len(e['direct_branches']),
        'chained_rebases':len(e['chained_rebases']), 'strings':len(e['strings']),
        'switch_entries':len(e['switches']), 'imported_symbols':len(e['imports']),
        'legacy_version_lengths':len(lengths), 'legacy_named_commands':len(e['legacy_log_commands']),
        'uarp_aacp_opcode':79, 'legacy_debug_aacp_opcode':23,
        'hardware_requests':0, 'host_or_firmware_execution':False,
        'activation_proven_for_user_capture':False,
        'mtic_decoder_beyond_xpc_boundary_traced':False,
    }
    if args.out:
        args.out.mkdir(parents=True,exist_ok=True)
        (args.out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
