# Audio lifecycle: tracker retention, cancellation and graph reset boundaries

This **11 December 2026** pass follows the installed clock tracker beyond the
[clock and sensor follow-up](clock-and-sensor-followup.md). It distinguishes
internal pause/resume, ordinary stop/start, full tracker disable, scheduled
clock completion, and the DSP graph transition that resets decoder statistics.
The input remains AirPods Pro 3 / **9B47**.

The subsequent [12 December recovery follow-up](audio-recovery.md) closes the
installed error-recorder and disable-completion callbacks through the clock
notification API, and adds ordered delayed-event fixtures. The findings below
retain the scope of the original 11 December package; the follow-up identifies
which formerly open boundaries are now closed and which remain unresolved.

The central correction is that **these operations have different state and
failure semantics**. A pause can retain the PI controller's integral; a start
can merely rescind a pending stop; and an outer disable can continue after a
lower-level cancellation failure. A client changing its DSP request also need
not change the effective node state or reset the decoder.

These are pinned firmware findings and controlled executions of original
instructions. No device command, new audio capture, measured recovery time,
or change to LibrePods runtime behavior is part of this pass. In particular,
the internal pause/resume methods are not yet mapped to a player's Pause
button, AVDTP Suspend, or a Game Mode toggle.

## Findings at a glance

| Area | Established result | Consequence for the protocol reference |
| --- | --- | --- |
| Installed stream route | Shared stream → selected A2DP sync implementation → clock manager → distinct enable/disable and pause/resume methods | Internal method names and message IDs must not be presented as host wire commands |
| Tracker lifecycle | The installed table has ten states and 59 accepted operation transitions | A method name alone is insufficient to predict whether initialization or cleanup runs |
| PI state | Ordinary pause/resume retains the integral; actual start clears it; a start cancelling a pending stop skips actual start | “Restart clears the controller” requires a specific reached state/path |
| PLL baseline | Actual tracker pause/stop requests ordinary float-zero adjustment | This is distinct from the separate PLL local-reset callback |
| Cancellation | Request bookkeeping is zeroed before hardware cancellation; cancellation errors can prevent actual stop | An outer disable returning zero is not proof of completed lower-level cleanup |
| Scheduled correction | Preparation, trigger programming, accepted submission, interrupt cleanup and callback delivery are separate boundaries | A successful earlier stage does not prove a later stage or audible recovery |
| DSP state | Effective target is the maximum registered client request, with an `idle` floor | One client can change its request without a decoder lifecycle notification |
| DSP downward step | `runn` steps down directly to `pwrd`, skipping `prme` | `prme` is not a synonym for tracker pause; rank adjacency is not the complete transition rule |

The [evidence bundle](evidence/audio-lifecycle-20261211/README.md) contains the
bounded source, installed pointers, full tracker transition table, controlled
replays, and their limitations. Numeric namespaces below are deliberately
separate: clock-manager messages, LRS properties, tracker FourCC operations,
and DSP properties/notifications are different interfaces.

## 1. The stream callers distinguish disable from internal pause

The installed route is closed for the factory branch with stream type `2`
and stream byte `+0xc0 == 1`. That branch installs the synchronization object
whose assertion names `stream_sync_a2dp.cpp`. It does not establish that every
A2DP codec uses that same implementation.

| Layer | Enable/start | Disable/stop | Internal pause/resume |
| --- | --- | --- | --- |
| Shared stream | State `5`, entry action `14` calls sync `+0x0c` | Late teardown state `39`, entry action `38` calls sync `+0x14` | No host pause equivalence established |
| Selected A2DP sync | Posts internal message `0x100` | Posts internal message `0x101` | State `19` entry/exit actions `32/33`; state `66` entry/exit actions `44/45` |
| Clock manager | Message `0x100` | Message `0x101`, with saved request handle | Messages `0x107/0x108` |
| Installed clock implementation | `0x10af1c` | `0x10af84` | `0x10ae1c/0x10ae9c` |
| LRS source path | Property `0x200`: configure then start | Property `0x201`: cancel-update-and-stop | Properties `0x202/0x203`: pause/resume |

The synchronization object stores clock-manager RAM pointer `0x200742e8` at
`+0x88`; that manager stores implementation RAM pointer `0x2011598c` at
`+0x40`. Their installed tables and the action dispatches are pinned in the
source proof. The disable request also checks a saved generation/handle;
it is not an unscoped global reset.

Clock-manager state `4` handles pause event `7` by entering state `5`, while
state `5` handles resume event `8` by returning to `4`. Full disable is a
separate event `1` leaving either active state. The sync pause/resume calls
occur on entry to and exit from internal synchronization states. The route
from ordinary host playback controls into those states remains unclosed.

The LRS layer makes another important distinction: its source-path disable
handler invokes **cancelUpdateAndStop**, not the ordinary tracker stop
wrapper. LRS properties `0x200..0x203` are internal component properties,
not newly discovered writable AACP opcodes.

**Evidence:** [installed stream and clock route](evidence/audio-lifecycle-20261211/stream/FINDINGS.md),
[interface-to-LRS property route](evidence/audio-lifecycle-20261211/tracker/FINDINGS.md).

## 2. Tracker start and stop depend on the current state

The installed tracker uses the fixed table at RKOF `0x23ec50`, containing ten
states and **59 accepted transitions**. Public wrappers validate a command,
run its state-dependent preoperation, and commit the transition only if that
preoperation succeeds. Deferred completion has its own continuation.

| Current state | Operation | Next state | Relevant local work |
| --- | --- | --- | --- |
| `redy` | `strt` | `runn` | Actual start; initialize PI calculation state |
| `runn` | `paus` | `paus` | Request ordinary PLL zero; calculator pause is a no-op |
| `paus` | `resm` | `runn` | Calculator resume is a no-op |
| `updt` | `paus` | `paup` | Defer actual pause until update completion |
| `paup` | `resm` | `updt` | Cancel the pending pause; skip actual resume |
| `paup` | `ucmp` | `paus` | Completion transition, followed by deferred actual pause |
| `updt` | `stop` | `stup` | Defer actual stop until update completion |
| `stup` | `strt` | `updt` | Cancel the pending stop; skip actual start and PI initialization |
| `stup` | `ucmp` | `idle` | Completion transition, followed by deferred actual stop |
| `updt`, `paup`, `stup` | `ucls` | `idle` on success | Cancel pending update, then actual stop |
| `updt`, `paup` | `uclp` | `paus` on success | Cancel pending update, then actual pause |

The pending-stop/start case is particularly useful: **a public start request
is not universally a controller reset**. The preoperation at `0x131228`
skips initialization when the previous state is `stup`. Upstream conditions
still determine whether a particular real start can reach this combination.

### Exact retained calculator state

The actual start implementation reaches calculator initialization at
`0x12ce04`. It clears integral `+0x168`, output `+0x16c`, calculation counter
`+0x124`, and several intermediate words, then recomputes coefficients.
It does not recreate the constructor's virgin-history sentinel at `+6`.

Ordinary stop clears calculator **`+0x170`**, the scaled residual, while
retaining the integral and history index. That field's writer divides a
residual by approximately `12.288`; it is not the owner pointer. The owner
pointer is at calculator `+0x10`.

Calculator pause (`0x12cede`) and resume (`0x12cee2`) are return-zero no-ops.
Thus ordinary tracker pause/resume retains integral `+0x168` and the examined
history/target-area words. This is normal state retention proved by the
instructions, not evidence that the controller becomes unstable.

**Evidence:** [tracker state table, memory effects and lifecycle replays](evidence/audio-lifecycle-20261211/tracker/FINDINGS.md).

## 3. Tracker baseline requests are separate from PLL local reset

Actual tracker stop (`0x141588`) and pause (`0x141614`) invoke tracker slot
`+0xf0`. The installed adapter at `0x132060` loads the PLL pointer and calls
ordinary direct adjustment **`0x162034` with float32 zero**. The previous
arithmetic proof establishes how that requests the initialized baseline.

This path does **not** dispatch the PLL's separate local `_performReset`
(`0x161f08`, PLL slot `+0x34`). A generic component-reset wrapper exists,
but this pass has not closed a normal tracker pause/stop/start caller that
supplies the concrete PLL object to it.

If the ordinary zero adjustment returns an error, actual stop/pause logs it
and continues into the calculator method. The tested public operations can
therefore finish with success and commit `idle` or `paus` even though the
baseline request failed. That behavior is distinct from the previously
proved error handling inside the local PLL reset callback.

The protocol reference should preserve all three observations separately:
**baseline requested**, **setter succeeded**, and **physical clock restored**.
Only the first two are represented by these software paths; neither is an
acoustic measurement.

**Evidence:** [installed PLL adapter and local-reset boundary](evidence/audio-lifecycle-20261211/pll/FINDINGS.md),
[public pause/stop failure cases](evidence/audio-lifecycle-20261211/tracker/FINDINGS.md),
[earlier baseline arithmetic](clock-and-sensor-followup.md#2-a-pll-adjustment-is-relative-to-initialization).

## 4. Cancellation can leave inconsistent layers after an error

Tracker cancellation at `0x141048` clears its four scheduling words
**`+0x60/+0x64/+0x68/+0x6c` before asking the scheduler to cancel**. These hold
the pending time pair, bounded request and previous step.

Tracker slot `+0xd0` is an active-trigger predicate: it tests whether the LRS
scheduler's byte `+0x2c` is `2`. It is not a reset delegate. If active, the
tracker invokes clear through slot `+0xd8 → 0x162850`. Successful hardware
cleanup sets LRS state to `0`; IRQ-disable or trigger-clear failure returns an
error without that state change.

The lower and upper source paths establish these separate consequences:

| Layer | Successful cancellation | Cancellation error in the controlled paths |
| --- | --- | --- |
| Tracker scheduling words | Zeroed | Already zeroed; no rollback in this routine |
| LRS scheduler state | Changes from `2` to `0` | Remains marked active (`2`) |
| Public cancel-update-and-stop | Runs actual stop and enters `idle` | Skips actual stop; from `updt`, remains `updt` |
| Enclosing LRS disable | Clears active owner path | Direct handler still clears active owner path if error reporting/callback handling returns |
| Shared clock callback | Marks stored request type inactive | Direct callback still writes inactive type `4` and can return zero |

The outer failure replay uses a null error-report callback and a null disable
completion callback. Bootstrap installs a real disable completion callback
that updates a request counter and may notify the clock manager; that full
completion cycle is not executed in this fixture. A separate hardware-register
helper is also controlled. The exact direct writes and early exit in the
tracker are proved, but the eventual production state after all callbacks is
not.

This is a concrete internal-state divergence to instrument, rather than a
claim that it occurred in the reported audio glitch. It does not justify an
automatic stop/restart workaround without observing the hardware error and
following the remaining recovery callbacks.

**Evidence:** [scheduler cancel and hardware-error cases](evidence/audio-lifecycle-20261211/pll/FINDINGS.md),
[public and outer-disable failure boundaries](evidence/audio-lifecycle-20261211/tracker/FINDINGS.md).

## 5. A scheduled correction has several completion boundaries

The installed source tracker prepares an address/value update, creates a
trigger descriptor, and submits it to the LRS scheduler. Submission then:

1. Programs the trigger engine, including the prepared address/value and time.
2. Enables the interrupt port.
3. Copies the **64-byte** descriptor into LRS `+0x50`.
4. Marks LRS state `2`.

An IRQ-enable error therefore happens **after** trigger programming but
before the accepted descriptor/state stores. The inspected submission routine
returns that error without a compensating clear. Recovery in its caller or
elsewhere remains outside this local result.

On interrupt completion, the scheduler reads captured timing, disables the
interrupt, and clears trigger hardware. Only after successful cleanup does it
recheck state `2`, write state `3`, and invoke the stored tracker callback.
Capture-read, IRQ-disable, or trigger-clear errors skip that callback and
leave the scheduler marked active. A different optional completion hook can
return an error while the main callback still proceeds; its error must not
be grouped with the earlier cleanup failures.

The installed callback copies a 24-byte timing payload to the tracker and
signals its workloop. That continuation advances scheduled time by
`configured interval × 1000`, computes
`remaining request = bounded request − previous step`, and invokes the next
cap-limited adjustment. The inspected clock arithmetic wraps at native value
`0x1388000000`. This pass does not assign physical units to that interval.

If the next step fails, the continuation invokes an error reporter with an
optional global callback. With that callback absent, original instructions
reach a zero return after reporting. The configured production callback can
have additional effects and remains an open recovery boundary.

For investigations, record preparation, submission, interrupt cleanup,
callback delivery and the subsequent step separately. A successful submission
is not proof of DMA completion, settled PLL frequency or audible recovery.

**Evidence:** [scheduler programming, interrupt and workloop proof](evidence/audio-lifecycle-20261211/pll/FINDINGS.md).

## 6. A client request does not necessarily restart the decoder

On the DSP, the installed AudioDecodeNode request method at SBD1 `0x20574`
updates the requesting client's record, then scans the registered client
requests. It chooses the highest rank, starting from `idle` and ignoring
`undf`. The normal rank order is:

`idle < pw0 < pw1 < pwrd < prme < runn`.

After pending-target and allowed-step checks accept the request, an aggregate
equal to the current node state returns success without calling the lifecycle
notification handler. For example, another registered
client requesting `runn` can keep the effective node running while one client
lowers and later raises its own request. Neither record update then produces
the decoder reset notification. The synthetic replay's client IDs are not
identified with physical devices, host applications, or simultaneous links.

The earlier diagnostic proof remains precise: notification **`5`** maps to
the effective upward **`prme → runn`** transition and reaches the decoder
statistics/startup reset branch. It is not emitted for every client request
or proved for every host resume.

### State progression is asymmetric

| Direction | Relevant valid steps |
| --- | --- |
| Upward | `pwrd → prme → runn` |
| Downward from running | `runn → pwrd` |
| Downward from primed | `prme → pwrd` |

The next-state helper explicitly bypasses `prme` on the downward edge from
`runn`. An effective `runn → prme` request is rejected with `0xe00002c9` in the
original node-entry replay. A client record may nevertheless contain `prme`
while another client's `runn` keeps the effective state unchanged.

### Error returns do not all preserve the old state

The same node method has two further distinctions:

- It updates the client record **before** pending-target and allowed-step
  checks. A rejected request can therefore leave that new record value
  installed locally, even though no notification is dispatched.
- If a notification callback fails on an upward transition, it restores the
  target to the old current state and restores that client's old request. If the callback fails on a
  downward transition, it writes the target into current property `0x64`
  and retains the new client request. Both paths return the callback error.

Property `0x64` is concretely bound to node `+0x40` by initialization, rather
than assigned that meaning solely by the fixture. The replays omit property
listeners and stop at the decoder notification entry. Their local postconditions
do not establish the entire graph manager's later recovery or completion.

**Evidence:** [DSP aggregation, asymmetric steps and callback-error handling](evidence/audio-lifecycle-20261211/graph/FINDINGS.md),
[previous decoder reset and histogram proof](evidence/audio/diagnostics/FINDINGS.md).

## 7. What this changes for implementation and the next investigation

The documentation should no longer imply that a generic start, pause or stop
has one reset scope. A target change, actual tracker initialization, pending
operation cancellation, ordinary baseline adjustment, PLL local reset and
DSP graph restart all need separate evidence and separate diagnostic labels.

The most useful next closures are:

1. **Production recovery callbacks.** Identify the installed global error
   reporter and follow disable completion after the cancellation error. This
   determines whether a lower-level divergence is retried, repaired or retained.
2. **Host ingress.** Follow actual AVDTP and host-control events into the stream
   machine. This is needed before associating the internal pause/resume paths
   with the user's playback actions or Game Mode changes.
3. **Late scheduler events.** Establish whether a queued completion can reach
   the workloop after forced cancellation has cleared the scheduling words.
   The current state recheck is useful evidence, not a complete concurrency proof.
4. **DSP client ownership.** Identify which client requests remain active
   through a host interruption, and which effective node transitions actually
   occur. This determines when decoder diagnostic counters reset.

These findings make the next capture or implementation more targeted. They
still do not establish the cause of the reported stretched/glitching audio,
a safe minimum receiver target, or a hardware-tested recovery procedure.
