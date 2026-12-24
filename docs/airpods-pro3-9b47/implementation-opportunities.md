# Useful LibrePods additions from the 9B47 research

This follow-up, dated **9 December 2026**, compares the pinned firmware and
Apple-host traces with LibrePods source at
[`12c7de6763dfa473e0d0afcce3ba94f385272449`](https://github.com/Ripthulhu/librepods/commit/12c7de6763dfa473e0d0afcce3ba94f385272449).
It identifies concrete implementation opportunities, their evidence, and the
remaining experiments. The source audit matters: this fork already implements
several features that an older feature inventory describes as missing.

The strongest new feature is a general delegated-stem-action owner, with camera
remote as a consumer. Two smaller correctness improvements are more complete
charging-state handling and immediate handling of logical service closure.
The [temporary charging override follow-up](charging-override.md) subsequently
resolved the host writer, Unix clock and firmware charge-target effect.
Physical charging validation remains outstanding.

This page retains the original app audit at the pinned commit above. Camera
control, custom stem actions and charging-status improvements have since shipped
in the pixel220–223 builds; the historical implementation gaps below should not
be read as an inventory of the current APK.

## Recommended implementation order

| Order | Addition | Benefit | Present boundary |
| --- | --- | --- | --- |
| 1 | Handle logical service-4 closure | Retire settings, sensors and pending transfers when the peer ends the service, even if the socket remains open | Valid request is currently rejected by the ordinary-message guard; protocol response and existing retirement machinery are available |
| 2 | Preserve and decode charging reasons | Recognize the missing OBC status and distinguish charging policies without turning a valid report into unavailable battery state | Host names and 9B47 producer support statuses 5/6; status 0 needs the existing crash/unavailable protections |
| 3 | General delegated stem actions | Extend customization beyond the existing assistant/hold support to custom clicks and an explicit Do nothing action | Six wire mask bits and native-action bypass are traced; context, multipoint and both-bud behavior must be handled together; swipe replacement needs separate validation |
| 4 | Camera shutter / record toggle | Reuse the delegated-action owner while a supported camera is active | Foreground detection and dormant UI exist; the Android shutter action and complete session flow are absent |
| 5 | Retain and display native audio-quality telemetry | Give audio debugging actual PLC/GAP counters when the target record arrives | Transport and schema are documented; the current MTIC reader drops unknown content, and no target audio row has been observed on Android |
| Research | Temporary full-charge request | Timed charging-policy override while preserving the normal preference | Follow-up resolves the Unix clock, host writer and two-policy 100% target; a physical charge trial remains outstanding |

The order favors small lifecycle and reporting fixes before introducing another
owner of gesture controls. It is an engineering recommendation, not a measured
effort estimate. The four new evidence groups are indexed in
[the evidence package](evidence/implementation-opportunities/README.md).

## 1. Logical service closure is an unhandled receive case

The already documented request is:

```text
02 00 04 00 00 00    logical service-4 disconnect request
03 00 04 00 00 00    successful response
```

The current `AACPManager.processPacket` recognizes the 18-byte settings connect
response and then requires an ordinary type-4 message. The six-byte type-2
disconnect fails that predicate and returns through the malformed-message log.
The preceding sensor framer recognizes RTBuddy message prefixes, not this
service-control envelope. Consequently this receive path neither acknowledges
nor immediately retires the logical service.

Readiness still depends on socket identity, `isConnected`, the settings exchange
and the control session. EOF or an exception later reaches the existing
disconnect routine, so this is not evidence that every such session remains
stuck. It is a specific missing lifecycle transition while the socket survives.
The existing retirement routine already cancels work, clears readiness and
live state, advances the connection epoch and closes the retired resources.

**Implementation:** recognize the validated service envelope before passing
the bytes to the sensor consumer or applying the ordinary-message guard;
atomically retire readiness and work for the exact
socket/session; attempt the response through a narrowly scoped path; complete
retirement even if the write fails. Use the existing reconnect policy. Ordinary
type-4 restoration writes must not target a retired logical service.

Ordering before sensor delivery matters: `RTBuddyManager.feedLocked` performs
head-tracking reconciliation before parsing frames. Reconciliation can start
or stop motion and send normal sensor commands. A handler inserted only after
that call would leave a possible write after receipt of the close request.

This can improve the reliability of delegated gestures, sensors and transfers.
It does not establish the cause of an earlier five-minute disconnect or audio
problem. The request's final word remains opaque.

Source proof and proposed behavioral checks:
[service-closure audit](evidence/implementation-opportunities/reliability/FINDINGS.md).
Existing firmware/capture foundation:
[peer service closure](stem-input.md#peer-service-closure-is-terminal).

## 2. Charging-state reporting has a concrete decoder gap

The ordinary AACP battery response contains five-byte component records.
Apple's pinned iOS decoder distinguishes these status values:

| Status | Host interpretation | Current `BatteryInfoPacket` behavior |
| --- | --- | --- |
| `0` | Fully charged | `UNKNOWN` |
| `1` | Charging | `CHARGING` |
| `5` | Dynamic End of Charging (DEOC) engaged | `OPTIMIZED_CHARGING` |
| `6` | Optimized Battery Charging (OBC) engaged | `UNKNOWN` |

The 9B47 producer independently emits 6 and 5 for two charge-policy states.
Thus accepting and preserving status 6 is supported by both ends of the
protocol. This matters beyond a missing label: `mergeBatteryReports` can turn
an unknown observation into a retained percentage marked disconnected when a
previous valid sample exists.

Status 0 requires care. The current source deliberately documents a Pro 3
crash/unavailable observation associated with zero. A blanket replacement of
every zero with "fully charged" would discard that evidence. Preserve the raw
status, component identity, sentinel handling, observation time and percentage;
keep unavailable/stale states distinct from a valid full-charge report. Do not
infer a finish time or a universal percentage target from the policy name.

**Implementation:** extend the typed charging reason and presentation for
accepted live reports, starting with status 6; preserve separate 5/6 meanings
and unknown values; resolve the zero-state ambiguity with capture-backed
validation. The existing percentage range, duplicate-component and `255`
unavailable checks should remain effective.

Exact host/firmware addresses, source excerpts and limitations:
[case and charging findings](evidence/implementation-opportunities/case/FINDINGS.md).

## 3. A general owner for custom stem actions

Control `0x39`, carried inside opcode `0x09`, delegates classified gestures.
It does not enable continuous force or touch samples. The 9B47 setter remaps
the following low-byte wire mask to its internal gesture bits:

| Wire mask bit | Classified action | AACP `0x19` event byte |
| --- | --- | --- |
| `0x01` | Single press | `0x05` |
| `0x02` | Double press | `0x06` |
| `0x04` | Triple press | `0x07` |
| `0x08` | Press and hold | `0x08` |
| `0x10` | Swipe up | `0x03` |
| `0x20` | Swipe down | `0x04` |

The current app parses the four press events, but rejects the two classified
swipe codes. Its working customization path only delegates hold: the assistant
configuration writes an entire `0x39` mask of 8 or 0, and the event consumer
handles that hold action. A general action owner would provide one place for
saved mappings, temporary camera context and future consumers to compose their
desired mask and dispatch events. Useful first actions are play/pause, next,
previous, assistant, noise-mode cycling and an explicit **Do nothing**, with
separate left/right host mappings and deliberate fallback for both sides.

### Delegation takes responsibility for native behavior

The traced forwarding branch emits opcode `0x19` and returns before native
dispatcher `0x94660`. That dispatcher contains media AVRCP actions and call
answer/hang-up paths. The gate therefore precedes both kinds of native action;
it is not limited to media. The traced forwarding branch has no stock-action
fallback after a send failure.

There is a second, less obvious rule: when single press is delegated, the
native fallback also drops double/triple presses even if their individual mask
bits are absent. A single-press-only feature must decide how those gestures
behave; it cannot promise they remain native.

For the traced general consumer with Button Send zero, mask `0x01` sends single
press but drops double/triple. Mask `0x07` delegates all three clicks so the host
can implement their intended behavior; `0x0f` adds hold. Existing hold-only
`0x08` leaves ordinary click fallback eligible. These are source-derived branch
outcomes, not a guarantee of every firmware context's observable behavior.

The mask is per host peer, with no bud-side field. Event payloads identify the
bud, so host actions may differ by side, but taking over a gesture family
requires handling both sides. A setting that customizes only the left bud
cannot assume the right bud retains its native behavior automatically.

### Ownership and restoration

The setter stores a mask and an active-owner flag in the peer record. A nonzero
mapped mask clears the other peer's owner flag without erasing its stored mask.
The owner flag participates in peer selection; this does not establish that
the host always receives every event regardless of connection/context gates.
Multipoint ownership must be treated as live state.

Use a single socket/session-bound control owner. Compose all consumers' masks,
dispatch both buds, and define call behavior before enabling a delegated
gesture. When camera context ends, recompute the mask from the current saved
configuration, including changes made while the camera was active. Blindly
writing zero would disable a still-configured assistant hold.

Control `0x05` Button Send Mode is broader zero/nonzero forwarding and follows
its own consumer paths. It is not a passive event tap, and it should not be
enabled merely to observe presses while assuming native actions continue.
In particular, a separate swipe-family handler consults Button Send but not
`0x39`. The two new swipe mask mappings therefore do not prove that `0x39`
alone replaces all volume effects. The earlier marked swipe delivery used
Button Send. Treat custom swipe behavior as a separate validation task, with
the other forwarded gesture families covered by the same host policy.
Prior reports, transmitted requests, peer acknowledgement and readback remain
separate evidence. Cleanup after logical-service retirement cannot confirm a
restoration that was never read back.

Complete branch, context and restoration boundaries:
[gesture ownership proof](evidence/implementation-opportunities/gestures/FINDINGS.md).

## 4. Camera remote can reuse that owner

This fork contains a camera foreground detector, but `isCameraOpen` has no
consumer connecting it to gesture handling. The camera preference and screen
are commented out, and `StemAction` has no shutter action. The existing hold
writer also owns the entire `0x39` value. Adding an independent camera writer
would let the two features overwrite one another.

The new iOS trace carries an incoming AACP `0x19` through accessory event type
9, named `RawGesture`, into XPC with `mTyp=AcRc`, `acET=9`, unchanged two-byte
`acMd` gesture/side data, and `srcD` device identity. Delivery requires an
activated controller with internal flag `0x2000`. The outgoing accessory-event
sender rejects type 9, so sending that event is not a camera activation recipe.

Apple publicly places AirPods capture clicks in the primary event handler of
AVKit's `AVCaptureEventInteraction`.[^camera-api] The reviewed trace establishes
the lower daemon boundary but does not recover the higher-level camera policy.
The supplied inventory lacks AVKit and stock Camera images. Apple's camera
settings describe temporary media or hold-control
suppression according to the chosen trigger.[^camera-settings] That behavior
is compatible with selective delegation, but it does not prove which mask or
additional activation sequence Apple uses.

**Implementation:** use the shared delegated-action owner for a selected
press/hold while a verified camera context is active, invoke an Android shutter
action tested with the supported camera app, and restore the live configured
mask when the context ends. Handle camera closure, accessibility loss, calls,
connection replacement and user setting changes. Start with one demonstrated
camera/action combination before claiming broader camera compatibility.

This is a practical LibrePods camera feature using the known gesture path.
Native Apple camera activation, exact sound-feedback behavior and universal
Android camera support remain separate unproved results.

Bounded host proof and exact current-source gaps:
[camera findings](evidence/implementation-opportunities/camera/FINDINGS.md).

## 5. Native audio-quality diagnostics after MTIC retention

The immediately preceding [audio telemetry enablement work](audio-enablement.md)
already provides the producer, transport and receive-boundary analysis. The
current battery-focused MTIC reader can finish an asset successfully while
discarding unknown audio content. Retaining those records is the next useful
implementation step.

Preserve bounded unknown records with source/session/asset metadata, then decode
native event `0x00110001` only when its reviewed version and 451-byte layout
match. The PLC/GAP histogram fields could support stream-end diagnostics and
comparisons between controlled audio experiments. The producer's stream-stop
snapshot, graph resets and shared cached statistics must stay visible in the
interpretation; a UI pause is not a proven teardown boundary.

The existing Mac capture contains other MTIC event types, and no target audio
row has been obtained from Android. An archive/parser can be implemented now;
the dashboard must report "no matching record observed" rather than fabricate
zero errors or label host receive jitter as acoustic latency.

## 6. Temporary full-charge request: protocol resolved, device trial pending

The subsequent [charging-override investigation](charging-override.md) identifies
the Apple `0x59` writer and establishes that its two u64 little-endian values
are Unix-second start/end timestamps. AACP `0x1B` initializes the UTC clock.
The receiver stores a whole-hour interval under `deocOff`; the normal `0x3B`
preference stays enabled.

The actual firmware case-target routine requests 100% in a controlled replay
with an active DEOC exception and no remaining OBC prediction. If an OBC
prediction is present, it can still request 80%. The compatible second operation
is custom selector `0x20000`, version `01`, followed by eight zero bytes, which
clears the current prediction without changing the saved DEOC preference.
The newer prefix-2 OBC state messages found in Apple host code are ignored by
this exact 9B47 callback.

The exception expires by time; the reviewed charge-completion and undock paths
retain it. This supports a temporary full-charge action, but does not yet prove
exactly-one-charge behavior or an observed charge to 100% on physical AirPods.
The candidate device trial, packet planner and reproducible instruction replays
are in the [new evidence package](evidence/charging-override/README.md).
The [original charging proof](evidence/implementation-opportunities/case/FINDINGS.md)
remains the historical baseline.

## Features excluded from the new-feature shortlist

The current fork has [charging-case preferences](../protocol/case.md#charging-case-preferences),
optimized charging, battery health and high-quality microphone capture.
On 9B47 the earbud preference left the charging chime audible. The
[direct case control](../protocol/case.md#direct-charging-chime-control)
depends on case pairing. The earbud volume command did not update storage.
The old upstream-difference notes are not a reliable inventory of this fork's
current runtime. The case/source audit and existing
[HQ communication documentation](../../android/HQ-COMMUNICATION.md) establish
that these are existing implementation areas.

The named [uplink-EQ controls](../control_commands.md#0x3e---uplink-eq-bud-config)
also remain open leads. No reviewed value mapping in this research establishes
a "Studio" or "Voice Isolation" selector. A control name alone is insufficient
for a new microphone-mode setting.

The original findings came from static firmware/host analysis and source review.
The charging follow-up also executes bounded, unmodified firmware instructions
with explicit external stubs. The companion verifiers check bounded bytes,
pointers, layouts and source identity. These documentation publications do not
by themselves establish physical charging behavior or release a new APK.

[^camera-api]: Apple, [Enhancing your camera experience with capture controls, WWDC25 session 253](https://developer.apple.com/videos/play/wwdc2025/253/), AirPods remote-capture chapter. Consulted 9 December 2026.
[^camera-settings]: Apple, [Use AirPods with supported camera apps on iPhone or iPad](https://support.apple.com/guide/airpods/use-airpods-with-camera-apps-dev8e2a2ba2e/27/web/27), camera-remote setup and temporary control suppression. Consulted 9 December 2026.
