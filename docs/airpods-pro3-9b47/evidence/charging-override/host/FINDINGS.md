# Host-side charging override: payload, clock and transport

## Result

The missing host producer for AACP `0x59` has been identified. A public
decompilation of **iOS 26.1 (23B85) audioaccessoryd** creates a 17-byte DEOC
temporary-disable payload from two **Unix timestamps in seconds**. The first
byte is subtype `1`. This agrees with the existing **AirPods Pro 3 9B47**
receiver proof. The supplied **iOS 27.0.1 (24A446) bluetoothd** independently
confirms both the event-type-12 transport to `0x59` and the Unix-epoch clock
synchronization sent through `0x1B`.

The user-requested temporary action retains the ordinary charge-limit
preference. Its native DEOC mechanism is a **time window**, however. The host
producer examined here chooses a morning expiration and can resend the window
after reconnection. These sources do not establish termination on the first
full charge or first removal from the case.

This package also traces the complete **MobileBluetooth custom-message route
to AACP `0x17`**. The modern header preserves the full 32-bit client selector,
including `0x00020000`, and copies its payload unchanged. Payload-level OBC
semantics belong to the separate PowerUI and firmware analysis; the transport
does not validate those semantics.

## Source qualification

Two kinds of evidence are kept separate:

- **Local machine code:** the exact supplied iOS 27.0.1 bluetoothd and
  MobileBluetooth images. Their complete SHA-256 identities, file offsets,
  preferred virtual addresses and bounded regions are in [proof-spec.json](proof-spec.json).
- **Public decompilation:** five audioaccessoryd files from
  `EthanArbuckle/iPhone18-3_26.1_23B85_Restore`, commit
  `90aa0cfe59d9682b4265e1354c8b19ec3c7823ab`. Their SHA-256 values and Git blob
  identities are in [public-source-manifest.json](public-source-manifest.json).
  The local analysis copies match the repository's blob identities exactly.
  This is a third-party decompilation of a different iOS version, not an
  original Apple source release or a substitute for the supplied binary.

The decompilation has visible reconstruction gaps: some Objective-C
floating-point arguments appear as `?`, and some local stack layout detail is
absent. The serializer's method names, two Unix-time conversions, integer
conversion calls, subtype and 17-byte length are mutually corroborated by the
9B47 receiver. Claims about unrelated missing arguments are deliberately not
made. Original binaries and full decompiled files are excluded from this
publication package.

## 1. The inner `0x59` writer

In [AAChargingManager.mm](https://github.com/EthanArbuckle/iPhone18-3_26.1_23B85_Restore/blob/90aa0cfe59d9682b4265e1354c8b19ec3c7823ab/usr/libexec/audioaccessoryd/AAChargingManager.mm),
`deocTempDisableIntervalAACPMessageWithInterval:` performs the following
operations:

1. Obtains the interval's start and end dates.
2. Calls `timeIntervalSince1970` for each.
3. Converts both numbers with `unsignedLongLongValue`.
4. Supplies subtype `1` and the two values to a 17-byte NSData object.

The recovered shape, combining that producer with the 9B47 parser, is:

| Payload offset | Width | Meaning |
| ---: | ---: | --- |
| 0 | 1 | Subtype `01` |
| 1 | 8 | Start Unix seconds, unsigned little endian |
| 9 | 8 | End Unix seconds, unsigned little endian |

The daemon's `_deocTempDisableIntervalAACPMessageIfNeededForDevice:` only
creates this message when `dynamicEndOfChargeEnabled == 1`. It prefers an
unexpired user-requested interval. Without one it can derive a travel interval
from Calendar or Wallet and extend its end by a day. That travel behavior is
evidence that the packet represents a general interval, rather than a unique
single-cycle opcode.

### User-selected expiration is not simply the next 06:00

`_currentUserDidTempDisableDEOCForDevice:` records an interval beginning at
`NSDate.now` and ending at `NSDate.tomorrowAtHour:6`.

The helper is present in [NSDate.mm](https://github.com/EthanArbuckle/iPhone18-3_26.1_23B85_Restore/blob/90aa0cfe59d9682b4265e1354c8b19ec3c7823ab/usr/libexec/audioaccessoryd/NSDate.mm):
`tomorrow` is implemented as **now plus 86,400 seconds**. `tomorrowAtHour:`
takes that date's year/month/day using `NSCalendar.currentCalendar`, sets the
requested hour, and constructs a date from those components. Ordinarily this
means 06:00 on the following local date, including when invoked before today's
06:00. The exact fixed-24-hour step matters at daylight-saving boundaries;
do not replace this evidence with a claim of a pure calendar-day addition.

## 2. State, resending and cancellation boundaries

The public [AADeviceManagerDaemon.mm](https://github.com/EthanArbuckle/iPhone18-3_26.1_23B85_Restore/blob/90aa0cfe59d9682b4265e1354c8b19ec3c7823ab/usr/libexec/audioaccessoryd/AADeviceManagerDaemon.mm)
and AAChargingManager supply this state mapping:

| Requested state | Persistent DEOC preference sent by host | User interval | Separate OBC request |
| ---: | --- | --- | --- |
| 1 | Enabled (`1`) | Remove host-stored user interval | Enable smart charging |
| 2 | Disabled (`2`) | Remove host-stored user interval | Disable smart charging |
| 3 | Enabled (`1`) | Create temporary interval | Temporarily disable smart charging |

`_sendConfigOverAAController:` maps both state `1` and state `3` to
`setEnableDynamicEndOfCharge:1`. `_accessoryDevicePerformActions:withConfig:`
then invokes the charging manager and, for state `3`, sends the temporary
interval. Thus the temporary action has its own payload while the permanent
DEOC preference remains enabled.

On connection, `_accessoryDevicePerformActionsOnConnection:` fetches charging
state and calls `_sendDEOCTempDisableIntervalIfNeeded:`. The charging manager
retains user intervals in its preferences and discards an expired interval
when checking it. First-connection DEOC enablement also sends a pending
interval after its completion callback.

The examined manager removes its **host-side** interval when a non-temporary
state is requested. Its serializer is not called with a zero-length, zero-time
or special cancellation body. There is no explicit `0x59` cancellation command
in these reviewed methods. A successful send callback reports a transport
result; it does not observe charge completion. Firmware retention and
expiration must be assessed separately, particularly before advertising
“cancel” or “exactly one charge”.

## 3. Complete event-type-12 route to `0x59`

The public [AAController.mm](https://github.com/EthanArbuckle/iPhone18-3_26.1_23B85_Restore/blob/90aa0cfe59d9682b4265e1354c8b19ec3c7823ab/usr/libexec/audioaccessoryd/AAController.mm)
queues `sendDEOCTempDisableIntervalMessage:destinationIdentifier:completionHandler:`.
Its block `sub_10000E818`, in [audioaccessoryd.mm](https://github.com/EthanArbuckle/iPhone18-3_26.1_23B85_Restore/blob/90aa0cfe59d9682b4265e1354c8b19ec3c7823ab/usr/libexec/audioaccessoryd/audioaccessoryd.mm),
sends `_sendAccessoryEventMessage` with **event type 12**. That helper builds an
XPC request with method `SnAE`, type key `acET`, payload key `acMd` and
destination key `dstD`.

In the pinned iOS 27.0.1 bluetoothd:

| Stage | Preferred VM / file anchor | Evidence |
| --- | --- | --- |
| Objective-C method | `0x10022c3f4`; metadata `0x91a7e0..0x91a7ec` | `sendAudioAccessoryEventMessage:eventType:device:error:` |
| Type switch | `0x10022c4ec`; table entry `0x1ca42c` | Type `12` selects `0x10022c6a4` |
| Payload pass-through | `0x10022c6bc..0x10022c6d8` | Original NSData bytes and length |
| Wrapper | `0x100416e48`; call `0x100416f30` | Calls serializer without inner-payload mutation |
| Serializer | `0x1002646e4` | `u16(0x59)`, `u16(length)`, original payload |

The payload writer was therefore outside bluetoothd. Its generic event sender
only transports the supplied inner body.

## 4. Independent Unix clock proof in the supplied host

The pinned iOS 27.0.1 timestamp sender at `0x100567e50` calls `_gettimeofday`
through the authenticated import stub `0x1008f8584`. The import is resolved from
the Mach-O indirect symbol table, not inferred from a convenient log string.
The resulting seconds and microseconds are logged using the explicit UNIX
Epoch Time format at `0x100add3fb` and stored as two 32-bit fields.

Those fields pass through `0x10040bcf4` and virtual slot `+0x60`. The constructor
at `0x10042969c..0x1004296b8` installs vtable `0x100ba2720`; its `+0x60` entry at
`0x100ba2780` targets `0x10042b380`. That callback calls the `0x1B` serializer at
`0x10026272c`, which emits the same two little-endian 32-bit values, a
little-endian 16-bit text length, and the text bytes.

This closes the host-side clock origin. The matching 9B47 setter/getter and
their use by the DEOC window are covered by the firmware clock evidence.

## 5. Modern custom-message transport preserves selector `0x20000`

`BTAccessoryManagerSendCustomMessage` in the supplied MobileBluetooth is
located at `0x1dff50338`. It retains the original arguments, writes the client
type to XPC `kCBMsgArgClientType`, and writes the supplied data and length to
`kCBMsgArgData`. The daemon route is:

`0x10074d680` → `0x1005c4760` → `0x1004086f4` → virtual slot `+0x10` →
`0x1001b54a0` → `0x1002624c4`.

The same constructor noted above installs this virtual table; its `+0x10`
entry at `0x100ba2730` names the custom-message callback.

For a cached peer protocol version **greater than `0x00010001`**, the final
builder serializes:

| Field | Width |
| --- | ---: |
| AACP opcode `0x0017` | 2 bytes, little endian |
| Original client type | 4 bytes, little endian |
| Payload length | 2 bytes, little endian |
| Original payload | As supplied |

Consequently the selector `0x00020000` is carried as `00 00 02 00`; it is not
converted to an ordinal or shifted to another namespace. The older peer branch
uses only a 16-bit selector and is not sufficient for this high-bit client type.
This result establishes the transport envelope. Prefix `1` versus prefix `2`
inside the OBC payload must follow the actual 9B47 handler, not just a newer
host protocol name.

## Reproduction

Run the standard-library verifier with the two supplied binary files. For the
public-source checks, obtain the five exact files named in
`public-source-manifest.json` from its pinned URLs and place them in one
directory using their original names.

```bash
python3 verify_host.py \
  --ios-bluetoothd /path/to/ios-27.0.1-24A446/bluetoothd \
  --ios-mobilebluetooth /path/to/ios-27.0.1-24A446/MobileBluetooth \
  --public-source-dir /path/to/pinned-audioaccessoryd-sources \
  --out /path/to/verification.json
```

The supplied [verification.json](verification.json) records **90 checks passed**,
including 27 bounded machine-code regions containing 1,636 bytes, 13 strings,
eight metadata words, specific call destinations and all five public Git blob
identities. [bounded-proof.txt](bounded-proof.txt) contains the reviewed
instruction excerpts. These are static integrity and linkage checks; no command
was sent to a device and no physical charging behavior was measured.
