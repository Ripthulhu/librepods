# Charging case, power and firmware reports

[Android protocol reference](../../android/PROTOCOL.md) · [Receiver telemetry](telemetry.md) · [9B47 power research](../airpods-pro3-9b47/charging-override.md)

| Question | Preferred evidence |
| --- | --- |
| What is the charge now? | A fresh connected reading, then a uniquely associated nearby advertisement. |
| Has the temporary charging request been sent? | Three completed writes on the same connection. The case's actual policy remains unknown. |
| Which build is installed? | Read the matching case endpoint's active UARP version after reconnect. On Pro 3 a fresh CaseInfo reply also works. |
| Did the case receive the update? | Distinguish an offer, a range request, bytes served, signing, Apply and the later active build. |

## Case setup broadcast

The Pro 3 case on 9B47 can advertise on the Find My setup path before
enrollment. Opening the lid starts a ten-minute timer, even if the
earbuds are outside the case. Opening again resets the timer. Closing
the lid leaves the current deadline in place. In two archived recordings,
the last matching beacon arrived about 595 and 599 seconds after a
Pro 3 lid-open indication. These indications are approximate.

| Setup state | Event | Result on 9B47 |
| --- | --- | --- |
| `PAIR_ADV_HALTED` | Lid opens | Enter `PAIR` and start advertising. |
| `PAIR` | Lid opens again | Rearm the 600-second timer. |
| `PAIR` | LE connection accepted | Stop setup advertising and arm a separate 60-second connection timer. |
| `PAIR` | Disconnect while still unbonded | Request advertising again with a fresh 600-second timer. |
| `PAIR` | Advertising timer expires | Stop advertising and enter `PAIR_ADV_HALTED`. |

In a Pixel 10 Pro XL test with [Find open](find-my.md#keeping-a-case-visible-during-a-longer-search),
the first matched signal triggered a short LE connection. The second
connection ended 482.7 seconds after the first reading. Find received
146 more matched case readings after minute ten, including 64 after
minute twelve. The signal was still present when observation stopped at
13 minutes 19 seconds. An earlier run without either connection ended
at 9 minutes 59.8 seconds. These times measure reception on the phone.
They do not establish an exact expiry after renewal.

Only the lid-open event left the halted state in a replay of all 38
named events. The radio firmware uses [Nordic S113](https://www.nordicsemi.com/Products/Development-software/S113),
which supports peripheral and broadcaster roles. An active scan can
get a reply while the case is advertising. We found no listener for a
phone broadcast once setup advertising stops. A controller wake from
a timer or charger has no demonstrated path to a lid-open event.
Provisioned cases can use different states such as `NEAR_OWNER` and
`WILD`. Silence alone cannot establish Apple Account status.

Look for Bluetooth LE Service Data (AD type `16`, UUID `FD44`), with
exactly 21 bytes after the UUID beginning `4C 00 00 00 29 20`. The last
two bytes in this prefix are the little-endian product ID. Android needs
a separate service-data filter because a matching advertisement can omit
manufacturer data entirely. The payload identifies a model. A separate
[match to the component list](find-my.md#how-the-case-is-identified)
can associate its advertiser with a saved pair. Neither supplies a
verified battery percentage or proof of ownership.

Firmware references in 9B47 case `NERF.bin` (file offsets) include the
boot choice at `3930C`, state table at `5C430`, lid handlers at `3811C`
and `38152`, connection handlers at `3815C` and `38324`, timer at
`3809C`, and service data at `3A94C` and `3CDB0`.
The separate short battery record builder at `3BFD0` checks the availability
of a payload before emitting the report below.

## Battery advertisements

The separate case advertisement is accepted only for a saved, bonded AirPods
Pro 3 with a current, nonzero 16-byte advertising key. Exactly one Apple type
`07`, length `11` record must occur in a complete manufacturer-data TLV stream.
Its total size is 19 bytes and byte 2 must be `06`. AES-128-ECB decrypts bytes
3..18. The plaintext must begin `29 20`, have zeros at 8/10/11, and have zero
upper four bits in lid byte 2. Slots 3/4/5 are case/left/right. `FF` means absent.
Otherwise bit 7 is charging and the remaining percentage must be 0..100.
`7F` is invalid here. Variant bytes 6/7, transient byte 9 and counter bytes 12..15
stay opaque. Neither a fixed variant nor a monotonic counter is required.

Require a unique match. The key and layout associate a report with a
saved pair without establishing sender identity or ownership. Disconnected
pairs can receive levels without an AACP socket or IRK. These advertisements
cannot trigger pairing, connection, lid invitations, finder ownership,
ear state or audio routing.

Live connected component readings take priority. Nearby presence and
charging expire after 90 seconds even on a connected link. An absent slot
can retain a cached percentage with its **original** timestamp. With
caching off, expired readings disappear. Compare the scan time separately
for each component. A late observation may fill a missing slot without
overwriting a newer reading for another component.

The Dynamic Island keeps the last direct percentage while the same
control connection is active. The AirPods can go several minutes without
a change. Closing or replacing that connection retires those readings.
Newer paired proximity reports can refresh earlier proximity readings.
Each expired component loses its own percentage. The charging symbol
requires a fresh reading even when the percentage is still valid.

An identical encrypted block never renews battery freshness for that pair/key,
even after address rotation, scanner restart or battery expiry. A changed
block with a newer current scan timestamp can be fresh even if the counter
decreases. Duplicate suppression gives no replay protection. Key changes,
unbonding and service retirement discard association history.

[CaseBatteryReport](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/ble/CaseBatteryReport.kt)
uses the layout in [Stuffz AirPods at 8bd0354](https://github.com/stuffz/airpods/tree/8bd035451668388860e62fcc0a4a624a608d9d3a).
The local closed-case test saw only the existing bud format. The short
format below is a **synthetic fixture**.

| Input | Hex |
| --- | --- |
| Example key | `000102030405060708090a0b0c0d0e0f` |
| Plaintext | `29200a3ddedd510b00000000f7821600` |
| Manufacturer record | `071106aea248933e2159872f2c5ae5c8bf0f31` |

## Temporary full charge

**Charge to Full Now** requests a four-hour exception on direct Pro 3 / 9B47.
Before each write require the same accepted settings socket and control
session, fresh model and firmware, live `09/3B = 1` and no pending change
to that setting. Leave the normal preference unchanged. Take one clock
sample for all three frames.

| Step | Complete frame or field layout | Purpose |
| --- | --- | --- |
| 1 | `04 00 04 00 1B 00` + u32 LE Unix seconds + u32 LE microseconds + u16 LE text length + UTC calendar text | Synchronize the UTC comparison clock. Reuse `HostClockPacket` |
| 2 | `04 00 04 00 17 00 00 00 02 00 09 00 01 00 00 00 00 00 00 00 00` | Modern selector `0x20000`, nine-byte version-1 body, zero u64 millisecond duration. Clear the current OBC prediction |
| 3 | `04 00 04 00 59 00 11 00 01` + u64 LE start Unix seconds + u64 LE end Unix seconds | Start at the clock sample's whole second. End exactly 14,400 seconds later |

Use the modern selector width and prefix `01`. The 9B47 callback ignores
prefix 2. Reject invalid clocks and end times beyond u32 Unix seconds.
The whole-hour duration avoids truncation. A new prediction from another
host can independently rearm the hold. The final DEOC request triggers
policy reevaluation. No expired cancellation record is sent.

### Receipt and failure handling

- Serialize with edits to the normal charge limit from enqueue through
  publication. When the current report is missing, a single notification
  snapshot may be requested for this session. Opening the page or
  reconnecting never repeats the charge override.
- Stop on failure, owner loss or preference changes. Earlier steps can
  already have taken effect. `SENT` means three local writes completed.
  Diagnostics mark `device_acceptance=unconfirmed`. Suppress duplicate
  taps for five monotonic seconds after success.
- A per-device request receipt survives navigation and socket replacement
  in this process only. Expiry removes it without a write. Compare each
  bud's fresh starting percentage to unique readings strictly newer than
  the final write and less than 90 s old. Show the case separately.
  A higher percentage or charging flag cannot prove the policy applied.

Offline firmware replay produced a computed 100% target. Reaching full
charge, closed-case behavior and natural expiry need physical verification.

## Versions and updates

AACP `0x23` v3 has a 25-byte body with a split u64 case version, u32 product,
reserved value and bounded strict UTF-8 name. Accept only current-socket
reports and clear the snapshot on retirement. The version is independent
of a DULT firmware field. CaseInfo cannot authorize a nearby BLE connection.

Tahoe 26.7.3 (`25G342`) formats the packed integer into major, branch,
revision and optional lowercase suffix. These examples come from that
formatter.

| Packed case version | Public case build |
| --- | --- |
| `0x02005019` | 8B41 |
| `0x15005a0c` | 9A348 |
| `0x02005a1f` | 9B47 |

In a production UARP version such as `9.1.47.0`, the first three words give
major, zero-based branch and revision (`9B47`). Only zero fourth words
were verified. A3063 and A3064 reported 8B34 before an Android update and
9B47 afterward. A separate A3122 update showed 8B41 then 9B47. The first
post-install read came 11 min 26 s later. This measures the check time.

### Firmware families

The [family map](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/FirmwareFamily.kt)
joins three identifiers. Use the catalog ID to fetch the archive, the live
earbud ID to identify a UARP peer and the case ID to select the case route.
For example, the Pro 2 Lightning catalog uses A2618 while the peers report
other numbers. A retail model may identify the pair without being an
individual transfer target.

| Family | Catalog | Earbud peers | Case | Case images in 9B47 | Ticket |
| --- | --- | --- | --- | --- | --- |
| Pro 3 | A3064 | A3064, A3063 | A3122 | BAPP, NERF, ROSE, STFW | ROSE |
| Pro 2 Lightning | A2618 | A2699, A2698 | A2700 | NERF, R1FW, STFW | R1FW |
| Pro 2 USB-C | A3048 | A3048, A3047 | A2968 | NERF, R1FW, STFC | R1FW |
| 4 | A3053 | A3053, A3050 | A3058 | STFW | Packaged |
| 4 ANC | A3056 | A3056, A3055 | A3059 | NERF, STFW | Packaged |
| 5 | A3532 | A3532, A3531 | A3530 | STFW | Packaged |
| 5 Wireless Charging Case | A3440 | A3440, A3439 | A3529 | NERF, STFW | Packaged |

Pixel230 supports earbud and case transfers for all seven rows. Only Pro 3
has completed a hardware update here. The other six variants passed
offline tests with Apple packages. Confirm the peer numbers on other models during
read-only discovery, especially the second AirPods 5 earbud. Apple's
[model list](https://support.apple.com/en-us/109525) identifies the retail
variants and compatible cases. Matching image bytes across variants do
not make the cases interchangeable.

Two details in the 9B47 target maps make live discovery important. Both
Pro 2 packages list the Lightning earbud numbers in the map, including the
USB-C package. The AirPods 5 case maps list the corresponding AirPods 4
number alongside the new case number. LibrePods waits for the expected
live model and declines a different model. If discovery stalls, check
the identity reply before treating a missing offer as a signing failure.

Both Pro 2 archives include STFW and STFC. Count only the appropriate
image toward case progress. The two archives share a board name and a
release number but contain different earbud images. Check the catalog
checksum, URL, both bundle identifiers and embedded build before offering
the SuperBinary. A changed family retires the previous transfer and any
pending resume. A primary change within a pair keeps the same family.

For the [signing exchange](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/CasePersonalization.kt),
the Pro 3 ROSE row measures `rkos`, `sbd1` and `icnf`. The two Pro 2 R1FW
rows measure only `rkos` and `sbd1`. Match the challenge to the asset ID,
payload row and measurements. Check the returned ticket against the case
identifiers, domain, nonce hash and each digest. The Pro 2 board and chip
IDs come from the challenge and still need live confirmation. AirPods 4
and 5 packages have no corresponding personalization row. LibrePods skips
the signing request on those models.

For offline tests, set `LIBREPODS_FIRMWARE_9B47_DIR` to a directory of
Apple archives ending in `<catalog>-9B47.zip`. Optionally set
`LIBREPODS_FIRMWARE_CATALOG_DIR` to a directory of `<catalog>-macos.xml`
files and any additional `<catalog>-<build>.zip` files they reference.
Run `./gradlew :core:testDebugUnitTest --rerun-tasks` from `android`.
The tests use local files and simulated challenges and tickets. They
neither contact Apple's signer nor send firmware to a device.

### Asset direction

The following exchange was observed with Pro 3.

1. **Case to host.** An MTIC announcement can precede the model reply.
   After identifying A3122, Tahoe echoed `0D`, read the 44-byte SuperBinary
   header, then each 40-byte descriptor, metadata and payload. Replies
   supplied up to 206 bytes. Advance by actual bytes and request the rest.
   The 9,030-byte asset required 92 reads. Tahoe sent `09` with the case
   asset ID and flags 1. The case echoed `0F` before requesting firmware.
2. **Host to case.** The case chooses firmware ranges. After the header and
   descriptors the first Tahoe payload was BAPP at offset 308,221. Android
   served 2,028,412 bytes from a 17,881,231-byte offer in about 21 min 28 s.
   Display bytes sent. A percentage of the whole offer would misrepresent
   progress.
3. **Signing and installation.** Tahoe completed ROSE signing before the
   first STFW request. A bodyless HEAD returning HTTP 401 establishes
   endpoint reachability only. LibrePods checks the 32-byte nonce hash
   (TLV `0x88B29108`) against the raw nonce (`0x88B29107`), uses the hash
   for `Rap,Nonce` and verifies ticket `BNCH` before delivery. A synthetic
   704-byte challenge exercised both fields. Signing alone cannot establish
   that Apply succeeded.

LibrePods also reads announced MTIC assets during normal paired operation.
[Battery health](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticBatteryHealth.kt) requires
the matching model, event and payload length. Retain the last available
component fields. Physical ear comes from the record independently of relay
endpoint or primary. Zero capacity contributes no value. Historical
temperatures are maximum, average and minimum in whole °C as LE 16-bit
integers starting at `0x5F` for case and `0x87` for earbuds.

## Charging-case preferences

The connected earbuds receive these AACP controls. Both use a one-byte
value followed by three zero bytes. The case speaker and the earbud chime
have separate settings.

| Preference | AACP frame | Behavior in 9B47 replay |
| --- | --- | --- |
| Charging case sounds | `04 00 04 00 09 00 31 vv 00 00 00` | `01` for On and `02` for Off each reached a `caseTone` storage write. |
| Case volume | `04 00 04 00 09 00 40 vv 00 00 00` | The local handler returned without writing `caseVol` for 0, 15, 50 and 100. |

These are offline results for Pro 2 Lightning and USB-C, Pro 3, AirPods 4
ANC and AirPods 5 with wireless charging. In the Pro 3 image, the control
parser at `0x79228` dispatched both identifiers to the callback at
`0x9640c`. The volume branch reached the return at `0x97050`.
The separate reader at `0x1755c8` passes the stored byte to `0x9bfb8`,
which uses values from 15 through 100 and takes a fallback path otherwise.
LibrePods omits the charging sound switch and case volume slider. Neither
command reliably changed the audible result. The peer event that writes
`caseVol` has no verified host equivalent. See the [control table](../control_commands.md#model-and-firmware-scope).

### Direct charging chime control

[Apple's settings guide](https://support.apple.com/en-ie/guide/airpods/dev57e5b7e58/27/web/27)
describes the charging sound switch on iPhone, iPad and Mac. It doesn't
specify the Bluetooth transport or guarantee Android access.

On a Pro 3 running 9B47, requesting Off through the earbuds left the
plug-in chime audible with the case empty and with one earbud docked.
The earbud's `caseTone` record cannot confirm the case's mute state.

On the same pair, a Pixel 10 Pro XL connected directly to the matched
case with the lid open. Discovery returned a nonempty service list
without a usable sound control point. The app closed the link before
subscribing or sending any command. This distinguishes unavailable controls
from an unreachable case. Discovery alone doesn't identify the account
state or show whether another phone would have access.

On iOS 27.0.1 (24A446), Settings checks product support, then
`HeadphoneManager` gives the headphone record's serial number to
`BTAirPodsControlServiceClient`. The client enables Find My support in
Core Bluetooth and looks up a peripheral with
`retrievePeripheralsWithFindMySerialNumbers:completion:`. The sound
command itself travels over Bluetooth LE. A successful read of the silent
flag gives Settings the inverse value for the sounds switch. This trace
doesn't establish whether the lookup needs an internet connection.

The case has its own Bluetooth LE control point. In the 9B47 case radio
image (`NERF`), both registration paths at file offsets `0x3d49e` and
`0x3b51e` check the accessory pairing flag at `0x40388`. The Find My
network setting has a separate check at `0x403a4`. In an offline replay,
both registration paths reached the sound service with a pairing record
and either network setting. Both skipped it when the record was missing.

A Bluetooth bond alone takes the case to `PAIR_BONDED`. Completing the
accessory session is a separate step. An FD44 setup beacon or an encrypted
Bluetooth connection can therefore exist without the sound service.
[Standalone case pairing](find-my.md#standalone-case-pairing) can avoid
the ordinary Find My group lookup. The case still sends the finalization
data to its coprocessor and checks the result. An error can also
produce a reply. Whether a Pixel can complete setup and establish the
required encrypted link afterward is unverified.

* Service `2EE26CD4-C04E-41CE-905A-B4054F5D1770`
* Characteristic `71060001-413A-41EA-AF86-8CECFA21D057` with Write and Indicate

The Pixel experiment matched the address supplied by the connected
earbuds to a fresh, connectable [setup broadcast](#case-setup-broadcast).
It read Device Information (`180A`) → PnP ID (`2A50`). The Pro 3 fixture is
`01 4C 00 29 20 01 00` in wire order. The last field is PnP revision 1,
independent of the firmware build. A failed read leaves the check inconclusive.

The experiment checked the discovered attributes for the sound control above
and for the setup control (`FD44` / `4F860001-943B-49EF-BED4-2F730304427A`).
Each usable control requires a unique primary service, a single matching
characteristic with Write and Indicate, and one `2902` descriptor. No
control is invoked during this check. Connecting may extend advertising.
The result says nothing about account ownership or Apple's validation decision.

On a Pixel 10 Pro XL with the empty case open and both earbuds connected,
this check matched the Pro 3 PnP ID and the setup control. The discovered
attributes did not include a usable sound control. This result can also
occur with an incomplete or ambiguous sound service. The check did not
try to register or provision the case.

The sound characteristic and its indication descriptor require encryption.
The table below gives the expected responses from firmware replay.

| Action | Write with response | Expected indication |
| --- | --- | --- |
| Read | `01 02 08` | `01 03 08 00` sounds on or `01 03 08 01` sounds off |
| Turn sounds on | `01 00 08 00` | `01 01 08 00 00` |
| Turn sounds off | `01 00 08 01` | `01 01 08 00 00` |

The last two bytes of a Set reply are a little-endian status. A successful
write would still need a separate readback and an audible check.
This channel exposes a mute flag. No independent volume command was found.

In `NERF`, the dispatcher at `0x3d950` sends mute writes and reads to the
case processor via B2P `0x4B6` and `0x4B8`. In `STFW`, the power-source
change at `0x2ff7c` leads to tone 6 at `0x406ba`. The playback check at
`0xec20` uses the mute bit saved by `0xdeb4`. Tones 1, 2 and 10 bypass
that check, so a locator sound is a poor test of the charging preference.

## Charging-case sound research

The production locator experiment was removed. Its Windows tests produced
no audible playback. The normal case sound preference is independent.
Retained fixtures identify vendor `004C`, source 1, product `2029`,
version 1. This alone cannot associate a nearby case with a bonded pair.

| Route | Service / characteristic | Start / Stop |
| --- | --- | --- |
| DULT | `15190001-12F4-C226-88ED-2AC5579F2A85` / `8E0C0001-1D68-FB92-BF61-48377421680E` | `00 03` / `01 03` |
| Hawkeye configuration | `FD44` / `4F860002-943B-49EF-BED4-2F730304427A` | `01 00 02` / `01 01 02` |
| Hawkeye non-owner | `FD44` / `4F860003-943B-49EF-BED4-2F730304427A` | `01 00 03` / `01 01 03` |

DULT Command Response is exactly six bytes, `02 03` + u16 LE request opcode
+ u16 LE status. Completion is `03 03`. See
[DULT draft 03, section 3.13.4](https://datatracker.ietf.org/doc/html/draft-ledvina-apple-google-unwanted-trackers-03#section-3.13.4).
Hawkeye configuration uses seven bytes, `01 0B 02` plus the two words.
Completion is `01 0D 02`. The non-owner reply format is unknown.

The test helper bounds the entire Start window to two seconds, attempts
Stop once on exit and restores and reads back the original CCCD. A timed-out
or cancelled operation invalidates confirmation on that connection.
A late Start callback cannot confirm Stop. The helper leaves bonds intact.
