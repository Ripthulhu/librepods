#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded source evidence for the 9B47 LRS scheduler lifecycle.

Standard library only. Does not execute firmware, contact a device or write
the input image. Semantic behavior is separately exercised by replay_scheduler.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent


def branch_wide(image, at):
    first, second = struct.unpack_from("<HH", image, at)
    assert first & 0xf800 == 0xf000 and second & 0xd000 in (0x9000, 0xd000)
    sign = first >> 10 & 1
    i1 = 1 ^ ((second >> 13 & 1) ^ sign)
    i2 = 1 ^ ((second >> 11 & 1) ^ sign)
    imm = sign << 24 | i1 << 23 | i2 << 22 | (first & 0x3ff) << 12 | (second & 0x7ff) << 1
    if sign:
        imm -= 1 << 25
    return at + 4 + imm


def mov_imm(image, at, top=False):
    first, second = struct.unpack_from("<HH", image, at)
    assert first & 0xfbf0 == (0xf2c0 if top else 0xf240) and second & 0x8000 == 0
    return (second >> 8) & 15, (first & 15) << 12 | (first >> 10 & 1) << 11 | (second >> 12 & 7) << 8 | (second & 255)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof", type=Path, required=True)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    image = args.rkof.read_bytes()
    spec = json.loads((HERE / "proof-spec.json").read_text())
    assert len(image) == spec["image"]["bytes"]
    assert hashlib.sha256(image).hexdigest() == spec["image"]["sha256"]
    for row in spec["regions"]:
        start, end = int(row["start"], 16), int(row["end_exclusive"], 16)
        assert hashlib.sha256(image[start:end]).hexdigest() == row["sha256"], row["label"]
    for row in spec["anchors"]:
        at = int(row["at"], 16)
        expected = bytes.fromhex(row["bytes"])
        assert image[at:at + len(expected)] == expected, row["label"]
    for row in spec["words"]:
        assert struct.unpack_from("<I", image, int(row["at"], 16))[0] == int(row["value"], 16), row
    for row in spec["direct_branches"]:
        assert branch_wide(image, int(row["at"], 16)) == int(row["target"], 16), row

    low_reg, low = mov_imm(image, 0x6280)
    top_reg, top = mov_imm(image, 0x6288, True)
    assert low_reg == top_reg == 4
    wrapper = low | top << 16
    assert wrapper + 0x18 == 0x20011008
    assert image[0x4d52:0x4d56].hex() == "04f11800"  # r0=wrapper+0x18
    assert branch_wide(image, 0x4d68) == 0x16551c
    assert image[0x16556c:0x16556e].hex() == "0249"  # table header literal
    assert branch_wide(image, 0x16556e) == 0x1d3d9c
    assert image[0x1d3d9c:0x1d3da0].hex() == "08310160"  # +8, store vptr
    assert struct.unpack_from("<I", image, 0x165578)[0] + 8 == 0x241ea0

    # Explicit checks tie each selected virtual slot to its concrete method.
    tracker_slots = {0xd0: 0x131fdd, 0xd4: 0x131feb, 0xd8: 0x131ff3,
                     0xf0: 0x132061, 0x108: 0x141155, 0x10c: 0x141325, 0x110: 0x1413d5}
    lrs_slots = {0x14: 0x164a15, 0x54: 0x164f11, 0x6c: 0x16505f}
    for offset, target in tracker_slots.items():
        assert struct.unpack_from("<I", image, 0x23f3a8 + offset)[0] == target
    for offset, target in lrs_slots.items():
        assert struct.unpack_from("<I", image, 0x241ea0 + offset)[0] == target
    assert image[0x131fdc:0x131fe6].hex() == "d0f8180290f82c000238"
    assert image[0x132060:0x132064].hex() == "d0f81c02"
    assert struct.unpack_from("<f", image, 0x13206c)[0] == 0.0
    assert branch_wide(image, 0x132068) == 0x162034
    assert struct.unpack_from("<I", image, 0x24218c)[0] == 0x161f09
    assert image[0x1d146c:0x1d1474].hex() == "2068416b20460847"
    assert image[0x141056:0x14105e].hex() == "45660566c5668566"
    assert image[0x1628fa:0x162900].hex() == "002485f82c40"
    assert image[0x163304:0x16330c].hex() == "0220002485f82c00"
    assert image[0x164ce4:0x164cee].hex() == "d4f88020032084f82c00"
    assert image[0x1413b4:0x1413b6].hex() == "0020"
    assert image[0x1d1e0c:0x1d1e0e].hex() == "4022"  # memcpy length 0x40

    result = {"all_passed": True, "image_sha256": spec["image"]["sha256"],
              "bounded_regions": len(spec["regions"]),
              "bounded_bytes": sum(int(x["end_exclusive"], 16) - int(x["start"], 16) for x in spec["regions"]),
              "instruction_anchors": len(spec["anchors"]), "literal_words": len(spec["words"]),
              "direct_branches": len(spec["direct_branches"]),
              "installed_lrs_runtime_object": hex(wrapper + 0x18), "installed_lrs_vtable": "0x241ea0",
              "tracker_method_slots": {hex(k): hex(v) for k, v in tracker_slots.items()},
              "lrs_method_slots": {hex(k): hex(v) for k, v in lrs_slots.items()},
              "ordinary_zero_adapter": "0x132060 -> 0x162034, float32 zero",
              "separate_local_reset": "0x242158+0x34 -> 0x161f08",
              "firmware_executed": False, "device_requests": 0,
              "limits": ["Bounded source and object/slot closure, not exhaustive whole-firmware call graph.",
                         "Local reset virtual dispatch is identified; an ordinary tracker path invoking it is not established.",
                         "Register writes and interrupt callbacks are not proof of actual PLL settling or audible cause."]}
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(text)
    print(text, end="")


if __name__ == "__main__":
    main()
