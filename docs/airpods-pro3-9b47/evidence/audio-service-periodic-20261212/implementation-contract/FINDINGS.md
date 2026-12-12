# Current Android contract: internal notifications, service closure and MTIC diagnostics

Source-only audit, **12 December 2026**, pinned to LibrePods commit
`f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6`. This note compares already-published
firmware evidence with the Android implementation at that commit. It adds no
firmware execution, device capture, runtime change or new wire command.

## 1. Internal stream notifications have separate namespaces

The firmware evidence and Android source do not establish a direct wire mapping
for ST5, application events 5/9 or policy message `0x10c`. Numeric coincidences
must not be treated as packet encodings:

| Identifier | Namespace | Established meaning |
| --- | --- | --- |
| `0x5354`, code `5` (ST5) | Firmware stream broker | Notification emitted by the selected shared-stream completion path |
| Application event `5` / `9` | Firmware app receiver | Selected A2DP / HFP notification after the lower API call |
| Message `0x10c` | Firmware policy manager | Queued internal message containing link type and the original stream ID; delivery remains unexecuted in the published ST5 package |
| `0x4158`, code `0x20` / `0x22` | Recorded firmware analytics interface | Selected records for app event 5 / 9; production export remains outside the replay |
| Opcode `0x0005` / `0x0006` | Type-4/service-4 AACP | Ear-detection request / report |
| Opcode `0x0009` | Type-4/service-4 AACP | Control command; its control identifier has another namespace |
| Control identifier `0x05` | Payload of AACP opcode `0x0009` | Button Send Mode |
| Opcode `0x0010` / `0x0011` | Type-4/service-4 AACP | Smart-routing relay / response |
| Outer type `2` / `3`, service `4` | AACP connection envelope | Logical-service disconnect request / response |

The ordinary Android header guard requires a zero opcode high byte before its
byte-based opcode dispatch. A full opcode value `0x010c` therefore does not enter
the dispatcher as the low-byte opcode `0x0c`, and cannot be identified with the
firmware policy record. A valid but unhandled ordinary opcode follows the generic
packet-history/debug branch; that branch contains no audio teardown or recovery
action. This is a branch-specific statement: the sensor feeder runs before the
ordinary-message guard and can reconcile its own state.

Sources: [opcode declarations][opcodes], [header guard][safety],
[receive dispatcher][manager], [stream-broker evidence][stream-evidence] and
[ST5 evidence][st5-evidence].

## 2. Logical service closure is already implemented

The prior missing-handler audit is valid historical evidence for commit
`12c7de6763dfa473e0d0afcce3ba94f385272449`. At the current audited commit,
`AACPManager.processPacket` recognizes the exact six-byte outer type-2/service-4
request **before sensor delivery and ordinary-message validation**, after checking
ownership of the source socket. The trailing word remains opaque.

Retirement clears socket/readiness/session state, cancels connection work and
pending controls, clears live state, resets head tracking and notifies the device.
The terminal success response is captured only when the retiring socket is also
the accepted settings socket. Retirement can still proceed without that response.
The peer-close branch selects the disconnect response; ordinary gesture-release
packets belong to a different, deliberate-stop branch.

The terminal writer uses `finishLogicalServiceClose`, which schedules closure
after 250 ms and also closes in `finally`, including on a failed write. This
source does not prove a live-device audio recovery outcome, physical Bluetooth
ACL loss, successful acknowledgement delivery, or an automatic reconnection.

The current-facing phrase in `docs/opcodes.md` describing an unhandled receive
case should be updated to identify the older audit as historical and point to
the implemented branch. Preserve the old evidence and its original source pins.

Sources: [current receive/retirement implementation][manager],
[exact envelope predicates][safety], [bounded terminal writer][close-writer] and
[historical audit][close-audit].

## 3. Optional bounded MTIC capture and export are already implemented

The older app audits describe commits `150717eda6f5e29bbfdaef02c5042b67518174be`
and `bc556f1111cf98b838dd7d57e4605353ce15517e`. Their unknown-record discard finding
must remain tied to those revisions. At the current audited commit, the existing
`FirmwareUpdateSession` is wired to `MticDiagnosticCollector`, a memory archive
and a manual JSON exporter.

Capture starts disabled. The Audio Diagnostics screen's toggle changes the
archive's capture token and state; opening the screen or changing that toggle
does not itself send an MTIC solicitation. When an eligible offer is received
while capture is enabled, the existing validated range traversal can retain
bounded copies of descriptors, metadata and payloads, including unknown schemas.
Battery extraction continues through the same transfer. Raw retention does not
depend on successfully decoding a row's native schema.

| Diagnostic limit | Current bound |
| --- | ---: |
| Individual metadata section | 4 KiB |
| Individual payload | 64 KiB |
| Retained bytes per asset | 128 KiB |
| Rows per asset | 64 |
| Archive assets | 16 |
| Archive retained bytes | 1 MiB |
| JSON export bytes | 4 MiB |

These are diagnostic-copy limits, separate from the existing transfer limit.
Oversized sections or rows can be omitted from the diagnostic copy with omission
metadata while the validated transfer continues. A report should therefore say
“bounded copies from validated assets,” not promise that every full asset is
always retained.

Completion requires the existing range/structure checks. The capture token is
rechecked during range handling; changing or clearing capture discards the old
diagnostic collector. Publication remains guarded by the current socket and
control session. The archive rejects retired generations and marks retained
history retired when a session ends.

Export is manual, through the document picker. The format is
`librepods-mtic-diagnostics`, version 1, with base64 raw fields. It identifies the
completion stage as **locally validated** and timestamps as **host wall clock**.
Publication occurs when local parsing completes successfully, before the later
accessory completion acknowledgement is handled. These times do not establish a
device measurement interval or acoustic latency.

This corrects the current-facing claims in `audio-enablement.md`,
`audio-transport.md` and the paired-MTIC paragraph of `android/PROTOCOL.md` that
only battery fields are retained or that a diagnostic sink still needs to be
implemented. Those historical observations remain useful when labeled by their
audited commits. This source audit does not establish that the user's device
has delivered the target audio row.

Sources: [MTIC session][mtic-session], [collector][collector],
[archive and limits][diagnostics], [current callback wiring][manager],
[manual screen/export action][screen] and [JSON exporter][exporter].

## 4. A separate interpretation mismatch remains in the current decoder

`MticAudioQualityParser.parse` checks the MTIC tag, supported peer model,
active firmware `9B47`, asset version `[9,1,47,0]`, metadata model `A3064`, native
event `0x00110001` and 451-byte payload. It then unconditionally returns four
values from `+0x55..+0x5b` as `plc` and four from `+0x5f..+0x65` as `gap`.
The exporter emits those labels under `audioQuality9B47`, and the UI presents
them as PLC/GAP run-length bins.

There is **no collection-mode provenance input or check** in that parser. The
later published collector evidence shows that modes 4/5 populate those same
positions with zeros and alternate narrowed values. Record-family recognition
does not establish the `dwn0` histogram producer for a particular record.

The source and the later evidence therefore support an implementation follow-up:
retain family recognition and raw bytes, but qualify these fields until a
trustworthy producer discriminator or independent record-specific provenance is
available. Existing displayed/exported `plc` and `gap` labels should not be used
as confirmed packet-loss statistics or a recovery signal solely because the
current parser accepted the record. This audit does not establish that a mode-4/5
asset has appeared on the live transport, and it makes no runtime change.

Sources: [current parser][diagnostics], [export labels][exporter],
[UI labels][screen] and [published producer-dependent field meanings][mode-evidence].

## Scope and reproduction

`source-index.json` records exact Git blob IDs, SHA-256 hashes, sizes and selected
line ranges from the pinned commit. `verify_source.py` reads those objects from a
local repository and compares their identities and excerpts. It neither requires
the working tree to stay at that commit nor reads a firmware image. The recorded
receipt is a static source identity check, with **zero new execution fixtures**.
No app tests, firmware execution, capture or hardware action was performed.

```bash
python3 verify_source.py --repo /path/to/librepods --out /tmp/contract-source.json
```

[opcodes]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/types/Opcodes.kt
[safety]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/PacketSafety.kt
[manager]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/AACPManager.kt
[stream-evidence]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/docs/airpods-pro3-9b47/evidence/audio-ingress-20261212/clock-subscribers/FINDINGS.md
[st5-evidence]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/docs/airpods-pro3-9b47/evidence/audio-teardown-ordering-20261212/st5-stream-effects/FINDINGS.md
[close-writer]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/ServiceDisconnect.kt
[close-audit]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/docs/airpods-pro3-9b47/evidence/implementation-opportunities/reliability/FINDINGS.md
[mtic-session]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/FirmwareUpdateSession.kt
[collector]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticDiagnosticCollector.kt
[diagnostics]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticDiagnostics.kt
[screen]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/app/src/main/kotlin/me/kavishdevar/librepods/presentation/screens/apple/AudioDiagnosticsScreen.kt
[exporter]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticDiagnosticsExport.kt
[mode-evidence]: https://github.com/Ripthulhu/librepods/blob/f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6/docs/airpods-pro3-9b47/audio-transport.md#the-same-positions-carry-alternate-values-in-modes-4-and-5
