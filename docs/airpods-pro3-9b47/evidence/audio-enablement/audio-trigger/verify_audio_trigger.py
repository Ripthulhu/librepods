#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 audio-quality stream-stop report evidence.

Standard library only. This reads the supplied image without executing it.
It checks identity, bounded code/data hashes, literal pointers and direct Thumb
branches, then independently decodes the relevant state/action/event tables.
The table model checks the documented static path; it is not firmware emulation
and does not establish that a native 0x00110001 record occurred on hardware.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

if not __debug__:
    raise SystemExit('Run this evidence verifier without Python -O or -OO.')

HERE = Path(__file__).resolve().parent
IMAGE_SIZE = 2546848
IMAGE_SHA256 = '576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd'


def require(ok, label):
    if not ok:
        raise ValueError(f'verification failed: {label}')


def direct_thumb_target(data, offset):
    h1, h2 = struct.unpack_from('<HH', data, offset)
    require(h1 & 0xf800 == 0xf000, f'not Thumb BL/B.W at {offset:#x}')
    require(h2 & 0xd000 in (0x9000, 0xd000), f'not BL/B.W at {offset:#x}')
    sign = (h1 >> 10) & 1
    j1, j2 = (h2 >> 13) & 1, (h2 >> 11) & 1
    distance = ((sign << 24) | ((1 ^ (j1 ^ sign)) << 23)
                | ((1 ^ (j2 ^ sign)) << 22) | ((h1 & 0x3ff) << 12)
                | ((h2 & 0x7ff) << 1))
    if sign:
        distance -= 1 << 25
    return offset + 4 + distance


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence package')
    data = args.rkof.read_bytes()
    require(len(data) == IMAGE_SIZE, 'RKOF size')
    require(hashlib.sha256(data).hexdigest() == IMAGE_SHA256, 'RKOF SHA256')
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    require(spec['images']['rkof'] == {'bytes': IMAGE_SIZE, 'sha256': IMAGE_SHA256}, 'spec identity')
    for row in spec['regions'] + spec['data_regions']:
        a, z = int(row['start'], 0), int(row['end_exclusive'], 0)
        require(0 <= a < z <= len(data), row['label'] + ' bounds')
        require(hashlib.sha256(data[a:z]).hexdigest() == row['sha256'], row['label'])
    for row in spec['literal_words']:
        require(struct.unpack_from('<I', data, int(row['offset'], 0))[0] == int(row['value'], 0), str(row))
    for row in spec['direct_branches']:
        require(direct_thumb_target(data, int(row['offset'], 0)) == int(row['target'], 0), str(row))

    u32 = lambda p: struct.unpack_from('<I', data, p)[0]
    u16 = lambda p: struct.unpack_from('<H', data, p)[0]
    tbh = lambda base, ix: base + 2 * u16(base + 2 * ix)
    tbb = lambda base, ix: base + 2 * data[base + ix]
    def state(base, ix):
        a = base + 8 * ix
        return {'state': ix, 'first_transition':u16(a),
                'entry_action': data[a+2], 'exit_action': data[a+3],
                'parent':data[a+4], 'default_child':data[a+5],
                'depth':data[a+6], 'transition_count':data[a+7]}
    def transition(base, ix):
        return tuple(data[base + 3*ix:base + 3*ix+3])
    def rows(base, row):
        return [transition(base,i) for i in range(row['first_transition'],
                         row['first_transition'] + row['transition_count'])]

    # Installed shared-stream dispatch and both relevant class methods.
    require(tuple(u32(0x23b308 + 4*i) for i in range(3)) ==
            (0x23b0dc, 0x23b224, 0x115e85), 'stream descriptor')
    require(u32(0x237d6c + 0x14) == 0x103ae1, 'A2DP stream type method')
    require(u32(0x238090 + 0x14) == 0x104e25, 'HFP stream type method')
    require(u32(0x237d6c + 0x80) == 0x103c79, 'A2DP snapshot method')
    require(u32(0x238090 + 0x80) == 0x104f59, 'HFP snapshot method')
    require(u32(0x238ac4) == 0x10a899, 'metrics request-interface method')
    require(u32(0x10a8b8) == 0x10a8bd, 'queued snapshot callback')
    require(u32(0x237d6c + 0x7c) == u32(0x238090 + 0x7c) == 0x104391,
            'both stream terminal methods emit ST5')

    s29, s31, s40 = (state(0x23b0dc,i) for i in (29,31,40))
    require(s29['entry_action'] == 31 and s29['default_child'] == 30,
            'stop branch entry and initial child')
    require(tbh(0x115e96,31) == 0x115f9c, 'ST4 entry action')
    require(s31['entry_action'] == 33 and s31['parent'] == 29,
            'snapshot is stop-branch child')
    require(rows(0x23b224,s31) == [(255,0x21,32)], 'snapshot waits for completion low byte')
    require(tbh(0x115e96,33) == 0x116104, 'snapshot action dispatch')
    require(s40['entry_action'] == 39 and tbh(0x115e96,39) == 0x115f6c,
            'terminal state action dispatch')
    # Normal teardown continuations after the snapshot (asynchronous stages).
    for ix, expected in {
        63:(255,34,33), 64:(255,17,34), 65:(255,18,35),
        66:(255,35,35), 67:(255,14,36), 68:(255,15,37),
        69:(255,36,37), 70:(255,10,38), 71:(255,11,39),
        72:(255,37,39), 73:(255,8,40), 74:(255,38,40),
    }.items():
        require(transition(0x23b224,ix) == expected, f'post-snapshot teardown transition {ix}')

    # Lifecycle records: start-completed ST2 resets 72 bytes; ST4 finalizes
    # duration; ST5 is the later teardown-completed notification.
    require(tbb(0xff0b8,2-2) == 0xff0c0, 'ST2 metrics reset branch')
    require(tbb(0xff0b8,4-2) == 0xff19c, 'ST4 metrics finish branch')
    require(tbb(0x10eda0,5) == 0x10edb8, 'ST5 callback branch')
    app_events = {'a2dp':u32(0x238f70 + 2*4), 'hfp':u32(0x238f70 + 1*4)}
    require(app_events == {'a2dp':5,'hfp':9}, 'ST5 type-specific app events')
    require(tbb(0x8f9dc,5) == 0x8fa76, 'A2DP stopped receiver branch')
    require(tbb(0x8f9dc,9) == 0x8fa8e, 'HFP stopped receiver branch')

    # The registered app receiver is an initialized DATA function pointer.
    segment = struct.unpack_from('<IIIIII8s',data,0x26dc60)
    require(segment == (0x20000000,0,0x260000,0xdc28,0x11a220,0,b'__DATA\0\0'),
            'initialized DATA mapping')
    callback_ram = 0x2000bea8 + 0x40
    callback_file = segment[2] + callback_ram - segment[0]
    require(callback_file == 0x26bee8 and u32(callback_file) == 0x8f989,
            'initialized app callback')

    # Normal manager routes event 0x0c to action 6. State 2 has a distinct
    # handler; do not broaden the result to every manager state.
    require(tuple(u32(0x23403c + 4*i) for i in range(3)) ==
            (0x233664,0x233904,0xf1df5), 'manager descriptor')
    require(tbh(0xf1e0e,6) == 0xf2622, 'manager stopped-forward action')
    require((6,12,255) in rows(0x233904,state(0x233664,8)), 'manager state8 event0c')
    require((6,12,255) in rows(0x233904,state(0x233664,1)), 'manager parent state1 event0c')
    require((14,12,255) in rows(0x233904,state(0x233664,2)), 'distinct manager-state2 handler')
    require(tuple(u32(0x233650 + 4*i) for i in range(3)) ==
            (0x233564,0x2335ec,0xf19d1), 'link descriptor')
    l14, l16 = state(0x233564,14), state(0x233564,16)
    require((255,9,16) in rows(0x2335ec,l14), 'link stopped-completion transition')
    require((255,8,16) in rows(0x2335ec,l14), 'alternate terminal transition retained')
    require(l16['entry_action'] == 14 and tbh(0xf19e6,14) == 0xf1a22,
            'link terminal report action')
    subtypes = list(data[0x22f430:0x22f436])
    require(subtypes == [0x15,0x17,0x16,0,0x19,0x18], 'link type report subtype table')
    require([i for i in range(256) if (i|2)==0x17] == [0x15,0x17],
            'assembler accepts exactly these two AS subtypes')

    # Selected opcodes pin what table targets actually do, beyond hash matches.
    anchors = [
      (0x103ae0,'02207047','A2DP type 2'), (0x104e24,'01207047','HFP type 1'),
      (0x115fa8,'0421','ST4 event'), (0x116106,'d0f880c0','snapshot vtable+80'),
      (0x10a918,'40f22110','snapshot completion121'),
      (0x1043a2,'0521','ST5 event'), (0x1044ba,'45f25430','ST5354 namespace'),
      (0x807d6,'0979','message low byte at+4'),
      (0xff0d0,'4822','metrics clear72'), (0xff0ce,'0021','metrics clear zero'),
      (0xff0a0,'0228','metrics type2 accepted'), (0xff0a8,'0128','metrics type1 accepted'),
      (0x1cd678,'4ff48670','manager message10c'),
      (0x1d1cda,'0020','A2DP linktype0'), (0x8fac8,'0120','HFP linktype1'),
      (0xf2642,'0222','forward stage2'),
      (0x9efa0,'e18f','link current streamID'), (0x9efa2,'8845','require matching streamID'),
      (0x1cd44e,'40f20910','link completion109'),
      (0xf1a34,'3720','allowed link types mask37'),
      (0xa099a,'44f25310','AS4153 namespace'),
      (0x8fe94,'41f00201','assembler subtype OR2'), (0x8fe98,'1729','assembler subtype comparison'),
    ]
    for at, val, name in anchors:
        raw=bytes.fromhex(val)
        require(data[at:at+len(raw)] == raw, name)

    for row in spec['derived']['stream_states']:
        require(state(0x23b0dc,row['state']) == row, 'interpreted stream state')
    for row in spec['derived']['link_states']:
        require(state(0x233564,row['state']) == row, 'interpreted link state')

    result = {
        'verified':True, 'images':spec['images'],
        'code_regions':len(spec['regions']), 'data_regions':len(spec['data_regions']),
        'literal_words':len(spec['literal_words']), 'direct_thumb_branches':len(spec['direct_branches']),
        'semantic_instruction_anchors':len(anchors),
        'snapshot_state':31, 'snapshot_entry_action':33,
        'snapshot_completion_message':'0x121', 'snapshot_completion_next_state':32,
        'stream_terminal_state':40, 'stream_terminal_event':{'namespace':'0x5354','value':5},
        'link_report_state':16, 'link_report_entry_action':14,
        'routes':spec['derived']['stream_stop_completion'],
        'other_terminal_event_low_byte':8,
        'normal_stop_path_collects_before_report':True,
        'all_possible_report_paths_proved_fresh':False,
        'host_activation_command_identified_here':False,
        'periodic_quality_export_identified_here':False,
        'game_mode_only_gate_in_reviewed_lifecycle_blocks':False,
        'live_native_0x00110001_record_proved_here':False,
        'firmware_executed':False, 'hardware_requests':0,
        'output_inside_package_rejected':True,
    }
    if args.out:
        args.out.mkdir(parents=True,exist_ok=True)
        (args.out/'verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__ == '__main__':
    main()
