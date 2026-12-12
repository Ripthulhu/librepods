#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 ordinary LRS reset and next-resource evidence.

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
    lines = ['9B47 bounded ordinary LRS reset / last-LP resource continuation',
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
    require((u32(0x241ed4), u32(0x241f08), u32(0x241f18)) ==
            (0x164dc1, 0x165043, 0x1652a1), 'reset/counter/selector installed slots')
    require(u32(0x23dbe8) == 0x15bf19, 'lrs0 generic resource delegate slot84')
    require((u32(0x164ee4), u32(0x162e30), u32(0x1639e4)) ==
            (0xe00002d5,)*3, 'ordinary precondition status bases')
    expected = {
        0x167102: ('bl', '#0x1d146c'), 0x1d146e: ('ldr', 'r1, [r0, #0x34]'),
        0x164dcc: ('ldr', 'r0, [r0, #0x20]'), 0x164dce: ('cbz', 'r0, #0x164e2e'),
        0x164dd0: ('ldrb', 'r0, [r5, #0x11]'), 0x164dd4: ('beq', '#0x164e4a'),
        0x164dda: ('movs', 'r1, #0x61'), 0x164ddc: ('strd', 'r6, r6, [sp, #8]'),
        0x164df0: ('movs', 'r1, #0x62'), 0x164e00: ('bl', '#0x162d04'),
        0x164e0c: ('movs', 'r1, #0x1e'), 0x164e0e: ('movs', 'r2, #0'),
        0x164e22: ('bl', '#0x165376'), 0x164e3e: ('add.w', 'r4, r0, #0xd'),
        0x163942: ('ldr', 'r3, [r0, #0x78]'), 0x162d98: ('ldr', 'r1, [r0, #0x68]'),
        0x1652c0: ('movs', 'r2, #0x44'), 0x1652ca: ('moveq', 'r2, #0x40'),
        0x1652e6: ('movs', 'r2, #0x3c'), 0x1652f0: ('moveq', 'r2, #0x38'),
        0x16535a: ('movs', 'r2, #0x10'), 0x16536a: ('movs', 'r2, #0x14'),
        0x165054: ('movs', 'r1, #8'), 0x165056: ('movs', 'r2, #4'),
        0x1d2dfa: ('strd', 'r1, r1, [sp]'),
        0x16539e: ('movs', 'r2, #0xc'), 0x1653aa: ('movs', 'r2, #8'),
        0x1d18fe: ('movw', 'r2, #0x4e2'), 0x1a5b2: ('udiv', 'r8, r0, r2'),
        0x1c97ac: ('mov', 'r4, r5'),
        0x128ce6: ('ldm.w', 'sb, {r4, r5, sb}'), 0x128cee: ('ldr', 'r6, [sp]'),
        0x128d3e: ('ldr.w', 'r6, [r0, #0x84]'),
        0x1388d4: ('ldr.w', 'r0, [sl, #0x28]'), 0x1388d8: ('bl', '#0x1d1346'),
        0x1d1346: ('movs', 'r1, #0'),
    }
    for at, forms in expected.items():
        require((instructions[at].mnemonic, instructions[at].op_str) == forms,
                'semantic anchor '+hex(at))
    semantics = {
        'reset_wrapper': '0x1670f6', 'installed_reset_slot_34': '0x164dc0',
        'selector_wrapper': '0x1638a8', 'installed_selector_slot_78': '0x1652a0',
        'counter_wrapper': '0x162d04', 'installed_counter_slot_68': '0x165042',
        'unconfigured_reset_status': '0xe00002e2', 'enabled_reset_status': '0xe00002d5',
        'uninitialized_selector_status': '0xe00002d5',
        'selected_reset_register_sequence': [
            {'offset': hex(off), 'value': value, **({'mask': hex(mask)} if mask is not None else {})}
            for off, value, mask in ((0x40,0,None),(0x38,0,None),(0x44,0,None),(0x3c,0,None),
                (0x10,0,None),(0x14,0,None),(4,8,8),(0,0,0x1e),(0xc,0,None),(8,0,None))],
        'lrs0_resource_delegate_slot_84': '0x15bf18',
        'next_resource_boundary': {'resource': 'audp', 'caller': '0x1388d8',
            'argument_helper': '0x1d1346', 'generic_wrapper': '0x1670ac', 'argument1': 0,
            'body_executed': False, 'return_supplied': False,
            'audio_handle_is_fixture_not_source_binding': True},
    }
    lines += ['## Independently decoded reset and next-resource facts', json.dumps(semantics, indent=2)]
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
