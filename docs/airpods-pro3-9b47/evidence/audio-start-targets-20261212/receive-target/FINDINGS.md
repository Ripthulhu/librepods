# ReceiveBuffer reaches the active source-clock target through a common tail

AirPods Pro 3 / **9B47**, inspected on **12 December 2026**. This closes the
host-ingress boundary left open by the earlier
[internal target-update investigation](../../audio-recovery-20261212/target-update/FINDINGS.md).
It also corrects the scope of the previously documented **15–1000** check:
that check gates the peer-property and controller branches, but its diagnostic
path rejoins a later, separately gated active-target route.

This is firmware proof with synthetic original-instruction execution. No new
radio capture, host acknowledgment, device write, acoustic measurement, or
cause of the user's audio distortion is established.

## Source identity and evidence boundary

The input is 9B47 RKOF, **2,546,848 bytes**, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code and table addresses are offsets in this image. Explicit `0x200...` and
`0x201...` values are runtime RAM addresses. The hash pins the analyzed input;
it is not independent Apple signature verification.

The replay starts at the installed control handler `0x9640c` with its normalized
request: control ID `0x0b` at `+6`, and the four-byte value at `+0x0c`.
The earlier ingress proof establishes how the incoming control callback
constructs this record. This package does not replay the wire parser again,
and it does not introduce a two-byte on-air control encoding.

## 1. The range-diagnostic path does not exit the whole handler

The first part of the handler is unchanged from the previous source proof:

| Source | Effect |
| --- | --- |
| `0x9691a` | Read request `+0x0c` with `ldrh`, retaining its low 16 bits |
| `0x9691e..0x96926` | Admit `15..1000` to branch `0x96e74` |
| `0x96e74` onward | Attempt property storage, category update, optional internal E2 request, and the conditional FC35 controller path |
| `0x9692a..0x96930` | Emit diagnostic identifier `0x1548dc64`, then branch to **`0x97046`** |

The significant correction is that **`0x97046` is a common continuation, not
an unconditional return**. It calls `0xaafbc` using the request's peer
identity. That query locates one of the two peer records, reads its flags
word and applies mask `0xff7f`. The continuation tests **bit 1** of the
result. If that bit is set, it reloads the original value with another
`ldrh` and calls `0x78b68` with the peer and low 16-bit value.

Thus a value outside `15..1000` skips the property/category/E2/FC35 block but
can still reach this later route. The evidence assigns the exact bit test;
it does not give the complete peer-flags word a new public protocol name.

The observed range operation is a diagnostic-and-branch path. Neither its
log identifier nor the handler's final `r0` is interpreted as a host-visible
success/error acknowledgment. The later context-unlock return can replace a
previous register value.

## 2. The installed callback reaches the already-proved target virtual

Helper `0x78b68` resolves an application peer using `0x77378`. If a matching
object exists, its halfword `+0x5c` supplies the handle. The helper calls the
application callback at field **`+0x8c`**, preserving the requested target as
the second argument.

The installation is concrete: initialization at `0x111bf4..0x111c06` copies
the table starting at `0x238fc0` into the application object at `+0x5c`.
Table offset `+0x30`, word **`0x238ff0 = 0x11216d`**, therefore installs
Thumb function **`0x11216c`** at application `+0x8c`.

That function has a second validation gate: it rejects unsigned targets
`<=14` and returns internal value `0x65` on that branch. It does **not**
repeat the upper-bound comparison against 1000. Its accepted branch creates
a four-byte work payload, two little-endian halfwords:

| Payload offset | Field |
| ---: | --- |
| `0` | Application peer handle |
| `2` | Requested target |

It passes work operation **`0x0b`** and callback **`0x1121d4`** to the audio
work interface. This work-operation number is a separate namespace from
the AACP control ID, despite the identical numeric value. A second queued
notification carries callback `0x112268`; the replay records that boundary
without executing its consumer.

The selected work callback has two distinct effects:

1. It looks up the handle in a configuration list, reads its 13-byte record,
   replaces the target halfword, and calls the real configuration updater.
   `0xfec14` stores the value at the selected node's `+0x12`. This updater
   also queues message **`0x108`**; that separate notification remains
   undelivered in the fixtures.
2. It asks the installed stream-list implementation for an active stream of
   kind `2`, obtains that stream, and compares its virtual identity with the
   configuration handle. Only a match invokes stream virtual **`+0x4c`**.

The bindings are `0x23828c → 0x1055c4` for kind/active selection,
`0x238288 → 0x1055ac` for stream lookup, and
`0x237db8 → 0x103b22` for the target virtual. The stream's identity getter is
`0x1040c4`, reading stream `+0x3c`.

The installed target virtual still has its own gates: a sync object must
exist at stream `+0x48`, and the separate stream field `+0xe0` must be null.
The active-stream selection executes its original kind and active predicates;
the fixture is not substituting a caller-supplied stream pointer for that
lookup.

## 3. Selected messages reach the real LRS target store

After those gates, the original stream method multiplies the target by
**1000** and queues sync message **`0x111`**. The previously documented route
continues through sync target action 4, clock message **`0x103`**, clock
target action 3, installed target implementation `0x10afa8`, sequence
formatter `0x1347b0`, and LRS property **`0x207`**. The actual store at
`0x12c5f0` writes LRS field **`+0x1c8`**.

The new replay joins the normalized host handler and that lower route in one
retained synthetic memory instance, with explicit deliveries at each queue
boundary. Its selected sync state `18` and clock state `1` use action-only
target rows with destination `0xff`; both states remain unchanged. The real
state engine, action dispatch, installed virtual calls, target formatter,
LRS property switch and target store execute.

The graph component lookup is controlled and verifies component `lrsM`,
property `0x207`, payload length four and the supplied target before calling
the installed LRS property method. The replay stops at **`0x12c5f6`**, after
the target store and before generic property bookkeeping. It does not
execute a subsequent tracker calculation or clear the source-clock PI
integral. The earlier target-update result describes the getter and
changed-target calculator branch separately.

This closes a direct path that does **not require an assumed property-change
observer** to bridge the host write to the active target. It does not prove
that the property store has no other observers or that the unexecuted E2 and
configuration-notification paths have no additional effects.

## 4. Original-instruction cases establish the validation asymmetry

All rows below use the same synthetic matching peer, bit-1 flag, configuration
record, active stream and applicable sync/clock states. Context locks, storage,
queue delivery and graph lookup are explicitly controlled.

| Normalized u32 input | Effective u16 | Initial `15..1000` branch | Audio work submitted | LRS target stored |
| ---: | ---: | --- | --- | ---: |
| 0 | 0 | Diagnostic | No; second minimum gate | Unchanged |
| 14 | 14 | Diagnostic | No; second minimum gate | Unchanged |
| 15 | 15 | Property/controller branch | Yes | 15,000 |
| 150 | 150 | Property/controller branch | Yes | 150,000 |
| 1000 | 1000 | Property/controller branch | Yes | 1,000,000 |
| **1001** | **1001** | **Diagnostic** | **Yes** | **1,001,000** |
| **65535** | **65535** | **Diagnostic** | **Yes** | **65,535,000** |
| 65536 | 0 | Diagnostic | No; second minimum gate | Unchanged |
| 65551 | 15 | Property/controller branch | Yes | 15,000 |
| `0xffffffff` | 65535 | Diagnostic | Yes | 65,535,000 |

The LRS field is the existing target unit used by the internal timing code;
these stores are not measurements of physical buffering or acoustic delay.
The above-range cases reveal a routing/validation asymmetry. They do not
expand the supported client contract: retain the canonical four-byte value
encoding and ordinary documented `15..1000` range.

The gate controls narrow the result further:

| Controlled condition, input 1001 | Configuration cache | Active LRS target |
| --- | --- | --- |
| Peer bit 1 clear, or only bit 0 set | Unchanged | Unchanged |
| No matching application peer | Unchanged | Unchanged |
| No configuration record for the handle | Unchanged | Unchanged |
| Active stream's connection identity differs | Updated to 1001 | Unchanged |
| No active stream | Updated to 1001 | Unchanged |
| Sync object absent | Updated to 1001 | Unchanged |
| Stream `+0xe0` non-null | Updated to 1001 | Unchanged |

An unchanged stored target still reaches the active route. A controlled
property-read failure also permits the later route; neither property-write
success nor a changed property is required by this common tail. Those two
cases use an ordinary input of 15.

## 5. Reproduction and explicit limits

```sh
python3 verify_source.py --rkof /path/to/rkof.bin --out verification.json
python3 replay_receive_target.py --rkof /path/to/rkof.bin --out replay-results.json
```

The standard-library verifier checks the whole-image identity, **164 bounded
regions / 3,174 selected bytes**, 50 literal/binding words, 117 direct branch
targets, 12 instruction anchors, the host control-table entry, the diagnostic
branch back to `0x97046`, the installed callback and selected action-only rows.
The recorded original-instruction replay uses Unicorn **2.1.4** and has
**20 fixtures**. It checks final program counters as well as instruction
budgets, queue contents, changed cache/LRS fields and unchanged selected
machine states.

The relevant substitutions and boundaries are:

- Bluetooth context locks are successful controls. No production lock,
  interrupt or scheduler contention is executed.
- Peer property read/write is a controlled persistence interface. The actual
  read-modify-write decision, peer flag lookup and application peer lookup
  execute. The category query returns zero and its notification is recorded.
- The optional E2 gate is disabled. The controller descriptor query fails
  before FC35 submission. The separate controller effect remains described
  in the preceding FC35 package.
- Audio work and message queues are captured. The selected audio work,
  sync `0x111` and clock `0x103` are then delivered explicitly. Configuration
  message `0x108` and notification callback `0x112268` are not delivered;
  their interleavings and observer effects remain open.
- Message allocations succeed, logging returns, optional sync/clock engine
  observers are null, and graph component lookup is controlled. Generic LRS
  property bookkeeping is outside the ending boundary.
- The applicable peer flag, live-object shapes and current states are seeded
  fixtures. These tests establish what the selected firmware paths do under
  those conditions; they do not prove every condition's production reachability
  or a continuous wire-to-sound execution.

The new result is therefore specific: the normal ReceiveBuffer handler has a
concrete, conditionally executable active-target continuation, and its initial
upper-bound diagnostic does not gate all later effects. Live Game Mode
ownership, asynchronous ordering, additional observers, tracker convergence
and the user's particular distortion/recovery sequence still need separate
evidence.
