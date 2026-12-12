#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 LRS service binding and disable evidence.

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
    lines = ['9B47 bounded LRS disable / last-LP service continuation',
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

    # Independent semantic expectations, separate from the generated manifest.
    require(u32(0x1da718) == 0x20011008, 'LRS runtime pointer')
    require(u32(0x1da648) == 0x2000e708, 'LRS register bus pointer')
    require(u32(0x165578)+8 == 0x241ea0, 'installed LRS vtable')
    require(u32(0x1d5c44) == 0x20076f00 and u32(0x1d71b4) == 0x2007e870, 'tracker and resource identities')
    require(u32(0x1d5838) == 0x1da718, 'bootstrap pointer load')
    require((u32(0x241ed0), u32(0x241ed4), u32(0x241ef4), u32(0x241f00)) ==
            (0x1625f9, 0x164dc1, 0x164f11, 0x164fb5), 'installed enable/reset/clear/native-enable slots')
    expected = {
        0x6280: ('movw', 'r4, #0xff0'), 0x6288: ('movt', 'r4, #0x2001'),
        0x4d52: ('add.w', 'r0, r4, #0x18'),
        0x1d56be: ('ldr.w', 'sl, [r0]'), 0x1d5766: ('mov', 'fp, sl'),
        0x1d57c4: ('str.w', 'fp, [sp, #0x84]'),
        0x1d590a: ('ldr', 'r0, [sp, #0x84]'), 0x1d590c: ('str.w', 'r0, [r6, #0x218]'),
        0x1d6e42: ('ldr', 'r0, [sp, #0x84]'), 0x1d6e44: ('str', 'r0, [r4, #0x28]'),
        0x1670d2: ('ldr', 'r3, [r0, #0x30]'), 0x1670d6: ('blx', 'r3'),
        0x1670e4: ('strbne', 'r4, [r5, #0x11]'),
        0x1626cc: ('ldrb.w', 'r0, [r6, #0x2c]'), 0x1626d4: ('bl', '#0x162850'),
        0x1626e2: ('ldr', 'r2, [r0, #0x60]'), 0x1626f0: ('strb.w', 'r0, [r8]'),
        0x1627c2: ('add.w', 'r5, r0, #0xd'), 0x1627fe: ('mov', 'r5, r0'),
        0x1628fc: ('strb.w', 'r4, [r5, #0x2c]'),
        0x164fc8: ('movs', 'r1, #6'), 0x164fca: ('movs', 'r2, #4'),
        0x164fd6: ('movs', 'r2, #0'), 0x164fda: ('str', 'r5, [sp]'),
        0x128cb8: ('bl', '#0x1670f6'), 0x1d146e: ('ldr', 'r1, [r0, #0x34]'),
    }
    for at, forms in expected.items():
        require((instructions[at].mnemonic, instructions[at].op_str) == forms, 'semantic anchor '+hex(at))
    require(u32(0x16281c)+13 == 0xe00002e2, 'already-equal enabled state error')
    semantics = {
        'shared_LRS_RAM': '0x20011008', 'tracker_RAM': '0x20076f00', 'tracker_member': '0x218',
        'lrs0_RAM': '0x2007e870', 'lrs0_member': '0x28', 'LRS_vtable': '0x241ea0',
        'wrapper': '0x1670ac', 'enable_slot_30': '0x1625f8', 'clear_slot_54': '0x164f10',
        'native_enable_slot_60': '0x164fb4', 'already_equal_state_error': '0xe00002e2',
        'post_disable_next_boundary': {'wrapper': '0x1670f6', 'installed_slot_34': '0x164dc0',
                                       'body_executed': False, 'return_supplied': False},
        'source_guard_RAM': '0x20010ff0', 'source_IRQ_port_RAM': '0x200110e0',
        'source_IRQ_info_RAM': '0x200110a8', 'source_register_bus_RAM': '0x2000e708',
    }
    lines += ['## Independently decoded bindings and slots', json.dumps(semantics, indent=2)]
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
