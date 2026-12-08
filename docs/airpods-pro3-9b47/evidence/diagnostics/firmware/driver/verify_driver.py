#!/usr/bin/env python3
"""Read-only verification of the pinned 9B47 drvcomm second-pass evidence.

No device connection, requests, firmware writes, dependencies or network access.
Checks complete source hashes, bounded regions, literal service table, vtable
targets, registration call sites and the conservative output-capacity arithmetic.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path


def sha(data):
    return hashlib.sha256(data).hexdigest()


def branch_target(data, offset):
    h, low = struct.unpack_from("<HH", data, offset)
    if h & 0xF800 != 0xF000 or low & 0xD000 not in (0x9000, 0xD000):
        raise ValueError(f"Not a Thumb BL/B.W at {offset:#x}")
    s, j1, j2 = (h >> 10) & 1, (low >> 13) & 1, (low >> 11) & 1
    delta = (s << 24) | ((1 ^ (j1 ^ s)) << 23) | ((1 ^ (j2 ^ s)) << 22)
    delta |= ((h & 1023) << 12) | ((low & 2047) << 1)
    if s:
        delta -= 1 << 25
    return offset + 4 + delta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rkof", type=Path, required=True)
    parser.add_argument("--rtpf", type=Path, required=True)
    parser.add_argument("--receipt", type=Path,
                        default=Path(__file__).with_name("driver-evidence.json"))
    args = parser.parse_args()
    receipt = json.loads(args.receipt.read_text())
    images = {}
    for key in ("rkof", "rtpf"):
        images[key] = getattr(args, key).read_bytes()
        source = receipt["sources"][key]
        assert len(images[key]) == source["bytes"], f"{key}: size"
        assert sha(images[key]) == source["sha256"], f"{key}: hash"
    for region in receipt["regions"]:
        a = int(region["start_file_offset"], 16)
        b = int(region["end_file_offset_exclusive"], 16)
        data = images[region["source"]][a:b]
        assert len(data) == b-a, region["id"]
        assert sha(data) == region["sha256"], region["id"]
        assert data.startswith(bytes.fromhex(region["first_bytes_hex"])), region["id"]

    rk, rt = images["rkof"], images["rtpf"]
    u32 = lambda data, offset: struct.unpack_from("<I", data, offset)[0]
    assert u32(rk, 0x243DC4 + 0x78) == 0x1890F9
    assert u32(rk, 0x243DC4 + 0x94) == 0x189A35
    assert u32(rk, 0x243DC4 + 0x0C) == 0x188831
    assert u32(rk, 0x265500) == 0x251B93
    assert struct.unpack_from("<H", rk, 0x265504)[0] == 0
    assert struct.unpack_from("<H", rk, 0x26B96C)[0] == 0

    for item in receipt["native_service_table"]:
        offset = 0x312B0 + item["internal_id"] * 8
        assert u32(rt, offset) == item["internal_id"]
        name_offset = u32(rt, offset + 4)
        end = rt.index(0, name_offset)
        assert rt[name_offset:end].decode("ascii") == item["name"]
    for item in receipt["normal_registration_calls"]:
        call = int(item["call_file_offset"], 16)
        assert branch_target(rt, call) == 0x15870
        mov_offset = int(item["id_instruction_file_offset"], 16)
        assert struct.unpack_from("<H", rt, mov_offset)[0] == 0x2000 | item["internal_id"]
    assert branch_target(rt, 0x2E2D4) == 0x15698  # separate comm ID0 publication
    assert branch_target(rk, 0x11821C) == 0x11A4F8
    assert branch_target(rk, 0x119E1E) == 0x11A4F8

    # Header sizing uses a 14-bit sequence and flags=1; two scalar varints
    # need at most five bytes in total. The lower bound is deliberately not
    # used to infer whether this protobuf encoder omits a zero sequence.
    capacity_cases = []
    for header_size in range(0, 6):
        transport_budget = 1001 - header_size
        allocated = transport_budget - 5
        report_room = allocated - 5
        max_nodes = (report_room - 1) // 40
        assert max_nodes == 24
        assert 1 + 40 * 24 <= report_room
        assert 1 + 40 * 25 > report_room
        assert 33 <= report_room
        capacity_cases.append({"header_size_bound_case": header_size,
                               "allocated_bytes": allocated,
                               "report_room_bytes": report_room,
                               "maximum_complete_records": max_nodes})
    expected_names = ["comm", "drvcomm", "ied", "neo", "neorelay", "kadabra",
                      "mando", "analytics", "ttr", "actin"]
    assert [r["name"] for r in receipt["conditional_clean_publication_order"]] == expected_names
    assert 1 + 40 * len(expected_names) == 401
    # Models reproduce the cited operations; they are not a firmware emulator.
    for value, expected in ((0, 1), (0xFFFFFFFE, 0xFFFFFFFF), (0xFFFFFFFF, 0xFFFFFFFF)):
        result = value + 1 if value != 0xFFFFFFFF else value
        assert result == expected
    for write, read, capacity, expected in ((12, 4, 100, 8), (4, 92, 100, 12), (7, 7, 100, 0)):
        occupied = write-read if write >= read else capacity+write-read
        assert occupied == expected
    print(json.dumps({"verified": True, "image_count": 2,
                      "region_count": len(receipt["regions"]),
                      "service_name_count": len(receipt["native_service_table"]),
                      "normal_registration_call_count": len(receipt["normal_registration_calls"]),
                      "capacity_cases": capacity_cases,
                      "hardware_requests_sent": 0,
                      "runtime_internal_node_count_proved": False}, indent=2))


if __name__ == "__main__":
    main()
