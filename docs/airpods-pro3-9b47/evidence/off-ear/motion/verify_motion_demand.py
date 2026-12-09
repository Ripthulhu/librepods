#!/usr/bin/env python3
"""Verify bounded devmotion6 demand/output-gate evidence in AirPods Pro 3 9B47.

This program only reads the two supplied firmware images. It sends no device
commands and does not infer a supported host command from an internal method.
Capstone is used only to render the selected code ranges for human review.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

PINS = {
    "rkof": (2546848, "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"),
    "aopf": (753440, "8163cfe8a09c76c8ff1dbc5792f4a364ed342c0ad4ec22fa24dff3931c73760f"),
}

# Half-open ranges, deliberately omitting literal pools and the TBB table.
RANGES = {
    "rkof": [
        ("standard versus FF feature forwarding", 0x18585c, 0x185890),
        ("cached interval update and FastPath eligibility", 0x185c3c, 0x185cbe),
    ],
    "aopf": [
        ("set-report entry and dispatch", 0x5034c, 0x5039e),
        ("set-report cases after TBB table", 0x503aa, 0x5053c),
        ("owner-event output-enable callback", 0x505a8, 0x505b4),
        ("motion demand reconfiguration", 0x505d0, 0x5075e),
        ("first producer output gate", 0x5091e, 0x50946),
        ("second producer output gate", 0x50a34, 0x50a5a),
        ("FF/D6/D9 flag consumed in report construction", 0x50c92, 0x50ccc),
        ("base device owner-event dispatch", 0x1cb32, 0x1cb52),
    ],
}

# Small byte checks name the precise machine-code facts used in FINDINGS.md.
ANCHORS = {
    "rkof": [
        (0x185860, "ff2a", "feature ID comparison is FF"),
        (0x185878, "0229", "FF path requires feature report type 2"),
        (0x185882, "d621", "FF path forwards internal D6"),
        (0x185c4c, "a96f814233d0", "cached interval equality branches to epilogue"),
        (0x185c7e, "a867", "changed interval updates object+78"),
        (0x185c9a, "44f62061", "FastPath interval comparison is 20000 us"),
    ],
    "aopf": [
        (0x503b2, "89f8b861", "D3 stores Boolean at object+1b8"),
        (0x503f2, "d928", "D6 variable-length payload selects inner D9"),
        (0x50402, "89f8f801", "D6/D9 stores Boolean at object+1f8"),
        (0x50412, "c9f87861", "report 0 writes primary interval object+178"),
        (0x5046e, "89f8f801", "direct D9 stores same Boolean object+1f8"),
        (0x50492, "c9f8f061", "D5 writes report-mode object+1f0"),
        (0x50528, "c9f87c61", "DB writes secondary interval object+17c"),
        (0x505ae, "80f86521", "owner-event callback writes output gate object+165"),
        (0x5060a, "94f8b811", "zero primary interval checks object+1b8"),
        (0x50610, "d4f87c11", "then checks secondary interval object+17c"),
        (0x50616, "00f08280", "zero demand enters stop path 5071e"),
        (0x5091e, "94f86511012960d1", "first producer requires object+165 == 1"),
        (0x50a42, "9bf865010128f4d1", "second producer requires object+165 == 1"),
        (0x50c9e, "9bf8f801", "object+1f8 used during report construction"),
        (0x1cb42, "436d", "base owner event 2 calls vtable+54"),
    ],
}

EXPECTED_SETTERS = {
    0xd1: 0x50534, 0xd2: 0x50534, 0xd3: 0x503aa,
    0xd4: 0x50440, 0xd5: 0x5048c, 0xd6: 0x50440,
    0xd7: 0x50498, 0xd8: 0x50440, 0xd9: 0x50466,
    0xda: 0x50440, 0xdb: 0x50446,
}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof", type=Path, required=True)
    p.add_argument("--aopf", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB)
    images = {k: getattr(args, k).read_bytes() for k in PINS}
    result = {"scope": "AirPods Pro 3 9B47; static bounded verification; no hardware experiment", "images": {}, "checks": []}
    proof = []
    for k, data in images.items():
        size, digest = PINS[k]
        actual = hashlib.sha256(data).hexdigest()
        assert len(data) == size and actual == digest, f"unexpected {k} image"
        result["images"][k] = {"bytes": len(data), "sha256": actual}
        for addr, expected, description in ANCHORS[k]:
            expected = bytes.fromhex(expected)
            assert data[addr:addr+len(expected)] == expected, (k, hex(addr), description)
            result["checks"].append({"image": k, "address": hex(addr), "fact": description})
        for title, start, end in RANGES[k]:
            proof.append(f"\n## {k} {title} [{start:#x}, {end:#x})")
            window = data[start:end]
            proof.append("window SHA256 " + hashlib.sha256(window).hexdigest())
            for insn in md.disasm(window, start):
                proof.append(f"{insn.address:08x} {insn.bytes.hex():12} {insn.mnemonic:10} {insn.op_str}")
    aop = images["aopf"]
    actual_setters = {0xd1+i: 0x5039e + 2*aop[0x5039e+i] for i in range(11)}
    assert actual_setters == EXPECTED_SETTERS, actual_setters
    result["four_byte_set_dispatch"] = {hex(k): hex(v) for k,v in actual_setters.items()}
    assert struct.unpack_from("<I", aop, 0x96ed8)[0] == 0x505a9
    assert struct.unpack_from("<I", aop, 0x96ea4)[0] == 0x5034d
    assert struct.unpack_from("<I", aop, 0x50760)[0] == 200000
    result["literal_checks"] = {
        "devmotion6_vtable_96e84_plus20": "set-report 5034d",
        "devmotion6_vtable_96e84_plus54": "owner-event Boolean setter 505a9",
        "special_primary_interval": 200000,
    }
    result["limitations"] = [
        "The byte at object+165 is an output gate, but no wear-state origin or host override is established.",
        "The FF/D6/D9 bit is consumed by report construction; an awake interpretation is not established.",
        "No direct wear-state check in the bounded demand function does not exclude other firmware gates.",
        "A host interval request or active Bluetooth transport does not prove fresh IMU sampling off-ear.",
    ]
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    (args.out / "bounded-proof.txt").write_text("\n".join(proof) + "\n")
    print(json.dumps({"status": "verified", "byte_anchors": len(result["checks"]), "dispatch_cases": len(actual_setters), "output": str(args.out)}))


if __name__ == "__main__":
    main()
