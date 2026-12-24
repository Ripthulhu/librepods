# Find My setup for AirPods

LibrePods can read [Find My diagnostic reports](telemetry.md#find-my-diagnostic-rows)
and open Find Devices for AirPods already on your Apple Account. **First-time
enrollment from Android is still open.** Apple describes setup by pairing
with a [signed-in iPhone or iPad](https://support.apple.com/en-us/102648).
If AirPods are linked to a different account, [the previous owner has to
remove them](https://support.apple.com/en-us/102620).

The host findings below come from iOS build 24A446. Firmware replay
confirmed the same five Bluetooth entries on the original Pro (6F21)
and Pro 3 (9B47). Saved Mac service lists also match on Pro 3 firmware
9A348 and 9B47. Full enrollment remains unverified on hardware.

## Find a paired device nearby

The **Find** button on a saved pair works before Apple Account setup.
It listens to the existing Bluetooth scan while the sheet is in the
foreground. Opening it does not connect audio or start another scan.
The AirPods meter uses recognized proximity reports for that pair.
An earbud can report a case percentage without receiving a separate
case signal on the phone. Find distinguishes three Pro 3 readings.

* **Your charging case** uses a saved component match. Only a setup
  advertiser matching that case can supply this reading, even if a different
  Pro 3 case is closer. A matched battery record can also update it.
* **Charging case** requires a [battery report](case.md#battery-advertisements)
  matched to exactly one saved pair. Once seen, this source takes priority
  for the rest of the search, even if its signal expires.
* **Nearby Pro 3 case** uses [setup service data](case.md#case-setup-broadcast)
  when the case is advertising after a lid opening. This identifies a model
  only. If more than one advertiser is visible in the last 15 seconds,
  Find hides the strength. It discards this comparison when Find closes.

### How the case is identified

On Pro 3 firmware 9B47, the last step of the idle settings refresh can
read the accessory group. An open Find sheet can pick up a late device
identity. If playback or another operation is busy, the visible sheet
rechecks readiness every two seconds until the lookup can start. Leaving
the sheet stops the wait. Both use the same guard. Once a match is cached there is no
repeat lookup. Otherwise LibrePods can try once per control session on
the existing Classic ATT connection. The app does not open a new socket,
change subscriptions or start Apple Account enrollment.

1. Require live Information (`1D`), a stable primary bud, room for the
   complete response (MTU ≥ 128), and the expected five FD44 declarations.
2. Discover the value handle of `4F860001-943B-49EF-BED4-2F730304427A`.
   Write the framed group query `01 0B 01` with response. Wait for the
   write acknowledgement, then one 119-byte ATT indication on that
   handle. Confirm receipt with `1E`. A timeout disables another group
   request on that bearer. Unrelated settings reads remain usable.
3. Check the framing byte `01`, response `0C 01`, count 3, three 28-byte
   rows and a cleared fourth slot. Use each row’s explicit part ID and
   transport. Compare the 20-byte padded serials to the left, right and
   primary strings in the live Information packet. The six address bytes
   in the case row are in display order. Discard results from a replaced
   connection, changed primary or handoff.
4. Save two local SHA-256 fingerprints in the existing device cache, one
   over the three serials and one binding the radio address to those parts.
   The group response and raw case address are omitted. Changing a component
   or leaving the supported firmware invalidates the match. The address
   comparison is a proximity hint only. It cannot establish ownership.

In saved Mac exchanges the case address in the group response `010C`
matched the address of the setup advertiser in all 13 distinct captures
that contained both. The Mac enabled indications first. A 9B47 firmware
replay reached ATT submission with the descriptor still zero. MTU 127
gave a fragment while 128 allowed the complete response.

The direct query also worked on a Pixel 10 Pro XL with Pro 3 on 9B47.
All three serials matched, and 55 setup readings matched the case address
in 25 seconds. With the lid closed and the earbuds disconnected, 24
more readings matched in 15 seconds while the earbud meter expired.
The Find sheet remained open when the saved pair reconnected.

On a Pixel 10 Pro XL with Pro 3 (9B47), a 60-second run with the
earbuds disconnected delivered 107 setup readings to Find. The earbud
and encrypted case counters stayed at zero. These are UI updates after
rate limiting. They do not measure the case's advertising interval.
With the earbuds reconnected and left in place, moving only the closed,
empty case from several metres away to about 20 cm from the phone moved
the case reading from −58…−54 to −38…−32 dBm. The earbuds stayed between
−43 and −38 dBm. Advertising was already active at the start of the check.
The [setup signal typically lasts about ten minutes from opening](case.md#case-setup-broadcast).
An active Bluetooth LE connection to the case can temporarily hide the
signal. In two Mac recordings, the beacon returned about a tenth of a
second after disconnect.

The two meters track Android scan timestamps separately. A new reception
of an unchanged case payload can update its signal strength while the
battery observation keeps its original age. A batched measurement taken
before opening Find cannot start either meter.

Each meter displays received signal strength in dBm. More filled bars
mean a stronger signal. Orientation and obstacles affect the reading,
so LibrePods cannot give a distance or direction. Each reading expires
15 seconds after Android observed the advertisement. Cached battery
readings never populate either meter. An empty meter does not establish
that a part is out of range.

### Keeping a case visible during a longer search

While Find is visible, LibrePods tries to keep **Your charging case**
discoverable. It briefly connects over Bluetooth LE on the first fresh,
connectable setup signal, then again every eight minutes if the case
remains nearby. It requests disconnection as soon as each link opens.
This gives the [ten-minute setup timer](case.md#case-setup-broadcast)
two minutes of margin. Only a new advertisement can update the meter.
If the case has already stopped broadcasting, this cannot wake it.

* The saved AirPods must still be bonded. The setup advertiser must match
  their Pro 3 component record on 9B47, be unbonded itself and be distinct
  from every saved device. A model match or a battery reading never suffices.
* Music can keep playing. Calls, microphone use, pairing and AirPods
  updates defer attempts. Find rechecks on a new report after two seconds.
  A connection times out after four seconds. After a failed attempt,
  Find waits a minute before trying again. Every attempt needs a matching
  setup signal observed within the last two seconds.
* Find requests no services, writes no characteristics and does not ask
  to pair. Leaving Find cancels the sheet's pending connection. Returning
  preserves the renewal deadline and requires a new signal. The live
  matched meter keeps the screen awake only while visible.

### Keeping a case discoverable with Find closed

**Keep case discoverable** is off by default. It appears only for a
case matched to that pair. Enabling it lets the existing LibrePods service
use the same filtered scan and renewal schedule as the meter. It does
not keep the display on in the background.

1. The first fresh, connectable setup advertisement matching the saved
   case starts a 24-hour window. Find shows the local end date and time.
   The phone saves the elapsed-time deadline and boot count. Service
   restarts on the same boot keep the original deadline even after a clock
   correction. After a reboot, LibrePods uses the saved local end time
   to recover the remaining time. Repeated signals, short
   connections and lid openings during the day do not extend it.
2. At expiry, the app stops background renewals. The case may continue
   advertising until its own timer runs out. The next fresh lid opening
   reported by the paired earbuds arms a new day. A setup advertisement
   alone cannot renew an expired day. The phone needs to receive the
   transition from closed to open and then a matching setup signal. A
   repeated open report after a service restart does not count. An empty
   case can be missed if neither bud reports the opening. The first day
   works with a verified case identity alone. Automatic rearming needs
   both proximity keys. If either is missing, Find requests the pair once
   more on that control connection and explains how to reconnect.
3. Switch this option off to cancel the background search. Find still
   works while open. If the phone missed the opening, toggle the option
   off and on while the case is broadcasting to arm a new search.

The phone must remain in range with Bluetooth and the LibrePods service
running. A missed renewal can let the case go quiet before the day ends.
Repeated connections can increase battery use. The setting controls when
LibrePods tries to connect. It cannot guarantee 24 hours of reception.

**Open Find Devices** opens [Apple’s website](https://www.icloud.com/find)
without passing an identifier. Local reception and the service check
below cannot verify what is registered on an Apple Account.

## Check the earbud service

The original AirPods Pro support the [Find My network](https://support.apple.com/en-us/102648).
Their case lacks the [Precision Finding available on Pro 2 and Pro 3](https://support.apple.com/guide/airpods/find-your-airpods-dev8e8b93d71/web).

With [AirPods Pro 1 or Pro 3](https://support.apple.com/en-us/109525)
connected, pause playback and microphone use. Open **Debug → Audio
diagnostics → Check Find My service**. If recording is already enabled,
select **Find My** first. Recording is optional.

The check lists service and characteristic declarations on the current
Bluetooth Classic connection. It leaves pairing and account settings
alone. A primary earbud change invalidates the result even if the
connection stays open. The Pro 3 case uses a separate connection.

| Result | What we learned on this connection |
| --- | --- |
| All five entries visible | The advertised entries and properties match the firmware on both models. |
| Pairing entry visible | The entry the iPhone looks for matches. The rest of the list differs. |
| Service without entries | No characteristics were listed. Check again once discovery settles. |
| Service visible | The app could not confirm a unique matching pairing entry. |
| Service absent | The earbuds did not list the service on this connection. |
| Busy or unavailable | The check could not finish. Retry once the earbud controls are connected and idle. |

Even a complete match leaves ownership unknown. The iPhone looks for
service `FD44` and characteristic `4F860001-943B-49EF-BED4-2F730304427A`.
All five characteristics advertise Write and Indicate. LibrePods does
not write to them or subscribe to indications during this check.

## Compare an existing registration

With **AirPods Pro 3** connected, open **Debug → Audio diagnostics**.
Select **Find My** first if diagnostic recording is on. Neither option
requires root, microphone access or recording.

* **Find AirPods on iCloud.com** opens [Find Devices](https://www.icloud.com/find)
  in the browser. The browser does not pass sign-in details, serials or a
  registration result back to LibrePods.
* **Compare saved report** reads a LibrePods registration report (.json).
  The [example](../../android/app/src/test/resources/findmy/owner.json)
  uses synthetic identifiers. The [private build](../../android/tools/findmy-registration/README.md)
  can also read a decoded registration snapshot using the rustpush schema
  directly in LibrePods. Neither format contains an Apple Account session.

The [native owner reader](../../android/tools/findmy-registration/README.md#apple-account-and-cloudkit)
can compare a single matching group when a trusted rustpush item client
is present in the same process. It requires an authorized personal
Apple Account and access to the protected fields. A developer container
is unnecessary. The Android builds currently lack an interactive
rustpush sign-in and device trust provider, so this action stays hidden.

| What the app shows | Interpretation |
| --- | --- |
| Match | The reported serial agrees with that role in the group. The paired entry links to a member that points back to the same group. |
| Missing information | A serial, entry, member or group link is missing. |
| Mismatch | Identifiers conflict, entries are ambiguous or a reported part differs. An older file can disagree after replacing a bud. |
| Unpaired, locked or unknown | The group reports that state or the adapter could not establish the part’s role. This does not identify an owner. |
| Find My network in report | The group's saved setting. All three links can match with the network off. |

The case row compares the primary serial reported by the earbuds. It
cannot establish that the physical case is present. The report contains
serials and record IDs. Keep the file private. The phone retains only
the result while the check is open and clears it on a disconnect,
primary-bud change or replacement. The comparison does not add the
report to diagnostic history.

An existing registration has no new save receipt. The [reader](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/findmy/FindMyRegistration.kt)
therefore checks the links in one snapshot. A file can be old or edited.
Even three matches cannot establish current Apple Account ownership,
authenticate a saved file or confirm that location updates are working. The
[post-save check](#verify-the-group-and-its-members) separately requires
the save reply and fresh observations.

## What the iPhone checks

There are three questions a host has to answer independently.

* **Can this account pair the accessory?** The iPhone evaluates eligibility
  and runs a pairing lock check. Bluetooth bonding and access to AirPods
  sensor services tell us nothing about the result.
* **Does this account have the right group?** The owner store can create a
  group, reuse one or update its members. An accessory may say every part
  is paired while the local owner group is missing or still pending.
* **Which parts are ready?** The host can verify a group match and still have
  to pair one or more parts again. Apple also documents
  [incomplete setup when only one AirPod pairs](https://support.apple.com/en-us/104960).

## From initiation to completion

The iPhone's `FindMyPairing` framework coordinates setup. The system service
`searchpartyd` implements the AirPods steps. The table follows the grouped
path through `AirPodsPairingExecutor`. Some branches skip individual steps.

| Step | Evidence in the iPhone code | Limit of that evidence |
| --- | --- | --- |
| Initiate | Select the pairing specification and prepare the accessory connection. | Classic and standalone Low Energy paths differ. |
| Check the pairing lock | Call `PairingValidator.validateRequest`. | A connection alone cannot establish eligibility. |
| Create the record | Generate an owned beacon record and attach it to an existing or new group. | Classic can skip record creation here. Standalone has a separate path. |
| Send completion | Split the command to fit the characteristic and submit each fragment. | A Bluetooth write response cannot confirm account enrollment. |
| Acknowledge when required | Call `PairingValidator.ack`. | Standalone can skip this step. The framework can continue after some acknowledgment errors. |

The name `writeWithoutResponse` in the Find My framework can be misleading.
The concrete Bluetooth implementation checks the Write property (0x08)
and passes write type 0, [with response](https://developer.apple.com/documentation/corebluetooth/cbcharacteristicwritetype/withresponse).
This matches the advertised properties (0x28). The accessory's application
reply and the validator acknowledgment are separate steps. We have yet
to confirm the packets on a live iPhone connection.

The framework records initiation, finalization and successful pairing as
separate milestones. It can forward a result to the UI before the daemon
has finished checking the local Bluetooth pairing. Preserve the evidence
for each milestone when investigating incomplete setup.

### Standalone case pairing

The iPhone has a path for pairing a case separately from the owner's
Find My group. That distinction matters for the
[charging sound switch](case.md#direct-charging-chime-control).

On iOS 27.0.1 (24A446), when `managedCBPeripheral` is enabled,
`searchpartyd` can select standalone pairing if there is no primary Apple
Account. It can also select it for an existing group with the Find My
network off. In the group lookup, a missing group defaults to network on.
The choice is stored in `AudioAccessory.standalonePairing`.

1. The AirPods coordinator can skip the Classic accessory step and
   proceed to Low Energy pairing. The executor checks the transport of
   the **matching part**. A standalone LE case still goes through
   `PairingValidator.validateRequest`. A missing request fails that step.
2. The Pro 3 case product ID `0x2029` selects `BAAPairingValidator`.
   At this validation step, standalone skips the primary account lookup
   and omits the obfuscated phone number.
   The client selects `FMNAccountType.none` when resolving the service
   address. The request keeps the `w2Accessory` classification.
3. The iPhone supplies its own device description and attempts host
   attestation through Apple's DeviceIdentity framework. If attestation
   fails, the client can still attempt validation. Failure to create the
   underlying request stops the check.
4. Both modes wait for Apple's response. HTTP 200 alone is insufficient.
   The client decodes the response, checks server time and uses the result
   during signature verification before sending finalization to the case.
5. Standalone skips the ordinary owner-group lookup, can generate a local
   standalone beacon record and can skip the final acknowledgment. The
   case still checks the result of its own pairing operation. Even an
   unsuccessful operation can send a Bluetooth reply.

The iPhone code supports a signed-out attempt. We haven't observed a
completed signed-out setup or verified that Apple accepts a Pixel as the
host. LibrePods does not provision the case. To verify sound access,
reconnect to the identified case and read its mute flag over an encrypted
link. An advertisement, bond or pairing reply alone cannot confirm it.

#### What changes when the iPhone is signed out

The iPhone uses account information at two different points on build
`24A446`. During pairing initialization, the AirPods code can use the
phone's own serial number if it can't obtain the account identifier.
Later, the standalone validator leaves the optional phone number empty.
The three fields for the host serial and chip identifiers come from the
pairing context independently. A signed-out request can still identify
the host device.

The BAA check's JSON encoder has 14 unconditional and 10 conditional
fields. They cover the current session, accessory identity and proof,
part relationships, version information and host identifiers. The
client also prepares a device description, time and language separately.
The Classic earbud check has the same field count but different proof
and phone-number handling. The later acknowledgment has its own model.
These counts describe the code, not a captured request.

| Value | Meaning | Evidence |
|---|---|---|
| PnP revision `1` | Bluetooth Device Information for the Pro 3 case | [Pixel read](case.md#direct-charging-chime-control) |
| `9B47` | AirPods firmware release | Package and earbud metadata |
| `2.0.0` | Find My version used for the default BAA protocol choice | 9B47 case firmware replay, unconfirmed on the live link |
| `1.0.0` | Version label inside the BAA validation body | Constant in the iPhone encoder |

LibrePods can match a nearby case to the pair and check its public
Bluetooth attributes. The saved match, firmware update ticket and
Bluetooth identity setting supply neither the current case's pairing
proof nor an Apple decision for that session.

### Account validation

On the account-backed path, both Pro 3 validators use the system account
store. The check looks up a masked identifier and uses the `w2Accessory`
account type in the networking framework. Each validator handles a
pairing lock response and a separate acknowledgment
response. The check can consult server time and verify a signature.

The check distinguishes a link to a different Apple Account, a request
that isn't allowed, and a setup attempt pending or completed on another
device. An unavailable account, a missing response or a local group lookup
failure cannot establish that someone else owns the AirPods.

### How rustpush accesses existing items

The [OpenBubbles maintainer](https://github.com/OpenBubbles/rustpush/issues/18#issuecomment-3313608913)
reported shipping Find My item tracking on Android. The implementation
reuses the [account, trust and encryption support built for Messages in iCloud](https://github.com/OpenBubbles/rustpush/issues/18#issuecomment-3313681268).
Apple's [container entitlement rules](https://developer.apple.com/documentation/cloudkit/ckcontainer)
describe apps using its SDK. Rustpush implements its own network client.
Client code can show what it requests and checks. Apple's server policy
for granting access remains unknown.

| Stage | What the reviewed rustpush code establishes |
| --- | --- |
| Sign-in | [Login and second-factor states](https://github.com/OpenBubbles/apple-private-apis/blob/b8598d2c1656ae73fbe0f1be1b18222ea7cadb0a/icloud-auth/src/client.rs#L172-L181) are separate from [service access](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/auth.rs#L54-L94). |
| Container | [Initialization](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/icloud/cloudkit.rs#L1311-L1343) resolves the account's CloudKit user ID for this container. The client caches the result. It contains no accessory ownership decision. |
| Database | [Record operations](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/icloud/cloudkit.rs#L2031-L2077) use separate CloudKit service authorization. An accepted request can still return errors for individual operations. |
| Protected data | [Item sync](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/findmy.rs#L807-L856) uses the current user's private `BeaconStore` zone. Reading its protected fields also depends on Keychain and Protected Cloud Storage. |

The [rename operation](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/findmy.rs#L1361-L1379)
updates an existing naming record. [Accepting a share](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/findmy.rs#L1059-L1097)
updates a sharing relationship. Neither operation performs the AirPods
pairing check above. The reviewed client lacks both AirPods validators
and the group comparison below. Apple describes [first setup on an iPhone
or iPad](https://support.apple.com/en-us/102648) and [partial pairing](https://support.apple.com/en-us/104960).

**Do not use `sync_items(false)` for a read-only check.** The flag controls
share handling. The [zone setup helper](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/icloud/cloudkit.rs#L1432-L1492)
can create a missing or previously deleted zone. The [item list](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/findmy.rs#L889-L957)
also omits a newly encountered beacon if there is no corresponding naming
record in the batch. The client can save its new sync position after
skipping a record. Adding a group decoder later requires a fresh read of
the group and members, since unchanged records may be absent from the
next incremental sync.

## Which pairing path the iPhone selects

The iPhone chooses a Bluetooth provider and a validator for each product.
These are normalized product IDs in the iOS factory. ACRT and BAA are
validator names in that code.

| Part | Product ID | Provider | Validator |
| --- | --- | --- | --- |
| Original AirPods Pro earbuds | `200E` | Classic | ACRT, selected from product configuration |
| AirPods Pro 2 earbuds, both variants | `2014`, `2024` | Classic | ACRT, selected from product configuration |
| AirPods Pro 3 and AirPods 4 ANC earbuds | `2027`, `201B` | Classic | ACRT 1.1 supplied explicitly |
| AirPods Pro 2 and Pro 3 cases | `2015`, `2018`, `2029` | Scannable | BAA |

The original Pro has no named case entry in this factory. Its Classic
path requires both address fields. Without an explicit revision, the
traced caller supplies no firmware version and takes the first sorted
firmware configuration when available. The encryption field selects
ACRT 1.0 or 1.1, with 1.0 as the fallback. The actual original Pro
configuration is still unknown. The firmware label alone cannot settle it.

For the Pro 3 case the default BAA selector checks the complete Find My
version. An exact match to `2.0.0` selects BAA 2.0. A missing or different
version selects 1.0. An explicit specification can override the default.
The 9B47 case firmware returned `00 00 02 00` in an offline replay.
The iPhone decodes this as revision 0, minor 0 and major 2, which meets
the 2.0.0 condition if the host receives that metadata. A live selection
has yet to be verified.

## How the iPhone identifies each part

On Pro 3 firmware 9B47 the earbud image for A3064 supplies the same IDs
in the group listing and the network ID verification response. Changing
the reporting bud preserves the order. The local earbud's pairing data
also identifies it as 0 or 1.

| Part | Explicit group ID | Group transport byte | Verification slot |
| --- | ---: | --- | ---: |
| Left bud | 0 | 0 · Bluetooth Classic | 0 |
| Right bud | 1 | 0 · Bluetooth Classic | 1 |
| Charging case | 2 | 1 · Bluetooth Low Energy | 2 |

These are different fields with the same values on this build. The iPhone
uses the serial to look up membership. For a stored part ID it can look up
`partIdentifier` in the product's `layoutTemplate` and interpret `partType`.
That role takes precedence over the fallback for IDs 0, 1 and 2. Other
products can use the same response format for a different layout.

The iPhone creates a group with its own identifier. Each listed serial
starts **unpaired**, even though the group's Find My network switch starts
enabled. When a member's record is ready, the host checks its pairing time
and looks up that serial's part information. A successful association
records the member's identifier and marks just that serial paired. Listing
the case therefore leaves its own association outstanding.

The Classic coordinator can finish its part while Low Energy pairing is
still pending. It can also defer completion when pairing the buds fails
and a group is available. The code has a case-specific path and accounts
for situations where no Low Energy part needs pairing. There is no evidence
of a universal left → right → case sequence.

The V2 verification path keeps the group relationship separate from the
status of individual parts. It can request a local pairing check, initial
pairing, pairing both buds again or repairing selected parts. Keep unknown
parts unknown. The Swift state numbers are internal to iOS and cannot be
used as Bluetooth field values.

## Decode saved responses

These [offline decoders](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/findmy)
expect one complete command after reassembly. Neither sends a request.
The sizes below include the two-byte little-endian response code.

| Response | Size | What the decoder preserves |
| --- | ---: | --- |
| Find My version (`080D`) | 6 bytes | Revision, minor and 16-bit little-endian major. |
| Group listing (`010C`) compared with `040A` | 115 bytes + 88 bytes | Per-part serial comparison on A3064 9B47. No serials or addresses in the result. |
| Network ID verification V2 (`040A`) | 88 bytes | Network ID result, reported beacon count and populated slot indices with status. |

**Group listing.** After the command and count, each of four 28-byte
rows holds a 20-byte serial, six address bytes, a part ID and a transport
byte. iOS takes the declared prefix. On A3064 the writer declares three
even when a serial is blank. LibrePods requires three distinct, nonempty
serial fields, distinct known IDs and the expected transports for this
comparison. It ignores the padding row. It compares all 20 bytes in place
against the corresponding verification slot. A mismatch warrants checking
the two captures for a stale or replaced part. It cannot identify an owner.

**Verification.** Unlike the group listing, the verification response has
no per-row ID. It uses the original position, including holes.
V2 reports the network ID result independently from the status of each
part. A match can coexist with an unpaired part. After the two header
fields, the decoder visits all four 21-byte slots even when the reported
count is lower. It checks each status, drops slots whose 20-byte serial
field is empty, and discards all serials. It preserves sparse indices
and flags a count mismatch. A network ID mismatch can return no parts.
The selective repair path uses serials marked explicitly unpaired.
An unknown status gives no such evidence.

The reporting bud can use cached peer and case state. The case's paired
and paired-but-disabled values both become paired here. The case's
separate `0228` response includes physical presence flags for the coupled
buds. Neither report establishes that the case is enrolled and online.

## Verify the group and its members

On iOS 24A446 the group and member record constructors use the same
current-user `BeaconStore` zone. The save path queues changes on the
private database of the same container named by rustpush. Each record
has its own UUID. The iPhone processes the two types independently.

| Record | Evidence to compare |
| --- | --- |
| `BeaconGroup` | Its encrypted `beaconMap` links the serial of each paired part to the member record's UUID. |
| `MasterBeaconRecord` | Its encrypted `groupIdentifier` can link back to the group UUID. A missing link leaves that relationship unconfirmed. |

For Pro 3, check one group and three distinct members. A name, a sharing
circle or a device-list entry cannot substitute for either direction of
the link. The [rustpush member model](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/findmy.rs#L409-L430)
omits the group link, and its sync loop skips the group record type.

The [offline comparison](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/findmy/FindMyReadback.kt)
uses temporary references in place of identifiers. Supply a new attempt
for each account, pairing or set of physical parts. Compare the final save
reply against a separate owner read of the group and all three members.
Each read must start after the save reply. Group and member responses may
arrive in either order. Never combine partial groups across attempts.

The result describes consistency of the supplied evidence only. Its source
and timing must come from an authorized client. A cache entry, shared item
or save response alone leaves the result unconfirmed. This is a conservative
diagnostic rule. The iPhone's local completion check is less strict.

## How to handle an interrupted setup

The owner store checks for a primary Apple Account. On the cloud path
the host submits a CloudKit modification, validates the returned group
record and requests a local save. An empty result cannot confirm success.
A local-only path can also reach the caller's completion handler.

The subsequent pending check looks up a **local** group by group Bluetooth
address. Missing or unreadable data, including before first unlock, leaves
setup pending. With the network enabled, any unpaired or locked member
keeps it pending. With the network disabled this particular check looks
only for unpaired Low Energy members. An empty member map can pass either
check. Confirm expected part coverage separately. This check provides no
independent readback from Apple.

* When an existing group has a [record conflict](https://developer.apple.com/documentation/cloudkit/ckerror/code/serverrecordchanged?language=objc),
  the traced update path rereads the local group by UUID, reattaches the
  member and tries once more. This retry applies to the record update only.
  Whether a separate cloud sync has refreshed that file is unknown.
* The traced creation path waits up to 60 seconds for the member and
  separately up to 60 seconds for the group save. These are local waits.
  An explicit group failure can trigger an attempt to unpair the new
  record. The timeout branch throws without entering that cleanup block.
  A separate interruption path calls an undo method that returns immediately
  in this build. Check which records survived before deciding what to retry.
* A daily success counter can coexist with a disabled case or an older
  unpair reason. Treat those readings as history. They cannot confirm
  the account, group, current case state or either bud.

The missing integration for LibrePods is an owner-authorized way to validate
setup, save and read back the Apple Account group, and verify the current
parts. Until those results are available, LibrePods shows the diagnostic
history without reporting the AirPods as enrolled.
