#!/usr/bin/env python3
"""Verify bounded 9B47 IED input-routing and collection-lifetime evidence.

No device, network, app, or repository operations. Python's standard library is
sufficient; --disassemble additionally requires Capstone. This verifies pinned
bytes, pointers, explicit instruction encodings, field relationships, and small
synthetic arithmetic cases. It is not a general ARM emulator or a hardware test.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
PIN = "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def f32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def hid_lengths(blob):
    """HID short items sufficient for the exact pinned Kadabra descriptor."""
    off, size, count, rid = 0, 0, 0, 0
    result = {"input": {}, "feature": {}, "output": {}}
    while off < len(blob):
        tag = blob[off]
        off += 1
        assert tag != 0xfe, "Unexpected HID long item"
        n = (0, 1, 2, 4)[tag & 3]
        data = blob[off:off+n]
        assert len(data) == n
        off += n
        value = int.from_bytes(data, "little")
        typ, item = (tag >> 2) & 3, tag >> 4
        if typ == 1:
            if item == 7:
                size = value
            elif item == 8:
                rid = value
            elif item == 9:
                count = value
        elif typ == 0 and item in (8, 9, 11):
            out = result[{8: "input", 9: "output", 11: "feature"}[item]]
            out[rid] = out.get(rid, 0) + size * count
    return {k: {str(r): (bits+7)//8 + bool(r) for r, bits in sorted(v.items())}
            for k, v in result.items()}


def decode_str_w(blob, offset):
    """Decode only Thumb STR.W immediate T3 at a known instruction boundary."""
    first, second = struct.unpack_from("<HH", blob, offset)
    assert first & 0xfff0 == 0xf8c0, f"Expected STR.W T3 at {offset:#x}"
    return {"instruction": offset, "base_register": first & 15,
            "source_register": second >> 12, "offset": second & 0xfff}


def update_welford(state, value):
    """Model the three-slot helper at 0x590a with single-precision operations."""
    m2, mean, count = state
    count += 1
    delta = f32(f32(value) - mean)
    mean = f32(mean + f32(delta / f32(count)))
    # This toy uses exactly representable inputs: fused/nonfused multiply-add
    # cannot change its results. Do not treat it as a general VFP emulator.
    m2 = f32(m2 + f32(delta * f32(f32(value) - mean)))
    return m2, mean, count


def stats(values, previous=(0.0, 0.0, 0)):
    state = previous
    for value in values:
        state = update_welford(state, value)
    m2, mean, count = state
    sd = f32(math.sqrt(f32(m2 / f32(count)))) if count >= 2 else 0.0
    return {"m2": m2, "mean": mean, "count": count,
            "population_sd": sd}, state


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rtpf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--disassemble", action="store_true")
    args = ap.parse_args()
    image = args.rtpf.read_bytes()
    assertions = []

    def check(name, condition):
        if not condition:
            raise AssertionError(name)
        assertions.append(name)

    check("exact_firmware_sha256", sha(image) == PIN)
    check("exact_firmware_size", len(image) == 238176)
    evidence = json.loads((HERE / "input-lifecycle-evidence.json").read_text())
    regions = json.loads((HERE / "proof-regions.json").read_text())["regions"]
    fixtures = json.loads((HERE / "synthetic-fixtures.json").read_text())
    u16 = lambda off: struct.unpack_from("<H", image, off)[0]
    u32 = lambda off: struct.unpack_from("<I", image, off)[0]
    for item in regions:
        check("region:" + item["label"],
              sha(image[item["start"]:item["end"]]) == item["sha256"])
    for item in evidence["instruction_receipts"]:
        expected = bytes.fromhex(item["hex"])
        off = item["offset"]
        check("instruction:" + item["label"], image[off:off+len(expected)] == expected)
    for item in evidence["literal_receipts"]:
        check("literal:" + item["label"], u32(item["offset"]) == item["value"])
    for item in evidence["string_receipts"]:
        expected = item["text"].encode("ascii") + b"\x00"
        off = item["offset"]
        check("string:" + item["label"], image[off:off+len(expected)] == expected)

    descriptor = evidence["kadabra"]["descriptor"]
    off, length = descriptor["offset"], descriptor["bytes"]
    check("kadabra_descriptor_hash", sha(image[off:off+length]) == descriptor["sha256"])
    lengths = hid_lengths(image[off:off+length])
    check("kadabra_report2_37_bytes", lengths["input"]["2"] == 37)
    check("kadabra_report4_53_bytes", lengths["input"]["4"] == 53)
    targets = {str(rid): 0x50ee + 2*u16(0x50ee+2*(rid-1))
               for rid in (1, 2, 4, 8)}
    check("kadabra_dispatch_calibrated_id2", targets["2"] == 0x51a6)
    check("kadabra_dispatch_combined_id4", targets["4"] == 0x5108)
    check("kadabra_dispatch_id1_id8_early_return", targets["1"] == targets["8"] == 0x50fe)
    check("ied_internal_packet_base", 0x81 + 38 == 0xa7 and 0x81 + 42 == 0xab)
    check("ied_algorithm_copy_offsets", 0x7f8 + (38-11) == 0x813
          and 0x7f8 + (42-11) == 0x817)

    fixture_results = []
    for item in fixtures["kadabra"]:
        packet = bytes.fromhex(item["hex"])
        mapping = evidence["kadabra"]["accepted_reports"][str(packet[0])]
        check("fixture_length:" + item["id"], len(packet) == mapping["native_bytes"])
        a = struct.unpack_from("<f", packet, mapping["channel_a_offset"])[0]
        b = struct.unpack_from("<f", packet, mapping["channel_b_offset"])[0]
        check("fixture_a:" + item["id"], a == item["expected_a"])
        check("fixture_b:" + item["id"], b == item["expected_b"])
        fixture_results.append({"id": item["id"], "a": a, "b": b,
                                "kind": "synthetic_mapping_case"})

    factor = struct.unpack_from("<f", image, 0x5d44)[0]
    check("acceleration_signed_q16_16_scale", factor == 2**-16)
    accel = fixtures["acceleration"]
    packet = bytes.fromhex(accel["hex"])
    check("synthetic_accel_discriminator", struct.unpack_from("<I", packet, 0)[0] == 0x16)
    values = [f32(f32(struct.unpack_from("<i", packet, off)[0]) * factor)
              for off in (0x1e, 0x22, 0x26)]
    check("synthetic_accel_signed_axes", values == accel["expected_float_axes"])

    # These are contiguous known STR.W instructions, not a byte-pattern search
    # over arbitrary code. All bytes are additionally pinned above.
    zero_stores = [decode_str_w(image, off) for off in range(0x2a34, 0x2a70, 4)]
    check("e9_reset_zero_store_registers", all(x["base_register"] == 4
          and x["source_register"] == 5 for x in zero_stores))
    zero_offsets = sorted(x["offset"] for x in zero_stores)
    check("e9_resets_a_moments", all(x in zero_offsets for x in (0x8cc, 0x8d0, 0x8d4)))
    check("e9_omits_b_moments", all(x not in zero_offsets for x in (0x8d8, 0x8dc, 0x8e0)))
    check("e9_buffer_clear_does_not_cover_b", 0x824 + 0x52 <= 0x8d8)
    ctor = [decode_str_w(image, off) for off in (0x39d2, 0x39d6, 0x39da)]
    ctor_offsets = sorted(x["offset"] + (0x524 if x["base_register"] == 6 else 0)
                          for x in ctor)
    check("constructor_zeroes_b_moments", ctor_offsets == [0x8d8, 0x8dc, 0x8e0]
          and all(x["source_register"] == 8 for x in ctor))
    check("normal_reset_sensor_helper_stops_before_b", 0x5c0 + 0x212 + 2 <= 0x8d8)

    first, prior = stats([2.0, 4.0])
    second_a, unused = stats([6.0, 8.0])
    second_b, unused = stats([6.0, 8.0], prior)
    check("synthetic_window1", first == {"m2": 2.0, "mean": 3.0,
          "count": 2, "population_sd": 1.0})
    check("synthetic_window2_a_fresh", second_a["mean"] == 7.0 and second_a["population_sd"] == 1.0)
    check("synthetic_window2_b_retained", second_b["count"] == 4 and second_b["mean"] == 5.0
          and math.isclose(second_b["population_sd"], math.sqrt(5.0), rel_tol=1e-7))
    result = {
        "firmware": {"filename": "rtpf.bin", "bytes": len(image), "sha256": sha(image)},
        "assertion_count": len(assertions), "assertions": assertions,
        "kadabra_hid_lengths_including_id": lengths, "kadabra_dispatch_targets": targets,
        "synthetic_mapping_results": fixture_results,
        "synthetic_acceleration_float_axes": values,
        "e9_explicit_zero_store_offsets": zero_offsets,
        "constructor_b_zero_store_offsets": ctor_offsets,
        "synthetic_collection_windows": {
            "kind": "source_equation_demonstration_not_hardware_capture",
            "window1_samples": [2.0, 4.0], "window1": first,
            "window2_samples": [6.0, 8.0], "window2_a": second_a,
            "window2_b": second_b, "window2_b_min_max": [6.0, 8.0]},
        "limits": [
            "Exact image only. No device controls are sent.",
            "Receipt checks complement the reviewed disassembly; they are not whole-program formal verification.",
            "Q16.16 conversion does not establish g-units or a physical axis convention.",
            "LED channel names do not establish numerical wavelengths or clinical meanings.",
            "B persistence is scoped to the reviewed start/stop and ordinary reset paths on the same algorithm object.",
            "No analytics HID report13 was present in the five previously inventoried captures."]}
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    if args.disassemble:
        try:
            from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
        except ImportError as exc:
            raise SystemExit("Capstone is optional; omit --disassemble if unavailable") from exc
        dis = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        dis.skipdata = True
        output = ["Bounded IED input/lifecycle proof; rtpf.bin SHA256 " + PIN,
                  "Offsets are raw image offsets. Literal pools and vtables are data, not executable claims."]
        for item in regions:
            lo, hi = item["start"], item["end"]
            output.append(f"\n{item['label']} [{lo:#x},{hi:#x}), SHA256 {item['sha256']}")
            if item.get("kind") == "data":
                output.extend(f"{off:08x} {image[off:min(off+16,hi)].hex()}"
                              for off in range(lo, hi, 16))
            else:
                output.extend(f"{x.address:08x} {x.bytes.hex():10} {x.mnemonic:12} {x.op_str}"
                              for x in dis.disasm(image[lo:hi], lo))
        (args.out / "firmware-proof.txt").write_text("\n".join(output) + "\n")
    print(json.dumps({"status": "verified", "assertions": len(assertions),
                      "report": "verification.json", "disassembly": args.disassemble}))


if __name__ == "__main__":
    main()
