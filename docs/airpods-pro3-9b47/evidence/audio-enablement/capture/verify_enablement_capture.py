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


def uarp(data, endpoint=0, depth=0):
    require(len(data) >= 6 and depth <= 1, 'short or nested UARP header')
    kind, length, sequence = struct.unpack_from('>HHH', data)
    body = data[6:]
    require(length == len(body), 'UARP body length')
    if kind == 0x1b:
        require(depth == 0 and len(body) >= 8, 'downstream UARP envelope')
        return uarp(body[2:], int.from_bytes(body[:2], 'big'), depth + 1)
    return endpoint, kind, sequence, body


def tlvs(data, offset, length):
    end = offset + length
    require(0 <= offset <= end <= len(data), 'TLV section bounds')
    result = {}
    while offset < end:
        require(offset + 8 <= end, 'short TLV header')
        tag, size = struct.unpack_from('>II', data, offset)
        offset += 8
        require(offset + size <= end and tag not in result, 'TLV bounds or duplicate tag')
        result[tag] = data[offset:offset+size]
        offset += size
    return result


def hsml_metadata(data, parts):
    h = struct.unpack_from('>11I', data)
    require(h[0] in (2, 3) and h[1:3] == (44, len(data)), 'HSML header')
    require(h[9:11] == (44, 40 * parts), 'HSML descriptor table')
    require(h[7] >= 44 + 40 * parts, 'HSML global section overlaps table')
    global_meta = tlvs(data, h[7], h[8])
    sections = [(0, 44), (44, 44 + 40 * parts), (h[7], h[7] + h[8])]
    entries = []
    for i in range(parts):
        f = struct.unpack_from('>10I', data, 44 + 40 * i)
        require(f[0] == 40 and f[1] == int.from_bytes(b'HSML', 'big'), 'HSML descriptor')
        require(f[9] == 0 and f[8] <= len(data), 'unexpected HSML payload')
        meta = tlvs(data, f[6], f[7])
        require(len(meta[0x608b0e01]) == 5 and len(meta[0x608b0e02]) == 20, 'HSML locale/opaque value size')
        sections.append((f[6], f[6] + f[7]))
        entries.append(meta)
    sections.sort()
    require(all(a[1] <= b[0] for a, b in zip(sections, sections[1:])), 'HSML overlapping sections')
    return h[0], global_meta, entries


def summarize(raw):
    rows = list(l2cap(raw))
    by_frame = {row[0]: row for row in rows}
    rq, rs = by_frame[2519], by_frame[2560]
    require(rq[2:4] == ('out', 1) and rs[2:4] == ('in', 1), 'L2CAP setup directions')
    require(len(rq[4]) == 8 and rq[4][0] == 2 and rq[4][2:4] == b'\x04\x00', 'L2CAP request header')
    require(len(rs[4]) == 12 and rs[4][0] == 3 and rs[4][1] == rq[4][1] and rs[4][2:4] == b'\x08\x00', 'L2CAP response header')
    psm, host_cid = struct.unpack_from('<HH', rq[4], 4)
    remote_cid, source, result, status = struct.unpack_from('<HHHH', rs[4], 4)
    require((psm, host_cid, remote_cid, source, result, status) == (0x1001, 0x080a, 0x0e0a, 0x080a, 0, 0), 'L2CAP setup')
    assets, pending = {}, {}
    solicitations, solicitation_acks, startup = [], [], []
    for frame, last, direction, cid, body in rows:
        if cid != (host_cid if direction == 'in' else remote_cid) or body[:6] != bytes.fromhex('040004004f00'):
            continue
        require(len(body) >= 8 and int.from_bytes(body[6:8], 'little') == len(body) - 8, 'AACP UARP length')
        ep, kind, sequence, p = uarp(body[8:])
        other = 'out' if direction == 'in' else 'in'
        if ep == 0 and direction == 'out' and kind in (0, 1):
            startup.append({'frame': frame, 'type': hex(kind), 'body_bytes': len(p),
                            'requested_protocol': int.from_bytes(p, 'big') if kind == 1 else None})
        if kind == 0x11:
            require(len(p) == 4, 'solicitation tag length')
            solicitations.append({'frame': frame, 'endpoint': ep, 'direction': direction,
                                  'tag': p.decode('ascii')})
        elif kind == 0x12:
            require(len(p) == 8, 'solicitation acknowledgement length')
            solicitation_acks.append({'frame': frame, 'endpoint': ep, 'direction': direction,
                                       'status': int.from_bytes(p[:4], 'big'), 'tag': p[4:].decode('ascii')})
        elif kind == 5:
            require(len(p) == 30, 'asset offer length')
            tag = p[:4].decode('ascii')
            flags, aid = struct.unpack_from('>HH', p, 4)
            size, parts = struct.unpack_from('>IH', p, 24)
            require(44 <= size <= 1024 * 1024 and 44 + parts * 40 <= size, 'asset offer bounds')
            key = ep, direction, aid
            if key in assets:
                require(assets[key]['offer'] == p, 'asset ID reused with different offer')
                assets[key]['offer_frames'].append(frame)
            else:
                assets[key] = {'offer': p, 'tag': tag, 'flags': flags, 'parts': parts,
                               'data': bytearray(size), 'seen': bytearray(size),
                               'offer_frames': [frame], 'accept_frames': [], 'ranges': [], 'finishes': []}
        elif kind == 0x0d:
            require(len(p) == 30, 'offer acknowledgement length')
            key = ep, other, int.from_bytes(p[6:8], 'big')
            require(key in assets and p == assets[key]['offer'], 'offer acknowledgement match')
            assets[key]['accept_frames'].append(frame)
        elif kind == 6:
            require(len(p) == 8, 'range request length')
            aid, offset, length = struct.unpack('>HIH', p)
            key = ep, other, aid
            require(key in assets and (key, offset, length) not in pending, 'unmatched or repeated range request')
            pending[key, offset, length] = frame
        elif kind == 7:
            require(len(p) >= 12, 'range response length')
            status, aid, offset, requested, count = struct.unpack_from('>HHIHH', p)
            key = ep, direction, aid
            require(key in assets and (key, offset, requested) in pending, 'unmatched range response')
            q = assets[key]
            require(status == 0 and count == len(p) - 12 and 0 < count <= requested, 'range response status/count')
            require(offset + count <= len(q['data']), 'range beyond asset')
            request = pending.pop((key, offset, requested))
            for i, value in enumerate(p[12:], offset):
                require(not q['seen'][i] or q['data'][i] == value, 'inconsistent overlap')
                q['data'][i], q['seen'][i] = value, 1
            q['ranges'].append({'request': request, 'response': frame, 'offset': offset,
                                'requested': requested, 'count': count})
        elif kind in (9, 0x0f):
            require(len(p) == 4, 'transfer completion length')
            aid, status = struct.unpack('>HH', p)
            key = ep, other if kind == 9 else direction, aid
            require(key in assets and status == 1, 'transfer completion')
            assets[key]['finishes'].append({'type': hex(kind), 'frame': frame, 'status': status})
    require(not pending, 'unanswered range requests')
    for q in assets.values():
        require(q['accept_frames'] and all(q['seen']), 'incomplete asset')
        require([v['type'] for v in q['finishes']] == ['0x9', '0xf'], 'missing asset completion')
    require(solicitations == [
        {'frame': 3316, 'endpoint': 0, 'direction': 'out', 'tag': 'HSML'},
        {'frame': 3337, 'endpoint': 0, 'direction': 'out', 'tag': 'VERS'}], 'solicitation inventory changed')
    mtic = [q for q in assets.values() if q['tag'] == 'MTIC']
    require(len(mtic) == 18 and min(q['offer_frames'][0] for q in mtic) == 3222, 'MTIC inventory or first offer')
    hsml_in, hsml_out = assets[0, 'in', 2], assets[0, 'out', 2]
    fi, gi, ei = hsml_metadata(bytes(hsml_in['data']), hsml_in['parts'])
    fo, go, eo = hsml_metadata(bytes(hsml_out['data']), hsml_out['parts'])
    require((fi, fo, len(ei), len(eo)) == (2, 3, 23, 1), 'HSML format/count')
    require(gi[0x608b0e08] == go[0x608b0e08] == b'\x00\x02', 'HSML common metadata')
    require(eo[0][0x608b0e01] == b'en-US' and eo[0][0x608b0e03] == b'\x00\x01', 'HSML host selection')
    match = [i for i, e in enumerate(ei) if e[0x608b0e01] == eo[0][0x608b0e01] and e[0x608b0e02] == eo[0][0x608b0e02]]
    require(match, 'HSML selected locale/value absent from accessory metadata')
    asset_summary = []
    for (ep, owner, aid), q in assets.items():
        if q['tag'] == 'MTIC':
            continue
        asset_summary.append({'endpoint': ep, 'owner_direction': owner, 'asset_id': aid,
                              'tag': q['tag'], 'bytes': len(q['data']), 'flags': q['flags'],
                              'parts': q['parts'], 'sha256': hashlib.sha256(q['data']).hexdigest(),
                              'offer_frames': q['offer_frames'], 'accept_frames': q['accept_frames'],
                              'ranges': q['ranges'], 'finishes': q['finishes']})
    return {
        'all_passed': True, 'capture_sha256': SHA256, 'capture_bytes': len(raw),
        'scope': 'Previously supplied Tahoe 25G342 / AirPods Pro 3 9B47 session; no new capture',
        'root_startup': startup, 'solicitations': solicitations, 'solicitation_acknowledgements': solicitation_acks,
        'mtic_solicitations': 0, 'mtic_assets': len(mtic), 'first_mtic_offer_frame': 3222,
        'mtic_offered_before_hsml_request': 3222 < solicitations[0]['frame'],
        'non_mtic_transfers': asset_summary,
        'hsml_metadata': {'accessory_format': fi, 'accessory_entries': len(ei),
                          'host_format': fo, 'host_entries': len(eo),
                          'host_locale': 'en-US', 'opaque_value_bytes': 20,
                          'matching_accessory_entry_indices': match,
                          'host_flag_0x608b0e03': 1, 'all_descriptor_payload_lengths': 0,
                          'locale_tag': '0x608b0e01', 'opaque_value_tag': '0x608b0e02'},
        'limitations': ['No UARP MTIC solicitation is observed in this session.',
                        'The first MTIC offer precedes the later HSML request in this captured session; prior-session or other-host retained state and historical or metric-specific dependencies remain unknown.',
                        'Locale and matching opaque values do not establish all semantics or indirect effects of HSML.',
                        'Target audio metric 0x00110001 absence is established by the separate audio-transport capture verifier.'],
        'raw_assets_or_native_payloads_written': False, 'device_requests_sent': 0,
    }


def main():
    if not __debug__:
        raise RuntimeError('Run without -O or PYTHONOPTIMIZE')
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
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()

