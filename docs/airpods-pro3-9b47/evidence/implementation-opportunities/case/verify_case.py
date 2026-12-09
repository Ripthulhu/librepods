#!/usr/bin/env python3
"""Verify exact local source identities, bounded regions, and selected code anchors.

This never sends data to an AirPods device and never executes firmware code.
All inputs remain external to the publication package.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent

def digest(data):
    return hashlib.sha256(data).hexdigest()

def thumb_bl(data, address):
    first, second = struct.unpack_from('<HH', data, address)
    if first & 0xF800 != 0xF000 or second & 0xD000 != 0xD000:
        raise ValueError(f'not a Thumb BL at {address:#x}')
    sign = (first >> 10) & 1
    i1 = 1 ^ (((second >> 13) & 1) ^ sign)
    i2 = 1 ^ (((second >> 11) & 1) ^ sign)
    value = (sign << 24) | (i1 << 23) | (i2 << 22) | ((first & 1023) << 12) | ((second & 2047) << 1)
    if sign:
        value -= 1 << 25
    return address + 4 + value

def arm64_bl(data, address):
    value = struct.unpack_from('<I', data, address)[0]
    if value & 0xFC000000 != 0x94000000:
        raise ValueError(f'not an ARM64 BL at {address:#x}')
    immediate = value & 0x3FFFFFF
    if immediate & 0x2000000:
        immediate -= 1 << 26
    return address + immediate * 4

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--ios-bluetoothd', required=True, type=Path)
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    blobs = {'rkof': args.rkof.read_bytes(), 'ios_bluetoothd': args.ios_bluetoothd.read_bytes()}
    checks = []
    def check(label, observed, expected):
        checks.append({'check': label, 'passed': observed == expected, 'observed': observed, 'expected': expected})
    for key, data in blobs.items():
        check(key + ' full size', len(data), spec['sources'][key]['size'])
        check(key + ' full sha256', digest(data), spec['sources'][key]['sha256'])
    for region in spec['regions']:
        low, high = int(region['offset'], 16), int(region['end'], 16)
        check(region['source'] + ' region ' + region['offset'], digest(blobs[region['source']][low:high]), region['sha256'])
    for item in spec['strings']:
        data = blobs[item['source']]
        low = int(item['offset'], 16)
        expected = item['text'].encode() + b'\0'
        check(item['name'] + ' exact C string', data[low:low + len(expected)].hex(), expected.hex())
    for item in spec['words']:
        offset = int(item['offset'], 16)
        value = int.from_bytes(blobs[item['source']][offset:offset + item['width']], 'little')
        check(item['label'] + ' ' + item['offset'], value, item['value'])
    rkof = blobs['rkof']
    host = blobs['ios_bluetoothd']
    for opcode, target in [(3, 0x79a30), (0x59, 0x79d2e)]:
        slot = 0x792c2 + 2 * (opcode - 1)
        actual = 0x792c2 + 2 * struct.unpack_from('<H', rkof, slot)[0]
        check(f'firmware opcode {opcode:#x} dispatch target', hex(actual), hex(target))
    for site, target in [(0xe35a6, 0x9d910), (0xe386a, 0xb2cb8), (0xb2e2a, 0xb32d4), (0xb2b3a, 0xb2848), (0x168fc0, 0x16906c), (0x16900c, 0x16906c), (0x169034, 0x16906c), (0x181ee0, 0xe9498)]:
        check(f'firmware BL {site:#x}', hex(thumb_bl(rkof, site)), hex(target))
    check('host five-byte loop calls battery updater', hex(arm64_bl(host, 0x1b5380)), hex(0x1af3d4))
    for address, immediate in [(0x1af498, 1), (0x1af4a8, 0), (0x1af4b4, 5), (0x1af4c0, 6), (0x1af5cc, 1), (0x1af5dc, 0), (0x1af5e8, 5), (0x1af5f4, 6)]:
        word = struct.unpack_from('<I', host, address)[0]
        check(f'host CMP status {address:#x}', hex(word), hex(0x7100001f | (10 << 5) | (immediate << 10)))
    word = struct.unpack_from('<I', host, 0x1af484)[0]
    check('host record status loads byte offset three into w10 from x19', hex(word), hex(0x39400000 | (3 << 10) | (19 << 5) | 10))
    for address, expected in [(0x16909e, '0625'), (0x1690a4, '0525'), (0x9586c, '0420'), (0xb2d3e, '102a'), (0xb2cd6, '042c'), (0xb2ce6, '012c')]:
        check(f'firmware immediate instruction {address:#x}', rkof[address:address+2].hex(), expected)
    app_text = {}
    for item in spec['app_sources']:
        data = (args.repo / item['path']).read_bytes()
        check('app source ' + item['path'], digest(data), item['sha256'])
        app_text[item['path']] = data.decode()
    packet = next(value for name, value in app_text.items() if name.endswith('/packet/BatteryInfoPacket.kt'))
    types = next(value for name, value in app_text.items() if name.endswith('/devices/Types.kt'))
    current_cases = [
        ('five-byte battery stride', 'payload.size == 1 + batteryCount * 5' in packet, True),
        ('battery status at record +3', 'payload[offset + 3]' in packet, True),
        ('existing unknown fallback', 'else -> BatteryStatus.UNKNOWN' in packet, True),
        ('existing status 5 generic optimized mapping', '5 -> BatteryStatus.OPTIMIZED_CHARGING' in packet, True),
        ('no status 6 packet mapping at pinned commit', '6 -> BatteryStatus.' in packet, False),
        ('no status 0 packet mapping at pinned commit', '0 -> BatteryStatus.' in packet, False),
        ('current 0/crash caution exists', 'got this from pro 3' in types and '0 -> UNKNOWN' in types, True),
        ('unknown report may preserve prior value as disconnected', 'battery.status == BatteryStatus.UNKNOWN' in types and 'old.copy(status = BatteryStatus.DISCONNECTED, present = false)' in types, True),
    ]
    for label, observed, expected in current_cases:
        check(label, observed, expected)
    receipt = {
        'schema': 1,
        'all_passed': all(x['passed'] for x in checks),
        'verification_scope': 'Exact source and bounded byte/string/branch/table anchors, plus pinned current app source. This does not execute firmware or establish physical charge behavior.',
        'repository_commit_audited': spec['repository_commit'],
        'sources': spec['sources'],
        'counts': {'regions': len(spec['regions']), 'region_bytes': sum(x['length'] for x in spec['regions']), 'strings': len(spec['strings']), 'words': len(spec['words']), 'app_sources': len(spec['app_sources']), 'checks': len(checks)},
        'checks': checks,
        'unresolved': ['Opcode 0x59 timestamp epoch and clock setup', 'Opcode 0x59 physical effect and interaction with OBC', 'A matched Apple host payload writer or capture', 'Whether a status-0 observation is valid or follows a device failure in every model/context'],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'verification.json').write_text(json.dumps(receipt, indent=2) + '\n')
    print(json.dumps({'all_passed': receipt['all_passed'], 'counts': receipt['counts']}))
    if not receipt['all_passed']:
        for item in checks:
            if not item['passed']:
                print(json.dumps(item))
        raise SystemExit(1)

if __name__ == '__main__':
    main()
