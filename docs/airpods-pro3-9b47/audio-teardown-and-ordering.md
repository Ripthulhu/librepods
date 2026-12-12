# Audio teardown effects and retained-completion ordering

This **12 December 2026** continuation follows the
[target and restart pass](audio-start-and-targets.md) for **AirPods Pro 3 / 9B47**.
It separates application-context cleanup, component graph state requests and
tracker scheduling. Each has a different completion boundary.

The later [LRS service and periodic-update pass](audio-service-and-periodic-update.md)
executes the lower disable body and completes the ordinary periodic calculation
left open here. Its 15 firmware fixtures and Android source audit retain this
package's original boundaries as historical evidence. The subsequent
[reset, PLL preparation and notification pass](audio-reset-pll-notifications.md)
executes generic LRS reset and advances the connected graph to `audp` disable;
it also connects the ordinary periodic path to actual encoding and a copied
notification's outgoing boundary.
The later [channel, credit and PLL-disable continuation](audio-channel-credit-and-pll-disable.md)
resolves that audio-port service to the installed PLL, executes ordinary disable
and reaches `pmgr` operation0x6a. LP completion and complete graph teardown remain
open; the ordinary PLL disable preserves saved correction fields.
The subsequent [UTP carrier and graph-stage pass](audio-utp-carrier-and-completion.md)
executes pmgr0x6a, commits component `pwrd`, starts `pw1 ` and reaches LRS
configuration removal. It adds no physical power-off or LP-completion claim.

The new tracker experiment also shows why event order matters: a retained
completion can affect a newer request under separately ordered local calls,
while the installed workloop drains the completion first when both sources are
already pending. The latter is a concrete limit on interpreting the former as
a production race or an explanation for audible distortion.

## 1. Retained work can affect a newer update under a selected local ordering

The earlier restart replay consumed retained work while the tracker was in
`runn`. This continuation executes the original begin-update transition
`runn + ustr → updt` and submits a new correction before scanning that old work.
The correction amount and scheduling time are controlled inputs to the real
next-step method, not outputs of a complete periodic PI calculation.

For native correction input `275`, the actual cap chooses first step `122`.
The new LRS request is armed in state `2`, while the old event remains pending.
The original scanner then consumes the old event:

| Stage | Tracker | LRS | Selected result |
| --- | --- | --- | --- |
| Restart | `runn` | `3` | Old completion remains pending; checked PI fields reset |
| Begin and submit new correction | `updt` | `2` | New request `275`, first step `122` |
| Scan retained completion | `updt` initially | `2` | Advances current schedule and offers remaining correction `153` |
| Attempt next submission | Returns to `runn` | Still `2` | Original LRS busy error `0xe00002e2`; original error cleanup executes update-complete |
| Present fresh interrupt | `runn` | `3` | New payload replaces old payload; completion source pending again |
| Scan fresh completion | Still `runn` | `3` | State guard reports `0xe00002c9`; no further trigger |

The old scan performs no new lower register or IRQ operation and does not replace
the already-armed LRS record. A smaller correction `100` takes a second path:
subtracting its first step leaves zero, so the old scan completes the software
update without even reaching the busy error. LRS is still armed in that case.
The negative multi-step control reproduces the busy path with negative request
values. A pause/resume control reproduces it while retaining the checked PI
integral and counter.

### The ordinary two-source scan is an important counterexample

When a fresh interrupt arrives before the scan, it overwrites the shared payload
and coalesces into one pending event. The selected scan then continues the new
request successfully. Draining the old event before beginning the new update
also lets the selected new correction continue normally.

More directly, the original constructors and attachment produce this list order:

| Source | Installed callback | Position |
| --- | --- | --- |
| LRS completion, tracker `+0x268` | `0x141446` | First |
| Periodic update, tracker `+0x288` | `0x14144e` | Second |

With both pending before one scan, the original scanner consumes the completion
first and rejects it in `runn`. Only then does the periodic source invoke the
real update wrapper and begin `updt`. That control stops at calculator entry
`0x1419fc`; it does not supply a calculator result or complete the scan.

The later [periodic-update package](evidence/audio-service-periodic-20261212/periodic-update/FINDINGS.md)
continues that ordinary path through original residual/output/history and arm
under explicit inputs. Its completed two-source scan preserves completion-first
order; it does not establish the separately arranged local ordering on hardware.

Consequently, the problematic local sequence is not established by merely
having both events pending. Its production reachability would require an
additional demonstrated ordering or caller. Hardware replies, PLL preparation
and readback are controlled, the global error reporter is null, and no physical
PLL or audio result is inferred. The reset PI integral stays reset throughout
the restart experiments.

**Evidence:** [seven retained-completion ordering fixtures](evidence/audio-teardown-ordering-20261212/restart-ordering/FINDINGS.md).

## 2. ST5 application-context effects

The lower calls previously recorded at `0x789f4` and `0x7d4ec` now execute.
For ST5 arguments `(stream_id, 1, 0, 0)`, they find the application context by
stream ID and clear selected fields when their readiness gate is satisfied:

| Class | State field cleared | Stream identifier cleared | Subsequent app event |
| --- | --- | --- | ---: |
| A2DP | Byte `+0x5e` | Halfword `+0x60` | `5` |
| HFP | Byte `+0x1a` | Entire word `+0x1c` | `9` |

The HFP lookup matches the low halfword, but the selected store clears the whole
word. Sentinel comparisons verify the remaining bytes within the supplied
context spans, rather than asserting that all application memory is unchanged.
The other class's monitored context is preserved.

Actual application receiver `0x8f988` then queues internal policy message
**`0x10c`**, with link type `0` for A2DP or `1` for HFP and the **original stream
ID**. The callback captured that ID before clearing; notification does not
reconstruct it from a retired context. Policy delivery remains outside the
replay, as does the production implementation of a reached analytics interface.

The readiness/lookup controls matter. A mismatched stream ID or disabled lower
readiness gate prevents the context clearing, yet the selected later notification
still occurs because its separate readiness gate is enabled. Thus the notification
alone does not establish that the lower API cleared a matching context.

Two fixtures continue the earlier A2DP last-Bluetooth/other-LP teardown through
these actual API bodies. Under failed lower cancellation, application state and
ID clear while the checked tracker remains `updt`, with integral `125.25` and
counter `19`. That is application-context retirement with a separate lower
tracker state, not evidence that the tracker reset. Other A2DP/HFP cases isolate
selected ST5 handling rather than executing an additional complete lifecycle.

The bounded proof leaves new controlled service entries `0x418ac`, `0x41990` and
`0xdf86c` opaque. Raw internal notification records also contain synthetic bytes
outside the checked fields; they are not documented as canonical wire formats.

**Evidence:** [eight ST5 context and notification fixtures](evidence/audio-teardown-ordering-20261212/st5-stream-effects/FINDINGS.md).

## 3. Last-LP idle request and component transitions

The last-LP request now reaches the original generic component graph through
`lrsM` property `0xca`, dispatch `0x12c200`, helper `0x15a9cc` and state engine
`0x15ae0c`. These four-character component states are separate from the numeric
LRS trigger states in section 1.

Source-installed dependencies are `audp`, `lrs0` and `pmgr`. Original dependency
prechecks visit them in that sorted order. Downward state changes use the separate
source order `lrs0`, `audp`, `pmgr`. The fully exercised descending ladder is
`runn → pwrd → pw1 → pw0 → idle`; the implementation skips `prme` on this descent.
The actual four-character identifiers `pw1 ` and `pw0 ` include a trailing space.

Each resource keeps its own client-state map. The original handler updates the
requesting client's vote, chooses the highest-ranked participating vote, and
compares that aggregate target with the resource's current state. A remaining
client can therefore keep a resource running after `lrsM` releases its own vote.
LP provider clients and these resource clients are separate lists.

### Exclusive resource use reaches a concrete unresolved service

With `lrsM` as the only client voting `runn` on all three resources, the first
descending step sets its intermediate property `0xc9` to `pwrd`. The `lrs0`
resource's vote for `lrsM` and aggregate target also become `pwrd`. Original code
then calls installed native method `0x128b84`, operation `0x6a`, followed by wrapper
`0x1d1346` and **`0x1670ac(lower_service_handle, 0)`**.

Both exclusive-use fixtures stop before the first instruction of `0x1670ac` and
supply no return. The lower object behind `lrs0+0x28` remains an opaque handle.
At that boundary, `lrsM` current property `0xc8` is still `runn`, its intermediate
state is `pwrd`, and the `lrs0` current state is still `runn`. LP remains state 5,
BT remains state 16, and no LP completion message `0x105` has been queued.

The later [service package](evidence/audio-service-periodic-20261212/lp-service/FINDINGS.md)
binds this handle to the same LRS object as the tracker and executes the original
disable path. Its connected cases advance to the next generic reset `0x1670f6`
and stop before that entry without a return; full graph completion remains open.

### Logical component idle can coexist with running resources

Another control retains source-listed clients `pmgr.anc0`, `lrs0.dl0l` and
`audp.dl0l` at `runn`. Original code completes all four descending steps for
`lrsM`, leaving its current/intermediate state and its three resource votes at
`idle`. All three resources retain aggregate target and current state `runn`.
Their native operations are not called because the retained votes already match
their current states.

An already-idle control also succeeds through original code. Both controls
observe return zero at the state-helper return `0x15aae6` and generic-dispatch
return `0x12c268`. No new child precheck, vote handler, native operation or graph
result is replaced with success.

| Fixture | Component graph result | LP completion | Tracker after graph work |
| --- | --- | --- | --- |
| Exclusive votes; prior cancellation fails | Stops at lower service, no return | LP 5; no `0x105` | Preserves prior `updt` snapshot |
| Exclusive votes; prior cancellation succeeds | Same lower-service boundary | LP 5; no `0x105` | Preserves prior `idle` snapshot |
| Already idle; prior cancellation fails | Original no-change success | LP 0; BT `0x109` pending | Preserves prior `updt` snapshot |
| Other resource clients retain `runn`; prior cancellation fails | Original four-step descent succeeds | LP 0; BT `0x109` pending | Preserves prior `updt` snapshot |

In both success controls, original LP `0x105` delivery clears the selected LP
client and queues BT `0x109`. That BT message is deliberately left pending;
the ST5 application consumers in section 2 have not run in these LP fixtures.
The checked failed-cancellation tracker state, integral `125.25`, counter `19`
and other recorded fields remain unchanged from the post-disable baseline.

The resource states, votes, finite registry and lower-service handle are explicit
fixture inputs. Constructors, property lookups, prechecks, vote aggregation and
the selected transition bodies execute original instructions. These results
establish the local state distinctions under those inputs; they do not establish
physical power shutdown or how frequently the same configuration occurs during
playback on hardware.

**Evidence:** [four LP graph and resource-vote fixtures](evidence/audio-teardown-ordering-20261212/lp-idle-effects/FINDINGS.md).

## 4. Remaining connections and reproducibility

The combined [evidence bundle](evidence/audio-teardown-ordering-20261212/README.md)
contains 19 fixtures, separate bounded-source verifiers and replay programs,
recorded receipts, pinned earlier dependencies and an aggregate verifier. Its
1,026 region entries cover 28,524 selected source bytes across the packages;
shared helpers can occur in more than one package, so this is not a unique-byte
coverage total for the whole firmware.

The next unresolved connections are specific:

- After the later shared-service binding and disable trace, the next lower
  boundary is generic reset `0x1670f6` and its subsequent graph continuation.
- Delivery and consumption of the ST5-generated internal policy message `0x10c`,
  plus the actual analytics interface beyond the recorded call boundary.
- A production caller or scheduling order that could place a new tracker update
  ahead of retained completion work. The original both-pending scanner order
  provides a counterexample to assuming that interleaving from pending flags alone.
- Successful START arbitration and the later grant/allocation path, which remain
  at the boundaries documented in the [preceding pass](audio-start-and-targets.md).

No fixture establishes the cause of the reported Game Mode distortion, supplies
a new wire command, or validates a playback fix. The actionable documentation
correction is that application-context retirement, LP completion, resource-state
aggregation and tracker reset have different proven boundaries and must be
tracked separately when reasoning about recovery.
