#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded replay of 9B47 LRS trigger submission, completion and cancellation.

Runs original Thumb instructions with the installed LRS/tracker vtables. Register
access, IRQ enable/disable, clock acquisition, locks, workloop signalling and
the optional completion hook receive explicit controlled replies. It does not
model the trigger engine, execute DMA or validate hardware timing/races.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import unicorn
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import *

SHA = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
SIZE = 2546848
LRS = 0x20011008
TRACKER = 0x20076f00
PORT = 0x20180000
IRQ_INFO = 0x20180100
BUS = 0x20180200
SIGNAL = 0x20180300
OUT = 0x20181000
SP = 0x202fe000
STOP = 0x2f0000
FAKE_CLOCK = 0x2f0100
FAKE_SIGNAL = 0x2f0120
FAKE_OPTIONAL = 0x2f0140
ERROR = 0xe00002d6


class Replay:
    def __init__(self, firmware):
        self.u = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.u.ctl_set_cpu_model(UC_CPU_ARM_CORTEX_A15)
        self.u.mem_map(0, 0x300000)
        self.u.mem_write(0, firmware)
        self.u.mem_map(0x20000000, 0x300000)
        self.w32(LRS, 0x241ea0)
        self.w32(TRACKER, 0x23f3a8)
        self.w32(TRACKER + 0x218, LRS)
        self.w32(TRACKER + 0x40, SIGNAL)
        self.w32(SIGNAL, SIGNAL + 0x40)
        self.w32(SIGNAL + 0x40 + 0x14, FAKE_SIGNAL | 1)
        self.w32(LRS + 0x30, PORT)
        self.w32(LRS + 0x34, IRQ_INFO)
        self.w32(LRS + 0x38, 1)
        self.w32(LRS + 0x90, BUS)
        self.w64(LRS + 0x40, 3000)
        self.w64(LRS + 0x48, 0x9c4000000)
        self.w8(LRS + 0x11, 1)
        self.w8(LRS + 0x3d, 1)
        self.w8(PORT + 0x1c, 1)
        self.w32(0x20001d48, 0x20180400)
        self.w32(0x20180400 + 0x18, FAKE_CLOCK | 1)
        self.w32(BUS + 0x40, BUS + 0x80)
        self.w32(BUS + 0x80 + 0x58, FAKE_OPTIONAL | 1)
        self.clock_now = 100000
        self.converted_irq_time = 110123
        self.registers = {0x18: 777, 0x1c: 888, 0x24: 0, 0x20: 88}
        self.read_failure = None
        self.write_failure = None
        self.irq_enable_status = 0
        self.irq_disable_status = 0
        self.optional_status = 0
        self.next_step_status = None
        self.state_change_during_unlock = False
        self.calls = []
        self.visited = set()
        self.steps = 0
        self.log_skips = []
        self.u.hook_add(UC_HOOK_CODE, self.hook)
        self.set_record()

    def w8(self, at, value):
        self.u.mem_write(at, bytes([value]))

    def w32(self, at, value):
        self.u.mem_write(at, struct.pack("<I", value))

    def w64(self, at, value):
        self.u.mem_write(at, struct.pack("<Q", value))

    def r32(self, at):
        return struct.unpack("<I", self.u.mem_read(at, 4))[0]

    def r8(self, at):
        return self.u.mem_read(at, 1)[0]

    def set_record(self):
        self.u.mem_write(OUT, bytes(0x40))
        self.w64(OUT, 110000)
        self.w8(OUT + 8, 0x61)
        self.w8(OUT + 9, 0x61)
        self.w8(OUT + 0xa, 1)
        self.w8(OUT + 0x20, 1)
        self.w32(OUT + 0x24, 0x00123456)
        self.w32(OUT + 0x28, 0x12345678)
        self.w32(OUT + 0x2c, 0)
        self.w32(OUT + 0x30, 0x14141f)
        self.w32(OUT + 0x34, TRACKER)
        self.w32(OUT + 0x3c, 0x9abcdef0)  # opaque trailing bytes prove the full 0x40-byte copy

    def ret(self, value=0):
        self.u.reg_write(UC_ARM_REG_R0, value)
        self.u.reg_write(UC_ARM_REG_PC, self.u.reg_read(UC_ARM_REG_LR))

    def hook(self, u, at, size, data):
        self.steps += 1
        self.visited.add(at)
        if at == STOP:
            u.emu_stop()
            return
        r0, r1, r2, r3 = [u.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        sp = u.reg_read(UC_ARM_REG_SP)
        if at in (0x1ccd72, 0x16834c, 0x15b428, 0x15b478):
            self.ret(0)
        elif at == 0x12643c:
            self.w32(r0 + 4, 0xe00002c5)
            self.ret(0)
        elif at == 0x168398:
            self.calls.append({"operation": "guard_lock_mode", "enabled": r1})
            if not r1 and self.state_change_during_unlock:
                self.w8(LRS + 0x2c, 0)
            self.ret(0)
        elif at in (0x1bd1a4, 0x1bd1cc):
            self.ret(0)
        elif at == 0x163400:
            self.w64(r2, self.converted_irq_time)
            self.w64(r2 + 8, self.clock_now)
            self.w64(r2 + 16, 0)
            self.calls.append({"operation": "clock_sample", "source": r1, "now": self.clock_now})
            self.ret(0)
        elif at == FAKE_CLOCK:
            u.reg_write(UC_ARM_REG_R1, self.converted_irq_time >> 32)
            self.ret(self.converted_irq_time & 0xffffffff)
        elif at == 0x1cd786:
            status = ERROR if r2 == self.read_failure else 0
            value = self.registers.get(r2, 0)
            if not status:
                self.w32(r1, value)
            self.calls.append({"operation": "register_read", "offset": hex(r2), "value": value, "status": hex(status)})
            self.ret(status)
        elif at in (0x166148, 0x1cadcc, 0x1cf3b8):
            kind = {0x166148: "register_write", 0x1cadcc: "register_write", 0x1cf3b8: "register_masked_write"}[at]
            value = r1 if at == 0x1cadcc else self.r32(sp + (4 if at == 0x1cf3b8 else 0))
            status = ERROR if (kind, r2, value) == self.write_failure else 0
            self.calls.append({"operation": kind, "offset": hex(r2), "value": value, "status": hex(status)})
            if not status:
                self.registers[r2] = value
            self.ret(status)
        elif at == 0x1644b8:
            status = self.irq_enable_status if r1 else self.irq_disable_status
            self.calls.append({"operation": "irq_enable", "enabled": r1, "status": hex(status)})
            if not status:
                self.w8(PORT + 0x1c, r1)
            self.ret(status)
        elif at == FAKE_OPTIONAL:
            self.calls.append({"operation": "optional_hook", "status": hex(self.optional_status)})
            self.ret(self.optional_status)
        elif at == 0x14141e:
            self.calls.append({"operation": "completion_callback", "context": hex(r0), "payload": bytes(u.mem_read(r1, 24)).hex()})
        elif at == FAKE_SIGNAL:
            self.calls.append({"operation": "signal_workloop", "object": hex(r0)})
            self.ret(0)
        elif at == 0x141810 and self.next_step_status is not None:
            self.calls.append({"operation": "next_tracker_step", "remaining": r1,
                               "scheduled_time": struct.unpack("<Q", u.mem_read(r2, 8))[0],
                               "status": hex(self.next_step_status)})
            self.ret(self.next_step_status)
        elif at == 0x132d10:
            # The original error-report routine executes with its global
            # callback pointer left null in controlled RAM.
            self.calls.append({"operation": "error_report", "error": hex(r2),
                               "controlled_callback": "null"})
        elif at in (0x161f08, 0x162034):
            raise AssertionError("Scheduler path unexpectedly entered a direct PLL mutation")
        else:
            # Only unconditional diagnostic formatting is bypassed. State and
            # return branches are executed as original instructions.
            skip = {0x164a82: 0x164a9a, 0x164c2e: 0x164c4a,
                    0x164d16: 0x164cd6, 0x162974: 0x162900,
                    0x141388: 0x1413a8}
            if at in skip:
                self.log_skips.append({"from": hex(at), "resume": hex(skip[at])})
                u.reg_write(UC_ARM_REG_PC, skip[at] | 1)
            elif at == 0x2456c:
                raise AssertionError(f"Unexpected assertion path {at:#x}")

    def run(self, entry, object_address=LRS):
        self.calls = []
        self.visited = set()
        self.steps = 0
        self.log_skips = []
        self.u.reg_write(UC_ARM_REG_SP, SP)
        self.u.reg_write(UC_ARM_REG_R0, object_address)
        self.u.reg_write(UC_ARM_REG_R1, OUT)
        self.u.reg_write(UC_ARM_REG_LR, STOP | 1)
        self.u.emu_start(entry | 1, STOP + 2, count=100000)
        assert self.u.reg_read(UC_ARM_REG_PC) == STOP, hex(self.u.reg_read(UC_ARM_REG_PC))
        return {"entry": hex(entry), "return": hex(self.u.reg_read(UC_ARM_REG_R0)),
                "lrs_state": self.r8(LRS + 0x2c), "irq_enabled": self.r8(PORT + 0x1c),
                "tracker_request_words": [self.r32(TRACKER + i) for i in range(0x60, 0x70, 4)],
                "tracker_completion_payload": bytes(self.u.mem_read(TRACKER + 0x48, 24)).hex(),
                "stored_trigger": bytes(self.u.mem_read(LRS + 0x50, 0x40)).hex(),
                "calls": self.calls, "instruction_count": self.steps,
                "logging_regions_bypassed": self.log_skips}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--rkof", type=Path, required=True)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    fw = args.rkof.read_bytes()
    assert len(fw) == SIZE and hashlib.sha256(fw).hexdigest() == SHA
    rows = []

    def add(name, replay, entry, obj=LRS):
        row = replay.run(entry, obj)
        row["case"] = name
        rows.append(row)
        return row

    def count(row, operation):
        return sum(c["operation"] == operation for c in row["calls"])

    # Full public submission runs the concrete register preparation/arm routine.
    r = Replay(fw)
    ok = add("submission_success_stores_record_and_enters_state_2", r, 0x163040)
    assert ok["return"] == "0x0" and ok["lrs_state"] == 2
    assert ok["stored_trigger"] == bytes(r.u.mem_read(OUT, 0x40)).hex()
    assert count(ok, "completion_callback") == 0
    assert any(c["operation"] == "register_write" and c["offset"] == "0x28" and c["value"] == 0x12345678 for c in ok["calls"])
    assert any(c["operation"] == "register_write" and c["offset"] == "0x2c" and c["value"] == 0x123456 for c in ok["calls"])

    for name, failure in [("address_register_failure", ("register_write", 0x28, 0x12345678)),
                          ("value_register_failure", ("register_write", 0x2c, 0x123456)),
                          ("arm_register_failure", ("register_masked_write", 0, 0x1a))]:
        r = Replay(fw)
        r.write_failure = failure
        row = add(name, r, 0x163040)
        assert row["return"] == hex(ERROR) and row["lrs_state"] == 0
        assert not count(row, "irq_enable") and not count(row, "completion_callback")
        assert row["stored_trigger"] == "00" * 0x40

    r = Replay(fw)
    r.irq_enable_status = ERROR
    row = add("irq_enable_failure_after_hardware_arm_has_no_local_rollback", r, 0x163040)
    assert row["return"] == hex(ERROR) and row["lrs_state"] == 0
    assert r.registers[0] == 0x1a and row["stored_trigger"] == "00" * 0x40
    assert row["calls"][-1]["operation"] == "irq_enable"

    r = Replay(fw)
    r.w8(LRS + 0x2c, 2)
    row = add("busy_submission_rejected_before_hardware", r, 0x163040)
    assert row["return"] == "0xe00002e2" and row["lrs_state"] == 2
    assert not row["calls"]

    # Install a previously submitted record for interrupt delivery.
    def completing():
        r = Replay(fw)
        r.u.mem_write(LRS + 0x50, bytes(r.u.mem_read(OUT, 0x40)))
        r.w8(LRS + 0x2c, 2)
        return r

    r = completing()
    row = add("interrupt_success_enters_state_3_and_signals_tracker", r, 0x164a14)
    assert row["lrs_state"] == 3 and row["irq_enabled"] == 0
    assert count(row, "completion_callback") == count(row, "signal_workloop") == 1
    callback = next(c for c in row["calls"] if c["operation"] == "completion_callback")
    assert row["tracker_completion_payload"] == callback["payload"]

    for name, setter in [
        ("interrupt_capture_read_failure_keeps_state_2_no_callback", lambda r: setattr(r, "read_failure", 0x18)),
        ("interrupt_irq_disable_failure_keeps_state_2_no_callback", lambda r: setattr(r, "irq_disable_status", ERROR)),
        ("interrupt_clear_failure_keeps_state_2_no_callback", lambda r: setattr(r, "write_failure", ("register_write", 4, 4))),
    ]:
        r = completing()
        setter(r)
        row = add(name, r, 0x164a14)
        assert row["lrs_state"] == 2 and not count(row, "completion_callback")
        assert not count(row, "signal_workloop")

    r = completing()
    r.w32(LRS + 0x98, BUS + 0x40)
    r.optional_status = ERROR
    row = add("optional_completion_hook_failure_still_delivers_callback", r, 0x164a14)
    assert row["lrs_state"] == 3 and count(row, "completion_callback") == 1

    r = completing()
    r.state_change_during_unlock = True
    row = add("state_recheck_suppresses_callback_after_controlled_state_change", r, 0x164a14)
    assert row["lrs_state"] == 0 and not count(row, "completion_callback")

    r = completing()
    r.w8(LRS + 0x2c, 0)
    row = add("inactive_interrupt_does_no_register_work", r, 0x164a14)
    assert not row["calls"] and row["lrs_state"] == 0

    # Original tracker cancel calls the concrete active predicate and clearer.
    for name, state, failure in [
        ("cancel_active_success", 2, None),
        ("cancel_active_irq_failure", 2, "irq"),
        ("cancel_active_clear_failure", 2, "clear"),
        ("cancel_already_completed_skips_hardware", 3, None),
        ("cancel_inactive_skips_hardware", 0, None),
    ]:
        r = completing()
        r.w8(LRS + 0x2c, state)
        for i, v in zip(range(0x60, 0x70, 4), [110000, 0, 275, 125]):
            r.w32(TRACKER + i, v)
        if failure == "irq":
            r.irq_disable_status = ERROR
        if failure == "clear":
            r.write_failure = ("register_write", 4, 4)
        row = add(name, r, 0x141048, TRACKER)
        assert row["tracker_request_words"] == [0, 0, 0, 0]
        assert row["return"] == (hex(ERROR) if failure else "0x0")
        assert row["lrs_state"] == (2 if failure else 0 if state == 2 else state)
        assert not count(row, "completion_callback")
        if state != 2:
            assert not row["calls"]

    # Workloop continuation advances the configured interval and subtracts the
    # last cap-limited step. The downstream tracker step receives a controlled
    # status; its arithmetic was covered by the earlier tracker evidence.
    for name, old_time, status in [
        ("next_step_uses_remaining_request", 110000, 0),
        ("next_step_wraps_native_clock", 0x1388000000 - 5000, 0),
        ("next_step_error_reports_then_returns_zero_with_null_reporter", 110000, ERROR),
    ]:
        r = Replay(fw)
        r.next_step_status = status
        r.w32(TRACKER + 0xb0, 10)
        r.w64(TRACKER + 0x60, old_time)
        r.w32(TRACKER + 0x68, 275)
        r.w32(TRACKER + 0x6c, 125)
        row = add(name, r, 0x141446, TRACKER)
        step = next(c for c in row["calls"] if c["operation"] == "next_tracker_step")
        assert step["remaining"] == 150
        assert step["scheduled_time"] == (old_time + 10000) % 0x1388000000
        assert row["return"] == "0x0"
        assert count(row, "error_report") == (1 if status else 0)

    result = {"source_sha256": SHA, "source_size": SIZE,
              "unicorn_version": unicorn.__version__, "all_passed": True,
              "scope": "Original Thumb control flow and installed vtables; controlled register/IRQ/clock/lock/event replies. No DMA execution or hardware validation.",
              "cases": rows}
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(text)
    else:
        print(text, end="")


if __name__ == "__main__":
    main()
