#!/usr/bin/env python3
"""Bounded replay of the actual 9B47 custom-message OBC callback and token setter.

External clock, peer availability, logging, NVRAM and policy-refresh effects
are explicitly hooked. Requires Unicorn; does not interact with a device.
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

SHA = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
TOKEN = 0x20116908 + 0x30
GUARD = 0x20114088 + 0x5F
RETURN = 0x1FFF0000
STACK = 0x20308000
MESSAGE = 0x201E0000
BODY = 0x201E0100
RAW_PREF = 0x20061B04 + 0x1C
EFFECTIVE_PREF = 0x20118B08 + 0x32
ALGORITHM = 0x20120000
WINDOW = 0x2010EBE8


class Replay:
    def __init__(self, firmware, feature=True, now=1796463691000):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.mem_map(0, (len(firmware) + 0xFFF) & ~0xFFF)
        self.uc.mem_write(0, firmware)
        self.uc.mem_map(0x20000000, 0x200000)
        self.uc.mem_map(0x20300000, 0x10000)
        self.uc.mem_map(RETURN, 0x1000)
        self.uc.hook_add(UC_HOOK_CODE, self.hook)
        self.feature = feature
        self.now = now
        self.writes = []
        self.policy_refreshes = 0
        self.freed = []
        self.body_seen = []
        # An enabled ordinary charge-limit preference and a stored DEOC window.
        # These are sentinels, not hooks: actual OBC code must leave them intact.
        self.uc.mem_write(RAW_PREF, b"\x01")
        self.uc.mem_write(EFFECTIVE_PREF, b"\x01")
        self.uc.mem_write(0x201147DC + 0x4C, struct.pack("<I", ALGORITHM))
        self.uc.mem_write(ALGORITHM + 0x2E, b"\x01")
        self.uc.mem_write(0x201147DC + 0x50, struct.pack("<I", WINDOW))
        self.uc.mem_write(WINDOW + 4, struct.pack("<I", WINDOW + 0xA))
        self.uc.mem_write(WINDOW + 8, b"\x01\x01" + b"\xa1\xb2\xc3" +
                          struct.pack("<QH", 1796463691, 24) + bytes(117))
        self.sentinels_before = self.sentinels()
        self.call(0x97760, 0xB3975, 0x20000, 0)
        assert self.uc.mem_read(0x20114088 + 0x4B, 1) == b"\x01"
        assert self.uc.mem_read(0x20060DF0, 12) == struct.pack("<III", 0xB3975, 0x20000, 0)

    def ret(self, value=None, high=None):
        if value is not None:
            self.uc.reg_write(UC_ARM_REG_R0, value & 0xFFFFFFFF)
        if high is not None:
            self.uc.reg_write(UC_ARM_REG_R1, high & 0xFFFFFFFF)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def hook(self, uc, a, size, data):
        if a == RETURN:
            uc.emu_stop()
        elif a in (0xDF82C, 0xDF86C, 0x1CD86A, 0x1D34B2):
            self.ret()  # logs only
        elif a == 0xDD330:
            self.ret(int(self.feature))  # external feature/role eligibility
        elif a == 0xDD3A0:
            self.ret(0)  # no secondary peer route in fixture
        elif a == 0xB36F4:
            self.ret(self.now, self.now >> 32)  # controlled OBC clock in milliseconds
        elif a == 0x27C54:
            key_ptr, length, value_ptr = (uc.reg_read(r) for r in REGS[:3])
            raw_key = bytes(uc.mem_read(key_ptr, 40)).split(b"\0", 1)[0].decode("ascii")
            self.writes.append({"key": raw_key, "length": length,
                                "value_hex": bytes(uc.mem_read(value_ptr, length)).hex()})
            self.ret(0)
        elif a == 0xB1B88:
            self.policy_refreshes += 1
            self.ret()
        elif a == 0xB3648:
            self.ret()  # diagnostic histogram persistence, not token/policy
        elif a == 0x1A1334:
            self.freed.append(uc.reg_read(UC_ARM_REG_R0))
            self.ret()
        elif a == 0xB3974:
            ptr = uc.reg_read(UC_ARM_REG_R3)
            length = uc.reg_read(UC_ARM_REG_R2)
            self.body_seen.append(bytes(uc.mem_read(ptr, length)).hex())
        elif a in (0x1C9C2C, 0x1C9C3E, 0x1CC820):
            raise AssertionError(f"Unexpected firmware abort at {a:#x}")

    def call(self, address, *args):
        self.uc.reg_write(UC_ARM_REG_SP, STACK)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        for reg, value in zip(REGS, list(args) + [0] * (4 - len(args))):
            self.uc.reg_write(reg, value)
        self.uc.emu_start(address | 1, RETURN, count=100000)
        assert self.uc.reg_read(UC_ARM_REG_PC) == RETURN
        return self.uc.reg_read(UC_ARM_REG_R0)

    def set_token(self, duration, remaining, deadline):
        self.uc.mem_write(TOKEN, struct.pack("<QQQ", duration, remaining, deadline))

    def sentinels(self):
        return {"raw_0x3b_preference": bytes(self.uc.mem_read(RAW_PREF, 1)).hex(),
                "effective_preference": bytes(self.uc.mem_read(EFFECTIVE_PREF, 1)).hex(),
                "learned_deoc_flag": bytes(self.uc.mem_read(ALGORITHM + 0x2E, 1)).hex(),
                "stored_deoc_payload": bytes(self.uc.mem_read(WINDOW + 8, 132)).hex()}

    def state(self):
        a, b, c = struct.unpack("<QQQ", self.uc.mem_read(TOKEN, 24))
        return {"duration_ms": a, "remaining_ms": b, "deadline_ms": c,
                "guard": bytes(self.uc.mem_read(GUARD, 1))[0],
                "persistent_writes": [dict(w) for w in self.writes],
                "policy_refreshes": self.policy_refreshes,
                "body_seen": list(self.body_seen),
                "preference_and_window_sentinels_unchanged": self.sentinels() == self.sentinels_before}

    def message(self, prefix, value, descriptor=0x20000):
        payload = bytes([prefix]) + struct.pack("<Q", value)
        self.uc.mem_write(BODY, payload)
        self.uc.mem_write(MESSAGE, bytes.fromhex("a1b2c3d4e5f6") + b"\0\0" +
                          struct.pack("<IH2xI", descriptor, len(payload), BODY))
        self.call(0xE46FC, MESSAGE)
        assert self.freed[-1] == BODY
        assert self.sentinels() == self.sentinels_before
        return self.state()


def run(firmware):
    results = []

    r = Replay(firmware)
    r.set_token(7200000, 3600000, r.now + 3600000)
    s = r.message(1, 0)
    assert (s["duration_ms"], s["remaining_ms"], s["deadline_ms"], s["guard"]) == (0, 0, 0, 1), s
    assert s["persistent_writes"] == [{"key": "obctknv", "length": 24, "value_hex": "00" * 24}], s
    assert s["policy_refreshes"] == 0
    results.append({"case": "prefix1_zero_clears_active_token", **s, "pass": True})
    s = r.message(1, 0)
    assert s["guard"] == 1 and s["deadline_ms"] == 0
    results.append({"case": "repeat_zero_keeps_guard", **s, "pass": True})
    s = r.message(1, 7200000)
    assert s["duration_ms"] == 7200000 and s["remaining_ms"] == 7200000
    assert s["deadline_ms"] == r.now + 7200000 and s["guard"] == 0
    assert s["policy_refreshes"] == 1
    results.append({"case": "new_prediction_rearms_and_clears_guard", **s, "pass": True})

    r = Replay(firmware)
    s = r.message(1, 0)
    assert s["deadline_ms"] == 0 and s["guard"] == 0
    results.append({"case": "zero_without_prior_token", **s, "pass": True})

    for prefix in (0, 2, 255):
        r = Replay(firmware)
        r.set_token(7200000, 3600000, r.now + 3600000)
        before = r.state()
        s = r.message(prefix, 0)
        assert s["duration_ms"] == before["duration_ms"] and s["deadline_ms"] == before["deadline_ms"]
        assert not s["persistent_writes"] and not s["policy_refreshes"]
        results.append({"case": f"unsupported_prefix_{prefix}_ignored", **s, "pass": True})

    for duration in (1, 3600000, 86400000, 86400001, 0xFFFFFFFFFFFFFFFF):
        r = Replay(firmware)
        s = r.message(1, duration)
        expected = min(duration, 86400000)
        assert s["duration_ms"] == expected and s["remaining_ms"] == expected, s
        assert s["deadline_ms"] == r.now + expected and s["guard"] == 0, s
        assert s["policy_refreshes"] == 1, s
        results.append({"case": f"prediction_duration_{duration}", **s, "pass": True})

    r = Replay(firmware, feature=False)
    r.set_token(7200000, 3600000, r.now + 3600000)
    s = r.message(1, 0)
    assert s["duration_ms"] == 7200000 and s["deadline_ms"] == r.now + 3600000
    assert not s["persistent_writes"]
    results.append({"case": "external_role_gate_false_no_token_update", **s, "pass": True})

    r = Replay(firmware)
    s = r.message(1, 0, descriptor=0x40000)
    assert not s["body_seen"] and not s["persistent_writes"]
    results.append({"case": "other_descriptor_not_dispatched", **s, "pass": True})

    r = Replay(firmware, now=0)
    r.set_token(7200000, 3600000, 3600000)
    s = r.message(1, 0)
    assert s["duration_ms"] == 0 and s["deadline_ms"] == 0 and s["guard"] == 1
    assert s["policy_refreshes"] == 0
    results.append({"case": "zero_clears_token_even_without_clock", **s, "pass": True})

    r = Replay(firmware, now=0)
    s = r.message(1, 3600000)
    assert s["duration_ms"] == 0 and s["remaining_ms"] == 0 and s["deadline_ms"] == 0
    assert s["policy_refreshes"] == 0 and s["guard"] == 0
    assert s["persistent_writes"] == [{"key": "obctknv", "length": 24, "value_hex": "00" * 24}]
    results.append({"case": "nonzero_prediction_without_clock_clears_token", **s, "pass": True})
    return results


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    firmware = a.rkof.read_bytes()
    assert hashlib.sha256(firmware).hexdigest() == SHA
    results = run(firmware)
    report = {"source_sha256": SHA, "passed": len(results),
              "scope": "Actual 9B47 Thumb instructions with controlled external boundaries; no physical charging test.",
              "executed": ["0x97760", "0x1ce900", "0xe46fc", "0xb3974", "0xb39b0", "0xb39e0", "0xb374c", "0xb3864", "0xb3890"],
              "hooks": {
                  "0xdf82c,0xdf86c,0x1cd86a,0x1d34b2": "logging no-op",
                  "0xdd330": "external role/feature eligibility controlled true/false",
                  "0xdd3a0": "secondary peer route unavailable",
                  "0xb36f4": "controlled OBC millisecond clock",
                  "0x27c54": "record NVRAM write and report success",
                  "0xb1b88": "record request to refresh charging policy",
                  "0xb3648": "no-op diagnostic histogram persistence",
                  "0x1a1334": "record freeing the owned body",
              }, "cases": results}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"passed": len(results), "output": str(a.out)}))


if __name__ == "__main__":
    main()
