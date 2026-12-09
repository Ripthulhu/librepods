#!/usr/bin/env python3
"""Bounded replay of pinned 9B47 clock and DEOC validation instructions.

Requires unicorn. The firmware runs unmodified. Hardware timer, logging,
notification, persistence boundary, and scheduler are explicit hooks; this
does not simulate a complete AirPods system or physical charging.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC,
)

EXPECTED_SHA256 = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
CLOCK = 0x20114AC8
CLOCK64 = 0x201152F8
POLICY = 0x201147DC
GUARD = 0x20114088 + 0x5A
RETURN = 0x1FFF0000
STACK = 0x20308000
INPUT = 0x201E0000
TEXT = INPUT + 0x100
PEER = INPUT + 0x200
WINDOW = INPUT + 0x220


class Replay:
    def __init__(self, firmware):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.mem_map(0, (len(firmware) + 0xFFF) & ~0xFFF)
        self.uc.mem_write(0, firmware)
        self.uc.mem_map(0x20000000, 0x200000)
        self.uc.mem_map(0x20300000, 0x10000)
        self.uc.mem_map(RETURN, 0x1000)
        self.micros = 123456789
        self.persisted = []
        self.timers = []
        self.stopped = False
        self.uc.hook_add(UC_HOOK_CODE, self.hook)
        self.write32(POLICY + 0x50, 0x201D0000)
        self.write32(POLICY + 0x58, 0x201D0100)
        self.uc.mem_write(PEER, bytes.fromhex("a1b2c3d4e5f6"))

    def read32(self, at):
        return struct.unpack("<I", self.uc.mem_read(at, 4))[0]

    def read64(self, at):
        return struct.unpack("<Q", self.uc.mem_read(at, 8))[0]

    def write32(self, at, value):
        self.uc.mem_write(at, struct.pack("<I", value & 0xFFFFFFFF))

    def ret(self, value=None, high=None):
        if value is not None:
            self.uc.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)
        if high is not None:
            self.uc.reg_write(UC_ARM_REG_R1, high & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def hook(self, uc, address, size, data):
        if address == RETURN:
            self.stopped = True
            uc.emu_stop()
        elif address == 0x1BD2C0:  # hardware monotonic timer (microseconds)
            self.ret(self.micros, self.micros >> 32)
        elif address in (0xDF82C, 0xDF86C, 0x1D384E):  # logging
            self.ret()
        elif address in (0x1CCB8E, 0x1CC84A):  # calendar text used only by logging
            self.ret()
        elif address == 0xC5D2C:  # clock-updated notification
            self.ret()
        elif address == 0xB32D4:  # window store boundary, before persistence
            sp = uc.reg_read(UC_ARM_REG_SP)
            peer = uc.reg_read(UC_ARM_REG_R1)
            lo, hi = uc.reg_read(UC_ARM_REG_R2), uc.reg_read(UC_ARM_REG_R3)
            self.persisted.append({
                "peer": bytes(uc.mem_read(peer, 6)).hex(),
                "start": lo | hi << 32,
                "hours": self.read32(sp),
            })
            self.ret()
        elif address == 0x1D3800:  # secondary peer route unavailable in fixture
            self.ret(0)
        elif address == 0xD9098:  # scheduler has no existing timer
            self.ret(0)
        elif address == 0xD8E00:  # schedule timer without executing callback
            self.timers.append({"id": uc.reg_read(UC_ARM_REG_R0),
                                "delay": uc.reg_read(UC_ARM_REG_R1)})
            self.ret(0)
        elif address in (0x1C9C2C, 0x1C9C3E, 0x1CC820):
            raise AssertionError(f"Unexpected firmware abort at {address:#x}")

    def call(self, address, *args):
        self.stopped = False
        self.uc.reg_write(UC_ARM_REG_SP, STACK)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        for reg, value in zip(REGS, list(args) + [0] * (4 - len(args))):
            self.uc.reg_write(reg, value)
        self.uc.emu_start(address | 1, RETURN, count=100000)
        assert self.stopped or self.uc.reg_read(UC_ARM_REG_PC) == RETURN, (
            f"Did not return: pc={self.uc.reg_read(UC_ARM_REG_PC):#x}")
        return self.uc.reg_read(UC_ARM_REG_R0), self.uc.reg_read(UC_ARM_REG_R1)

    def apply_clock(self, seconds, micros, calendar):
        raw = calendar.encode("ascii")
        self.uc.mem_write(TEXT, raw + b"\0")
        self.uc.mem_write(INPUT, struct.pack("<IIH2xI", seconds, micros, len(raw), TEXT))
        self.call(0x97C18, INPUT)

    def window(self, a, b, length=16):
        self.uc.mem_write(WINDOW, struct.pack("<QQ", a, b))
        self.call(0xB2D24, PEER, WINDOW, length)
        return {"persisted": self.persisted,
                "guard": bytes(self.uc.mem_read(GUARD, 1))[0],
                "timers": self.timers}


def run(firmware):
    results = []
    seconds, usecs = 1796463691, 461338  # pinned captured timestamp
    for calendar, offset in [
        ("2026-12-05T10:41:31+01:00", 3600),
        ("2026-12-05T09:41:31+00:00", 0),
        ("2026-12-05T04:11:31-05:30", -19800),
    ]:
        r = Replay(firmware)
        r.apply_clock(seconds, usecs, calendar)
        assert r.read64(CLOCK64 + 0x10) == seconds * 1000000 + usecs
        assert r.read64(CLOCK64 + 0x20) == r.micros
        assert r.read32(CLOCK + 0x3C) == 1
        assert r.read32(CLOCK + 0x38) == offset & 0xFFFFFFFF
        actual = r.call(0xD8BA8)[0]
        assert actual == seconds
        local = r.call(0xD8C1C)[0]
        assert local == (seconds + offset) & 0xFFFFFFFF
        r.micros += 1250000
        progressed = r.call(0xD8BA8)[0]
        assert progressed == seconds + 1
        results.append({"case": "clock_timezone", "calendar": calendar,
                        "utc_seconds": actual, "local_seconds": local,
                        "after_1250000us": progressed, "pass": True})

    r = Replay(firmware)
    assert r.call(0xD8BA8)[0] == 0
    r.apply_clock(0, 0, "1970-01-01T00:00:00+00:00")
    assert r.read32(CLOCK + 0x3C) == 0
    results.append({"case": "unset_and_zero_clock", "utc_seconds": 0, "pass": True})

    r = Replay(firmware)
    r.apply_clock(seconds, usecs, "2026-12-05T09:41:31+00:00")
    r.write32(CLOCK + 0x20, 12345)
    r.uc.mem_write(0x20114108 + 0x58, b"\x01")
    assert r.call(0xD8BA8)[0] == 12345
    results.append({"case": "explicit_clock_override_flag", "utc_seconds": 12345, "pass": True})

    cases = [
        ("one_hour", seconds, seconds + 3600, 16, True, 1, 1),
        ("two_hours", seconds, seconds + 7200, 16, True, 2, 1),
        ("fractional_hour_truncated", seconds, seconds + 7199, 16, True, 1, 1),
        ("less_than_hour", seconds, seconds + 3599, 16, False, None, 0),
        ("equal_start_end", seconds, seconds, 16, False, None, 0),
        ("end_before_start", seconds, seconds - 3600, 16, False, None, 1),
        ("start_proximity_last_accepted", seconds + 4298399, seconds + 4301999, 16, True, 1, 1),
        ("start_proximity_first_rejected", seconds + 4298400, seconds + 4302000, 16, False, None, 1),
        ("past_proximity_last_accepted", seconds - 4298399, seconds - 4294799, 16, True, 1, 1),
        ("past_proximity_first_rejected", seconds - 4298400, seconds - 4294800, 16, False, None, 1),
        ("duration_wrap_to_zero", seconds, seconds + 65536 * 3600, 16, False, None, 0),
        ("duration_wrap_to_one", seconds, seconds + 65537 * 3600, 16, True, 1, 1),
        ("bad_length", seconds, seconds + 3600, 15, False, None, 0),
    ]
    for name, a, b, length, accepted, hours, guard in cases:
        r = Replay(firmware)
        r.apply_clock(seconds, 0, "2026-12-05T09:41:31+00:00")
        result = r.window(a, b, length)
        assert bool(result["persisted"]) == accepted, (name, result)
        assert result["guard"] == guard, (name, result)
        if accepted:
            assert result["persisted"][0]["start"] == a, (name, result)
            assert result["persisted"][0]["hours"] == hours, (name, result)
            assert result["timers"] == [{"id": 0x90, "delay": 200}], (name, result)
        else:
            assert not result["timers"], (name, result)
        results.append({"case": name, "start": a, "end": b,
                        "inner_length": length, **result, "pass": True})

    r = Replay(firmware)
    result = r.window(seconds, seconds + 3600)
    assert not result["persisted"] and result["guard"] == 1 and not result["timers"]
    results.append({"case": "unix_window_without_clock_sync", **result, "pass": True})
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    firmware = args.rkof.read_bytes()
    digest = hashlib.sha256(firmware).hexdigest()
    assert digest == EXPECTED_SHA256, f"Wrong firmware: {digest}"
    results = run(firmware)
    report = {
        "source_sha256": digest,
        "scope": "Unmodified bounded firmware instructions; external services are hooks. No device or charging-current validation.",
        "executed": ["0x97c18", "0xd8a04", "0xd8b5c", "0xd8ba8", "0xd8c1c", "0xb2d24", "0x1ccb9a", "0x1a508"],
        "hooks": {
            "0x1bd2c0": "controlled monotonic microsecond timer",
            "0xdf82c,0xdf86c,0x1d384e": "no-op logging",
            "0x1ccb8e,0x1cc84a": "no-op calendar formatting for logging",
            "0xc5d2c": "no-op clock-update notification",
            "0xb32d4": "record requested persistence parameters; no persistence implementation",
            "0x1d3800": "secondary peer route unavailable",
            "0xd9098": "timer not yet scheduled",
            "0xd8e00": "record requested timer; no timer execution",
        },
        "passed": len(results), "cases": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": len(results), "output": str(args.out)}))


if __name__ == "__main__":
    main()
