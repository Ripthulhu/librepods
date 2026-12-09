#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify bounded 9B47 clock-controller evidence and derived arithmetic examples.

Reads the original RKOF image without modifying it. No device or network access.
The arithmetic examples are a source-derived model, not firmware execution or a
simulation of a complete clock loop. The verifier requires Python's standard
library only; disassembly in the accompanying proof was prepared separately.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent


def f32(value):
    return struct.unpack('<f', struct.pack('<f', value))[0]


def f32_bits(value):
    return f'{struct.unpack("<I", struct.pack("<f", value))[0]:08x}'


def thumb_branch_target(data, offset):
    """Decode the immediate of a verified Thumb-2 BL or unconditional B.W."""
    h1, h2 = struct.unpack_from('<HH', data, offset)
    assert h1 & 0xf800 == 0xf000
    assert h2 & 0xd000 in (0x9000, 0xd000)
    s = h1 >> 10 & 1
    j1, j2 = h2 >> 13 & 1, h2 >> 11 & 1
    i1, i2 = 1 ^ (j1 ^ s), 1 ^ (j2 ^ s)
    imm = (s << 24) | (i1 << 23) | (i2 << 22) | ((h1 & 0x3ff) << 12) | ((h2 & 0x7ff) << 1)
    if s:
        imm -= 1 << 25
    return offset + 4 + imm


def derive_coefficients():
    # Same scalar-operation order as 0x12ce2c..0x12ce6c and its two helpers.
    s2, s0, s4, s6 = map(f32, (3333, 1050000, 1000, 1000000))
    s8 = struct.unpack('<f', struct.pack('<I', 0x40c90fdb))[0]
    s2 = f32(s2 / s4)
    s0 = f32(s0 / s6)
    s4 = f32(f32(1000) / s6)
    s6 = f32(s0 + s0)
    s4 = f32(s4 / s2)
    s4 = f32(s4 * s8)
    s4 = f32(s6 * s4)
    s2 = f32(s2 * s4)
    proportional = s2
    s4 = f32(s0 * f32(4))
    s2 = f32(s2 * s2)
    s0 = f32(s0 * s4)
    integral = f32(s2 / s0)
    scale = f32(f32(3333) / f32(1000))
    return proportional, integral, scale


def arithmetic_examples():
    kp, ki, scale = derive_coefficients()

    def step(error, accumulator, virgin=False):
        if virgin:
            return 0, accumulator
        # VMLA here is multiply then add, not the distinct VFMA instruction.
        proportional_sum = f32(accumulator + f32(kp * f32(error)))
        next_accumulator = f32(accumulator + f32(ki * f32(error)))
        output = int(f32(proportional_sum / scale))
        return output, next_accumulator

    one_ms, _ = step(-12288, 0.0)
    ten_ms, _ = step(-122880, 0.0)
    assert (one_ms, ten_ms) == (-48, -486)
    accumulator = 0.0
    rows = []
    for number in range(1, 101):
        output, accumulator = step(-122880, accumulator)
        if number in (1, 2, 10, 100):
            rows.append({'active_calculation': number, 'residual_ticks': -122880, 'raw_output': output, 'integral_after': accumulator})
    assert [r['raw_output'] for r in rows] == [-486, -487, -499, -630]
    after_zero, kept = step(0, accumulator)
    assert after_zero == -145 and kept == accumulator
    virgin_output, virgin_accumulator = step(-122880, 0.0, virgin=True)
    assert (virgin_output, virgin_accumulator) == (0, 0.0)
    return {
        'kind': 'derived arithmetic model; no firmware execution or closed-loop plant',
        'floating_point': 'IEEE-754 binary32 per scalar operation, ordinary finite values',
        'proportional_gain': kp, 'proportional_gain_bits': f32_bits(kp),
        'integral_gain': ki, 'integral_gain_bits': f32_bits(ki),
        'output_divisor': scale,
        'one_ms_negative_residual_raw_output': one_ms,
        'ten_ms_negative_residual_raw_output': ten_ms,
        'constant_residual_examples': rows,
        'zero_residual_after_100_updates': {'raw_output': after_zero, 'integral_unchanged': True},
        'virgin_history_example': {'history_index': 65535, 'raw_output': virgin_output, 'integral_after': virgin_accumulator},
        'limitations': ['No measured update cadence or convergence time.', 'No physical actuator-unit assignment.', 'No drift, unstable-loop, overflow or acoustic prediction.', 'Runtime tuning may differ from initialized defaults.'],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rkof', required=True, type=Path)
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    spec = json.loads((HERE / 'proof-spec.json').read_text())
    image = args.rkof.read_bytes()
    assert len(image) == spec['source']['bytes']
    assert hashlib.sha256(image).hexdigest() == spec['source']['sha256']
    for row in spec['regions']:
        start, end = int(row['start'], 16), int(row['end_exclusive'], 16)
        assert 0 <= start < end <= len(image)
        assert hashlib.sha256(image[start:end]).hexdigest() == row['sha256'], row['label']
    for row in spec['anchors']:
        off, expected = int(row['offset'], 16), bytes.fromhex(row['bytes'])
        assert image[off:off + len(expected)] == expected, row['label']
    for off, value in spec['u32_words'].items():
        assert struct.unpack_from('<I', image, int(off, 16))[0] == value, off
    for row in spec['direct_branches']:
        assert thumb_branch_target(image, int(row['offset'], 16)) == int(row['target'], 16), row
    examples = arithmetic_examples()
    result = {
        'all_passed': True,
        'source_sha256': spec['source']['sha256'],
        'bounded_regions': len(spec['regions']),
        'byte_anchors': len(spec['anchors']),
        'pointer_and_constant_words': len(spec['u32_words']),
        'direct_branches': len(spec['direct_branches']),
        'arithmetic_examples_passed': True,
        'firmware_executed': False,
        'device_requests': 0,
    }
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / 'verification.json').write_text(json.dumps(result, indent=2) + '\n')
        (args.out / 'arithmetic-examples.json').write_text(json.dumps(examples, indent=2) + '\n')
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
