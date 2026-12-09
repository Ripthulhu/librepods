#!/usr/bin/env python3
"""Verify pinned policy evidence and emit annotated bounded Thumb disassembly.

Verified with Capstone 5.0.7. Does not read a device or use a network. The manifest
pins the image, bounded code/data regions, literals and specific direct calls.
Whole-image branch scans are syntactic cross-references, not a proof that no
indirect call can exist.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct

import capstone
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
from capstone.arm import ARM_OP_MEM, ARM_REG_PC


def direct_branches(blob):
    for address in range(0, len(blob) - 4, 2):
        high, low = struct.unpack_from("<HH", blob, address)
        if high & 0xF800 != 0xF000 or low & 0xD000 not in (0x9000, 0xD000):
            continue
        sign = high >> 10 & 1
        j1, j2 = low >> 13 & 1, low >> 11 & 1
        immediate = ((sign << 24) | (((~(j1 ^ sign)) & 1) << 23) |
                     (((~(j2 ^ sign)) & 1) << 22) | ((high & 0x3FF) << 12) |
                     ((low & 0x7FF) << 1))
        if sign:
            immediate -= 1 << 25
        yield address, address + 4 + immediate, ("bl" if low & 0xD000 == 0xD000 else "b.w")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rkof", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    args = parser.parse_args()
    spec = json.loads(Path(__file__).with_name("proof-spec.json").read_text())
    blob = args.rkof.read_bytes()
    assert len(blob) == spec["source"]["size"], "unexpected firmware size"
    assert hashlib.sha256(blob).hexdigest() == spec["source"]["sha256"], "unexpected firmware hash"
    dis = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    dis.detail = True
    lines = ["AirPods Pro 3 9B47: bounded charging policy evidence",
             f"Image SHA256: {spec['source']['sha256']}",
             "Addresses equal file offsets in the relevant rkof regions.",
             "No physical charging or complete-system behavior was measured.", ""]
    for region in spec["regions"]:
        start, end = int(region["start"], 16), int(region["end"], 16)
        body = blob[start:end]
        assert hashlib.sha256(body).hexdigest() == region["sha256"], region["label"]
        lines += [f"## {region['label']} [{start:#x}, {end:#x})",
                  f"SHA256: {region['sha256']}"]
        if region["kind"] == "data":
            lines.append(body.hex(" "))
        else:
            consumed = 0
            for instruction in dis.disasm(body, start):
                consumed += instruction.size
                note = ""
                for operand in instruction.operands:
                    if operand.type == ARM_OP_MEM and operand.mem.base == ARM_REG_PC:
                        pointer = ((instruction.address + 4) & ~3) + operand.mem.disp
                        if 0 <= pointer <= len(blob) - 4:
                            value = struct.unpack_from("<I", blob, pointer)[0]
                            note += f" ; literal[{pointer:#x}]={value:#x}"
                lines.append(f"{instruction.address:08x} {instruction.bytes.hex():10} "
                             f"{instruction.mnemonic:10} {instruction.op_str}{note}")
            assert consumed == len(body), f"incomplete bounded disassembly: {region['label']}"
        lines.append("")
    for literal in spec["literals"]:
        address = int(literal["address"], 16)
        expected = bytes.fromhex(literal["hex"])
        assert blob[address:address + len(expected)] == expected, literal["label"]
        lines.append(f"Literal {address:#x}: {expected.hex(' ')} ; {literal['label']}")
    all_branches = list(direct_branches(blob))
    calls = {(address, target, kind) for address, target, kind in all_branches}
    for call in spec["direct_calls"]:
        item = int(call["address"], 16), int(call["target"], 16), call["kind"]
        assert item in calls, call
        lines.append(f"Verified {item[0]:#x} {item[2]} {item[1]:#x}: {call['label']}")
    cross_refs = {}
    lines += ["", "Syntactic direct BL/B.W cross-references (indirect calls not covered):"]
    for target_hex, expected_sites in spec["complete_direct_reference_sets"].items():
        target = int(target_hex, 16)
        actual = [hex(address) for address, dest, kind in all_branches if dest == target]
        assert actual == expected_sites, f"cross-reference mismatch: {target_hex}"
        cross_refs[target_hex] = actual
        lines.append(f"{target_hex}: {', '.join(actual)}")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "bounded-proof.txt").write_text("\n".join(line.rstrip() for line in lines) + "\n")
    report = {
        "source": spec["source"], "capstone_version": capstone.__version__,
        "status": "PASS", "verified_regions": len(spec["regions"]),
        "verified_literals": len(spec["literals"]),
        "verified_direct_calls": len(spec["direct_calls"]),
        "syntactic_direct_reference_sets": cross_refs,
        "scope": "Pinned static evidence; indirect calls and physical charging are not validated",
    }
    (args.out / "verification.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS: {len(spec['regions'])} regions, {len(spec['literals'])} literals, "
          f"{len(spec['direct_calls'])} calls; bounded-proof.txt and verification.json")


if __name__ == "__main__":
    main()
