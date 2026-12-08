# Focused review of the passive analytics decoder

## Outcome

No remaining analytics layout mismatch was found after one narrow producer-shape correction. This review covers `decode_analytics_interval` and `decode_analytics_diagnostic` in `passive_diagnostics.py`, not the independent AACP performance-statistics schema.

Reviewed code SHA-256: `62deaf70c64fef49cf72d912624d44c90d3a7cde642c010644b9e754dc29720d`.

Reviewed test file SHA-256: `553b22eab48d781abb229763c3d594e7fc76aef6596002bcbcc2b145ce9e2e14`.

Pinned firmware SHA-256: `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`.

Schema SHA-256: `b684c2a3b393a76994987a35f3128e6b883a7497e413b74dac050934facd1eae`.

## Checks against producer instructions

- Analytics service binding checks name, vendor 1452 and exact descriptor hash; HID report13 and report2/family13 remain distinct.
- HID13 validates85 bytes, header`0d5200`, and the reviewed ten-byte zero tail. Its18float32 slots match the flush at RTPF0x2ac8 and serializer0x2251c. All three group mappings and three acceleration-axis pairs are correct.
- `sqrt(Welford M2/n)` and the n<2 zero rule are accurately described. NaN/infinity returnNone, allowing the caller to preserve unfamiliar/nonfinite payloads instead of emitting invalid JSON.
- The output and docstring now explicitly state that reset0x2a12 does not clear channelB M2/mean/count at+0x8d8/+0x8dc/+0x8e0. The decoder does not claim all values are exclusive to the latest collection window.
- Family6 has ten entries at49+4i, with unsigned16 completed-state counts and untouched encoded durations, plus opaqueu32 at141. Firmware state names/order and zero regions match0x224b8 and0x4474. No milliseconds conversion or current-wear interpretation is introduced.
- Family7's rotated baseline pair at37/39, sign-extended value at49, and zero-extended driver values at53/57/61 match0x2696e–0x269bc and0x29854. The latter four 32-bit slots have stricter proven extension forms; the correction below enforces them.
- Family14 offsets21,29,31,33,35,37,39 and signedness match0x26da8 and0x2a190. Counters at37/39 are subtype2/subtype1 respectively. The zero gap at23–28 is correctly checked; no swipe-style alias is assumed. The code names this an algorithm event, not a physical water or damage diagnosis.

## Correction made during review

The initial family7 synthetic fixture placed0xffffffff and0x80000000 in slots53/57. The firmware usesLDRH→STR for these fields, so those values are outside the proved producer shape. The fixture now uses65535 and32768. The decoder now rejects any upper16 bits in slots53/57/61 and rejects wire49 signed32 values outside−32768..32767, because that field is produced byLDRSH→STR.

Coverage within the existing family7 test adds both valid signed boundaries, four invalid sign-extension cases, and nine invalid zero-extension cases across the three slots. These are **synthetic** fixtures and do not replace native capture validation.

## Validation

Executed from the directory containing the offline decoder and its test file:

```sh
python3 -m unittest -v test_passive_diagnostics.py
```

Result: all 11 test methods passed. The two analytics functions contain no setter, request sender, polling loop, socket, or Bluetooth operation. No app source or release artifact was modified.

## Remaining limits

The newly described messages do not occur in the five available captures. Their interpretation is firmware-derived; a matching descriptor is a schema guard, not firmware attestation. The caller must retain original bytes when a decoder returnsNone and alongside decoded output. Sample counts, physical units, axis orientation and interval duration remain unestablished. B's mixed-window possibility remains explicit. E9/EA are separately documented native control evidence and are not implemented as active operations in this module.
