#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 ordinary audp/PLL binding and disable evidence.

Reads a locally supplied private image and pinned baseline files. No device or
network I/O. Code, data, literal words and installed slots are separate checks.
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
    lines = ['9B47 bounded audp binding / ordinary PLL disable continuation',
             'RKOF SHA-256: '+SHA,
             'Code/data offsets are private-image file offsets. RAM identities and fixture handles are separate.',
             'Only bounded code/data excerpts appear here; this is not a complete firmware image.', '']
    instructions, byte_count = {}, 0
    code_ranges, data_ranges = [], []
    for region in spec['regions']:
        start, end = int(region['start'], 0), int(region['end_exclusive'], 0)
        require(0 <= start < end <= len(b), region['label']+' bounds')
        raw = b[start:end]
        require(hashlib.sha256(raw).hexdigest() == region['sha256'], region['label'])
        byte_count += len(raw)
        lines += [f"## {region['label']}: {start:#x}..{end:#x} exclusive, {region['kind']}",
                  'SHA-256: '+region['sha256']]
        if region['kind'] == 'code':
            code_ranges.append((start, end))
            decoded = list(cs.disasm(raw, start))
            require(sum(i.size for i in decoded) == len(raw), region['label']+' instruction boundaries')
            require(not any(i.address in instructions for i in decoded), 'nonoverlapping code')
            instructions.update((i.address, i) for i in decoded)
            lines += [f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}' for i in decoded]
        else:
            require(region['kind'] == 'data', 'region kind')
            data_ranges.append((start, end))
            lines += [f'{at:08x} {b[at:min(at+16, end)].hex()}' for at in range(start, end, 16)]
        lines.append('')
    require(all(z <= a2 or z2 <= a for a, z in code_ranges for a2, z2 in data_ranges),
            'code/data separation')
    u32 = lambda at: struct.unpack_from('<I', b, at)[0]
    for word in spec['words']:
        at = int(word['at'], 0)
        require(any(a <= at and at+4 <= z for a, z in data_ranges), 'word in data region')
        require(u32(at) == int(word['value'], 0), word['label'])
    for anchor in spec['instruction_anchors']:
        at = int(anchor['at'], 0)
        require(at in instructions, 'anchor covered')
        insn = instructions[at]
        require((insn.bytes.hex(), insn.mnemonic, insn.op_str) ==
                (anchor['bytes'], anchor['mnemonic'], anchor['operands']), 'anchor '+anchor['at'])
    actual_branches = [{'at': hex(i.address), 'target': hex(i.operands[-1].imm)}
        for i in instructions.values() if (i.group(CS_GRP_JUMP) or i.group(CS_GRP_CALL))
        and i.operands and i.operands[-1].type == ARM_OP_IMM]
    require(actual_branches == spec['direct_branches'], 'complete bounded immediate branch inventory')

    # Independent semantic expectations, separate from the generated manifest.
    require((u32(0x1d5834), u32(0x1da71c)) == (0x1da71c, 0x2001126c),
            'saved bootstrap PLL pointer')
    require((u32(0x1d71d0), u32(0x1d71d4)) == (0x23dc0c, 0x2007ec10),
            'audp constructor identities')
    require((u32(0x166a8c), u32(0x166a90), u32(0x1da650)) ==
            (0x61706c6c, 0x242150, 0x2000e798), 'PLL constructor type, vtable header and bus')
    require((u32(0x242188), u32(0x24218c)) == (0x166ea9, 0x161f09),
            'distinct ordinary disable and PLL reset slots')
    require((u32(0x23dc98), u32(0x23dc9c), u32(0x23db34)) ==
            (0x15bf19, 0x138801, 0x12d305), 'audp generic/native and pmgr native slots')
    expected = {
        0x62da: ('movw', 'r5, #0x1260'), 0x62e2: ('movt', 'r5, #0x2001'),
        0x62f6: ('movw', 'r6, #0x5a00'), 0x62fe: ('movt', 'r6, #0x262'),
        0x6302: ('add.w', 'r0, r5, #0xc'), 0x6306: ('mov', 'r2, r5'),
        0x6308: ('mov', 'r3, r4'), 0x630a: ('str', 'r6, [sp]'),
        0x630c: ('bl', '#0x166a6c'),
        0x166a7c: ('str', 'r4, [r0, #0x3c]'), 0x166a82: ('str', 'r1, [r0, #0x20]'),
        0x166fa8: ('str', 'r3, [r0, #0x1c]'),
        0x1d3d9c: ('adds', 'r1, #8'), 0x1d3d9e: ('str', 'r1, [r0]'),
        0x1d56b4: ('ldr', 'r0, [r0]'), 0x1d56b6: ('str', 'r0, [sp, #0x98]'),
        0x1d6fa6: ('ldr', 'r0, [sp, #0x98]'), 0x1d6fa8: ('str', 'r0, [r4, #0x28]'),
        0x1388d4: ('ldr.w', 'r0, [sl, #0x28]'), 0x1388d8: ('bl', '#0x1d1346'),
        0x1d1346: ('movs', 'r1, #0'), 0x1d1348: ('b.w', '#0x1670ac'),
        0x1670be: ('ldr', 'r1, [r5, #0x1c]'),
        0x1670c0: ('strb', 'r0, [r7, #-0x11]'),
        0x1670d2: ('ldr', 'r3, [r0, #0x30]'), 0x1670d6: ('blx', 'r3'),
        0x1670da: ('cbnz', 'r0, #0x1670e6'),
        0x1670dc: ('ldrb', 'r0, [r7, #-0x11]'),
        0x1670e4: ('strbne', 'r4, [r5, #0x11]'),
        0x166ea8: ('movs', 'r0, #0'), 0x166eaa: ('bx', 'lr'),
        0x1388fe: ('ldrd', 'r5, r6, [sp, #8]'),
        0x138912: ('ldrd', 'r4, r5, [sp]'),
        0x138946: ('ldr.w', 'r6, [r0, #0x84]'), 0x13894c: ('blx', 'r6'),
        0x15bdf6: ('ldr.w', 'r4, [r0, #0x88]'), 0x15bdfe: ('blx', 'r4'),
    }
    for at, forms in expected.items():
        require((instructions[at].mnemonic, instructions[at].op_str) == forms,
                'semantic anchor '+hex(at))
    require(len([i for i in instructions.values() if 0x166ea8 <= i.address < 0x166eac]) == 2,
            'entire ordinary PLL enable/disable body is the two-instruction no-op')
    published = json.loads((args.evidence_root/
        'audio-reset-pll-notifications-20261212/pll-preparation/replay-results.json').read_text())
    nominal = published['cases'][0]['pll_initialization']['after']['pll']
    require((nominal['object'], nominal['reference_scalar'], nominal['saved_dividers']) ==
            ('0x2001126c', 40000000, [2,16,10]), 'published nominal seed provenance')
    require((nominal['scale'], nominal['nominal_frequency'], nominal['baseline_divider'],
             nominal['saved_fraction']) ==
            (8.000000093488779e-7, 12288000.0, 9.830400466918945, -0.1696000099182129),
            'published arithmetic seed values')
    prepared = published['cases'][0]['scan']['after']['pll']
    require(prepared == {**nominal, 'changed_flag': 1},
            'published preparation changes only changed flag in this PLL snapshot')
    semantics = {
        'audp_object': '0x2007ec10', 'audp_service_field': '0x28',
        'source_PLL_object': '0x2001126c', 'installed_PLL_vtable': '0x242158',
        'source_PLL_guard': '0x20011260', 'source_PLL_bus': '0x2000e798',
        'source_reference_scalar': 40000000,
        'binding_chain': ['0x1d5834 -> 0x1da71c -> 0x2001126c',
                          '0x1d56b6 -> sp+0x98', '0x1d6fa6/0x1d6fa8 -> audp+0x28'],
        'ordinary_disable': {'native_caller': '0x1388d8', 'argument_helper': '0x1d1346',
            'generic_wrapper': '0x1670ac', 'installed_slot_30': '0x166ea8',
            'complete_body': ['movs r0, #0', 'bx lr'],
            'generic_software_enabled_byte': '0x11',
            'installed_separate_PLL_reset_slot_34': '0x161f08',
            'reset_or_register_operation_in_slot_30': False},
        'audp_generic_resource_delegate_slot_84': '0x15bf18',
        'next_boundary': {'resource': 'pmgr', 'native_slot_88': '0x12d304',
            'body_executed': False, 'return_supplied': False},
    }
    lines += ['## Independently decoded binding and disable facts', json.dumps(semantics, indent=2)]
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
