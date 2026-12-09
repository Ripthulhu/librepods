#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the pinned Tahoe USB capture and summarize transport metadata only.

No device/network access, no firmware execution. Does not export Bluetooth
addresses, keys, encoded audio, HID samples or complete captured packets.
The pcapng/USB/ACL reassembly follows the earlier independent capture audit.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

SHA256 = '7399ceda2b62d7224ffdc2462bd5534d1ec84afe05d5297aaa9909ec787123d2'
BYTES = 3337232


def require(condition, message):
    if not condition:
        raise ValueError(message)


def packets(raw):
    offset = 0
    frame = 0
    while offset < len(raw):
        require(offset + 12 <= len(raw), 'short block')
        kind, length = struct.unpack_from('<II', raw, offset)
        require(length >= 12 and length % 4 == 0 and offset + length <= len(raw),
                'bad block length')
        require(struct.unpack_from('<I', raw, offset + length - 4)[0] == length,
                'mismatched block trailer')
        if kind == 1:
            require(struct.unpack_from('<H', raw, offset + 8)[0] == 220,
                    'expected USB Linux mmap link type')
        if kind == 6:
            frame += 1
            interface, high, low, captured, original = struct.unpack_from('<IIIII', raw, offset + 8)
            require(interface == 0 and captured == original, 'unexpected/truncated interface packet')
            require(28 + captured <= length - 4, 'packet outside block')
            packet = raw[offset + 28:offset + 28 + captured]
            require(len(packet) >= 64, 'short USB metadata')
            yield frame, packet
        offset += length


def l2cap(raw):
    pending = {}
    for frame, packet in packets(raw):
        event, transfer, endpoint = packet[8:11]
        if transfer != 3 or (event, endpoint) not in ((ord('S'), 2), (ord('C'), 0x82)):
            continue
        data = packet[64:]
        if not data:
            continue
        require(len(data) >= 4, 'short ACL header')
        flags, size = struct.unpack_from('<HH', data)
        require(len(data) == size + 4, 'ACL length mismatch')
        handle, boundary = flags & 0xfff, (flags >> 12) & 3
        direction = 'out' if endpoint == 2 else 'in'
        key = (handle, direction)
        if boundary in (0, 2):
            require(size >= 4, 'short L2CAP header')
            require(key not in pending, 'new start replaced an incomplete SDU')
            length, cid = struct.unpack_from('<HH', data, 4)
            pending[key] = [frame, cid, length, bytearray(data[8:])]
        elif boundary == 1:
            require(key in pending, 'orphan ACL continuation')
            pending[key][3].extend(data[4:])
        else:
            raise ValueError('unsupported ACL boundary')
        first, cid, expected, body = pending[key]
        require(len(body) <= expected, 'SDU overrun')
        if len(body) == expected:
            del pending[key]
            yield first, frame, direction, cid, bytes(body)
    require(not pending, 'capture ends with an incomplete ACL SDU')


def summarize(raw):
    rows = list(l2cap(raw))
    by_frame = {row[0]: row for row in rows}
    request, response = by_frame[2519], by_frame[2560]
    require(request[2:4] == ('out', 1) and response[2:4] == ('in', 1),
            'wrong signaling directions')
    rq, rs = request[4], response[4]
    require(len(rq) == 8 and rq[0] == 2 and struct.unpack_from('<H', rq, 2)[0] == 4,
            'wrong connection request')
    psm, host_cid = struct.unpack_from('<HH', rq, 4)
    require(len(rs) == 12 and rs[0] == 3 and rs[1] == rq[1], 'wrong connection response')
    require(struct.unpack_from('<H', rs, 2)[0] == 8, 'response size')
    remote_cid, returned_source, result, status = struct.unpack_from('<HHHH', rs, 4)
    require((psm, host_cid, remote_cid, returned_source, result, status) ==
            (0x1001, 0x080a, 0x0e0a, 0x080a, 0, 0), 'AACP connection setup changed')

    opcodes, selectors = Counter(), Counter()
    selected_frames = []
    non_type4_service4 = 0
    for frame, end, direction, cid, body in rows:
        if cid != (host_cid if direction == 'in' else remote_cid):
            continue
        if not body.startswith(bytes.fromhex('04000400')):
            non_type4_service4 += 1
            continue
        require(len(body) >= 6, 'short AACP opcode')
        opcode = struct.unpack_from('<H', body, 4)[0]
        opcodes[(direction, opcode)] += 1
        if opcode == 0x17:
            require(len(body) >= 12, 'short RTBuddy envelope')
            selector, length = struct.unpack_from('<IH', body, 6)
            require(len(body) == length + 12, 'RTBuddy body length mismatch')
            selectors[(direction, selector)] += 1
            if frame in (2929, 2933, 3132):
                selected_frames.append({'packaged_frame': frame, 'end_frame': end,
                                        'direction': direction, 'selector': hex(selector),
                                        'body_bytes': length})
    expected = Counter({('out', 0x800): 1, ('out', 0x100000): 11, ('in', 0x100000): 1073})
    require(selectors == expected, 'unexpected selector inventory')
    require(opcodes[('in', 0x50)] == opcodes[('out', 0x50)] == 0, 'unexpected PERF_STATS')
    return {
        'capture_sha256': SHA256, 'capture_bytes': len(raw),
        'capture_provenance': 'Supplied Tahoe 26.7.3 / 25G342 and AirPods Pro 3 / 9B47 session; not an iPhone capture',
        'packet_numbering': 'Packaged pcapng frame numbers',
        'l2cap': {'psm': '0x1001', 'host_cid': '0x080a', 'remote_cid': '0x0e0a',
                  'request_frame': 2519, 'successful_response_frame': 2560,
                  'cids_are_session_local': True},
        'aacp_opcode_counts': [{'direction': d, 'opcode': hex(o), 'count': n}
                               for (d, o), n in sorted(opcodes.items())],
        'rtbuddy_selector_counts': [{'direction': d, 'selector': hex(s), 'count': n}
                                    for (d, s), n in sorted(selectors.items())],
        'representative_envelopes': selected_frames,
        'type4_service4_perf_stats_count': 0,
        'controller_tunnel_selector_08_or_10_count': 0,
        'accessory_logging_selector_0400_count': 0,
        'non_type4_service4_sdu_count': non_type4_service4,
        'limitations': [
            'A single supplied Mac session cannot establish all normal iPhone behavior.',
            'No observed controller-tunnel request or response; this does not prove that the route is unavailable.',
            'Normal WX traffic is a different selector from the controller tunnel.',
            'Absence of opcode 0x50 says nothing about telemetry on other routes.',
        ],
        'device_requests_sent': 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(Path(__file__).resolve().parent):
        parser.error('--out must be outside this evidence package')
    raw = args.capture.read_bytes()
    require(len(raw) == BYTES and hashlib.sha256(raw).hexdigest() == SHA256, 'wrong capture')
    result = summarize(raw)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'capture-evidence.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({'all_passed': True,
                      'rtbuddy_selector_counts': result['rtbuddy_selector_counts'],
                      'perf_stats_count': 0, 'controller_tunnel_count': 0,
                      'accessory_logging_count': 0,
                      'device_requests_sent': 0}, indent=2))


if __name__ == '__main__':
    main()
