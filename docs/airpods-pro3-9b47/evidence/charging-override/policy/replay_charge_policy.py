#!/usr/bin/env python3
"""Bounded offline replay of AirPods Pro 3 9B47 charging-policy Thumb code.

No device or network access. Requires Unicorn 2.1.4. The case-target decision,
DEOC record consumer, OBC remaining-time provider, record insertion/deletion,
and peer import execute from the pinned firmware. External clocks, hardware
status and listed I/O side effects are controlled. See FINDINGS.md for limits.
"""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_CPU_ARM_CORTEX_A15, UC_ARM_REG_C1_C0_2, UC_ARM_REG_FPEXC,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
)

SHA256 = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
SIZE = 2546848
NOW = 1_796_825_600
CONTROLLED_CLOCK_MS = 1_000_000_000
SP = 0x202FE000
ROOT = 0x201147DC
OBJECT = 0x20118B08
ALG = 0x20120000
WIN = 0x2010EBE8
TOKEN = 0x20116908
NORMAL_PREFERENCE = 0x20061B20
FLAGS = 0x20114088
OUT = 0x20200000
PEER = 0x20200100
IMPORT = 0x20200200
STOP = 0x2F0000

# These entries only suppress external I/O or irrelevant string formatting.
# No DEOC, OBC or case-target decision function appears in this list.
STUBS = {
    0xDF82C: "diagnostic logger",
    0xDF86C: "diagnostic logger",
    0xB21D8: "learned algorithm diagnostic dump",
    0xB1918: "case-state diagnostic dump",
    0xB18F0: "publish computed case state",
    0xB18B8: "case timer side effect",
    0xB3648: "persist metrics",
    0xB3890: "persist OBC token state",
    0x1D16A0: "hardware timer cancellation",
    0xB2744: "persist normal DEOC preference and metrics",
    0x2F0100: "fake persistence vtable entry for deocOff collection",
    0x29008: "format peer key for diagnostics",
    0x20D84: "format insertion index for diagnostics",
    0x27468: "append diagnostic string",
    0xD8E00: "schedule normal-preference timer",
    0x2F0200: "fake hardware vtable session callback",
    0x1D27F8: "publish runtime session latch to hardware",
}
PROVIDERS = {
    0xD8BA8: "controlled current seconds",
    0xB36F4: "controlled OBC clock (64-bit milliseconds)",
    0x1CCC58: "hardware status query, controlled zero",
    0x1CC88E: "hardware status query, controlled zero",
    0x1D3800: "ordinary-preference peer-send eligibility, controlled false",
    0xD9098: "ordinary-preference timer pending query, controlled false",
    0xD8EE8: "controlled elapsed-time clock for session metrics",
    0x8D040: "environmental metrics input, controlled 300",
}


def record(key=b"abc", start=NOW - 60, hours=8):
    assert len(key) == 3
    return key + struct.pack("<QH", start, hours)


class Replay:
    def __init__(self, firmware, records=(), obc_ms=0, now=NOW):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        # A15 is an ISA execution profile with UDIV support, not a CPU identity
        # claim about the target hardware.
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.u.reg_write(UC_ARM_REG_C1_C0_2, 0xF00000)
        self.u.reg_write(UC_ARM_REG_FPEXC, 0x40000000)
        self.now = now
        self.calls = Counter()
        self.persistence = []
        self.steps = 0
        self.u.hook_add(UC_HOOK_CODE, self.hook)
        self.w32(ROOT + 0x44, OBJECT)
        self.w32(ROOT + 0x4C, ALG)
        self.w32(ROOT + 0x50, WIN)
        self.w32(ROOT + 0x58, 0x20120500)
        self.w32(OBJECT, 0x20120100)
        self.w32(0x20120100, 0x20120400)
        self.w32(0x2012041C, 0x2F0201)
        self.w8(OBJECT + 0x32, 1)
        self.w8(OBJECT + 0x2A, 0)
        self.w8(NORMAL_PREFERENCE, 1)
        self.w8(ALG + 0x2E, 1)
        self.w32(WIN + 4, WIN + 10)
        self.w8(WIN + 8, 1)
        self.w8(WIN + 9, len(records))
        for i, raw in enumerate(records):
            self.u.mem_write(WIN + 10 + i * 13, raw)
        self.w32(WIN + 0x8C, 0x20120200)
        self.w32(0x20120200, 0x20120300)
        self.w32(0x20120308, 0x2F0101)
        self.w8(FLAGS + 0x5E, 1)  # Suppress first-sample metrics accumulation.
        if obc_ms:
            self.w64(TOKEN + 0x30, obc_ms)
            self.w64(TOKEN + 0x38, obc_ms)
            self.w64(TOKEN + 0x40, CONTROLLED_CLOCK_MS + obc_ms)

    def w8(self, address, value):
        self.u.mem_write(address, bytes([value]))

    def w32(self, address, value):
        self.u.mem_write(address, struct.pack("<I", value))

    def w64(self, address, value):
        self.u.mem_write(address, struct.pack("<Q", value))

    def byte(self, address):
        return self.u.mem_read(address, 1)[0]

    def hook(self, u, address, size, data):
        self.steps += 1
        if address in STUBS:
            self.calls[hex(address)] += 1
            if address == 0x2F0100:
                self.persistence.append({
                    "kind": "deocOff",
                    "bytes": bytes(u.mem_read(u.reg_read(UC_ARM_REG_R1),
                                              u.reg_read(UC_ARM_REG_R2))).hex(),
                })
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))
        elif address in PROVIDERS:
            self.calls[hex(address)] += 1
            value = (self.now if address == 0xD8BA8 else
                     CONTROLLED_CLOCK_MS if address in (0xB36F4, 0xD8EE8) else
                     300 if address == 0x8D040 else 0)
            u.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)
            if address == 0xB36F4:
                u.reg_write(UC_ARM_REG_R1, value >> 32)
            u.reg_write(UC_ARM_REG_PC, u.reg_read(UC_ARM_REG_LR))

    def call(self, entry, *args, stack_arg=None):
        u = self.u
        u.reg_write(UC_ARM_REG_SP, SP)
        u.reg_write(UC_ARM_REG_LR, STOP | 1)
        for reg, value in zip((UC_ARM_REG_R0, UC_ARM_REG_R1,
                               UC_ARM_REG_R2, UC_ARM_REG_R3), args):
            u.reg_write(reg, value)
        if stack_arg is not None:
            self.w32(SP, stack_arg)
        try:
            u.emu_start(entry | 1, STOP, count=100000)
        except Exception as exc:
            raise RuntimeError(f"Replay failed at {u.reg_read(UC_ARM_REG_PC):#x}") from exc
        assert u.reg_read(UC_ARM_REG_PC) == STOP, "instruction bound exhausted"

    def snapshot(self):
        rows = []
        for i in range(self.byte(WIN + 9)):
            raw = bytes(self.u.mem_read(WIN + 10 + i * 13, 13))
            start, hours = struct.unpack("<QH", raw[3:])
            rows.append({"key_hex": raw[:3].hex(), "start": start, "hours": hours})
        return {
            "normal_control_0x3b": self.byte(NORMAL_PREFERENCE),
            "effective_enable_preference": self.byte(OBJECT + 0x32),
            "learned_deoc": self.byte(ALG + 0x2E),
            "record_count": len(rows),
            "records": rows,
            "obc_fields": list(struct.unpack("<QQQ", self.u.mem_read(TOKEN + 0x30, 24))),
        }

    def target(self):
        # The two raw case inputs are both zero. Their human meanings have not
        # been established, and this fixture is not a full hardware-state model.
        self.call(0xB1B94, OUT, 0, 0)
        duration, target = struct.unpack("<IB", self.u.mem_read(OUT, 5))
        result = self.snapshot()
        result.update({
            "returned_target_byte": target,
            "returned_duration_ms": duration,
            "effective_deoc": self.byte(OBJECT + 0x2E),
            "scheduled_deoc": self.byte(OBJECT + 0x2F),
            "obc_present": self.byte(OBJECT + 0x2D),
        })
        assert result["normal_control_0x3b"] == 1
        assert result["effective_enable_preference"] == 1
        return result

    def replace_record(self, key, start, hours):
        self.u.mem_write(PEER, b"xyz" + key)
        self.call(0xB32D4, WIN, PEER, start & 0xFFFFFFFF, start >> 32,
                  stack_arg=hours)

    def detail(self):
        return {"instructions": self.steps, "controlled_calls": dict(self.calls),
                "record_persistence_calls": self.persistence}


def run_cases(firmware):
    rows = []
    for window in (False, True):
        for obc_ms in (0, 10_800_000):
            r = Replay(firmware, [record()] if window else [], obc_ms)
            result = r.target()
            expected_target = 100 if window and not obc_ms else 80
            expected_duration = obc_ms if window else 0
            assert result["returned_target_byte"] == expected_target
            assert result["returned_duration_ms"] == expected_duration
            assert result["effective_deoc"] == (0 if window else 1)
            rows.append({"case": f"window_{window}_obc_{obc_ms}",
                         "input": {"active_window": window, "obc_ms": obc_ms},
                         "result": result, "replay": r.detail()})

    start = NOW - 60
    end = start + 8 * 3600
    for name, now, expected_target, count in (
        ("one_second_before_start", start - 1, 100, 1),
        ("one_hour_before_start", start - 3600, 80, 1),
        ("end_inclusive", end, 100, 1),
        ("expired_one_second", end + 1, 80, 0),
    ):
        r = Replay(firmware, [record()], now=now)
        result = r.target()
        assert result["returned_target_byte"] == expected_target
        assert result["record_count"] == count
        rows.append({"case": name, "input": {"now": now, "start": start, "end": end},
                     "result": result, "replay": r.detail()})

    r = Replay(firmware, [record()], 10_800_000)
    before = r.target()
    r.call(0xB3864)  # Actual zeroing of all six words; protocol RX covered separately.
    after = r.target()
    assert before["returned_target_byte"] == 80
    assert after["returned_target_byte"] == 100
    assert after["obc_fields"] == [0, 0, 0]
    rows.append({"case": "actual_obc_clear_then_case_requery", "before": before,
                 "result": after, "replay": r.detail()})

    r = Replay(firmware, [record()])
    before = r.snapshot()
    r.call(0xB2C0C, 1)  # Normal setter, including actual timer scheduling branch.
    r.call(0xB269C)     # Execute its delayed callback explicitly.
    result = r.target()
    assert result["records"] == before["records"]
    assert result["returned_target_byte"] == 100
    rows.append({"case": "repeat_0x3b_enabled_does_not_cancel", "before": before,
                 "result": result, "replay": r.detail()})

    for action, name in ((1, "CHARGED"), (2, "UNDOCK"), (3, "TIMEOUT")):
        r = Replay(firmware, [record()])
        before = r.snapshot()
        r.call(0xB1B78, action)  # Actual wrapper -> actual 0xb1a18 session action.
        after_action = r.snapshot()
        assert after_action["records"] == before["records"]
        assert r.byte(OBJECT + 0x16) == 1
        result = r.target()
        assert result["returned_target_byte"] == 100
        rows.append({"case": f"session_action_{name}_retains_window", "before": before,
                     "after_actual_action": after_action, "result": result,
                     "replay": r.detail()})

    for name, initial, key, expected_target, expected_count in (
        ("expired_same_key_replacement", [record()], b"abc", 80, 0),
        ("expired_same_key_with_other_active_host", [record(), record(b"def", NOW - 120)],
         b"abc", 100, 1),
        ("expired_different_key_keeps_original", [record()], b"def", 100, 1),
    ):
        r = Replay(firmware, initial)
        before = r.snapshot()
        r.replace_record(key, NOW - 7200, 1)
        after_store = r.snapshot()
        result = r.target()
        assert result["returned_target_byte"] == expected_target
        assert result["record_count"] == expected_count
        rows.append({"case": name, "classification": "constructed cancellation experiment",
                     "before": before, "after_actual_store": after_store,
                     "result": result, "replay": r.detail()})

    for version, length, expected_count in ((1, 132, 1), (2, 132, 0), (1, 131, 0)):
        r = Replay(firmware)
        payload = bytes([version, 1]) + record() + bytes(117)
        assert len(payload) == 132
        r.u.mem_write(IMPORT, payload)
        r.call(0xB27AC, IMPORT, length)
        imported = r.snapshot()
        assert imported["record_count"] == expected_count
        result = r.target()
        assert result["returned_target_byte"] == (100 if expected_count else 80)
        rows.append({"case": f"peer_0x7b_version_{version}_length_{length}",
                     "after_import": imported, "result": result, "replay": r.detail()})
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rkof", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="output directory")
    args = parser.parse_args()
    firmware = args.rkof.read_bytes()
    assert len(firmware) == SIZE, "unexpected firmware size"
    assert hashlib.sha256(firmware).hexdigest() == SHA256, "unexpected firmware SHA-256"
    rows = run_cases(firmware)
    report = {
        "source": {"image": "AirPods Pro 3 9B47 rkof.bin", "sha256": SHA256, "size": SIZE},
        "unicorn_version": unicorn.__version__,
        "scope": "Bounded actual Thumb function replay; no device or physical charging validation",
        "raw_case_inputs": {"current": 0, "previous": 0, "third_argument": 0},
        "memory_fixture": "RAM starts zero, then explicitly seeded local policy, records and OBC token fields; no host connection is synthesized",
        "external_stubs": {hex(k): v for k, v in STUBS.items()},
        "controlled_providers": {hex(k): v for k, v in PROVIDERS.items()},
        "verified_case_count": len(rows),
        "cases": rows,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    output = args.out / "case-policy-replay.json"
    output.write_text(json.dumps(report, indent=2) + "\n")
    print(f"PASS: {len(rows)} bounded cases; {output.name}")


if __name__ == "__main__":
    main()
