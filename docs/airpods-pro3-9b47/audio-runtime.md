# Audio timing, microphone packets and diagnostics

This reference records the **9 December 2026** audio follow-up on the supplied
AirPods Pro 3 / **9B47** firmware. It extends the existing
[AAC-ELD integration](../../android/AAC-ELD-XPOSED.md),
[Game Mode](../../android/GAME-MODE.md) and
[HQ communication](../../android/HQ-COMMUNICATION.md) work with receiver,
microphone and controller implementation evidence.

These are **static firmware findings**. No new listening session, acoustic
latency measurement, microphone recording or device command was performed for
this pass. The findings do not establish the cause of the earlier intermittent
crackle, a new stability fix, or a change to the selected 15 ms target.
The associated commit changes documentation and offline evidence tools only.

The [11 December correction pass](protocol-corrections.md) separately establishes
the control's 16-bit validation and qualifies the later MTIC interpretation by
collector mode. The subsequent [clock and sensor follow-up](clock-and-sensor-followup.md)
closes the installed tracker's two limits, its PLL/ASRC setup selector and the
PLL baseline calculation. The controller and decoder routines below retain
their original scope; these findings do not establish the cause of the
reported distortion.

The later [audio lifecycle trace](audio-lifecycle.md) closes installed stream
callers, the tracker's state-dependent public operations, cancellation and
completion failures, and DSP client-request aggregation. It qualifies a
generic “tracker start”: a start cancelling a pending stop skips the actual
initializer. The ordinary host pause/resume mapping remains open.

## What this pass establishes

| Area | New result | Practical consequence |
| --- | --- | --- |
| Playback clock correction | Changing the target updates the target field while retaining the controller's integral and history | A target change is not a full timing reset; distinguish it from starting the timing tracker |
| AMP microphone packetization | The traced codec-5/kind-9 constructor selects four AUs per native packet | Four 7.5 ms AUs represent 30 ms of source audio, independently of the music playback target |
| Microphone continuity | A partial batch survives an empty encoder read; an internal setter can adjust later AU positions | Packet arrival gaps, encoded-unit loss and position adjustments are different observations |
| Decoder diagnostic lifecycle | Reset notification 5 maps to the local DSP graph's upward `prme → runn` transition | Reset boundaries must be tied to the graph state, not assumed for every Android pause/resume |
| PLC histograms | The last PLC bucket accepts zero attempts as well as eight or more | Labeling it only “8+ concealed frames” would misrepresent the data |
| Controller diagnostic reads | One handler clears its collected state; another consumes a ring's pending-count accounting | Repeated reads change what a later observer sees |

The detailed findings, pinned byte ranges, disassembly, source identities and
standard-library verifiers are in the [audio evidence bundle](evidence/audio/README.md).
Code addresses below are file offsets unless explicitly identified as virtual
or RAM addresses. Numeric namespaces remain separate: DSP properties, internal
stream kinds, controller HCI opcodes and AACP opcodes are not interchangeable.

## 1. Playback target changes retain clock-controller state

The [subsequent command-handler trace](evidence/protocol-audit-20261211/receive-buffer/FINDINGS.md)
shows that control `0x0b` consumes the low unsigned 16 bits of the canonical
four-byte value, allowing **15–1000 ms inclusive** before invoking its
peer-property setter. Out-of-range values skip that setter and are not clamped.
The [later active-target follow-up](audio-start-and-targets.md#1-receivebuffer-has-a-separate-active-target-route)
shows that a separate common tail can still change the active target for values
above 1000; its callback has a minimum-15 check only. Zero is rejected by both
inspected routes. These branch checks do not measure a physical buffer floor,
accepted end-to-end delay or stable target.

The RKOF implementation named `A2DPSourceCorrectionCalculator.cpp` contains
a proportional/integral calculation at `0x12d128`. In the ordinary active
calculation path, its operation order is:

```text
raw_output  = truncate((old_integral + Kp × residual) / scale)
new_integral = old_integral + Ki × residual
```

The output uses the **old** integral. For the initialized tuning, the binary32
values are approximately `Kp = 0.01319468953`, `Ki = 0.00003947842561` and
`scale = 3.332999945`. The target conversion is **12,288 internal ticks per
millisecond**. That conversion alone does not assign units to the raw output;
the later [installed tracker/PLL trace](clock-and-sensor-followup.md#1-the-audio-correction-path-has-two-limits)
connects the ordinary output to a native frequency-adjustment argument.

The target-change branch at `0x12cfd8–0x12cffc` writes the new target at
object `+0x128`. That branch neither clears the integral at `+0x168` nor
recreates the history sentinel. A zero instantaneous residual can therefore
coexist with a nonzero correction from accumulated state. This is normal
stateful controller behavior, not evidence that the controller becomes unstable
over a long listening session.

There are several distinct reset scopes:

| Path | Observed effect |
| --- | --- |
| Construction | Initializes the history index to `0xffff`; the initial calculation is suppressed |
| Calculation with virgin history | Returns raw zero without changing the integral; its wrapper then appends history |
| Actual timing-tracker start implementation | Reaches calculator initialization through virtual dispatch, clearing the integral and calculation bookkeeping without explicitly recreating the virgin-history sentinel; a public start cancelling a pending stop skips this implementation |
| Timing-offset hint | Clears the calculation counter at `+0x124`; it does not clear the integral or history |
| Target-value change | Updates the target; this branch does not perform those reset operations |

The ordinary downstream tracker maps **raw zero to native value 1**, so raw
zero must not by itself be described as “no hardware request.” The
[later trace](clock-and-sensor-followup.md) establishes two limits after the PI
calculation: a total-deviation cap and a per-operation step cap. A request
reduced to zero by those limits takes `_updateComplete` without scheduling a
PLL adjustment in that branch. The installed backend interprets its nonzero
argument relative to an initialized PLL baseline. Correction cadence,
closed-loop convergence and the complete host pause/resume mapping remain open.

The [source-derived arithmetic examples](evidence/audio/receiver/arithmetic-examples.json)
illustrate the retained integral. They are neither firmware execution nor a
simulation of the complete clock loop. For implementation or experiments, log
the target change and tracker lifecycle separately; do not introduce periodic
resets based only on the existence of an integral.

**Proof:** [receiver findings](evidence/audio/receiver/FINDINGS.md),
[bounded instructions](evidence/audio/receiver/bounded-proof.txt),
[verification specification](evidence/audio/receiver/proof-spec.json).

## 2. The traced AMP microphone producer batches four AUs

The RKOF factory at `0x1061ac` selects a native AMP producer for **internal
codec 5 / kind 9**. The construction branch supplies **four AUs**, a
**344-byte native buffer**, and a maximum encoded AU length of **78 bytes**.
The installed producer vtable is `0x238834`, with its packet-production method
at `0x108704`. An assertion filename identifies the implementation as
`uplink_processor_24k_7p5ms_amp.cpp`.

The corresponding descriptor is 24,000 Hz, mono, 180 source samples per AU:

```text
180 / 24,000 = 7.5 ms per AU
4 × 180 / 24,000 = 30 ms of source audio per complete native batch
344 = 12-byte header + 4 × (4-byte position + 1-byte length + 78-byte maximum AU)
```

**30 ms describes the source audio represented by this batch.** It is not a
measured microphone end-to-end delay, nor the 15 ms downlink Game Mode target.
If AUs become ready sequentially every 7.5 ms, the first waits through three
additional AU intervals before the batch completes; that 22.5 ms example is an
explicit scheduling assumption, not a measured firmware latency.

### Empty encoder reads preserve a partial batch

The producer returns no packet until its accumulated AU count reaches the
configured count. If the encoder supplies no AU, the producer can return with
already collected AUs and their accumulated length retained. It clears the
batch counters when a full packet is produced.

This means a gap between host packet arrivals does not, by itself, prove a
matching gap in encoded audio. Useful microphone diagnostics should retain
arrival time, native batch size, individual AU lengths, individual AU positions
and body clock separately.

### Native body layout

These offsets begin at the **native producer body**, not at the start of an
entire L2CAP SDU. Subsequent transport wrapping is not traced by this result.

| Offset | Size | Producer field |
| --- | ---: | --- |
| `0` | 2 | Little-endian `0x0058` |
| `2` | 2 | Type `1` |
| `4` | 2 | AU-record bytes plus six, equivalent to native body length minus six |
| `6` | 2 | Low 12 bits `0xb18`; high nibble is the AU count, four in this construction |
| `8` | 4 | `low32(floor(clock_u64 / 1000))`, taken on batch completion; division precedes truncation |
| `12...` | Variable | Repeated u32 position, u8 encoded length, encoded AU bytes |

The `0xb18` format bits and the clock's epoch/physical units remain unassigned.
An Android parser must continue to respect its actual received envelope and
variable lengths; these native-body offsets do not justify shifting its
existing SDU offsets or globally requiring four AUs.

### A one-shot adjustment changes later AU positions

An internal virtual setter at `0x1086e4` saves a reference and marks an update
pending. The producer handles that request **after writing the current batch's
AU positions**. For a positive signed difference `d` between its body clock and
the saved reference, the bounded arithmetic includes:

```text
q = floor((d + 15) / 30)
unit_advance = floor((15 × q × 2000) / 7500) = 4 × q
new_offset = saved_position + 180 × unit_advance - last_position_in_current_batch
```

The simplified equality assumes no intermediate 32-bit overflow. The pending
flag is then cleared and the additive offset affects later records. This does
not resample encoded audio or rewrite positions already stored in the current
packet. The setter's external trigger is unresolved, so this is not a documented
remote “resync” command.

Kind 8 selects a different HAOS class with two AUs and a 238-byte buffer.
That separate construction does not establish a host-accessible way to halve
AMP batching. This pass also does not resolve the existing 180-source-sample
versus 480-reconstructed-value question in
[HQ communication](../../android/HQ-COMMUNICATION.md); it supplies no new basis
for changing Android's PCM presentation rate.

**Proof:** [microphone findings](evidence/audio/microphone/FINDINGS.md),
[bounded instructions](evidence/audio/microphone/bounded-proof.txt),
[verification specification](evidence/audio/microphone/microphone-evidence.json).

## 3. Decoder statistics have a graph lifecycle and a zero-attempt bucket

### Reset notification 5 is now mapped

The SBD1 graph state rank helper orders `idle`, `pw0`, `pw1`, `pwrd`, `prme`
and `runn`. Following the upward state transition from `prme` produces
notification **5**, dispatched to the decoder notification method through
vtable slot `+0x110`. Its reset path clears the decoder statistics and resets
gap/recovery/sample-position state.

The established boundary is the **local DSP graph's `prme → runn` transition**.
This result does not establish that every host pause/resume, AVDTP Start,
buffer-target write or encoder reset causes it. The SBD1 decoder vtable is
resolved with its D1DATA mapping; applying the executable TEXT address bias to
that data would select the wrong bytes.

### Initial concealment allowance is deliberately exhausted

The reset path copies the configured PLC maximum, two in the initialized
configuration, into the current attempt word. The attempt gate rejects further
attempts at or above that maximum. The ordinary output tail later clears this
run state. Thus startup is not equivalent to beginning with two immediately
available concealment attempts.

This is a local recovery-state observation. It is not evidence that Android
should add startup packets, change the priming policy or increase the PLC limit.

### PLC histogram bucket 3 is ambiguous without its input

The shared four-bin helper has this exact mapping:

| Input run length | Bucket index |
| --- | ---: |
| `1` | `0` |
| `2–3` | `1` |
| `4–7` | `2` |
| `0` or `8+` | `3` |

The recovery path guards the gap-run count against zero, updates its GAP
histogram, and then updates the PLC histogram from the attempt-run word without
a corresponding nonzero guard. A source-derived branch example reaches
recovery after zero-filling with **zero PLC attempts** and increments the last
PLC bucket. The bucket therefore cannot safely be labeled only “8+ PLC frames.”

The histogram words saturate at 16 bits. The scalar PLC counter follows a
different condition involving nonzero output and codec status 5; it is not the
same measurement as the attempt-run histogram or a count of lost radio packets.

### Local statistics logging and the later MTIC export trace

The downward transition out of `pwrd` produces notification `0x6b`. When codec
state and library handle are valid, the decoder reads the scalar GAP/PLC values
and all eight histogram words and sends them to an internal formatter/logger.
This branch does not clear the values it reads.

That path identifies one consumer inside the DSP. The later
[audio telemetry transport trace](audio-transport.md) establishes a separate
collector whose `dwn0` branch copies the four-bin histograms into native MTIC event
`0x00110001`, exported over UARP. Apple host code implements UARP over AACP
`0x4f`, and an existing Mac capture contains real MTIC transfers. The specific
audio-quality record has not yet been observed in a capture. The `dwn0` scalar
counters are read by that branch but are not copied by its audio-quality callback.
The [mode correction](evidence/protocol-audit-20261211/mtic/FINDINGS.md) shows that
collector modes 4/5 instead populate some of the same positions from other
property counters. Preserve collection provenance; the native record's
type/version/length alone do not prove the `dwn0` histogram interpretation.

**Proof:** [decoder findings](evidence/audio/diagnostics/FINDINGS.md),
[bounded instructions](evidence/audio/diagnostics/bounded-proof.txt),
[verification specification](evidence/audio/diagnostics/diagnostics-evidence.json).

## 4. Controller statistics reads can clear or consume state

The earlier RKOF command-name trace is extended into ACIB's real controller
dispatch table and handlers. RKOF converts internal requests `0x209`, `0x20b`
and `0x367` to the following controller opcode namespace:

| Command | Controller opcode | Newly traced behavior |
| --- | --- | --- |
| `rf_sink_read_stats` | `0xfe09` | Returns 74 data bytes, then unconditionally clears the associated 108-byte collection state after response submission |
| `rf_read_error_stats` | `0xfe0b` | Returns 244 bytes containing thirty eight-byte ring slots and four metadata bytes; updates the live pending-count accounting |
| `enable_audio_stats` | `0xff67` | Registered handler identified; RKOF supplies three u16 arguments rather than a single Boolean |

The data sizes exclude HCI response framing. The opcode table comparison masks
the keys to 14 bits; its upper key bits also control dispatcher behavior.

The `0xfe09` state clear is not conditional on response-helper success and does
not await an Android receipt. Individual field meanings and units remain
unassigned. The collection updater is gated, so the handler's presence alone
does not prove these statistics are populated during ordinary Classic AAC-ELD
playback.

The `0xfe0b` getter copies the ring and retries when the observed write index
changes during copying. It then updates the live pending count inside an
interrupt-masked helper path to account for records after the copied position.
With no new writer, the pending count becomes zero. The record slots remain
unchanged, and the returned copy retains its earlier metadata. A complete ring
wrap can hide intervening events; this is not an unlimited or globally atomic
error log. The eight-byte record fields are documented structurally without
inventing error names or timestamp units.

These are **earbud-internal controller commands**. They are not instructions
to send these numbers as AACP commands or to Android's own controller. The
[later transport trace](audio-transport.md#6-controller-diagnostics-and-perf_stats-remain-separate)
connects them to a compiled AACP `0x17` command/reply tunnel behind a
production-related gate. Acceptance on retail buds and ordinary phone use
remain unobserved.

### AACP `0x50` is not an established statistics query

Although the opcode is named `PERF_STATS`, its entry in the reviewed incoming
RKOF AACP dispatcher goes to the default cleanup/return case. That rules out
calling a bare `0x50` request an established getter through this receiver.
It does not rule out an outgoing report, another service or an engineering
route elsewhere in the firmware. The
[later iOS host trace](evidence/audio-transport/host-route/FINDINGS.md)
identifies incoming `0x50` as connection, boot, A2DP setup and SCO setup records,
separate from the PLC/GAP metric.

**Proof:** [controller findings](evidence/audio/controller/FINDINGS.md),
[bounded instructions](evidence/audio/controller/bounded-proof.txt),
[verification specification](evidence/audio/controller/controller-evidence.json).

## Next investigation targets

The [transport follow-up](audio-transport.md) now identifies the decoder's
installed MTIC exporter and a gated controller-command tunnel. The next missing
link is an actual audio-quality asset from the user's stream, with its runtime
eligibility and emission conditions. Preserve each source's reset or consuming
read boundary and the exact returned bytes before combining its numbers with
packet-arrival and listening observations.

For microphone work, complete the incoming configuration and downstream
transport traces, locate the external caller of the one-shot position setter,
and compare native batch count/positions against a real microphone capture.
Keep the existing source-sample versus decoded-representation question open.

For playback, distinguish target changes, timing-tracker restarts and DSP graph
transitions during a controlled session. Nothing in this pass supports changing
the stable Game Mode defaults, resetting the clock controller periodically, or
claiming a newly discovered cure for long-session crackle.
