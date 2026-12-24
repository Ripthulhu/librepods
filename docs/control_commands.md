# Control Commands

AACP service `0x04` uses opcode `0x0009` for control commands. The canonical
11-byte message contains the four-byte service header, the two-byte
little-endian opcode, one command identifier and four value bytes.

```
04 00 04 00 09 00 [identifier] [data1] [data2] [data3] [data4]
```

Unused value bytes are zero-padded. Some reports use more than the first
two bytes, including previous right/left actions in Press and Hold reports.
See the [Android encoder and decoder](../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/types/ControlCommand.kt)
and [command-specific validation](../android/PROTOCOL.md#boolean-control-values).

The pinned Pro 3 / 9B47 parser also accepts a short form with one value byte
(eight bytes including the service header). Its opcode-9 body must be exactly
four or seven bytes; it does **not** accept an intermediate two-value-byte
form. Keep the four-byte value field in normal host encoders even when a
particular handler consumes only a byte or halfword. See the
[ingress and ReceiveBuffer proof](airpods-pro3-9b47/evidence/protocol-audit-20261211/receive-buffer/FINDINGS.md).

## Identifiers and details 

| Command identifier | Description                                    |
| ------------------ | ---------------------------------------------- |
| 0x01               | Mic Mode                                       |
| 0x05               | Button Send Mode                               |
| 0x06               | Owns connection                                |
| 0x0A               | Ear Detection                                  |
| 0x0B               | Receiver jitter-buffer target                  |
| 0x12               | VoiceTrigger for Siri                          |
| 0x14               | SingleClickMode                                |
| 0x15               | DoubleClickMode                                |
| 0x16               | ClickHoldMode                                  |
| 0x17               | DoubleClickInterval                            |
| 0x18               | ClickHoldInterval                              |
| 0x1A               | ListeningModeConfigs                           |
| 0x1B               | OneBudANCMode                                  |
| 0x1C               | CrownRotationDirection                         |
| 0x0D               | ListeningMode                                  |
| 0x1E               | AutoAnswerMode                                 |
| 0x1F               | Chime Volume                                   |
| 0x20               | Connect Automatically                          |
| 0x23               | VolumeSwipeInterval                            |
| 0x24               | Call Management Config                         |
| 0x25               | VolumeSwipeMode                                |
| 0x26               | Adaptive Volume Config                         |
| 0x27               | Software Mute config                           |
| 0x28               | Conversation Detect config                     |
| 0x29               | SSL                                            |
| 0x2C               | Hearing Aid Enrolled and Hearing Aid Enabled   |
| 0x2E               | AutoANC Strength                               |
| 0x2F               | HPS Gain Swipe                                 |
| 0x30               | HRM enable/disable state                       |
| 0x31               | In Case Tone config                            |
| 0x32               | Siri Multitone config                          |
| 0x33               | Hearing Assist config                          |
| 0x34               | Allow Off Option for Listening Mode config     |
| 0x35               | Sleep Detection config                         |
| 0x36               | Allow Auto Connect                             |
| 0x37               | PPE Toggle config                              |
| 0x38               | Personal Protective Equipment Cap Level config |
| 0x39               | Raw Gestures config                            |
| 0x3A               | Temporary Pairing Config                       |
| 0x3B               | Dynamic End of Charge config                   |
| 0x3C               | System Siri message config                     |
| 0x3D               | Hearing Aid Generic config                     |
| 0x3E               | Uplink EQ Bud config                           |
| 0x3F               | Uplink EQ Source config                        |
| 0x40               | In Case Tone Volume                            |
| 0x41               | Disable Button Input config                    |
| 0x42               | Extended Hold and Release                      |

## Model and firmware scope

This index combines host/app catalog names and separately verified device
behavior. A name in the catalog is not a declaration that every AirPods model
or firmware implements a setter for it.

In Pro 3 / **9B47**, the local RKOF control callback at `0x9640c` returns
without an identifier-specific setter for these catalog entries:

| IDs | Host/app names | Local callback path |
| --- | --- | --- |
| `0x1e`, `0x27` | Auto Answer; Software Mute | Direct return |
| `0x38`, `0x3f` | PPE Cap Level; Uplink EQ Source | Direct return |
| `0x40`, `0x41` | In Case Tone Volume; Disable Button Input | Direct return |
| `0x42` | Extended Hold and Release | Common context gate, then return |

This is a statement about one traced receiver callback, not every upstream
forwarder, processor or other firmware. In particular, `0x41`'s name does not
establish another working stem-suppression control. The verified gesture
delegation paths remain `0x05` and `0x39`. See the
[table and return-path evidence](airpods-pro3-9b47/evidence/protocol-audit-20261211/control-dispatch/FINDINGS.md).

## Command Details

### 0x01 - Mic Mode
Format: Single value (1 byte)
Values: `0x00` = Automatic, `0x01` = Right, `0x02` = Left.

### 0x05 - Button Send Mode

The tested command uses `01 00 00 00` to enable forwarding and `00 00 00 00`
to clear the request. In the pinned Pro 3 / 9B47 firmware, the complete control
word is stored and then normalized as **zero = false, nonzero = true**. Value
`2` therefore remains enabled; do not use another control's `1/2` Boolean
convention for this identifier.

RKOF `0x967e8` / `0x967fa` store the value, `0x9464e`–`0x94654` normalize it,
and `0x16bb44` checks it in the swipe-family forwarding path. See the pinned
[image identities and host-path evidence](airpods-pro3-9b47/host-features.md#classified-gestures-and-physical-telemetry-are-separate).
Controlled captures cleared `0x39`, then enabled `0x05`, and received classified
`0x0019` actions, including swipes. This is separate from raw numeric stem
telemetry; see [stem input](airpods-pro3-9b47/stem-input.md).

The newer [consumer proof](airpods-pro3-9b47/evidence/implementation-opportunities/gestures/FINDINGS.md)
shows that Button Send can bypass native action dispatch; it is not a passive
event tap. Its separate swipe-family consumer does not consult the `0x39`
mask. Context gates and alternate branches remain relevant.

### 0x06 - Owns connection
Format: Single value (1 byte)
Values: `0x01` = own, `0x00` = doesn't own.

### 0x0A - Ear Detection
Format: Single value (1 byte)
Values: `0x02` = enabled, `0x01` = disabled.

### 0x0B - Receiver jitter-buffer target

In the Pro 3 / 9B47 handler, the requested target is an unsigned **16-bit
little-endian millisecond value** in the first two value bytes. Keep the
remaining two bytes zero: 15 ms is `0f 00 00 00`, 150 ms is `96 00 00 00`,
and 1000 ms is `e8 03 00 00`.

The **peer-storage and controller-monitor branch** permits **15–1000 ms,
inclusive**. Values outside that interval skip that branch and are not clamped.
That is not a whole-handler rejection: both paths reach a common tail which,
when peer flag bit 1 is set, can invoke a separate active-target callback.
That callback rejects values below 15 but has no corresponding 1000 upper bound.
Controlled original-instruction cases for 1001 and 65535 reach the selected
active LRS target store while skipping peer storage and controller FC35.

Active propagation additionally needs the peer/configuration lookup, a matching
active stream, applicable sync/clock states and explicit delivery of queued work.
It updates a target; it does not establish a timing-controller reset, measured
latency or stable playback. Zero does not restore a default in either inspected
route. The app's chosen range remains 15–60 ms; the upper-bound asymmetry is a
firmware finding, not a recommended extended operating range.

See the [target and restoration contract](../android/GAME-MODE.md) and the
[bounded receiver proof](airpods-pro3-9b47/evidence/protocol-audit-20261211/receive-buffer/FINDINGS.md).

One later branch is now traced through RKOF internal operation `0x35` to ACIB
controller command **FC35**. It configures a packet-gap threshold/selector and
clears that controller monitor's timing words and shared history, including
when the same controller value is sent again. This is separate from the
source-clock PI state and does not establish a buffer allocation, reset,
host-visible acknowledgment or stable playback. See the
[controller-consumer follow-up](airpods-pro3-9b47/audio-ingress-and-recovery.md#4-receivebuffer-has-a-separate-controller-gap-monitor-consumer).

The [active-target follow-up](airpods-pro3-9b47/audio-start-and-targets.md#1-receivebuffer-has-a-separate-active-target-route)
closes the normalized control handler's route to the LRS target store, including
the different range checks, configuration-cache effects and stream gates. It
keeps property observers, subsequent PI calculations and live audio outside its
replay boundary.

### 0x12 - VoiceTrigger for Siri
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled.

### 0x14 - SingleClickMode
Format: Single value (1 byte)

### 0x15 - DoubleClickMode
Format: Single value (1 byte)

### 0x16 - ClickHoldMode
Format: Two values (2 bytes; First byte = right bud, Second byte = left bud).  
Values: `0x01` = Siri/Assistant, `0x05` = Noise control.

Tahoe `25G241` `bluetoothd` packs left into bits 8–15 and right into bits 0–7
without translating the values before sending control `0x16`. Its action-name
table identifies `1` as Siri and `5` as NoiseManagement. The sender is at
`0x10008EDC9`–`0x10008EE7C`, with the table at `0x100AA90F0` (x86_64 preferred
addresses; binary SHA-256 `93f3afbf2bb7d84855ae1f2b24c9a222250f33c2808a7b80094bae15c0f62f65`).
Incoming reports can include previous right/left actions in the upper two bytes;
preserve those raw bytes but send only the current pair in commands.

### 0x17 - DoubleClickInterval
Format: Single value (1 byte)
Values: 0x00 = Default, `0x01` = Slower, `0x02` = Slowest.  

### 0x18 - ClickHoldInterval
Format: Single value (1 byte)
Values: 0x00 = Default, `0x01` = Slower, `0x02` = Slowest.  

### 0x1A - ListeningModeConfigs
Format: Single value (1 byte)
Values: Bitmask, Off mode = `0x01`, ANC=`0x02`, Transparency = 0x04, Adaptive = `0x08`.  

### 0x1B - OneBudANCMode
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

### 0x1C - CrownRotationDirection
Format: Single value (1 byte)
Values: `0x01` = reversed, `0x02` = default.  

### 0x0D - ListeningMode
Format: Single value (1 byte)
Values: 1 = Off, 2 = noise cancellation, 3 = transparency, 4 = adaptive.  

### 0x1E - AutoAnswerMode
Format: Single value (1 byte)

### 0x1F - Chime Volume
Format: Single value (1 byte)
Values: 0 to 100.  

### 0x20 - Connect Automatically
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled.

### 0x23 - VolumeSwipeInterval
Format: Single value (1 byte)
Values: 0x00 = Default, `0x01` = Longer, `0x02` = Longest.  

### 0x24 - Call Management Config
Format: Versioned packed little-endian value, up to four bytes; low nibble is the version.
Reviewed legacy values: `00 03` = double press to end the call; `00 02` = single press to end.
Version 1 has separate end-call and mute status/configuration fields. The legacy
values do not establish mute/unmute behavior. LibrePods writes only after fresh
supported legacy readback and preserves unsupported values. See
[the current protocol reference](../android/PROTOCOL.md#native-call-controls) for evidence and limits.

In the 2026-10-23 stock Phone test on Pixel89/Android 17 (SDK 37), Pro 3 A3063
firmware 9A348 reported `00 03` and ended calls, but stem presses did not mute
speech according to the other party or toggle Phone's mute state after manual
phone muting. This verifies mute failure only for that tested configuration;
the legacy value does not identify its cause.

### 0x25 - VolumeSwipeMode
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

### 0x26 - Adaptive Volume Config
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

### 0x27 - Software Mute config
Format: Control-value bytes; complete semantics remain unverified.
Cached iOS code stores incoming reports and posts a host mute-state notification.
The notification and generic Enabled/Disabled formatting do not by themselves
establish whether a payload means muted, unmuted or feature enabled. No live
Android call-mute handler is implemented from this evidence.

A bounded 120-second selected application-log window during the Phone tests
contained a Call Management report and no Software Mute report. It was not a
complete Bluetooth/HFP capture, so it does not establish absence on the wire.

### 0x28 - Conversation Detect config
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

### 0x29 - SSL
Format: Single value (1 byte)

### 0x2C - Hearing Aid Enrolled and Hearing Aid Enabled
Format: Two values (2 bytes; First byte - enrolled, Second byte = enabled)
Values: `0x01` = enabled, `0x02` = disabled

### 0x2E - AutoANC Strength
Format: Single value (1 byte)
Values: 0 to 100.  

### 0x2F - HPS Gain Swipe (swipe to adjust amplification)
Format: Single value (1 byte)

### 0x30 - HRM enable/disable state
Format: Single value (1 byte)

### 0x31 - In Case Tone config
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

The earbud stored this preference in replay. The charging chime still
played on Pro 3 after an Off request. See the separate
[case mute control](protocol/case.md#direct-charging-chime-control).

### 0x32 - Siri Multitone config
Format: Single value (1 byte)

### 0x33 - Hearing Assist config
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

### 0x34 - Allow Off Option for Listening Mode config
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

### 0x35 - Sleep Detection config
Format: Single value (1 byte)
Values: `0x01` = enabled, `0x02` = disabled

### 0x36 - Allow Auto Connect
Format: Single value (1 byte)
Values: `0x01` = allow, `0x02` = disallow

### 0x37 - PPE Toggle config
Format: Single value (1 byte)

### 0x38 - Personal Protective Equipment Cap Level config
Format: Single value (1 byte)

### 0x39 - Raw Gestures config

This control requests delegated/classified gesture handling. In pinned Pro 3 /
9B47 RKOF, the setter maps six low-byte bits; higher bits do not contribute to
that branch's stored mask. The `Raw Gestures` name does not mean analog force
or capacitive-touch samples.

| Wire bit | Action | AACP `0x19` callback |
| --- | --- | --- |
| `0x01` | Single press | `0x05` |
| `0x02` | Double press | `0x06` |
| `0x04` | Triple press | `0x07` |
| `0x08` | Hold | `0x08` |
| `0x10` | Swipe up | `0x03` |
| `0x20` | Swipe down | `0x04` |

The mask is per host peer, without a bud selector. In the traced general
consumer, selected gestures are forwarded and bypass native media/call action
dispatch. Single-press delegation also drops unselected double/triple presses
on that branch: `0x01` does not preserve their native fallback. Use a composed
host policy for both buds. The separate swipe-family handler consults Button
Send, so the two swipe mask mappings alone do not prove replacement of every
volume operation. See the [complete branch and ownership contract](airpods-pro3-9b47/evidence/implementation-opportunities/gestures/FINDINGS.md)
and [app integration opportunities](airpods-pro3-9b47/implementation-opportunities.md#3-a-general-owner-for-custom-stem-actions).

The pinned Tahoe x86_64/arm64, iOS and visionOS `rawGesturesConfiguration` API
paths skip this setting when the incoming API value is zero. For a nonzero
value, they clear bit `0x8000` and send the resulting value through control
`0x39`. An API value of exactly `0x8000` can therefore request wire value zero.
That bit is host-API handling, not an extra wire-mask bit; no public sentinel
enum name is established. This does not prohibit explicit wire-zero cleanup
through another caller.

See [native host anchors](airpods-pro3-9b47/host-features.md#apples-rawgesturesconfiguration-control-0x39)
and the separately configured [physical stem reports](airpods-pro3-9b47/stem-input.md).

### 0x3A - Temporary Pairing Config
Format: Single value (1 byte)
Values: `0x01` = Temporary, `0x02` = Permanent

### 0x3B - Dynamic End of Charge config
Format: Single value (1 byte)

Values: `0x01` = Enabled, `0x02` = Disabled.

This preference is separate from message opcode `0x59`. The
[temporary full-charge research](airpods-pro3-9b47/charging-override.md) resolves
the Unix-seconds window and the separate OBC prediction-clear operation. Actual
9B47 instruction replays preserve this enabled preference while requesting a
100% target; physical Android charging validation remains open. Repeating
`0x01` does not cancel a stored temporary window.

### 0x3C - System Siri message config
Format: Single value (1 byte)

### 0x3D - Hearing Aid Generic config
Format: Single value (1 byte)

### 0x3E - Uplink EQ Bud config
Format: Single value (1 byte)

### 0x3F - Uplink EQ Source config
Format: Single value (1 byte)

### 0x40 - In Case Tone Volume

The host catalog allows a single byte from 0 to 100. The 9B47 playback
path consumes stored levels from 15 to 100. Replaying the host command
did not write that setting. See [charging-case preferences](protocol/case.md#charging-case-preferences)
for the receiver behavior and the separate on/off command.

### 0x41 - Disable Button Input config

Host catalog label. The inspected 9B47 local callback takes a direct return
path. No alternative stem-suppression behavior is established by this name;
see [model and firmware scope](#model-and-firmware-scope).

### 0x42 - Extended Hold and Release

Host/app catalog label. Although `0x42` lies within the first dispatch table's
range, the inspected 9B47 local callback reaches its return path through the
common gate. A value format or working extended-hold setter is not established
by that branch. See [model and firmware scope](#model-and-firmware-scope).

> [!NOTE]
> The original identifier catalog came from the iOS 19.1 Beta (23B5044l)
> Bluetooth stack; later entries and receiver evidence are identified above.
> Unknown values remain unknown. Host names, observed wire values and
> firmware-specific validation are separate evidence levels.
