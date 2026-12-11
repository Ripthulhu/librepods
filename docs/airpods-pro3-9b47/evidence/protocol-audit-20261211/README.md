# 11 December 2026 protocol-audit evidence

This package supports [the correction reference](../../protocol-corrections.md).
It uses the same pinned **AirPods Pro 3 / 9B47** extracted images as the earlier
research. No new firmware image, physical capture, app change, device request,
or hardware validation is implied.

## Package map

| Group | Proof | Method |
| --- | --- | --- |
| [ReceiveBuffer](receive-buffer/FINDINGS.md) | Opcode-9 value ingress; u16 target; 15–1000 local validation; halfword storage/propagation | 28 region hashes, 12 anchors, 49 direct branch targets, 72 literal words; exhaustive source-derived u16 validation model |
| [Control dispatch](control-dispatch/FINDINGS.md) | 66-entry table; catalog IDs with direct/common-gate return paths | Six region hashes, decoded table/conditional destinations and actual return epilogue |
| [MTIC collector modes](mtic/FINDINGS.md) | Alternate-mode counter sources, narrowing and common cache copies | 15 region hashes, 46 anchors, seven pointer/literal words; actual instruction replay for three controlled modes |
| [Stem classifier and source words](stem/FINDINGS.md) | Named internal double/triple values; conditional AACP conversion; input-frame/header-clock separation | Two image hashes, 23 anchors, 13 pointers, named strings and 21 bounded disassembly ranges |

## Input identities

| Extracted member | Bytes | SHA-256 |
| --- | ---: | --- |
| `rkof.bin` | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| `rtpf.bin` | 238,176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |

Hashes establish exact input identity, not independent Apple signature
verification. Code locations are extracted-image file offsets; runtime RAM
addresses and initialized-data mappings are identified separately. Stored
Thumb pointers have their low bit set.

## Reproduce from separately supplied images

Run from this directory with Python 3 and without optimization (`-O`). The
first three verifiers use only the standard library. The stem disassembly
requires Capstone 5; the controlled replay was run with Unicorn **2.1.4**.
Put generated receipts outside the checked-in evidence:

```sh
python3 -B receive-buffer/verify_receive_buffer.py \
  --rkof /path/to/FTAB/rkof.bin --out /tmp/receive-buffer-verification.json
python3 -B control-dispatch/verify_control_dispatch.py \
  --rkof /path/to/FTAB/rkof.bin --out /tmp/control-dispatch-verification.json
python3 -B mtic/verify_collector_modes.py \
  --rkof /path/to/FTAB/rkof.bin --out /tmp/mtic-mode-verification.json
python3 -B mtic/replay_collector_modes.py \
  --rkof /path/to/FTAB/rkof.bin --out /tmp/mtic-mode-replay.json
python3 -B stem/verify_stem_completion.py \
  --firmware-dir /path/to/FTAB --out /tmp/stem-completion-verification
```

The static verifiers read source bytes; their branch/arithmetic models are not
firmware execution. The MTIC replay executes the original collector and
callback, with controlled property replies/mode API results and substituted
synchronization/completion I/O. It does not execute the UARP asset builder,
simulate a complete device, or prove that a live session reaches an offer.
Its findings list every substituted boundary.

The evidence contains selected disassembly, exact byte anchors, pointer checks,
synthetic replay inputs and derived results. It excludes complete firmware,
private captures, device identifiers, keys and complete native telemetry
assets. Earlier proof bundles and receipts remain unchanged; the current
references link the corrections rather than rewriting the historical inputs.
