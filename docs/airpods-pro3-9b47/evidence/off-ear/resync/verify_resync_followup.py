#!/usr/bin/env python3
"""Bounded 9B47 natural-APRelay resync follow-up. No device or network I/O."""
import argparse, hashlib, json, struct
from pathlib import Path
PINS = {
    "rtpf": (238176, "5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb"),
    "rkof": (2546848, "576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd"),
}
ANCHORS = {
    "rtpf": {
        "command_selector": (0x1590e, "11f8080fa0f18002152a34d9"),
        "event_exact_length10": (0x15a30, "b8f802000a2840f00f84"),
        "supplied_event_copy": (0x15a3a, "03a80a22eaf74bfd"),
        "event_family_range": (0x15a42, "ddf80e000728"),
        "aprelay_queue": (0x162f4, "03a905200a2200f04ff9"),
        "command_direction_check": (0x2f1ec, "98f8000080287047"),
        "registration_links_listener": (0x1662c, "46600560c4ebc401084a02ebc1018a6888608260"),
        "worker_calls_listeners": (0x164d2, "2a68696830469047ad68f7e7"),
        "selector_reads_cached_DE": (0x26aa6, "90f8bb010149085c7047"),
    },
    "rkof": {
        "wear_getter_wrapper": (0xc5994, "01460848406e18b1084a126892691047"),
        "wear_getter_reads_cached_byte": (0xc57f0, "022907da01eb410100eb011090f87c00fff7e8bb"),
        "wear_enum_map": (0xc4fd4, "c0b20b283ebf074951f820007047"),
        "install_specific_vtable": (0x1cd6ec, "0830206004f130007047"),
    },
}
REGIONS = {
    "rtpf": {
        "command_dispatch_prefix": (0x15900, 0x1591a),
        "supplied_aprelay_event": (0x15a28, 0x15a6a),
        "enqueue_aprelay_service5": (0x162f4, 0x1630c),
        "command_direction": (0x2f1ec, 0x2f1f4),
        "listener_registration": (0x1660c, 0x16656),
        "queued_event_worker": (0x16480, 0x164e8),
        "normal_policy_selector": (0x26a94, 0x26ab0),
        "reapply_policy_callback": (0x26f94, 0x26fae),
    },
    "rkof": {
        "wear_getter_dispatch": (0xc5994, 0xc59a4),
        "cached_wear_getter": (0xc57f0, 0xc5804),
        "cached_enum_translation": (0xc4fd4, 0xc4fe2),
        "wear_object_vtable_binding": (0x17e7b2, 0x17e7d2),
        "binding_helper": (0x1cd6ec, 0x1cd6f6),
    },
}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--rtpf", type=Path, required=True)
    ap.add_argument("--rkof", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--disassemble", action="store_true")
    args=ap.parse_args()
    images={k:getattr(args,k).read_bytes() for k in PINS}
    result={"scope":"Bounded native paths only; no host-accessible natural-state query or replay is proved", "images":{}, "checks":[], "regions":[]}
    proof=[]
    if args.disassemble:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
        md=Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN)
    for key,b in images.items():
        size,digest=PINS[key]
        assert len(b)==size and hashlib.sha256(b).hexdigest()==digest,key
        result["images"][key]={"bytes":size,"sha256":digest}
        for name,(offset,expected) in ANCHORS[key].items():
            assert b[offset:offset+len(bytes.fromhex(expected))].hex()==expected,(key,name)
            result["checks"].append({"image":key,"name":name,"offset":hex(offset),"bytes":expected,"pass":True})
        for name,(start,end) in REGIONS[key].items():
            digest=hashlib.sha256(b[start:end]).hexdigest()
            result["regions"].append({"image":key,"name":name,"start":hex(start),"end_exclusive":hex(end),"sha256":digest})
            proof += ["",f"{key} {name} [{start:#x}, {end:#x}) sha256 {digest}"]
            if args.disassemble:
                proof += [f"{i.address:08x} {i.bytes.hex():10} {i.mnemonic:10} {i.op_str}" for i in md.disasm(b[start:end],start)]
    rt=images["rtpf"];rk=images["rkof"]
    u32=lambda b,o:struct.unpack_from("<I",b,o)[0]
    target=0x15988+2*struct.unpack_from("<H",rt,0x15988+2)[0]
    assert target==0x15a28
    assert u32(rt,0x31388)==0x3673f and u32(rt,0x3138c)==5
    assert rt[0x3673f:0x36747]==b"aprelay\0"
    assert u32(rk,0xc59b8)==0x201148d4 and u32(rk,0xc59c0)==0x200cd620
    assert u32(rk,0x17e998)==0x200cd620 and u32(rk,0x17e9a0)==0x231458
    assert u32(rk,0x231460+0x18)==0xc57f1
    assert u32(rk,0xc4ff8)==0x23133c
    wear_map=list(struct.unpack_from("<11I",rk,0x23133c))
    assert wear_map==[8,8,0,1,2,3,4,5,6,7,8]
    result["bindings"]={"RTPF_selector_0x81":hex(target),"RTPF_aprelay_internal_service":5,"RKOF_wear_vtable":"0x231460","RKOF_wear_getter":"0xc57f0","cached_wear_translation":wear_map}
    result["limits"]=["No accessory commands, sensor simulation or native instruction replay performed", "Internal selector 0x81 is not established as an ordinary AACP opcode or a host WX feature", "Queueing a supplied event does not request the current natural state", "Reapplying Neo policy uses the existing mapped DE state", "RKOF-to-RTPF natural event producer and host-triggerable reassertion remain unresolved"]
    args.out.mkdir(parents=True,exist_ok=True)
    (args.out/"verification.json").write_text(json.dumps(result,indent=2)+"\n")
    (args.out/"bounded-proof.txt").write_text("\n".join(proof)+"\n")
    print(json.dumps({"pass":True,"anchors":len(result["checks"]),"regions":len(result["regions"]),"output":str(args.out)}))
if __name__=="__main__": main()
