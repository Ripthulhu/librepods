#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded ordinary local-completion source against the pinned 9B47 image.

Checks independent image bytes, Thumb boundaries, selected instruction semantics,
direct branches, initialized DATA callback mapping and complete replay coverage.
It does not execute firmware or access a device or network.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_GRP_JUMP, CS_GRP_CALL
from capstone.arm_const import ARM_OP_IMM

HERE = Path(__file__).resolve().parent
SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'
SIZE = 2546848


def require(value, label):
    if not value:
        raise AssertionError(label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args()
    blob = args.rkof.read_bytes()
    require(len(blob) == SIZE and hashlib.sha256(blob).hexdigest() == SHA, 'Pinned private image')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image'] == {'name': 'rkof.bin', 'bytes': SIZE, 'sha256': SHA}, 'Declared image identity')
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    decoder.detail = True
    lines = ['9B47 bounded ordinary local-completion source and credit continuation',
             'RKOF SHA-256: '+SHA,
             'Addresses are RKOF file offsets unless explicitly labeled RAM.',
             'Data ranges are words, not disassembled instructions.', '']
    byte_count = 0
    ranges = []
    code = []
    for region in spec['regions']:
        start, end = int(region['start'], 0), int(region['end_exclusive'], 0)
        require(0 <= start < end <= len(blob), region['label']+' bounds')
        require(all(end <= a or start >= z for a, z in ranges), 'Nonoverlapping declared regions')
        ranges.append((start, end))
        data = blob[start:end]
        require(hashlib.sha256(data).hexdigest() == region['sha256'], region['label']+' bytes')
        byte_count += len(data)
        lines += [f"## {region['label']}: {start:#x}..{end:#x} exclusive, {region['kind']}",
                  'SHA-256: '+region['sha256']]
        if region['kind'] == 'code':
            code.append((start, end))
            instructions = list(decoder.disasm(data, start))
            require(sum(i.size for i in instructions) == len(data), region['label']+' complete Thumb instructions')
            lines += [f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}'.rstrip()
                      for i in instructions]
        else:
            require(region['kind'] == 'data' and start % 4 == 0 and len(data) % 4 == 0,
                    'Separate aligned data words')
            lines += [f'{p:08x} {struct.unpack_from("<I", blob, p)[0]:08x}' for p in range(start, end, 4)]
        lines.append('')
    for word in spec['words']:
        at = int(word['at'], 0)
        require(struct.unpack_from('<I', blob, at)[0] == int(word['value'], 0), word['label'])
        require(any(a <= at and at+4 <= z for a, z in ranges), 'Bounded word '+word['at'])
    for anchor in spec['instruction_anchors']:
        at = int(anchor['at'], 0)
        insn = next(decoder.disasm(blob[at:at+4], at))
        require(insn.bytes.hex() == anchor['bytes'], 'Anchor bytes '+anchor['at'])
        require((insn.mnemonic, insn.op_str) == (anchor['mnemonic'], anchor['operands']),
                'Anchor interpretation '+anchor['at'])
        require(any(a <= at and at+insn.size <= z for a, z in code), 'Bounded anchor '+anchor['at'])
    for branch in spec['direct_branches']:
        at = int(branch['at'], 0)
        insn = next(decoder.disasm(blob[at:at+4], at))
        require((insn.group(CS_GRP_JUMP) or insn.group(CS_GRP_CALL)) and
                insn.operands[-1].type == ARM_OP_IMM, 'Direct branch '+branch['at'])
        require(insn.operands[-1].imm == int(branch['target'], 0), 'Branch target '+branch['at'])
    u32 = lambda p: struct.unpack_from('<I', blob, p)[0]
    segment = struct.unpack_from('<6I8s', blob, 0x26dc60)
    require(segment == (0x20000000, 0, 0x260000, 0xdc28, 0x11a220, 0, b'__DATA\0\0'),
            'Initialized DATA mapping')
    require(0x260000 + (0x2000b740 - 0x20000000) == 0x26b740 and
            u32(0x26b748) == 0x489e9, 'Original registered application completion slot')
    require(u32(0x36324) == 0x10010 and u32(0x3632c) + 0x20 == 0x2000b740,
            'Bootstrap selects service16 and its initialized callback table')
    require(u32(0x36330) == 0x22b584 and u32(0x22b590) == 0x36a95,
            'Carrier-installed channel completion slot')
    require(u32(0x4d474) == 0x4cd49 and u32(0x4bf6c) == 0x4c095 and
            u32(0x4bf70) == 0x4c0cf, 'Normal service, lower and error-event callback installation')
    require(u32(0x66b28) == 0x66b2d and u32(0x69180) == 0x69185,
            'Two scheduled local-availability wrappers')
    reached = spec['executed_firmware_addresses']
    require(len(reached) == len(set(reached)), 'Unique observed original addresses')
    for address in reached:
        at = int(address, 0)
        insn = next(decoder.disasm(blob[at:at+4], at))
        require(any(a <= at and at+insn.size <= z for a, z in code),
                'Complete original instruction coverage '+address)
    replay = json.loads((HERE/'replay-results.json').read_text())
    require(reached == replay['executed_firmware_addresses'] and
            len(reached) == replay['executed_firmware_address_count'] and
            hashlib.sha256(','.join(reached).encode()).hexdigest() == replay['executed_firmware_address_sha256'],
            'Source specification matches finite replay receipt')
    lines += ['## Selected source words']
    lines += [f"{w['label']}: [{w['at']}] = {w['value']}" for w in spec['words']]
    proof = '\n'.join(lines)+'\n'
    if args.proof:
        args.proof.write_text(proof)
    result = {'result': 'PASS', 'source_sha256': SHA, 'bounded_regions': len(spec['regions']),
              'bounded_region_bytes': byte_count, 'words': len(spec['words']),
              'instruction_anchors': len(spec['instruction_anchors']),
              'direct_branches': len(spec['direct_branches']),
              'executed_firmware_addresses_covered': len(reached),
              'proof_sha256': hashlib.sha256(proof.encode()).hexdigest(),
              'selected_routes': {'zero_status_producer': '0x66854', 'zero_event_wrapper': '0x66b2c',
                                  'local_error_event_wrapper': '0x4c0ce', 'lower_callback': '0x4c094',
                                  'service_callback': '0x4cd48', 'registered_callback': '0x489e8',
                                  'channel_completion': '0x36a94', 'credit_rearm': '0x1429ac',
                                  'next_boundary': '0x36b7c'},
              'limits': ['Two finite ordinary compatible scheduled events execute original callback dispatch through credit rearm. Source ranges additionally identify local capacity/error event producers; complete submission, scheduling, radio delivery, peer ACK and outer cleanup are not replayed.']}
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
