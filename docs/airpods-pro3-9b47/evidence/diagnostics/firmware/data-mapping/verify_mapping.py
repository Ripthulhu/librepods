#!/usr/bin/env python3
"""Pin the 9B47 RTPF initialized-DATA mapping from its own fwsg footer.

Standard-library verification; optional --disassemble needs Capstone.
No device connection, firmware change, or source-repository mutation occurs.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

EXPECTED_SIZE = 238176
EXPECTED_SHA256 = "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hx(value):
    return f"0x{value:x}"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rtpf", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--disassemble", action="store_true")
    p.add_argument("--capstone-path", type=Path)
    args = p.parse_args()
    image = args.rtpf.read_bytes()
    assert len(image) == EXPECTED_SIZE
    assert sha(image) == EXPECTED_SHA256

    def u32(at):
        return struct.unpack_from("<I", image, at)[0]

    # Locate the footer independently of the mapping being verified.
    footer_at = len(image) - 32
    magic, version, table_at, count, reserved = struct.unpack_from("<4sIII16s", image, footer_at)
    assert magic == b"fwsg" and version == 1 and reserved == bytes(16)
    assert table_at + count * 32 == footer_at
    assert (footer_at, table_at, count) == (0x3A240, 0x3A200, 2)
    segments = []
    for index in range(count):
        at = table_at + index * 32
        vm, file_at, file_size, memory_size, flags, name = struct.unpack_from("<QIIII8s", image, at)
        name = name.rstrip(b"\0").decode("ascii")
        assert file_at + file_size <= table_at and file_size <= memory_size
        segments.append({
            "name": name, "descriptor_offset": at, "virtual_address": vm,
            "file_offset": file_at, "file_bytes": file_size, "memory_bytes": memory_size,
            "flags_raw": flags, "raw_hex": image[at:at + 32].hex(),
        })
    text, data = segments
    assert (text["name"], text["virtual_address"], text["file_offset"], text["file_bytes"], text["memory_bytes"]) == (
        "__TEXT", 0, 0, 0x36B06, 0x36B06)
    assert (data["name"], data["virtual_address"], data["file_offset"], data["file_bytes"], data["memory_bytes"]) == (
        "__DATA", 0x20A00000, 0x38000, 0x21EC, 0x56BF0)

    def file_offset(va, length=1):
        for segment in segments:
            delta = va - segment["virtual_address"]
            if 0 <= delta and delta + length <= segment["file_bytes"]:
                return segment["file_offset"] + delta
        raise ValueError(f"Address {va:#x} (+{length:#x}) is not file-backed")

    def literal(at, expected_value):
        # Decode an actual 16-bit Thumb LDR-literal, not a byte-string proximity.
        half = struct.unpack_from("<H", image, at)[0]
        assert half & 0xF800 == 0x4800
        pool = ((at + 4) & ~3) + ((half & 255) << 2)
        value = u32(pool)
        assert value == expected_value
        return {"instruction": hx(at), "register": f"r{(half >> 8) & 7}",
                "instruction_hex": image[at:at + 2].hex(),
                "literal_offset": hx(pool), "value": hx(value)}

    literals = [
        literal(0x108, 0x20A00190),
        literal(0x833C, 0x20A02200),
        literal(0x833E, 0x20A56BF0),
        literal(0x83A0, 0x36B06),
        literal(0x83A2, 0x20A00000),
        literal(0x83AE, 0x20A56BF0),
        literal(0x2E100, 0x20A01FC0),
    ]
    assert u32(4) == 0x109
    assert image[0x170:0x174].hex() == "08f0e2b8"  # Thumb B.W 0x8338.
    assert u32(0x84DC) == data["virtual_address"] + data["file_bytes"]
    assert u32(0x84E0) == data["virtual_address"] + data["file_bytes"]

    targets = [
        ("IED policy table A region", 0x20A001A0, 0x50, 0x381A0),
        ("IED policy table B region", 0x20A001F0, 0x78, 0x381F0),
        ("Initialized core-object pointer", 0x20A013A8, 4, 0x393A8),
        ("Initialized core-object first word", 0x20A01310, 4, 0x39310),
        ("IED service registration object", 0x20A01FC0, 0x28, 0x39FC0),
    ]
    mapped_regions = []
    for name, va, length, expected_file_at in targets:
        at = file_offset(va, length)
        assert at == expected_file_at
        region = image[at:at + length]
        mapped_regions.append({
            "name": name, "virtual_address": hx(va), "file_offset": hx(at),
            "bytes": length, "sha256": sha(region), "raw_hex": region.hex(),
        })

    # Independent pointer chains agree with the footer-derived translation.
    core_pointer = u32(file_offset(0x20A013A8, 4))
    assert core_pointer == 0x20A01310
    vtable = u32(file_offset(core_pointer, 4))
    assert vtable == 0x31D30
    vtable_words = list(struct.unpack_from("<4I", image, file_offset(vtable, 16)))
    assert vtable_words == [0x22035, 0x221F9, 0x2220D, 0x22281]
    for value in vtable_words:
        assert value & 1 and file_offset(value & ~1, 2) == value & ~1
    service_at = file_offset(0x20A01FC0, 0x28)
    callback, descriptor, descriptor_length = struct.unpack_from("<3I", image, service_at + 0x14)
    assert (callback, descriptor, descriptor_length) == (0x221C9, 0x31CD8, 41)
    descriptor_bytes = image[file_offset(descriptor, descriptor_length):file_offset(descriptor, descriptor_length) + descriptor_length]
    assert sha(descriptor_bytes) == "47121bd57a15da27cd92be6dd17403cdb672eaf830ea43c2b75efdac67f4a74e"

    # A memory-only pointer must not silently index padding/footer/unrelated bytes.
    rejected = []
    for va in (0x20A021EC, 0x20A02200, 0x20A1BC70, 0x20A56BF0):
        try:
            file_offset(va)
        except ValueError:
            rejected.append(hx(va))
        else:
            raise AssertionError(f"Non-file-backed address accepted: {va:#x}")

    bounded_regions = [
        ("Reset handler setup and branch", 0x108, 0x174),
        ("Startup clear bounds", 0x8338, 0x838A),
        ("Startup text/data address use", 0x83A0, 0x83BE),
        ("Startup literal pool", 0x84A0, 0x84E4),
        ("IED registration literal load", 0x2E100, 0x2E108),
        ("fwsg segment table and footer", table_at, len(image)),
    ]
    receipt = {
        "schema": "rtpf-fwsg-data-mapping-receipt-v1",
        "image": {"filename": args.rtpf.name, "bytes": len(image), "sha256": sha(image)},
        "method": "Decode fwsg footer and segment descriptors, then independently check startup literals and initialized pointer objects.",
        "footer": {"file_offset": hx(footer_at), "magic": magic.decode(), "version": version,
                   "table_offset": hx(table_at), "segment_count": count,
                   "raw_hex": image[footer_at:].hex()},
        "segment_entry_layout": "little-endian <QIIII8s; vm, file offset, file bytes, memory span, raw flags, name",
        "segments": [{key: hx(value) if key in {"descriptor_offset", "virtual_address", "file_offset"} else value
                      for key, value in segment.items()} for segment in segments],
        "data_mapping": {
            "formula": "file_offset = 0x38000 + (RAM_address - 0x20a00000)",
            "valid_ram_half_open": ["0x20a00000", "0x20a021ec"],
            "file_half_open": ["0x38000", "0x3a1ec"],
            "memory_half_open": ["0x20a00000", "0x20a56bf0"],
        },
        "startup_and_registration_literal_loads": literals,
        "startup_initialized_end_words": [
            {"file_offset": hx(at), "value": hx(u32(at))} for at in (0x84DC, 0x84E0)
        ],
        "mapped_regions": mapped_regions,
        "core_pointer_chain": {"global_ram": "0x20a013a8", "global_file": "0x393a8",
                               "object_ram": hx(core_pointer), "object_file": hx(file_offset(core_pointer, 4)),
                               "vtable_text": hx(vtable), "first_four_thumb_targets": [hx(x) for x in vtable_words]},
        "ied_service_header": {"ram": "0x20a01fc0", "file": hx(service_at),
                               "callback_thumb": hx(callback), "descriptor_text": hx(descriptor),
                               "descriptor_bytes": descriptor_length, "descriptor_sha256": sha(descriptor_bytes)},
        "rejected_non_file_backed_addresses": rejected,
        "bounded_regions": [{"name": name, "start": hx(lo), "end_exclusive": hx(hi),
                             "bytes": hi - lo, "sha256": sha(image[lo:hi]), "first_hex": image[lo:min(lo + 16, hi)].hex()}
                            for name, lo, hi in bounded_regions],
        "limits": [
            "This proves the image-declared mapping; it is not an observation of live RAM or the external loader executing.",
            "Policy-row behavioral meaning is established by the separate sampling trace, not by this mapping check.",
            "The memory-only extent has no corresponding raw-file payload; initialization of every byte in it is not claimed.",
            "Raw segment flags are retained without assigning undocumented meanings.",
        ],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "mapping-evidence.json").write_text(json.dumps(receipt, indent=2) + "\n")
    if args.disassemble:
        if args.capstone_path:
            sys.path.insert(0, str(args.capstone_path))
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB | capstone.CS_MODE_MCLASS)
        lines = [f"Capstone {capstone.__version__}; Thumb/M-class; source SHA256 {sha(image)}", ""]
        for name, lo, hi in bounded_regions:
            lines.append(f"{name} [{lo:#x}, {hi:#x}), SHA256 {sha(image[lo:hi])}")
            if "literal pool" in name or "footer" in name:
                for at in range(lo, hi, 16):
                    lines.append(f"{at:08x}: {image[at:min(at + 16, hi)].hex(' ')}")
            else:
                for ins in md.disasm(image[lo:hi], lo):
                    lines.append(f"{ins.address:08x}: {ins.bytes.hex():10} {ins.mnemonic:8} {ins.op_str}")
            lines.append("")
        (args.out / "bounded-proof.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps({"status": "verified", "footer_offset": hx(footer_at),
                      "data_mapping": receipt["data_mapping"], "output": str(args.out)}))


if __name__ == "__main__":
    main()
