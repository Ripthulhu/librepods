#!/usr/bin/env python3
"""Read-only bounded verification of the 9B47 IED state-hint path.

Pins the complete RTPF image, selected instructions, branch destinations,
dispatch entries, object/vtable pointers and debug strings. It never talks to a
device. Without --disassemble it needs only the Python standard library.
The register and control-flow interpretation is documented in FINDINGS.md;
passing byte assertions is not a substitute for that interpretation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

SOURCE_SIZE = 238176
SOURCE_SHA256 = '5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'
REGIONS = [
    ('H1', 'Algorithm allocation and hint initialization', 0x3884, 0x38c2),
    ('H2', 'Install allocated algorithm at core+0x10', 0x3a56, 0x3a78),
    ('H3', 'SET prologue and selector dispatch', 0x4624, 0x465c),
    ('H4', 'EB admission, hint write and immediate event', 0x499c, 0x49d0),
    ('H5', 'SET success result', 0x498a, 0x498e),
    ('H6', 'SET error and common native return', 0x4a30, 0x4a46),
    ('H7', 'Input callback and event emission guard', 0x3d62, 0x3da6),
    ('H8', 'Normal worker event invocation', 0x3dee, 0x3df8),
    ('H9', 'Clear pending hint after input processing', 0x3ecc, 0x3ee4),
    ('H10', 'State and hint reads and debug argument binding', 0x428c, 0x42c4),
    ('H11', 'Group mapping, serialization and publication', 0x42c4, 0x4392),
    ('H12', 'GET prologue and selector dispatch', 0x4a9c, 0x4ada),
    ('H13', 'Unsupported GET native result', 0x4b38, 0x4b50),
    ('H14', 'GET D9 reads state rather than hint', 0x4d88, 0x4d9e),
    ('H15', 'GET native return-length accounting', 0x4e00, 0x4e0c),
    ('H16', 'Normal optical input state-change comparison', 0x2744, 0x2764),
    ('H17', 'Normal optical input comparison result', 0x2918, 0x2922),
    ('H18', 'Provider header-length publication adapter', 0x222d0, 0x22304),
    ('H19', 'Second provider publication adapter', 0x22324, 0x22340),
    ('H20', 'Type-gated native publication', 0x223b8, 0x223d0),
    ('H21', 'First producer virtual-call helper', 0x2f5ae, 0x2f5b6),
    ('H22', 'Type-gated native-send helper', 0x2f4d8, 0x2f4e0),
    ('H23', 'Native input publisher', 0x158ec, 0x158fe),
    ('S1', 'Optional Input2 type12 producer', 0x3ee4, 0x3f1c),
    ('S2', 'Type12 concrete payload serializer', 0x2bfa, 0x2c7e),
    ('S3', 'Type12 serializer register-binding helper', 0x2f798, 0x2f7a0),
]
ANCHORS = {
    0x38ac: '0025',
    0x38b6: '6581',
    0x3a6e: 'caf81040',
    0x4632: 'a1f1010819f8015b',
    0x4650: 'a5f1d000212839d8dfe810f0',
    0x499c: 'b8f1010f49d199f8001001294bd8',
    0x49aa: '284c2069817231b1',
    0x49c4: '024620460b46',
    0x498a: '002455e0',
    0x4a36: '40f2c224204610b0',
    0x3d8e: 'b8f1000f02d1817a002952d0',
    0x3dee: '20465a465346',
    0x3ed0: '09b100218172',
    0x4298: '00691c46924690f80880857a',
    0x4358: '07f8ad0c',
    0x4380: '1c220168cb6a21469847',
    0x4b48: '40f2c720002558e1',
    0x4d88: '22480069007a',
    0x4e02: '691c2160',
    0x3f04: 'cde90401',
    0x2c14: '1122',
}
CALLS = [
    (0x49bc, 0x2261c), (0x49c0, 0x2ec64), (0x49ca, 0x428c),
    (0x3df4, 0x428c), (0x42f4, 0x5f0), (0x4378, 0x2f5ae),
    (0x222ea, 0x158ec), (0x223cc, 0x2f4d8), (0x2f4dc, 0x158ec),
    (0x3ef8, 0x5f0), (0x3f00, 0x2ec64), (0x2c16, 0x4d8),
    (0x2c02, 0x2f798),
]
WORDS = {
    0x3c64: 0x20a013a8,
    0x3c88: 0x30d90,
    0x4a4c: 0x20a013a8,
    0x4a7c: 0x34d1c,
    0x4a80: 0x3472b,
    0x43a0: 0x3491a,
    0x31d58: 0x222d1,
    0x31d5c: 0x22325,
    0x31d60: 0x223b9,
    0x39310: 0x31d30,
    0x3f2c: 0x11010c02,
    0x30dd4: 0x2bfb,
}
STRINGS = {
    0x34d1c: '[IED] IED State Hint: %d',
    0x3472b: '[IED] SpockEngineCore unknown IED state hint: 0x%02X',
    0x3491a: '[IED] SpockEngineCore::_state = %d %s, ::_stateHint = %d',
}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def branch_target(b, at):
    hi,lo = struct.unpack_from('<HH', b, at)
    assert hi & 0xf800 == 0xf000 and lo & 0xd000 in (0x9000, 0xd000)
    s = (hi >> 10) & 1
    j1,j2 = (lo >> 13) & 1, (lo >> 11) & 1
    v = (s << 24) | ((1 ^ (j1 ^ s)) << 23) | ((1 ^ (j2 ^ s)) << 22) | ((hi & 1023) << 12) | ((lo & 2047) << 1)
    if s:
        v -= 1 << 25
    return at + 4 + v

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', required=True, type=Path)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--disassemble', action='store_true')
    a = p.parse_args()
    b = a.firmware.read_bytes()
    assert len(b) == SOURCE_SIZE and sha(b) == SOURCE_SHA256
    for at,h in ANCHORS.items():
        expected = bytes.fromhex(h)
        assert b[at:at+len(expected)] == expected, ('byte anchor',hex(at),b[at:at+len(expected)].hex())
    for at,target in CALLS:
        assert branch_target(b,at) == target, ('branch',hex(at))
    for at,value in WORDS.items():
        assert struct.unpack_from('<I',b,at)[0] == value, ('word',hex(at))
    for at,s in STRINGS.items():
        assert b[at:b.index(0,at)].decode('ascii') == s
    dispatch = {}
    for label,base,selector,expected in [('SET_EB',0x465c,0xeb,0x499c),('GET_EB',0x4ada,0xeb,0x4b38),('GET_D9',0x4ada,0xd9,0x4d88)]:
        entry_at = base + 2 * (selector - 0xd0)
        word = struct.unpack_from('<H',b,entry_at)[0]
        target = base + 2 * word
        assert target == expected, (label,hex(target))
        dispatch[label] = {'selector':selector,'entry_file_offset':hex(entry_at),'entry_u16':word,'target_file_offset':hex(target)}
    regions = [{'id':rid,'label':label,'start':hex(start),'end_exclusive':hex(end),'bytes':end-start,'sha256':sha(b[start:end])} for rid,label,start,end in REGIONS]
    evidence = {
        'scope':'Pinned static firmware trace; EB requests were not sent to hardware. No nonzero hint is claimed wire-observed.',
        'source':{'image':'9B47 RTPF','bytes':SOURCE_SIZE,'sha256':SOURCE_SHA256},
        'dispatch':dispatch,
        'hint_storage':{'algorithm_object_offset':10,'native_state_event_offset':22,'initialized_value':0,'accepted_set_values':[0,1]},
        'set_eb':{
            'full_report_bytes_including_selector':2,
            'payload_bytes_after_selector':1,
            'valid_reports_hex':['eb00','eb01'],
            'native_handler_success_return':0,
            'native_handler_invalid_length_or_value_return':706,
            'status_scope':'Native handler returns only; no new wire-status mapping is asserted.',
            'effects':['Writes payload byte to algorithm+0x0a.','Obtains the core clock value.','Immediately calls the existing state producer for BOTH accepted values.','Does not clear the hint before returning.'],
            'same_state_event_with_zero_hint_possible':True,
        },
        'get_eb':{'supported':False,'native_handler_return':711,'hint_value_serialized':False,
                  'limitation':'No non-mutating hint baseline getter is established. This is not a claim that every possible aggregate or indirect interface has been exhaustively excluded.'},
        'proven_hint_writes':[
            {'file_offset':'0x38b6','operation':'zero u16 at allocated algorithm+0x0a during construction','value':0},
            {'file_offset':'0x49ae','operation':'SET EB payload u8 at algorithm+0x0a','values':[0,1]},
            {'file_offset':'0x3ed4','operation':'clear nonzero algorithm+0x0a after worker input processing','value':0},
        ],
        'ordinary_input_path':{
            'emits_state_report_if':'algorithm input return != 0 OR hint != 0',
            'normal_optical_input_return':'current state+8 differs from previous state+9',
            'hint_serialized_before_clear':True,
            'clear_after_processing':True,
            'qualifier':'A pending hint can cause a later same-state report on a subsequent processed input; timing, concurrency and intervening writes are not established.'},
        'event_interpretation':[
            'hint1 can be supplied by a host command; no intrinsic physical gesture meaning is established.',
            'hint0 is not proof of an autonomous state transition: EB00 explicitly emits the same report form.',
            'Known selector accepts a scalar 0/1 value; treating this as a multi-bit gesture mask or larger enum is unsupported.',
            'Store the wire field as u8 and preserve unknown values rather than rejecting future firmware reports.',
            'SET EB overwrites a transient flag; unsupported GET EB means a save-and-restore transaction is not established.'
        ],
        'publication':{'producer':'0x428c','report_bytes':28,'prefix_hex':'02040110','first_adapter':'0x222d0','second_adapter':'0x22324','native_internal_service_id':1,'wx_service_id':'dynamic; bind the IED descriptor, never hard-code a capture number'},
        'secondary_passive_candidate':{
            'report_id':2,'internal_type':12,'version':1,'body_bytes':17,'total_bytes':29,'prefix_hex':'020c0111',
            'producer':'0x3ee4..0x3f1c','payload_serializer':'0x2bfa..0x2c7e','publication_adapter':'0x222d0',
            'known_payload_shape':'17 bytes from the concrete algorithm: either copies algorithm+0x7d9..+0x7e9, or serializes one byte at+0x7be and four u32 at+0x7c0..+0x7cc.',
            'wire_observed_here':False,
            'limits':['No physical meanings are assigned to those payload fields.','No enable command or reachable device delivery is claimed from this static candidate.']},
        'limits':[
            'The write list is a concrete object-relative trace, not an exhaustive proof excluding every possible aliased write in the image.',
            'Known setter and clear paths do not establish atomicity, delivery order or number of reports under concurrency.',
            'Native return numbers are not claimed as observed WX error statuses.',
            'No EB traffic, state forcing, device activation, app modifications or builds were performed.'
        ],
        'regions':regions,
    }
    verification = {'source_sha256':SOURCE_SHA256,'byte_anchors':len(ANCHORS),'branch_targets':len(CALLS),'words':len(WORDS),'strings':len(STRINGS),'selector_entries':len(dispatch),'bounded_regions':len(REGIONS),'all_passed':True}
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'hint-evidence.json').write_text(json.dumps(evidence,indent=2)+'\n')
    (a.out/'verification.json').write_text(json.dumps(verification,indent=2)+'\n')
    if a.disassemble:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN,CS_MODE_MCLASS
        md = Cs(CS_ARCH_ARM,CS_MODE_THUMB|CS_MODE_LITTLE_ENDIAN|CS_MODE_MCLASS)
        lines=['Pinned RTPF SHA-256: '+SOURCE_SHA256,'Only selected instruction ranges are disassembled; dispatch words and debug strings are data.','']
        for rid,label,start,end in REGIONS:
            lines.append(f'{rid} {label}: {start:#x}..{end:#x}')
            for i in md.disasm(b[start:end],start):
                lines.append(f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:12} {i.op_str}')
            lines.append('')
        for k,v in dispatch.items():lines.append(k+': '+json.dumps(v,sort_keys=True))
        for at,s in STRINGS.items():lines.append(f'String {at:#x}: {s}')
        (a.out/'bounded-proof.txt').write_text('\n'.join(lines)+'\n')
    print(json.dumps(verification,indent=2))

if __name__ == '__main__':
    main()
