# 9B47 tracker completion delivery: stop suppresses pending work; pause does not

## Closed result

The installed tracker completion source is a **pending-bit event source attached
to an RTK workloop**. It does not allocate one queued record per signal. The
scanner checks enabled and pending, clears pending, then invokes the callback.

| Ordered sequence | Source after cancellation | Next original workloop scan |
| --- | --- | --- |
| Completion interrupt, successful cancel-stop, scan | Disabled; pending `1` | Skips callback; retains pending `1`; tracker remains `idle` |
| Completion interrupt, successful cancel-pause, scan | Enabled; pending `1` | Consumes pending; invokes callback; reports `0xe00002c9`; tracker remains `paus` |

**Stop suppresses delivery in this ordering; it does not drain pending work.**
Re-enabling a disabled source with pending work wakes its owner. Removing a source
also preserves pending; adding that enabled source again wakes the owner.
Explicit clear is separate from disable and remove.

These are source-backed, sequential instruction results. They do not prove that
these orderings occur on hardware or that disable retracts a callback whose
enabled/pending checks have already happened.

The earlier late-event package explicitly held a signal and directly presented
the callback after cancellation. That established callback behavior **if
delivered**, with queue semantics excluded. This package adds the delivery gate:
stop-before-scan suppresses that delivery; pause-before-scan does not. The earlier
conditional callback result and its concurrency caveat remain valid.

## Source identity and evidence

Private 9B47 earbud `rkof.bin`: **2,546,848 bytes**, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code/table addresses below are image offsets. Addresses beginning `0x200...` or
`0x201...` identify RAM objects. The digest identifies the analyzed file; it does
not verify an Apple signature.

`proof-spec.json` declares **44 regions / 2,688 bytes**, **33 words**, **37
instruction anchors** and **33 direct branches**. `verify_source.py` checks the
pinned image and renders `bounded-proof.txt`, separating code from data.
`verification.json` records PASS. `replay_workloop.py` runs **10 finite fixtures**;
`replay-results.json` records before/after states and boundary calls. No complete
firmware, captured traffic or acoustic measurement is included.

## 1. Concrete source and workloop binding

Tracker RAM `0x20076f00` has installed vtable `0x23f3a8`. Bootstrap
`0x1d58a4..0x1d58da` supplies two embedded objects to constructor `0x142158`.
Stores `0x142174` and `0x142178` establish:

| Tracker field | Embedded object | RAM address | Callback installed by `0x140fe8` |
| --- | --- | --- | --- |
| `+0x40` | Tracker `+0x268` | `0x20077168` | `0x141446`, stored Thumb pointer `0x141447` |
| `+0x3c` | Tracker `+0x288` | `0x20077188` | `0x14144e`, stored Thumb pointer `0x14144f` |

Bootstrap calls constructor `0x1593b4` on both objects at `0x1d591e` and
`0x1d5924`. That constructor uses header `0x24113c`; helper `0x1cd40c` adds eight
and installs **vtable `0x241144`**. The class is identified by its concrete
wrapper/vtable here, without assigning an unproved C++ class name.

| Event slot | Wrapper | Concrete operation |
| --- | --- | --- |
| `+0x08` | `0x15932a` | Initialize C event at wrapper `+4`, through `0x1be16a` |
| `+0x0c` | `0x159330` | Enable through `0x1be1d6`, argument `1` |
| `+0x10` | `0x159338` | Disable through `0x1be1d6`, argument `0` |
| `+0x14` | `0x159340` | Signal through `0x1be1a0` |
| `+0x18` | `0x159384` | Clear pending through `0x1be1d0` |
| `+0x1c` | `0x15938a` | Query enabled |
| `+0x20` | `0x159390` | Invoke callback directly through `0x1bdec0` |
| `+0x24` | `0x159396` | Read pending byte |

This concretely identifies `0x14101c` and `0x141032`, previously treated as
controlled reader-reference boundaries by the late-event replay: they **enable
and disable both event sources**. They execute original instructions here.

| Field | C-event offset | Wrapper offset |
| --- | ---: | ---: |
| Enabled byte | `+0x00` | `+0x04` |
| Pending byte | `+0x01` | `+0x05` |
| Priority byte, initialized to `15` | `+0x02` | `+0x06` |
| Callback context | `+0x04` | `+0x08` |
| Callback pointer | `+0x08` | `+0x0c` |
| Owner workloop pointer | `+0x0c` | `+0x10` |
| Optional statistics pointer | `+0x10` | `+0x14` |
| Next attached source | `+0x14` | `+0x18` |
| Pointer to preceding link slot | `+0x18` | `+0x1c` |

Initialization sets enabled `1`, pending `0`, priority `15`, and owner/statistics
null. The fixtures run the actual constructor and initializer before attachment.

Tracker method **`0x141094`** saves a supplied workloop at tracker `+0x70` and
adds both sources through workloop virtual `+0x0c`. Method **`0x141130`** removes
both through virtual `+0x10`, then clears tracker `+0x70`. Static-config method
`0x141698` obtains the workloop from config word zero and calls `0x141094` at
`0x1416e6`. This closes the supplied-owner interface; it does not bind that
pointer to a named production workloop.

The concrete workloop wrapper has **vtable `0x241114`**. Add `0x159238` takes
the C workloop from wrapper `+0x24`, advances the event wrapper by four, then
calls **`0x1bdfbc`**. Remove `0x159280` calls **`0x1bdf82`**; run `0x159290`
calls scanner **`0x1bdd1c`**.

C add sets owner and appends default-priority sources to a linked list. Pending
and enabled together cause a wake on attachment. A non-null prior owner is
rejected. The non-default-priority ordering path is not replayed. C remove
unlinks the source and clears owner; it does **not** clear pending or enabled.
The source destructor `0x1be184` removes an owned source before optional stats
cleanup. Workloop destructor `0x1bdf4c` clears its run flag, removes sources,
wakes the thread and proceeds to a thread-lifetime routine. Destruction is
source-inspected, not replayed.

## 2. Coalescing and scanning

Signal **`0x1be1a0`** first tests enabled. Disabled returns raw `0x80000007`,
mapped by wrapper `0x159340` to **`0xe00002d8`**, without changing pending or
waking. Enabled executes a barrier and stores `1` to the single pending byte.
If attached, it calls wake `0x1bbb90` on the owner's wake word. Repeated signals
overwrite the same byte; they do not count callbacks.

Tracker producer **`0x1413d4`** first copies 24 payload bytes to tracker
`+0x48..+0x5f`, then signals. Two ordered producer calls before scanning leave
the second payload and pending `1`. The fixture observes exactly one original
callback with that second payload. These are synthetic producer calls, not two
observed hardware interrupts. The disabled-signal fixture also proves that the
payload is copied before the signal returns `0xe00002d8`.

Scanner `0x1bdd1c` walks attached sources and checks enabled/pending at
`0x1bddb2..0x1bddc0`. It clears pending at **`0x1bddc2`**, before loading callback
and context through `0x1d3710` and calling at **`0x1bdde8`**. A nonzero callback
return re-pends the source and requests another scan. Changes to ordering or
source ownership also select a rescan. Those rescan branches are source-inspected;
the tested tracker callbacks return zero, including after a reported state error.
That error therefore does not itself re-pend this callback.

## 3. Cancellation, disable and retained work

Enable/disable **`0x1be1d6`** writes the supplied enabled byte. Disable does not
clear pending, unlink the source or wait for a callback. Transitioning from
disabled to enabled wakes an attached pending source. Explicit clear
**`0x1be1d0`** instead writes zero to pending, without disabling/removing. An
existing wake may still produce an empty scan after clear.

| Tracker method | Event-source behavior |
| --- | --- |
| Start `0x1414f0` | After successful calculator start, calls `0x14101c` to enable both |
| Stop `0x141588` | After successful calculator stop, calls `0x141032` to disable both |
| Pause `0x141614` | Calls calculator pause; does not disable either source |

The replay executes public cancel-stop `0x1302f8` and cancel-pause `0x130324`
after interrupt handler `0x164a14` signals the real source. Hardware and PLL
replies remain controlled. Cancellation clears request words and commits the
corresponding state. Stop then suppresses callback delivery, retains pending,
and produces no state error or schedule increment. Pause permits delivery:
`0x141446` reaches continuation `0x141324`, which advances schedule bookkeeping
before next-step `0x141810` rejects `paus` with `0xe00002c9`. The callback returns
zero; no trigger is rearmed.

The re-enable fixture tests the source operation itself. The start code shows
where the tracker uses it; a complete stop/restart session and its ordering
against retained-event delivery are not replayed.

Two fixtures inject cancellation failure: IRQ-disable failure for cancel-stop
and trigger-clear failure for cancel-pause. Both leave sources enabled and
tracker `updt` after request words have already been cleared. A subsequently
presented successful interrupt plus original scan consumes pending and completes
to `runn` under nominal PLL readback. The seeded pending dynamic configuration
is applied through the installed no-op calculator callback and record copy.
This does not prove a later hardware interrupt will actually arrive.

## 4. Replay scope and reproduction

The ten fixtures cover constructor/init/attach; two-signal coalescing; disabled
signal rejection; disable/scan/re-enable; explicit clear; detach/re-add; the two
successful cancellation sequences; and the two failed-cancellation sequences.

The owner at `0x20182000` is synthetic. Its original constructor/initializer run,
but thread creation `0x1bc438` receives a controlled handle. The hook checks the
original thread entry and context. The fixture sets the current-thread pointer,
launches no thread, and enters the one-pass scanner with argument `1` only after
an original signal sets the wake word. The wake-word and uncontended mutex fast
paths execute original instructions. Blocking, contention, thread start and
thread-destruction paths fail the replay rather than receiving assumed success.

The pinned scheduler baseline still controls trigger registers, IRQ enable/disable,
clock acquisition and tracker guard locks. Ordinary PLL zero adjustments receive
success; accepted completions receive nominal 12,288,000-Hz readback. Recorded
diagnostic-formatting regions are bypassed. The global error-report callback,
optional tracker completion hooks and event statistics pointers are null. The
second source is constructed, attached, enabled/disabled and removed, but never
signalled.

The scanner's enabled check and callback call are separate instructions. This
single-thread emulator does not inject a disable between them, prove memory
visibility across processors, reproduce interrupt timing, exercise blocked RTK
waiters or establish scheduler fairness. Removing or disabling a source does
not, from these receipts, prove that an already executing callback has finished.
No hardware drain or audible-recovery guarantee follows.

The verifier requires Capstone; replay requires Unicorn (recorded version `2.1.4`).
Run with the pinned image and the published scheduler baseline:

```sh
python3 verify_source.py --rkof /path/to/rkof.bin --out verification.json --proof bounded-proof.txt
python3 replay_workloop.py --rkof /path/to/rkof.bin --baseline /path/to/audio-lifecycle-20261211/pll/replay_scheduler.py --out replay-results.json
```

The baseline SHA-256 is
`28329feca1e19826b7e2205c60814984e647738b43af336462c75172e7c18c2d`.
Under the repository evidence tree, `--baseline` can be omitted: the script
searches ancestor directories for that lifecycle path and checks its hash before
import. There is no dependency on the earlier scratch late-event script.
