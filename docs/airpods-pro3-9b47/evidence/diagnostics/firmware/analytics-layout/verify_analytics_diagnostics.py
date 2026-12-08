#!/usr/bin/env python3
"""Verify bounded AirPods9B47 analytics/IED firmware receipts; never contact hardware.

Python3 standard library is sufficient. --disassemble additionally uses Capstone.
Offsets in this package are raw rtpf.bin file offsets; ends are exclusive.
This verifies byte identities and literal relationships, not every semantic claim.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
PIN = "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"

def sha(data):
    return hashlib.sha256(data).hexdigest()

def hid_inputs(blob):
    """Minimal HID short-item walker for report sizes/counts/main item classes."""
    off, size, count, rid = 0, 0, 0, 0
    inputs, features, outputs = {}, {}, {}
    while off < len(blob):
        tag = blob[off]; off += 1
        if tag == 0xfe:
            raise AssertionError("Unexpected long HID item")
        n = (0, 1, 2, 4)[tag & 3]
        payload = blob[off:off+n]; off += n
        assert len(payload) == n
        value = int.from_bytes(payload, "little")
        typ, item = (tag >> 2) & 3, tag >> 4
        if typ == 1:
            if item == 7: size = value
            elif item == 8: rid = value
            elif item == 9: count = value
        elif typ == 0 and item in (8, 9, 11):
            target = {8: inputs, 9: outputs, 11: features}[item]
            target[rid] = target.get(rid, 0) + size * count
    assert off == len(blob)
    def lengths(d):
        return {str(k): {"bits_without_id": v, "bytes_including_id": (v+7)//8 + bool(k)} for k,v in sorted(d.items())}
    return {"input": lengths(inputs), "feature": lengths(features), "output": lengths(outputs)}

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rtpf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--disassemble", action="store_true")
    args = ap.parse_args()
    b = args.rtpf.read_bytes()
    assert sha(b) == PIN, "Firmware SHA256 differs; offsets are not portable across images"
    assert len(b) == 238176
    schema = json.loads((HERE / "diagnostic-schemas.json").read_text())
    regions = json.loads((HERE / "proof-regions.json").read_text())["regions"]
    assertions = []
    def check(name, condition):
        assert condition, name
        assertions.append(name)
    for r in regions:
        check("region:" + r["label"], sha(b[r["start"]:r["end"]]) == r["sha256"])
    descriptors = {}
    for name in ("analytics", "ied"):
        d = schema["service_binding"][name]
        blob = bytes.fromhex(d["descriptor_hex"])
        off = d["descriptor_file_offset"]
        check("descriptor:"+name, b[off:off+len(blob)] == blob and sha(blob)==d["descriptor_sha256"])
        descriptors[name] = hid_inputs(blob)
    check("analytics_input2_163", descriptors["analytics"]["input"]["2"]["bytes_including_id"]==163)
    check("analytics_input13_85", descriptors["analytics"]["input"]["13"]["bytes_including_id"]==85)
    check("analytics_no_declared_features_or_outputs", not descriptors["analytics"]["feature"] and not descriptors["analytics"]["output"])
    check("ied_declared_feature1_only", list(descriptors["ied"]["feature"])==["1"])
    u16 = lambda o: struct.unpack_from("<H", b, o)[0]
    u32 = lambda o: struct.unpack_from("<I", b, o)[0]
    def tbh(base, rid):
        return base + 2*u16(base+2*(rid-0xd0))
    set_targets = {hex(i): tbh(0x465c, i) for i in (0xe2,0xe9,0xea)}
    get_targets = {hex(i): tbh(0x4ada, i) for i in (0xe2,0xe9,0xea)}
    check("set_e9_start", set_targets["0xe9"]==0x493a)
    check("set_ea_stop", set_targets["0xea"]==0x4854)
    check("set_e2_daily_flush", set_targets["0xe2"]==0x4964)
    check("no_get_e9_ea", get_targets["0xe9"]==get_targets["0xea"]==0x4b38)
    literal_checks = [(0x39f34,0x15589),(0x39f38,0x3128c),(0x39f3c,34),
                      (0x39fd4,0x221c9),(0x39fd8,0x31cd8),(0x39fdc,41),
                      (0x30dc4,0x2a13),(0x30dc8,0x2ac9),
                      (0x31db0,0x224b9),(0x31db4,0x2251d)]
    for off,value in literal_checks:
        check(f"pointer_or_length:{off:#x}", u32(off)==value)
    check("daily_divisor_1e6", struct.unpack_from("<f",b,0x4520)[0]==1000000.0)
    check("report13_sd_default_zero", struct.unpack_from("<f",b,0x2bec)[0]==0.0)
    check("type7_lower_clamp", struct.unpack_from("<f",b,0x207c)[0]==-100.0)
    check("type7_upper_clamp", struct.unpack_from("<f",b,0x2080)[0]==24565.0)
    check("ratio_lower_clamp", struct.unpack_from("<f",b,0x255c)[0]==-200.0)
    check("ratio_upper_clamp", struct.unpack_from("<f",b,0x2560)[0]==200.0)
    states=[]
    for i in range(10):
        off=u32(0x30e10+4*i)
        name=b[off:].split(b"\0",1)[0].decode("ascii")
        check(f"state_name:{i}", name==schema["report2"]["families"][0]["entries"]["states"][i]["firmware_name"])
        states.append({"index":i,"string_offset":off,"firmware_name":name})
    check("18_float_slots_contiguous", [f["wire_offset"] for f in schema["report13"]["fields"]]==list(range(3,75,4)))
    check("source82_total85", schema["report13"]["bytes"]==3+82==75+10)
    report={"firmware":{"filename":"rtpf.bin","bytes":len(b),"sha256":sha(b)},
            "assertion_count":len(assertions),"assertions":assertions,
            "hid_descriptors":descriptors,"ied_set_selector_targets":set_targets,
            "ied_get_selector_targets":get_targets,"state_names":states,
            "regions":regions,"schema_sha256":sha((HERE/"diagnostic-schemas.json").read_bytes()),
            "limits":["Exact image only; no Bluetooth or device operations.",
                      "Literal/pointer verification complements the manually reviewed instruction flow.",
                      "New report kinds are statically proved but absent from the five available captures."]}
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"diagnostic-verification.json").write_text(json.dumps(report,indent=2)+"\n")
    if args.disassemble:
        try:
            from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
        except ImportError as e:
            raise SystemExit("Capstone is optional; install it or omit --disassemble") from e
        dis=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN)
        dis.skipdata=True
        out=["Bounded proof excerpts from rtpf.bin SHA256 "+PIN,
             "Addresses are file offsets. Literal pools and vtables are data, not executable claims."]
        for r in regions:
            lo,hi=r["start"],r["end"]
            out.append(f"\n{r['label']} [{lo:#x},{hi:#x}), SHA256 {r['sha256']}")
            if any(w in r["label"] for w in ("vtable","table","registry")):
                for off in range(lo,hi,4):out.append(f"{off:08x} {b[off:min(off+4,hi)].hex()}")
            else:
                out.extend(f"{x.address:08x} {x.bytes.hex():10} {x.mnemonic:12} {x.op_str}" for x in dis.disasm(b[lo:hi],lo))
        (args.out/"firmware-proof.txt").write_text("\n".join(out)+"\n")
    print(json.dumps({"status":"verified","assertions":len(assertions),"report":"diagnostic-verification.json","disassembly":args.disassemble}))

if __name__ == "__main__":
    main()
