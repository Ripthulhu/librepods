# Pro 3 sensors and service discovery

[Android protocol reference](../../android/PROTOCOL.md) · [Motion wire formats](../../android/SENSOR-PROTOCOL.md) · [9B47 stem input](../airpods-pro3-9b47/stem-input.md)

Use ordinary `0x19` for [classified Android actions](../../android/PROTOCOL.md#stem-controls-without-media-playback).
The WX catalog lists sensor providers. A catalog, an acknowledged feature
change and a flowing stream of input reports are separate observations.

## Discovery

**Live signals → Stem sensors** counts distinct service addresses on the
current connection. An ordinary Pixel connection can advertise five services
in groups of one, two and two. A 13-list replay across nine Pixel captures
found nine type 1 and four type 3 catalogs. Both can carry descriptors.
Require matching `drvcomm` and `neorelay` identities, the same location
and the reviewed HID descriptors. A location does not identify an ear.

A primary change invalidates both bindings and readings even when addresses
repeat. Discard any partial WX frame from the previous primary. A first
valid role after an unknown role labels the current catalog and preserves
its partial frame. Swap start (`47`/`48`) blocks stem requests until completion
(`49`/`4A`) or a valid changed role (`08`). With the viewer open and audio
idle, request a fresh catalog once after 500 ms if the providers have not
already arrived. **Reconnect controls** repeats ordinary setup without
Fast Connect. A failed settings restore requires a full reconnect.

### Optional connection sequence

On a direct Pro 3 / 9B47 connection, the standard retry and Fast Connect
trial reopen only the controls. Both require idle sensors, calls and mic.
Playback can be paused or steady from the same phone, with matching
Android route, AirPods media source and active local player. The raw
test and ordinary post-swap control reconnect still require paused audio.

| Step | Operation |
| --- | --- |
| 1 | Retire the existing control socket. Wait one second. Open the temporary socket and require positive service-4 acceptance. Capabilities alone are insufficient. |
| 2 | About 250 ms after acceptance, leave the setup slot empty for standard retry. For the approved Fast Connect trial send exactly `04 00 04 00 45 00` once. |
| 3 | Hold for one second, close only that socket, wait a **separate** second and open a fresh control socket. Require fresh acceptance. |
| 4 | After about 250 ms announce D7. At 200 ms intervals request notifications, capabilities, then all WX descriptors. Do not send `45` again. |
| 5 | Wait for the first descriptor burst plus 1.2 s, or 45 s if none arrives. Resume ordinary clock, host options, hold settings and remaining initialization. Continue accepting late descriptors. |

These delays are host policy. The [Probe comparison](../airpods-pro3-9b47/capture-findings.md#progress-from-five-services-to-raw-input)
observed first descriptors 48 ms to 34.3 s after the query. Four primed
runs yielded 20 services. An ordinary control reconnect yielded five.
Fast Connect has **no verified undo** and cannot guarantee a larger catalog.
The sequence leaves raw forwarding off.

### Fresh Classic connections

**Automatic stem discovery** defaults off per pair. Enabling it sends
nothing immediately. After an observed Classic disconnect, LibrePods
gets one opportunity when it first tries to open the controls. A saved
Pro 3 / 9B47 identity suffices while live metadata is pending. Conflicting
reports, busy audio, calls, microphone use, active sensors or setup failure
can consume that opportunity without a write. Neither a BLE disconnect nor a control
reopen qualifies. If Android omits the transport, LibrePods requires a
previous control session and confirmation that Classic is down. A missed
disconnect or process restart falls back to ordinary setup. Turning the
option off prevents future automatic sends.

**Check on next Bluetooth connection** arms a one-shot diagnostic on that
pair for two minutes. It has the same idle requirement, consumes failed
attempts and cannot survive process death. Closing audio profiles alone
can leave Classic connected.

Both options use the ordinary control socket. After requesting service 4,
LibrePods waits 200 ms, then allows up to one more second for explicit
acceptance. A capabilities report alone cannot authorize `45`. The app
sends source features (`4D`), optional Fast Connect (`45`), the notification
filter (`0F`) and a capability request (`01 00 08`). It then announces the
[selected source device](../../android/PROTOCOL.md#host-identity-experiments)
(`24`, iPhone by default) unless the user chose Off.
A primary change or expired request blocks `45`. Ordinary setup can repeat
after a later write fails, but the app attempts `45` only on the first pass.
The manual comparison also checks the previous primary on its temporary
socket. A changed or lost `08` role cancels the attempt even if neither
bud sent a swap notification.

Android can take longer than 250 ms to report audio state during a route
change. For each fresh-link check, if the app's own idle result arrives
after that deadline, it takes one new reading. A busy result, a failed
query or a second stale result still blocks Fast Connect. The app checks
Android playback and recordings before taking the socket writer lock.
Under the lock it rechecks local state and the age of the call-state
reading. A change visible only to Android during that wait can go undetected.

Settings load independently of the sensor list. Count distinct services
across successive WX reports and check the stem pair separately. If only
five services appear, the manual **Try Fast Connect** action still offers
the [two-socket comparison](#optional-connection-sequence) with separate confirmation.
LibrePods never runs that fallback automatically.

On one Pixel 10 Pro XL reconnect with Pro 3 / 9B47, the existing controls
showed five services before the full Classic disconnect. On reconnect
the first idle read took 269 ms. A fresh read passed. LibrePods recorded
one inline write 210 ms after opening the control session, requested WX at
827 ms and received nine descriptor batches at 2,740–2,797 ms. The same
session reached 20 distinct services without a primary change. The viewer
verified `drvcomm` and `neorelay` at location 2. That build announced Mac
before notifications. No matched run isolated the effect of `45` or
`24`. The hearing meter and raw input were not tested on that connection.

The following hardware observations used the earlier two-socket sequence.
They establish a baseline for comparing the single-socket path.

| Pixel / 9B47 observation | Result |
| --- | --- |
| Full Classic reconnect without priming, then an idle primary change | Five services persisted on two links. |
| Primed retry during music on an existing link | Five remained after 45 s. A later primary change with music paused exposed 20 without another host request. Both swap directions worked in separate runs. |
| Fresh idle Classic link, one-shot setup | Fast Connect at 259 ms. First 20 descriptors 635–713 ms after replacement acceptance, before the WX request at 864 ms. A second 20 arrived at 928–1,016 ms. |
| Fresh idle link, automatic option only | Fast Connect at 258 ms. First 20 descriptors at 361–473 ms, then the same 20 after the 874 ms query. Primary stayed right. No raw forwarding. |

Count unique services across bursts. If five remain after a primed retry
and a current `08` role is available, the guide can suggest pausing,
docking only the indicated primary for ten seconds and wearing it again.
The first fresh-link test bound driver 1 and relay 9 at location 1. Never
hardcode these IDs.

The [firmware evidence](../airpods-pro3-9b47/host-features.md#opcode-0x45-minimal-frame-and-measured-boundaries)
suggests a later provider snapshot can sample a changed peer budget.
A descriptor query enumerates eligible services. The recordings do not
reveal the live budget, category mask or exact snapshot time.
LibrePods leaves the persistent `stdymode` feature untouched. Its read
handler returns an error, input 9 can predate a queued change and a change
can propagate to the other bud.

### How Apple signals Fast Connect

The iOS 27.0.1 (24A446) `bluetoothd` has two paths. The same
`Device/EnableHDR` and controller check selects a larger local receive MTU
and controls the optional indication on each path. This is static evidence
for one iOS build. The available live Apple captures are from a Mac.

| Setup path | Order when the check passes |
| --- | --- |
| Ordinary AACP | After service 4 connects, send source features (`4D`), then `04 00 04 00 45 00`, then the notification filter (`0F`) on the same socket. |
| Profile Fast Connect (PFC) v5 at both ends | In the type 3 AACP descriptor, send channel parameters (`01`), an empty tag (`19 00`), then source features (`1A 08` and eight bytes). On success, process queued events without repeating the standalone setup. |

With an older PFC version on either end, the completion handler selects
standalone setup again. The empty tag belongs inside the PFC descriptor.
It is **not** a standalone AACP command. Neither iOS path requires the
temporary control socket used in LibrePods’ discovery experiment.

On Pro 3 / 9B47, both indications can update the [same per-peer value](../airpods-pro3-9b47/host-features.md#opcode-0x45-minimal-frame-and-measured-boundaries).
The host's receive MTU matters because it limits what the buds can send
back. Four archived Pixel service-4 connections advertised 8,087 bytes
from the phone and 2,582 from the buds. This establishes capacity on those
connections. It does not confirm that the update ran or the timer started.

The [source-type announcement](../airpods-pro3-9b47/host-features.md#how-the-iphone-announces-its-source-type)
is a separate step. Both iOS setup paths reach it after requesting
capabilities. Keep the source type fixed when comparing Fast Connect
behavior across runs.

### Mac profile setup and the hearing meter

The name **Fast Connect** covers two different messages here. On the Intel
Mac running Tahoe 25G342 with Pro 3 firmware 9B47, the AirPods initiated
Profile Fast Connect (PFC) in an L2CAP Echo request. The Mac negotiated
the profile channels together. PFC type 6 came **from the AirPods**.
LibrePods’ optional six-byte `04 00 04 00 45 00` travels **to the AirPods**
on an already accepted AACP control channel.

| Same Mac capture, 5 December 2026 | Ordinary control setup | Profile Fast Connect |
| --- | --- | --- |
| Control initialization | Service 4 handshake, then `4D` | Capabilities in the profile descriptor, then configuration and completion |
| WX discovery | Two empty field-4 requests | Same two requests |
| Published services | 16, 14, 18, 19, 20 | Same five, including HostLibHID at 19 |
| After the primary changed | Five again, without a new query | Five again, without a new query |

Neither path showed a standalone `45` or a HostLibHID timer request.
The Mac capture demonstrates one-pass profile setup. It does not show
how to get 20 providers or start the hearing meter. The `45 00` in the
Mac’s profile configuration is a **69-byte length**.

On 9B47 the meter checks a live per-peer value at `0xc0e68`. An offline
replay of feature 1 with a 200 ms interval returned SET `0xe00002c2` and
HID `02 05` at 1009, matching a Pixel rejection. At 1010 the same
request reached the scheduler. The [publication path](../airpods-pro3-9b47/host-features.md#opcode-0x45-minimal-frame-and-measured-boundaries)
uses a snapshot of this value. A catalog count cannot establish timer
access. Verify the SET reply and fresh readings separately.

## Forwarding and input

Check the full u16 LE WX body length. Repeated field-7 inputs can accompany
a single SET or GET reply (field 9 or 11). One 169-byte capture contained
four inputs and the driver `82 01` GET result. Only the matching feature
reply can confirm an operation.

The [15-second test](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/StemProbe.kt) requires
fresh firmware identity, an idle route and the verified provider pair.
Read original settings, confirm edits by readback and enable driver
feature `82` last. Attempt to restore changed settings on exit. Allow
one attempt per connection. A Pixel run received 1,902 reports and
verified restoration. Losing the connection or changing providers can
prevent that check.

[StemReports](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/StemReports.kt) accepts reviewed
type-3 relay input. The viewer keeps up to 120 readings per signed series
while open. A gap represents missing data. For classified events, accept
only 20-byte `D1` records from the bound relay. Ignore native `01` copies
and adjacent duplicates. Byte 10 gives press/release (1/2). With no edge,
byte 11 gives single, double, hold, triple, swipe up or swipe down (1–6).
Double and triple await live confirmation. The last 12 events are local
diagnostics and never dispatch controls.

## In-ear detection

Ordinary `06` wear reports describe both buds in primary/secondary order.
Count repeats even without changes. A [D9 classifier read](../airpods-pro3-9b47/ied-diagnostics.md#reading-the-active-provider-in-librepods)
samples the **current primary**. A primary change clears that reading.
The Pixel checks distinguished In ear, Checking for ear contact and On a
surface with raw forwarding off.

**Live signals → In-ear** starts passive. Count field-7 records, those
addressed to the bound provider and those matching the verified 28-byte
format separately. WX types 1 and 3 qualify. Feature replies cannot
increase spontaneous-input counts. **Check forwarding** performs a single
driver-feature `82` GET without writing.

**Follow wear events** groups ordinary reports after 300 ms of quiet.
An idle viewer can request D9 at most once per second. Events expire
after two seconds. There is no periodic poll or retry without a new event.
Label replies separately. A mode change resets the observation. Closing
the tab, backgrounding or losing the connection cancels follow mode.
The Pixel saw ordinary wear notices without spontaneous detailed inputs.

## Motion and heart rate

Ordinary AirPods 3 (A2564/A2565) use RemoteHID `0x00000800` with a matching
XML declaration. Pro 3 uses SensorDataWX. Packed WX log types 5 and 7
require the current motion provider and a validated 56-byte layout. Type
7 needs one packed stream entry. This form has a device timestamp and no
counter. Duplicate, missing and backwards timestamps cannot increase the
fresh rate. A static pose can still be fresh. Reset the measurement window
on primary changes.

Pro 3 calibration follows pair, firmware, physical primary and the opaque
second role byte. Secondary Connected and Quickdisconnect changes alone
can reuse the mounting basis. Live motion still checks the entire role
and session. Conflicting prior profiles require recalibration.

For heart rate, discovered RTBuddy bindings take precedence over legacy
IDs 19, 20 and 84. Activation service IDs are distinct from report IDs.
If another sensor takes a motion or heart-rate address, stop using that
address immediately. A delayed Stop could reach the new sensor. A fresh
matching descriptor can restore the binding. Suppress guesses at a retired
address for the rest of the session.

WX field 6 remains partly understood. For motion and heart rate, LibrePods
only retires addresses explicitly named by length-delimited `08 <id>`
entries in type 1 or 3 reports. The stem test takes the more conservative
step of retiring its whole provider pair on any field 6 change.

## Multimodal Context

| Opcode | Observed shape | Interpretation |
| --- | --- | --- |
| `0x52` | u16 LE length plus opaque bytes. The viewer recognizes `03 00 02 01 xx` with `xx` = 0 or 1. | Tahoe forwards context to accessory observers. The flag's meaning is unresolved. |
| `0x55` | Version 1, length 1 as u16 LE and a byte. `01 01 00 19` idle, `01 01 00 32` during playback. | Sensor Streaming Config. Tahoe's `BTAccessoryManagerGetSensorStreamingFrequency` reads that byte. The values 25/50 do not establish measured Hz. |

Keep unknown shapes opaque. Neither message changes playback, sensor
subscriptions, receiver buffers or RTP timing. Adaptive Volume is `0x4C`.
Display the reported setting, requested interval, received rate and fresh
poses separately.

The [Context timeline](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/ContextTimeline.kt)
groups speech stages, wear, role, mode, the preference and manual markers.
A primary change clears the preceding stage. CSV includes elapsed times
and numeric values for up to 128 events.

Across 57 Tahoe captures, 139 conversation reports and 30 matching context
messages appeared. Nine flag-0 messages followed stage 8 by 1–30 ms.
Ten flag-1 messages followed stage 9 by 91,447–92,040 ms. In a separate
Pixel check, Transparency followed five stage-1 starts within 2–7 ms.
Ducking was audible. No recognized flag, stage 8 or stage 9 appeared
in about 225 s. This leaves the delayed stage-9 association untested there.
