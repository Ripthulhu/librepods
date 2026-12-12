# Audio telemetry: identity, stream lifecycle and MTIC collection

This **9 December 2026** follow-up resolves several conditions left open in the
[audio transport reference](audio-transport.md). In the supplied AirPods Pro 3 /
**9B47** firmware, the native audio-quality exporter is connected to ordinary
audio-stream teardown, one provider gate is populated from remote Bluetooth
Device ID SDP, and an MTIC solicitation retries queued metrics in an applicable
logger state. The existing LibrePods receiver can consume an audio asset without
retaining its unknown content; retention now depends on optional diagnostic
capture and its bounds, described below.

These are static firmware/source findings and a recheck of the existing Mac
capture. **No native `0x00110001` audio record has been captured on the user's
Android connection.** This contribution changes documentation and offline
evidence only. The [evidence package](evidence/audio-enablement/README.md) contains
the pinned proof, sanitized capture receipts and reproducible checks.
The **11 December 2026** [collector-mode correction](evidence/protocol-audit-20261211/mtic/FINDINGS.md)
adds a separate interpretation boundary: matching native ID/version and length
does not establish that the shared fields came from the `dwn0` histogram path.
The **12 December 2026** [Android implementation audit](evidence/audio-service-periodic-20261212/implementation-contract/FINDINGS.md)
pins the current source to `f47e29a`: bounded MTIC capture/export is implemented,
while the existing audio parser still lacks that collection-provenance gate.
The later [correction-notification evidence](audio-utp-carrier-and-completion.md)
follows a separate 16-byte notification through ready-state, connection/enable
and per-selector-credit gates through internal channel6 into UTP over AAP
service16. The selected lower input has header `04 00 10 00 03 00 06 05`, and
cold registration source selects PSM0x1001. Its local capacity/error completion
routes restore credit1 regardless of status. Peer/session selection and normal
provider activation remain unresolved, so this is not yet a host subscription
recipe, an MTIC collection command or successful audio-quality delivery.

## 1. What must happen before the phone can use a report

| Stage | Established behavior | Remaining boundary |
| --- | --- | --- |
| Provider eligibility | Remote SDP source/vendor fields feed the Apple-pattern predicate | Live identity, cache invalidation and multipoint ownership are unobserved |
| Snapshot production | The shared A2DP/HFP teardown path requests a DSP-quality snapshot before its normal completion | A UI pause is not proved to cause this lifecycle; collection-mode provenance, other terminal paths and shared-cache freshness remain bounded |
| Queueing | The exporter uses native metric `0x11`, version 1; the logger initializes locally | Successful source collection and enqueue on Android have not been observed |
| MTIC solicitation | UARP type `0x11` with tag `MTIC` reaches the logger's queue-reconsideration event | It neither starts measurement nor guarantees an offer in every state |
| Asset transport | MTIC offers/range transfers use UARP over AACP `0x4f` | The existing capture contains other metrics, not this audio record |
| App retention | The existing session supports optional bounded copies of validated MTIC records and manual export | Capture must be enabled; caps can omit content, and the current audio parser lacks the required collection-provenance check |

Keep these stages distinct when investigating an absent row. Receiving battery
telemetry demonstrates part of the transport, not eligibility or production of
the audio metric. Missing retained or decoded content can also reflect disabled
capture, diagnostic limits or an unrecognized record family.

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

## 5. Historical app audit and current optional retention

The source audit is pinned to LibrePods
`bc556f1111cf98b838dd7d57e4605353ce15517e`. Its normal accepted control connection
starts the discovery session for bonded Pro 3 earbuds. A firmware install is
not required to receive eligible unsolicited MTIC assets.

| Component/boundary | Behavior at the audited `bc556f1` revision |
| --- | --- |
| `FirmwareUpdateSession` | Receives offers, requests ranges and completes transfers for supported peers/protocols |
| `CaseMtic` | Validates structure and traverses metadata/payload sections without retaining a whole raw asset |
| `MticBatteryHealth` | Recognizes selected battery layouts; other schemas produce no battery readings |
| Unknown metadata/payload | Read and discarded; a structurally valid asset can still complete with result `1` |
| Ordinary packet history | Automatic UARP traffic is not appended by that revision's send/receive path |
| Temporary offer probe | Takes the `0x4f` consumer and does not serve as a replacement MTIC collector |

The audited built-in session and offer-probe senders contain no UARP
message-type-`0x11` solicitation. This bounded negative does not exclude the
generic raw-packet facility or an independent probe. Native metric `0x11`, UARP
message type `0x11`, and range-response status `0x11` are different namespaces.

At that revision, adding a request alone could finish a transfer without
retaining useful audio diagnostic data. The proposed bounded diagnostic sink
has since been implemented. At the later audited commit `f47e29a`,
`MticDiagnosticCollector` observes the existing validated range traversal and
retains descriptors, metadata and payloads under an explicit capture token.
Unknown schemas can be retained without successful native-field decoding;
battery extraction continues through the same transfer.

Capture starts disabled and uses a memory-only archive. Opening Audio Diagnostics
or changing its capture toggle does not itself solicit an MTIC asset. Retention
is limited to 4 KiB per metadata section, 64 KiB per payload, and 128 KiB / 64 rows
per asset. The archive retains at most 16 assets / 1 MiB; manual JSON export is
capped at 4 MiB. Omission metadata identifies diagnostic copies dropped by those
limits; the underlying transfer's validation and limits remain separate.

Capture-token, current-socket and control-session checks guard publication, and
retired generations cannot publish delayed results. The exported completion
stage is locally validated, before the later accessory completion acknowledgement;
its timestamps use the host wall clock. Neither that stage nor those timestamps
establish a device measurement interval or live delivery of the audio record.

**Evidence:** [historical receive/persistence audit](evidence/audio-enablement/app-audit/FINDINGS.md)
and [current implementation contract](evidence/audio-service-periodic-20261212/implementation-contract/FINDINGS.md).

## 6. Current interpretation boundary and first experiment

The implemented collector retains bounded raw copies alongside model/firmware,
source peer, asset/descriptor identity, connection generation and host
offer/completion timestamps. Raw preservation is separate from semantic decoding.
At `f47e29a`, `MticAudioQualityParser` checks the record family and firmware but
then labels the selected words as `plc` and `gap` without a collection-mode input
or provenance check. The UI and exporter use those labels. This remains an
implementation correction; the following evidence-based interpretation rule
does not describe a gate already enforced by the current parser.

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
3. Which locally validated MTIC records arrive, which raw copies are retained,
   and which sections or rows are omitted by diagnostic limits.
4. Whether a bounded solicitation changes delivery of already queued records.

Successful battery MTIC, a request acknowledgement, and a decoded audio record
answer different questions. A missing audio row does not imply zero concealment
or gaps. This work does not establish continuous jitter telemetry, measured
acoustic latency, or a new playback-stability fix.
