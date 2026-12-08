# Native IED state-change reports: bounded producer trace

## Confirmed finding

The 14 previously opaque IED Input2 messages are **firmware algorithm-state
events**. This follows the actual producer and its concrete send path in the
uploaded Pro 3 9B47 RTPF image, then checks every captured message against the
proven layout. It is not inferred solely from the observed byte patterns.

The producer is RTPF file offset `0x428c`. It reads the algorithm state at
object+8, the same source used by GET D9, and writes the state at report offset
21. A firmware debug string explicitly names the second field `_stateHint`;
its byte is copied from object+0x0a to report offset 22. In this capture all
hints are zero. Hint values beyond that remain uninterpreted.

The user reported the active left bud in their ear and the right bud on the
table. That supplies physical context; this pass does not derive a left/right
identity from LocationID 2 or attribute these messages to the right bud.
Classifier transitions do not establish that the user physically removed or
reinserted a bud at any particular timestamp.

## Pinned source and verification

- Image: `firmware-review/extracted/earbuds/FTAB/rtpf.bin`, 238,176 bytes.
- SHA-256: `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`.
- Capture SHA-256: `a701ba8c337b001a295e57f1a32d9629779d56618bdbe79fdee73b7169a89dbb`.
- `verify_state_events.py` verifies 15 byte anchors, 9 branch destinations,
  8 pointer words, 10 state-name strings, the descriptor shape, and all 14
  independently extracted live reports. All checks pass.
- `bounded-proof.txt` disassembles only the explicitly selected code ranges.
  Data tables and strings are printed as data.

## Exact 28-byte layout

Offsets include the external HID report ID.

| Offset | Bytes | Confirmed field |
|---|---:|---|
| 0 | 1 | HID report ID: 2 |
| 1 | 1 | Internal message type: 4 |
| 2 | 1 | Internal version: 1 |
| 3 | 1 | Internal body length: 16 |
| 4 | 8 | Little-endian engine clock value |
| 12 | 8 | Duplicate little-endian engine clock value |
| 20 | 1 | Firmware state grouping, defined below |
| 21 | 1 | Full IED algorithm state, from object+8 |
| 22 | 1 | `_stateHint`, from object+0x0a; this is **not padding** |
| 23 | 5 | Zero-filled padding in this producer |

At `0x42c4–0x42e6`, the firmware maps full state 1 or 8 to grouping 1,
full state 3 to grouping 3, and all other states to grouping 2. Accordingly,
grouping 1 cannot be treated as an unqualified IN_EAR flag, and grouping 2
cannot be assigned a single detailed off-ear state.

The full-state names are read from the firmware's table at `0x30e10`:

| Code | Firmware name |
|---:|---|
| 0 | DISABLED |
| 1 | IN_EAR |
| 2 | IN_EAR_DETECT |
| 3 | TABLETOP |
| 4 | IN_CASE_LID_CLOSED |
| 5 | IN_CASE_LID_OPEN |
| 6 | OFF_EAR |
| 7 | POCKET |
| 8 | IN_EAR_MAYBE |
| 9 | IN_EAR_TWO_LEDS |

The two clock fields are written from the same pair of source registers. The
worker obtains that value through its clock interface at `0x3cd6 → 0x2ec64`;
the concrete IED provider uses `0x22284`. This bounded pass establishes neither
the physical tick unit nor epoch, wrap behavior, or continuity across control
reconnects. Preserve the raw u64 values and use the phone's monotonic observation
timestamps for capture chronology.

## Emission trigger and send path

The producer is called after an algorithm input. At `0x3d8e–0x3d98`, the
worker skips it only when the input method returned zero **and** `_stateHint`
is zero. The normal optical path compares current state+8 with prior state+9
at `0x2744–0x2752`, converts inequality to a boolean, and returns it at
`0x2918`. The worker clears a nonzero state hint after processing at
`0x3ecc–0x3ed4`. This is a state-change/hint-triggered path, not a periodic
wear-state sampler.

The concrete IED provider vtable is `0x31d30`; its initialized pointer is also
present at `0x39310`. The producer follows two established publication paths:

1. `0x4378 → 0x2f5ae → vtable+0x28 → 0x222d0` computes the transmitted length
   as **report[3] + 12**, then calls the native input sender `0x158ec` with
   internal service ID 1 and flags 9. It also publishes to the internal service.
2. `0x4380–0x4388` explicitly passes **28 bytes** to vtable+0x2c (`0x22324`).
   This adapter first calls vtable+0x30 (`0x223b8`), whose message-type bit gate
   can forward through `0x2f4d8 → 0x158ec` with internal service ID 1 and flags 1.

The flags are kept numeric here; this pass does not assign new transport
semantics to them. Internal service ID 1 is the registered IED service in the
previous route proof. In this capture its WX route is service 7, generation 12,
connection 2. A future decoder must bind the dynamic provider rather than
hard-code the captured WX service number.

## Why 28 bytes when the descriptor declares 167?

The actual IED descriptor at `0x31cd8` declares Input2 ReportSize `0x0530`
bits × ReportCount 1, plus its report ID: **167 bytes**. The producer above
instead publishes an explicit 28-byte message, and its general publication
adapter derives the size from the internal payload-length byte plus 12.
Both facts are directly visible in this firmware and all 14 live reports use
that 28-byte form.

This establishes an implementation difference between the declared HID shape
and actual message length. It does not establish that HID ReportSize should
generally be interpreted as a maximum. A decoder should recognize this exact
28-byte type4/version1/body16 form, preserve other inputs as unknown, and never
pad these events to 167 bytes.

## Complete captured state timeline

Times are the phone's decoded-event observations after session start. Exact
underlying raw-packet observations and native clock words are retained in
`state-event-evidence.json`. All 14 reports have two matching clock words,
the expected grouping, and zero hints/padding.

| Event seq | Session seconds | Grouping | Full algorithm state | Hint |
|---:|---:|---:|---|---:|
| 100314 | 228.462287 | 2 | IN_EAR_DETECT (2) | 0 |
| 100397 | 234.025456 | 1 | IN_EAR_MAYBE (8) | 0 |
| 100614 | 234.445780 | 2 | IN_EAR_DETECT (2) | 0 |
| 100649 | 235.041401 | 1 | IN_EAR_MAYBE (8) | 0 |
| 102262 | 238.073907 | 1 | IN_EAR (1) | 0 |
| 112272 | 256.705475 | 2 | IN_EAR_DETECT (2) | 0 |
| 112346 | 263.671230 | 1 | IN_EAR_MAYBE (8) | 0 |
| 113966 | 266.720695 | 1 | IN_EAR (1) | 0 |
| 131845 | 299.980966 | 2 | IN_EAR_DETECT (2) | 0 |
| 131874 | 301.415582 | 1 | IN_EAR_MAYBE (8) | 0 |
| 133497 | 304.477564 | 1 | IN_EAR (1) | 0 |
| 203264 | 434.396727 | 2 | IN_EAR_DETECT (2) | 0 |
| 203304 | 437.123723 | 1 | IN_EAR_MAYBE (8) | 0 |
| 204905 | 440.124262 | 1 | IN_EAR (1) | 0 |

Counts: five IN_EAR_DETECT, five IN_EAR_MAYBE, four IN_EAR. There are no
markers tying these events to particular actions. The requested IED aggregate
interval falls between the third and fourth clusters, approximately
331.232–361.318 seconds. No type4 event is recorded inside that interval.
GET D9 later independently returns IN_EAR at 395.523 seconds. Neither an absence
of events nor that point read supplies a continuous physical wear-state record.

## Next implementation enabled by this evidence

The test app can passively show an automatic algorithm-state timeline with
the full firmware labels, raw state hint, and exact message bytes. It can
distinguish IN_EAR_MAYBE from IN_EAR and retain unknown input variants for
future work. No new firmware activation command is justified by this finding:
the messages already arrived in the current capture. This pass makes no app
changes or APK build.

## Reproduce

From the shared workspace root:

```bash
PYTHONPATH=firmware-review/pydeps python probe018-capture-225041-20261208/ied/state-events/verify_state_events.py \
  --firmware firmware-review/extracted/earbuds/FTAB/rtpf.bin \
  --capture-statistics probe018-capture-225041-20261208/ied/capture-statistics.json \
  --out probe018-capture-225041-20261208/ied/state-events \
  --disassemble
```

Omit `--disassemble` and `PYTHONPATH` to run the stdlib-only verification.
