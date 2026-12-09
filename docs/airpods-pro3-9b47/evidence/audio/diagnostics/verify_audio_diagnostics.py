#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 decoder diagnostics evidence against the supplied SBD1.

Standard library only. This checks exact image identity, bounded code/data,
instruction branch targets, the declared image mapping and vtable binding.
The illustrative state/histogram cases are source-derived models, not firmware
emulation or a prediction of which path a listening session took.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
IMAGE_SHA256 = 'c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf'
IMAGE_BYTES = 1582080
TEXT_VM = 0x1000000


def signed(value, bits):
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def branch_target(data, offset):
    word, = struct.unpack_from('<I', data, offset)
    if word & 0x7c000000 == 0x14000000:  # B or BL
        return offset + 4 * signed(word & 0x3ffffff, 26)
    if word & 0xff000010 == 0x54000000:  # B.cond
        return offset + 4 * signed((word >> 5) & 0x7ffff, 19)
    if word & 0x7e000000 == 0x34000000:  # CBZ/CBNZ
        return offset + 4 * signed((word >> 5) & 0x7ffff, 19)
    raise AssertionError(f'not a supported direct branch at {offset:#x}')


def movz_w(data, offset, expected_register):
    word, = struct.unpack_from('<I', data, offset)
    assert word & 0xffe00000 == 0x52800000
    assert word & 31 == expected_register
    return (word >> 5) & 0xffff


def movk_w16(data, offset, expected_register):
    word, = struct.unpack_from('<I', data, offset)
    assert word & 0xffe00000 == 0x72a00000
    assert word & 31 == expected_register
    return ((word >> 5) & 0xffff) << 16


def model_bucket(run):
    """Direct transcription of the verified helper, not emulator execution."""
    run &= 0xffffffff
    index, lower = 0, 1
    while index != 3:
        upper = lower << 1
        if lower <= run < upper:
            break
        index += 1
        lower = upper
    return index


def model_recovery(gap_run, plc_run, gaps=None, plc=None):
    gaps = list(gaps or [0] * 4)
    plc = list(plc or [0] * 4)
    if gap_run:
        gaps[model_bucket(gap_run)] = min(65535, gaps[model_bucket(gap_run)] + 1)
        plc[model_bucket(plc_run)] = min(65535, plc[model_bucket(plc_run)] + 1)
    return {'gap_histogram': gaps, 'plc_histogram': plc}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sbd1', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    data = args.sbd1.read_bytes()
    assert len(data) == IMAGE_BYTES
    assert hashlib.sha256(data).hexdigest() == IMAGE_SHA256
    evidence = json.loads((HERE / 'diagnostics-evidence.json').read_text())
    for row in evidence['regions']:
        start, end = int(row['start'], 16), int(row['end'], 16)
        assert 0 <= start < end <= len(data)
        assert hashlib.sha256(data[start:end]).hexdigest() == row['sha256'], row['label']
    for row in evidence['branches']:
        assert branch_target(data, int(row['at'], 16)) == int(row['target'], 16), row
    for row in evidence['anchors']:
        start = int(row['at'], 16)
        expected = bytes.fromhex(row['hex'])
        assert data[start:start + len(expected)] == expected, row['label']

    # Image-declared TEXT and initialized D1DATA segment, not a live RAM claim.
    assert data[0x1823e0:0x1823e4] == b'fwsg'
    assert struct.unpack_from('<III', data, 0x1823e4) == (1, 0x182340, 5)
    text_segment = struct.unpack_from('<6I8s', data, 0x182340)
    d1_segment = struct.unpack_from('<6I8s', data, 0x182380)
    assert text_segment == (0x1000000, 0, 0, 0x1176d8, 0x1176d8, 4, b'__TEXT\0\0')
    assert d1_segment == (0x114e000, 0, 0x130000, 0x9ac0, 0xad5d0, 0, b'__D1DATA')

    # Constructor ADRP+ADD resolves the installed AudioDecodeNode vtable.
    at = 0x9bd40
    instruction, = struct.unpack_from('<I', data, at)
    assert instruction & 0x9f00001f == 0x90000008
    immediate = ((instruction >> 29) & 3) | (((instruction >> 5) & 0x7ffff) << 2)
    page = ((TEXT_VM + at) & ~0xfff) + (signed(immediate, 21) << 12)
    add, = struct.unpack_from('<I', data, at + 4)
    assert add & 0xffc003ff == 0x91000108
    vtable_vm = page + ((add >> 10) & 0xfff)
    assert vtable_vm == 0x11527e8
    vtable_file = 0x130000 + vtable_vm - 0x114e000
    assert vtable_file == 0x1347e8
    assert struct.unpack_from('<Q', data, vtable_file + 0x110)[0] == TEXT_VM + 0x9a2d8

    # Decode the actual constants and return values in the state-rank helper.
    for row in evidence['state_ranks']:
        value = movz_w(data, int(row['low_instruction'], 16), 8)
        value |= movk_w16(data, int(row['high_instruction'], 16), 8)
        assert value.to_bytes(4, 'big').decode() == row['fourcc']
        assert movz_w(data, int(row['return_instruction'], 16), 0) == row['rank']
    assert movz_w(data, 0x1fad0, 8) == 0x6a
    assert movz_w(data, 0x1fad4, 9) == 5
    assert movz_w(data, 0x1fab0, 8) == 0x6b
    assert movz_w(data, 0x1fab4, 9) == 4
    assert movz_w(data, 0x9be80, 20) == 2

    cases = {str(n): model_bucket(n) for n in (0, 1, 2, 3, 4, 7, 8, 65535, 0xffffffff)}
    assert cases == {'0': 3, '1': 0, '2': 1, '3': 1, '4': 2, '7': 2,
                     '8': 3, '65535': 3, '4294967295': 3}
    zero_plc = model_recovery(1, 0)
    assert zero_plc == {'gap_histogram': [1, 0, 0, 0], 'plc_histogram': [0, 0, 0, 1]}
    assert model_recovery(0, 8) == {'gap_histogram': [0] * 4, 'plc_histogram': [0] * 4}
    assert model_recovery(1, 0, [65535] * 4, [65535] * 4) == {
        'gap_histogram': [65535] * 4, 'plc_histogram': [65535] * 4}

    result = {
        'image_sha256': IMAGE_SHA256,
        'bounded_regions_verified': len(evidence['regions']),
        'direct_branches_verified': len(evidence['branches']),
        'byte_anchors_verified': len(evidence['anchors']),
        'state_ranks_verified': len(evidence['state_ranks']),
        'decoder_notification_vtable_verified': True,
        'source_derived_bucket_cases': cases,
        'source_derived_zero_plc_recovery_case': zero_plc,
        'models_are_not_firmware_emulation': True,
        'host_export_established': False,
        'all_checks_passed': True,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
