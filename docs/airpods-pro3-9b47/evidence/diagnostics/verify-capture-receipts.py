#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify published diagnostic fixtures offline; never send device commands.

This checks the selected native payloads and their numeric receipts. It does not
replace a full audit of the original private recordings or execute firmware.
"""
import collections
import hashlib
import json
import math
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
DESCRIPTORS = {
    'ied': '47121bd57a15da27cd92be6dd17403cdb672eaf830ea43c2b75efdac67f4a74e',
    'analytics': 'a94deda9e75f623d47c81e3dd1628c98233c5391406b66088fa0fe115724c821',
    'drvcomm': '0e6ad4fb956d68bc2daab261359a41f6b0f8a0e1cbb888098273333ccdfa5afc',
}
FIELDS = [
    'channel_a_minimum', 'channel_a_maximum', 'channel_a_mean', 'channel_a_population_sd',
    'channel_b_minimum', 'channel_b_maximum', 'channel_b_mean', 'channel_b_population_sd',
    'accel_axis_0_mean', 'accel_axis_0_population_sd', 'accel_axis_1_mean', 'accel_axis_1_population_sd',
    'accel_axis_2_mean', 'accel_axis_2_population_sd',
    'ratio_a_over_b_minimum', 'ratio_a_over_b_maximum', 'ratio_a_over_b_mean', 'ratio_a_over_b_population_sd',
]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def varint(data, position):
    value = 0
    for shift in range(0, 70, 7):
        assert position < len(data), 'truncated varint'
        byte = data[position]
        position += 1
        value |= (byte & 127) << shift
        if byte < 128:
            return value, position
    raise AssertionError('oversize varint')


def fields(data):
    position = 0
    result = {}
    while position < len(data):
        tag, position = varint(data, position)
        number, wire = tag >> 3, tag & 7
        assert number and number not in result, 'duplicate or invalid field'
        if wire == 0:
            value, position = varint(data, position)
        elif wire == 2:
            length, position = varint(data, position)
            assert length <= len(data) - position, 'truncated bytes field'
            value = data[position:position + length]
            position += length
        else:
            raise AssertionError('unexpected feature-message wire type')
        result[number] = value
    return result


def verify_feature(row, providers):
    provider = providers[row['service']]
    assert provider['name'] == row['name']
    assert provider['connection'] == row['connection']
    assert provider['provider_generation'] == row['provider_generation']
    message = fields(bytes.fromhex(row['feature_message_hex']))
    assert message[1] == row['service']
    operation = row['operation']
    if operation in ('SET', 'GET'):
        assert message[2] == row['report_type'] == 2
        if operation == 'SET':
            assert message[3] == bytes.fromhex(row['report_hex'])
            assert message[3][0] == row['report_id']
        else:
            assert message[3] == row['report_id']
    else:
        assert operation in ('SET_REPLY', 'GET_REPLY')
        assert message.get(2, 0) == row['status']
        if operation == 'GET_REPLY':
            assert message[3] == bytes.fromhex(row['report_hex'])
            assert len(message[3]) == row['report_bytes']
            assert message[3][0] == row['report_id']


def main():
    index = json.loads((HERE / 'capture-index.json').read_text())
    summaries = []
    for capture in index['captures']:
        raw = (HERE / capture['fixture']).read_bytes()
        assert sha(raw) == capture['fixture_sha256']
        data = json.loads(raw)
        assert data['capture_sha256'] == capture['source_zip_sha256']
        assert data['events_sha256'] == capture['source_events_sha256']
        providers = {p['service']: p for p in data['service_bindings']}
        assert len(providers) == len(data['service_bindings'])
        names = {p['name']: p for p in providers.values()}
        for name, digest in DESCRIPTORS.items():
            assert names[name]['descriptor_sha256'] == digest
            assert names[name]['vendor_id'] == 1452
        transactions = data['feature_transactions'] + data.get('raw_setup_feature_transactions', [])
        transactions += data.get('shutdown', {}).get('feature_transactions_after_stop', [])
        for row in transactions:
            verify_feature(row, providers)
        d9 = [r for r in transactions if r['operation'] == 'GET_REPLY' and r['name'] == 'ied' and r['report_id'] == 0xd9]
        assert len(d9) == 1 and bytes.fromhex(d9[0]['report_hex']) == bytes([0xd9, capture['d9_state']])
        assert not any(r.get('report_id') == 0xeb for r in transactions)

        counts = collections.Counter()
        for row in data['ied_passive_reports']:
            p = providers[row['service']]
            assert p['name'] == 'ied' and p['provider_generation'] == row['provider_generation']
            b = bytes.fromhex(row['report_hex'])
            assert len(b) == row['report_bytes'] == 28 and b[:4] == bytes.fromhex('02040110')
            assert b[4:12] == b[12:20]
            state = b[21]
            assert state < 10
            assert b[20] == (1 if state in (1, 8) else 3 if state == 3 else 2)
            assert b[22] == 0 and b[23:] == bytes(5)
            counts[str(state)] += 1
        assert dict(counts) == capture['passive_state_counts']

        assert len(data['ied_interval_reports']) == 1
        interval = data['ied_interval_reports'][0]
        p = providers[interval['service']]
        assert p['name'] == 'analytics' and p['provider_generation'] == interval['provider_generation']
        b = bytes.fromhex(interval['report_hex'])
        assert len(b) == interval['report_bytes'] == 85
        assert b[:3] == bytes.fromhex('0d5200') and b[75:] == bytes(10)
        values = struct.unpack_from('<18f', b, 3)
        for i, name in enumerate(FIELDS):
            assert math.isfinite(values[i]) and values[i] == interval['float_values'][name]
            assert f'{struct.unpack_from("<I", b, 3 + 4*i)[0]:08x}' == interval['float_words_hex'][name]
        empty = values[0:2] == (24565., -100.) and values[4:6] == (24565., -100.)
        assert empty == (capture['id'] == 'T018')
        if empty:
            assert values[14:16] == (200., -200.)
            assert values[2:4] == (0., 0.) and values[6] != 0 and values[7] != 0
        else:
            assert not values[4] <= values[6] <= values[5], 'native B retained-history fixture changed'

        driver = [r for r in transactions if r['operation'] == 'GET_REPLY' and r['name'] == 'drvcomm' and r['report_id'] == 0x83]
        assert len(driver) == 1
        b = bytes.fromhex(driver[0]['report_hex'])
        assert len(b) == 33 and b[0] == 0x83
        words = struct.unpack_from('<8I', b, 1)
        expected = (21644, 21644, 32740, 1948, 436, 436, 1504, 364) if capture['id'] == 'E018' else (24172, 24172, 32740, 1948, 1124, 1124, 1504, 364)
        assert words == expected
        if capture['id'] == 'T018':
            shutdown = data['shutdown']
            rows = shutdown['feature_transactions_after_stop']
            requests = [r for r in rows if r['operation'] == 'SET']
            replies = [r for r in rows if r['operation'] == 'SET_REPLY']
            assert [r['report_hex'] for r in requests] == ['fa00', 'd101', 'd20000000000000000', 'd100', '8200']
            assert len(replies) == 5 and all(r['status'] == 0 for r in replies)
            assert collections.Counter(r['name'] for r in replies) == {'neorelay': 4, 'drvcomm': 1}
            assert not any(r['operation'].startswith('GET') for r in rows)
            assert shutdown['cleanup_readback_confirmed'] is False
        summaries.append({'capture': capture['id'], 'passive_states': dict(counts), 'd9': capture['d9_state'], 'empty_current_optical_interval': empty, 'all_native_fields_verified': True})
    print(json.dumps({'captures': summaries, 'all_checks_passed': True}, indent=2))


if __name__ == '__main__':
    main()
