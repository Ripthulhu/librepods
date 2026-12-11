# Stem classifier completion and report 01 source words

## Scope and result

This static follow-up uses the pinned **AirPods Pro 3 / 9B47** extracted RTPF
and RKOF images. It closes two gaps in `stem-input.md`:

1. Internal Neo classifier **2 is DoubleClick** and **4 is TripleClick** in
   the named RTPF completion paths. The RKOF forwarding conversion table maps
   those values to AACP event **06** and **07** respectively. These names are
   firmware-derived; no new live capture is claimed.
2. Neo report 01 / neorelay D1 bytes **12–19** are a copy of the current input
   frame's first two words. They are separate from the clock result written to
   header bytes 2–9. The source words' physical units, epoch and relation to
   the header clock are not established by this trace.

No device commands were sent. This pass does not resolve natural wear-state
restoration or prove classified delivery while the buds are out of ear.

## Inputs and reproduction

| Image | Length | SHA-256 |
|---|---:|---|
| RTPF | 238176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |
| RKOF | 2546848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |

Run with Python 3 and Capstone 5 installed:

```sh
python3 verify_stem_completion.py --firmware-dir /private/FTAB --out verified
```

The directory must contain the pinned `rtpf.bin` and `rkof.bin`. The verifier
checks full-image hashes, 23 exact instruction anchors, 13 pointer values,
named strings, the report-kind dispatch and the six-byte conversion table.
It regenerates `verified/verification.json` and 21 bounded disassembly ranges
in `verified/bounded-proof.txt`. It does not emit either complete image.

All code addresses below are extracted-image offsets. The sole RAM mapping
used is RTPF initialized DATA file `0x38000` → RAM `0x20a00000`; the clock
object RAM `0x20a00700` therefore resolves to file `0x38700`.

## 1. Double/triple names come from classifier stores, not guessed ordering

The completion branches are inlined into the Neo frame processor. The logging
function-name literals identify them, while the actual stores establish their
numeric result:

| Completion path | Immediate supplied to helper | Name literal reference |
|---|---:|---|
| RTPF `0x28b18` | 1 | `0x28d70` → `_evaluateGestureSingleClick` |
| RTPF `0x28af6` | 2 | `0x28d88` → `_evaluateGestureDoubleClick` |
| RTPF `0x28ad4` | 4 | `0x28d80` → `_evaluateGestureTripleClick` |

Each calls helper `0x2ee18`. Its instruction at `0x2ee1a` stores the supplied
byte at algorithm object `+0x25`. The common continuation at `0x28b86` makes
`fp = algorithm + 0x25`. `_sendAlgsOutput` reads that byte at `0x293ea` and
stores it at output `+2` at `0x293f4`, marking the output valid at `+0`.

The existing mapped-state gate remains: algorithm `+0xd4` must equal 2 at
`0x293c6–0x293cc`. This result does not bypass that gate or change the prior
off-ear qualification.

The frame consumer packs output valid/edge/classifier into an 11-byte local
structure at `0x26700–0x26728` and dispatches kind 0. Neo vtable slot `+0x2c`
is `0x26ca5` (Thumb); kind 0 selects `0x26cd6`. That serializer writes the
edge/classifier pair to report bytes 10/11 and emits exactly 20 bytes.

### AACP conversion is separate and conditional

RKOF data at `0x24266c` is:

| Internal value | Converted AACP 0x19 event |
|---:|---:|
| 1 | `05` |
| 2 | `06` |
| 3 | `08` |
| 4 | `07` |
| 5 | `03` |
| 6 | `04` |

The normal forwarder reads its internal event byte at object `+0x1d`, subtracts
one, bounds the index to 0–5, and loads this table at `0xe95ba–0xe95d2`.
It passes the resulting event to `0x96260` at `0xe95e2`. That adapter preserves
the event argument while converting its separate bud value, then branches to
`0x7ac24`. The serializer writes opcode `0x19`, the event byte and the bud byte
in that order at `0x7ac70`, `0x7ac7a` and `0x7ac82`.

The known swipe forwarder also refers to the same table at
`0x16bb4e–0x16bb66`. The two call sites are conditional forwarding paths; the
table is not proof every classifier output reaches a host under every state.
This pass does not newly close the entire RTPF-to-RKOF classifier transport.
The observed 1/3/5/6 correlations remain the live evidence for that association.

The earlier raw captures did not contain codes 2 or 4. Their new names should
use provenance such as `firmware_named_classifier_9B47`, while retaining
`observed_marker_correlation_9B47` for the previously marked observations.
Unknown future codes still need preservation as raw values.

## 2. Report 01 has two separately sourced eight-byte words

The report's final eight bytes are structurally explained by an uninterrupted
copy path:

| Step | Exact source → destination | Instructions |
|---|---|---|
| Input adaptation | Mando message `+5/+9` → adapted frame `+0/+4` | `0x25e16–0x25e26` |
| Frame reception | frame `+0/+4` → Neo engine `+0x30/+0x34` | `0x266a2–0x266b6` |
| Valid result packing | engine `+0x30/+0x34` → result `+3/+7` | `0x26704–0x26716` |
| Report serialization | result `+3/+7` → report `+12/+16` | `0x26ce4–0x26cf4` |

The result's valid/edge/classifier bytes occupy `+0/+1/+2`; the paired source
words follow at `+3/+7`. There is no scaling, subtraction or clock query in the
copy chain. Report bytes 12–19 are therefore neither padding nor another copy
of the dispatch-time header assembled by this serializer.

By contrast, the serializer begins by calling driver vtable slot `+4` at
`0x26cb8` through helper `0x2f5ce`. Construction binds that driver to vtable
`0x338c4`, whose slot `+4` is `0x27aa9`. That adapter invokes clock object
`0x20a00700` slot `+0x0c`; its initialized vtable maps the read to `0xf200`.
The returned pair in `r0/r1` becomes report bytes **2–9** via `0x26cd8` and
header helper `0x2f668`. Report byte 0 is 01, byte 1 is the current per-report
counter, and the engine's counter then increments.

### Safe decoder naming

The new bounded evidence supports calling bytes 12–19 **`source_frame_word`**
(raw little-endian u64), with both original u32 words retained if desired.
It does not establish a physical sample time or permit a direct subtraction
from the header clock as a latency measurement. In particular, this pass does
not prove common units, epoch, synchronization, reset behavior or continuity
across reconnects. Keep the existing cautious header-clock unit guidance.

## Documentation integration

The [stem-input reference](../../../stem-input.md) incorporates these two
corrections. Named classifier values and source-word provenance are static
results; existing capture counts and their missing double/triple samples are
unchanged. The off-ear restoration warnings remain unchanged.
