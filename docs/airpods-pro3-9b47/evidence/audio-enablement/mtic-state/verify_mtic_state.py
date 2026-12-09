#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only verification of 9B47 native metrics initialization and queue gates.

Uses only Python's standard library. It does not execute the firmware, send
commands, create audio reports, or prove a live peer passed an upstream gate.
The small state-table model is source-derived, not a firmware emulator.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

if not __debug__:
    raise SystemExit('Run verification without Python -O or -OO.')

HERE = Path(__file__).resolve().parent
RKOF_SIZE = 2546848
RKOF_SHA = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def signed(value, bits):
    return value - (1 << bits) if value & (1 << (bits - 1)) else value


def thumb_direct_target(data, offset):
    """Decode only the direct Thumb branch forms present in the bounded proof."""
    a = struct.unpack_from('<H', data, offset)[0]
    if a & 0xf000 == 0xd000 and (a >> 8) & 15 < 14:
        return offset + 4 + signed(a & 255, 8) * 2
    if a & 0xf800 == 0xe000:
        return offset + 4 + signed(a & 0x7ff, 11) * 2
    if a & 0xf500 == 0xb100:
        return offset + 4 + ((a >> 9) & 1) * 64 + ((a >> 3) & 31) * 2
    b = struct.unpack_from('<H', data, offset + 2)[0]
    require(a & 0xf800 == 0xf000, f'unsupported branch at {offset:#x}')
    s, j1, j2 = (a >> 10) & 1, (b >> 13) & 1, (b >> 11) & 1
    if b & 0xd000 in (0x9000, 0xd000):
        delta = ((s << 24) | ((1 ^ (j1 ^ s)) << 23) |
                 ((1 ^ (j2 ^ s)) << 22) | ((a & 0x3ff) << 12) |
                 ((b & 0x7ff) << 1))
        return offset + 4 + signed(delta, 25)
    require(b & 0xd000 == 0x8000, f'unsupported wide branch at {offset:#x}')
    require((a >> 6) & 15 < 14, f'not a conditional B.W at {offset:#x}')
    delta = ((s << 20) | (j2 << 19) | (j1 << 18) |
             ((a & 63) << 12) | ((b & 0x7ff) << 1))
    return offset + 4 + signed(delta, 21)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence package')
    data = args.rkof.read_bytes()
    require(len(data) == RKOF_SIZE, 'wrong RKOF length')
    require(hashlib.sha256(data).hexdigest() == RKOF_SHA, 'wrong RKOF identity')
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    require(spec['image'] == {'bytes': RKOF_SIZE, 'sha256': RKOF_SHA}, 'spec image mismatch')
    for row in spec['regions']:
        a, z = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(0 <= a < z <= len(data), row['label'])
        require(hashlib.sha256(data[a:z]).hexdigest() == row['sha256'], row['label'])
    for row in spec['anchors']:
        at, value = int(row['offset'], 0), bytes.fromhex(row['hex'])
        require(data[at:at + len(value)] == value, row['label'])
    for row in spec['words']:
        actual = struct.unpack_from('<I', data, int(row['offset'], 0))[0]
        require(actual == int(row['value'], 0), row['label'])
    for row in spec['strings']:
        at, value = int(row['offset'], 0), row['value'].encode() + b'\0'
        require(data[at:at + len(value)] == value, row['value'])
    for row in spec['direct_branches']:
        require(thumb_direct_target(data, int(row['offset'], 0)) == int(row['target'], 0), row)

    # Actual native logger descriptor, state rows, and three-byte transitions.
    state_base, transition_base, handler = struct.unpack_from('<III', data, 0x23641c)
    require((state_base, transition_base, handler) == (0x2363bc, 0x2363f4, 0xf89b5),
            'wrong native metrics state machine')
    states = []
    for i in range(7):
        start, entry, leave, parent, default, depth, count = struct.unpack_from(
            '<H6B', data, state_base + i * 8)
        states.append({'start': start, 'entry': entry, 'leave': leave,
                       'parent': parent, 'default': default, 'depth': depth, 'count': count})
    transitions = [list(data[transition_base + i * 3:transition_base + i * 3 + 3])
                   for i in range(13)]
    require(states == spec['state_machine']['states'], 'state-row interpretation differs')
    require(transitions == spec['state_machine']['transitions'], 'transition interpretation differs')

    def lookup(state, event):
        seen = set()
        while state != 255:
            require(state not in seen and 0 <= state < len(states), 'bad parent chain')
            seen.add(state)
            row = states[state]
            for index in range(row['start'], row['start'] + row['count']):
                action, candidate, target = transitions[index]
                if candidate == event:
                    return {'action': action, 'target': target, 'transition': index}
            state = row['parent']
        return None

    expected_actions = [0xf89d0, 0xf8a46, 0xf8a04, 0xf8a22, 0xf89e0, 0xf8a76, 0xf8ab8]
    actual_actions = [0xf89c8 + data[0xf89c8 + i] * 2 for i in range(7)]
    require(actual_actions == expected_actions, 'TBB action dispatch differs')
    require(states[4]['entry'] == 4 and states[5]['entry'] == 5, 'entry actions differ')
    require(lookup(4, 0x105 & 255) == {'action': 255, 'target': 4, 'transition': 8},
            'solicitation event is not the documented self-transition')
    require(lookup(4, 0x103 & 255) == {'action': 255, 'target': 4, 'transition': 6},
            'enqueue notification is not the documented self-transition')
    require(lookup(4, 0x104 & 255) == {'action': 255, 'target': 5, 'transition': 7},
            'pending-data event does not reach send state')
    accepted = [i for i in range(7) if lookup(i, 5)]
    require(accepted == [4], 'event 5 has an unexpected state match')
    require(struct.unpack_from('<I', data, 0x242e34 + 0x38)[0] == 0xee9ed, 'readiness slot')
    require(struct.unpack_from('<I', data, 0x242e34 + 0x40)[0] == 0xeea2d, 'offer slot')

    result = {
        'verified': True,
        'image': spec['image'],
        'bounded_regions': len(spec['regions']),
        'instruction_anchors': len(spec['anchors']),
        'pointer_words': len(spec['words']),
        'source_strings': len(spec['strings']),
        'direct_branches': len(spec['direct_branches']),
        'state_rows': len(states),
        'transition_rows': len(transitions),
        'initialization_flag_runtime_address': '0x200cdb60',
        'initialization_complete_store': '0x16d846',
        'enqueue_event': '0x103',
        'solicitation_event': '0x105',
        'solicitation_event_byte': 5,
        'solicitation_matching_numeric_states': accepted,
        'pending_data_event': '0x104',
        'queued_data_retry_chain': ['state 4 entry action 4', 'pending count +0x8e',
                                   'event 0x104', 'state 5 entry action 5',
                                   'adapter readiness +0x38', 'no active offer +0x130',
                                   'queued-entry extraction', 'adapter offer +0x40'],
        'upstream_audio_generation_enabled_proven_here': False,
        'internal_transport_tokens_named_here': False,
        'hardware_requests': 0,
        'firmware_executed': False,
        'state_model_is_source_derived_not_emulation': True,
        'output_inside_package_rejected': True,
        'optimized_python_rejected': True,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
