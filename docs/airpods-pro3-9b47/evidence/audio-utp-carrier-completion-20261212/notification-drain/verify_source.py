#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently verify bounded ordinary notification drain/frame evidence.

Checks the private image, every selected source range, complete Thumb decoding,
literal words, anchors, direct branches, baseline pins and execution coverage.
No device or network access, and no changes to the input image.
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
DEPENDENCIES = [
    {'path': 'audio-channel-credit-disable-20261212/notification-transport/replay_notification_transport.py',
     'sha256': '9f5bd106995e31a694063ad42908abb70c9e68b1c26c0c8a354742ff930cc8ec'},
    {'path': 'audio-channel-credit-disable-20261212/notification-transport/replay-results.json',
     'sha256': 'f6b35c97a605b7476536d28972b2251010d27278fb23ba66222fc1c266c8b0ec'},
    {'path': 'audio-reset-pll-notifications-20261212/notification-queue/replay_notification_queue.py',
     'sha256': '754899f76398e67f65e06bcbe3966b1d5182a1d0d6005044b3143ef3b1042c5f'},
    {'path': 'audio-reset-pll-notifications-20261212/notification-queue/replay-results.json',
     'sha256': '4817d48b92bd54d63a358ec79741b5e909921ba7c8bd8aaa7d821425a06cfb1b'},
    {'path': 'audio-service-periodic-20261212/periodic-update/replay-results.json',
     'sha256': '226d52e0510ecd9d21091e35c8b518ab6bd890ac86090ddf59f8d9719c744f50'},
]


def require(value, label):
    if not value:
        raise AssertionError(label)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--evidence-root', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--proof', type=Path)
    args = parser.parse_args()
    blob = args.rkof.read_bytes()
    require(len(blob) == SIZE and hashlib.sha256(blob).hexdigest() == SHA, 'Pinned private RKOF image')
    spec = json.loads((HERE/'proof-spec.json').read_text())
    require(spec['image'] == {'name': 'rkof.bin', 'bytes': SIZE, 'sha256': SHA}, 'Declared image')
    require(spec['dependencies'] == DEPENDENCIES, 'Declared baseline pins')
    evidence = args.evidence_root
    if evidence is None:
        evidence = next((p for p in HERE.parents if (p/DEPENDENCIES[0]['path']).is_file()), None)
    require(evidence is not None, 'Supply --evidence-root')
    for dependency in DEPENDENCIES:
        require(hashlib.sha256((evidence/dependency['path']).read_bytes()).hexdigest() == dependency['sha256'],
                'Pinned baseline '+dependency['path'])
    decoder = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    decoder.detail = True
    lines = ['9B47 bounded ordinary notification scheduling/drain/frame evidence',
             'RKOF SHA-256: '+SHA,
             'Addresses are RKOF file offsets unless explicitly identified as RAM.',
             'Data ranges are retained as words, not disassembled instructions.', '']
    byte_count, code, all_ranges = 0, [], []
    for region in spec['regions']:
        start, end = int(region['start'], 0), int(region['end_exclusive'], 0)
        require(0 <= start < end <= len(blob), region['label']+' bounds')
        require(all(end <= a or z <= start for a, z in all_ranges), 'Non-overlapping source ranges')
        all_ranges.append((start, end))
        data = blob[start:end]
        require(hashlib.sha256(data).hexdigest() == region['sha256'], region['label'])
        byte_count += len(data)
        lines += [f"## {region['label']}: {start:#x}..{end:#x} exclusive, {region['kind']}",
                  'SHA-256: '+region['sha256']]
        if region['kind'] == 'code':
            code.append((start, end))
            instructions = list(decoder.disasm(data, start))
            require(sum(i.size for i in instructions) == len(data), region['label']+' complete instructions')
            lines += [f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}'.rstrip()
                      for i in instructions]
        else:
            require(region['kind'] == 'data' and len(data) % 4 == 0, 'Declared data words')
            lines += [f'{at:08x} {struct.unpack_from("<I", blob, at)[0]:08x}' for at in range(start, end, 4)]
        lines.append('')
    for word in spec['words']:
        at = int(word['at'], 0)
        require(any(a <= at and at+4 <= z for a, z in all_ranges), 'Literal included in bounded proof')
        require(struct.unpack_from('<I', blob, at)[0] == int(word['value'], 0), word['label'])
    for anchor in spec['instruction_anchors']:
        at = int(anchor['at'], 0)
        insn = next(decoder.disasm(blob[at:at+4], at))
        require(any(a <= at and at+insn.size <= z for a, z in code), 'Anchor is declared code '+anchor['at'])
        require(insn.bytes.hex() == anchor['bytes'] and
                (insn.mnemonic, insn.op_str) == (anchor['mnemonic'], anchor['operands']),
                'Instruction anchor '+anchor['at'])
    for branch in spec['direct_branches']:
        at = int(branch['at'], 0)
        insn = next(decoder.disasm(blob[at:at+4], at))
        require(any(a <= at and at+insn.size <= z for a, z in code), 'Branch included in bounded code')
        require((insn.group(CS_GRP_JUMP) or insn.group(CS_GRP_CALL)) and
                insn.operands[-1].type == ARM_OP_IMM and insn.operands[-1].imm == int(branch['target'], 0),
                'Original direct branch '+branch['at'])
    word_checks = {
        0x36328: 0x20114380, 0x36330: 0x22b584, 0x22b590: 0x36a95,
        0x36a3c: 0x20114304, 0x36c60: 0x20114304, 0x36c64: 0x36c6d,
        0x36e90: 0x200524a0, 0x36e94: 0x20114380,
        0x49034: 0x20114380, 0x490f4: 0x20114380, 0x490f8: 0x490fd,
        0x49440: 0x20114380, 0x4947c: 0x20114380,
    }
    for at, value in word_checks.items():
        require(any(a <= at and at+4 <= z for a, z in all_ranges), 'Semantic word included in proof')
        require(struct.unpack_from('<I', blob, at)[0] == value, 'Original state/callback binding '+hex(at))
    reached = spec['executed_firmware_addresses']
    require(len(reached) == len(set(reached)), 'Unique executed firmware addresses')
    for address in reached:
        at = int(address, 0)
        size = next(decoder.disasm(blob[at:at+4], at)).size
        require(any(a <= at and at+size <= z for a, z in code), 'Complete original execution coverage '+address)
    replay = json.loads((HERE/'replay-results.json').read_text())
    require(replay['dependencies'] == DEPENDENCIES, 'Replay baseline pins')
    require(len(reached) == replay['executed_firmware_address_count'] and
            hashlib.sha256(','.join(reached).encode()).hexdigest() == replay['executed_firmware_address_sha256'],
            'Source proof matches replay address receipt')
    positive = next(v for v in replay['cases'] if v['case'] == 'connected_single_frame_reaches_carrier_interface')
    call = positive['carrier_timer_delivery']
    boundary = next(v for v in call['calls'] if v['operation'] == 'carrier_submission_boundary')
    require(call['returned'] is None and call['terminal_pc'] == '0x4d2f0' and
            boundary['frame'] == '03000605d8470300000000003000000000000000' and boundary['length'] == 20 and
            boundary['connection_handle'] == '0x100040' and boundary['descriptor'] == '1322',
            'Declared exact ordinary frame and downstream boundary')
    lines += ['## Installed pointers, literals and table words']
    lines += [f"{w['label']}: [{w['at']}] = {w['value']}" for w in spec['words']]
    proof = '\n'.join(lines)+'\n'
    if args.proof:
        args.proof.write_text(proof)
    result = {'result': 'PASS', 'source_sha256': SHA, 'bounded_regions': len(spec['regions']),
              'bounded_region_bytes': byte_count, 'words': len(spec['words']),
              'instruction_anchors': len(spec['instruction_anchors']), 'direct_branches': len(spec['direct_branches']),
              'executed_firmware_addresses_covered': len(reached), 'baseline_pins_verified': len(DEPENDENCIES),
              'selected_routes': {'source_scheduler': '0x36b7c', 'source_callback': '0x36c6c',
                                  'frame_builder': '0x48efc', 'carrier_scheduler': '0x4903c',
                                  'carrier_callback': '0x490fc', 'next_interface': '0x4d2f0'},
              'proof_sha256': hashlib.sha256(proof.encode()).hexdigest(),
              'limits': [
                  'Three finite ordinary fixtures cover a single selected frame, timer reuse and an empty source queue. Full boot and connection establishment are supplied compatible state, not replayed.',
                  'Timer/clock/mutex/heap and inherited guard/event/critical-section interfaces are explicit controls. Both timer callbacks are explicitly delivered; no timing or concurrency claim.',
                  'Positive cases stop before0x4d2f0 executes. No carrier result, completion, credit restoration, final L2CAP packet or peer identity is asserted by this package.',
              ]}
    encoded = json.dumps(result, indent=2)+'\n'
    if args.out:
        args.out.write_text(encoded)
    print(encoded, end='')


if __name__ == '__main__':
    main()
