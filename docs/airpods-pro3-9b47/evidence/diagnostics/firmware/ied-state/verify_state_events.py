#!/usr/bin/env python3
"""Verify the bounded 9B47 IED Input2 state-event producer and captured reports.

No device traffic and no app modifications. Without --disassemble, stdlib only.
With --disassemble, uses Capstone solely for the explicitly listed code ranges.
The saved byte anchors and source hash pin the manual register/call-chain trace;
passing this script is not a substitute for that analysis.
"""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import struct

FIRMWARE_SHA = '5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb'
DESCRIPTOR_HEX = '0600ff0937a101850105200a0e0395017520b1020600ff0925a1010600ff092585027630058102c0c0'
STATE_NAMES = ['DISABLED', 'IN_EAR', 'IN_EAR_DETECT', 'TABLETOP', 'IN_CASE_LID_CLOSED',
               'IN_CASE_LID_OPEN', 'OFF_EAR', 'POCKET', 'IN_EAR_MAYBE', 'IN_EAR_TWO_LEDS']
REGIONS = [
    ('Optical input current/previous-state comparison', 0x2744, 0x2764),
    ('Algorithm input return', 0x2918, 0x2922),
    ('Worker timestamp and prior-state capture', 0x3cc0, 0x3cf8),
    ('Input dispatch and emission guard', 0x3d62, 0x3da6),
    ('Event producer call', 0x3dee, 0x3e10),
    ('State-hint clear after processing', 0x3ecc, 0x3ed6),
    ('Complete state-event producer', 0x428c, 0x4392),
    ('D9 reads the same state byte', 0x4d88, 0x4d9e),
    ('Concrete provider clock adapter', 0x22284, 0x2228a),
    ('Unconditional input publication using header length plus12', 0x222d0, 0x22304),
    ('Second publication adapter invokes vtable+0x30 first', 0x22324, 0x22340),
    ('Input-type bit gate and native publication', 0x223b8, 0x223d0),
    ('Native input sender preserves pointer and length', 0x158ec, 0x158fe),
    ('Worker clock-interface dispatch helper', 0x2ec64, 0x2ec6c),
    ('Concrete clock object dispatch', 0x2ef48, 0x2ef4e),
    ('Type-gated native send helper', 0x2f4d8, 0x2f4e0),
    ('First publication vtable+0x28 helper', 0x2f5ae, 0x2f5b6),
    ('Second publication register helper', 0x2f798, 0x2f7a0),
]
ANCHORS = {
    0x2744: '9af808009af80910b1eb000918bf4ff00109',
    0x2918: '4846',
    0x3d88: '2069ddf808a0b8f1000f02d1817a002952d0',
    0x3ecc: '2069817a09b100218172',
    0x4296: '814600691c46924690f80880857a',
    0x42c4: 'b8f1010f00950cd0b8f1080f4ff0010b09d0b8f1030f14bf4ff0020b4ff0030b01e04ff0010b',
    0x42ea: 'a7f1c300002190221730',
    0x4316: 'a7f1c3044fea1a6307f8ae8c07f8afbc',
    0x4358: '07f8ad0c102007f8c00c012007f8c10c042007f8c20c022007f8c30c',
    0x4380: '1c220168cb6a21469847',
    0x4d88: '22480069007a',
    0x222dc: 'c87809230c4600f10c0501202a46',
    0x22332: '036b20469847',
    0x223be: '4978406ac840c0070dd092b20120',
    0x2f4d8: '21460123',
}
CALLS = [
    (0x3cd6, 0x2ec64), (0x3df4, 0x428c), (0x42f4, 0x5f0),
    (0x4378, 0x2f5ae), (0x22286, 0x2ef48), (0x222ea, 0x158ec),
    (0x2232e, 0x2f798), (0x223cc, 0x2f4d8), (0x2f4dc, 0x158ec),
]
WORDS = {
    0x31d40: 0x22285, 0x31d58: 0x222d1,
    0x31d5c: 0x22325, 0x31d60: 0x223b9,
    0x39310: 0x31d30, 0x2228c: 0x20a00700,
    0x439c: 0x30e10, 0x43a0: 0x3491a,
}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def branch_target(b, at):
    hi,lo = struct.unpack_from('<HH', b, at)
    assert hi & 0xf800 == 0xf000 and lo & 0xd000 in (0x9000, 0xd000)
    s = (hi >> 10) & 1
    j1,j2 = (lo >> 13) & 1, (lo >> 11) & 1
    value = (s << 24) | ((1 ^ (j1 ^ s)) << 23) | ((1 ^ (j2 ^ s)) << 22) | ((hi & 1023) << 12) | ((lo & 2047) << 1)
    if s:
        value -= 1 << 25
    return at + 4 + value

def input_layout(descriptor):
    """Independent short-item HID accounting for this small descriptor."""
    at = size = count = rid = 0
    bits = collections.Counter()
    while at < len(descriptor):
        tag = descriptor[at]
        assert tag != 0xfe
        n = (0, 1, 2, 4)[tag & 3]
        value = int.from_bytes(descriptor[at + 1:at + 1 + n], 'little')
        kind = tag & 0xfc
        at += 1 + n
        if kind == 0x74:
            size = value
        elif kind == 0x94:
            count = value
        elif kind == 0x84:
            rid = value
        elif kind == 0x80:
            bits[rid] += size * count
    return {rid: (n + 7) // 8 + int(rid != 0) for rid,n in bits.items()}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--firmware', type=Path, required=True)
    p.add_argument('--capture-statistics', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--disassemble', action='store_true')
    a = p.parse_args()
    b = a.firmware.read_bytes()
    assert len(b) == 238176 and sha(b) == FIRMWARE_SHA
    for at, h in ANCHORS.items():
        expected = bytes.fromhex(h)
        assert b[at:at + len(expected)] == expected, ('byte anchor', hex(at), b[at:at + len(expected)].hex())
    for at,target in CALLS:
        assert branch_target(b, at) == target, ('branch', hex(at))
    for at,value in WORDS.items():
        assert struct.unpack_from('<I', b, at)[0] == value, ('word', hex(at))
    for i,name in enumerate(STATE_NAMES):
        at = struct.unpack_from('<I', b, 0x30e10 + 4 * i)[0]
        assert b[at:b.index(0,at)].decode('ascii') == name
    state_string = b[0x3491a:b.index(0,0x3491a)].decode('ascii')
    assert state_string == '[IED] SpockEngineCore::_state = %d %s, ::_stateHint = %d'
    descriptor = bytes.fromhex(DESCRIPTOR_HEX)
    assert b[0x31cd8:0x31cd8 + len(descriptor)] == descriptor
    assert input_layout(descriptor) == {2:167}
    statistics_bytes = a.capture_statistics.read_bytes()
    statistics = json.loads(statistics_bytes)
    counts = collections.Counter()
    events = []
    for item in statistics['ied_input2_reports']:
        report = bytes.fromhex(item['report_hex'])
        assert len(report) == 28 and report[:4].hex() == '02040110'
        assert report[3] + 12 == len(report)
        time1,time2 = struct.unpack_from('<QQ', report, 4)
        assert time1 == time2
        group,state,hint = report[20:23]
        assert state < len(STATE_NAMES)
        assert group == (1 if state in (1,8) else 3 if state == 3 else 2)
        assert report[23:] == bytes(5)
        counts[STATE_NAMES[state]] += 1
        events.append({k:item[k] for k in ('seq','session_seconds','raw_packet','service',
            'provider_generation','connection_id','location_id','report_hex')} | {
            'header_timestamp_u64': time1, 'body_timestamp_u64': time2,
            'state_group_u8': group, 'algorithm_state_u8': state,
            'algorithm_state_name': STATE_NAMES[state], 'state_hint_u8': hint,
            'padding23_27_zero': True,
        })
    assert len(events) == 14 and all(e['state_hint_u8'] == 0 for e in events)
    result = {
        'scope': 'bounded static trace, independently checked against14 captured native reports',
        'firmware': {'bytes': len(b), 'sha256': sha(b)},
        'capture_statistics_sha256': sha(statistics_bytes),
        'producer_file_offset': '0x428c', 'caller_file_offset': '0x3df4',
        'descriptor_declared_input2_bytes': 167, 'producer_sent_bytes': 28,
        'state_hint_string_receipt': {'file_offset': '0x3491a', 'text': state_string},
        'layout': [
            {'offset':0,'bytes':1,'meaning':'HID report ID2'},
            {'offset':1,'bytes':1,'meaning':'internal message type4'},
            {'offset':2,'bytes':1,'meaning':'internal version1'},
            {'offset':3,'bytes':1,'meaning':'internal body length16'},
            {'offset':4,'bytes':8,'meaning':'u64 little-endian engine clock value'},
            {'offset':12,'bytes':8,'meaning':'duplicate u64 little-endian engine clock value'},
            {'offset':20,'bytes':1,'meaning':'firmware grouping: states1/8 ->1, state3 ->3, otherwise2'},
            {'offset':21,'bytes':1,'meaning':'algorithm state, same object+8 as GETD9'},
            {'offset':22,'bytes':1,'meaning':'stateHint from algorithm object+0x0a; not padding'},
            {'offset':23,'bytes':5,'meaning':'zero padding in this producer'},
        ],
        'state_names': dict(enumerate(STATE_NAMES)), 'state_counts': dict(counts), 'events': events,
        'trigger': 'After an algorithm input: nonzero return OR nonzero stateHint. The normal optical path returns a current/previous state-change bool. Hint is cleared after processing. Not a periodic stream on the traced path.',
        'clock': {'source':'worker clock interface through0x2ec64, concrete IED provider0x22284',
                  'epoch_established':False, 'physical_unit_established':False,
                  'cross_reconnect_continuity_established':False},
        'routing': [
            'producer0x4378 ->helper0x2f5ae ->vtable+0x28=0x222d0',
            '0x222d0 computes report[3]+12 and native-sends service1 flags9 via0x158ec; also publishes internal service',
            'producer0x4388 ->vtable+0x2c=0x22324 with literal length28',
            '0x22324 first invokes vtable+0x30=0x223b8; type-bit-gated native service1 flags1 via0x2f4d8 ->0x158ec',
            'native service1 is IED; captured WX service7 is a dynamic route, not a universal service ID',
        ],
        'physical_scope': statistics['user_reported_physical_context'],
        'limitations': [
            'State is the firmware classifier output, not proof of a physical removal or reinsertion.',
            'The meaning of nonzero stateHint values is not determined by this pass.',
            'State-group1 combines IN_EAR and IN_EAR_MAYBE; group2 combines multiple different states.',
            'The descriptor is a declared167-byte shape; this trace does not relabel it a maximum.',
            'Do not pad 28-byte messages to167 or decode arbitrary Input2 bodies as this subtype.',
            'Clock ticks have no proven unit or epoch in this bounded trace.',
        ],
        'verification': {'byte_anchors':len(ANCHORS),'branch_targets':len(CALLS),'words':len(WORDS),
                         'state_strings':len(STATE_NAMES),'captured_reports':len(events),'all_passed':True},
    }
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out / 'state-event-evidence.json').write_text(json.dumps(result,indent=2) + '\n')
    if a.disassemble:
        from capstone import Cs,CS_ARCH_ARM,CS_MODE_THUMB,CS_MODE_LITTLE_ENDIAN
        md = Cs(CS_ARCH_ARM,CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
        with (a.out / 'bounded-proof.txt').open('w') as f:
            f.write('RTPF SHA256 ' + FIRMWARE_SHA + '\nOffsets are file offsets; data ranges are not disassembled.\n')
            for label,start,end in REGIONS:
                f.write(f'\n{label}: {start:#x}..{end:#x}\n')
                decoded = list(md.disasm(b[start:end],start))
                assert sum(len(i.bytes) for i in decoded) == end-start, label
                for i in decoded:
                    f.write(f'{i.address:08x} {i.bytes.hex():10} {i.mnemonic:12} {i.op_str}\n')
            f.write('\nConcrete IED vtable pointer words (data):\n')
            for at in (0x31d40,0x31d58,0x31d5c,0x31d60,0x39310):
                f.write(f'{at:08x}: {struct.unpack_from("<I",b,at)[0]:08x}\n')
            f.write('\nIED descriptor at0x31cd8: ' + descriptor.hex() + '\n')
            f.write('\nDebug string at0x3491a: ' + state_string + '\n')
    print(json.dumps(result['verification']))

if __name__ == '__main__':
    main()
