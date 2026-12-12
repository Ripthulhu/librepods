#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify finite 9B47 ordinary notification UTP-over-AAP carrier evidence against the pinned private image.

Capstone checks complete Thumb boundaries and selected direct branch targets.
An optional --proof renders only the declared bounded ranges, with data separate
from code. No network, device access or changes to the input firmware.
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


def require(condition, label):
    if not condition:
        raise AssertionError(label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args()
    blob = args.rkof.read_bytes()
    require(len(blob) == SIZE and hashlib.sha256(blob).hexdigest() == SHA, 'Pinned RKOF image')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image'] == {'name': 'rkof.bin', 'bytes': SIZE, 'sha256': SHA}, 'Declared input')
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    decoder.detail = True
    lines = ['9B47 bounded ordinary notification UTP-over-AAP carrier evidence', 'RKOF SHA-256: ' + SHA,
             'Addresses are RKOF file offsets unless explicitly identified as RAM.',
             'Data ranges are words, not disassembled instructions.', '']
    byte_count = 0
    for region in spec['regions']:
        start, end = int(region['start'], 0), int(region['end_exclusive'], 0)
        require(0 <= start < end <= len(blob), region['label'] + ' bounds')
        data = blob[start:end]
        require(hashlib.sha256(data).hexdigest() == region['sha256'], region['label'])
        byte_count += len(data)
        lines += [f"## {region['label']}: {start:#x}..{end:#x} exclusive, {region['kind']}",
                  'SHA-256: ' + region['sha256']]
        if region['kind'] == 'code':
            instructions = list(decoder.disasm(data, start))
            require(sum(i.size for i in instructions) == len(data), region['label'] + ' complete instructions')
            lines += [f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}'.rstrip()
                      for i in instructions]
        else:
            require(region['kind'] == 'data' and len(data) % 4 == 0, 'Word-aligned data range')
            lines += [f'{at:08x} {struct.unpack_from("<I", blob, at)[0]:08x}' for at in range(start, end, 4)]
        lines.append('')
    for word in spec['words']:
        at = int(word['at'], 0)
        require(struct.unpack_from('<I', blob, at)[0] == int(word['value'], 0), word['label'])
    for anchor in spec['instruction_anchors']:
        at = int(anchor['at'], 0)
        insn = next(decoder.disasm(blob[at:at+4], at))
        require(insn.bytes.hex() == anchor['bytes'], 'Instruction bytes ' + anchor['at'])
        require((insn.mnemonic, insn.op_str) == (anchor['mnemonic'], anchor['operands']),
                'Instruction interpretation ' + anchor['at'])
    for branch in spec['direct_branches']:
        at = int(branch['at'], 0)
        insn = next(decoder.disasm(blob[at:at+4], at))
        require((insn.group(CS_GRP_JUMP) or insn.group(CS_GRP_CALL)) and insn.operands[-1].type == ARM_OP_IMM,
                'Direct branch ' + branch['at'])
        require(insn.operands[-1].imm == int(branch['target'], 0), 'Branch target ' + branch['at'])
    require(struct.unpack_from('<4I', blob, 0x26dc60) == (0x20000000, 0, 0x260000, 0xdc28), 'Initialized DATA descriptor')
    require(0x260000 + (0x2000b740-0x20000000) == 0x26b740, 'Source callback DATA mapping')
    require(struct.unpack_from('<I', blob, 0x26b748)[0] == 0x489e9, 'Registered UTP completion slot')
    require(struct.unpack_from('<I', blob, 0x36324)[0] == 0x10010, 'Source service16 configuration')
    require(struct.unpack_from('<I', blob, 0x3632c)[0] + 0x20 == 0x2000b740, 'Source UTP callback table')
    require(struct.unpack_from('<I', blob, 0x4d470)[0] == 0x2005df88, 'Source lower module')
    require(struct.unpack_from('<I', blob, 0x4d474)[0] == 0x4cd49, 'Stored outer completion callback')
    require(struct.unpack_from('<I', blob, 0x4bf6c)[0] == 0x4c095, 'Callback passed to lower interface')
    require(blob[0x24d660:0x24d665] == b'AACP\0' and blob[0x24d665:0x24d669] == b'UTP\0', 'Source service labels')
    require(blob[0x24d3fd:].startswith(b'[BTS] bt_utp_aap: '), 'Source carrier name')
    code = [(int(r['start'], 0), int(r['end_exclusive'], 0))
            for r in spec['regions'] if r['kind'] == 'code']
    reached = spec['executed_firmware_addresses']
    require(len(reached) == len(set(reached)), 'Unique executed firmware addresses')
    for address in reached:
        at = int(address, 0)
        size = next(decoder.disasm(blob[at:at+4], at)).size
        require(any(a <= at and at+size <= z for a, z in code), 'Complete executed instruction coverage '+address)
    replay = json.loads((HERE/'replay-results.json').read_text())
    require(len(reached) == replay['executed_firmware_address_count'] and
            hashlib.sha256(','.join(reached).encode()).hexdigest() == replay['executed_firmware_address_sha256'],
            'Source specification matches replay address receipt')
    lines += ['## Installed pointers, literals and table words']
    lines += [f"{w['label']}: [{w['at']}] = {w['value']}" for w in spec['words']]
    proof = '\n'.join(lines) + '\n'
    if args.proof:
        args.proof.write_text(proof)
    result = {'result': 'PASS', 'source_sha256': SHA, 'bounded_regions': len(spec['regions']),
              'bounded_region_bytes': byte_count, 'words': len(spec['words']),
              'instruction_anchors': len(spec['instruction_anchors']),
              'direct_branches': len(spec['direct_branches']),
              'executed_firmware_addresses_covered': len(reached),
              'selected_routes': {'module': '0x2005df88', 'service': '0x10', 'psm': '0x1001',
                                  'source_name': 'UTP', 'registration': '0x4d15c',
                                  'send_wrapper': '0x4d2f0', 'normal_outer_header': '04001000',
                                  'next_boundary': '0x668c0'},
              'proof_sha256': hashlib.sha256(proof.encode()).hexdigest(),
              'limits': ['Two finite ordinary service16 carrier controls. Original registration, connection lookup, outer header, vector, queue, priority and ACL lookup execute. Existing connection state is explicit, lower L2CAP body and delivery are unexecuted, and the peer is not identified as host or inter-bud.']}
    encoded = json.dumps(result, indent=2) + '\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
