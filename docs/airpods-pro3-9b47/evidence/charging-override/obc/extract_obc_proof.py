#!/usr/bin/env python3
"""Extract bounded OBC custom-message evidence from the exact 9B47 RKOF image."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from capstone.arm import ARM_OP_MEM, ARM_REG_PC

SHA = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
REGIONS = [
    (0x7926A, 0x792A0, "Special-case AACP 0x17; protocol value chooses u16 or u32 descriptor"),
    (0x793D6, 0x79410, "Read LEu32 descriptor, LEu16 length and body; generic descriptor routing"),
    (0x794D8, 0x794EC, "Invoke generic custom-message callback slot 0x48"),
    (0xE2AB8, 0xE2ABC, "Install custom-message callback in slot 0x48"),
    (0xE3068, 0xE30B2, "Copy custom body and queue owned-message worker"),
    (0x16E014, 0x16E020, "Register OBC callback for descriptor bit 0x20000"),
    (0x97760, 0x97782, "Register up to ten descriptor callbacks"),
    (0x1CE900, 0x1CE916, "Append callback, descriptor mask and context table entry"),
    (0xE46FC, 0xE4762, "Dispatch owned custom message to every intersecting descriptor mask"),
    (0xB3974, 0xB39A6, "OBC custom callback accepts prefix 1 only"),
    (0xB39B0, 0xB39DA, "Role-gated LEu64 body read, peer forward and local token update"),
    (0x1CD412, 0x1CD418, "Preserve body pointer and tail-call external role gate"),
    (0xB39E0, 0xB3A52, "Peer forwarding path uses eight-byte body and event 0xD9"),
    (0xB374C, 0xB383E, "Clamp duration, clear cancellation indication, establish deadline or clear token"),
    (0xB3864, 0xB3886, "Clear all 24 token bytes and persist"),
    (0xB3890, 0xB38BA, "Persist 24-byte token under obctknv"),
    (0xB36F4, 0xB3744, "OBC millisecond clock with ordinary UTC microsecond fallback"),
    (0x1C9F82, 0x1C9F8C, "UTC microseconds divided by 1000"),
    (0x3CD02, 0x3CD10, "LEu16 body-length reader"),
    (0x1CF840, 0x1CF84E, "Copy two bytes for native little-endian u16 read"),
    (0x3CD3C, 0x3CD50, "LEu32 descriptor reader"),
    (0x1CF19C, 0x1CF1A2, "Invoke u16 reader using saved stream pointer"),
    (0x1CED28, 0x1CED2E, "Preserve parsed body length and allocate body buffer"),
]
WORDS = [
    (0xE2BB0, 4, 0xE3069, "Thumb custom-message wrapper"),
    (0xE30B4, 4, 0xE46FD, "Thumb owned-message worker"),
    (0x16E1C4, 4, 0xB3975, "Thumb OBC callback"),
    (0x9778C, 4, 0x20060DF0, "Custom-message callback table"),
    (0xE4764, 4, 0x20060DF0, "Worker uses the same callback table"),
    (0xE4768, 4, 0x20114088, "Global callback count at +0x4b and cancellation byte at +0x5f"),
    (0xB3844, 4, 86400000, "Maximum OBC token duration in milliseconds, 24 hours"),
    (0xB3854, 4, 0x20116908, "Token state base; 24-byte token at +0x30"),
    (0xB3858, 4, 0x20114088, "Cancellation/status indication at +0x5f"),
    (0xB38C4, 4, 0x24FD28, "Pointer to obctknv NVRAM key"),
]
STRINGS = [(0x24FD28, b"obctknv\0", "Persisted OBC token key")]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    data = a.rkof.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SHA
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    md.detail = True
    spec = {"source": {"name": "AirPods Pro 3 9B47 RKOF", "size": len(data), "sha256": SHA},
            "scope": "Pinned static bytes and instruction anchors; see separate bounded runtime replay.",
            "regions": [], "words": [], "strings": []}
    lines = ["9B47 OBC CUSTOM MESSAGE: BOUNDED STATIC PROOF", ""]
    for lo, hi, label in REGIONS:
        fragment = data[lo:hi]
        digest = hashlib.sha256(fragment).hexdigest()
        spec["regions"].append({"start": hex(lo), "end": hex(hi), "sha256": digest, "label": label})
        lines.extend([f"## {lo:#x}..{hi:#x}: {label}", f"sha256 {digest}"])
        instructions = list(md.disasm(fragment, lo))
        assert sum(i.size for i in instructions) == len(fragment), (hex(lo), hex(hi))
        for i in instructions:
            note = ""
            if i.mnemonic.startswith("ldr"):
                for o in i.operands:
                    if o.type == ARM_OP_MEM and o.mem.base == ARM_REG_PC:
                        ptr = ((i.address + 4) & ~3) + o.mem.disp
                        if 0 <= ptr <= len(data) - 4:
                            note += f" ; [{ptr:#x}]={struct.unpack_from('<I', data, ptr)[0]:#x}"
            lines.append(f"{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}{note}")
        lines.append("")
    lines.append("## Exact literal words")
    for ptr, width, expected, label in WORDS:
        value = int.from_bytes(data[ptr:ptr + width], "little")
        assert value == expected, (hex(ptr), value, expected)
        spec["words"].append({"offset": hex(ptr), "width": width, "value": value, "label": label})
        lines.append(f"{ptr:#x}: u{width * 8} {value:#x}; {label}")
    for ptr, expected, label in STRINGS:
        assert data[ptr:ptr + len(expected)] == expected
        spec["strings"].append({"offset": hex(ptr), "bytes_hex": expected.hex(), "label": label})
        lines.append(f"{ptr:#x}: {expected!r}; {label}")
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "proof-spec.json").write_text(json.dumps(spec, indent=2) + "\n")
    (a.out / "bounded-proof.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps({"regions": len(REGIONS), "region_bytes": sum(b-a for a,b,_ in REGIONS),
                      "words": len(WORDS), "strings": len(STRINGS)}))


if __name__ == "__main__":
    main()
