#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce T018 off-ear cadence from literal received WX reports, offline."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import statistics
import struct
import zipfile

ZIP_SHA = '2a4b8b1f1566686a54b99e5ca4fc64a8c8bccb469d8ae778b103dbc5d36f0503'
EVENTS_SHA = '40c2aefb27b5455e782cf4272c219bc6bbcc37aba018298d6ae67d904dde0178'
PROVIDERS = {
    7: ('ied', '47121bd57a15da27cd92be6dd17403cdb672eaf830ea43c2b75efdac67f4a74e'),
    8: ('neo', 'af745453cc088783cfcae04eb404681f099fd2eea8092cc21ae16a16d075760c'),
    9: ('neorelay', '798e8466ebb3aa66435042157e311675e86474bc73d8bd1d363cd59b7fd126b7'),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def varint(data, offset):
    value = 0
    for shift in range(0, 70, 7):
        assert offset < len(data)
        byte = data[offset]
        offset += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, offset
    raise AssertionError('Oversized varint')


def fields(data):
    result = []
    offset = 0
    while offset < len(data):
        tag, offset = varint(data, offset)
        number, wire = tag >> 3, tag & 7
        assert number != 0
        if wire == 0:
            value, offset = varint(data, offset)
        elif wire == 2:
            size, offset = varint(data, offset)
            assert size <= len(data) - offset
            value = data[offset:offset + size]
            offset += size
        else:
            raise AssertionError('Unexpected wire type in this pinned capture')
        result.append((number, value))
    return result


def receipt(row):
    time, record, service, report = row
    return {'relative_seconds': round(time, 9), 'rx_record': record,
            'service': service, 'report_hex': report.hex()}


def analyze(capture):
    raw_zip = capture.read_bytes()
    assert sha(raw_zip) == ZIP_SHA
    with zipfile.ZipFile(capture) as archive:
        raw_events = archive.read('events.jsonl')
        origin = json.loads(archive.read('session.json'))['started_elapsed_ns']
    assert sha(raw_events) == EVENTS_SHA
    events = [json.loads(line) for line in raw_events.splitlines()]
    providers = {}
    inputs = []
    for event in events:
        data = event['data']
        if event['type'] == 'service' and data['service'] in PROVIDERS:
            service = data['service']
            name, digest = PROVIDERS[service]
            assert data['name'] == name and data['vendor_id'] == 1452
            assert data['descriptor_sha256'] == sha(bytes.fromhex(data['descriptor_hex'])) == digest
            assert service not in providers, 'Provider reannouncement needs a new scoped analysis'
            providers[service] = data['connection_id']
        if event['type'] != 'packet' or data.get('direction') != 'rx':
            continue
        packet = bytes.fromhex(data['hex'])
        if packet[:10] != bytes.fromhex('04000400170000001000'):
            continue
        assert len(packet) >= 12 and len(packet) == 12 + int.from_bytes(packet[10:12], 'little')
        for field, value in fields(packet[12:]):
            if field != 7:
                continue
            nested = fields(value)
            assert len({key for key, _ in nested}) == len(nested)
            message = dict(nested)
            service, report = message[1], message[3]
            if service in PROVIDERS:
                assert providers[service] == data['connection_id'] == 2
                inputs.append(((event['elapsed_ns'] - origin) / 1e9,
                               event['seq'], service, report))
    assert set(providers) == set(PROVIDERS)
    force = [r for r in inputs if r[2] == 8 and len(r[3]) == 28 and r[3][0] == 2]
    decoded = [e['data']['report_hex'] for e in events
               if e['type'] == 'stem_force' and e['data']['service'] == 8]
    assert len(force) == 1281
    assert collections.Counter(r[3].hex() for r in force) == collections.Counter(decoded)
    early = [r for r in force if 15 <= r[0] < 30]
    late = [r for r in force if 45 <= r[0] < 95]
    assert len(early) == 900 and len(late) == 50
    assert {r[3][18] for r in early} == {1}
    assert {r[3][18] for r in late} == {0}
    ticks = [struct.unpack_from('<Q', r[3], 2)[0] for r in late]
    assert all(b > a for a, b in zip(ticks, ticks[1:]))
    assert all((b[3][1] - a[3][1]) % 256 == 1 for a, b in zip(late, late[1:]))
    states = [r for r in inputs if r[2] == 7 and len(r[3]) == 28 and r[3][:4] == bytes.fromhex('02040110')]
    assert [r[3][21] for r in states] == [2, 3]
    tabletop_time = states[1][0]
    after_tabletop = [r for r in force if r[0] > tabletop_time]
    assert len(after_tabletop) == 59
    companion_counts = {}
    for name, service, report_id, length in [('expanded_mando', 9, 7, 27), ('mixed_touch', 8, 6, 70)]:
        rows = [r for r in inputs if r[2] == service and len(r[3]) == length and r[3][0] == report_id]
        count = sum(45 <= r[0] < 95 for r in rows)
        assert count == 50
        companion_counts[name] = count
    return {
        'schema': '9b47-offear-cadence-v1', 'capture': 'T018',
        'source_zip_sha256': ZIP_SHA, 'source_events_sha256': EVENTS_SHA,
        'time_basis': 'RX packet elapsed_ns minus session started_elapsed_ns; seconds',
        'provider_scope': 'connection 2; exact descriptor/name/vendor; no reannouncement',
        'native_force_total': len(force),
        'early_window_seconds': [15, 30], 'early_native_force_reports': len(early),
        'early_observed_reports_per_second': len(early) / 15,
        'late_window_seconds': [45, 95], 'late_native_force_reports': len(late),
        'late_observed_reports_per_second': len(late) / 50,
        'late_host_interval_median_seconds': statistics.median(b[0] - a[0] for a, b in zip(late, late[1:])),
        'late_device_tick_delta_min_max': [min(b - a for a, b in zip(ticks, ticks[1:])), max(b - a for a, b in zip(ticks, ticks[1:]))],
        'late_counter_u8_step': 1,
        'force_algorithm_state_code_early_late': [1, 0],
        'after_tabletop_native_force_reports': len(after_tabletop),
        'late_companion_report_counts': companion_counts,
        'ied_state_receipts': [receipt(r) for r in states],
        'force_receipts': [receipt(early[0]), receipt(after_tabletop[0]), receipt(after_tabletop[-1])],
        'limits': ['One prior capture; no timestamped physical removal marker.',
                   'Native Neo counted once; relay D2 duplicates excluded.',
                   'Observed arrival cadence is not a calibrated hardware scan-rate or power measurement.',
                   'This capture does not establish off-ear devmotion6 behavior or a successful override.'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--capture', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    result = analyze(args.capture)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in ('capture', 'native_force_total', 'early_observed_reports_per_second', 'late_observed_reports_per_second', 'after_tabletop_native_force_reports')}))


if __name__ == '__main__':
    main()
