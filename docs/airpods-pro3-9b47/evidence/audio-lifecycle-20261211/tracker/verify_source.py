#!/usr/bin/env python3
"""Verify pinned image, finite ranges, dispatch literals and lifecycle table."""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB

EXPECTED = {
    "runn": "ustr:updt sedc:runn paus:paus uclp:paus stop:idle ucls:idle eror:eror rest:idle stsu:runn",
    "updt": "ucmp:runn sedc:updt paus:paup uclp:paus stop:stup ucls:idle eror:eror rest:idle stsu:updt",
    "unin": "init:idle",
    "idle": "rest:idle eror:eror sesc:conf deit:unin",
    "conf": "rest:idle eror:eror clsc:idle sedc:redy stsu:conf",
    "redy": "rest:idle eror:eror sedc:redy cldc:conf strt:runn stsu:redy",
    "paus": "eror:eror rest:idle sedc:paus stop:idle ucls:idle resm:runn stsu:paus",
    "paup": "eror:eror rest:idle sedc:paup ucls:idle stop:stup resm:updt ucmp:paus uclp:paus stsu:paup",
    "stup": "eror:eror rest:idle sedc:stup ucls:idle ucmp:idle strt:updt stsu:stup",
    "eror": "eror:eror rest:idle",
}


def four_name(value):
    return value.to_bytes(4, "big").decode("ascii")


def verify(blob, spec):
    assert len(blob) == spec["image"]["bytes"]
    assert hashlib.sha256(blob).hexdigest() == spec["image"]["sha256"]
    for r in spec["regions"]:
        raw = blob[int(r["start"], 16):int(r["end_exclusive"], 16)]
        assert hashlib.sha256(raw).hexdigest() == r["sha256"], r["name"]
    for word in spec["words"]:
        assert struct.unpack_from("<I", blob, int(word["address"], 16))[0] == int(word["value"], 16), word
    for entry in spec["property_tbh"]:
        encoded = struct.unpack_from("<H", blob, int(entry["address"], 16))[0]
        assert 0x12C21C + 2 * encoded == int(entry["target"], 16), entry
    for i, (state, transitions) in enumerate(EXPECTED.items()):
        offset = 0x23EC50 + i * 0x90
        raw_state, count = struct.unpack_from("<II", blob, offset)
        assert four_name(raw_state) == state
        actual = []
        for n in range(count):
            operation, target = struct.unpack_from("<II", blob, offset + 8 + n * 8)
            actual.append(f"{four_name(operation)}:{four_name(target)}")
        assert " ".join(actual) == transitions, (state, actual)
    return {"result": "PASS", "source_sha256": spec["image"]["sha256"],
            "bounded_regions": len(spec["regions"]), "literal_words": len(spec["words"]),
            "property_routes": len(spec["property_tbh"]), "states": 10,
            "transitions": sum(len(v.split()) for v in EXPECTED.values())}


def render(blob, spec):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    lines = ["9B47 tracker lifecycle: bounded source evidence",
             f"RKOF SHA256 {spec['image']['sha256']}",
             "Addresses are raw RKOF offsets. Data regions are never disassembled.", ""]
    for r in spec["regions"]:
        a, z = int(r["start"], 16), int(r["end_exclusive"], 16)
        lines += [f"## {r['name']} {a:#x}..{z:#x} (exclusive) {r['kind']}", f"sha256 {r['sha256']}"]
        if r["kind"] == "code":
            decoded = list(md.disasm(blob[a:z], a))
            assert sum(i.size for i in decoded) == z - a, r["name"]
            lines += [f"{i.address:08x}: {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}" for i in decoded]
        elif r["name"] == "tracker_transition_table":
            for i, (state, transitions) in enumerate(EXPECTED.items()):
                lines.append(f"{a + i * 0x90:08x}: {state} count={len(transitions.split())} {transitions}")
        else:
            lines += [f"{p:08x}: {blob[p:min(p + 16, z)].hex()}" for p in range(a, z, 16)]
        lines.append("")
    lines += ["## Verified literal and virtual-table words"]
    lines += [f"{w['address']}: {w['value']}" for w in spec["words"]]
    lines += ["", "## Verified property table targets"]
    lines += [f"property {e['property']} halfword {e['address']} -> {e['target']}" for e in spec["property_tbh"]]
    return "\n".join(lines) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rkof", required=True)
    p.add_argument("--spec", type=Path, default=Path(__file__).with_name("proof-spec.json"))
    p.add_argument("--proof", type=Path)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    blob = Path(args.rkof).read_bytes()
    spec = json.loads(args.spec.read_text())
    result = verify(blob, spec)
    if args.proof:
        args.proof.write_text(render(blob, spec))
    result_text = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(result_text)
    print(result_text, end="")


if __name__ == "__main__":
    main()
