#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct MTIC transfers from the pinned capture; export metadata only.

Standard library only. Does not export native telemetry payloads, complete
packets, addresses, serial numbers, keys, audio or sensor readings. Nothing is
sent to a device. This is a verifier for one recorded session, not a general
UARP client or an audio-event decoder.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct

import verify_capture as capture

HERE = Path(__file__).resolve().parent
require = capture.require
TARGET = 0x00110001
MTIC = 0x4d544943


def uarp(data, endpoint=0, depth=0):
    require(len(data) >= 6, 'short UARP header')
    kind, length, sequence = struct.unpack_from('>HHH', data)
    require(len(data) == length + 6, 'UARP length mismatch')
    body = data[6:]
    if kind == 0x1b:
        require(depth == 0 and len(body) >= 8, 'unexpected downstream wrapping')
        return uarp(body[2:], struct.unpack_from('>H', body)[0], depth + 1)
    return endpoint, kind, sequence, body


def rows_for(asset):
    data = bytes(asset['data'])
    parts = asset['parts']
    table_end = 44 + 40 * parts
    require(len(data) >= table_end, 'short SuperBinary table')
    require(struct.unpack_from('>III', data) == (2, 44, len(data)), 'SuperBinary header')
    require(data[12:28] == asset['announcement'][8:24], 'offer/header version mismatch')
    require(struct.unpack_from('>II', data, 36) == (44, parts * 40), 'descriptor table')
    occupied = []

    def section(offset, length):
        require(0 <= length <= len(data) and 0 <= offset <= len(data) - length,
                'section outside asset')
        if length:
            require(offset >= table_end, 'section overlaps header/table')
            require(all(offset + length <= a or b <= offset for a, b in occupied),
                    'overlapping sections')
            occupied.append((offset, offset + length))
        return data[offset:offset + length]

    section(*struct.unpack_from('>II', data, 28))
    result = []
    for index in range(parts):
        fields = struct.unpack_from('>10I', data, 44 + 40 * index)
        require(fields[0] == 40 and fields[1] == MTIC, 'unexpected descriptor')
        meta = section(fields[6], fields[7])
        payload = section(fields[8], fields[9])
        offset, metadata = 0, {}
        while offset < len(meta):
            require(len(meta) - offset >= 8, 'short metadata TLV')
            tag, length = struct.unpack_from('>II', meta, offset)
            require(length <= len(meta) - offset - 8, 'metadata value overrun')
            require(tag not in metadata, 'duplicate metadata type')
            metadata[tag] = meta[offset + 8:offset + 8 + length]
            offset += 8 + length
        require(set(metadata) == {0x20158200, 0x20158201}, 'unexpected metadata types')
        # Verify the known non-identifying model string before publishing it.
        require(metadata[0x20158200] == b'A3064', 'unexpected model')
        require(len(metadata[0x20158201]) == 4, 'native event type width')
        event = int.from_bytes(metadata[0x20158201], 'big')
        result.append({
            'index': index, 'tag': 'MTIC', 'model': 'A3064',
            'metadata_offset': fields[6], 'metadata_bytes': fields[7],
            'payload_offset': fields[8], 'payload_bytes': len(payload),
            'native_event_type': f'0x{event:08x}',
            'payload_sha256': hashlib.sha256(payload).hexdigest(),
        })
    return result


def summarize(raw):
    # Establish the session-local CID pair from the successful L2CAP exchange.
    envelope = capture.summarize(raw)
    host_cid = int(envelope['l2cap']['host_cid'], 16)
    remote_cid = int(envelope['l2cap']['remote_cid'], 16)
    assets, requests = {}, {}
    message_counts = Counter()
    for frame, end, direction, cid, body in capture.l2cap(raw):
        if cid != (host_cid if direction == 'in' else remote_cid):
            continue
        if body[:6] != bytes.fromhex('040004004f00'):
            continue
        require(len(body) >= 8 and int.from_bytes(body[6:8], 'little') == len(body) - 8,
                'AACP UARP length mismatch')
        endpoint, kind, sequence, p = uarp(body[8:])
        message_counts[(direction, endpoint, kind)] += 1
        if kind in (5, 0x0d) and len(p) == 30 and p[:4] == b'MTIC':
            tag, flags, asset_id = struct.unpack_from('>IHH', p)
            size = struct.unpack_from('>I', p, 24)[0]
            parts = struct.unpack_from('>H', p, 28)[0]
            require(tag == MTIC and flags == 10 and 1 <= asset_id <= 65534,
                    'invalid MTIC announcement')
            require(parts > 0 and 44 + parts * 40 <= size <= 1024 * 1024, 'asset size')
            key = endpoint, asset_id
            if kind == 5:
                require(direction == 'in', 'unexpected asset-offer direction')
                if key not in assets:
                    assets[key] = {
                        'announcement': p, 'data': bytearray(size), 'seen': bytearray(size),
                        'parts': parts, 'offers': [], 'acks': [], 'ranges': [], 'finishes': [],
                    }
                require(assets[key]['announcement'] == p, 'changed/reused asset identity')
                assets[key]['offers'].append(frame)
            else:
                require(direction == 'out' and key in assets, 'unmatched asset acceptance')
                require(assets[key]['announcement'] == p, 'acceptance differs from offer')
                assets[key]['acks'].append(frame)
        elif kind == 6 and direction == 'out':
            require(len(p) == 8, 'range-request length')
            asset_id, offset, length = struct.unpack('>HIH', p)
            key = endpoint, asset_id
            if key not in assets:
                continue
            asset = assets[key]
            require(asset['acks'], 'range request before asset acceptance')
            require(length > 0 and offset + length <= len(asset['data']), 'range request bounds')
            request_key = endpoint, asset_id, offset, length
            require(request_key not in requests, 'duplicate pending range request')
            requests[request_key] = frame
        elif kind == 7 and direction == 'in':
            require(len(p) >= 12, 'short range response')
            status, asset_id, offset, requested, count = struct.unpack_from('>HHIHH', p)
            key = endpoint, asset_id
            if key not in assets:
                continue
            asset = assets[key]
            require(status == 0 and len(p) == 12 + count and 0 < count <= requested,
                    'range response status/count')
            require(offset + count <= len(asset['data']), 'range response overrun')
            request_key = endpoint, asset_id, offset, requested
            require(request_key in requests, 'unmatched range response')
            request_frame = requests.pop(request_key)
            for position, value in enumerate(p[12:], offset):
                require(not asset['seen'][position] or asset['data'][position] == value,
                        'inconsistent overlap')
                asset['data'][position], asset['seen'][position] = value, 1
            asset['ranges'].append({
                'request_frame': request_frame, 'response_frame': frame, 'response_end_frame': end,
                'offset': offset, 'requested_bytes': requested, 'returned_bytes': count,
            })
        elif kind in (9, 0x0f):
            require(len(p) == 4, 'completion length')
            asset_id, status = struct.unpack('>HH', p)
            key = endpoint, asset_id
            if key not in assets:
                continue
            require((kind, direction) in ((9, 'out'), (0x0f, 'in')), 'completion direction')
            require(status == 1, 'completion status')
            require(all(assets[key]['seen']), 'completion before complete asset reconstruction')
            assets[key]['finishes'].append({
                'frame': frame, 'uarp_type': f'0x{kind:02x}', 'direction': direction, 'status': status,
            })
    require(not requests, 'unanswered MTIC range request')
    result, inventory = [], Counter()
    for (endpoint, asset_id), asset in assets.items():
        require(all(asset['seen']), 'asset has unread bytes')
        require(asset['offers'] and asset['acks'], 'missing asset offer/acceptance')
        require([f['uarp_type'] for f in asset['finishes']] == ['0x09', '0x0f'],
                'missing/duplicate completion exchange')
        rows = rows_for(asset)
        for row in rows:
            inventory[(row['native_event_type'], row['payload_bytes'])] += 1
        result.append({
            'endpoint': endpoint, 'asset_id': asset_id,
            'asset_bytes': len(asset['data']), 'covered_bytes': sum(asset['seen']),
            'parts': asset['parts'], 'offer_frames': asset['offers'],
            'acceptance_frames': asset['acks'], 'ranges': asset['ranges'],
            'completion': asset['finishes'], 'rows': rows,
        })
    require(len(result) == 18, 'changed asset inventory')
    expected = Counter({('0x001e0000', 191): 2, ('0x00140000', 141): 2,
                        ('0x00010000', 595): 2, ('0x00170000', 111): 11,
                        ('0x00160000', 90): 1})
    require(inventory == expected, 'changed native event inventory')
    return {
        'capture_sha256': capture.SHA256, 'capture_bytes': len(raw),
        'capture_provenance': envelope['capture_provenance'],
        'packet_numbering': envelope['packet_numbering'], 'l2cap': envelope['l2cap'],
        'transport': 'AACP opcode 0x4f; UARP MTIC SuperBinary assets',
        'all_passed': True, 'complete_assets': len(result),
        'assets_per_endpoint': dict(sorted(Counter(a['endpoint'] for a in result).items())),
        'asset_bytes_reconstructed': sum(a['asset_bytes'] for a in result),
        'range_responses': sum(len(a['ranges']) for a in result),
        'event_inventory': [{'native_event_type': event, 'payload_bytes': length, 'count': count}
                            for (event, length), count in sorted(inventory.items())],
        'target_audio_event': f'0x{TARGET:08x}', 'target_audio_event_count': 0,
        'uarp_message_counts': [{'direction': d, 'endpoint': ep, 'type': f'0x{k:02x}', 'count': n}
                                for (d, ep, k), n in sorted(message_counts.items())],
        'assets': result,
        'limitations': [
            'This is a Mac session, not an iPhone capture.',
            'The transport is captured, but the firmware-derived audio-quality event is absent.',
            'Native event identifiers are not AACP opcodes or legacy logger subtypes.',
            'Unknown native telemetry payloads are reconstructed privately and not published.',
        ],
        'device_requests_sent': 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.out and args.out.resolve().is_relative_to(HERE):
        parser.error('--out must be outside this evidence package')
    raw = args.capture.read_bytes()
    require(len(raw) == capture.BYTES and hashlib.sha256(raw).hexdigest() == capture.SHA256,
            'wrong capture')
    result = summarize(raw)
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'mtic-evidence.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in (
        'all_passed', 'complete_assets', 'assets_per_endpoint', 'asset_bytes_reconstructed',
        'range_responses', 'event_inventory', 'target_audio_event_count', 'device_requests_sent',
    )}, indent=2))


if __name__ == '__main__':
    main()
