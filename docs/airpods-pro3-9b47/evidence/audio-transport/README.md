# Audio telemetry transport evidence

This package supports the [audio telemetry transport reference](../../audio-transport.md),
dated **9 December 2026**. It combines static firmware/phone analysis with a
metadata-only reconstruction of an existing Mac capture. No device requests,
firmware execution, app changes or new listening tests were performed.

The central result is the installed 9B47 **MTIC/UARP audio-quality exporter**,
with native type/version **`0x00110001`** and a **451-byte payload**. The iOS
bridge carries UARP over AACP **`0x4f`**. The capture proves 18 complete MTIC
transfers but contains **no occurrence of that audio-quality type**. A compiled
controller tunnel and older logger controls are documented separately.

## Package map

| Group | Proof and boundaries |
| --- | --- |
| [DSP route](dsp-route/FINDINGS.md) | Decoder proxy properties, installed provider and native ID, MTIC scheduler/default reader, 451-byte layout and exact PLC/GAP offsets; raw trigger values without invented semantic names |
| [Host route](host-route/FINDINGS.md) | iOS bidirectional AACP `0x4f` to XPC bridge, notification support predicate, distinct legacy `0x400` parser, `0x200` controls and `0x50` setup records |
| [Captured transport](capture/FINDINGS.md) | Established paired L2CAP channel; 18 MTIC assets, 74 matching ranges, 5,127 bytes of full coverage and completion exchanges; absent target audio row |
| [Provider eligibility and logging](normal-subscription/FINDINGS.md) | Numeric peer-vendor predicate and provider gate; six-byte legacy logging command, stored `log_stat` and bounded lifecycle; control ID 9 default case |
| [Controller tunnel](controller-route/FINDINGS.md) | AACP `0x17` selectors 8/16 request path and selector 8 response, namespace conversion and production-related gate; no retail acceptance or ordinary-phone-use claim |

Each group has a publication allowlist and an offline verifier. Static groups
publish bounded disassembly, exact byte hashes and selected instruction/table
checks. The capture group publishes structural metadata and payload hashes,
not native payloads or complete packets. `review.json` records independent
reviews and the refinements made during integration.

## Pinned private inputs

| Input | Bytes | SHA-256 |
| --- | ---: | --- |
| 9B47 RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| 9B47 SBD1 | 1,582,080 | `c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf` |
| 9B47 ACIB | 1,066,208 | `c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047` |
| iOS 27.0.1 / 24A446 `bluetoothd` | 13,058,800 | `5b90a9cb1f1b79cbc195476f0eeaecf2c9ffb47a7591465d8952693767cbf377` |
| Tahoe 25G342 existing capture | 3,337,232 | `7399ceda2b62d7224ffdc2462bd5534d1ec84afe05d5297aaa9909ec787123d2` |

Build/model labels are supplied provenance. Matching hashes establishes input
identity, not independent Apple signature verification. RKOF/ACIB locations are
extracted-image file offsets; SBD1 and Mach-O address mappings are explicit in
their groups. iOS preferred virtual addresses are not file offsets or an
observed ASLR address. None of the originals is distributed here.

## Reproduce

With Python 3.12 or later, from this directory, verify the published file set
and hashes without needing the private inputs:

```bash
python3 -B verify-evidence.py
```

To repeat every source-backed check, supply the exact original inputs:

```bash
python3 -B verify-evidence.py \
  --rkof /path/to/rkof.bin \
  --sbd1 /path/to/sbd1.bin \
  --acib /path/to/acib.bin \
  --bluetoothd /path/to/ios-27.0.1-24A446/bluetoothd \
  --capture /path/to/tahoe-25G342-fast-connect-off.pcapng \
  --out /tmp/airpods-audio-transport-verification
```

Inputs are read-only. Receipts go outside this package. The aggregate verifier
checks the exact published file set and nested manifests, then runs the groups
for which inputs were supplied and compares results with the stored receipts.
It clearly reports skipped source checks. Running without originals verifies
package integrity only; it is not a firmware or capture recheck.

Python optimization must remain disabled because the static verifiers contain
assertions. All tools use the standard library, make no network/device calls,
and neither execute nor emulate firmware. Byte checks reproduce the selected
evidence; they do not prove whole-program semantics, runtime feature enablement
or causal links between a diagnostic value and an audible crackle.

## Interpretation constraints

- Native event identifiers, AACP opcodes, debug selectors, graph properties and
  HCI vendor commands are different numeric namespaces.
- The 451-byte layout is relative to one MTIC descriptor's payload, after
  container parsing. Its histograms are four little-endian u16 values; the
  adjacent fifth slots are not explained by this copy.
- The legacy host parser's named histograms corroborate structure but do not
  supersede the concrete installed MTIC provider.
- The captured session is a Mac session. The phone evidence is compiled iOS
  code. Neither is a new observed Android audio-quality report.
- The provider peer gate, logger stored state and controller production-related
  gate are distinct. No diagnostic activation recipe is presented as tested.
- Unknown native payloads remain private. Public transfer receipts contain no
  addresses, serial numbers, personal device names, keys or complete assets.
