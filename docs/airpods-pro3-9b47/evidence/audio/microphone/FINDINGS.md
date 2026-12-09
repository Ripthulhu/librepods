# 9B47 microphone packet batching and timestamp adjustment

## Result

The compiled AMP uplink packetizer batches **four encoded access units** before
returning a packet. Its constructor supplies this count directly; it is not
inferred from a host receive-time graph. With the already traced 24,000 Hz /
180-sample encoder descriptor, a full batch represents **30 ms of source
audio**. That is a batching interval, not measured end-to-end microphone delay
and not the downlink Game Mode buffer target.

The packetizer retains a partial batch when the encoder supplies no further
unit. It also has a separately armed, one-shot operation that changes the
additive timestamps used on subsequent units. Neither operation resamples the
encoded audio.

These are static findings in the supplied AirPods Pro 3 / 9B47 RKOF image:

- Length: 2,546,848 bytes.
- SHA-256: `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
- Addresses below are file offsets in that exact Thumb image.

## What is new relative to the repository

Repository baseline: `Ripthulhu/librepods` commit
`dcf1a63336a5adbc4b140ac80a452f1318f516e0`.

The reviewed `android/HQ-COMMUNICATION.md` already documents 24 kHz / 180
samples in the firmware and the current Android decoder's 480 reconstructed
values per 7.5 ms unit. The existing protocol reference already distinguishes
the microphone encoder from other codec namespaces. Neither reference explains
the fixed four-unit AMP batch, retained partial batches, native count packing,
or the one-shot timestamp adjustment below.

This finding does **not** solve the 180-versus-480 reconstruction question and
does not justify changing Android's current PCM presentation rate.

## 1. Concrete construction chooses four units

The stream factory at `0x1061ac` obtains a stream kind through its virtual
method and dispatches through the halfword table at `0x1061cc`. Stream kinds 8
and 9 reach `0x1062a6`. This path first requires codec byte `stream+0x94 == 5`,
then checks kind byte `stream+0x96` (`0x1062e2–0x1062fa`).

For kind 9, the construction path:

| Offset | Operation |
|---|---|
| `0x106312–0x10631a` | Supplies count 4 and native buffer capacity `0x158` (344 bytes) |
| `0x10632a` | Calls base constructor `0x108648` |
| `0x10632e–0x106340` | Initializes additive timestamp offset, reference words, and flags to zero |
| `0x106344`, `0x10693a–0x10693e` | Installs vtable `0x23882c + 8 = 0x238834` |

The constructor stores the supplied count at `processor+0xab`, maximum encoded
unit length 78 at `+0xa8`, accumulated byte count zero at `+0xa4`, and collected
unit count zero within that initialized word (`+0xa7`). The installed vtable's
packet-production slot `+0x10`, word at `0x238844`, points to `0x108704`.
That function's assertion paths name
`uplink_processor_24k_7p5ms_amp.cpp` through string `0x2512be`.

The capacity is consistent with the maximum native body:

```text
12-byte native header + 4 × (4-byte timestamp + 1-byte length + 78 bytes)
= 344 bytes
```

This is the native packetizer buffer, not a complete L2CAP SDU-size claim.

Kind 8 takes a different branch at `0x1068fc`, supplies count 2 and capacity
238 (`0xee`), and installs vtable `0x238864 + 8`. Its packet producer is
`0x1089c0`, whose source assertions name
`uplink_processor_24k_7p5ms_haos.cpp`. The two-unit construction is not an
established host switch for halving the AMP packet duration.

### Connection to the existing encoder/setup route

The already known translator at `0x10f7d8` maps input codec `0x82` to internal
codec 5. Callback `0x10f728` invokes it, writes kind 9 into its 32-byte stream
configuration, and passes that configuration to `0x105da4`. That routine calls
stream constructor `0x111f40`; `0x111f80–0x111f84` copies the 32-byte
configuration into `stream+0x94`.

This traces the configuration representation into the factory's codec/kind
checks. It is not a new complete trace from a particular received AACP Start
packet to the callback. The existing encoder builder `0x10c060` requires codec
5 and supplies `aace`, 24,000 Hz, mono, 180 samples, and maximum 78 encoded
bytes. These constants agree with the selected packetizer's contract.

## 2. A partial batch waits for more encoder output

`0x108704` starts by setting the returned length to zero. On the active,
supported path it selects the next record position using the existing
accumulated byte count. The loop:

1. Compares collected count `+0xa7` against configured count `+0xab`.
2. Calls encoder virtual slot `+8` with an available capacity of 78 bytes.
3. If the returned length is nonzero and within that capacity, writes the
   returned sample-position value plus the current additive offset, then
   advances the stored count and byte total.
4. If the encoder returns zero bytes, exits the loop. A count mismatch returns
   no packet and leaves the already collected units and byte total intact.
5. Only once the count matches does it write the completed native header,
   return a nonzero body length, and clear the batch counters.

Key spans are `0x108750–0x1087bc` (collection), `0x1087d4–0x1087e4`
(empty-read exit and completion test), and `0x10882c–0x108850` (length and
counter reset). The failed length-capacity branch also leaves the returned
length zero; malformed encoder output is not treated as a completed batch.

The common uplink processing loop uses this producer through virtual slot
`+0x10` (`0x1084f0–0x1084f8`, outlined helper `0x1d1236`). A null returned
packet ends that invocation before its send path.

Thus a host receive gap need not correspond one-to-one with a codec/AU loss:
this producer can wait with earlier complete units still held in its partial
batch. Under an assumed steady 7.5 ms unit supply, collecting the remaining
three units after the first takes 22.5 ms. That arithmetic is a scheduling
illustration, not an observed latency or a claim about actual encoder readiness.

## 3. Native body format carries an explicit unit count

The offsets here are **relative to the native body returned by `0x108704`**.
This pass does not trace every subsequent transport wrapper; do not transplant
these offsets into an Android full-SDU parser.

| Offset | Size | Traced value |
|---:|---:|---|
| 0 | 2 | Little-endian `0x0058` |
| 2 | 2 | Little-endian type `1` |
| 4 | 2 | Accumulated record bytes plus 6; total native body length minus 6 |
| 6 | 2 | Low 12 bits `0xb18`; high nibble contains collected AU count (4 for this construction) |
| 8 | 4 | `low32(floor(clock_u64 / 1000))`, written after packet completion; division precedes truncation |
| 12 onward | Variable | Repeated little-endian u32 position, u8 encoded length, encoded bytes |

The builder's `0x00010058` literal is at `0x108928`; record timestamps are
written at `0x10879a–0x10879e`, count packing at `0x10880c–0x108816`, and
the body clock at `0x108844–0x10884c`. The divide denominator is set by
outlined helper `0x1ccaa0`, and `0x1a508` performs the unsigned 64-bit divide.
The queried clock's epoch and physical units are not independently established
here. The body clock and per-unit position values are separate fields.

The constant `0xb18` is preserved as an uninterpreted format word. Its bits are
not independently assigned codec/rate/channel names by this pass.

## 4. A one-shot reference adjustment shifts later unit timestamps

The vtable's slot `+8` points to `0x1086e4`. That setter stores two supplied
reference words at `processor+0xb0/+0xb4` and sets pending byte `+0xae = 1`.
The packet builder checks the pending flag **after** it has formed the current
packet and written that packet's positions.

For a positive signed difference `d` between the body-clock word and the saved
reference word, the code at `0x1088a2–0x1088da` calculates:

```text
q = floor((d + 15) / 30)
unit_advance = floor((15 × q × 2000) / 7500) = 4 × q
new_additive_offset = saved_position + 180 × unit_advance
                      - last_position_written_in_this_packet
```

The stated algebraic simplification applies where the intermediate 32-bit
arithmetic does not overflow. The firmware uses 32-bit arithmetic; it does not
perform an arbitrary-precision calculation. It writes the resulting additive
offset to `+0xb8`, then clears the pending byte at `0x1088fa`. A nonpositive
signed difference takes the source assertion path at `0x10891e`.

Subsequent records add the new offset to the encoder-supplied position. The
adjustment does not rewrite the encoded bytes or the current packet's already
written records. The external lifecycle or message that invokes this setter
has not been established here. It must not be presented as a remotely
available resynchronization command.

## Practical implications and limits

- Keep microphone packet count, AU count, per-AU positions, body clock, and
  host arrival time as separate diagnostic quantities.
- Four-AU packing is an independent contribution to uplink delivery timing;
  a requested 15 ms playback target does not imply 15 ms microphone packets.
- Do not infer dropped source audio from a host packet gap without examining
  the AU positions and lifecycle. Partial batches and timestamp adjustment
  are concrete alternative mechanisms in this processor.
- Do not change the existing Android parser's full-SDU offsets from this
  native-body layout; wrapper placement requires its own capture/trace.
- Do not replace the live parser's variable-AU handling with a global
  four-unit assertion. This proof covers one concrete 9B47 AMP construction,
  not all AirPods firmware or every transport path.
- No fresh microphone capture, acoustic test, device command, APK build,
  firmware emulation, or decoded-frequency validation was performed.

## Verification

Run `python3 verify_microphone.py --rkof /path/to/rkof.bin` to check the pinned
image identity, bounded byte anchors, named strings, vtable words, switch-table
entries and branch targets. The accompanying disassembly supports manual
control/data-flow review. The verifier is not a firmware emulator or proof of
live host negotiation.
