#!/usr/bin/env python3
"""Original interface/API/formatter/LRS property routing with graph lookup stub.

Extends replay_lifecycle; only the source path (stored request type 0) is replayed.
The graph name lookup and companion reader are synthetic success boundaries.
"""
import argparse
import hashlib
import json
from pathlib import Path
from unicorn.arm_const import *
from replay_lifecycle import Replay, SHA, OBJ, OUT, REGS

GLOBAL, SEQ, OWNER = 0x20118154, 0x20076388, 0x20081E50
GRAPH, GRAPH_VT = 0x20081000, 0x20081080
READER, READER_VT, READER_STATE = 0x20080840, 0x20080900, 0x20080A00
GRAPH_SEND, READER_PAUSE, READER_RESUME, READER_STOP = 0x2E0100, 0x2E0200, 0x2E0204, 0x2E0208


class RouteReplay(Replay):
    def __init__(self, blob, state="runn", **kwargs):
        super().__init__(blob, state, **kwargs)
        self.payloads = []
        self.w32(SEQ, 0x23C198)
        self.w32(SEQ + 0x174, GRAPH)
        self.w32(GRAPH, GRAPH_VT)
        self.w32(GRAPH_VT + 0x34, GRAPH_SEND | 1)
        self.w32(OWNER, 0x23E1FC)
        self.w32(OWNER + 0x258, 1)
        self.w32(OWNER + 0x230, READER)
        self.w32(OWNER + 0x23C, OBJ)
        self.w32(OWNER + 0x270, 0x20081200)
        self.w32(GLOBAL + 0x18, 0)
        self.w32(GLOBAL + 0x1C, 1)
        self.w32(READER, READER_VT)
        self.w32(READER + 0x1C, READER_STATE)
        self.w32(READER_VT + 0x1C, READER_PAUSE | 1)
        self.w32(READER_VT + 0x20, READER_STOP | 1)
        self.w32(READER_VT + 0x28, READER_RESUME | 1)

    def hook(self, uc, pc, size, data):
        super().hook(uc, pc, size, data)
        if pc == GRAPH_SEND:
            component, prop, payload = [uc.reg_read(r) for r in REGS[1:]]
            length = self.r32(uc.reg_read(UC_ARM_REG_SP))
            assert component == 0x6C72734D
            assert (prop, length) in ((0x201, 16), (0x202, 16), (0x203, 8))
            raw = bytes(uc.mem_read(payload, length))
            self.payloads.append({"component": "lrsM", "property": hex(prop),
                                  "length": length, "bytes": raw.hex(),
                                  "path": int.from_bytes(raw[-4:], "little")})
            for reg, value in zip(REGS, (OWNER, prop, payload, length)):
                uc.reg_write(reg, value)
            self.jump(0x12C200)
        elif pc in (READER_PAUSE, READER_RESUME, READER_STOP):
            self.events.append({READER_PAUSE: "companion_reader_pause",
                                READER_RESUME: "companion_reader_resume",
                                READER_STOP: "companion_reader_cancel_stop"}[pc])
            if pc == READER_PAUSE:
                uc.mem_write(uc.reg_read(UC_ARM_REG_R3), b"\x01")
            self.ret()
        elif pc in (0x10AE26, 0x10AEA6):
            # Interface entry logging also loads the singleton register.
            uc.reg_write(UC_ARM_REG_R6, GLOBAL)
            self.jump(0x10AE3A if pc == 0x10AE26 else 0x10AEBA)
        elif pc == 0x10B0C8:
            uc.reg_write(UC_ARM_REG_R4, GLOBAL)
            self.jump(0x10B0E0)
        elif pc == 0x13AEF2:
            self.jump(0x13AF0C)
        elif pc == 0x13AFAA:
            self.jump(0x13AFC0)
        elif pc == 0x13B2E4:
            # Raw hardware writes: [0x42034004] = 2, [0x42034008] = 0.
            # Hardware meaning is not established by this lifecycle fixture.
            self.events.append("lrs_disable_hardware_register_boundary")
            self.ret()
        elif pc == 0x13AE7E:
            self.jump(0x13AE8E)
        elif pc == 0x13B40A:
            # Original 1cc8bc -> 132d10 reporter has executed with null callback.
            self.events.append("lrs_cancel_stop_error_log")
            self.jump(0x13B420)


def suite(blob):
    cases = []
    for label, initial, operations, cancel_ret in (
            ("source_regular_pause_resume", "runn", ["pause", "resume"], 0),
            ("source_pending_pause_resume", "updt", ["pause", "resume"], 0),
            ("source_disable_while_updating", "updt", ["disable"], 0),
            ("source_disable_cancel_failure", "updt", ["disable"], 0xE00002BC)):
        machine = RouteReplay(blob, initial, cancel_result=cancel_ret)
        calls = []
        for operation in operations:
            machine.events = []
            before = machine.snapshot()
            address = {"pause": 0x10AE1C, "resume": 0x10AE9C, "disable": 0x10B024}[operation]
            # The disable fixture supplies the record already dequeued by RTK.
            ret = machine.run(address, (OUT + 0x40,))
            calls.append({"operation": operation, "return": hex(ret), "before": before,
                          "after": machine.snapshot(), "events": list(machine.events)})
            assert ret == 0
        assert machine.snapshot()["pi_integral"] == 125.25
        assert [p["property"] for p in machine.payloads] == (
            ["0x201"] if operations == ["disable"] else ["0x202", "0x203"])
        assert all(p["path"] == 1 for p in machine.payloads)
        if operations == ["disable"]:
            assert machine.r32(GLOBAL + 0x18) == 4
            assert machine.r32(OWNER + 0x258) == 0
            assert machine.snapshot()["state"] == ("updt" if cancel_ret else "idle")
            if cancel_ret:
                assert machine.snapshot()["pending_update_words"] == ["0x0"] * 4
                assert "perform_stop" not in calls[-1]["events"]
        else:
            assert machine.snapshot()["state"] == initial
        cases.append({"case": label, "payloads": machine.payloads, "calls": calls,
                      "instructions": machine.steps})
    return {"source_sha256": SHA,
            "omitted_installed_completion_callback":
                "GLOBAL+0x20 is null in fixtures; bootstrap installs 0x12d64d. "
                "Its count decrement and downstream completion callback are not replayed.",
            "source_path_routing_cases": cases}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--rkof", required=True)
    p.add_argument("--output", type=Path)
    args = p.parse_args()
    blob = Path(args.rkof).read_bytes()
    assert hashlib.sha256(blob).hexdigest() == SHA
    result = suite(blob)
    rendered = json.dumps(result, indent=2) + "\n"
    if args.output:
        args.output.write_text(rendered)
    else:
        print(rendered, end="")
    print(f"PASS: {len(result['source_path_routing_cases'])} source-path interface/property/lifecycle fixtures")


if __name__ == "__main__":
    main()
