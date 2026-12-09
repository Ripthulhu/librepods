# Off-ear stem controls and sensor policy

This reference covers AirPods Pro 3 firmware **9B47**, the existing T018 Probe
capture, and bounded firmware checks completed on 9 December 2026. It separates
an implemented Android control-eligibility fix from an untested firmware
override candidate. **LibrePods does not implement a keep-awake or off-ear
gesture override.**

The Android service now accepts custom stem controls through the current local
control connection without requiring music playback or an active media output
through the AirPods. That removes a host-side prerequisite for camera actions,
scrolling and other assignments. It does not make firmware generate a gesture
that it suppresses outside the ear. The exact connection, session, ownership
and call guards are in the [implemented contract](../../android/PROTOCOL.md#stem-controls-without-media-playback).

Apple's [camera-remote guide](https://support.apple.com/nl-nl/guide/airpods/dev8e2a2ba2e/27/web/27),
checked on 9 December 2026, instructs users to wear and connect their AirPods
for both setup and taking photos/videos. Music playback is not a step in that
workflow. This supports treating worn, playback-independent controls as the
normal baseline, while off-ear recognition would be an additional capability.
The documented workflow is consistent with the observed firmware gating; it
does not establish that an off-ear override is impossible.

## The tabletop capture did not become completely silent

T018 is the previously recorded session with both buds reported on the table.
A new literal-packet audit finds that native Neo force reports continued,
with advancing device clock words and sample counters, after IED reported
`TABLETOP`. The force report's algorithm-state byte changed from `1` to `0`.
That matches the inactive processing state in the separately inspected Neo
firmware. [Capture evidence](evidence/off-ear/capture/FINDINGS.md) and
[Neo state proof](evidence/off-ear/neo/FINDINGS.md).

| Observation window, seconds from session start | Native Neo force reports | Observed report cadence | Algorithm-state byte |
| --- | ---: | ---: | ---: |
| `[15, 30)` | 900 | 60 per second | 1 |
| `[45, 95)` | 50 | 1 per second | 0 |

The same late window contains 50 expanded Mando and 50 mixed-touch reports.
The median native-force receive interval is 1.00046849 seconds; successive
device clock words increase by 999,961–1,000,039 ticks, and the 8-bit counter
advances by one. Native Neo is counted once; its relay duplicates are excluded.
There are **59 native-force reports after the TABLETOP receipt**. These are
fresh transmitted report instances, not repeated display values.
[Numeric receipt](evidence/off-ear/capture/cadence-results.json).

IED reports `IN_EAR_DETECT` at 32.349583 seconds and `TABLETOP` at 39.905014
seconds. There is no timestamped physical removal marker. Consequently these
times cannot measure removal latency, and the observed report cadence is not
a calibrated hardware scan-rate or power measurement. This single capture
establishes continued low-rate telemetry; it establishes neither sustained
`devmotion6` output nor a successful off-ear press/swipe override.

## Neo recognition and scan rate are different controls

The pinned RTPF code exposes the following **Neo-local feature reports**.
They are not ordinary AACP control IDs or IED state values. Operations must
bind the discovered Neo provider, its exact reviewed descriptor and current
connection/generation; a service number from a capture is not a permanent
address. The established [WX feature framing](stem-input.md#feature-messages)
carries the complete report with feature report type 2.

| Complete native SET report | Bounded firmware effect | What it does not establish |
| --- | --- | --- |
| `c0 01` | Inhibits Neo's automatic `aprelay` type-2 event callback; C0 normalizes any nonzero value to 1 | A lease, timeout, global power override or automatic release |
| `de 02` | Selects mapped Neo state 2; the normal policy selects operation mode 4, and the next Mando frame activates the algorithm | Successful physical off-ear classification or delivery to Android |
| `d0 04` | Selects Neo operation mode 4 when initialized; its ordinary Mando mode has a 16,666 µs timer period | Changing the mapped state or enabling an inactive classifier |
| `c0 00` | Admits future automatic events again | Immediate resynchronization to the current physical state |

DE accepts mapped states 0–7, D0 accepts operation modes 0–5, and their GET
replies include their own report ID and value. These namespaces differ from
IED D9's 0–9 classifier enum. In particular, **IED `IN_EAR = 1` is not Neo's
active mapped state `DE = 2`**. The mixed upstream event mapping cannot be
replaced by copying the IED state byte.
[Feature handlers and mapping tables](evidence/off-ear/neo/FINDINGS.md).

At RTPF `0x28286`, mapped state 2 activates processing on the next Mando frame;
leaving it deactivates processing at `0x282a4`. The output gate at `0x293c6`
also requires mapped state 2 before copying edge or classified-gesture results.
The consumer/serializer at `0x266f8–0x26728` and `0x26cd6–0x26cfe` connects that
output to the known 20-byte Neo report `01`. Raising D0 alone does not bypass
these mapped-state checks. The initialized ordinary policies select roughly
1 Hz for mode 3 and 60 Hz for mode 4; runtime settings can alter those defaults.
[Bounded instructions](evidence/off-ear/neo/verified/bounded-proof.txt).

An unchanged-instruction replay confirms the distinction: D0=4 with DE=1
leaves the classifier inactive and suppresses synthetic edge/classifier results;
DE=2 enables the corresponding gates. It also checks the timer periods and
C0 callback inhibition. Its 18 cases use synthetic runtime objects and
already-computed classifier values. Numerical recognition, physical sensors,
radio delivery and the later RKOF/AACP path are not emulated.
[Replay and explicit boundaries](evidence/off-ear/neo/verified/replay.json).

### Why the C0 + DE candidate is not implemented

Combining C0 inhibition with DE=2 is a concrete research candidate for keeping
Neo recognition active. No command in this investigation was sent to an
accessory, and no live off-ear AACP `0x19` result has validated that combination.
A downstream RKOF ownership, activity or wear gate may still suppress delivery.

Restoration is also unresolved. The actual C0-clear handler only clears its
Boolean: it leaves DE, D0 and algorithm mapped state unchanged. A later
accepted automatic event applies the corresponding policy, but clearing C0
does not request such an event. Restoring a saved DE/D0 snapshot could apply
an old physical situation after a case, lid, motion or wear change. No current
natural-state query/replay or automatic release on disconnect, handover,
provider replacement, case insertion, process termination or timeout is
established by these checks. A successful SET or GET is insufficient to
declare the override active or restored.
[C0-clear replay](evidence/off-ear/neo/verified/replay.json).

### Bounded restoration follow-up

A separate static pass narrows several possible restoration paths without
establishing a host-accessible natural-state refresh. Its 13 instruction anchors
and 13 bounded regions pass against the same pinned RTPF/RKOF images.
[Findings](evidence/off-ear/resync/FINDINGS.md) and
[bounded proof](evidence/off-ear/resync/verified/bounded-proof.txt).

| Inspected path | Established behavior | Restoration limit |
| --- | --- | --- |
| RTPF listener registration `0x1660c` and worker `0x16480` | Registration links a callback; the worker later distributes queued payloads | Registration itself does not query current state or replay an event; a pending event need not describe the current situation |
| RTPF internal selector `0x81`, handler `0x15a28` | Validates and queues the caller-supplied ten-byte event to internal service 5, `aprelay` | This is an event receiver, not an established fresh-state request or ordinary host AACP/WX operation |
| RKOF `0xc5994` → `0xc57f0` | Reads and translates the cached per-side wear byte | The bounded getter performs no sensor refresh or event emission, and supplies no validated Neo DE restore mapping |
| Neo policy reapply `0x26f94` → selector `0x26a94` | Reapplies policy using the existing DE byte | It can retain the value left stale during C0 inhibition |

The upstream natural-event producer, an operation that reasserts the current
event, and a production-host route to invoke it remain unresolved. The ordinary
Ear Detection `0x0A` enable path reaches RKOF `0x17c9a8(1,1)`, but all downstream
side effects have not been traced. This pass therefore neither establishes
`0x0A` as a resynchronization command nor rules out such behavior elsewhere.
It is a bounded negative result, not a claim that the firmware has no possible
restoration mechanism. No new native replay or hardware test was performed.

## IED D9 is state injection, not a keep-awake mode

IED accepts a two-byte `d9 state` SET for states 0–9. The setter changes the
classifier's current/previous bytes and directly applies the requested raw
state's initialized source-policy row to its optical and acceleration
adapters. Six instruction-replay cases include a synthetic TABLETOP-to-IN_EAR
change, subsequent readback and return, plus malformed-request rejection.
[IED proof and replay](evidence/off-ear/ied/FINDINGS.md).

This path adds no force-state latch, ownership token, lease or automatic
release. Ordinary classification stays enabled and can overwrite the injected
state. The direct setter also bypasses the normal row selector, including its
DWR-related choice, so forcing the IN_EAR byte is not equivalent to a natural
insertion. An adapter may advance its cached row despite a logged downstream
write failure. SET success and GET readback therefore prove neither physical
source activation nor sustained sampling.

The ordinary TABLETOP row stops the IED optical scan and sets this client's
acceleration interval to zero; OFF_EAR itself uses active initialized rows.
That is a client-specific policy, not proof that every sensor is powered off.
The separate E0 classifier-enable control does not make a combined E0/D9
procedure validated or automatically reversible. D9 cannot be used as an
established substitute for restoring Neo's current natural state.
[State-policy reference](ied-diagnostics.md#state-dependent-input-policy).

## Motion demand is separate from fresh output

The ordinary `devmotion6` interval request already creates source demand. In
RKOF `0x185c3c`, sending the same cached interval again returns before the
scheduling update; repeated Start requests are not a demonstrated keep-awake
mechanism. The AOP demand function at `0x505d0` considers primary interval,
cached-poll/FastPath demand and a secondary interval. It does not directly test
wear state within that bounded function.

Actual report production has another gate: both inspected producer paths
require `self+0x165 == 1`. An owner-event callback sets that Boolean, but its
upstream relationship to wear state remains unproved. The special FF/D6/D9
path changes a report-construction flag at `self+0x1f8`, not an established
awake control. Neither a live transport nor an outstanding interval request
proves fresh off-ear IMU sampling. The shared motion protocol is unchanged.
[Motion findings and 21-anchor verifier](evidence/off-ear/motion/FINDINGS.md).

## Evidence needed before an off-ear control feature

The remaining work is to establish a current-state resynchronization procedure
and observe real off-ear presses and both swipe directions through the complete
Neo → RKOF → ordinary AACP `0x19` path. The same test must establish release and
normal behavior across the lifecycle changes listed above. Continuous raw
telemetry is useful for diagnosis; regular classified controls remain the
intended product input.

The [evidence index](evidence/off-ear/README.md) contains the reproduction
commands, input hashes, 33-anchor Neo verification with 18 replay cases,
22-anchor IED verification with six replay cases, 21-anchor motion verification,
13-anchor restoration follow-up, and the T018 cadence audit. The original
firmware and private captures are not included. These checks do not constitute
a hardware test of an off-ear override.
