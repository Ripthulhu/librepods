# Hearing settings, backup and measurements

[Android protocol reference](../../android/PROTOCOL.md) · [Classic ATT](../../android/PROTOCOL.md#android-att-access) · [Hearing bench](../../android/tools/hearing-audio-check/README.md)

A hearing edit can span a service-4 AACP report and two complete ATT
records. Keep the received bytes for **this pair and session**. Sending
an edit, reading it back, hearing a difference and verifying an acoustic
level are separate tests.

| Task | Records |
| --- | --- |
| [Enable Hearing Aid or Media Assist](#mode-transactions) | AACP `09/2C`, `09/33`, `0x53` and an unchanged fitted profile |
| [Adjust a fitting or Transparency](#att-records) | One 104-byte AHPS or CT record |
| [Change a legacy preset](#headphone-accommodations) | PME flags and curves, CT equalizer, unchanged AHPS |
| [Back up or restore](#backup-and-restore) | Both ATT records, received mode reports, optional settings |
| [Inspect hardware history](#saved-diagnostics) | ATT `A4120002` |
| [Check the room](#spl0-ambient-noise) | WX SPL0, optional silent window using ATT `A4120001` |
| [Check the seal](#acoustic-seal-check) | AACP `0x21` and a separate playback asset |

## Mode transactions

### AACP reports

`09/2C` contains enrollment then Hearing Aid enable. `02 00 00 00` denotes
an inactive, unenrolled device. Preserve enrollment. `09/33` controls the
shared assistance path. Keep it on while either clinical mode is enabled.
A malformed mode report invalidates the affected editing baseline.

A full PME frame contains 140 bytes. Offsets below count from the first
byte of the AACP frame.

| Offset | Value |
| --- | --- |
| 0–7 | `04 00 04 00 53 00 84 00`, body length 132 |
| 8 | Selector `02` |
| 9 | Voice enrollment. Preserve opaque `00` on receipt. |
| 10, 11 | Voice (Phone), Media. `01` enabled, `02` disabled. |
| 12, 44, 76, 108 | Voice left, Media left, Voice right, Media right. Each holds eight finite float32 LE values. |

Reject missing or non-finite curves. Changes to flags preserve every curve
bit. Clinical Media Assist switches both flags together. With known flags
an explicit shared Off indicates Media Assist Off even when legacy
destinations are enabled. That display rule alone cannot authorize an edit.
The separate short route property `04 00 04 00 53 00 02 00 01 01` or
`… 01 02` remains unused. Its getter and activation policy are unresolved.

### Confirmation

1. Capture the control socket and session before admission. Recheck both
   under the settings lock. Require complete live reports. Enabling also
   requires supported, enrolled identity, consistent current modes, inactive
   CT and a fresh fitted record. An older PME report cannot override a
   pending legacy edit.
2. Update the shared gate if needed. For Hearing Aid, preserve enrollment,
   change its enable flag and request Transparency on enable. For Media
   Assist, keep the listening mode and change only the two PME flags.
   Explicit Off recovery preserves the other mode. Neither path writes
   the fitting.
3. Require a newer report for every changed control or PME record. Unchanged
   current-session records can stand. Verify enrollment and curves. During
   a Hearing Aid transition only, both PME destinations off, the accessory
   can zero or restore the inactive curve block. Enabling also requires
   byte-identical fitting readback.
4. After one second without confirmation the coordinator can refresh its
   own AACP/ATT connection once, leaving audio connected. Require fresh
   complete `2C`, `33` and PME reports on the replacement. Do not repeat
   writes. Admission, transmission and verification share a 15 s deadline.
   Calls, recording, mic use or ownership loss prevent the refresh.
   Partial sends, timeouts and mismatches remain unconfirmed.

See [HearingModes](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/HearingModes.kt) for the packet plan,
the per-report revisions and the narrow curve exception.

## ATT records

The [fitted profile](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/att/types/HearingAid.kt)
is exactly 104 bytes. The header accepts `02 00` (read-only) or `02 02`
(fitted) followed by `60 00` or `64 00`. Eligible edits use `02 02 64 00`.
All remaining fields are float32 LE.

| Field | Left offset | Right offset | Valid values |
| --- | ---: | ---: | --- |
| Eight thresholds in dB HL | 4 | 52 | −10 to 90 for reading, 0 to 90 for editing |
| Amplification | 36 | 84 | −1.5 to 1.5 |
| Tone | 40 | 88 | −1 to 1 |
| Conversation Boost | 44 | 92 | Exactly 0 or 1 |
| Ambient Noise Reduction | 48 | 96 | 0–1 |
| Own Voice | 100 | shared | 0–1 |

A negative threshold is distinct from a missing point and from a test result
with a measurement bound. Keep the original value. In a replay of the 9B47
fitting worker, all 50 synthetic profiles with at least one negative value
retained the complete fitting body. Replacing a negative point with zero
can change interpolation in adjacent processor bands. The replay measured
internal values only.

LibrePods can display and compare signed thresholds. The import preview marks
estimated 3 and 6 kHz values, shows the current fitting as dashed lines and
computes differences separately for each ear. It has no write action.

CT also has 104 bytes. Its EQ ranges are 4–35 and 52–83. Own Voice at 100
uses 0–1, with native center 0.5. For normalized CT amplification `a` and
balance `b` in [−1, 1], compute `L = a − min(b, 0)` and `R = a + max(b, 0)`.
Clamp wire gains to [−1, 2]. Tone spans [−1, 1]. Preserve existing
per-ear gains when editing another field.

Carry the original raw baseline through the edit. Before writing, require
a match against both cache and fresh read in the same session. Preserve all
untouched bytes. For fitted readback accept the known size convention and
require the exact 100-byte body. CT must match every byte. An unchanged
original permits four additional **reads**, 75 ms apart. Any other difference
immediately retires the editing baseline. Never resubmit the write to obtain
an echo.

## Headphone Accommodations

Require fresh evidence that **both** clinical modes are off. Legacy flag
edits use the PME packet above, independent of `09/33`. A received enrollment
of `00` or `02` permits a legacy plan. Exclude `01`. The **command** uses
`02` at byte 9. The expected **report** preserves the original byte 9.
Compare the entire expected report. Two native captures matched the other
139 bytes exactly. Master Off clears both flags while the host remembers
the selected destinations per pair.

| Preset | Source and transformation |
| --- | --- |
| Balanced Tone, Vocal Range, Brightness | Slight, Moderate or Strong. All nine 128-byte stock curve blocks match iOS 27.0.1 PersonalAudio and Tahoe / Pro 3 9A348 captures. Each preset repeats the same eight values in all four arrays. |
| Audiogram | Explicit selection with a validated enrolled AHPS source. If the PTA4 difference is below 15 dB, average the ears. Otherwise use the better-PTA ear, including exactly 15 dB. PTA4 uses 500, 1000, 2000 and 4000 Hz. |

For Audiogram, copy the 8000 Hz endpoint to the legacy 10000 Hz slot.
Replace zeros in the 500–6000 Hz slots with that endpoint. Leave a zero at
250 Hz intact. Use the same vector (0–90) in all four PME curves and clamp
both CT arrays to 0–80. Preserve the other 40 CT bytes. Compare the full
source before and after the operation. AHPS stays read-only here. Unknown
curves cannot imply an Audiogram match. See
[AccommodationsAudiogram](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AccommodationsAudiogram.kt).

A named preset coordinates the PME send, CT read/write/readback and unchanged
fitting verification. Native `SENT` indicates that the local transmission
and required ATT checks passed. Only matching received PME confirms it.
Further edits can use the owned sent record on the same socket and session
with matching received and edit revisions. A fresh report, profile change,
partial failure or lost owner ends that chain. No guessed `0F` getter,
subscription replay or automatic reconnect confirms a legacy flag.

## Backup and restore

Format 1 covers AirPods Pro 3 on 9B47. Bind a snapshot to the live Bluetooth
address, pair serial and both bud serials. The current primary can change
across a reconnect. Never use a cached friendly name as proof of identity.
The app stores one plain 413-byte file per pair in its private no-backup
directory, named `hearing-original-<pair identifier>.bin`. The file contains
the following data in order.

| Bytes | Data |
| --- | --- |
| 1 + 32 | Format version and SHA-256 pair identifier |
| 104 + 104 | Fitted Hearing Aid and Custom Transparency ATT records |
| 11 + 11 | Received AACP controls `2C` and `33` |
| 140 | Received `53` PME flags, selector, enrollment and curves |
| 1 + 1 + 4 | Stem gain swipe (zero if unavailable), region presence and padded support report |
| 4 | Big-endian CRC32 of the preceding 409 bytes to detect accidental damage |

[HearingBackup](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/HearingBackup.kt)
encodes 409 bytes. [HearingBackupStore](../../android/app/src/main/kotlin/me/kavishdevar/librepods/utils/HearingBackupStore.kt)
appends the checksum and publishes the file without replacing an earlier
original. The checksum detects accidental damage.

1. For save and comparison, read both ATT values twice and require stable
   control reports. Compare the complete fitting except the known size
   convention, both PME destination flags independently, enrollment, curves
   and support. Never reuse masked curves as a legacy preset.
2. For restore, verify the file, pair and reviewed live state. If either the
   saved or current fitting contains a negative threshold, allow backup and
   comparison only. Reject the entire restore before sending any changes,
   including changes to unrelated controls. Require a fresh
   wear report with both buds out. Send each changed record at most once.
   Neither enrollment nor region eligibility is provisioned.
3. Confirm control changes from new reports and ATT changes by rereading.
   After editing stem gain swipe (`09/2F`), the switch waits for a new valid
   report. Neither a cached value nor the end of the ten-second display
   timeout confirms the setting. If any change remains unconfirmed, preserve the original
   and compare on a **new connection** before further edits. There is no
   atomic multi-record commit.

On an enrolled 9B47 pair, a stem gain change required a reconnect to verify.
A separate private `-PpixelAudiogramTrial=true` check varied all 16 thresholds
by 1 dB in one write, preserving other fields. All temporary values matched
after a full disconnect. The original matched after restoration and a second
disconnect. This tested storage on one pair. Region support was unavailable.
The trial defaults off and accepts only transitions between the saved original
and its exact generated variant.

## Saved diagnostics

On a direct connection, **Read saved diagnostics** requests `A4120002`
once. Keep both earbuds out of the case and pause audio and microphone use.
The app requires one readable declaration and an unchanged pair, ATT bearer,
control session and primary. It checks the model number against the family
in the live Information report. The
[version-8 parser](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/att/types/HearingDiagnostics.kt)
accepts exactly 71 bytes.

| Model | Where to read | What appears per ear |
| --- | --- | --- |
| Pro 2 Lightning (`2014`) and USB-C (`2024`) | Hearing Health → AirPods diagnostics | Stored component flags |
| AirPods 4 with ANC (`201B`) | Hearing Health → AirPods diagnostics | Three raw ANC values without a pass/fail interpretation |
| Pro 3 (`2027`) on 9B47 | Hearing Health → AirPods diagnostics | Local history and calibration estimate |

Pixel230 adds Pro 2 and AirPods 4 ANC support. Tests used simulated ATT
replies. Availability on physical units still needs confirmation. These
reads leave no local history and do not grant access to hearing backups.
Standard AirPods 4 have no verified result layout.

| Offset | Meaning |
| --- | --- |
| 0 | Version 8 |
| 1, 9 | Raw u64 LE measurement timestamps. Preserve without timezone adjustment. |
| 17, 21 | u32 LE result words. General status in bits 0–2, measurement in 3–5. |
| 25–32 | Model-specific bytes. The iPhone ANC loss decoder uses 27, 29, 31 for the left ear and 28, 30, 32 for the right on `201B`. |
| 33, 37 | u32 LE first-use values |
| 41, 45 and 49, 53 | Two pairs of 32-bit fields, left then right in each pair |
| 57, 61 and 65, 67 | A pair of 32-bit fields and a pair of 16-bit fields, left then right |
| 69, 70 | Left and right flags. The local flags include an eligibility check on 9B47. |

On Pro 3 9B47 the last seven bytes for each ear match the layout of the
local `hcac` record. Replaying a successful diagnostic with individual
changes to all 806 internal bytes left offsets 41–70 unchanged at the
point before storage. Preserve the fields as raw data. Their layout alone
doesn't establish units, freshness or a pressure reference.

For products `2014`, `2024` and `2027`, component interpretation requires
nonzero timestamps and completed measurement status 0 or 1. Preserve
unknown bits. An ATT `13` response to `A4120004` with value `31` establishes
submission only. Fresh self-check evidence requires independent timestamp
changes and completion for both ears. The saved read triggers no sweep.

### Compare in-case speaker checks

On Pro 3 with 9B47, open **Hearing Health → AirPods diagnostics → In-case speaker check**. Both
buds must be connected and out of your ears. Pause audio, calls, microphone
use, head tracking and heart rate.

1. Select **Start first check** and confirm the request. LibrePods reads
   the last measurement date for each physical bud on this connection.
2. Put both AirPods in the charging case. Close the lid and leave the
   case still for 60 seconds. You may hear a short diagnostic sound.
3. Take both out, let them reconnect and choose **Read new results**.
   The app checks each side independently. If one side is missing, read
   again or keep just the fresh side. A missing result gives no evidence
   about that speaker.
4. Choose **Start second check** to compare. For a useful comparison
   keep the case, ear tips, placement and surroundings the same. A score
   is unitless. Check the speaker flag independently of the score.

The request uses one acknowledged ATT write of byte `0x31` to the unique
`A4120004` declaration. It may persist on the buds after interruption.
Reopening the screen, reconnecting and reading results never repeat it.
A definite refusal or cancellation before the write allows a new explicit
request. An unknown delivery stays pending. The second comparison excludes
dates already seen before or during the first check, when available.
**Clear comparison** removes only this pair’s comparison on the phone.
It cannot cancel a queued request. No hearing profile, volume or clock
write is part of this flow.

The app saves dates, codes, flags and request state in a separate
pair-specific file excluded from backups. A new measurement needs a
changed nonzero timestamp, general status 0 or 1 and measurement status
0. Measurement status 1 can reuse an earlier result. Earbud clocks can
move backwards. The ten-minute matching window uses phone time and is
an app policy. A new result without a write acknowledgement is labeled
separately. There is no request identifier in the saved reply.

On a Pixel with Pro 3 running 9B47, one clear-outlet trial survived a
full case disconnect and reconnect. Both buds supplied changed dates,
score 0 and no speaker flag. This verifies the comparison workflow for
a clear pair. Its sensitivity to a covered speaker outlet remains untested.

### Speaker and vent checks on Pro 3

The iOS 27.0.1 (24A446) hearing diagnostic reads the two result words on
`2027`. Speaker is bit 9, rear vent bit 10 and front vent bit 11. The
history tracks consecutive faults by component and physical ear. Reading
the same dates again does not advance it. The separate
`_isANCScoreSupported` branch only passes bytes 25–32 to the ANC loss
decoder for product `201B` with record version greater than 3.

The [in-case check](telemetry.md#in-case-self-check) on 9B47 uses shaped
pseudorandom noise and three microphone paths. The `caOn` preset routes
the responses to DSP stage 56 in selector order 2, 1, 0. Each contributes
six averages of magnitude in dB. The 384-point transform at 24 kHz gives
62.5 Hz spacing. The endpoints below are bin centers.

| Inclusive bins | Hz |
| --- | --- |
| 4–5 | 250–312.5 |
| 6–12 | 375–750 |
| 13–23 | 812.5–1437.5 |
| 24–45 | 1500–2812.5 |
| 46–99 | 2875–6187.5 |
| 100–128 | 6250–8000 |

For each of the 18 inputs the stage subtracts the matching center in
vector 7 and divides by the scale in vector 6. The fourth of six models
checks the speaker. Its layer sizes are 18 → 10 → 5 → 2. The call sequence
fits two ReLU layers followed by a two-way softmax. The replay models
the vector math and final index selection because the DSP ROM is absent
from the update.

* **Number.** The DSP multiplies the second float of vector `0x83` by 100
  and truncates it. Body offset 10 of the 806-byte diagnostic becomes
  byte 25 (left) or 26 (right) of the saved reply. An output of 0.875
  yields 87. The number gives no calibrated probability, percentage of
  mesh covered or acoustic loss. Front and rear vent codes occupy 29/30
  and 31/32 respectively.
* **Decision.** Scalar `0x74` supplies the class index to body offset 18.
  Class 1 sets speaker bit 9. The likely rule selects the larger output
  before truncation. Exact ties remain unresolved. The separate `0x84`
  getter applies a strict threshold but the saved report uses `0x83`.
  Never reconstruct the bit by comparing the byte with 50.
* **Freshness.** Numeric bytes can change while the result and timestamp
  stay unchanged. Even the longer diagnostic truncates each response bin.
  In a synthetic replay two identical stored spectra yielded speaker codes
  24 and 65 from different full-precision inputs. Use valid, dated result
  words for component history. A speaker fault alone cannot identify debris
  or a particular mesh.

The [in-ear fit test](#what-the-fit-reply-measures-on-9b47) measures a
different filter. There is no established conversion between a change
in that filter and the in-case speaker score.

### Internal tone measurements on Pro 3

The best candidate for the 9B47 tone analyzer is the inward microphone.
The audio processor feeds stage 54 from graph input 1. In a firmware replay,
only the third channel of the eight-channel `src1` receive buffer reached
this input. The route from the physical microphone into that buffer still
needs confirmation.

The controller passes the header address, data address and size of the
`src1` ring to `d2Sc` (`ANCIn0`) before activating it. The stored format
is 24 kHz with eight 32-bit samples per frame. The 12,288-byte ring holds
three blocks of 128 frames each. The reader separates the channels, then
the graph wrapper takes them in order `0 2 3 1 4 6 5 7` (zero-based).
The analyzer copies six blocks, spanning two turns of the ring.

Stage 54 vector 1 holds one power and four distortion ratios. The diagnostic
combines them into one code at internal offset 4. All 256 possible codes
on each side produced identical `A4120002` replies in a firmware replay.
The advertised HostLibHID acoustic feature is disabled on the production
initialization path. The smaller meter reports have separate handlers.
The [fit reply](#what-the-fit-reply-measures-on-9b47) carries a different
filter response. None of these Pixel readings supplies calibrated in-ear SPL.

The [in-case self-check](telemetry.md#in-case-self-check) uses an internal
generator. The 9B47 Pro 3 controller supplies these settings to the DSP.
They describe the self-check only. They are unsuitable as hearing-test
playback levels, pressure references or audiogram corrections.

| Tone (Hz) | 250 | 500 | 1000 | 2000 | 3000 | 4000 | 6000 | 8000 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Generator setting (dB) | −8.5 | −16.5 | −19.2 | −16.5 | −17.2 | −18.0 | −21.7 | −19.7 |

On the ordinary analysis path, the DSP schedules the frequency change
five blocks after the request and starts reading the result at block 12.
At 24 kHz with 128 frames per block this leaves about 37 ms for a 32 ms
window. Skipping block five in a replay reached the read path without
updating the frequency. An old reading can therefore look plausible.
There is no evidence that a physical device missed that callback.

The three microphone trims control gain. In 9B47 the DSP passes base 10
and the trim divided by 20 to a ROM routine, modeled as a power function
in the replay. At or below −90 dB the gain is zero. A separate path reads
three values labeled Bot, Top and Err. The DSP copies the Err value
unchanged into stage 37 on phase 2 of 12. The controller reads the trims
from SysCfg. It tries `sycf.01` only if opening `sycf.00` fails. These
trims supply no verified conversion from digital units to pascals.

The 9B47 LEAP program in `Ldo1` splits two filtered values between an
Err monitor and an audio path. The monitor writes `0x49132A08` at
instruction row 1451. The audio path reads the Mic3 trim at row 1433
and feeds the third of eight consecutive writes to port `0x59` at row
1555. The channel index agrees with the analyzer input. The remaining
gap is the hardware connection between this port and the `src1` receiver.
The monitor branches before the trim and has separate coefficients and
unknown units. Its reading cannot substitute for tone power.

For a fresh, steady tone centered on an analyzer bin, the change in
fundamental power between two measurements is `10 log10(P2/P1)` dB.
Keep the earbud, frequency, gain, mode and processing path fixed. At all
eight test frequencies, a tenfold increase in synthetic sample amplitude
gave a 20 dB increase. The ready bit alone can be set during bypass, with
an old power value still present.

HostLibHID input 5 is also a poor candidate for a level reading. The 9B47
controller prepares a four-byte value after the report ID even though the
descriptor allocates two. One consumer maps the integers 1 and 2 to separate
states and gives everything else the same default. Another clears a counter
on 1 or 2. The stop path sets the value to 4. The actual length delivered
over WX and the meaning of those states remain unverified.

Absolute sound pressure requires a reference on that same channel. With
[Apple's real FFT scaling](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/vDSP_Programming_Guide/UsingFourierTransforms/UsingFourierTransforms.html),
the half-scale step in the analyzer gives digital RMS `sqrt(P/384)` for a
coherent sine. The DSP's forward and inverse wrappers support that model,
but their ROM implementation is missing. To convert RMS into pascals we
still need the calibrated digital units per pascal at this tap for the
frequency in question. The 136.5 dB scale in the room meter belongs to a
different signal path.

An alternative is one known reference for the same path and frequency.
For positive powers, use `L = Lref + 10 log10(P / Pref)` with a known
reference level in dB SPL. This cancels a fixed transform gain. It still
requires a fresh reference measurement under the same processing conditions.
An audiogram threshold in dB HL cannot supply that reference.

The 595-byte DSP report (`0x00010000`) contains historical distributions.
The eight u16 bins at each of `0x196`, `0x1A6` and `0x1B6` count levels
split at 30, 40, 50, 60, 70, 80 and 90. The seven bins at `0x1D4` count
differences between the stationary drum and stationary levels, split at
−30, −24, −18, −12, −6 and 0. Equality goes into the higher bin. Six
archived rows had counts with zero downlink time. The field named
`pse_errmicavg_spl` was zero in all 25 archived 9B47 rows. One alternate
producer writes a constant 1 there as a format marker. Neither reading
can calibrate the level of a particular tone.

When that marker is set, the producer packs 96 signed pairs from the
adaptive filter into fields that usually carry other metrics. It retains
odd spectral indices 1 through 191. On the 24 kHz, 384-point grid the
closest samples to 8 kHz are 7,937.5 and 8,062.5 Hz. The capture branch
accepts modes 1 and 6 and excludes hearing-test mode 9. A retained
snapshot could therefore predate the test even if received during it.

### Local estimate

The estimate uses the dates and eight consecutive component counts for each
physical ear, stored locally for this pair outside the hearing backup. A new
date on either side increments the shared count once, up to three. Each changed
ear increments its flagged counters up to three and clears the others. Repeated
reads preserve history. The phone rejects future, regressing and older-than-one-year
dates, contradictory repeats, and new status-1 readings that may reuse old flags.
This conservative acceptance rule differs from the iPhone's date inequality test.

At one or two observations the component threshold is one. At three it is three.
Bits 7, 8, 9, 11 or 14 on either side, or all four external microphone counters
(bits 12 and 13 on both sides) reaching threshold block a selection. Otherwise
bit 10 selects the alternate rear-vent curve independently for each ear. Fewer
than three observations or any streak of one or two calls for another measurement.
The app has no Apple cloud history, does not assume a pass for recently used
devices and never applies this estimate to audio or an audiogram.

Sensitivity (`82F6BC0A-1BCA-4873-AFC9-EC5890E3469A`) accepts one finite
float32 LE. The volume curve (`D5F96AFA-2F2C-41BB-A7E6-F54ABE6235B4`)
requires 17 finite float32 values. Neither establishes absolute SPL.

## SPL0 ambient noise

[SplNoise](../../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/SplNoise.kt) binds a single WX
descriptor by Apple identity, 57-byte maximum size and HID fingerprint.
Service numbers vary. Invalidate the reading on a provider or primary
change, invalid input or one second without fresh data.

| Offset | Field |
| --- | --- |
| 0, 1, 3, 5 | Report ID 1, u16 LE version 1, u16 sequence, `00 00 2C 00` |
| 9–40 | Eight positive finite float32 LE band powers |
| 41 | Auditory estimate, already logarithmic. Can be peer-supplied, zero when inactive or −128 when disabled. |
| 45, 49 | Instantaneous and stationary levels in dBA, already logarithmic |
| 53–56 | Outside the interpreted power and level fields |

9B47 groups bins 1, 2, 3–4, 5–8, 9–16, 17–32, 33–64 and 65–128.
Apply `10 × log10(power)` once to the powers only. The graph interpolates
between adjacent log values, repeats the final point and blends 5% previous
with 95% current. Only eight points are measured. They do not map directly
to the eight hearing thresholds.

### Room classification

**Room estimate.** Advance the classifier before display sampling. Keep
separate running fractions over 50 reports for instantaneous >25 and >33
and stationary >23 and >33. Either upper history can select High. Otherwise
either lower history can select Moderate. Use a strict >0.50 to enter a
higher level, >0.40 to hold a level or to fall from High to Moderate.
Require at least 30 updates in the current state before changing it.
Low and Moderate meet the estimated room criterion. The preview waits for
both the 3.5 s initialization time and 50 fresh observations. Reset on an
invalid reading, a gap of at least one second, session or provider changes,
and at the boundaries of each silent check. Repeated identical records with
the same sequence count as wire reports only.

**Estimated interference.** In the absence of an actual tone, LibrePods
uses a hypothetical 25 dB HL reference and the B788 normal-vent table.
This reference is a preview choice. For each of eight candidate frequencies
the estimate places each band's power in the least and most sensitive bin
of the 9B47 auditory filter. The model assumes nonnegative local energy and
negligible DC. Six or more of the last ten estimates below a 5 dB signal
margin flag that frequency. Elevated means even the lower noise estimate
triggers the flag. Possible means only the upper estimate does. These
flags never change room readiness. The bins, vent state, actual per-tone
timing and absolute acoustic calibration are unavailable during a silent
check. Do not infer a hearing threshold from these estimates.

### Silent check

The viewer passively consumes input until the user starts a check. Reserve
the current control session and read the complete fitting on `A4120005`.
Discover the independent `A4120001` mode characteristic by UUID and require
an initial read of 0. Write 1 without response, verify activation by reading
1, and send 2 once per second while checking the same owner and idle state.
The foreground window lasts at most 20 seconds. On exit, including
cancellation, request 0 on the original connection and verify it by reading
0. If the route is still eligible, compare the entire fitting in memory with
a second read. Neither the sensor check nor the import preview writes the
fitting.

Two silent Pixel checks received 205 and 207 valid reports with zero
rejects. Each confirmed mode 0 and unchanged fitting afterward. The
[private 8 kHz comparison](../../android/tools/hearing-audio-check/README.md#8-khz-comparisons-on-the-private-pixel-build)
found equal playback-indicator sequences (byte 6, 0 → 12 → 0) in ordinary
and hearing-test modes. The listener reported the second tone louder.
The order was fixed. This indicator cannot verify acoustic parity.
In an offline regular AAC-ELD replay at fixed gain, changing only the
onset within a 480-frame packet produced either 11 or 12 at byte 6.
The [per-channel digital check](../../android/tools/hearing-audio-check/README.md#check-both-channels)
can separate differences at the Android encoder input from local codec
error. It does not measure final acoustic output.

The iPhone's 13/16 request is upstream of the Bluetooth volume setter.
In the 24A446 A2DP profile with software volume enabled, a −10 dB device
write predicts 103/127. With remote volume changes supported and enabled
it can also suppress the write when the cached value is 101–106/127.
The active route, property and conversion during a hearing test remain
unconfirmed. Record the starting remote value and any acknowledged
changes. Never infer the actual gain from a slider or a missing command.

The test-only `IPhoneStimulusReferenceTest` compares the recovered iOS
oscillator and pulse envelope with independent numeric fixtures before
route gain and equalization. It emits no audio. The normal and occluded
rear-vent calibration curves for Pro 3 differ at every fitting frequency,
by up to 3.867 dB at 1 kHz. A stored vent flag or an SPL0 reading cannot
establish the current per-ear fit or validate the Android output path.

### Offline test result references

The [test fixtures](../../android/core/src/test/kotlin/me/kavishdevar/librepods/core/hearing/)
model three boundaries in iOS 27.0.1 (24A446). They accept synthetic data
and never create a live fitting.

* **Channel selection.** The one-input, two-output mixer writes unity for
  the selected ear and zero for the other. The empty selection fills both
  outputs. The fixture requires an explicit ear. This is the matrix supplied
  to the audio unit, before any downstream changes.
* **Interference.** For each model row, intersect the frequency neighborhood
  with the levels within 12.5 of the clamped crossing, including both edges.
  The half-width is `2.530248 − 0.07256762 × u`, where
  `u = 6 × asinh(Hz / 600)`. Interference selects the row and sets a flag
  that carries into empty rows. Four or more clean observations with both
  heard and missed responses clear it. Reset the flag for each ear.
* **Result bounds.** Project membership of the selected coordinates onto
  the eight result frequencies. Only an interpolated value of exactly 1
  sets the flag. A flagged value or the session minimum carries a lower
  bound. The session maximum carries an upper bound. An unknown selection
  stays unresolved. A lower bound above 20 dB HL in either ear takes the
  ambiguity path in this build. A measured value above 20 alone does not.

These are software routing decisions. The default modeled test range of
−10 to 85 dB HL is separate from the fitted-record limits above. Mapping
live interference to individual trials, confirming the estimator's row
alignment and measuring per-ear acoustic output remain open.

## Acoustic seal check

iOS 27.0.1 (24A446) uses the same `E+D-US_ML.wav` for standalone fit
and hearing setup. The file lasts 22.344 s (stereo PCM16 at 44.1 kHz).
Threshold testing uses separate pulsed tones.

On 9B47 the AACP setup header is `04 00 04 00 21 00`, then setup type 1,
operation and LE16 data length. Start and stop are operations 1 and 3 with
empty data. A successful full **incoming** result uses operation 3, length 178,
LE16 status 0 and two 88-byte records in **right, left** order. Short status
replies and a host stop are never measurements. Within each record, Float32 LE
confidence is at +0, coherence at +4 and the three seal values at +16, +20 and +24.
The decoder rejects invalid or nonpositive seal inputs. The ordinary
0x2027 score is 0.3333 times the sum of ten times each input's base-ten logarithm.

For the inspected iOS 27.0.1 defaults, either confidence below −3 suppresses
both Settings verdicts and yields hearing setup code 3. Otherwise Settings uses
score ≥ 0 independently per ear. Hearing setup assigns 3 below −9, 1 above +6
and 2 including both boundaries. The higher code wins for the pair. These are
score thresholds, independent of sound level. The app uses the standalone rule.
These scores cannot establish a calibrated output level or hearing thresholds.

### What the fit reply measures on 9B47

The 80 bytes at +8 in each ear record are 20 little-endian Float32 values.
The DSP reads stage 6 vector 16 at `sbd1.bin` 0x7ac10. Its handler at
0x66ccc copies the first 20 entries of the adaptive filter power response.
The three score inputs are bins 2, 3 and 4, counting from zero. At 24 kHz
with a 384-point transform they correspond to 125, 187.5 and 250 Hz.
The last reported bin is 1187.5 Hz. The 8 kHz bin lies outside this reply.

The filter estimates how a playback reference reaches a comparison mic.
Its coefficients can remain unchanged as playback level changes. The ordinary
playback bands also use reference power, which the fit reply omits. Hearing-test
mode can hold the previous bands. Neither report establishes live pressure
inside each ear.

With the private hearing bench enabled, **Show filter response**
reveals the last confident result in left and right columns. Blank cells mark
negative or nonfinite values. Only invalid score inputs or invalid confidence
and coherence affect decoding. Changing the primary bud, changing the control
session or leaving the page clears the immediate score comparison.

### Fit history and limits of passive readings

Standard builds save up to 64 successful, confident tests for each verified
9B47 pair in app-private storage excluded from Android backup. Each test
records the time, the size selected for each physical ear, both scores and
the two filter snapshots. Invalid optional powers and zeros appear as
gaps in the response plot. Only bins 1–19 appear. For each valid bin the
plot shows 10 × log10(latest power / reference power) in dB. The reference
is the first earlier good seal with the same tip size for that ear within
the retained history. The frequency labels assume the 24 kHz graph above.

Size comparisons skip unlabeled ears and count an identical response only
once per side, even across a label change. An asymmetric fit prompt requires
the same side to score below zero while the other passes on two independent
checks of the same size combination. **Both** subtracts the right filter
change from the left at each bin, using the same two tests and the earliest
good seal on both sides as the reference. This removes any equal shift
on both sides. A declining trend means the last three local test days have
successively lower median scores for the same ear and size, with a decrease
of at least 0.01 on each step. These prompts are app heuristics. Neither tip wear, ear-to-ear
playback level nor mesh blockage can be inferred from them. The separately
stored self-check flags describe the component checks the buds last saved.

The [experimental mesh comparison](../../android/app/src/main/kotlin/me/kavishdevar/librepods/utils/SealMesh.kt)
uses the fit reply alone. One simulated obstruction on a Pro 3 pair
produced a broad rise in the filter despite a good seal and muffled sound.
The comparison uses bins 12–19 (about 750–1,187.5 Hz). Its thresholds
are local choices based on this observation. They need validation on
other ears and natural obstructions.

1. Group distinct, labeled fits by both tip sizes. Require passing seals
   and positive power throughout the band on both sides.
2. Use the first two consecutive eligible fits that agree within 3 points
   on both seal scores and 3 dB in every band bin on both sides.
3. For a later fit, both scores must remain within 3 points of both
   references. Flag one ear if at least six of the same eight bins rise
   by 6 dB or more against both references, while the other ear stays
   within 3 dB in every bin.
4. Mark the first subsequent return of both bands within 3 dB of both
   references. This describes the band alone. The result cannot certify a
   clear outlet, and the change in filter power does not measure in-ear SPL.

Ordinary playback has no verified source for a fresh pair of fit vectors.
In an offline 9B47 replay, changing bins 2–6 from `1,1,4,0.25,1` to
`1,1,0.25,4,1` changed the standalone score from +2.01 to −2.01.
Both produced the same HostLibHID byte 65 with the modeled group reducer.
The meter also lacks paired confidence. The internal 193-bin read can
return success without refreshing its output when the graph is unavailable.
No live host read of that vector has been verified. LibrePods does not
start a background test or treat unsolicited replies as fit measurements.

### Android playback

Standard builds expose **Hearing Health → Ear Tip Fit Test** for Pro 3
on Android 16 or newer. It checks the live 9B47 pair, control session, physical
wear on both sides, current owner and primary bud. The test starts only on an
explicit tap. A single verified A2DP route to this pair must be rendering silence
before the setup request. Music starts only after the positive operation 2
acknowledgement. A result cannot produce a verdict until Android has advanced
past the silent lead-in. The host checks for a successful full result during
this transaction and tries to send Stop on the same connection. Cancellation,
wear changes, focus or route loss and leaving the screen end the test.
There is no transaction ID on the wire. The transport ignores unarmed results
and uses a five-second retry delay after failure on the same socket.

The standard asset is `android/app/src/main/assets/E+D-US_ML.wav`.
Both the build and the player check SHA-256
`962d8504c822fd73ea905d1e7a984ab65f17f1fd124b6bb7afe8d08efc545643`.
Only `-PpixelHearingBench=true` adds experimental sensor comparisons.
The fit test does not require the bench or the live threshold editor.

The Pixel player starts at the beginning, limits playback to six seconds,
scales samples to one eighth, ramps the edges and does not loop. Check the
track and media-volume routes. While rendering silence, set the media index
to half maximum rounded down (12/25 on the test Pixel) and verify readback.
Mute blocks the check. Restore the original index only after stopping and
only while the same route and test level remain. A manual volume change
stops the test and keeps the new setting. Playback does not enter hearing-test
mode or write a profile. Its acoustic level relative to iOS is unverified.

## What the checks established

| Host and setup | Observation | Boundary |
| --- | --- | --- |
| Pixel 7 Pro, SDK 37 | AACP and ATT opened in Basic mode. Initial stock AHPS returned `0x0E`. Apple DID, restored stock and a later Apple DID session read both 104-byte records. | A subsequent stock session failed. History and readiness varied. The captures do not establish a vendor-only rule. |
| Note8, Android 13, Pro 3 / 9A348 | Six flag edits exercised all four Phone/Media combinations. Commands had `02` at byte 9 and reports `00`. Fourteen separate fitting writes returned the same 100-byte body with the normalized size. | The listener heard Hearing Aid changes. A separate preset comparison on AAC-LC produced no reported change despite matching CT writes. |
| Windows, Pro 3 / 9A348 | With Transparency enabled, changing only the 64 CT EQ bytes produced an audible difference. A later listener also distinguished Audiogram and Brightness / Strong in continuous AAC-ELD. | The earlier PME On/Off comparison was inconclusive. The processing location remains unresolved. |
| Pixel 7 Pro, AAC-ELD | [Two comparisons](../../android/PROTOCOL.md#pixel-7-pro-aac-eld-accommodations-check-2026-10-25) yielded no reported difference. | Matching the codec cannot establish Apple host processing. |
| Pixel 10 Pro XL | The accessory zeroed unused PME curves during a Hearing Aid transition with both destinations off. A later test confirmed On and Off, six identical fitting reads and no ATT writes. | Only that inactive transition justifies the narrow confirmation exception. |

Apple's `aufx/hear` host audio unit and accessory PME are distinct paths.
The apparent effect of one setting on one host cannot identify where
another host processes music. See the [Note8 and Windows captures](https://github.com/Ripthulhu/ntpods/blob/main/docs/NOTE8-ATT-WRITES-2026-10-24.md)
and [preset comparison](https://github.com/Ripthulhu/ntpods/blob/main/docs/MACOS-ACCOMMODATIONS-CAPTURE-2026-10-24.md).
