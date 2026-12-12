#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 ordinary pmgr stage6a and graph-pwrd evidence.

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
    lines = ['9B47 bounded pmgr stage6a / graph-pwrd continuation',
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
    require((u32(0x1d6dac)+8,u32(0x1d6db0),u32(0x1d6d9c)) ==
            (0x23daac,0x2007e5a4,0x20115f60), 'pmgr object, installed vtable and lower list')
    require((u32(0x23db30),u32(0x23db34)) == (0x15bf19,0x12d305),
            'pmgr generic slot84 and native slot88')
    pointer_locations = [u32(at) for at in (0x1d6da8,0x1d6da4,0x1d6da0,0x1d6d98)]
    require(pointer_locations == [0x1da700,0x1da704,0x1da708,0x1da70c],
            'four source lower-service pointer locations')
    objects = [u32(at) for at in pointer_locations]
    require(objects == [0x2000e7d4,0x2000e818,0x2000e85c,0x2000e8a0],
            'four lower-service object identities in array order')
    require((u32(0x162b44),u32(0x241efc)) == (0x162b51,0x164f45),
            'unexecuted configuration callback and installed slot5c')
    expected = {
        0x12d30c: ('bl','#0x1d2304'), 0x1d2306: ('mov','sl, r2'),
        0x12d312: ('cmp','r2, #1'), 0x12d314: ('beq','#0x12d34c'),
        0x12d316: ('cmp.w','sl, #0x6d'), 0x12d31a: ('bne','#0x12d408'),
        0x12d31e: ('ldr','r0, [r5, #0x28]'), 0x12d324: ('ldr','r0, [r5, #0x2c]'),
        0x12d326: ('movs','r1, #0'), 0x12d328: ('bl','#0x1ce794'),
        0x12d354: ('ldr','r0, [r5, #0x2c]'), 0x12d356: ('movs','r1, #1'),
        0x1ce794: ('ldr.w','r0, [r0, r6, lsl #2]'), 0x1ce798: ('b.w','#0x1670ac'),
        0x12d408: ('ldr','r0, [r5]'), 0x12d40a: ('mov','r1, sb'),
        0x12d40c: ('mov','r2, sl'), 0x12d40e: ('mov','r3, r8'),
        0x12d410: ('ldr.w','r4, [r0, #0x84]'), 0x12d416: ('blx','r4'),
        0x12d418: ('cbnz','r0, #0x12d420'), 0x12d41a: ('movs','r4, #0'),
        0x15bf1e: ('strb','r1, [r3]'), 0x15bf20: ('bl','#0x15bf28'),
        0x15bf24: ('movs','r0, #0'), 0x15bf36: ('bl','#0x15bf52'),
        0x15bf42: ('movs','r1, #0x64'), 0x15bf4e: ('b.w','#0x158cb0'),
        0x15bf56: ('movs','r1, #0x65'),
        0x1d6cc4: ('str','r0, [r6, #0xc]'), 0x1d6cca: ('str','r0, [r6, #8]'),
        0x1d6cd0: ('str','r0, [r6, #4]'), 0x1d6cd6: ('str','r0, [r6]'),
        0x1d6cf8: ('str','r6, [r4, #0x2c]'), 0x1d6d2a: ('movs','r0, #4'),
        0x1d6d2c: ('str','r0, [r4, #0x28]'),
        0x128cfe: ('ldr.w','r0, [sl, #0x28]'), 0x128d02: ('movs','r1, #0'),
        0x128d04: ('bl','#0x1629a8'),
        0x162a24: ('ldrb.w','r0, [r5, #0x3d]'), 0x162a2a: ('beq','#0x162ad6'),
        0x162a2e: ('ldr','r1, [r0, #0x20]!'), 0x162a32: ('cbnz','r4, #0x162a3e'),
        0x162a34: ('cmp','r1, #1'), 0x162a38: ('ldrb','r1, [r5, #0x11]'),
        0x162a3c: ('beq','#0x162b08'), 0x162a48: ('bl','#0x15e7a4'),
        0x162b52: ('ldr','r2, [r2, #0x5c]'),
        0x164f50: ('ldr.w','r0, [r0, #0x94]'), 0x164f56: ('bl','#0x1670ac'),
    }
    for at, forms in expected.items():
        require((instructions[at].mnemonic,instructions[at].op_str) == forms,
                'semantic anchor '+hex(at))
    semantics = {
        'pmgr_object':'0x2007e5a4', 'installed_pmgr_vtable':'0x23daac',
        'native_slot_88':'0x12d304', 'generic_resource_slot_84':'0x15bf18',
        'ordinary_operation_6a': {'lower_enable_loop_taken':False,
            'lower_disable_loop_taken':False, 'native_result_is_supplied':False,
            'generic_effect':'clear caller change byte; copy aggregate target65 into current64'},
        'separate_loop_operations': {'enable':'0x1','disable':'0x6d'},
        'source_lower_list': {'count_field':'0x28','count':4,'pointer_field':'0x2c',
            'list_RAM':'0x20115f60','objects':[hex(v) for v in objects],
            'objects_executed_in_this_continuation':False},
        'next_boundary': {'resource':'lrs0','wrapper':'0x1629a8','caller':'0x128d04',
            'requested_configuration':0,'body_executed':False,'return_supplied':False},
        'static_next_delegate_only': {'configuration_adapter':'0x162b50',
            'installed_slot_5c':'0x164f44','lower_service_field':'LRS+0x94',
            'lower_service_resolved_or_executed':False},
    }
    lines += ['## Independently decoded stage and next-boundary facts',json.dumps(semantics,indent=2)]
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
