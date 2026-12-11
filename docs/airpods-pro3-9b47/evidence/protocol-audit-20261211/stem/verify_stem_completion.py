#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded Pro 3 / 9B47 stem classifier and report01 field evidence.

No device or network I/O. Reads the private extracted RTPF/RKOF images and
emits only selected bytes, pointer checks and bounded Thumb disassembly.
Requires Capstone 5 for disassembly. All code addresses are image offsets.
"""

import argparse
import hashlib
import json
import struct
from pathlib import Path

IMAGES = {
    "rtpf": (238176, "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"),
    "rkof": (2546848, "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"),
}

ANCHORS = [
    ("rtpf", "triple_classifier_4_then_named_logging", 0x28AD4,
     "042006f09ff906f019fd06f0e9ff0bada64906f054faa64946e0"),
    ("rtpf", "double_classifier_2_then_named_logging", 0x28AF6,
     "022006f08ef906f008fd06f0d8ff0bada04906f043fa9f4935e0"),
    ("rtpf", "single_classifier_1_then_named_logging", 0x28B18,
     "012006f07df906f0f7fc06f0c7ff0bad914906f032fa984924e0"),
    ("rtpf", "classifier_store_in_algorithm_plus25", 0x2EE18,
     "032189f825004846fbf738bd"),
    ("rtpf", "common_path_aliases_plus25_in_fp", 0x28B84, "607809f1250b"),
    ("rtpf", "mapped_state2_output_gate", 0x293C6, "99f8d400022823d1"),
    ("rtpf", "classifier_from_plus25_to_output_plus2", 0x293EA,
     "9bf8002092b1039901208a700870"),
    ("rtpf", "input_adapter_preserves_paired_words_and_calls_consumer", 0x25E12,
     "21686c46d1f805000a780090d1f809005200d2b20190b1f803008b780d31adf8080004f10b008df80a30daf74cfb0c48214600f026fc"),
    ("rtpf", "frame_words_saved_at_engine_plus30_plus34", 0x266A2,
     "08684968002640f217128df8b261adf8b06161632063"),
    ("rtpf", "valid_output_packs_classifier_and_frame_words", 0x26700,
     "9df8b201216b626b0b238df8b601bdf8b001cdf8b711cdf8bb210021adf8b4012068c56a6daa2046a847"),
    ("rtpf", "serializer_reads_clock_via_driver", 0x26CAE,
     "044680680d461e46914608f089fc0a2dcde92e01"),
    ("rtpf", "report01_serialization", 0x26CD6,
     "e27f47f8c10c012008f0c3fce377d9f80300d9f8071047f8b70cb9f8010047f8b31c27f8b90c1420d7e0"),
    ("rtpf", "header_id_counter_clock_high_word", 0x2F668,
     "47f8bd1c07f8c30c531c07f8c22c7047"),
    ("rtpf", "driver_clock_slot_call", 0x2F5CE, "016849680847"),
    ("rtpf", "driver_clock_object", 0x27AA8, "014807f04dba"),
    ("rtpf", "clock_object_slot_call", 0x2EF48, "0168c9680847"),
    ("rtpf", "Neo_driver_vtable_binding", 0x308EE, "214b08330b60"),
    ("rtpf", "Neo_driver_owner_binding", 0x3091C, "b160"),
    ("rtpf", "Neo_vtable_final_binding", 0x30954, "0b4808303060"),
    ("rkof", "normal_forwarder_input_and_translation", 0xE95BA,
     "707f1cb929fa00f1c90740d00138c0b205289abfa5490c5c002405ad2846e8f086fc327f28462146acf73dfe"),
    ("rkof", "AACP_bud_adapter", 0x96260, "0223022a08bf01231a46e4f7dbbc"),
    ("rkof", "AACP_opcode19_then_event_then_bud", 0x7AC6E,
     "3046192151f1ebff30464946f4f7acf830464146f4f7a8f8"),
    ("rkof", "swipe_forwarder_uses_same_table", 0x16BB4E,
     "707f324616460138c0b205289abf9f49095c0021127f0ca82af77bfb"),
]

POINTERS = [
    ("rtpf", "single_function_name", 0x28D70, 0x368C9),
    ("rtpf", "triple_function_name", 0x28D80, 0x36901),
    ("rtpf", "double_function_name", 0x28D88, 0x368E5),
    ("rtpf", "Neo_vtable_init_literal", 0x30984, 0x33824),
    ("rtpf", "Neo_input_frame_consumer", 0x3382C + 0x10, 0x26695),
    ("rtpf", "Neo_report_serializer", 0x3382C + 0x2C, 0x26CA5),
    ("rtpf", "Neo_driver_vtable_init_literal", 0x30974, 0x338BC),
    ("rtpf", "Neo_driver_clock_method", 0x338C4 + 0x04, 0x27AA9),
    ("rtpf", "Neo_driver_clock_object_literal", 0x27AB0, 0x20A00700),
    ("rtpf", "clock_object_initialized_vtable", 0x38700, 0x33DF8),
    ("rtpf", "clock_virtual_read_method", 0x33DF8 + 0x0C, 0xF201),
    ("rkof", "normal_forwarder_table_literal", 0xE9864, 0x24266C),
    ("rkof", "swipe_forwarder_table_literal", 0x16BDDC, 0x24266C),
]

STRINGS = [
    ("rtpf", 0x368C9, "_evaluateGestureSingleClick"),
    ("rtpf", 0x368E5, "_evaluateGestureDoubleClick"),
    ("rtpf", 0x36901, "_evaluateGestureTripleClick"),
]

RANGES = [
    ("rtpf", "Triple, double and single classifier completion paths", 0x28AD4, 0x28B32),
    ("rtpf", "Classifier store helper", 0x2EE18, 0x2EE24),
    ("rtpf", "Frame completion path aliases classifier byte", 0x28B80, 0x28B90),
    ("rtpf", "Gated edge/classifier output", 0x293C6, 0x29416),
    ("rtpf", "Mando adapter copies source words", 0x25E06, 0x25E48),
    ("rtpf", "Consumer saves frame words", 0x26694, 0x266BA),
    ("rtpf", "Consumer packs valid result and dispatches kind0", 0x266DC, 0x2672A),
    ("rtpf", "Serializer dispatch prelude", 0x26CA4, 0x26CCA),
    ("rtpf", "Report01 serializer", 0x26CD6, 0x26D00),
    ("rtpf", "Report header helper", 0x2F668, 0x2F678),
    ("rtpf", "Driver clock virtual call", 0x2F5CE, 0x2F5D4),
    ("rtpf", "Driver clock adapter", 0x27AA8, 0x27AAE),
    ("rtpf", "Clock virtual call", 0x2EF48, 0x2EF4E),
    ("rtpf", "Clock read entry", 0xF200, 0xF218),
    ("rtpf", "Driver initialization and owner link", 0x308EE, 0x3091E),
    ("rtpf", "Neo final vtable binding", 0x30954, 0x3095A),
    ("rkof", "Normal forwarding gate and mapping", 0xE9532, 0xE95A8),
    ("rkof", "Normal forwarding conversion and send", 0xE95BA, 0xE95E6),
    ("rkof", "Classified event bud adapter", 0x96260, 0x9626E),
    ("rkof", "AACP opcode19 serializer", 0x7AC24, 0x7ACA4),
    ("rkof", "Swipe forwarding conversion and send", 0x16BB40, 0x16BB6A),
]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--firmware-dir", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    images = {}
    identities = {}
    for name, (size, sha) in IMAGES.items():
        b = (a.firmware_dir / (name + ".bin")).read_bytes()
        assert len(b) == size, (name, "length")
        actual = hashlib.sha256(b).hexdigest()
        assert actual == sha, (name, "hash", actual)
        images[name] = b
        identities[name] = {"bytes": size, "sha256": actual}

    checked = []
    for name, label, off, expected in ANCHORS:
        actual = images[name][off:off + len(expected) // 2].hex()
        assert actual == expected, (label, hex(off), actual, expected)
        checked.append({"image": name, "name": label, "offset": hex(off), "hex": actual})
    pointers = []
    for name, label, off, expected in POINTERS:
        actual = struct.unpack_from("<I", images[name], off)[0]
        assert actual == expected, (label, hex(off), hex(actual), hex(expected))
        pointers.append({"image": name, "name": label, "offset": hex(off), "value": hex(actual)})
    for name, off, text in STRINGS:
        expected = text.encode() + b"\0"
        assert images[name][off:off + len(expected)] == expected

    # kind0 is the valid edge/classifier result branch in the TBB dispatch.
    report01_target = 0x26CCA + 2 * images["rtpf"][0x26CCA]
    assert report01_target == 0x26CD6
    conversion = list(images["rkof"][0x24266C:0x242672])
    assert conversion == [5, 6, 8, 7, 3, 4]
    # Pinned initialized-data mapping for the clock object's vtable pointer.
    assert 0x38000 + (0x20A00700 - 0x20A00000) == 0x38700

    report = {
        "pass": True,
        "images": identities,
        "instruction_anchor_count": len(checked),
        "instruction_anchors": checked,
        "pointer_checks": pointers,
        "report01_kind0_dispatch_target": hex(report01_target),
        "internal_codes_1_to_6_to_AACP19_table": conversion,
        "new_classifier_names": {
            "2": {"name": "Double click", "provenance": "named 9B47 RTPF completion path", "live_capture_in_this_pass": False},
            "4": {"name": "Triple click", "provenance": "named 9B47 RTPF completion path", "live_capture_in_this_pass": False},
        },
        "report01_layout_from_serializer": {
            "0": "report ID 01",
            "1": "previous counter byte; engine counter then increments",
            "2..9": "paired u32 result of driver clock read at dispatch",
            "10": "input result edge byte",
            "11": "input result classifier byte",
            "12..19": "paired u32 words copied unchanged from current Mando input frame",
            "length": 20,
        },
        "frame_word_copy_path": [
            "Mando source +5/+9 -> adapted frame +0/+4 at 0x25e16/0x25e1e",
            "frame +0/+4 -> Neo engine +0x30/+0x34 at 0x266a2..0x266b6",
            "engine +0x30/+0x34 -> result +3/+7 at 0x26704..0x26716",
            "result +3/+7 -> report +12/+16 at 0x26ce4..0x26cf4",
        ],
        "limits": [
            "No live device operations or new captures.",
            "No new proof of wear-state restoration or off-ear AACP delivery.",
            "Code names 2/4 are firmware-derived; earlier raw captures did not contain them.",
            "No physical unit, shared epoch, clock synchronization, clock continuity or latency interpretation is proved for the paired frame words.",
            "The RKOF table is a conditional forwarder conversion, not an unconditional host-delivery guarantee.",
        ],
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "verification.json").write_text(json.dumps(report, indent=2) + "\n")

    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    from capstone.arm_const import ARM_OP_MEM, ARM_REG_PC
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    proof = []
    for name, title, start, end in RANGES:
        b = images[name]
        proof.append(f"\n## {name.upper()}: {title} [{start:#x}, {end:#x})\n")
        insns = list(md.disasm(b[start:end], start))
        assert insns and insns[-1].address + insns[-1].size == end, (title, "range decode incomplete")
        for insn in insns:
            note = ""
            for op in insn.operands:
                if op.type == ARM_OP_MEM and op.mem.base == ARM_REG_PC:
                    ptr = ((insn.address + 4) & ~3) + op.mem.disp
                    if 0 <= ptr <= len(b) - 4:
                        value = struct.unpack_from("<I", b, ptr)[0]
                        note = f" ; literal[{ptr:#x}]={value:#x}"
                        if 0 <= value < len(b):
                            s = b[value:value + 96].split(b"\0", 1)[0]
                            if s and all(32 <= x < 127 for x in s):
                                note += " " + repr(s.decode("ascii"))
            proof.append(f"{insn.address:08x}  {insn.bytes.hex():12} {insn.mnemonic:10} {insn.op_str}{note}")
    proof.append("\n## Data: internal classifier conversion\nRKOF 0x24266c: " + bytes(conversion).hex(" "))
    proof.append("\n## Data: named classifier function strings")
    for name, off, text in STRINGS:
        proof.append(f"{name.upper()} {off:#x}: {text!r}")
    (a.out / "bounded-proof.txt").write_text("\n".join(proof) + "\n")
    print(json.dumps({"pass": True, "anchors": len(checked), "pointers": len(pointers), "ranges": len(RANGES), "out": str(a.out)}))


if __name__ == "__main__":
    main()
