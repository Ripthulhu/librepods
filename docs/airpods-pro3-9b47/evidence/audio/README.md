# Audio firmware evidence

This bundle supports [Audio timing, microphone packets and diagnostics](../../audio-runtime.md)
for the supplied AirPods Pro 3 / 9B47 images. Research date: **9 December 2026**.
It contains bounded disassembly, exact image identities, verification
specifications, source-derived arithmetic examples and offline verifiers.
Complete firmware images and private user captures are not included.

## Contents

| Directory | New evidence |
| --- | --- |
| [receiver](receiver/FINDINGS.md) | Source-clock PI operation order, initialized coefficients, target update, history and reset scopes, raw-zero conversion |
| [microphone](microphone/FINDINGS.md) | Four-AU AMP construction, partial-batch retention, native packet layout and one-shot adjustment of later AU positions |
| [diagnostics](diagnostics/FINDINGS.md) | Local DSP graph reset mapping, startup concealment state, zero-attempt histogram case and internal shutdown log |
| [controller](controller/FINDINGS.md) | ACIB dispatch, clear-after-read sink summary, consuming error-ring accounting and the bounded AACP `0x50` default case |

Each group includes a findings document, a bounded instruction listing, a JSON
specification, a Python verifier, a verification receipt and a payload manifest.
The receiver group also includes explicitly source-derived arithmetic examples.
The [review record](review.json) records the independent semantic reviews and
small clarifications applied afterward.

## Source images

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| `rkof.bin` | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| `sbd1.bin` | 1,582,080 | `c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf` |
| `acib.bin` | 1,066,208 | `c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047` |

RKOF/ACIB Thumb code locators are file offsets with the checked zero-based code
interpretation. ACIB interrupt-mask helpers require Thumb M-class decoding.
SBD1 AArch64 code locators are file offsets; VM pointers use the image footer's
segment mapping. In particular, initialized D1DATA must not use the executable
TEXT bias. Internal RAM addresses are explicitly identified in the findings.

## Reproduce the checks

Use Python **3.12** with assertions enabled; no third-party packages are needed
for verification. From this directory, the public package check is:

```bash
python3 -B verify-evidence.py
```

It checks the exact public file set, SHA-256/size entries in the top-level and
nested manifests, and reproduces the published clock arithmetic examples. It
reports all firmware checks as **skipped** when the original images are absent.
A matching public manifest is a consistency check, not independent proof of
the underlying firmware's identity or behavior.

With the exact original extracted images available locally:

```bash
python3 -B verify-evidence.py \
  --rkof /path/to/rkof.bin \
  --sbd1 /path/to/sbd1.bin \
  --acib /path/to/acib.bin \
  --out /tmp/airpods-9b47-audio-verification
```

The four image-backed analyses cover **84 bounded byte regions**, direct
branches, anchors, literal words, dispatch entries and the decoder's mapped
vtable. The checks reject a different source-image hash. `--rkof` alone runs
receiver and microphone checks; `--sbd1` runs decoder checks; controller checks
require both RKOF and ACIB. Output receipts must be outside this evidence tree.

The verifiers read the firmware without modifying or executing it. They send
no device requests and perform no network access. Byte and table assertions
make the reviewed evidence reproducible; they do not automatically prove every
semantic claim in the prose, model the complete control loop, establish a host
transport, or measure acoustic latency. Stored receipts record the source-image
verification performed during this pass and do not replace a fresh run.

## Publication boundary

`MANIFEST.json` lists every published payload, including the group manifests,
this README, the review record and the aggregate verifier. The top-level
manifest excludes itself. Extraction helpers, full images and scratch notes
are intentionally outside the package. Source-derived models are labeled as
such and are not represented as hardware observations.
