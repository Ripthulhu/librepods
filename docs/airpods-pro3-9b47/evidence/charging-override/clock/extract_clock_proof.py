#!/usr/bin/env python3
"""Extract reproducible, bounded clock evidence from the exact 9B47 image."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from capstone.arm import ARM_OP_MEM, ARM_REG_PC

SHA = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
REGIONS = [
    (0x792B4, 0x792C2, "AACP opcode minus one halfword dispatch"),
    (0x79AAA, 0x79AFA, "Opcode 0x1B reads LE seconds, microseconds, text length and text"),
    (0x79B5E, 0x79B84, "Parser calls callback slot 0x50 with the original numeric UTC seconds"),
    (0x7A102, 0x7A10A, "Shared callback invocation"),
    (0xE2AB0, 0xE2AB4, "Install timestamp callback in slot 0x50"),
    (0xE3114, 0xE311A, "Timestamp callback passes body to clock apply"),
    (0x97C18, 0x97C98, "Parse calendar suffix into separate signed timezone offset"),
    (0x97C98, 0x97CCC, "Require nonzero numeric seconds and text; compute seconds times 1e6 plus micros"),
    (0xD8A04, 0xD8A3C, "Install microsecond epoch base, monotonic snapshot and separate timezone offset"),
    (0xD8A88, 0xD8A9E, "Read and clamp hardware monotonic timer"),
    (0xD8B5C, 0xD8BA0, "UTC microseconds equals supplied base plus elapsed monotonic time"),
    (0xD8BA8, 0xD8BD2, "DEOC clock seconds; override flag can select separate test value"),
    (0xD8C1C, 0xD8C3A, "Separate local-time getter adds timezone offset"),
    (0x1CCB9A, 0x1CCBA0, "64-bit unsigned division adapter supplies denominator high zero"),
    (0x3CD3C, 0x3CD50, "Little-endian four-byte reader"),
    (0x3CD50, 0x3CD66, "Distinct big-endian four-byte reader uses REV"),
    (0xB2D24, 0xB2E5C, "DEOC window validation and accepted-path scheduling"),
    (0x1CA096, 0x1CA09E, "Window handler shared return only unwinds stack; no guard cleanup"),
]
WORDS = [
    (0x792F6, 2, 0x3F4, "Opcode 0x1B dispatch entry; 0x792C2 + 2 * entry = 0x79AAA"),
    (0xE2BA8, 4, 0xE3115, "Thumb timestamp callback"),
    (0x97CCC, 4, 1000000, "Microseconds per second"),
    (0xD8A7C, 4, 0x201152F8, "64-bit clock state"),
    (0xD8A80, 4, 0x20114AC8, "Clock control state"),
    (0xD8BD4, 4, 1000000, "DEOC clock divisor"),
    (0xB2E60, 4, 4298400, "Strict start proximity threshold, seconds"),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    data = a.rkof.read_bytes()
    assert hashlib.sha256(data).hexdigest() == SHA
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    md.detail = True
    md.skipdata = True
    spec = {"source": {"name": "AirPods Pro 3 9B47 RKOF", "size": len(data), "sha256": SHA},
            "scope": "Pinned static bytes and instruction anchors; see separate bounded runtime replay.",
            "regions": [], "words": []}
    text = ["9B47 CLOCK AND TEMPORARY CHARGE WINDOW: BOUNDED STATIC PROOF", ""]
    for lo, hi, label in REGIONS:
        fragment = data[lo:hi]
        digest = hashlib.sha256(fragment).hexdigest()
        spec["regions"].append({"start": hex(lo), "end": hex(hi), "sha256": digest, "label": label})
        text.extend([f"## {lo:#x}..{hi:#x}: {label}", f"sha256 {digest}"])
        for i in md.disasm(fragment, lo):
            note = ""
            if i.id and i.mnemonic.startswith("ldr"):
                for o in i.operands:
                    if o.type == ARM_OP_MEM and o.mem.base == ARM_REG_PC:
                        ptr = ((i.address + 4) & ~3) + o.mem.disp
                        if 0 <= ptr <= len(data) - 4:
                            note += f" ; [{ptr:#x}]={struct.unpack_from('<I', data, ptr)[0]:#x}"
            text.append(f"{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}{note}")
        text.append("")
    text.append("## Exact literal/table words")
    for ptr, width, expected, label in WORDS:
        value = int.from_bytes(data[ptr:ptr + width], "little")
        assert value == expected, (hex(ptr), value, expected)
        spec["words"].append({"offset": hex(ptr), "width": width, "value": value, "label": label})
        text.append(f"{ptr:#x}: u{width * 8} {value:#x}; {label}")
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "proof-spec.json").write_text(json.dumps(spec, indent=2) + "\n")
    (a.out / "bounded-proof.txt").write_text("\n".join(text) + "\n")
    print(json.dumps({"regions": len(REGIONS), "region_bytes": sum(b-a for a,b,_ in REGIONS), "words": len(WORDS)}))


if __name__ == "__main__":
    main()
