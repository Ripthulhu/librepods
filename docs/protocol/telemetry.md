# Pro 3 receiver reports and playback comparisons

[Android protocol reference](../../android/PROTOCOL.md) · [Case and UARP](case.md) · [Firmware evidence](../airpods-pro3-9b47/audio-transport.md)

MTIC assets arrive over UARP (`0x4F`). A receiver summary describes a
session and can arrive after Android stops playing. The app can compare
clean and faulty sessions. The summary alone cannot locate a single
glitch, establish its cause or measure acoustic latency.

## Collect comparable runs

1. Follow the [Live signals setup](../../android/README.md#live-signals).
   In **Playback**, enable **Keep diagnostic records** before starting music.
   Opening the view or changing the toggle does not request an asset.
2. In **Live signals → Playback**, mark a hitch, distortion or silence
   as it happens. For an uneventful run explicitly mark it clean before
   pausing. A later fault overrides a clean mark.
3. Wait for Android's Bluetooth playing-to-stopped transition before
   starting another run. A player pause can leave A2DP active.
4. Compare one marked fault and one explicitly clean run. Each needs
   one matching report. Keep control and UARP sessions, route, primary,
   model, side and role unchanged. Compare counts over the displayed
   durations. Noise control, Personalized Volume and conversation records
   are independent summaries.

### Association rules

For a single recognized stream 2, codec 3 audio row on the root, LibrePods
looks for a nearby Android A2DP playing-to-stopped interval. It requires a
witnessed start, a stable control session and primary, a complete asset and an
offer within 1 second after the observed stop. As a secondary check the raw
duration interpreted as seconds must agree within 1.5 seconds. These windows
are app heuristics. Android broadcast receipt, an accepted AVDTP Suspend and
the receiver's actual playback time are different observations. Cached or
unmatched reports remain visible without controlling playback or recovery.

The optional version 2 `marks` array retains up to 64 taps, including
unmatched taps. Each has a local `listeningId`, wall time, elapsed realtime
and an offset from the observed start. A matching `nearbyPlayback` entry
carries that ID. A clock disagreement over 250 ms invalidates timing.
The Android sender view reuses existing status receipts on a verified active
stream. It looks back up to three seconds for a host submission gap of at
least 15 ms and changes in expired 10 ms source slots. An observation older
than 500 ms cannot supply evidence for a new tap. Missing evidence is
unknown. Human reaction time can span several seconds. Neither host
submission gaps nor receiver counts establish radio delivery, acoustic
latency or the cause of an audible fault.

### Example from a direct Pixel 10 Pro XL connection

On 13 December 2026 a direct Pixel 10 Pro XL connection to Pro 3 on 9B47
produced two such reports during clean stereo AAC-ELD playback at 48 kHz.
Game Mode was reported by the listener. Both reports used stream 2 and
codec 3. All five timing correction bins were zero in both reports.

| Game Mode | Start to Suspend | Android playing interval | Offer after stop | Raw duration | Silent packets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Off | 76.086 s | 76.079 s | 256 ms | 77 | 603 |
| On | 46.460 s | 46.451 s | 248 ms | 47 | 609 |

These are delayed summaries of two playback sessions. Report arrival
does not measure acoustic latency. A clean run cannot establish which
counters would identify a glitch. The MTIC asset arrives over UARP,
independently of the WX catalog reader.

## Receiver record formats

The [decoder](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticReceiverReport.kt)
requires an MTIC descriptor, exact model/event metadata, version 9.1.47.0,
matching embedded build and event, and the reviewed record size. For A3064
records, the connected A3063 or A3064 must report 9B47 and both side and
role must be known. An A3122 case can defer its active version reply while
sending telemetry. Both case version stamps must agree with 9B47 and any
conflicting version already reported by the case disqualifies the record.
Only show charge levels in 0–100% pairs with a valid component flag for buds.

| Model | Native event | Bytes | Report |
| --- | --- | ---: | --- |
| A3122 | `0x00000001` | 68 | [Case pairing attempts](#find-my-diagnostic-rows) |
| A3122 | `0x00010001` | 88 | [Find My daily activity](#find-my-diagnostic-rows) |
| A3122 | `0x000f0001` | 61 | Charging session |
| A3064 | `0x00010000` | 595 | DSP and noise control |
| A3064 | `0x000a0000` | 887 | [In-case self-check](#in-case-self-check) |
| A3064 | `0x00100000` | 114 | Personalized Volume |
| A3064 | `0x00110001` | 451 | Receiver timing |
| A3064 | `0x00140000` | 141 | Charge management |
| A3064 | `0x00160000` | 90 | [Find My pairing flags](#find-my-diagnostic-rows) |
| A3064 | `0x00170000` | 111 | Connection events |
| A3064 | `0x00180000` | 107 | Conversation session |
| A3064 | `0x00190000` | 155 | Daily conversation summary |
| A3064 | `0x001a0000` | 163 | [Lid opening with Find My flags](#find-my-diagnostic-rows) |
| A3064 | `0x00220000` | 132 | Stem press, schema only for this build |
| A3064 | `0x00230000` | 141 | Swipe |

For receiver timing, the five little-endian words at each of `0x55`, `0x5f`, `0x69` and `0x73`
remain in the export. [Other collector modes](../airpods-pro3-9b47/audio-transport.md#the-same-positions-carry-alternate-values-in-modes-4-and-5)
can reuse the first positions. Version 2 removes the unconditional PLC and
GAP labels. See the [timing replay](../airpods-pro3-9b47/audio-transport.md#receiver-timing-replay)
for the restricted interpretation of `0x73`.

### In-case self-check

With diagnostic capture enabled, look under **Sound → In-case self-check**
for a saved earbud report. Opening this view sends no request. A missing
report is inconclusive. The event describes the earbud's own check in
the case and can arrive separately from music or a hearing test.
To request a new check on a 9B47 Pro 3 and compare the two speakers, use
[Hearing Health → AirPods diagnostics → In-case speaker check](hearing.md#compare-in-case-speaker-checks).
That workflow reads the shorter Bluetooth result and does not require
telemetry capture.

The 9B47 A3064 TMAP calls this event
`AccessoryInCaseCalibrationV3Metric`. Its 81-byte header precedes
806 bytes from the self-check. All offsets below start at the full
887-byte row. The schema gives field widths. The interpretation of the
two arrays comes from the Pro 3 DSP and controller.

| Offset | Format | Display |
| --- | --- | --- |
| `0x55` | u8 | Mixed tone code. Different input powers and distortion can produce the same code. |
| `0x8c` | u8 | Raw self-check state. No pass or fail label. |
| `0x2df` | 8 × u16 LE | Frequency ratio × 1000 in [generator order](hearing.md#internal-tone-measurements-on-pro-3) |
| `0x2ef` | 8 × u16 LE | Raw distortion in the same order |

For Pro 3 on 9B47 the [speaker classifier](hearing.md#speaker-and-vent-checks-on-pro-3)
also writes its numeric code at `0x5b` and its separate decision at `0x63`.
Starting at `0x9c`, three 193-byte blocks follow microphone selector order
0, 1, 2. Each contains 192 truncated magnitude values and the first phase
entry. The classifier uses higher precision before this conversion. The
app does not infer a blockage from these blocks.

In offline replay the controller queued all 806 bytes unchanged. In a
separate DSP replay, a 1 kHz sine and a quieter 1 kHz sine with a weak
500 Hz component produced identical 806-byte bodies, even though their
fundamental powers differed by a factor of 16. The tone code cannot tell
us which one was louder. An incomplete check can also leave older values.

Other in-ear models share the layout, but the app still requires a
recognized Pro 3 source and build. Delivery of this particular event to a
Pixel remains unverified.

## Capture and export

Capture defaults off. Copies stay in memory until a manual JSON export.
Unknown schemas may be retained and exported records can include identifiers.
A capture token and socket/session checks exclude retired writers. Clearing or
turning off capture discards all histories. Battery extraction from the normal
MTIC transfer runs independently.

| Diagnostic-copy limit | Bound |
| --- | ---: |
| Metadata section | 4 KiB |
| Payload | 64 KiB |
| Retained asset | 128 KiB / 64 rows |
| Archive | 1 MiB / 16 assets |
| JSON export | 4 MiB |
| Decoded summaries | 64 |
| Listening marks | 64 |

Version 2 keeps the original assets and adds `reports` with connection, route,
offer time and record index. A decoded summary can outlive its asset. Retiring
the connection marks old entries historical. Omission fields record skipped
sections or rows without changing transfer validation. Exported completion
indicates local validation before the accessory acknowledges completion.
Wall timestamps come from the host.

See [archive limits](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticDiagnostics.kt) and
[playback association](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticPlayback.kt).

## Find My diagnostic rows

See [Find My setup for AirPods](find-my.md) for how the iPhone verifies
the owner group and each part, and what these reports can tell us.

In **Live signals → Playback**, turn on **Keep diagnostic records** and
open **View reports and export → Find My**. The [parser](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticReceiverReport.kt)
reads these historical 9B47 records if they arrive. The time shown is when
Android received the offer. Offsets count from the start of the row payload.
Multi-byte fields are little-endian.

| Model | Event | Bytes | Fields |
| --- | --- | ---: | --- |
| A3064 | `0x00160000` | 90 | Left, right and case pairing codes at `0x51–53`. Two u16 sync fields at `0x54` and `0x56`. Source role and UTP status at `0x58–59`. |
| A3064 | `0x001A0000` | 163 | Lid-open record with case, other bud and reporting bud codes at `0x9C–9E`. |
| A3122 | `0x00000001` | 68 | Case platform daily report. Successful and failed pairing counts are u16 at `0x35` and `0x37`. Saved unpair reason at `0x41` and `not_24` at `0x43` are individual bytes. |
| A3122 | `0x00010001` | 88 | Nine u32 durations at `0x29–4C`, including Bluetooth finding and ranging at `0x45` and `0x49`. Five u16 counts at `0x4D–56` for finding, ranging, Bluetooth sound, ranging sound and owner sound. Final `not24` byte kept raw. |

In both earbud rows, byte `0x35` identifies the reporting side. Side 1
is right and side 2 is left. The pairing row always lists left then
right. The lid row lists the other bud before the reporting bud. Keep
those relative labels if the reporting side is unknown. The other bud
and case slots can hold older readings.

| Pairing row | Meaning on Pro 3 running 9B47 |
| --- | --- |
| `0x54`, `0x56` | Received an update from the other bud or case respectively. Even a repeat sets the corresponding field to 1. Successful report submission clears both fields to 0 and retains cached values. A failed submission leaves the flags set if previously set. |
| `0x58` | 0 means the local paired flag was clear. 1 means a local source check matched. 2 means no match was confirmed, including when the lookup failed. |
| `0x59` | Independent UTP connection flag. It can be 1 even when the local paired flag is clear. |

These are historical observations. Receipt does not establish agreement,
and source code 2 alone cannot identify a different owner.

The case records its own pairing outcomes. On success it can copy the
previous unpair reason into its daily report before clearing the active
reason. An interrupted Bluetooth connection need not increment the failure
counter. Event ID 1 also occurs on the earbud as a different, 665-byte
usage report. Require the exact case model, event, version and row size.
Earbud pairing reports can combine several changes into a single row,
so missing rows cannot establish the order of enrollment.

| Component | State recorded at the time |
| --- | --- |
| Earbud | `0x01` paired, `0x02` unpaired with reason unavailable, `0x12` unpaired on the factory reset path, `0x22` unpaired with reason 2. Several paths can set reason 2. |
| Case | Low nibble 1 paired and enabled, 9 paired and disabled, 2 unpaired. The upper nibble holds a separate saved reason. For example, `0x22` records an unpair command and `0x32` a factory reset. |

In 9B47, case code `0x42` records a missing pairing record. Code `0x52`
records a newer pairing session on a bud than on the case. Neither
identifies an owner or proves the parts came from different sets.
The low nibble takes precedence. For example, `0x51` means paired and
`0x59` means paired with Find My disabled. Earbuds use their own codes.

These are Find My flags. Bluetooth audio can still be paired. Unknown
codes stay visible in hex. Six pairing reports, five lid reports and one
case activity report from archived Mac transfers matched the compiled Android
parser after removing identifying fields. All eleven bud rows had
`22 22 22` in hex. A separate case platform report matched with both
counters at zero. Nonzero counts were tested with synthetic inputs.
This says nothing about current account ownership.

Even three paired flags can coexist with incomplete setup. The Mac
checks for an owner's group separately and can retry when the group
is absent. A completion message can also follow a failed earbud step.
The iPhone distinguishes the overall network result from each part's
status. For example, a case value of `0x21` indicates paired at the time
of the report, with a saved reason in the high nibble.

On the inspected Mac build (25G241), one group completion check with
Find My enabled tests the members present in the map. Even an empty map
passes that particular check. A separate multipart check considers
missing components and expired status. A single completion flag cannot
establish that every expected component was enrolled.

The case records nearby Bluetooth finding, ranging and sound activity
separately. A sound count does not establish a successful range. The
daily report supplies neither a distance nor a bearing. The 9B47 case
firmware checks Find My pairing and connection encryption before handling
precision requests. Android ranging interoperability remains unverified.
Device identifiers are excluded from these summaries. Raw asset exports
can still include them.

### What Bluetooth discovery can establish

The eight inspected 9B47 headphone packages declare five characteristics
under service `0xFD44`. On Pro 3 the startup registration path gives each
one [properties](https://developer.android.com/reference/android/bluetooth/BluetoothGattCharacteristic)
`0x28` (write and indicate). None has the ordinary read bit. Discovery
alone gives no pairing result. A reply to a request would need separate
validation. These declarations describe the headphones, and say nothing
about which services the case exposes on a live connection.

### Case ranging on Android

The Pro 3 case's 9B47 controller accepts channels 5 and 9 with preamble
indexes 9 through 12. Its first and later preambles can match, so the
single index in [Android's complex channel](https://developer.android.com/reference/android/ranging/uwb/UwbComplexChannel)
can describe that subset. Check [runtime capabilities](https://developer.android.com/reference/android/ranging/uwb/UwbRangingCapabilities)
before assuming a phone supports a particular combination.

The ordinary case path checks for a target at least four Bluetooth
connection events ahead. Zero still arms that check. Its scheduler
then backs up by enough whole events to cover 90 ms. At a 7.5 ms interval
it subtracts 12 events, so passing the first check alone can leave a
callback in the past. This lead time says nothing about ranging latency.

In an offline replay the case prepared a 23-byte opening frame with
a sequence number, a short source address and no information elements.
The [public Android 13 FiRa receiver](<https://android.googlesource.com/kernel/google-modules/uwb/+/d030aa0d4a7f0f3b31b0d2801ada36a69d438ae5/mac/fira_frame.c#362>)
requires the opposite choices on all three fields. This header would
fail its check if transmitted unchanged. The final radio frame and
the current Pixel receiver still need independent verification.
Earlier ranging counts cannot establish a working session.

### Matching components

The 9B47 case controllers packaged with AirPods 4 ANC, AirPods 5 Wireless,
both Pro 2 variants and Pro 3 address left and right in slots 0 and 1.
Routing uses 2 and 1 respectively. For Pro 3 on 9B47, the separate
[Find My group listing](find-my.md#how-the-iphone-identifies-each-part)
explicitly assigns 0 to left, 1 to right and 2 to the case. Match a member
by its serial when comparing reports. The shared telemetry format alone
cannot establish the Find My layout for other models. The Android decoder
currently accepts the verified Pro 3 combination above.

[Apple documents partial setup](https://support.apple.com/en-us/104960)
where only one earbud pairs. A missing part must stay unknown. Never
assign it another part's observation time, infer its identity from the
display name or treat Bluetooth audio connectivity as proof of enrollment.
