#!/usr/bin/env python3
"""Verify bounded Neo/Mando off-ear-policy evidence in the supplied 9B47 RTPF.

No device I/O. Requires Capstone only to regenerate the bounded disassembly.
Offsets are RTPF file/code offsets. Do not apply these addresses to other builds.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

SHA = "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"

ANCHORS = [
    ("set_report_id_and_length", 0x27414, "16f8012bc03a3c2a00f2fa814c1e"),
    ("C0_exact_one_value_byte", 0x274A6, "012c40f01282"),
    ("C0_bool_normalization_and_store", 0x274B2, "002918bf01211971"),
    ("C0_store_then_logging_and_success_only", 0x274B8, "1971eef797ff9f4907f053fba5e1"),
    ("C0_get_value", 0x271C4, "017920462970"),
    ("common_get_reply_two_bytes", 0x27380, "0124601c88f80060c9f800000020"),
    ("callback_inhibit_gate", 0x25D12, "15490979012904d1"),
    ("callback_aprelay_event_byte", 0x25D24, "00688479082c06d3"),
    ("callback_maps_and_dispatches_event", 0x25D44, "0c48005d8df8100002a801f04ffe"),
    ("aprelay_type2_wrapper_filter", 0x25C76, "0168d1f80210022906d0"),
    ("aprelay_callback_registration", 0x2E35C, "7e489849a847"),
    ("D0_one_byte_and_vtable_call", 0x276D4, "012c"),
    ("Neo_initialized_gate", 0x26ABE, "90f82f00012840f07f80"),
    ("D0_range0to5", 0x26ACA, "052924d8"),
    ("D0_operation_mode_store", 0x26AD2, "90f8b82180f8b861"),
    ("Neo_mode3_to_Mando3", 0x26B24, "4ff0030a36e0"),
    ("Neo_mode4_to_Mando4", 0x26B92, "4ff0040a0025"),
    ("Neo_DE_state_range", 0x279F8, "027a072a1bd8"),
    ("Neo_DE_store_and_algorithm_call", 0x27A06, "83f8bb21026892689047"),
    ("algorithm_event_state_store", 0x294CC, "90f8d420097a062a80f8d410"),
    ("mapped_state2_activates_algorithm", 0x28286, "96f8d40002281ad101203075"),
    ("mapped_state_other_deactivates_algorithm", 0x282A4, "96f8d40002280bd000203075"),
    ("algorithm_active_processing_gate", 0x2865E, "99f81400012840f08c82"),
    ("classified_outputs_require_mapped_state2", 0x293C6, "99f8d400022823d1"),
    ("edge_output", 0x293D4, "039901204a700870"),
    ("classifier_output", 0x293F0, "039901208a700870"),
    ("Mando_E9_one_byte_range0to6", 0x24EC4, "012b40f0af8198f80040062c00f20782"),
    ("Mando_E9_stores_mode_and_applies", 0x24EEC, "50468af81740fff77bfc"),
    ("Mando_period_row_42_bytes", 0x247FA, "a06ae37d2a2113fb0101042bd1f80a20"),
    ("Mando_period_to_timer", 0x2482C, "04f50670c4f8bc219ab100230025eff7effa"),
    ("initialize_Mando_table_size", 0x2DC3A, "4ff49372"),
    ("initialize_Mando_table_copy", 0x2DC54, "20464a49d2f73efc"),
    ("clock_delay_convert_frequency_div_million", 0xF1B4, "8169a2fb010203fb0121024a20f0d1f9"),
]

RANGES = [
    ("Neo native request wrapper", 0x26068, 0x260A2),
    ("Neo SET dispatch", 0x27404, 0x2742C),
    ("C0 SET", 0x274A6, 0x274C6),
    ("C0 GET", 0x271C0, 0x271D6),
    ("D0 GET", 0x27222, 0x27232),
    ("DE GET", 0x27342, 0x27350),
    ("GET reply length", 0x2737E, 0x2738E),
    ("DE SET", 0x2752E, 0x2754A),
    ("D0 SET", 0x276D4, 0x276E4),
    ("C0 SET success return", 0x27812, 0x2781C),
    ("aprelay registration", 0x2E34C, 0x2E362),
    ("registration helper", 0x25C0C, 0x25C3E),
    ("aprelay event filtering", 0x25C4C, 0x25C8E),
    ("aprelay state callback", 0x25D0C, 0x25D68),
    ("Neo state event", 0x279F0, 0x27A44),
    ("Neo automatic operation selector", 0x26A94, 0x26AB4),
    ("Neo operation mode setter, dispatch", 0x26AB4, 0x26AFA),
    ("Neo operation mode setter, cases", 0x26B00, 0x26BCE),
    ("Mando mode adapter", 0x26C28, 0x26C9C),
    ("Mando native E9 writer", 0x27B10, 0x27B3E),
    ("Mando E9 setter", 0x24EC4, 0x24EF8),
    ("Mando E9 getter", 0x25494, 0x2549E),
    ("Mando interval application", 0x247EC, 0x2486E),
    ("Mando table initialization", 0x2DC3A, 0x2DC6E),
    ("Neo and driver vtable initialization", 0x308EE, 0x3091E),
    ("Neo vtable final binding", 0x30954, 0x3095A),
    ("Neo algorithm binding", 0x26134, 0x26140),
    ("Neo algorithm owner binding", 0x265D4, 0x265E0),
    ("Neo algorithm mapped-state setter", 0x294CC, 0x294E8),
    ("Neo algorithm activation transition", 0x28264, 0x282C4),
    ("Neo algorithm active processing gate", 0x28658, 0x28676),
    ("Neo edge and classifier output gate", 0x293C6, 0x2942A),
    ("Neo consumes valid algorithm output", 0x266DC, 0x2672A),
    ("Neo report01 serialization", 0x26CD6, 0x26D00),
    ("Periodic timer schedules delay", 0x13E1C, 0x13E62),
    ("Clock delay conversion", 0xF1A8, 0xF1C6),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rtpf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    b = args.rtpf.read_bytes()
    assert len(b) == 238176
    assert hashlib.sha256(b).hexdigest() == SHA
    u32 = lambda p: struct.unpack_from("<I", b, p)[0]
    results = []
    for label, off, expected in ANCHORS:
        actual = b[off:off + len(expected) // 2].hex()
        assert actual == expected, (label, hex(off), actual, expected)
        results.append({"name": label, "offset": hex(off), "hex": actual})
    routes = {}
    for name, table, first, rid, expected in [
        ("C0_SET", 0x2742C, 0xC0, 0xC0, 0x274A6),
        ("D0_SET", 0x2742C, 0xC0, 0xD0, 0x276D4),
        ("DE_SET", 0x2742C, 0xC0, 0xDE, 0x2752E),
        ("DF_SET", 0x2742C, 0xC0, 0xDF, 0x27784),
        ("C0_GET", 0x27146, 0xC0, 0xC0, 0x271C0),
        ("D0_GET", 0x27146, 0xC0, 0xD0, 0x27222),
        ("DE_GET", 0x27146, 0xC0, 0xDE, 0x27342),
        ("DF_GET", 0x27146, 0xC0, 0xDF, 0x27334),
        ("Mando_E9_SET", 0x24D38, 0xD0, 0xE9, 0x24EC4),
        ("Mando_E9_GET", 0x2538E, 0xD0, 0xE9, 0x25494),
    ]:
        target = table + 2 * struct.unpack_from("<H", b, table + (rid - first) * 2)[0]
        assert target == expected, name
        routes[name] = {"table": hex(table), "report": hex(rid), "target": hex(target)}
    pointer_checks = {
        "aprelay_name": (0x2E558, 0x3673F),
        "aprelay_callback": (0x2E5C0, 0x25D0D),
        "Neo_selector": (0x3382C + 0x1C, 0x26A95),
        "Neo_set_operation_mode": (0x3382C + 0x20, 0x26AB5),
        "Neo_set_Mando_mode": (0x3382C + 0x28, 0x26C29),
        "Neo_driver_Mando_E9_writer": (0x338C4 + 0x0C, 0x27B11),
        "Neo_algorithm_state_handler": (0x33A50 + 0x08, 0x294CD),
        "Neo_algorithm_process_frame": (0x33A50 + 0x04, 0x28255),
        "Mando_table_source": (0x2DD80, 0x320E8),
        "clock_vtable": (0x38700, 0x33DF8),
        "clock_delay_conversion": (0x33DF8 + 0x1C, 0xF1A9),
        "clock_frequency": (0x38700 + 0x18, 1000000),
        "delay_conversion_divisor": (0xF1C8, 1000000),
    }
    for name, (off, expected) in pointer_checks.items():
        assert u32(off) == expected, name
    assert b[0x3673F:0x36747] == b"aprelay\0"
    assert b[0x36779:0x3678E] == b"_setNeoOperationMode\0"
    assert b[0x36952:0x36962] == b"_sendAlgsOutput\0"[:16]
    assert list(b[0x33C90:0x33C98]) == [2, 3, 4, 3, 3, 2, 2, 2]
    assert list(b[0x337B4:0x337BB]) == [1, 4, 3, 2, 5, 7, 6]
    periods = [struct.unpack_from("<Q", b, 0x320E8 + i * 42 + 10)[0] for i in range(7)]
    assert periods == [0, 8333, 2000000, 1000000, 16666, 16666, 16666]
    neo_to_mando = {0: 0, 2: 2, 3: 3, 4: 4, 5: 1}
    summary = {
        "firmware_sha256": SHA, "firmware_bytes": len(b), "pass": True,
        "instruction_anchors": results, "feature_routes": routes,
        "pointer_checks": {k: {"offset": hex(o), "value": hex(v)} for k, (o, v) in pointer_checks.items()},
        "aprelay_input_to_Neo_mapped_state_0_to_6": [1, 4, 3, 2, 5, 7, 6],
        "aprelay_value7_caveat": "The first check accepts 7 but its indexed byte is adjacent 0xd0, which the downstream state handler rejects; no state name is assigned.",
        "Neo_mapped_state_to_operation_mode_0_to_7": list(b[0x33C90:0x33C98]),
        "Neo_operation_to_Mando_mode": neo_to_mando,
        "Neo_operation1": "Arms a separate transition timer; do not identify it as a steady sample rate.",
        "Mando_initialized_periods_us_0_to_6": periods,
        "boundaries": [
            "Static pinned-image proof, not a physical off-ear gesture test.",
            "Table values are initialized defaults and runtime controls can modify configuration.",
            "Neo DE2 is the active classifier state; D0 alone changes operation mode and is insufficient to select it.",
            "C0 gates aprelay event updates; clearing it has no immediate state resynchronization in this SET handler.",
            "An old DE or D0 snapshot is not the current physical wear state after an off-ear session.",
            "Later classified routing through RKOF and Android must be separately validated.",
        ],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "verification.json").write_text(json.dumps(summary, indent=2) + "\n")
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_MCLASS
    dis = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_MCLASS)
    lines = ["Pinned RTPF " + SHA, "All addresses below are file/code offsets; literal data excluded from code ranges."]
    for title, begin, end in RANGES:
        part = b[begin:end]
        lines += ["", f"{title}: [0x{begin:x},0x{end:x}), SHA256 {hashlib.sha256(part).hexdigest()}"]
        instructions = list(dis.disasm(part, begin))
        assert instructions and instructions[-1].address + instructions[-1].size == end, title
        for ins in instructions:
            lines.append(f"{ins.address:08x} {ins.bytes.hex():10} {ins.mnemonic:10} {ins.op_str}")
    lines += ["", "Tables", "Neo DE->D0 " + b[0x33C90:0x33C98].hex(),
              "aprelay input0..6->DE " + b[0x337B4:0x337BB].hex()]
    for i, period in enumerate(periods):
        off = 0x320E8 + i * 42
        lines.append(f"Mando row{i} @0x{off:x}: {b[off:off+42].hex()} period_us={period}")
    (args.out / "bounded-proof.txt").write_text("\n".join(lines) + "\n")
    print(json.dumps({"pass": True, "anchors": len(results), "routes": len(routes), "output": str(args.out)}))


if __name__ == "__main__":
    main()
