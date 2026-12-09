# Existing app MTIC receive path: battery extraction, no audio archive

Date: 2026-12-09. Static source audit of LibrePods commit `bc556f1111cf98b838dd7d57e4605353ce15517e`.

## Result

**The current connection-owned UARP session can receive and consume an unsolicited MTIC asset, but the only MTIC content it exposes is recognized battery-health data. It does not preserve unknown MTIC metadata or payloads for later audio analysis.** A structurally valid asset containing no recognized battery layout can be read to completion and acknowledged with result `1`, while yielding no readings.

The audited built-in UARP senders, `FirmwareUpdateSession` and `FirmwareOfferProbe`, do not send **UARP message type `0x11`**. This is a bounded source finding, distinct from both an audio metric's native identifier and status code `0x11` in `rangeStatus()`. It does not exclude the app's generic raw AACP packet facility or a separate probe app.

No app or repository code was changed. No packet, firmware, helper, build, or device operation was executed.

## Startup and transport conditions

The normal receive path is already wired; opening a firmware-update screen or requesting an install is not required for its initial discovery session.

| Condition | Source evidence |
|---|---|
| Current accepted settings connection | `AACPManager.kt:213–240`: `captureSettingsSocket()` requires settings initialization sent and accepted, current socket ownership, and a matching control-session number. `startInitialSettingsRead()` calls `beginFirmwareSession()` after those conditions and an active scope. The initialization wait allows a later accepted reply to resume startup; it is not a permanent 12-second exclusion. |
| Bonded Pro 3; no competing offer probe | `AACPManager.kt:147–164`: `firmwareSettingsSocket()` additionally requires `AIRPODS_PRO_3`, `BOND_BONDED`, and no active `firmwareProbe`. Information reports identifying Pro 3 can retry beginning the session (`945–953`). |
| Session exists and owns the same socket | `AACPManager.kt:680–705` routes opcode `0x4f` to the offer probe if one owns the socket, otherwise to an initialized controller. `FirmwareUpdateController.kt:296–299` forwards only to its current run for that same socket. Simply receiving `0x4f` does not instantiate an absent run or buffer packets for a future run. |
| Discovery stays available without an install | `FirmwareUpdateController.kt:133–156` opens and starts a session, then waits on `run.install.await()` before preparing a transfer. The controller supplies a nonnull battery callback (`215–250` through the AACP manager callback at `130–142`). Thus the asset-null discovery session can read MTIC without downloading or offering firmware. |
| UARP framing and peer must be valid | `FirmwareUpdateSession.kt:214–227,282–312` requires a started, open session, valid AACP `0x4f`, matching outer length, and a complete inner header/body. Relayed messages must map to a known downstream peer. Unhandled message types have no fallback publication path. |
| Protocol and models gate MTIC acceptance | `FirmwareUpdateSession.kt:33–49,320–367,578–608` requires `peer.transferProtocol`. That flag is true for the supported successful version-5 or version-6 reply layouts. A root offer also requires the battery callback. Reading waits for a recognized root bud model (`A3063` or `A3064`) with a supported protocol. Eligible source peers are recognized buds when the battery callback is present, or downstream case model `A3122`. An offer arriving before protocol support is established is ignored; some later model identification can start a previously retained offer. |

The ordinary MTIC lifecycle uses UARP type `5` for an incoming offer, `0x0d` to acknowledge it, type `6` for range requests, type `7` for range replies, type `9` for the completion result, and `0x0f` for the matching final response. This sequence is implemented in `FirmwareUpdateSession.kt:552–668`; no initial type-`0x11` asset solicitation precedes it in that class.

## Where content is discarded or retained

The following boundaries describe this existing app receive path. They do not describe an external Bluetooth snoop capture or another application.

| Boundary | Exact behavior |
|---|---|
| AACP receive/history | The `0x4f` branch only forwards to its current consumer. It does not append the packet to `state.aacpPackets`. The generic unhandled-opcode history branch is a different branch (`AACPManager.kt:701–705,1006–1026`). The socket read loop copies bytes into a temporary packet and calls `processPacket()`; it does not archive that packet (`601–622`). |
| UARP sends/history | The controller/session writes through `sendAudioPacket()`, which writes and flushes the current socket without packet history or raw logs (`AACPManager.kt:243–254`). This is not a claim that opcode `0x4f` is in the general private-opcode filter: `PacketHistory.kt` does not exclude that opcode. The automatic path simply never appends these sends/receives to that history. |
| Unrecognized asset offer | `incomingAsset()` requires a 30-byte offer and recognizes the MTIC tag first. Other assets go only through the gated case signing-challenge path; unrecognized or inapplicable offers return without a generic asset callback (`FirmwareUpdateSession.kt:552–576`). |
| MTIC offer validation | `CaseMtic.from()` requires the MTIC tag, offer-format value `10`, an asset ID in `1..65534`, at least one part, a sufficiently large descriptor table, and size at most 1 MiB (`CaseMtic.kt:141–154`). Rejected offers are not kept. A different offer is not substituted while a different MTIC announcement is pending (`FirmwareUpdateSession.kt:578–588`). |
| Header/descriptors | `CaseMtic` keeps one 44-byte working buffer for the header, descriptors, and selected battery metadata. It validates the header version/size, announcement version fields, descriptor table, section bounds, and overlaps (`CaseMtic.kt:8–26,45–85,119–136`). It does not allocate a complete raw asset buffer. |
| Global metadata | Its ranges are read, but `consume()` does not copy global-metadata bytes into a retained structure. It advances the offset and proceeds to descriptors (`CaseMtic.kt:45–75`). |
| Unrecognized part metadata | Metadata is retained only when the descriptor tag matches MTIC, its metadata length is exactly 25, battery extraction is enabled, and its payload length equals one of the known battery-layout sizes. Otherwise the metadata range is read and discarded (`CaseMtic.kt:80–96`). |
| Payload bytes | The only payload consumer is `healthLayout?.collect(...)`. With a null layout, bytes are not retained or emitted; the transfer offset still advances. With a known layout, only selected battery fields are accumulated into an eight-element `LongArray`, not the complete payload (`CaseMtic.kt:45–58,88–115`; `MticBatteryHealth.kt:18–61`). |
| Unknown data does not imply transfer failure | Once all structurally valid parts have been read, the parser sets result `1` independently of whether it recognized any battery layout. The session sends type `9` with that result. Accordingly, protocol completion is not proof that the app decoded, stored, or displayed the asset's audio information (`CaseMtic.kt:97–114`; `FirmwareUpdateSession.kt:655–665`). |
| Decoded output | Only `mtic.batteryHealth` is handed out, and each reading must match the source model, allowing the two recognized bud models to correspond. There is no raw-MTIC, unknown-record, histogram, or audio-quality callback in the session (`FirmwareUpdateSession.kt:51–64,659–665`). |
| Final cleanup and interrupted transfers | The matching type-`0x0f` final response clears `peer.mtic`; a withdrawal also clears it. Peer/root reset, route removal, or session close retires the relevant state. The wired passive-session timer checks progress in five-second intervals; when its current-session/no-install guards hold and no progress occurred, it clears the pending MTIC and reports result `2` if still incomplete (`FirmwareUpdateSession.kt:128–169,229–251,304–307,593–632`; controller `215–250`). |
| Temporary offer-probe ownership | `probeFirmwareOffer()` releases the read-only run and takes `0x4f` routing temporarily. `FirmwareOfferProbe.feed()` admits only its small response set, which excludes incoming asset-offer type `5`. It does not serve as a replacement MTIC collector. The manager attempts to restart normal discovery when the probe finishes (`AACPManager.kt:180–205`; `FirmwareOfferProbe.kt:22–42,163–169`). |

### Recognized MTIC data

`MticBatteryHealth.layout()` accepts only these three schemas after checking the two metadata keys for model and event. Other metadata layouts return null.

| Model | Payload bytes | Event | Retained fields |
|---|---:|---|---|
| `A3122` | 962 | `0x00080001` | Case capacity/cycles, charging times, and temperature fields |
| `A3064` | 1,015 | `0x00090000` | Bud side, capacity/cycles, charging times, and temperature fields |
| `A3064` | 213 | `0x00080000` or `0x00080001` | Bud side and capacity |

These are source-defined battery schemas. No claim follows that every asset or firmware version supplies them. The current schema list contains no audio-quality metric decoder.

### Persistence after successful battery extraction

The handoff is narrow but durable for the recognized fields:

`FirmwareUpdateSession.onBatteryHealth` → current controller/socket checks → `AppleDevice.onBatteryHealthReported()` → `AppleState.batteryHealth` → `LibrePodsService` change detection → `AppleRepository.saveCacheFromState()` → `AppleCache.batteryHealth` → `AppleDao.saveCache()`.

`BatteryHealth` merges the newest nonnull battery fields into left/right/case reports and records receipt time. Its persisted report model has no raw asset or audio-statistics field. Exact evidence is in `AppleDevice.kt:110–116`, `BatteryHealth.kt:6–53`, `LibrePodsService.kt:1398–1405`, `AppleRepository.kt:34–56`, `AppleCache.kt`, and `AppleDao.kt:36–40`. This establishes the implemented persistence path, not an observed successful database write during a user session.

## Bounded type-0x11 negative

The source inventory checks every literal `send(peer, ...)` / `send(root, ...)` call in `FirmwareUpdateSession`, every built-in literal `send(...)` in `FirmwareOfferProbe`, and pins both complete source files. There are 39 such calls. Neither class sends UARP message type `0x11`. The session separately constructs a downstream envelope with type `0x1b`.

The `0x11` returned when `FirmwareUpdateWire.rangeStatus()` has no asset is a **status value inside a range response**, not a message type and not a solicitation. AACP opcode `0x17`, UARP message type `0x11`, and a native audio record identifier are separate namespaces.

The general `AACPManager.sendRawPacket()` method is outside this negative: it can forward otherwise accepted raw packets supplied by a caller. The audit does not claim that a person or separate experiment could never transmit such a message. It establishes that the current automatic session has no built-in sender for it.

## Implication for audio work

Receiving an MTIC asset is already within the app's capabilities under the conditions above. **An audio diagnostic collector still needs explicit retention of unknown MTIC metadata/payloads, an audio schema decoder, and an export path.** A proven solicitation, if one is added later, would address only requesting the asset; it would not fix the current discard boundary. Merely adding a request to the existing battery reader could complete a transfer while leaving us without the data needed for audio analysis.

This finding does not assume that the earbuds have actually offered the newly traced audio metric on the user's current connection.

## Verification

`source-spec.json` pins 15 complete source files, 41 excerpts, and the 39-call send inventory. `source-excerpts.md` supplies the exact referenced text. The standard-library verifier checks exact file hashes, excerpt positions/content, the literal send inventory, and 23 source anchors:

```sh
python verify_app_audit.py --repo /path/to/librepods --out /path/to/app-audit-check
```

`--out` must be outside this evidence package. The supplied receipt passed. These checks reproduce the source evidence, not Kotlin execution or a device test.

Publication allowlist: `FINDINGS.md`, `source-spec.json`, `source-excerpts.md`, `verify_app_audit.py`, `verification.json`, `MANIFEST.json`. `extract_audit.py` is a scratch preparation aid and is excluded.

## Cross-check of the preceding peer-gate package

The new SDP evidence narrows the old normal-subscription package's open source/vendor boundary. Its conclusions remain consistent: initialized gate `1`, positive cache bypass, uncertain global ownership during multipoint, and no proven relationship between logging command `8`/`9` and current MTIC activation. No material overclaim requiring a change to that frozen package was identified in this review.
