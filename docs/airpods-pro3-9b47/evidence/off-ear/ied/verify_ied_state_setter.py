#!/usr/bin/env python3
"""Verify a bounded IED state-setter trace in the supplied 9B47 RTPF image.

No device/network operations and no firmware execution. Capstone is optional
and used only when --disassemble is requested. Offsets are raw file offsets.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

SHA256 = "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"
SIZE = 238176
ANCHORS = {
    0x47BA: "b8f1010f",  # exactly one byte after the report ID
    0x47C2: "99f80040092c",  # read byte, compare with state 9
    0x47D2: "0a7a0c724a72",  # current -> previous; requested -> current
    0x47DA: "c96c8847",  # provider watchdog-support predicate
    0x47E8: "fff7fefd",  # call watchdog policy helper 0x43e8
    0x47F6: "0026",  # begin the adapter loop
    0x47F8: "95f824008642",  # current adapter count
    0x4804: "50f82600",  # adapter at source index
    0x4808: "2af0b7f9",  # shared virtual source-policy call
    0x2EB7A: "0168ca6821461047",  # vtable+0xc, requested state in r4
    0x4D88: "22480069007a01e0",  # GET reads algorithm current byte+8
    0x4D94: "8af8000000200125",  # one payload byte, report ID preserved
    0x270C: "8af80800",  # ordinary classifier can overwrite current state
    0x272C: "8af80810",  # another ordinary classifier write
    0x2668: "8af80800",  # ordinary classifier IN_EAR transition write
    0x259C: "9af81000",  # ordinary IN_EAR branch reads algorithm-enabled
    0x25B0: "8af80810",  # ordinary IN_EAR -> IN_EAR_DETECT transition
    0x2744: "9af808009af80910",  # current/previous comparison
    0x4774: "b8f1010f",  # E0's separate one-byte setter
    0x55D6: "2174",  # separate algorithm-enabled field, offset0x10
    0x55E8: "012904bf02202072",  # enabling1 starts IN_EAR_DETECT
    0x2241E: "01207047",  # installed watchdog-support predicate: true
}
REGIONS = {
    "set_dispatch": (0x4624, 0x465C),
    "set_state": (0x47BA, 0x4810),
    "source_policy_thunk": (0x2EB7A, 0x2EB82),
    "get_state": (0x4D88, 0x4D9E),
    "get_length_includes_id": (0x4E00, 0x4E0C),
    "watchdog_policy": (0x43E8, 0x4462),
    "native_watchdog_support": (0x2241E, 0x22422),
    "ordinary_state_changes": (0x26FA, 0x2764),
    "ordinary_in_ear_exit": (0x2584, 0x25C8),
    "ordinary_in_ear_state_change": (0x265E, 0x266E),
    "set_algorithm_enabled": (0x4774, 0x4786),
    "algorithm_enable_method": (0x55C8, 0x5610),
    "source_config_kadabra": (0x5468, 0x54F8),
    "source_config_accel": (0x5804, 0x586A),
}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rtpf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--disassemble", action="store_true")
    args = ap.parse_args()
    data = args.rtpf.read_bytes()
    assert len(data) == SIZE
    assert hashlib.sha256(data).hexdigest() == SHA256
    checks = []
    for offset, raw_hex in ANCHORS.items():
        raw = bytes.fromhex(raw_hex)
        assert data[offset:offset + len(raw)] == raw, hex(offset)
        checks.append({"offset": hex(offset), "expected_hex": raw_hex, "pass": True})
    u32 = lambda offset: struct.unpack_from("<I", data, offset)[0]
    target = lambda base, selector: base + 2 * struct.unpack_from(
        "<H", data, base + 2 * (selector - 0xD0))[0]
    assert target(0x465C, 0xD9) == 0x47BA
    assert target(0x4ADA, 0xD9) == 0x4D88
    assert target(0x465C, 0xE0) == 0x4774
    assert target(0x4ADA, 0xE0) == 0x4D66
    assert u32(0x4A4C) == 0x20A013A8  # shared IED core
    assert u32(0x30EB8) == 0x5469  # Kadabra policy adapter, Thumb pointer
    assert u32(0x30EE8) == 0x5805  # Accel policy adapter, Thumb pointer
    assert u32(0x31D7C) == 0x2241F  # provider+0x4c is watchdog support
    assert u32(0x30D98) == 0x1A97  # algorithm reset
    assert u32(0x30DA0) == 0x55C9  # algorithm-enable setter
    watchdog_label = b"[IED] IED Failed to enable watchdog: 0x%X\0"
    assert data[0x34994:0x34994 + len(watchdog_label)] == watchdog_label
    accel = list(struct.unpack_from("<II", data, 0x381A0 + 8))
    optical = list(struct.unpack_from("<BxxxIHH", data, 0x381F0 + 12))
    assert accel == [2, 20000]
    assert optical == [1, 31250, 65535, 0]
    result = {
        "source": {"image": "AirPods Pro 3 / 9B47 rtpf.bin", "bytes": SIZE, "sha256": SHA256},
        "method": "bounded static instruction/byte verification, not firmware execution",
        "byte_anchors": checks,
        "dispatch": {"set_D9": "0x47ba", "get_D9": "0x4d88", "set_E0": "0x4774", "get_E0": "0x4d66"},
        "state_setter": {"complete_report_length": 2, "id_hex": "d9", "valid_states": list(range(10)),
                         "current_field": "algorithm+8", "previous_field": "algorithm+9",
                         "applies_requested_state_to_each_source_adapter": True,
                         "separate_enable_latch_written": False,
                         "lease_or_timeout_in_this_handler": False},
        "initialized_IN_EAR_source_rows": {"acceleration_mode_interval": accel,
                                         "optical_mode_interval_current_words": optical},
        "regions": [{"name": name, "start": hex(a), "end_exclusive": hex(b),
                     "sha256": hashlib.sha256(data[a:b]).hexdigest()} for name, (a, b) in REGIONS.items()],
        "limits": ["No device request or observed success.",
                   "No proof that devmotion6 or Neo full-rate output resumes.",
                   "D9 changes current classifier state; ordinary classifier writes remain enabled.",
                   "No independent persistent force-state flag, scope token, timeout or automatic restoration is added by D9.",
                   "Writing a previously read D9 byte is another forced state write, not release of an override.",
                   "E0 is a separate algorithm enable control; no combined keep-streaming procedure is validated here."]
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "verification.json").write_text(json.dumps(result, indent=2) + "\n")
    if args.disassemble:
        from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
        cs = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        lines = []
        for name, (a, b) in REGIONS.items():
            lines.append(f"\n## {name}: {a:#x}..{b:#x}")
            for ins in cs.disasm(data[a:b], a):
                lines.append(f"{ins.address:08x} {ins.bytes.hex():12} {ins.mnemonic:10} {ins.op_str}")
        (args.out / "bounded-proof.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps({"pass": True, "byte_anchors": len(checks), "state_routes": 4, "source_rows": 2,
                      "out": str(args.out)}))


if __name__ == "__main__":
    main()
