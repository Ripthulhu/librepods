#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 BT completion / selected ST5 source evidence.

Reads the pinned private image. Capstone checks complete Thumb boundaries and
direct branches; independent table decoding checks the selected state edges,
installed methods, DATA mapping and ST5 dispatch. No device or network access.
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


def require(ok, label):
    if not ok:
        raise ValueError('Verification failed: ' + label)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--rkof', required=True, type=Path)
    p.add_argument('--out', type=Path)
    p.add_argument('--proof', type=Path)
    args = p.parse_args()
    b = args.rkof.read_bytes()
    require(len(b) == SIZE and hashlib.sha256(b).hexdigest() == SHA, 'Pinned source identity')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image'] == {'name': 'rkof.bin', 'bytes': SIZE, 'sha256': SHA}, 'Declared image')
    cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    cs.detail = True
    lines = ['9B47 bounded Bluetooth completion / selected ST5 evidence', 'RKOF SHA-256: ' + SHA,
             'Addresses below are source file offsets; runtime addresses are labeled RAM in FINDINGS.',
             'Data ranges are hex bytes, not disassembled instructions.', '']
    byte_count, instructions = 0, {}
    for r in spec['regions']:
        start, end = int(r['start'], 0), int(r['end_exclusive'], 0)
        require(0 <= start < end <= len(b), r['label'] + ' bounds')
        raw = b[start:end]
        require(hashlib.sha256(raw).hexdigest() == r['sha256'], r['label'])
        byte_count += len(raw)
        lines += [f"## {r['label']}: {start:#x}..{end:#x} exclusive, {r['kind']}",
                  'SHA-256: ' + r['sha256']]
        if r['kind'] == 'code':
            decoded = list(cs.disasm(raw, start))
            require(sum(i.size for i in decoded) == len(raw), r['label'] + ' instruction boundaries')
            instructions.update({i.address: i for i in decoded})
            lines += [f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}' for i in decoded]
        else:
            require(r['kind'] == 'data', 'Known region kind')
            lines += [f'{at:08x} {b[at:min(at+16,end)].hex()}' for at in range(start, end, 16)]
        lines.append('')
    for w in spec['words']:
        require(struct.unpack_from('<I', b, int(w['at'], 0))[0] == int(w['value'], 0), w['label'])
    for a in spec['instruction_anchors']:
        at = int(a['at'], 0)
        require(at in instructions, 'Anchor inside an instruction range: ' + a['at'])
        i = instructions[at]
        require((i.bytes.hex(), i.mnemonic, i.op_str) == (a['bytes'], a['mnemonic'], a['operands']),
                'Instruction anchor ' + a['at'])
    for branch in spec['direct_branches']:
        at = int(branch['at'], 0)
        require(at in instructions, 'Branch inside a code range')
        i = instructions[at]
        require(i.mnemonic in ('bl', 'b.w') and i.operands[-1].type == ARM_OP_IMM,
                'Direct branch encoding ' + branch['at'])
        require(i.operands[-1].imm == int(branch['target'], 0), 'Branch target ' + branch['at'])
    u32 = lambda at: struct.unpack_from('<I', b, at)[0]
    u16 = lambda at: struct.unpack_from('<H', b, at)[0]
    tbb = lambda base, ix: base + 2*b[base+ix]
    tbh = lambda base, ix: base + 2*u16(base+2*ix)

    def state(base, transitions, ix):
        first, entry, exit_, parent, child, depth, count = struct.unpack_from('<H6B', b, base+8*ix)
        return {'state': ix, 'entry': entry, 'exit': exit_, 'parent': parent,
                'child': child, 'depth': depth,
                'rows': [list(b[transitions+3*n:transitions+3*n+3]) for n in range(first, first+count)]}

    require(tuple(u32(0x23940c+4*n) for n in range(3)) == (0x2392cc, 0x23936c, 0x113619),
            'BT descriptor')
    bt = {n: state(0x2392cc, 0x23936c, n) for n in (9, 10, 11, 16)}
    require([255, 5, 11] in bt[9]['rows'], 'BT9 event5 enters11')
    require(bt[11]['entry'] == 26 and bt[11]['parent'] == 10, 'BT11 entry and parent')
    require([12, 7, 16] in bt[11]['rows'] and [16, 8, 255] in bt[11]['rows'], 'BT backend completion routes')
    require(bt[10]['exit'] == 25 and [20, 9, 0] in bt[16]['rows'], 'BT16 completion and parent exit')
    for action, target in {12: 0x113890, 16: 0x1138fa, 20: 0x11387c, 25: 0x1136c0, 26: 0x113810}.items():
        require(tbh(0x11362e, action) == target, f'BT action{action}')
    require(u32(0x238b20) == 0x10ab8d and u32(0x111180) == 0x10ac21,
            'Concrete BT disable method and registered completion')
    require(u32(0x2372fc) == 0xfd839, 'Installed BT namespace listener')

    require(tuple(u32(0x23975c+4*n) for n in range(3)) == (0x239708, 0x239738, 0x1142ad),
            'LP descriptor')
    lp = {n: state(0x239708, 0x239738, n) for n in (0, 3, 4, 5)}
    require([2, 2, 255] in lp[3]['rows'] and [255, 4, 4] in lp[3]['rows'], 'LP release and last-client route')
    require(lp[4]['entry'] == 7 and lp[4]['child'] == 5 and lp[5]['parent'] == 4,
            'LP disable entry and default child')
    require([255, 5, 0] in lp[5]['rows'] and lp[0]['entry'] == 4, 'LP backend-success route')
    for action, target in {2: 0x114318, 4: 0x1142e2, 7: 0x114386}.items():
        require(tbb(0x1142c0, action) == target, f'LP action{action}')
    require(u32(0x237544) == 0xfee59 and u32(0x238c48) == 0x10c349, 'LP release and backend-disable slots')
    require(u32(0x23c290) == 0x133c79 and u32(0x133cf4) == 0x69646c65,
            'Sequence generic idle request')

    segment = struct.unpack_from('<IIIIII8s', b, 0x26dc60)
    require(segment == (0x20000000, 0, 0x260000, 0xdc28, 0x11a220, 0, b'__DATA\0\0'),
            'Initialized DATA mapping')
    map_offset = segment[2] + 0x2000b5e0 - segment[0]
    app_offset = segment[2] + 0x2000bee8 - segment[0]
    require(b[map_offset:map_offset+16] == bytes.fromhex('00a00000000000000140000000000000'),
            'Controller/provider selector pairs')
    require(u32(app_offset) == 0x8f989, 'Initialized app receiver')

    require(u32(0x237590) == 0xff071 and u32(0x238f1c) == 0x10ea8d, 'Selected installed ST listeners')
    require(tbb(0xff0b8, 5-2) == 0xff15a, 'Metrics ST5 immediate epilogue')
    require(tbb(0x10ed26, 2-1) == 0x10ed68 and u32(0x10ee40) == 0x789f5,
            'A2DP lower stream-API call before app event')
    require(tbb(0x10ed26, 1-1) == 0x10ed30 and u32(0x10ee44) == 0x7d4ed,
            'HFP lower stream-API call before app event')
    require(tbb(0x10eda0, 5) == 0x10edb8, 'App ST5 switch')
    require(u32(0x238f70+4*2) == 5 and u32(0x238f70+4) == 9, 'A2DP/HFP app-event mapping')
    require(u32(0x237d7c) == u32(0x2380a0) == 0x1040c5, 'Metrics eligibility getter')
    require(u32(0x237d80) == 0x103ae1 and u32(0x2380a4) == 0x104e25, 'Installed stream type getters')
    semantics = {'bt_selected_states': list(bt.values()), 'lp_selected_states': list(lp.values()),
                 'controller_map': [[0, '0xa0'], [1, '0x40']],
                 'st5_app_events': {'a2dp_type2': 5, 'hfp_type1': 9},
                 'metrics_st5_target': '0xff15a',
                 'lp_last_client_boundary': 'lrsM generic property0xca target idle; effects unexecuted'}
    lines += ['## Installed pointers and literals']
    lines += [f"{w['label']}: [{w['at']}] = {w['value']}" for w in spec['words']]
    lines += ['', '## Independently decoded selected tables', json.dumps(semantics, indent=2)]
    proof = '\n'.join(x.rstrip() for x in lines).rstrip()+'\n'
    if args.proof:
        args.proof.write_text(proof)
    result = {'result': 'PASS', 'source_sha256': SHA, 'bounded_regions': len(spec['regions']),
              'bounded_region_bytes': byte_count, 'words': len(spec['words']),
              'instruction_anchors': len(spec['instruction_anchors']),
              'direct_branches': len(spec['direct_branches']),
              'proof_sha256': hashlib.sha256(proof.encode()).hexdigest(), **semantics}
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
