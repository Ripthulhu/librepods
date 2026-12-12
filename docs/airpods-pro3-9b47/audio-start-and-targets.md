# ReceiveBuffer target propagation and restart completion

This **12 December 2026** continuation analyzes remaining audio boundaries in
**AirPods Pro 3 / 9B47**, following the
[audio ingress and recovery pass](audio-ingress-and-recovery.md).

The main correction is that **ReceiveBuffer's 15–1000 range check does not govern
the whole handler**. It gates the peer-property/controller branch; a separate
tail can still update the active target above 1000. This pass also follows
START's policy request and selected grant/create path, local tracker restart
with retained work, and additional Bluetooth-clock release gates.

These are pinned source findings and controlled executions of original firmware
instructions. They do not form one live host-to-speaker trace or identify the
cause of the reported distorted-audio state.

The later [audio teardown and completion-ordering follow-up](audio-teardown-and-ordering.md)
adds 19 fixtures for retained completion versus a newer update, selected ST5
lower effects and the generic last-LP graph request left open here. The original
49-fixture bundle's boundaries below remain historical; successful START arbitration and
audio-create delivery remain open.

## 1. ReceiveBuffer has a separate active-target route

The normalized control callback at `0x9640c` reads control `0x0B`'s value as an
unsigned little-endian halfword at record `+0x0c`. Its check at
`0x9691a..0x96930` chooses the peer-property/controller branch for **15–1000
inclusive**. An out-of-range value logs a diagnostic and branches to the **same
tail at `0x97046`** reached after the valid branch.

That tail tests peer flag bit 1 and, when set, calls `0x78b68` with the original
low halfword. This is neither a clamp nor a whole-handler rejection.

| Layer | Concrete operation |
| --- | --- |
| Application peer | `0x78b68` resolves the peer and invokes callback `+0x8c` with its audio handle and target |
| Installed callback | Audio table word `0x238ff0` binds the slot to `0x11216c` |
| Second validation | `0x11216c` rejects below 15, with no corresponding 1000 upper bound |
| Audio work | Queues operation `0x0B`, callback `0x1121d4`, carrying handle and target |
| Configuration and stream | Updates the configuration cache, then checks the matching active stream |
| Active target | Stream `0x103b22` → sync `0x111` → clock `0x103` → `lrsM` property `0x207` → LRS field `+0x1c8` |

The last row connects to the already established
[internal target route](audio-recovery.md#4-the-selected-target-update-route-does-not-take-a-lifecycle-transition).
The new replay follows the normalized host handler through its installed
callback and stream selection to the actual store, explicitly delivering queued
audio/sync/clock work.

### The two range checks have different scopes

With the required peer flag, matching active stream and applicable supplied
sync/clock states:

| Effective u16 target | Peer-property/controller branch | Active target work | LRS stored target |
| ---: | --- | --- | ---: |
| 0 | Skipped | Rejected by minimum check | Unchanged |
| 14 | Skipped | Rejected by minimum check | Unchanged |
| 15 | Entered | Queued | 15,000 |
| 150 | Entered | Queued | 150,000 |
| 1000 | Entered | Queued | 1,000,000 |
| 1001 | Skipped | Queued | 1,001,000 |
| 65535 | Skipped | Queued | 65,535,000 |

The last column is a software target in microseconds, not measured acoustic
latency. The active-target suite controls the descriptor query to fail for valid
values, leaving FC35 outside its replay; above 1000 that lookup is skipped by
the initial branch. Width controls also show `65536 → 0`, `65551 → 15` and
`0xffffffff → 65535`. The canonical command still uses four value bytes with
the upper two zero.

### Cached configuration and active application are different observations

A stream mismatch, inactive stream, absent sync object or the stream's `+0xe0`
gate can leave the cache changed while preventing the active LRS update. A
missing configuration record or peer-flag gate stops the route earlier.
An unchanged stored value or a controlled peer-property read error does not
prevent the active continuation. Configuration message `0x108` and secondary
callback `0x112268` are recorded but not delivered; E2 remains separate.

Execution ends at `0x12c5f6`, after the target store and before generic property
bookkeeping. The supplied sync and clock states do not change during the event.
Subsequent observers and a complete PI calculation remain outside the replay.
The earlier isolated target-change branch still establishes integral retention;
it is not a new complete host-to-calculator execution.

This corrects the claim that an out-of-range control necessarily has no effect.
It does not establish an extended supported range, a reset command, a
host-visible acknowledgment or a cause for a fault at an ordinary target of 15.

**Evidence:** [active-target route and validation asymmetry](evidence/audio-start-targets-20261212/receive-target/FINDINGS.md).

## 2. START requests policy before the selected grant can create audio

The previously unknown callback is `0xa0168`. The enabled policy-table
initializer installs it, and an original raw START fixture reaches it through
application event `5`. The callback copies the peer address into policy-manager
message **`0x116`**, with category and flag bytes zero. It queues an arbitration
request rather than immediately generating the approval event.

The installed provider has two separate completion methods:

| Entry | Selected continuation |
| --- | --- |
| Grant `0xe17f0` | Peer identity check, separate property work `0x29`, then completion API with boolean `1` |
| Reject `0xe1810` | Completion API with boolean `0` |

The identity result is a boolean, not a ReceiveBuffer amount. Its property work
uses mask `0x40` and remains undelivered in this replay. A controlled submission
error does not stop the grant wrapper from continuing.

Completion API `0x78b08` resolves the peer, requires pending application state
`1`, and generates event **`6`** for grant or **`7`** for reject. The grant segment
executes the real endpoint/codec lookup and configuration builder. With a valid
transaction and audio state `0` or `4`, it reaches installed create API
`0x10f598`: audio work **`0x11`**, callback **`0x10fb08`**. Missing codec or invalid
endpoint association follows error-event paths. An invalid transaction can
prevent create work even while the outer completion API returns zero.

One request-to-decision route is executed: explicitly delivering the queued
`0x116` to a manager supplied in state `13` invokes its inherited rejection
action, the installed reject method, event `7`, and the START response
constructor with reason argument `0x13`. Response transmission is outside the
fixture. That state precondition is not inferred for a live device.

A separate static trace identifies a policy-child construction/entry route
that calls the grant method under specific category, state and flag conditions.
**Successful arbitration from a fresh request through that route remains open.**
The grant replay begins at the actual installed grant method; it does not invent
an event `6` to connect request and approval. The audio-create callback, stream
startup and lower tracker setup are also not delivered here.

**Evidence:** [installed START request, selected rejection and grant/create segments](evidence/audio-start-targets-20261212/start-policy/FINDINGS.md).

## 3. Local restart resets the PI integral and re-enables retained completion work

The earlier workloop trace showed that stop disables a completion source while
leaving its pending byte set. The new local sequence keeps the same tracker and
event objects and executes the original public APIs:

| Operation | Local tracker transition | Relevant effect |
| --- | --- | --- |
| Successful cancel-stop after a presented interrupt | `updt → idle` | Clears request words, disables sources, retains pending completion |
| Static configuration | `idle → conf` | Validates/copies 48 bytes; previously configured sources remain attached |
| Dynamic configuration | `conf → redy` | Applies the 24-byte record |
| Start | `redy → runn` | Executes PI initialization, then enables both sources |
| Scan with no intervening new update | Remains `runn` | Consumes retained completion; state guard reports `0xe00002c9` |

The selected LRS setup branch uses this static/dynamic/start ordering. The replay
does not execute all of LRS setup, its companion reader or a complete host
restart. Calling start directly from `idle`, without reconfiguration, returns
`0xe00002e2` and leaves the sources disabled. Tracker configuration callbacks run
synchronously through the generic command dispatcher; these are not asynchronous
work-queue deliveries.

The real PI initializer clears the supplied integral and calculation counter
while retaining checked target/reference words and history index. Source enable
then wakes the owner for the retained pending completion, both with and without
an intervening stopped-period scan.

The retained callback advances software schedule bookkeeping before rejecting
`runn`. It does not read the PLL, execute update completion or submit a trigger
in the tested ordering. Its zero return leaves pending clear. The global error
reporter is null, leaving production diagnostic effects outside this result.

Two pause/resume controls retain the supplied PI integral and counter. The
pending callback is rejected and consumed whether scanned in `paus` before
resume or in `runn` afterward. A music application's Pause button is not yet
mapped to these local APIs.

This package does not insert a **new update before the retained scan**, prove
every stale completion harmless, or show that disabling a source retracts a
callback already in flight. The later
[seven-fixture ordering replay](evidence/audio-teardown-ordering-20261212/restart-ordering/FINDINGS.md)
executes that separately arranged local sequence: an old completion can advance
new request bookkeeping and return the tracker to `runn` while the newer LRS
request remains armed. Its actual two-source scanner control drains the old
completion before starting periodic update when both are already pending.
Production reachability of the separately ordered sequence remains open.

**Evidence:** [local restart and pending-work replay](evidence/audio-start-targets-20261212/tracker-restart/FINDINGS.md).

## 4. Last-client Bluetooth-clock release has additional completion gates

The last Bluetooth-clock client takes a concrete backend path before it can
finish releasing the provider. The installed backend at `0x10ab8c` queues
callback `0x10abfc`, which calls `0x30488` with the selected controller,
`0xffff` and zero. That reaches internal operation **`0x15`**, payload
**`00 01 ff ff`**. The radio operation itself is not executed, and this internal
operation number is not identified as an AAP command or a wire HCI opcode.

Registered completion `0x10ac20` maps the supplied controller back to its
provider. Status zero queues Bluetooth event `0x107`; the supplied nonzero
status instead queues `0x108` and reaches an original assertion boundary. The
replay does not assume that the latter is a recoverable error.

The successful path then releases a second provider, identified here by its
**LP namespace `0x4c50`**. Its client count changes what can complete next in
this package's fixtures:

| Second-provider condition | Executed result | Remaining boundary |
| --- | --- | --- |
| Another LP client remains | Removes the selected session; a matching LP completion handle queues Bluetooth `0x109`, allowing final BT cleanup and the selected sync/shared-stream continuation through ST5 | Selected ST5 consumers call lower APIs whose bodies are not executed |
| This was the last LP client | LP enters state `5`; its backend builds a generic `lrsM` property `0xca` request for `idle` | Stops before graph dispatch, with LP/BT/sync/shared-stream completion still pending |
| LP completion has the wrong handle | Does not queue Bluetooth `0x109` | The selected BT release remains pending |

The last-LP request is a 40-byte record with the target state at payload
`+0x14`, built through sequence method `0x133c78`. This package records it at the
graph interface before the request can execute. A static source continuation
through `0x12c200` → `0x15a9cc` → `0x15ae0c` is pinned, but its lower state-change
effects are not replayed here. A successful graph return or later LP completion
is not supplied to join this package's unfinished route.

The later [four-fixture last-LP replay](evidence/audio-teardown-ordering-20261212/lp-idle-effects/FINDINGS.md)
executes that generic dispatch, component state ladder and child resource votes.
With exclusive votes, it stops before the lower service at `0x1670ac`, reached
through `lrs0+0x28`, and supplies no return. The controls with an already-idle
component or resources held by other clients obtain zero from original graph
code, deliver LP `0x105` to reach state 0, and leave BT `0x109` pending. Other clients can hold all three resources
at `runn` while the component reaches `idle`; physical shutdown and the exclusive
lower-service continuation remain open.

### ST5 can precede unresolved lower effects

With another LP client present, both successful and failed lower tracker
cancellation can reach shared-stream ST5. At the actual ST5 publisher entry,
the failed-cancellation fixture still has tracker state `updt` and the supplied
PI integral `125.25`. The corresponding successful-cancellation control has
already reached local `idle`. The upper completion alone therefore does not
establish that the local tracker recovered.

Two selected consumers further qualify that result in this package:

| Consumer | Executed ST5 behavior | Scope |
| --- | --- | --- |
| Metrics `0xff070` | Passes eligibility/type guards, reaches the ST5 immediate epilogue, preserves all 72 supplied cache bytes | Applies to this consumer and event; other lifecycle events can alter its cache |
| Audio manager `0x10ea8c` | Queues `0x10ed00`; A2DP calls `0x789f4(stream, 1, 0, 0)` before app event `5`, while HFP calls `0x7d4ec` before app event `9` | Lower API bodies have controlled zero returns; the app receiver is a recording boundary |

The HFP consumer fixture is separate from the A2DP teardown sequence. Neither
the unchanged metrics cache nor this package's pre-consumer tracker snapshot
establishes that its unexecuted lower APIs have no reset effects.

The later [eight-fixture ST5 replay](evidence/audio-teardown-ordering-20261212/st5-stream-effects/FINDINGS.md)
executes the original lower API bodies and app receiver. Matching, ready A2DP/HFP
contexts clear their checked state and identifier fields before notification;
the receiver preserves the original identifier in internal policy `0x10c`.
Mismatch/readiness controls preserve the checked contexts while later
notification still occurs. In the connected failed-cancellation case, the final
checked tracker snapshot and PI values remain equal to the post-disable
snapshot. The queued policy message is not delivered, and the analytics
interface supplies a controlled return. These checks do not establish a global
absence of reset effects or complete recovery.

**Evidence:** [Bluetooth backend, second-provider release and selected ST5 consumers](evidence/audio-start-targets-20261212/bt-completion/FINDINGS.md).

## 5. What this closes and what remains

The normalized ReceiveBuffer handler now connects through the installed audio
callback to the selected active target store. The policy request and selected
START completion segments are identified, and the local stop/configure/start
sequence is executed with retained work. The last Bluetooth-client release now
has explicit controller and second-provider completion gates.

The [later teardown and ordering work](audio-teardown-and-ordering.md) narrows
three of this package's original open questions. The remaining boundaries are:

1. Exclusive last-LP lower-service handling through `lrs0+0x28` / `0x1670ac`,
   beyond the now-executed generic graph state ladder and resource votes.
2. Delivery of ST5 policy message `0x10c`, the actual analytics interface and
   later consumer effects, beyond the now-traced A2DP/HFP contexts and receiver.
3. Successful policy arbitration from the original START request through grant,
   followed by delivery of audio-create work `0x11`.
4. Production reachability of the replayed local sequence in which a new update
   precedes retained completion, and non-null production error-reporting behavior.
   The actual scanner drains completion first when both sources are already pending.
5. ReceiveBuffer configuration message `0x108`, callback `0x112268`, E2 and
   later target-property bookkeeping; the separate ACIB error-policy path also
   remains open.

The reported audio distortion remains a live-device observation to correlate
with these paths. In particular, the newly demonstrated above-1000 validation
asymmetry does not explain a failure while using the ordinary target of 15.

**Reproduction:** [this chapter's evidence bundle](evidence/audio-start-targets-20261212/README.md)
contains 49 controlled original-instruction fixtures and its aggregate verifier.
The later [teardown and ordering bundle](evidence/audio-teardown-ordering-20261212/README.md)
adds seven ordering, eight ST5 and four last-LP fixtures without recounting the
inherited suites.
