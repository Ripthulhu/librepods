#!/usr/bin/env python3
"""Bounded replay of unchanged 9B47 Neo policy instructions, never a device.

Requires Unicorn. Synthetic objects use pinned initialized vtables/tables.
Clock, logs, native I/O, timers and watchdog services are explicit boundaries.
Classifier numeric processing and real sensor/radio behavior are not emulated.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
    UC_ARM_REG_R3, UC_ARM_REG_R6, UC_ARM_REG_R9, UC_ARM_REG_R11,
    UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC)

SHA = "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
NEO, ENGINE, DRIVER = 0x20A1CC40, 0x20A1CA70, 0x20A1C9E8
ALGO, MANDO, MESSAGE, OUTPUT, LENGTH = 0x20A2C000, 0x20A1BE48, 0x20A2E000, 0x20A2E400, 0x20A2E500
STACK, RETURN = 0x20B08000, 0x1FFF0000


class Replay:
    def __init__(self, firmware):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.mem_map(0, (len(firmware) + 0xFFF) & ~0xFFF)
        self.uc.mem_write(0, firmware)
        self.uc.mem_map(0x20A00000, 0x60000)
        self.uc.mem_write(0x20A00000, firmware[0x38000:0x3A1EC])
        self.uc.mem_map(0x20B00000, 0x10000)
        self.uc.mem_map(RETURN, 0x1000)
        self.uc.hook_add(UC_HOOK_CODE, self.hook)
        self.put(NEO, 0x3382C)
        self.put(NEO + 8, DRIVER, ENGINE, 0x20A01E38, ALGO)
        self.byte(NEO + 0x2F, 1)
        self.put(DRIVER, 0x338C4)
        self.put(DRIVER + 0x80, 0x1234, 1)
        self.put(ALGO, 0x33A50)
        self.put(ALGO + 8, ENGINE, 0x20A01E38)
        self.byte(ENGINE + 0x1BB, 1)
        self.byte(ENGINE + 0x1B8, 3)
        self.byte(ALGO + 0xD4, 1)
        self.put(ENGINE + 0x198, 360000000, 0)
        self.put(MANDO + 0x28, MANDO + 0x2C)
        self.uc.mem_write(MANDO + 0x2C, firmware[0x320E8:0x3220E])
        self.put(MANDO + 0x1F4, 0x20A2D000)
        self.put(0x20A2D000 + 0x1C, 1)
        self.byte(MANDO + 0x1CB, 1)
        self.byte(MANDO + 0x17, 0)
        # Do not execute physical scan-start state4; only the interval application.
        self.byte(MANDO + 0x16, 0)
        self.native_writes, self.timers, self.transitions = [], [], []
        self.stop_at = RETURN

    def put(self, address, *values):
        self.uc.mem_write(address, struct.pack("<" + "I" * len(values), *values))

    def byte(self, address, value):
        self.uc.mem_write(address, bytes([value]))

    def readbyte(self, address):
        return self.uc.mem_read(address, 1)[0]

    def ret(self, value=0, high=None):
        self.uc.reg_write(UC_ARM_REG_R0, value)
        if high is not None:
            self.uc.reg_write(UC_ARM_REG_R1, high)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def hook(self, uc, address, size, data):
        args = [uc.reg_read(r) for r in REGS]
        if address == self.stop_at:
            uc.emu_stop()
        elif address in (0x163EC, 0x2EB6A, 0x2F168, 0x2EAFE, 0x2F11C, 0x2EFAA, 0x2EFB0):
            self.ret()  # diagnostic formatting/logging
        elif address in (0x27AA8, 0x2EFBC):
            self.ret(1000000, 0)  # synthetic monotonic clock
        elif address == 0x4D8:
            uc.mem_write(args[0], bytes(uc.mem_read(args[1], args[2])))
            self.ret(args[0])  # standard memcpy boundary
        elif address == 0x16660:
            self.native_writes.append({"provider": hex(args[0]), "report": args[1],
                                       "hex": bytes(uc.mem_read(args[2], args[3])).hex()})
            self.ret()  # native Mando write accepted, no hardware I/O
        elif address in (0x13E1C, 0x13DD0):
            self.timers.append({"function": hex(address), "timer": hex(args[0]),
                                "period_us": args[2] | (args[3] << 32)})
            self.ret()  # timers are observed, never actually scheduled
        elif address in (0x13E6C, 0x19CE4, 0x259A8):
            self.ret()  # timer cancellation, watchdog, driver synchronization
        elif address in (0x2A5A0, 0x2A61A):
            self.transitions.append("activate" if address == 0x2A5A0 else "deactivate")
            self.ret()  # classifier filter reset, outside tested state gate

    def call(self, address, *args, stop_at=RETURN):
        self.stop_at = stop_at
        self.uc.reg_write(UC_ARM_REG_SP, STACK)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        for reg, value in zip(REGS, list(args) + [0] * (4 - len(args))):
            self.uc.reg_write(reg, value)
        self.uc.emu_start(address | 1, RETURN, count=50000)
        actual = self.uc.reg_read(UC_ARM_REG_PC)
        assert actual == stop_at, (hex(address), hex(actual), hex(stop_at))
        return self.uc.reg_read(UC_ARM_REG_R0)

    def state(self):
        return {"C0": self.readbyte(NEO + 4), "D0": self.readbyte(ENGINE + 0x1B8),
                "DE": self.readbyte(ENGINE + 0x1BB), "algorithm_mapped_state": self.readbyte(ALGO + 0xD4),
                "algorithm_active": self.readbyte(ALGO + 0x14)}

    def set(self, raw):
        message = bytes.fromhex(raw)
        self.uc.mem_write(MESSAGE, message)
        before = len(self.native_writes)
        result = self.call(0x27404, MESSAGE, len(message))
        return {"set": raw, "result": result, "state": self.state(), "writes": self.native_writes[before:]}

    def get(self, report):
        self.put(LENGTH, 2)
        self.uc.mem_write(OUTPUT, b"\xcc" * 16)
        result = self.call(0x27114, report, OUTPUT, LENGTH)
        size = struct.unpack("<I", self.uc.mem_read(LENGTH, 4))[0]
        return {"result": result, "length": size, "hex": bytes(self.uc.mem_read(OUTPUT, size)).hex()}

    def aprelay(self, event):
        self.put(MESSAGE, MESSAGE + 0x100)
        self.byte(MESSAGE + 0x106, event)
        before = len(self.native_writes)
        self.call(0x25D0C, MESSAGE)
        return {"event": event, "state": self.state(), "writes": self.native_writes[before:]}

    def frame_state_gate(self):
        self.uc.reg_write(UC_ARM_REG_R6, ALGO)
        self.put(MESSAGE, 1234567, 0)
        before = len(self.transitions)
        self.call(0x28264, 0, MESSAGE, OUTPUT, OUTPUT + 0x40, stop_at=0x282C4)
        return {"state": self.state(), "transitions": self.transitions[before:]}

    def classifier_output_gate(self):
        self.uc.reg_write(UC_ARM_REG_R9, ALGO)
        self.uc.reg_write(UC_ARM_REG_R11, MESSAGE)
        self.byte(MESSAGE, 5)  # synthetic nonzero classifier result
        self.byte(ALGO + 0x24, 1)  # synthetic edge result
        self.put(STACK + 0x0C, OUTPUT)
        self.uc.mem_write(OUTPUT, b"\x00\x00\x00")
        self.call(0x293C6, stop_at=0x29416)
        return bytes(self.uc.mem_read(OUTPUT, 3)).hex()

    def mando_set(self, mode):
        self.uc.mem_write(MESSAGE, bytes([0xE9, mode]))
        before = len(self.timers)
        result = self.call(0x24D00, MESSAGE, 2)
        return {"mode": mode, "result": result, "timers": self.timers[before:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rtpf", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    firmware = args.rtpf.read_bytes()
    assert len(firmware) == 238176 and hashlib.sha256(firmware).hexdigest() == SHA
    cases = []
    r = Replay(firmware)
    for raw, value in [("c000", 0), ("c001", 1), ("c002", 1), ("c0ff", 1)]:
        result = r.set(raw)
        assert result["result"] == 0 and result["state"]["C0"] == value and not result["writes"], result
        get = r.get(0xC0)
        assert get == {"result": 0, "length": 2, "hex": f"c0{value:02x}"}, get
        cases.append({"case": "C0_normalizes_" + raw, **result, "get": get, "pass": True})
    for raw in ["c0", "c00100", "d0", "d00400", "d006", "de", "de0200", "de08"]:
        before = r.state()
        result = r.set(raw)
        assert result["result"] == 0x2C2 and r.state() == before and not result["writes"], result
        cases.append({"case": "invalid_" + raw, **result, "pass": True})
    r.set("c000")
    # D0 alone changes the scan mode but neither mapped-state field nor algorithm output gate.
    mode_only = r.set("d004")
    assert mode_only["state"]["D0"] == 4 and mode_only["state"]["DE"] == 1, mode_only
    assert [w["hex"] for w in mode_only["writes"]] == ["e904"], mode_only
    assert r.frame_state_gate()["state"]["algorithm_active"] == 0
    assert r.classifier_output_gate() == "000000"
    cases.append({"case": "D0_mode4_does_not_activate_classifier", **mode_only, "pass": True})
    r.set("d003")
    active = r.set("de02")
    assert active["state"]["DE"] == 2 and active["state"]["algorithm_mapped_state"] == 2
    assert active["state"]["D0"] == 4 and [w["hex"] for w in active["writes"]] == ["e904"], active
    assert r.frame_state_gate()["transitions"] == ["activate"]
    assert r.classifier_output_gate() == "010105"
    cases.append({"case": "DE2_selects_mode4_and_allows_edge_classifier_outputs", **active, "pass": True})
    r.set("c001")
    frozen = r.aprelay(0)
    assert frozen["state"]["DE"] == 2 and not frozen["writes"], frozen
    cleared = r.set("c000")
    assert cleared["state"]["DE"] == 2 and cleared["state"]["D0"] == 4 and not cleared["writes"], cleared
    cases.append({"case": "C0_suppresses_update_and_clear_does_not_resync", "frozen": frozen, "cleared": cleared, "pass": True})
    fresh = r.aprelay(0)
    assert fresh["state"]["DE"] == 1 and fresh["state"]["D0"] == 3, fresh
    assert [w["hex"] for w in fresh["writes"]] == ["e903"], fresh
    assert r.frame_state_gate()["transitions"] == ["deactivate"]
    assert r.classifier_output_gate() == "000000"
    cases.append({"case": "fresh_aprelay_event_restores_mapped_policy", **fresh, "pass": True})
    for mode, interval in [(3, 1000000), (4, 16666)]:
        value = r.mando_set(mode)
        assert value["result"] == 0 and any(t["timer"] == hex(MANDO + 0x218) and t["period_us"] == interval for t in value["timers"]), value
        cases.append({"case": f"Mando_mode{mode}_timer_interval", **value, "pass": True})
    output = {"source_sha256": SHA, "pass": True, "cases": cases,
              "boundaries": [
                  "Unchanged instructions in synthetic initialized runtime objects; not a device test.",
                  "Native writes, timers, watchdog, clock, diagnostic logs, memcpy and mutex are hooked as documented.",
                  "Frame replay executes the actual activation gate only, with filter reset helpers hooked.",
                  "Classifier-output replay injects already-computed edge=1 and classifier=5, then executes the actual output gate.",
                  "No claim that real touch/force classifications occur off-ear or that RKOF/Android forward them.",
                  "No tested automatic cleanup on disconnect, role change, case insertion, process crash or timeout.",
              ]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"pass": True, "cases": len(cases), "output": str(args.out)}))


if __name__ == "__main__":
    main()
