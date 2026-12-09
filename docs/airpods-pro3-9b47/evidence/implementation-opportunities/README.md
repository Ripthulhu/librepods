# Implementation-opportunity evidence

This package supports [Useful LibrePods additions from the 9B47 research](../../implementation-opportunities.md),
dated **9 December 2026**. It compares pinned Apple host/firmware paths with
current application source to identify useful features and specific correctness
gaps. It contains four independently reviewable groups.

| Group | New result | Remaining boundary |
| --- | --- | --- |
| [Gestures](gestures/FINDINGS.md) | Six mask bits, per-peer ownership, native media/call dispatcher bypass, single-press takeover's double/triple suppression, and current app integration gaps | Separate swipe consumer, mode gates, calls and multipoint prevent a blanket claim about every native side effect |
| [Camera](camera/FINDINGS.md) | AACP gesture → accessory event 9 → subscribed XPC recipient; unsupported reverse sender and dormant app camera flow | Exact native Apple activation and a working Android camera adapter remain unproved |
| [Case / charging](case/FINDINGS.md) | Firmware and host support for battery statuses 5/6, current status-6 parser gap, and persistent opcode-0x59 time-window parser/consumer | Status-0 failure ambiguity; override epoch, host writer and physical charging effect |
| [Service closure](reliability/FINDINGS.md) | Current receive path rejects the valid logical service-4 close before acknowledgement or retirement | Static source audit; no newly reproduced connection failure or cause attribution |

The recommended audio-quality archive/parser work uses the preceding
[audio enablement package](../audio-enablement/README.md); it is not duplicated
here. Complete firmware/host images, private captures, device identifiers, APKs
and local preparation helpers are excluded. The optional gesture excerpt
extractor is portable and only reads inputs supplied by its caller.

## Source identities

| Input | Bytes | SHA-256 / revision |
| --- | ---: | --- |
| AirPods Pro 3 / 9B47 RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Supplied iOS 27.0.1 / 24A446 `bluetoothd` | 13,058,800 | `5b90a9cb1f1b79cbc195476f0eeaecf2c9ffb47a7591465d8952693767cbf377` |
| LibrePods application source | Per-file lengths/hashes in group specifications | [`12c7de6763dfa473e0d0afcce3ba94f385272449`](https://github.com/Ripthulhu/librepods/commit/12c7de6763dfa473e0d0afcce3ba94f385272449) |

Build labels are supplied provenance. Hash checks establish input identity, not
independent signature verification. RKOF addresses are extracted-image offsets;
the camera host proof uses preferred Mach-O virtual addresses and resolves
segments/chained fixups. The charging host proof records both file offsets and
the pinned image's preferred address relationship. RAM, packet, file and virtual
addresses must remain distinct.

## Verify the package

From this directory, with Python 3.12 or later:

```bash
python3 -B verify-evidence.py
```

This verifies the exact file set and all root/nested manifest lengths and
hashes. It explicitly reports source checks as skipped when their original
inputs are absent.

To reproduce every source-backed check:

```bash
python3 -B verify-evidence.py \
  --rkof /path/to/rkof.bin \
  --ios-bluetoothd /path/to/ios-27.0.1-24A446/bluetoothd \
  --repo /path/to/librepods \
  --out /tmp/airpods-implementation-verification
```

The aggregate runner compares each generated JSON receipt with its published
counterpart. All four source groups must run for `all_source_checks_run` to be
true. A later checkout is acceptable only if the audited application files
still have the pinned contents. Output is written outside this evidence
directory; the inputs remain read-only.

The verifiers use Python's standard library. The optional gesture disassembly
extractor accepts a caller-supplied Capstone installation; it is unnecessary
for verification. Do not run optimized Python. None of these checks executes
the app or firmware, sends a device request, proves every firmware path, or
validates the proposed camera, charging or gesture feature on hardware.

The gesture decision table is an explicitly scoped transcription of the traced
general consumer. It is not independent firmware execution and does not model
the separate swipe-family path. Service closure is a source-identity audit
against the existing [protocol evidence](../../stem-input.md#peer-service-closure-is-terminal).
