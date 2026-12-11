#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify the bounded 9B47 local control-dispatch coverage correction.

Standard library only. Reads a separately supplied RKOF image; no firmware
execution or device I/O. A host control name is not a support declaration.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
RKOF_SIZE = 2546848
RKOF_SHA256 = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"


def conditional_wide(image, at):
    first, second = struct.unpack_from("<HH", image, at)
    assert first & 0xF800 == 0xF000 and second & 0xD000 == 0x8000
    immediate = ((first >> 10 & 1) << 20) | ((second >> 11 & 1) << 19)
    immediate |= ((second >> 13 & 1) << 18) | ((first & 0x3F) << 12)
    immediate |= (second & 0x7FF) << 1
    if immediate & 1 << 20:
        immediate -= 1 << 21
    return first >> 6 & 15, at + 4 + immediate


def unconditional_wide(image, at):
    first, second = struct.unpack_from("<HH", image, at)
    assert first & 0xF800 == 0xF000 and second & 0xD000 == 0x9000
    sign = first >> 10 & 1
    i1 = 1 ^ ((second >> 13 & 1) ^ sign)
    i2 = 1 ^ ((second >> 11 & 1) ^ sign)
    immediate = sign << 24 | i1 << 23 | i2 << 22
    immediate |= (first & 0x3FF) << 12 | (second & 0x7FF) << 1
    if sign:
        immediate -= 1 << 25
    return at + 4 + immediate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rkof", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    image = args.rkof.read_bytes()
    assert len(image) == RKOF_SIZE
    assert hashlib.sha256(image).hexdigest() == RKOF_SHA256
    spec = json.loads((HERE / "proof-spec.json").read_text())
    for row in spec["regions"]:
        start, end = int(row["start"], 16), int(row["end_exclusive"], 16)
        assert hashlib.sha256(image[start:end]).hexdigest() == row["sha256"], row["label"]

    # Control ID is normalized request+6. TBH is indexed by ID-1, bounded
    # inclusively by 0x41: this is a 66-entry table, covering IDs 1..0x42.
    assert image[0x9642E:0x96434].hex() == "a079411e4129"
    assert conditional_wide(image, 0x96434) == (8, 0x97050)  # unsigned HI
    assert image[0x96438:0x9643C].hex() == "dfe811f0"
    base = 0x9643C
    entries = struct.unpack_from("<66H", image, base)
    destinations = {identifier: base + 2 * entry for identifier, entry in enumerate(entries, 1)}
    direct_return = [identifier for identifier, dest in destinations.items() if dest == 0x97050]
    assert direct_return == [2, 3, 9, 14, 15, 16, 17, 25, 30, 33, 39, 56, 63, 64, 65]
    named_direct = [0x1E, 0x27, 0x38, 0x3F, 0x40, 0x41]
    assert all(destinations[identifier] == 0x97050 for identifier in named_direct)

    # 0x42 takes the common gate. If that gate returns zero, ID-4=0x3e is
    # above 0x27, reaching the final comparisons; none equals 0x42.
    assert destinations[0x42] == 0x964C0
    assert image[0x964C4:0x964C6].hex() == "0028"
    assert conditional_wide(image, 0x964C6) == (1, 0x97050)
    assert image[0x964CA:0x964D4].hex() == "a079e568011f272951d8"
    assert image[0x96578:0x9657A].hex() == "0128"
    assert image[0x9657E:0x96580].hex() == "3428"
    assert image[0x96584:0x96586].hex() == "3928"
    assert conditional_wide(image, 0x9657A) == (0, 0x96D68)
    assert conditional_wide(image, 0x96580) == (0, 0x96D4C)
    assert conditional_wide(image, 0x96586) == (1, 0x97050)

    # The destination really is the return epilogue, not an unknown-command
    # handler. The log before dispatch and common context gate are separate.
    assert image[0x97050:0x97052].hex() == "20b0"
    assert unconditional_wide(image, 0x97052) == 0x1CC8D4
    assert image[0x1CC8D4:0x1CC8DA].hex() == "bde8000bf0bd"
    result = {
        "all_passed": True,
        "source_sha256": RKOF_SHA256,
        "bounded_regions": len(spec["regions"]),
        "dispatch_entries": len(entries),
        "table_first_id": "0x01",
        "table_last_id": "0x42",
        "direct_return_ids": [f"0x{v:02x}" for v in direct_return],
        "catalog_named_direct_return_ids": [f"0x{v:02x}" for v in named_direct],
        "common_gate_then_return_id": "0x42",
        "firmware_executed": False,
        "device_requests": 0,
        "scope": "RKOF local normalized-control callback at 0x9640c only",
        "limitations": [
            "No whole-device support/absence claim; upstream forwarding and other firmware are outside this proof.",
            "The entry logs before dispatch; ID0x42 also enters a common context gate.",
            "Does not establish wire ACK, readback, negotiated capability, or an alternate command.",
        ],
    }
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
