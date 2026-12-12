#!/usr/bin/env python3
"""Bounded original-Thumb replay of the installed 9B47 tracker lifecycle.

No device connection and no patched instructions. See FINDINGS.md for substituted
OS/reader/PLL boundaries and the limits of these synthetic object fixtures.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path

from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_HOOK_CODE
from unicorn.arm_const import *

SHA = "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"
OBJ, CALC, STATE = 0x20076F00, 0x200771B0, 0x20077008
SCHED, PLL, OUT = 0x20080000, 0x20080400, 0x20080800
STACK, END = 0x202FE000, 0x2F0000
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
METHODS = {"start": 0x1301B4, "stop": 0x1301DC, "pause": 0x130274,
           "cancel_stop": 0x1302F8, "cancel_pause": 0x130324,
           "resume": 0x130350, "complete": 0x13098C}
WATCH = {0x1414F0: "perform_start", 0x141588: "perform_stop",
         0x141614: "perform_pause", 0x131F80: "perform_resume",
         0x12CE04: "pi_initialize", 0x12CED4: "pi_stop",
         0x12CEDE: "pi_pause_noop", 0x12CEE2: "pi_resume_noop",
         0x141048: "cancel_update", 0x131148: "resume_preoperation",
         0x131228: "start_preoperation", 0x132D10: "error_reporter_with_null_callback"}


def four(s):
    return int.from_bytes(s.encode("ascii"), "big")


def name(i):
    return i.to_bytes(4, "big").decode("ascii")


class Replay:
    def __init__(self, blob, state="runn", pll_result=0, cancel_result=0):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
        self.uc.mem_map(0, 0x300000)
        self.uc.mem_write(0, blob)
        self.uc.mem_map(0x20000000, 0x300000)
        self.uc.reg_write(UC_ARM_REG_C1_C0_2, 0xF << 20)
        self.uc.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        self.events = []
        self.steps = 0
        self.clock = 0
        self.pll_result, self.cancel_result = pll_result, cancel_result
        self.uc.hook_add(UC_HOOK_CODE, self.hook)
        self.w32(OBJ, 0x23F3A8)
        self.w32(OBJ + 0x1C, STATE)
        self.w32(OBJ + 0x7C, CALC)
        self.w32(OBJ + 0x218, SCHED)
        self.w32(OBJ + 0x21C, PLL)
        self.w32(OBJ + 0xC, OBJ + 0xC0)
        self.w32(OBJ + 0x10, OBJ + 0xA8)
        self.w32(CALC, 0x23EA68)
        self.w32(CALC + 0x10, OBJ)
        self.w32(CALC + 0x118, 1050000)
        self.uc.mem_write(CALC + 0x11C, struct.pack("<H", 1000))
        self.w32(CALC + 0x120, 3333)
        self.w32(CALC + 0x124, 19)
        self.w32(CALC + 0x128, 0x12345678)
        self.w32(CALC + 0x12C, 0x11223344)
        self.uc.mem_write(CALC + 6, struct.pack("<H", 5))
        self.uc.mem_write(CALC + 0x168, struct.pack("<f", 125.25))
        self.uc.mem_write(CALC + 0x170, struct.pack("<f", -17.5))
        self.w32(STATE, 0x240E44)
        self.w32(STATE + 4, four("unin"))
        self.w32(STATE + 8, four(state))
        self.uc.mem_write(STATE + 0x14, b"\x00\x0a")
        self.w32(STATE + 0x18, STATE + 0x20)
        self.uc.mem_write(SCHED + 0x2C, b"\x02")
        for off in (0x60, 0x64, 0x68, 0x6C):
            self.w32(OBJ + off, 0xCAFE0000 + off)

    def w32(self, addr, value):
        self.uc.mem_write(addr, struct.pack("<I", value))

    def r32(self, addr):
        return struct.unpack("<I", self.uc.mem_read(addr, 4))[0]

    def ret(self, value=0):
        self.uc.reg_write(UC_ARM_REG_R0, value)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def jump(self, address):
        self.uc.reg_write(UC_ARM_REG_PC, address | 1)

    def hook(self, uc, pc, size, _):
        self.steps += 1
        if pc == END:
            uc.emu_stop()
            return
        if pc in WATCH:
            self.events.append(WATCH[pc])
        if pc == 0x12643C:  # lock acquisition: successful empty token
            self.w32(uc.reg_read(UC_ARM_REG_R0), 0)
            self.w32(uc.reg_read(UC_ARM_REG_R0) + 4, 0xE00002C5)
            self.ret()
        elif pc == 0x126428:  # deterministic history timestamp only
            self.clock += 1
            uc.reg_write(UC_ARM_REG_R0, self.clock)
            uc.reg_write(UC_ARM_REG_R1, 0)
            self.jump(uc.reg_read(UC_ARM_REG_LR))
        elif pc == 0x162034:  # PLL ordinary adjustment (actual adapter executed)
            self.events.append({"pll_adjust_s0_bits": uc.reg_read(UC_ARM_REG_S0),
                                "pll_object": hex(uc.reg_read(UC_ARM_REG_R0)),
                                "return": hex(self.pll_result)})
            self.ret(self.pll_result)
        elif pc in (0x14101C, 0x141032):  # external reader reference operations
            self.events.append("reader_start" if pc == 0x14101C else "reader_stop")
            self.ret()
        elif pc == 0x162850:  # scheduler cancellation, sibling proof owns internals
            self.events.append({"scheduler_cancel_return": hex(self.cancel_result)})
            self.ret(self.cancel_result)
        elif pc == 0x12CE10:  # init logging, preserve nonlogging register setup
            uc.reg_write(UC_ARM_REG_R4, uc.reg_read(UC_ARM_REG_R0))
            uc.reg_write(UC_ARM_REG_R8, 0x20034398)
            self.jump(0x12CE2A)
        elif pc == 0x12CE70:  # init logging after all coefficient/state writes
            self.jump(0x12CEAA)
        elif pc == 0x1415B6:  # ordinary PLL error logging only
            self.events.append("stop_pll_error_log")
            self.jump(0x1415C8)
        elif pc == 0x141644:  # ordinary PLL error logging only
            self.events.append("pause_pll_error_log")
            self.jump(0x141658)
        elif pc == 0x130EB2:  # logging after actual error reporter (null callback)
            self.events.append("preoperation_error_log")
            self.jump(0x130E10)

    def run(self, address, args=()):
        for reg, value in zip(REGS, list(args) + [0] * (4 - len(args))):
            self.uc.reg_write(reg, value)
        self.uc.reg_write(UC_ARM_REG_SP, STACK)
        self.uc.reg_write(UC_ARM_REG_LR, END | 1)
        self.uc.emu_start(address | 1, END, count=200000)
        assert self.uc.reg_read(UC_ARM_REG_PC) == END, hex(self.uc.reg_read(UC_ARM_REG_PC))
        return self.uc.reg_read(UC_ARM_REG_R0)

    def snapshot(self):
        return {"state": name(self.r32(STATE + 8)),
                "pi_integral": struct.unpack("<f", self.uc.mem_read(CALC + 0x168, 4))[0],
                "pi_counter": self.r32(CALC + 0x124),
                "preserved_128_12c_bits": [hex(self.r32(CALC + x)) for x in (0x128, 0x12C)],
                "pi_history_index": struct.unpack("<H", self.uc.mem_read(CALC + 6, 2))[0],
                "pi_owner": hex(self.r32(CALC + 0x10)),
                "pi_field_170": hex(self.r32(CALC + 0x170)),
                "pi_scaled_residual": struct.unpack("<f", self.uc.mem_read(CALC + 0x170, 4))[0],
                "pending_update_words": [hex(self.r32(OBJ + x)) for x in (0x60, 0x64, 0x68, 0x6C)]}

    def invoke(self, method):
        self.events = []
        before = self.snapshot()
        ret = self.run(METHODS[method], (OBJ, 0, 0, OUT))
        return {"method": method, "return": hex(ret), "before": before,
                "after": self.snapshot(), "events": list(self.events),
                "immediate_completion_byte": self.uc.mem_read(OUT, 1)[0]}


def transition_table(blob):
    table = []
    for i in range(10):
        address = 0x23EC50 + i * 0x90
        state, count = struct.unpack_from("<II", blob, address)
        edges = [struct.unpack_from("<II", blob, address + 8 + n * 8) for n in range(count)]
        table.append({"address": hex(address), "state": name(state),
                      "transitions": {name(op): name(nxt) for op, nxt in edges}})
    return table


def suite(blob):
    result = {"source_sha256": SHA, "state_table": transition_table(blob), "cases": []}
    # Execute original table lookup for every edge and one forbidden command per state.
    lookup = Replay(blob)
    verified = 0
    for record in result["state_table"]:
        for command, expected in record["transitions"].items():
            lookup.uc.mem_write(STACK, struct.pack("<I", OUT + 4))
            ret = lookup.run(0x13134C, (STATE, four(command), four(record["state"]), OUT))
            assert ret == 1 and lookup.r32(OUT) == four(expected)
            assert lookup.r32(OUT + 4) == 0
            verified += 1
        lookup.uc.mem_write(STACK, struct.pack("<I", OUT + 4))
        assert lookup.run(0x13134C, (STATE, four("xxxx"), four(record["state"]), OUT)) == 0
    result["lookup_replay"] = {"accepted_edges": verified, "rejected_commands": 10}

    fixtures = [
        ("ready_start", "redy", ["start"], "runn", 0, 0),
        ("ordinary_pause_resume", "runn", ["pause", "resume"], "runn", 0, 0),
        ("pending_pause_resume", "updt", ["pause", "resume"], "updt", 0, 0),
        ("pending_pause_complete", "updt", ["pause", "complete"], "paus", 0, 0),
        ("pending_stop_start", "updt", ["stop", "start"], "updt", 0, 0),
        ("pending_stop_complete", "updt", ["stop", "complete"], "idle", 0, 0),
        ("ordinary_stop", "runn", ["stop"], "idle", 0, 0),
        ("cancel_stop", "updt", ["cancel_stop"], "idle", 0, 0),
        ("cancel_pause", "updt", ["cancel_pause"], "paus", 0, 0),
        ("pause_pll_failure", "runn", ["pause"], "paus", 0xE00002BC, 0),
        ("stop_pll_failure", "runn", ["stop"], "idle", 0xE00002BC, 0),
        ("cancel_stop_failure", "updt", ["cancel_stop"], "updt", 0, 0xE00002BC),
    ]
    for label, state, methods, expected, pll_ret, cancel_ret in fixtures:
        machine = Replay(blob, state, pll_ret, cancel_ret)
        calls = [machine.invoke(method) for method in methods]
        assert machine.snapshot()["state"] == expected, label
        assert machine.snapshot()["pi_integral"] == (0 if label == "ready_start" else 125.25), label
        assert calls[-1]["return"] == ("0xe00002bc" if cancel_ret else "0x0"), label
        flat = [e for call in calls for e in call["events"]]
        assert ("pi_initialize" in flat) == (label == "ready_start"), label
        if label in ("pending_pause_resume", "pending_stop_start"):
            assert not any(isinstance(e, dict) and "pll_adjust_s0_bits" in e for e in flat), label
        if label == "cancel_stop_failure":
            assert "perform_stop" not in flat and machine.snapshot()["pending_update_words"] == ["0x0"] * 4
        if label in ("ordinary_stop", "pending_stop_complete", "cancel_stop", "stop_pll_failure"):
            assert machine.snapshot()["pi_field_170"] == "0x0", label
        assert machine.snapshot()["pi_owner"] == hex(OBJ)
        assert machine.snapshot()["preserved_128_12c_bits"] == ["0x12345678", "0x11223344"]
        assert machine.snapshot()["pi_history_index"] == 5
        result["cases"].append({"case": label, "calls": calls, "instructions": machine.steps})
    return result


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rkof", required=True)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    blob = Path(args.rkof).read_bytes()
    assert hashlib.sha256(blob).hexdigest() == SHA, "wrong RKOF image"
    result = suite(blob)
    rendered = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")
    print(f"PASS: {result['lookup_replay']['accepted_edges']} real lookup edges; {len(result['cases'])} lifecycle fixtures")


if __name__ == "__main__":
    main()
