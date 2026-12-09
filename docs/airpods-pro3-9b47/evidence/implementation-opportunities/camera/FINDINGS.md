# Camera remote: generic gesture transport is ready; camera policy is above it

Research date: 2026-12-09. Scope: the supplied iOS 27.0.1 / 24A446
`bluetoothd` and the current LibrePods source. No app, phone or earbuds were
changed. This extends the earlier camera-capability mapping with a new host
event trace and a concrete implementation boundary.

## Result and useful implementation

A **camera shutter action scoped to the foreground camera app** is a useful
LibrePods feature to implement using the existing delegated-gesture transport.
It does not require waiting for a newly discovered camera-specific opcode.
The app already receives classified stem events and has a foreground-camera
state producer, but its camera screen and preferences are commented out and
the live action dispatcher has no shutter action.

The new host analysis establishes that Apple receives these events through a
generic route:

```text
AACP 0x19: gesture byte, side byte
→ queued native raw-gesture event
→ CoreBluetooth accessory event type 9 (RawGesture)
→ subscribed controller's XPC event:
   mTyp = "AcRc", acET = 9, acMd = two bytes, srcD = source device
```

The event recipient needs activated-controller **internalFlags bit 13
(`0x2000`)**. This is a host-process subscription flag, not an AirPods control
mask or a byte to put on Bluetooth. Conversely, the audited outgoing
`sendAudioAccessoryEventMessage` implementation **rejects event type 9**.
The receive-event number is not a camera activation command.

**Apple's native camera activation transaction remains unresolved.** This pass
does not identify the Camera policy client's actual `0x39` mask, ownership
lifecycle, or the policy that changes it when capture becomes active. It also
does not demonstrate a working Android camera shutter.

## 1. New bounded host trace

Input identity:

- Supplied `bluetoothd`, iOS 27.0.1 / 24A446, 13,058,800 bytes.
- SHA-256: `5b90a9cb1f1b79cbc195476f0eeaecf2c9ffb47a7591465d8952693767cbf377`.
- Addresses below are preferred, unslid Mach-O virtual addresses. The verifier
  resolves file offsets using `LC_SEGMENT_64`, and resolves format-12 chained
  pointers using the image's fixup metadata. They are not packet offsets.

### AACP parser and installed callback

The incoming AACP switch table at `0x1001ca4fc`, indexed by opcode minus two,
maps `0x19` to `0x100264fd8`. That case requires the opcode plus two payload
bytes, reads byte `+2` and byte `+3` relative to the opcode pointer, and calls
callback slot `+0x150`. The first byte is the classified gesture; the second
is the side. The parser does not turn them into a camera action.

Registration `0x1004075d4–0x1004075dc` supplies table `0x100ba23d8`; its
`+0x150` entry, `0x100ba2528`, resolves to `0x100427c58`. That callback copies
the device address and both bytes into a queued object. Its installed process
slot at `0x100ba30b0` resolves to `0x10043116c`, which calls manager
`0x1004228f8` with the same two bytes.

The manager resolves the device and requires it to remain in its active AACP
connection list. It also calls a platform predicate at virtual slot `+0x170`.
For this exact image, the singleton factory and installed vtable resolve that
slot to `0x10003f64c`, which returns constant **true**. That is a statement
about this installed implementation, not a bypass instruction or a claim about
every Apple platform.

The successful path builds a two-byte buffer and forwards it through
`0x1005bee2c` to `0x1005bc164`. The latter fans out to listener vtable slot
`+0x68`. The concrete listener installed during monitor activation has that
slot at `0x100b98338`, pointing to **`0x1002356b8`**. Its registration through
`0x1005bb0ac` adds it to the same manager list used by the fanout.

### The monitor preserves the raw two-byte payload

At `0x100235734–0x100235748`, the callback creates an `NSData` object with
`initWithBytes:length:` from the incoming pointer and length. It queues a
callback for each monitor subscriber. Block `0x1002359c4` forwards that data
and the source device to selector `_accessoryRawGestureMessageData:device:`.

The selector's concrete implementation is `0x1002337d8`. If its
`audioAccessoryEventHandler` block exists at object `+0x28`, it invokes it
with **event type 9**, the same data object and the source device. The native
event-name table independently labels index 9 **`RawGesture`**.

Both selector references and Objective-C relative method entries are checked
against the original image, rather than assigning a method name from an
adjacent string.

### Subscription and XPC boundary

The daemon's monitor setup at `0x10005edcc–0x10005ee2c` installs block
`0x1001dc568`. That block first confirms that its captured monitor is still
the current monitor. It then visits client connections and calls each
connection's `activatedController`, followed by `internalFlags`.

Instruction **`0x1001dc640`** tests bit **13**. Clients without that bit are
skipped. Eligible clients receive
`xpcReceivedAudioAccessoryEventType:messageData:sourceDevice:` at
`0x10021e1c4`.

That method creates the following XPC dictionary and calls `_xpcSendEvent:`:

| Key | Value and representation established by the code |
| --- | --- |
| `mTyp` | String `AcRc` |
| `acET` | Unsigned integer event type, `9` for the raw-gesture path |
| `acMd` | Original data bytes copied through `xpc_dictionary_set_data` |
| `srcD` | Encoded source-device object |

The exact XPC imports are verified through the Mach-O indirect symbol table.
The outgoing client event is not itself an AACP packet. This is the precise
new boundary for further investigation: identify the camera-policy client
above this generic subscribed event stream and the client that writes the
delegated-gesture configuration.

### Event type 9 is not accepted by the reverse sender

`sendAudioAccessoryEventMessage:eventType:device:error:` is implemented at
`0x10022c3f4`. Its switch subtracts two from the supplied event type and uses
table `0x1001ca404` relative to `0x10022c50c`. Entry `9 - 2` resolves to
**`0x10022c7d0`**, the unsupported-event path, whose error text is
`bad accessory event type: %s`.

This is a bounded negative about this particular outgoing sender. It neither
rules out another internal sender nor changes the existing generic
`rawGesturesConfiguration` control-`0x39` configuration path.

## 2. Where Apple's camera-specific logic remains missing

Apple's [WWDC25 capture-controls session](https://developer.apple.com/videos/play/wwdc2025/253/)
identifies **AVKit `AVCaptureEventInteraction`** as the app-facing API that
receives AirPod stem clicks as primary capture actions. Apps that already
adopted it receive that support with iOS 26. The session also distinguishes
optional sound feedback for AirPod-originated capture events.

The [API documentation](https://developer.apple.com/documentation/avkit/avcaptureeventinteraction)
limits capture events to apps actively using the camera and documents that
disabling an interaction restores normal button behavior. Those are official
app-facing semantics, not recovered AACP transactions.

The supplied binary set contains the Bluetooth daemons, `BluetoothManager`
and `MobileBluetooth`, but no AVKit image or stock Camera policy implementation.
The traced daemon path ends at generic XPC delivery. The missing client could
be examined in the corresponding AVKit/system camera-policy components, or
resolved with a controlled Apple capture covering camera entry, the selected
press mode, one stem action and camera exit. This is an investigation target,
not a claim that the relevant implementation necessarily lives in one named
framework binary.

No new camera-specific setter, activation opcode or complete Apple Camera
session was recovered from the reviewed inputs. Capability `0x23` remains an
advertisement, not an activation command.

## 3. Concrete LibrePods implementation gap

`source-excerpts.md` and `proof-spec.json` pin six complete source files and
the relevant excerpts. The current Android source establishes:

| Existing component | What it provides | Missing connection |
| --- | --- | --- |
| `LibrePodsAccessibilityService` | `isCameraOpen`, updated on window-state events from known camera packages or a package-name substring | The source search finds only its definition and writes, with no camera-action consumer |
| `StemPressPacket` / stem event stream | Classified gesture and left/right side, scoped by the source socket | No shutter action in `StemAction` |
| `observeStemActions` | Current-device/audio-route/socket checks and live assistant/noise-mode handling | No camera policy or shutter dispatch |
| `CameraControlScreen` | Commented UI sketch for off, single press, long press | No executable camera settings screen |
| `AppleDevice` camera preferences | Commented preference sketch | No live camera preference state |
| `AppleDevice.applyHoldActions` | Existing delegated hold support | Writes the entire `0x39` mask as `8` or `0`; it does not arbitrate a camera owner's request |

The final row is a material implementation constraint. A second independent
camera writer would race with the existing hold configuration: a hold-setting
update could remove camera delegation, and camera cleanup could remove the
user's assistant delegation. Camera entry and exit need a **shared,
connection-scoped gesture owner** that computes the combined live mask and
routes each event once. Cleanup should recompute the current non-camera mask,
not blindly send zero or restore a stale choice from another connection.

The independent firmware gesture pass further qualifies mask selection and
click-family fallback. A single-press camera policy should deliberately
specify what happens to double and triple presses. It must not promise that
unselected media gestures remain native merely because only the single bit
is delegated. Apple's actual camera mask is still unknown.

## 4. Minimal implementation experiment

The smallest useful experiment is an explicit **camera remote mode for one
chosen camera app**, with single press as the initial selectable action:

1. Arm only while the chosen camera is actually foreground and the current
   AirPods connection owns the gesture session. Start with an exact package
   choice; the current substring-based detector is only a rough signal.
2. Obtain the single-press delegation through the same owner that maintains
   customized holds. Preserve the existing assistant/noise-mode behavior on
   camera exit and on current-session retirement.
3. Route a matching live `StemPress` event to one camera-shutter adapter.
   Android defines [`KEYCODE_CAMERA` (27)](https://developer.android.com/reference/android/view/KeyEvent#KEYCODE_CAMERA)
   for camera launch or picture-taking, but that definition does not guarantee
   the selected app consumes injected events. Validate the selected camera
   adapter explicitly, using the existing permitted input/accessibility route
   available to the implementation.
4. Verify one physical press produces one photo or video toggle, does not
   also pause music, and that leaving the camera restores the current gesture
   policy. Explicitly check double/triple presses and a reconnect.

This describes a proposed experiment, not a test already run. The same shared
owner can later support other foreground-app actions, but the first deliverable
should keep one well-defined camera adapter and one connection lifecycle.

## Reproduce the static checks

The only dependencies are Python 3.12 and the adjacent `host_image.py`:

```sh
python3 -B verify_camera.py \
  --bluetoothd /path/to/ios-27.0.1-24A446/bluetoothd \
  --repo /path/to/librepods \
  --out /tmp/airpods-camera-host-check
```

The source checkout argument is optional; without it the verifier still
checks the firmware/host evidence and stored excerpt digests, but it does not
assert that a current app checkout matches. Output must be outside this evidence
directory. Optimized Python execution is refused.

The actual successful run checks **37 code regions / 2,440 bytes, 79 direct
branches, 13 chained pointers, 18 strings, two switch entries, five Objective-C
method records, five imported symbols, seven semantic anchors and six complete
repository files**. These checks reproduce the static evidence. They are not
an iOS execution, a Camera capture or an Android end-to-end test.

Publication allowlist: `FINDINGS.md`, `bounded-proof.txt`, `proof-spec.json`,
`source-excerpts.md`, `host_image.py`, `verify_camera.py`, `verification.json`,
and `MANIFEST.json`. The complete host binary and private captures are excluded.
