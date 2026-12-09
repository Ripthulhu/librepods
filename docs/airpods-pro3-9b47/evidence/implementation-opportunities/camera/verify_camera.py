#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify pinned iOS gesture routing and LibrePods' camera implementation gap.

Standard library plus the adjacent host_image.py only. No device or network I/O.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
from host_image import Image, branch_target, IMAGE_SHA256

HERE = Path(__file__).resolve().parent


def main():
    if not __debug__:
        raise RuntimeError('Run without -O or PYTHONOPTIMIZE')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bluetoothd', type=Path, required=True)
    parser.add_argument('--repo', type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence directory')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    m = Image(args.bluetoothd)
    assert len(m.data) == spec['image']['bytes']
    assert hashlib.sha256(m.data).hexdigest() == IMAGE_SHA256 == spec['image']['sha256']
    for row in spec['regions']:
        start, end = int(row['vm_start'],0), int(row['vm_end_exclusive'],0)
        off = m.offset(start)
        assert off == int(row['file_offset'],0)
        raw = m.data[off:off+end-start]
        assert raw.hex() == row['bytes_hex'], row['label']
        assert hashlib.sha256(raw).hexdigest() == row['sha256'], row['label']
    for row in spec['direct_branches']:
        vm = int(row['vm'],0)
        assert branch_target(m.u32(vm),vm) == int(row['target_vm'],0), row
    for row in spec['pointers']:
        vm = int(row['vm'],0)
        assert m.u64(vm) == int(row['raw_word'],0)
        assert m.rebase(vm) == int(row['target_vm'],0), row
    for row in spec['strings']:
        assert m.string(int(row['vm'],0)) == row['value'], row
    for row in spec['switches']:
        slot = int(row['table_vm'],0)+4*row['index']
        value = struct.unpack_from('<i',m.data,m.offset(slot))[0]
        assert value == row['signed_offset']
        assert int(row['relative_base_vm'],0)+value == int(row['target_vm'],0)
    for row in spec['methods']:
        vm = int(row['entry_vm'],0)
        name, _, implementation = struct.unpack_from('<iii',m.data,m.offset(vm))
        assert m.string(m.rebase(vm+name)) == row['selector']
        assert vm+8+implementation == int(row['implementation_vm'],0)
    for row in spec['imports']:
        assert m.imported_symbol(int(row['stub_vm'],0)) == row['name']
    for row in spec['anchors']:
        off = m.offset(int(row['vm'],0))
        raw = bytes.fromhex(row['bytes_hex'])
        assert m.data[off:off+len(raw)] == raw, row['meaning']
    verified_source_files = 0
    for row in spec['source_files']:
        for excerpt in row['excerpts']:
            assert hashlib.sha256(excerpt['text'].encode()).hexdigest() == excerpt['sha256']
        if args.repo:
            data = (args.repo/row['path']).read_bytes()
            assert hashlib.sha256(data).hexdigest() == row['sha256'], row['path']
            lines = data.decode().splitlines(keepends=True)
            for excerpt in row['excerpts']:
                assert ''.join(lines[excerpt['line_start']-1:excerpt['line_end']]) == excerpt['text']
            verified_source_files += 1
    result = {
        'all_passed': True,
        'host_sha256': IMAGE_SHA256,
        'bounded_regions_verified': len(spec['regions']),
        'bounded_code_bytes_verified': sum(int(r['vm_end_exclusive'],0)-int(r['vm_start'],0) for r in spec['regions']),
        'direct_branches_verified': len(spec['direct_branches']),
        'chained_pointers_verified': len(spec['pointers']),
        'strings_verified': len(spec['strings']),
        'relative_switch_entries_verified': len(spec['switches']),
        'objc_method_records_verified': len(spec['methods']),
        'imported_symbols_verified': len(spec['imports']),
        'semantic_anchors_verified': len(spec['anchors']),
        'repository_source_files_verified': verified_source_files,
        'route': {'aacp_opcode':'0x19','native_gesture_bytes':2,'host_accessory_event_type':9,
                  'xpc_message_type':'AcRc','xpc_event_type_key':'acET','xpc_data_key':'acMd',
                  'xpc_source_device_key':'srcD','recipient_internal_flags_mask':'0x2000'},
        'outgoing_event_type_9_rejected_by_audited_sender': True,
        'apple_camera_activation_transaction_recovered': False,
        'camera_operation_tested_on_android': False,
        'device_requests_sent': 0,
    }
    if args.out:
        args.out.mkdir(parents=True,exist_ok=True)
        (args.out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
