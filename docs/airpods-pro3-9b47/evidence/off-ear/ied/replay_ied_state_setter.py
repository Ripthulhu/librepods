#!/usr/bin/env python3
"""Bounded replay of the actual 9B47 IED D9 state setter and source adapters.

Requires Unicorn. Clock, logs, watchdog service and native I/O are hooked;
this runs unchanged firmware instructions in synthetic memory, never a device.
It does not run the classifier or establish devmotion/Neo output behavior.
"""
import argparse
import hashlib
import json
import struct
from pathlib import Path
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_THUMB, UC_MODE_MCLASS, UC_HOOK_CODE
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC

SHA = "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"
REGS = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3]
CORE = 0x20A013A8
ALGORITHM = 0x20A08000
PROVIDER = 0x20A09000
ACCEL = 0x20A0A000
KADABRA = 0x20A0B000
ADAPTERS = 0x20A0C000
MESSAGE = 0x20A0D000
OUTPUT = 0x20A0D100
LENGTH = 0x20A0D200
RETURN = 0x1FFF0000


class Replay:
    def __init__(self, firmware, state=3):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        self.uc.mem_map(0, (len(firmware) + 0xFFF) & ~0xFFF)
        self.uc.mem_write(0, firmware)
        self.uc.mem_map(0x20A00000, 0x10000)
        self.uc.mem_write(0x20A00000, firmware[0x38000:0x3A1EC])
        self.uc.mem_map(0x20B00000, 0x10000)
        self.uc.mem_map(RETURN, 0x1000)
        self.uc.hook_add(UC_HOOK_CODE, self.hook)
        self.native_writes = []
        self.events = []
        self.policy_rows = []
        self.watchdog = []
        self.put(CORE, PROVIDER)
        self.put(CORE + 0x10, ALGORITHM)
        self.put(CORE + 0x20, ADAPTERS)
        self.uc.mem_write(CORE + 0x24, b"\x02")
        self.put(ALGORITHM, 0x30D98)
        self.uc.mem_write(ALGORITHM + 8, bytes([state, state]))
        self.uc.mem_write(ALGORITHM + 0x10, b"\x01")
        self.put(PROVIDER, 0x31D30)
        self.put(ADAPTERS, ACCEL, KADABRA)
        self.put(ACCEL, 0x30EDC)
        self.put(ACCEL + 0x50, 0x20A001A0)
        self.uc.mem_write(ACCEL + 0x54, firmware[0x381A0 + state * 8:0x381A0 + (state + 1) * 8])
        self.put(ACCEL + 0xAC, 0xA11)
        self.put(KADABRA, 0x30EAC)
        self.put(KADABRA + 0x50, 0x20A001F0)
        self.uc.mem_write(KADABRA + 0x54, firmware[0x381F0 + state * 12:0x381F0 + (state + 1) * 12])
        self.put(KADABRA + 0x128, 0xB22)

    def put(self, address, *values):
        self.uc.mem_write(address, struct.pack("<" + "I" * len(values), *values))

    def ret(self, value=0, high=None):
        self.uc.reg_write(UC_ARM_REG_R0, value)
        if high is not None:
            self.uc.reg_write(UC_ARM_REG_R1, high)
        self.uc.reg_write(UC_ARM_REG_PC, self.uc.reg_read(UC_ARM_REG_LR))

    def hook(self, uc, address, size, data):
        args = [uc.reg_read(r) for r in REGS]
        if address == RETURN:
            uc.emu_stop()
        elif address in (0x22480, 0x2261C):
            self.ret()  # external diagnostic logging
        elif address == 0x22284:
            self.ret(1234567, 0)  # external clock value
        elif address == 0x428C:
            self.events.append(bytes(uc.mem_read(ALGORITHM + 8, 3)).hex())
            self.ret()  # boundary: event publication, not real native send
        elif address in (0x19CE4, 0x19D24):
            self.watchdog.append({"function": hex(address), "args": args})
            self.ret()  # external watchdog service success
        elif address == 0x16660:
            self.native_writes.append({"provider": hex(args[0]), "selector": args[1],
                                       "hex": bytes(uc.mem_read(args[2], args[3])).hex()})
            self.ret()  # native driver write success, no actual hardware
        elif address in (0x5468, 0x5804):
            self.policy_rows.append({"adapter": "optical" if address == 0x5468 else "accel", "row": args[1]})

    def call(self, address, *args):
        self.uc.reg_write(UC_ARM_REG_SP, 0x20B08000)
        self.uc.reg_write(UC_ARM_REG_LR, RETURN | 1)
        for reg, value in zip(REGS, list(args) + [0] * (4 - len(args))):
            self.uc.reg_write(reg, value)
        self.uc.emu_start(address | 1, RETURN, count=50000)
        assert self.uc.reg_read(UC_ARM_REG_PC) == RETURN
        return self.uc.reg_read(UC_ARM_REG_R0)

    def set(self, message):
        self.uc.mem_write(MESSAGE, message)
        before = len(self.native_writes)
        result = self.call(0x4624, MESSAGE, len(message))
        return {"result": result, "state_previous": list(self.uc.mem_read(ALGORITHM + 8, 2)),
                "algorithm_enabled": self.uc.mem_read(ALGORITHM + 0x10, 1)[0],
                "native_writes": self.native_writes[before:]}

    def get(self):
        self.uc.mem_write(MESSAGE, b"\xd9")
        self.uc.mem_write(OUTPUT, b"\xd9\xff")
        self.put(LENGTH, 2)
        result = self.call(0x4A9C, MESSAGE, OUTPUT, LENGTH)
        size = struct.unpack("<I", self.uc.mem_read(LENGTH, 4))[0]
        return result, bytes(self.uc.mem_read(OUTPUT, size)).hex()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rtpf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    firmware = args.rtpf.read_bytes()
    assert len(firmware) == 238176
    assert hashlib.sha256(firmware).hexdigest() == SHA
    r = Replay(firmware)
    results = []
    initial = r.get()
    assert initial == (0, "d903"), initial
    active = r.set(bytes.fromhex("d9 01"))
    assert active["result"] == 0 and active["state_previous"] == [1, 3], active
    assert active["algorithm_enabled"] == 1, active
    assert [w["hex"] for w in active["native_writes"]] == ["00204e0000", "48ffff0000", "52127a0000", "5001"], active
    assert r.get() == (0, "d901")
    results.append({"case": "tabletop_to_forced_in_ear", **active, "pass": True})
    back = r.set(bytes.fromhex("d9 03"))
    assert back["result"] == 0 and back["state_previous"] == [3, 1], back
    assert back["algorithm_enabled"] == 1, back
    assert [w["hex"] for w in back["native_writes"]] == ["0000000000", "5000"], back
    assert r.get() == (0, "d903")
    results.append({"case": "explicit_force_back_to_tabletop", **back, "pass": True})
    for raw in ["d9", "d90100", "d90a", "d9ff"]:
        invalid = r.set(bytes.fromhex(raw))
        assert invalid["result"] == 0x2C2 and invalid["state_previous"] == [3, 1], invalid
        assert not invalid["native_writes"], invalid
        results.append({"case": "reject_" + raw, **invalid, "pass": True})
    output = {"source_sha256": SHA, "pass": True, "cases": results,
              "boundaries": ["Synthetic active runtime and initialized source policies.",
                             "Native writer, watchdog, clock, logging and event send effects are hooked.",
                             "Classifier input processing was not executed: this proves no sustained override.",
                             "No devmotion6/Neo stream, radio, device power or actual off-ear capture is emulated."]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2) + "\n")
    print(json.dumps({"pass": True, "cases": len(results), "out": str(args.out)}))


if __name__ == "__main__":
    main()
