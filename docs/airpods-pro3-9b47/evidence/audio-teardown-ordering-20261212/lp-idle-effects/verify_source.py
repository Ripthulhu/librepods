#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 last-LP generic-idle/resource-vote evidence.

Reads only a locally supplied private image and pinned baseline files. No device
or network access. Code, data, literal words and installed component tables are
checked separately; bounded-proof.txt is a reproducible extraction.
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
        raise ValueError('Verification failed: '+label)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--evidence-root', type=Path, default=HERE.parents[1])
    p.add_argument('--out', type=Path)
    p.add_argument('--proof', type=Path)
    args = p.parse_args()
    b = args.rkof.read_bytes()
    require(len(b) == SIZE and hashlib.sha256(b).hexdigest() == SHA, 'pinned source')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image'] == {'name': 'rkof.bin', 'bytes': SIZE, 'sha256': SHA}, 'declared source')
    for relative, pin in spec['baseline_files'].items():
        require(hashlib.sha256((args.evidence_root/relative).read_bytes()).hexdigest() == pin,
                'baseline identity: '+relative)
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    cs.detail = True
    lines = ['9B47 bounded last-LP generic-idle/resource-vote evidence',
             'RKOF SHA-256: '+SHA,
             'Code/data offsets are private-image file offsets. RAM addresses are separately identified in FINDINGS.',
             'Only bounded code/data excerpts appear here; this is not a complete firmware image.', '']
    instructions, byte_count = {}, 0
    for region in spec['regions']:
        start, end = int(region['start'], 0), int(region['end_exclusive'], 0)
        require(0 <= start < end <= len(b), region['label']+' bounds')
        raw = b[start:end]
        require(hashlib.sha256(raw).hexdigest() == region['sha256'], region['label'])
        byte_count += len(raw)
        lines += [f"## {region['label']}: {start:#x}..{end:#x} exclusive, {region['kind']}",
                  'SHA-256: '+region['sha256']]
        if region['kind'] == 'code':
            decoded = list(cs.disasm(raw, start))
            require(sum(i.size for i in decoded) == len(raw), region['label']+' instruction boundaries')
            instructions.update((i.address, i) for i in decoded)
            lines += [f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}' for i in decoded]
        else:
            require(region['kind'] == 'data', 'region kind')
            lines += [f'{at:08x} {b[at:min(at+16, end)].hex()}' for at in range(start, end, 16)]
        lines.append('')
    u32 = lambda at: struct.unpack_from('<I', b, at)[0]
    name = lambda value: value.to_bytes(4, 'big').decode('ascii')
    for word in spec['words']:
        require(u32(int(word['at'], 0)) == int(word['value'], 0), word['label'])
    for anchor in spec['instruction_anchors']:
        at = int(anchor['at'], 0)
        require(at in instructions, 'anchor covered')
        insn = instructions[at]
        require((insn.bytes.hex(), insn.mnemonic, insn.op_str) ==
                (anchor['bytes'], anchor['mnemonic'], anchor['operands']), 'anchor '+anchor['at'])
    for branch in spec['direct_branches']:
        insn = instructions[int(branch['at'], 0)]
        require(insn.mnemonic in ('bl', 'b.w') and insn.operands[-1].type == ARM_OP_IMM,
                'direct branch form')
        require(insn.operands[-1].imm == int(branch['target'], 0), 'branch '+branch['at'])

    # Independent semantic expectations, not copied from the generated spec.
    ascending = [name(u32(0x23c9e4+4*i)) for i in range(3)]
    descending = [name(u32(0x23c9f4+4*i)) for i in range(3)]
    require((u32(0x23c9e0), ascending) == (6, ['pmgr', 'lrs0', 'audp']), 'ascending order')
    require((u32(0x23c9f0), descending) == (110, ['lrs0', 'audp', 'pmgr']), 'descending order')
    ranks = [name(u32(0x241254+4*i)) for i in range(8)]
    require(ranks == ['undf', 'err ', 'idle', 'pw0 ', 'pw1 ', 'pwrd', 'prme', 'runn'], 'state ranks')
    pmgr_names = [name(u32(0x23c6c4+4*i)) for i in range(15)]
    audio_names = [name(u32(0x23c700+4*i)) for i in range(7)]
    require(pmgr_names == ['anc0', 'dl0p', 'al1p', 'icc0', 'tts0', 'din0', 'dinA',
                          'din1', 'ctaP', 'post', 'sclk', 'clkS', 'lrsM', 'mcin', 'mcup'],
            'pmgr client-name table')
    require(audio_names == ['lrsM', 'dl0l', 'al1l', 'al2l', 'ulla', 'ulll', 'icc0'],
            'lrs0/audp client-name table')
    installed = {}
    for component, object_literal, vt_literal, expected_object, expected_vt, native in (
        ('pmgr', 0x1d6db0, 0x1d6dac, 0x2007e5a4, 0x23daac, 0x12d304),
        ('lrs0', 0x1d71b4, 0x1d71b0, 0x2007e870, 0x23db64, 0x128b84),
        ('audp', 0x1d71d4, 0x1d71d0, 0x2007ec10, 0x23dc14, 0x138800)):
        require(u32(object_literal) == expected_object, component+' RAM object')
        require(u32(vt_literal)+8 == expected_vt, component+' installed vtable')
        require(u32(expected_vt+0x74) == 0x15ba8d, component+' precheck')
        require(u32(expected_vt+0x7c) == 0x15bcb9, component+' aggregate-vote handler')
        require(u32(expected_vt+0x84) == 0x15bf19, component+' common state finisher')
        require(u32(expected_vt+0x88) == native+1, component+' native operation')
        installed[component] = {'object_RAM': hex(expected_object), 'vtable': hex(expected_vt),
                                'native_operation': hex(native)}
    require(u32(0x1d7750) == 0x20081e50 and u32(0x1d774c)+8 == 0x23e1fc, 'lrsM object/vtable')
    require(u32(0x1d79e0)+0x1d == int.from_bytes(b'lrsM', 'big'), 'lrsM identifier arithmetic')
    require(u32(0x23e248) == 0x12c201 and u32(0x23e270) == 0x15c1f1, 'lrsM property/network methods')
    require(u32(0x1d71b8) == int.from_bytes(b'runn', 'big') and
            u32(0x1d71bc) == int.from_bytes(b'pwrd', 'big') and
            u32(0x1d71c0) == 12288000, 'source LRS thresholds and frequency')
    require(instructions[0x1d1346].mnemonic == 'movs' and
            instructions[0x1d1346].op_str == 'r1, #0' and
            instructions[0x1d1348].operands[-1].imm == 0x1670ac,
            'native lower call sets argument1 to0')
    semantics = {'network_component': {'name': 'lrsM', 'object_RAM': '0x20081e50',
                 'vtable': '0x23e1fc', 'property_method': '0x12c200', 'network_method': '0x15c1f0'},
                 'ascending_default_key6': ascending, 'descending_default_key110': descending,
                 'precheck_sorted_child_names': sorted(ascending), 'state_rank_order': ranks,
                 'installed_resources': installed, 'pmgr_client_names': pmgr_names,
                 'lrs0_and_audp_client_names': audio_names,
                 'exclusive_fixture_next_boundary': {'wrapper': '0x1d1346',
                     'entry': '0x1670ac', 'argument1': 0, 'body_executed': False}}
    lines += ['## Independently decoded installed tables', json.dumps(semantics, indent=2)]
    proof = '\n'.join(line.rstrip() for line in lines).rstrip()+'\n'
    if args.proof:
        args.proof.write_text(proof)
    result = {'result': 'PASS', 'source_sha256': SHA, 'bounded_regions': len(spec['regions']),
              'bounded_region_bytes': byte_count, 'words': len(spec['words']),
              'instruction_anchors': len(spec['instruction_anchors']),
              'direct_branches': len(spec['direct_branches']),
              'pinned_baseline_files': len(spec['baseline_files']),
              'proof_sha256': hashlib.sha256(proof.encode()).hexdigest(), **semantics}
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
