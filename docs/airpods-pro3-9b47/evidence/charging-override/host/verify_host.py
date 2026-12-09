#!/usr/bin/env python3
"""Verify pinned host evidence without executing the proprietary code.

Only Python's standard library is required. Public source files may be named
as in their repository or with the -26.1 suffix used during local analysis.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct


def signed(value, bits):
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def import_for_stub(data, address):
    """Resolve an authenticated stub using Mach-O's indirect symbol table."""
    if data[:4] != b'\xcf\xfa\xed\xfe':
        raise ValueError('Expected a little-endian 64-bit Mach-O')
    count = struct.unpack_from('<I', data, 16)[0]
    cursor = 32
    symbols = indirect = section = None
    for _ in range(count):
        command, size = struct.unpack_from('<II', data, cursor)
        if command == 2:
            symbols = struct.unpack_from('<IIII', data, cursor + 8)
        elif command == 11:
            indirect = struct.unpack_from('<18I', data, cursor + 8)[12]
        elif command == 0x19:
            sections = struct.unpack_from('<I', data, cursor + 64)[0]
            for index in range(sections):
                off = cursor + 72 + 80 * index
                name = data[off:off + 16].split(b'\0')[0]
                if name == b'__auth_stubs':
                    vm, size_bytes = struct.unpack_from('<QQ', data, off + 32)
                    first, stride = struct.unpack_from('<II', data, off + 68)
                    section = vm, size_bytes, first, stride
        cursor += size
    if symbols is None or indirect is None or section is None:
        raise ValueError('Required Mach-O tables are absent')
    vm, size_bytes, first, stride = section
    if not (vm <= address < vm + size_bytes and (address - vm) % stride == 0):
        raise ValueError('Address is not a stub boundary')
    slot = first + (address - vm) // stride
    symbol_index = struct.unpack_from('<I', data, indirect + slot * 4)[0]
    symbol_offset, symbol_count, string_offset, _ = symbols
    if symbol_index >= symbol_count:
        raise ValueError('Invalid indirect symbol index')
    name_offset = struct.unpack_from('<I', data, symbol_offset + symbol_index * 16)[0]
    start = string_offset + name_offset
    end = data.index(0, start)
    return data[start:end].decode(), slot, symbol_index


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--ios-bluetoothd', type=Path, required=True)
    ap.add_argument('--ios-mobilebluetooth', type=Path, required=True)
    ap.add_argument('--public-source-dir', type=Path)
    ap.add_argument('--out', type=Path, required=True)
    args = ap.parse_args()
    root = Path(__file__).resolve().parent
    spec = json.loads((root / 'proof-spec.json').read_text())
    blobs = {'ios_bluetoothd': args.ios_bluetoothd.read_bytes(),
             'ios_mobilebluetooth': args.ios_mobilebluetooth.read_bytes()}
    checks = []

    def check(label, actual, expected):
        checks.append({'name': label, 'passed': actual == expected,
                       'actual': actual, 'expected': expected})

    for name, metadata in spec['sources'].items():
        check(name + ' size', len(blobs[name]), metadata['size'])
        check(name + ' SHA-256', hashlib.sha256(blobs[name]).hexdigest(), metadata['sha256'])
    for entry in spec['regions']:
        off = int(entry['offset'], 16)
        data = blobs[entry['source']][off:off + entry['length']]
        check(entry['label'], hashlib.sha256(data).hexdigest(), entry['sha256'])
    for entry in spec['strings']:
        off = int(entry['offset'], 16)
        expected = entry['text'].encode() + b'\0'
        actual = blobs[entry['source']][off:off + len(expected)]
        check(entry['label'] + ' string', actual.hex(), expected.hex())
    for entry in spec['words']:
        off = int(entry['offset'], 16)
        actual = int.from_bytes(blobs[entry['source']][off:off + entry['width']], 'little')
        check(entry['label'], hex(actual), entry['value'])
    data = blobs['ios_bluetoothd']
    for off, target, label in [
        (0x567ea0, 0x1008f8584, 'Timestamp sender calls gettimeofday'),
        (0x56804c, 0x10040bcf4, 'Timestamp sender calls device dispatcher'),
        (0x42b45c, 0x10026272c, 'Timestamp virtual callback calls opcode 0x1B builder'),
        (0x22c6d8, 0x100416e48, 'Event type 12 calls DEOC wrapper'),
        (0x416f30, 0x1002646e4, 'DEOC wrapper calls opcode 0x59 serializer'),
        (0x74d744, 0x1005c4760, 'Legacy XPC custom-message handler calls accessory manager'),
        (0x5c4928, 0x1004086f4, 'Legacy custom-message manager calls shared dispatcher'),
        (0x1b550c, 0x1002624c4, 'Custom-message callback calls opcode 0x17 serializer'),
    ]:
        word = struct.unpack_from('<I', data, off)[0]
        actual = off + 0x100000000 + signed(word & 0x3ffffff, 26) * 4
        check(label + ' BL encoding', word & 0xfc000000, 0x94000000)
        check(label + ' destination', hex(actual), hex(target))
    value = struct.unpack_from('<i', data, 0x1ca42c)[0]
    check('Event type 12 jump-table destination', hex(0x10022c50c + value), '0x10022c6a4')
    value = struct.unpack_from('<i', data, 0x91a7e8)[0]
    check('Objective-C method implementation', hex(0x10091a7e8 + value), '0x10022c3f4')
    for off, target, label in [(0xba2730, 0x1b54a0, 'Custom-message vtable slot 0x10'),
                               (0xba2780, 0x42b380, 'Timestamp vtable slot 0x60')]:
        value = struct.unpack_from('<Q', data, off)[0]
        check(label + ' image-relative target', hex(value & 0xffffffff), hex(target))
    imported, slot, symbol = import_for_stub(data, 0x1008f8584)
    check('Timestamp source import', imported, '_gettimeofday')
    check('gettimeofday indirect slot', slot, 802)
    check('gettimeofday symbol index', symbol, 1178)
    manifest = json.loads((root / 'public-source-manifest.json').read_text())
    public_status = 'not supplied; hashes retained for independent reproduction'
    if args.public_source_dir:
        public_status = 'checked'
        for item in manifest['files']:
            path = args.public_source_dir / item['local_name']
            if not path.exists():
                path = args.public_source_dir / item['name']
            content = path.read_bytes()
            check(item['name'] + ' size', len(content), item['size'])
            check(item['name'] + ' SHA-256', hashlib.sha256(content).hexdigest(), item['sha256'])
            git_id = hashlib.sha1(b'blob ' + str(len(content)).encode() + b'\0' + content).hexdigest()
            check(item['name'] + ' repository blob identity', git_id, item['git_blob_sha1'])
    result = {'schema': 1, 'passed': all(c['passed'] for c in checks),
              'check_count': len(checks), 'public_sources': public_status,
              'scope': spec['scope'], 'checks': checks}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({k: result[k] for k in ('passed', 'check_count', 'public_sources')}))
    return 0 if result['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
