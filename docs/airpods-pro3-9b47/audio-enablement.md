# Audio telemetry: identity, stream lifecycle and MTIC collection

This **9 December 2026** follow-up resolves several conditions left open in the
[audio transport reference](audio-transport.md). In the supplied AirPods Pro 3 /
**9B47** firmware, the native audio-quality exporter is connected to ordinary
audio-stream teardown, one provider gate is populated from remote Bluetooth
Device ID SDP, and an MTIC solicitation retries queued metrics in an applicable
logger state. The existing LibrePods receiver can consume an audio asset without
retaining its content.

These are static firmware/source findings and a recheck of the existing Mac
capture. **No native `0x00110001` audio record has been captured on the user's
Android connection.** This contribution changes documentation and offline
evidence only. The [evidence package](evidence/audio-enablement/README.md) contains
the pinned proof, sanitized capture receipts and reproducible checks.
The **11 December 2026** [collector-mode correction](evidence/protocol-audit-20261211/mtic/FINDINGS.md)
adds a separate interpretation boundary: matching native ID/version and length
does not establish that the shared fields came from the `dwn0` histogram path.

## 1. What must happen before the phone can use a report

| Stage | Established behavior | Remaining boundary |
| --- | --- | --- |
| Provider eligibility | Remote SDP source/vendor fields feed the Apple-pattern predicate | Live identity, cache invalidation and multipoint ownership are unobserved |
| Snapshot production | The shared A2DP/HFP teardown path requests a DSP-quality snapshot before its normal completion | A UI pause is not proved to cause this lifecycle; collection-mode provenance, other terminal paths and shared-cache freshness remain bounded |
| Queueing | The exporter uses native metric `0x11`, version 1; the logger initializes locally | Successful source collection and enqueue on Android have not been observed |
| MTIC solicitation | UARP type `0x11` with tag `MTIC` reaches the logger's queue-reconsideration event | It neither starts measurement nor guarantees an offer in every state |
| Asset transport | MTIC offers/range transfers use UARP over AACP `0x4f` | The existing capture contains other metrics, not this audio record |
| App retention | LibrePods already consumes eligible unsolicited MTIC assets | Its battery reader discards unknown metadata/payloads; diagnostic retention must be implemented |

Keep these stages distinct when investigating an absent row. Receiving battery
telemetry demonstrates part of the transport, not eligibility or production of
the audio metric. An empty app result can also reflect discarded content.

## 2. Device ID SDP supplies the peer gate

The firmware requests remote **Device Identification service UUID `0x1200`**.
Its parser maps attribute `0x0201` to the vendor halfword and `0x0205` to the
vendor-ID-source byte. The successful peer-properties callback carries those
values to predicate `0xa76dc`, then to the audio-provider gate at RAM
`0x2000b393`.

| Vendor ID source | Vendor | Predicate result |
| ---: | ---: | --- |
| `1` | `0x004c` | True |
| `2` | `0x05ac` | True |
| Other combinations | Any | False on this predicate |

The existing **Act as an Apple device** implementation supplies source `1`,
vendor `76` (`0x004c`). Below SDK 37 it uses the local SDP registration hook;
SDK 37 and above use the existing root helper to set the platform Device ID
properties. The latter helper's active status checks properties, not the
over-the-air SDP reply. The existing module documentation requires Bluetooth to
restart before a changed identity is registered; the app does not restart it
automatically.

This matches a firmware input with existing app behavior. It is not proof that
the switch must always be enabled: the provider gate initializes to `1`, and a
positive cached peer classification can bypass re-evaluation. The property
record is per peer while the provider gate is global; ownership during
multipoint and cache invalidation were not traced. No current phone identity or
AirPods RAM value was read.

The positive route proved here is the **SDP response**, distinct from the
optional AACP `0x24 DEVICE_INFO` source announcement. Matching this identity
predicate alone does not establish a generated snapshot, available transport or
retained asset.

**Evidence:** [peer gate](evidence/audio-enablement/peer-gate/FINDINGS.md).

## 3. Audio-stream teardown requests the snapshot

The shared stream state machine enters a stage that invokes the installed
A2DP/HFP quality-snapshot request. Its queued callback copies the collector's
selected fields into the shared cache before posting normal completion. These
are decoder histogram arrays in the `dwn0` branch; modes `4`/`5` reuse the same
positions for alternate values. Subsequent
teardown stages reach the audio-manager/link event that feeds the existing
quality assembler.

| Stream class | Internal audio-link type | Internal report namespace/subtype |
| --- | ---: | --- |
| A2DP | `0` | `0x4153` / `0x15` |
| HFP | `1` | `0x4153` / `0x17` |

These are internal events, not host AACP commands. The trace closes the
provenance of the assembler's subtypes `0x15` and `0x17`. No new host collection
command was found in the reviewed lifecycle path; this bounded absence must not
be extended to every firmware path or revision.

The practical observation target is **a stream lifecycle report**. Uninterrupted
playback need not traverse this trigger. A track change, UI pause, AVDTP command
or decoder graph reset must not be assumed equivalent without observing its
actual lifecycle. In an experiment, stop the audio stream while retaining the
control/UARP connection long enough to receive any offered metrics.

The provider later copies a shared cached record. The ordinary path establishes
snapshot-before-completion ordering, not exclusive per-stream ownership or
guaranteed freshness of every eventual record. The evidence records another
event route to the terminal state and leaves concurrency/cache boundaries open.

**Evidence:** [stream trigger](evidence/audio-enablement/audio-trigger/FINDINGS.md).

## 4. MTIC solicitation reconsiders an existing queue

The compiled solicitation route is:

```text
UARP message type 0x11, body "MTIC"
  -> acknowledgement type 0x12
  -> registered callback 0x8204c
  -> platform handler 0xd5090
  -> internal work type 0x16
  -> native logger event 0x105
```

The callback route and the logger's action are separate findings. The logger
initializes locally; its initialization guard is not a missing phone opt-in.
In numeric state `4`, event `0x105` re-enters the action that checks already
pending records. Successful enqueue posts `0x103`, which reaches the same
queue-check effect in that state. Offering still requires queued content,
transport readiness and the scheduler's in-flight conditions.

The other inspected logger states have no matching solicitation transition.
Consequently this is **a state-dependent retry**, not an unconditional flush,
new audio sample, producer enable or initialization operation. Its compiled
acknowledgement path is not a receipt for a successful Android experiment.

The existing Mac recording contains **zero MTIC solicitations**. It contains
HSML/VERS solicitations, but its first MTIC offer precedes the HSML request.
The precise observation is that the later HSML request in this captured UARP
session was not required before its first MTIC offer. Retained state from prior
sessions or other hosts was not observed. The recording still contains no audio
event `0x00110001`, so metric-specific dependencies also remain open.

**Evidence:** [solicitation route](evidence/audio-enablement/solicitation/FINDINGS.md),
[logger state](evidence/audio-enablement/mtic-state/FINDINGS.md),
[capture ordering](evidence/audio-enablement/capture/FINDINGS.md).

## 5. The existing app discards unknown MTIC content

The source audit is pinned to LibrePods
`bc556f1111cf98b838dd7d57e4605353ce15517e`. Its normal accepted control connection
starts the discovery session for bonded Pro 3 earbuds. A firmware install is
not required to receive eligible unsolicited MTIC assets.

| Component/boundary | Existing behavior |
| --- | --- |
| `FirmwareUpdateSession` | Receives offers, requests ranges and completes transfers for supported peers/protocols |
| `CaseMtic` | Validates structure and traverses metadata/payload sections without retaining a whole raw asset |
| `MticBatteryHealth` | Recognizes selected battery layouts; other schemas produce no battery readings |
| Unknown metadata/payload | Read and discarded; a structurally valid asset can still complete with result `1` |
| Ordinary packet history | Automatic UARP traffic is not appended by its current send/receive path |
| Temporary offer probe | Takes the `0x4f` consumer and does not serve as a replacement MTIC collector |

The audited built-in session and offer-probe senders contain no UARP
message-type-`0x11` solicitation. This bounded negative does not exclude the
generic raw-packet facility or an independent probe. Native metric `0x11`, UARP
message type `0x11`, and range-response status `0x11` are different namespaces.

Adding a request alone could therefore finish a transfer while leaving us with
no useful audio diagnostic data. The implementation target is **bounded
retention, decoding and export attached to the existing session**. Preserve its
asset-size/range/overlap validation, peer/model checks, current socket ownership,
connection generation, cancellation and timeout behavior.

**Evidence:** [app receive and persistence audit](evidence/audio-enablement/app-audit/FINDINGS.md).

## 6. Concrete diagnostic implementation and first experiment

A diagnostic record should retain its original metadata and payload alongside
model/firmware, source peer, asset/descriptor identity, type/version, payload
size, connection generation and host offer/completion timestamps. Keep unknown
schemas exportable without assigning speculative field names. Battery extraction
must continue to operate through the same validated transfer.

Recognize the [reviewed audio record family](audio-transport.md#2-a-concrete-decoder-target)
only when the firmware/model scope, MTIC tag, native event `0x00110001`, version
and **451-byte** payload match. Interpret four PLC and four GAP `uint16le` bins
only after establishing `dwn0` collection provenance. Modes `4`/`5` put
alternate, narrowed values and explicit zeros at the same offsets, so matching
type/length or seeing zeros cannot supply that provenance. A reliable
discriminator in the delivered record remains unproven; preserve the complete
payload and keep unknown-mode fields unlabeled. The adjacent fifth slots
remain unassigned. For the `dwn0` histogram, the PLC final bin includes zero
attempts as well as runs of eight or more. Record lifecycle context before
treating successive reports as independent intervals or deltas.

The first experiment should establish:

1. What Bluetooth Device ID identity the phone actually registered and the
   AirPods received.
2. Whether the audio stream reaches the snapshot/export teardown path while its
   control connection remains available.
3. Which complete MTIC records arrive and are retained, including unknown types.
4. Whether a bounded solicitation changes delivery of already queued records.

Successful battery MTIC, a request acknowledgement, and a decoded audio record
answer different questions. A missing audio row does not imply zero concealment
or gaps. This work does not establish continuous jitter telemetry, measured
acoustic latency, or a new playback-stability fix.
