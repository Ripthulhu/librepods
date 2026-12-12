#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify finite 9B47 event-source/workloop evidence against the pinned private image.

Capstone checks complete Thumb boundaries and selected direct branch targets.
An optional --proof renders only the declared bounded ranges, with data separate
from code. No network, device access or changes to the input firmware.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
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
    lines = ['9B47 bounded event-source/workloop evidence', 'RKOF SHA-256: ' + SHA,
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
            lines += [f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}' for i in instructions]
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
        require(insn.mnemonic.startswith(('b', 'cb')) and insn.operands[-1].type == ARM_OP_IMM,
                'Direct branch ' + branch['at'])
        require(insn.operands[-1].imm == int(branch['target'], 0), 'Branch target ' + branch['at'])
    lines += ['## Installed pointers, literals and table words']
    lines += [f"{w['label']}: [{w['at']}] = {w['value']}" for w in spec['words']]
    proof = '\n'.join(line.rstrip() for line in lines).rstrip() + '\n'
    if args.proof:
        args.proof.write_text(proof)
    result = {'result': 'PASS', 'source_sha256': SHA, 'bounded_regions': len(spec['regions']),
              'bounded_region_bytes': byte_count, 'words': len(spec['words']),
              'instruction_anchors': len(spec['instruction_anchors']),
              'direct_branches': len(spec['direct_branches']),
              'proof_sha256': hashlib.sha256(proof.encode()).hexdigest(),
              'limits': ['Finite source/list checks and single-thread replay do not establish production interleavings, blocking OS semantics or audible recovery.']}
    encoded = json.dumps(result, indent=2) + '\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
