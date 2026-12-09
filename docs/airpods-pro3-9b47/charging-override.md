# Requesting a full charge while retaining Optimized Charge Limit

## Result

The protocol path for a temporary full-charge request is now substantially
resolved for the investigated **AirPods Pro 3 / 9B47** image. A temporary DEOC
window and removal of the current Optimized Battery Charging (OBC) prediction
can make the actual firmware policy routine request **100%**, while the normal
charge-limit preference remains enabled. This has been checked by executing
bounded, unmodified firmware instructions offline. **It has not yet been
validated by charging physical AirPods from Android.**

Pixel224 implements a **Charge to Full Now** button alongside the existing
Optimized Charge Limit setting, using an explicit four-hour request. The
[Android implementation contract](../../android/PROTOCOL.md#temporary-full-charge)
documents readiness, retries, retained request receipts and failure handling.
The existing setting stays enabled.
The native exception is a **timed window**, not a proven instruction to stop
overriding immediately after one full charge or one removal from the case.

Apple documents a Charge to Full Now action in the AirPods case-status card,
separately from turning the setting off until tomorrow or permanently:
[Apple AirPods charging guide](https://support.apple.com/en-lamr/guide/airpods/devde25a4bbe/27/web/27).
The code evidence below explains the underlying mechanisms without treating
that UI documentation as a wire-format specification.

## What this follow-up resolves

| Earlier open question | New evidence |
| --- | --- |
| What do the two `0x59` values mean? | Unsigned little-endian **Unix seconds**, start and end. The Apple producer and the 9B47 receiver agree. |
| How is the accessory clock initialized? | `0x1B` carries Unix seconds, microseconds and calendar text. The DEOC comparison uses UTC, independently of the text's timezone offset. |
| Does the window alter a real charging decision? | The actual case-target routine changes from 80 to 100 in a controlled replay when the DEOC window is active and OBC has no remaining prediction. |
| Is the permanent setting changed? | The window has separate `deocOff` storage; both the raw `0x3B` preference and its effective enabled state remain enabled in the replay. |
| Is `0x59` sufficient by itself? | An existing OBC prediction can retain an 80% target. Clearing that prediction is a second operation. |
| Does the newer Apple OBC state command work here? | No: this exact 9B47 receiver accepts prefix `01`; prefix `02` is ignored. |
| Does it end at 100%? | Not established. The DEOC consumer expires records by time. Full-charge and undock paths reviewed here do not remove the window. |

The [evidence package](evidence/charging-override/README.md) contains exact
source identities, bounded disassembly, independent host/capture checks,
instruction replays and a strictly offline packet planner. Historical findings
remain in the [original charging investigation](evidence/implementation-opportunities/case/FINDINGS.md).

## Three separate protocol operations

The ordinary AACP header used below is `04 00 04 00`. Ordinary control `0x3B`
is carried through opcode `0x09`; message opcode `0x59` is a different
namespace and does not mean another boolean value for that setting.

### 1. Synchronize the calendar clock

The existing LibrePods `HostClockPacket` sends opcode `0x001B` with:

| Payload field | Width |
| --- | ---: |
| Unix seconds | u32 little endian |
| Microseconds within the second | u32 little endian |
| Calendar-text length | u16 little endian |
| Calendar text | UTF-8 bytes |

The synchronized base advances using the firmware's monotonic microsecond
timer. The DEOC getter divides that UTC base by one million and compares a
32-bit seconds value with the 64-bit window endpoints. The offset parsed from
calendar text belongs to a separate local-time getter. A captured Mac message
and three timezone replays corroborate this distinction.

Synchronize the current connection before the policy writes, and avoid the
32-bit clock wrap. An unset clock reads as zero. Sending an otherwise current
Unix window against that clock can take a rejected path with a state side
effect; this is not a suitable discovery probe.

Sources: [firmware clock](evidence/charging-override/clock/FINDINGS.md),
[host clock producer](evidence/charging-override/host/FINDINGS.md#4-independent-unix-clock-proof-in-the-supplied-host),
[literal calendar capture](evidence/charging-override/capture/FINDINGS.md).

### 2. Clear the current OBC prediction using the supported generation

The complete 9B47-compatible candidate frame is:

```text
04 00 04 00 17 00 00 00 02 00 09 00 01 00 00 00 00 00 00 00 00
```

| Field | Value |
| --- | --- |
| Opcode | `0x0017` |
| Modern custom-message selector, u32 LE | `0x00020000` |
| Body length, u16 LE | `9` |
| Body version | `01` |
| Duration, u64 LE milliseconds | `0` |

The zero duration clears the current 24-byte token and persists the empty
record under `obctknv`. It preserves the DEOC preference and its stored
temporary window. It does not impose a lasting ban on later host predictions.
The zero branch does not itself call the immediate policy refresh.

Public iOS 26.1 PowerUI code contains a newer prefix-2 state API, including
markers 253, 254 and 255. Those markers must **not** be substituted into this
9B47 route. The installed callback only accepts version 1. For nonzero version-1
predictions the receiver reads a duration in milliseconds, capped at 24 hours;
this is not the Unix-seconds layout of `0x59`.

Sources: [PowerUI request and version selection](evidence/charging-override/obc-host/FINDINGS.md),
[9B47 OBC callback and token replay](evidence/charging-override/obc/FINDINGS.md),
[modern custom-message transport](evidence/charging-override/host/FINDINGS.md#5-modern-custom-message-transport-preserves-selector-0x20000).

### 3. Add a temporary DEOC exception

The message is:

```text
04 00 04 00 59 00 11 00 01 [start Unix seconds: u64 LE] [end Unix seconds: u64 LE]
```

The inner payload has exactly 17 bytes. The firmware stores the start and an
**integer number of hours**, calculated as `floor((end - start) / 3600)` and
narrowed to u16. A bounded encoder should use a small, whole-hour duration
instead of relying on the receiver's truncation or integer wrap behavior.
For non-wrapping durations, an arbitrary end time can expire up to almost an
hour before that supplied end. The consumer also floors hours until the start:
the replay observes an exception one second before its nominal start, but not
one hour before. These are hour-granularity records, not precise second-by-second
intervals; the proposed trial starts its window at the current time.

The ordinary charge-limit setting stays enabled. The consumer consults stored
windows without a current-host connection check, and the collection is
persistent and shared with the peer bud. That supports autonomous handling
after acceptance, but does not by itself prove every closed-case or power-loss
transition on hardware.

Sources: [inner host producer](evidence/charging-override/host/FINDINGS.md#1-the-inner-0x59-writer),
[validation and rounding](evidence/charging-override/clock/FINDINGS.md#window-validation-exactly),
[policy and persistence](evidence/charging-override/policy/FINDINGS.md).

## Why both policy operations are required

The bounded case-target replay executes the actual request routine, DEOC
consumer and OBC provider, with the clocks and external services explicitly
controlled. With the normal preference enabled and a learned DEOC restriction:

| DEOC exception | OBC prediction | Requested target in the controlled fixture |
| --- | --- | ---: |
| Absent | Absent | 80% |
| Active | Absent | 100% |
| Active | Three hours remaining | 80% |
| Active | Cleared through the actual token-clear routine | 100% |

This establishes a policy effect, not measured charging current or a completed
charge. Other firmware states can produce different targets or sentinel values;
80% is a controlled comparison here, not a universal AirPods charge limit.
See the complete [policy replay scope and results](evidence/charging-override/policy/FINDINGS.md).

A candidate experiment orders the messages as **clock sync → OBC prediction
clear → DEOC window**. The final window request schedules reevaluation while
the prediction is already cleared. This ordering is an implementation proposal
derived from the handlers, not a captured Apple packet sequence or an atomic
device transaction. Partial transport failure must not be reported as a
successful full-charge request.

## Expiration, one-time behavior and cancellation

Apple's examined temporary DEOC action records `now` to `tomorrowAtHour:6`.
Its helper adds 86,400 seconds, takes that date's local year/month/day and sets
hour six. Normally that means 06:00 on the following local date; DST and the
firmware's whole-hour truncation mean the exact behavior should not be reduced
to a simple 24-hour or next-06:00 promise.

The reviewed `CHARGED`, `UNDOCK` and `TIMEOUT` paths retain the record; time-based
expiration is established. Re-sending `0x3B = 1`, or forgetting a host-side
interval, does not remove the accessory's stored window. A future UI should
describe the temporary interval and return to the normal policy honestly. If
it promises restoration immediately after one full charge, it needs additional
hardware-validated lifecycle handling.

A **constructed, offline-tested cancellation** replaces the record with a
matching three-byte peer key with a valid, already expired one-hour window.
The actual store and consumer then remove that key. This replay starts at the
record-store routine, not the complete `0x59` receive-validation path, and the
operation has not been observed as Apple's cancellation command. It is not a
global cancellation command: a second record with a different peer key remains
active and the two-key replay still requests 100%. Removing the DEOC record
also does not restore an OBC prediction that was previously cleared. Do not
send a malformed zero-duration body as a cancellation shortcut.

## Concrete next device trial

Use the identified 9B47 device, a fresh accepted control session and the modern
32-bit selector envelope. Confirm the ordinary charge-limit preference is
enabled. Generate the timestamped plan immediately before the trial; the
offline example is not a reusable captured command.

The first trial needs to record these observations together:

1. Baseline preference and component charge states while the buds are in the
   case and charging is actually being limited.
2. The exact ordered clock, OBC-clear and temporary-window requests, including
   transport errors and any device responses.
3. The preference remaining enabled and component percentages progressing
   beyond the previous limit, through an observed full charge.
4. Behavior after closing the case, disconnecting the phone and reconnecting.
5. Natural expiry and return to normal policy, tested separately from the
   constructed matching-key cancellation. Include another host's active record
   if multipoint behavior is being evaluated.

The packet planner performs no Bluetooth or network access:

```bash
python3 docs/airpods-pro3-9b47/evidence/charging-override/offline_plan.py --self-test
python3 docs/airpods-pro3-9b47/evidence/charging-override/offline_plan.py --at 2026-12-09T22:00:00+01:00 --hours 4
```

The four-hour example is a bounded test choice, not a new default or a promise
that charging finishes in four hours. The planner permits 1–24 integral hours,
rejects clock wrap and omits any permanent `0x3B` write. Its output is a
candidate trial plan, never an accessory acknowledgment.

The initial research did not change app controls or send device commands.
Pixel224 subsequently adds the user-triggered Android action described above;
the physical charging validation boundary remains unchanged.
