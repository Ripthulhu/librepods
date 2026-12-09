#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Extract bounded 9B47 gesture evidence; never execute firmware or use a device.

Capstone is optional: byte proofs and public source excerpts use only Python's
standard library. --capstone-path enables an annotated disassembly companion.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

IMAGE = {
    'bytes': 2546848,
    'sha256': '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd',
}
REGIONS = [
    ('control_dispatch_entry', 0x9640c, 0x9643c, 'code'),
    ('control_dispatch_table', 0x9643c, 0x964c0, 'table'),
    ('control39_address_gate_value_load', 0x964c0, 0x964d8, 'code'),
    ('control39_mask_remap_and_peer_flags', 0x96578, 0x9660e, 'code'),
    ('button_send_setter', 0x967e8, 0x96800, 'code'),
    ('button_send_getter', 0x9463c, 0x9465c, 'code'),
    ('gesture_mask_getter', 0xa7d84, 0xa7da0, 'code'),
    ('peer_lookup_wrapper', 0x1cd73e, 0x1cd744, 'code'),
    ('peer_stride_helper', 0x1ce47c, 0x1ce484, 'code'),
    ('general_gesture_context_and_no_peer_path', 0xe9514, 0xe95aa, 'code'),
    ('general_gate_emit_exit_alternate_peer_and_click_drop', 0xe95aa, 0xe9656, 'code'),
    ('general_native_context_selection', 0xe9656, 0xe96ee, 'code'),
    ('general_context_dispatch_table', 0xe96ee, 0xe970c, 'table'),
    ('general_native_completion', 0xe99b8, 0xe99d8, 'code'),
    ('context5_predicate_helper', 0x1cfc34, 0x1cfc3c, 'code'),
    ('classified_bud_serializer', 0x96260, 0x96270, 'code'),
    ('classified_opcode19_serializer', 0x7ac24, 0x7aca4, 'code'),
    ('internal_to_wire_gestures', 0x24266c, 0x242672, 'table'),
    ('native_action_dispatch_entry', 0x94660, 0x9467c, 'code'),
    ('native_action_dispatch_table', 0x9467c, 0x946b4, 'table'),
    ('native_next_action', 0x947c4, 0x947dc, 'code'),
    ('native_previous_action', 0x9492e, 0x9494e, 'code'),
    ('native_play_action', 0x9491c, 0x9492e, 'code'),
    ('native_pause_action', 0x948f8, 0x9490a, 'code'),
    ('native_play_pause_operations', 0x7c8e2, 0x7c91a, 'code'),
    ('native_operation_press_release', 0x7c6a0, 0x7c6e2, 'code'),
    ('native_ATA_action', 0x947f0, 0x94830, 'code'),
    ('native_CHUP_action', 0x94844, 0x94884, 'code'),
    ('native_call_command_strings', 0x24d6fa, 0x24d708, 'data'),
    ('native_volume_action6', 0x947dc, 0x947f0, 'code'),
    ('native_volume_action16', 0x9494e, 0x94962, 'code'),
    ('native_float_action23', 0x94884, 0x9489e, 'code'),
    ('swipe_button_send_gate_and_emit', 0x16bae8, 0x16bb76, 'code'),
    ('swipe_alternate_mode_recheck', 0x16bcca, 0x16bcfc, 'code'),
    ('swipe_native_fallback', 0x16bd06, 0x16bd3c, 'code'),
    ('swipe_native_action_builder', 0x16891c, 0x1689fe, 'code'),
    ('general_consumer_registration', 0x180032, 0x180066, 'code'),
    ('general_consumer_vtable', 0x243004, 0x243024, 'table'),
]
BRANCHES = [
    (0x964c0, 0x1cf618), (0x9658a, 0x1cd73e), (0x967ea, 0x1cd73e),
    (0x967f6, 0x1ce47c), (0x94640, 0xa6ca0), (0xa7d88, 0xa6ca0),
    (0xe952a, 0x8f294), (0xe953e, 0x9463c), (0xe954a, 0xa7d84),
    (0xe95a2, 0x94660), (0xe95ae, 0x1cfc34), (0xe95d8, 0x1d1ee8),
    (0xe95e2, 0x96260), (0xe9612, 0x1cc882), (0xe9620, 0xa7928),
    (0xe962c, 0xa7d84), (0xe9670, 0x1688b4),
    (0x9626a, 0x7ac24), (0x7ac30, 0x78da4), (0x7ac92, 0x7a8d8),
    (0x9492a, 0x7c8e2), (0x94906, 0x7c8fe),
    (0x7c8f2, 0x7c6a0), (0x7c90e, 0x7c6a0), (0x94940, 0x7c6a0),
    (0x7c6b4, 0x51a5c), (0x7c6ca, 0x51a5c), (0x9487e, 0x54be0),
    (0x16bb36, 0x1687d4), (0x16bb3c, 0x8f234),
    (0x16bb44, 0x9463c), (0x16bb66, 0x96260),
    (0x16bcd4, 0x1685c8), (0x16bce8, 0x16891c),
    (0x16bd10, 0x16891c), (0x16bd36, 0x94660),
    (0x1689b6, 0x168b14), (0x1689f0, 0x168ac4),
]
WORDS = [
    (0x9670c, 0x20071968), (0x96b00, 0x20071968),
    (0x9465c, 0x20071968), (0xa7da0, 0x20071968),
    (0xe9850, 0x20114db0), (0xe985c, 0x20071968),
    (0xe9864, 0x24266c), (0x16bddc, 0x24266c),
    (0x949ec, 0x24d6fa), (0x949e4, 0x24d6ff),
    (0x1802d8, 0x243004), (0x243018, 0xe9515),
]
SOURCE_REGIONS = {
    'android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/AACPManager.kt': [(319, 335), (864, 883), (1403, 1419)],
    'android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AppleDevice.kt': [(974, 1022)],
    'android/core/src/main/kotlin/me/kavishdevar/librepods/core/data/StemAction.kt': [(23, 58)],
    'android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/packet/StemPressPacket.kt': [(1, 36)],
    'android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AppleSettings.kt': [(31, 39)],
    'android/app/src/main/kotlin/me/kavishdevar/librepods/services/LibrePodsService.kt': [(1266, 1288)],
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--capstone-path', type=Path)
    args = parser.parse_args()
    data = args.rkof.read_bytes()
    if len(data) != IMAGE['bytes'] or sha(data) != IMAGE['sha256']:
        raise ValueError('Wrong RKOF image')
    args.out.mkdir(parents=True, exist_ok=True)
    regions = []
    for label, start, end, kind in REGIONS:
        raw = data[start:end]
        regions.append(dict(label=label, start=hex(start), end_exclusive=hex(end),
                            kind=kind, bytes_hex=raw.hex(), sha256=sha(raw)))
    spec = dict(image=IMAGE, address_convention='RKOF TEXT file offsets; runtime RAM literals are not file offsets',
                regions=regions,
                direct_branches=[dict(at=hex(a), target=hex(t)) for a,t in BRANCHES],
                words=[dict(offset=hex(a), value=hex(v)) for a,v in WORDS])
    (args.out/'proof-spec.json').write_text(json.dumps(spec, indent=2)+'\n')
    commit = subprocess.check_output(['git', '-C', str(args.repo), 'rev-parse', 'HEAD'], text=True).strip()
    sources = []
    excerpts = ['# Pinned public application source excerpts', '', f'Source checkout commit: `{commit}`.', '']
    for rel, spans in SOURCE_REGIONS.items():
        raw = (args.repo/rel).read_bytes()
        lines = raw.decode().splitlines()
        row = dict(path=rel, bytes=len(raw), sha256=sha(raw), excerpts=[])
        for start,end in spans:
            text = '\n'.join(lines[start-1:end])+'\n'
            row['excerpts'].append(dict(start_line=start, end_line=end, sha256=sha(text.encode()), text=text))
            excerpts.extend([f'## {rel} ({start}–{end})', '', '```kotlin', text.rstrip(), '```', ''])
        sources.append(row)
    (args.out/'source-spec.json').write_text(json.dumps(dict(commit=commit, files=sources), indent=2)+'\n')
    (args.out/'source-excerpts.md').write_text('\n'.join(excerpts))
    if args.capstone_path:
        sys.path.insert(0,str(args.capstone_path))
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
        from capstone.arm import ARM_OP_MEM, ARM_REG_PC
        dis = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
        dis.detail = True
        out = ['# Bounded RKOF disassembly', '', 'Tables and data are deliberately not decoded as instructions.', '']
        for label,start,end,kind in REGIONS:
            out.extend([f'## {label}: {start:#x}–{end:#x} (exclusive)', '', '```text'])
            if kind != 'code':
                out.append(data[start:end].hex(' '))
            else:
                for ins in dis.disasm(data[start:end],start):
                    comment=''
                    for op in ins.operands:
                        if op.type == ARM_OP_MEM and op.mem.base == ARM_REG_PC:
                            q=((ins.address+4)&~3)+op.mem.disp
                            if q+4<=len(data):
                                comment+=f' ; literal[{q:#x}]={struct.unpack_from("<I",data,q)[0]:#x}'
                    out.append(f'{ins.address:08x} {ins.bytes.hex():10} {ins.mnemonic:8} {ins.op_str}{comment}')
            out.extend(['```',''])
        (args.out/'firmware-excerpts.md').write_text('\n'.join(out))
    print(json.dumps(dict(regions=len(regions), bounded_firmware_bytes=sum(b-a for _,a,b,_ in REGIONS),
                          source_files=len(sources), commit=commit), indent=2))


if __name__ == '__main__':
    main()
