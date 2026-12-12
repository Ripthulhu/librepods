# 9B47 START policy: installed request, rejection, and grant continuation

## Result and scope

The previously unresolved application START callback is **`0xa0168`**. With the
policy table enabled, the original single-packet receive path processes the
synthetic START bytes `70 07 2c`, produces application event `5`, and executes
that installed callback. It queues policy-manager message **`0x116`**, carrying
the peer address and category/flag bytes `0, 0`.

The actual policy provider methods are also identified: **grant `0xe17f0`**
and **reject `0xe1810`**. Starting at the installed grant method, the original
code produces application event `6`, obtains the endpoint's codec configuration,
and reaches audio-create work **operation `0x11`, callback `0x10fb08`**. The
reject method produces application event `7` and reaches the START response
constructor with reason argument `0x13`.

One policy decision is replayed with an explicit state precondition. Delivering
the original queued message to a synthetic manager in state `13` executes the
real HSM lookup, inherits state `12`'s event-`22` row, selects action `23`, and
calls the installed rejection method. This establishes that selected rejection
route. It does not establish the manager's state for an arbitrary device START.

**A successful policy arbitration from a fresh `0x116` request through grant
selection remains open.** The request and grant replays are separate segments;
no fabricated event `6` is inserted to join them. Audio-work scheduling,
creation callback execution, stream start, and tracker setup/reset are also
outside this package. The result does not equate protocol START with an internal
resume operation or prove an entire host stop/start restart.

Primary evidence is in [bounded-proof.txt](bounded-proof.txt), with exact region
hashes and decoded state rows in [proof-spec.json](proof-spec.json). Executed
observations and declared boundaries are in [replay-results.json](replay-results.json).

## Evidence identity and reproduction

The private RKOF image is **2,546,848 bytes**, SHA-256:

```text
576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd
```

Addresses below are image-relative code/data offsets unless labeled RAM. The
bounded package pins **141 code regions / 4,544 bytes**, **94 data regions /
3,525 bytes**, **155 direct branches**, and **77 literal words**. The standard
library verifier passes. **18 original-instruction replay cases pass** using
Unicorn `2.1.4`; 1,087 reached firmware instruction addresses, excluding
substituted function/boundary entries, are covered by the source regions.

Use a private copy of that exact RKOF image:

```sh
python verify_start_policy.py --rkof /path/to/private/rkof.bin --out verification.json
python replay_start_policy.py /path/to/private/rkof.bin --output replay-results.json
```

The verifier requires only Python's standard library. The replay requires
Unicorn and must be run without `-O` or `-OO`, because assertions validate the
fixtures. The replay uses the Cortex-A15 emulation profile as an instruction
execution choice; this is not a physical CPU identification. It performs no
device or network operations.

## 1. Installed START callback and policy request

Initializer `0xe1ec4` has two paths. A nonzero argument installs an eight-slot
table at RAM `0x201175f8 + 0x20`; its `+0x0c` slot contains Thumb pointer
`0xa0169`. A zero argument clears the table's `0x20` bytes. Bootstrap
`0x99200..0x99242` calls the initializer and stores that table address in the
application object's first word. The application registry is RAM `0x20114570`,
member `+0x3c`.

Application event `5` still performs the previously established transition:
application state `+0x0a` changes `0 → 1`, the transaction label is saved at
context `+0x13`, and context halfword `+0x64` is cleared. The callback pointer
is then obtained from the installed policy table `+0x0c`.

The actual callback `0xa0168..0xa0198` loads the policy-manager object from
RAM `0x201148d4 + 0x38`, allocates a 16-byte message, and constructs:

| Message field | Value produced by the original instructions |
| --- | --- |
| `+0x00`, word | Vtable `0x22f3dc` |
| `+0x04`, halfword | Message ID `0x116` |
| `+0x06..+0x0b` | Six bytes copied from the application context's peer address |
| `+0x0c`, byte | Category `0` |
| `+0x0d`, byte | Flag `0` |

Helper `0x1cbac0` writes the message ID. Helper `0x1c8c8e` installs the
vtable and copies the peer bytes. Callback instructions `0xa018a..0xa018c`
clear the category/flag halfword. Helper `0x1ca574` obtains the queue from
RAM `0x200ce9d0 + 0x1c` and calls its virtual slot `+0x10`, passing the
published manager as recipient.

Bootstrap `0x1804b6..0x1804c8` constructs the manager at RAM `0x200ce9d0`
with descriptor `0x23403c`; `0x18062e` publishes the same object at the
registry member used by the callback. These are static bindings. The replay
uses synthetic runtime objects at those known registry locations and a queue
boundary that records the real message contents.

The enabled-table wire fixture reaches that queue with peer bytes
`02 04 06 08 0a 0c`, category `0`, flag `0`, application state `1`, and audio
state `0`. It emits event `5` and no event `6` or `7`. The disabled-table
fixture instead generates event `7` with event status `0x79` and reaches the
response constructor; it never queues the policy request. These observations
are bounded to the selected single endpoint and application state fixture.

## 2. A selected real rejection route

The manager descriptor `0x23403c` points to state records `0x233664`,
transition records `0x233904`, and action dispatcher `0xf1df4`. Transition
records contain three bytes in **`[action, event, target]`** order. The
message adapter `0x807d4` passes the message ID's low byte to the HSM, so
message `0x116` is event `22` decimal (`0x16`).

The relevant declarations include:

| Manager state | Relevant declaration | Scope |
| --- | --- | --- |
| `8` | Event `22` selects action `11`, target `12` | Static; full action and arbitration progression are not replayed |
| `12` | Event `22` selects action `23`, no transition (`255`) | Used by the selected rejection replay |
| `13` | Parent `12` | Allows the real HSM to inherit that event row |
| `16` | Event `85` selects action `40`, target `17` | Static construction branch discussed below |

Action `23` at `0xf2456` reads category byte `message + 0x0c`. Category `0`
selects `0xf2482`, loads provider interface `manager + 0x7c`, and reaches
`0xf3418`. That tail calls provider virtual slot `+0x10` with the peer pointer
`message + 6`.

The fixture first runs the original raw START segment to its queue boundary.
It then delivers that same message through `0x807d4`, with the manager state
explicitly set to `13` and the optional HSM observer absent. The original HSM
walks to parent state `12`, selects action `23`, and calls `0xe1810`. Application
events are `5, 7`, with no audio work. This is a genuine executed rejection
branch under a synthetic state precondition, not a reconstruction of the
manager state at startup or during a live session.

## 3. Installed grant and reject methods

Bootstrap `0x1804a0..0x1804dc` installs vtable `0x2327bc + 8 = 0x2327c4`
in the provider interface and stores that interface at `manager + 0x7c`.

| Provider slot | Installed function | Relevant behavior |
| --- | --- | --- |
| `+0x0c` | `0xe17f0` | Identity check, property-work submission, then completion API with boolean `1` |
| `+0x10` | `0xe1810` | Completion API with boolean `0` |

The grant method first calls `0x8fe1c(peer)`. That function evaluates a peer
query result against the pair `0x000f, 0x1200` and returns a boolean. The grant
method passes the boolean to `0x11233c`, which submits work operation `0x29`
with callback `0x112370`. Static inspection of that work callback shows a
property-byte update using mask `0x40`.

This boolean is not a ReceiveBuffer amount. It is not treated as a latency
value or a connection to tracker target configuration. The replay supplies
the two peer-query results at explicit service boundaries and executes the
original comparison and work-submission instructions. Both boolean outcomes
continue to the completion API. A submission return value of `0x85` is also
ignored by the grant wrapper: the fixture still reaches audio-create work.
The property work callback itself is not executed.

Both provider methods tail-call `0x78b08(peer, boolean)`. That API performs
the real peer-context lookup and requires application state byte `+0x0a == 1`.
A missing peer returns `0x78`; another application state returns `0x85`.
For a matching peer in state `1`, the API constructs application event `6`
when the boolean is nonzero and event `7` when it is zero.

The event-`7` handler `0x77e4e` requires the pending state and a saved transaction
other than `0xff`. It calls response constructor `0x515c4` with that transaction,
the endpoint handle, count `1`, and reason argument `0x13`. The replay stops at
the constructor entry; no packet transmission or completed protocol response
is claimed.

## 4. Event 6 to actual audio-create work

Event `6` enters `0x77e04`. It resolves the peer context, requires application
state `1` and saved transaction `!= 0xff`, then changes application state to
`2`. Audio-state byte `+0x5e` controls the next step:

| Input audio state | Observed continuation in the fixture |
| --- | --- |
| `0` or `4` | Set audio state to `1`, build configuration, submit create work |
| `1`, `2`, or `3` | Construct application error event `9`, status `0xf3e` |
| `5` | Construct application error event `9`, status `0xf41` |

These are intermediate states at the declared stopping boundaries. The event-9
handler is not executed and could make additional changes.

The accepted branch calls configuration builder `0x783b0`, which calls the
real endpoint getter `0x5168c`. Neither lookup nor configuration selection is
replaced by a successful-return stub. The builder scans eight-byte descriptor
records and accepts a record whose first byte is `7`, second byte is `0`, and
third byte matches the context codec byte `+0x1a`. No matching descriptor
returns `0xf4c`; an invalid endpoint association returns `0x78`. Both failures
reset the newly assigned audio state to `0` and construct error event `9`.

At `0x781ec..0x781fc`, the application invokes callback slot `+0x70` with:

| Argument | Source |
| --- | --- |
| `r0` | Context halfword `+0x5c` |
| `r1` | Pointer to the generated 20-byte configuration |
| `r2` | Pointer to context halfword `+0x60`, the stream-ID output location |

The application's audio callback table is copied from `0x238fc0` to
application `+0x5c`; table offset `+0x14` therefore supplies application slot
`+0x70`. Its installed function is **`0x10f598`**. That function submits work
operation **`0x11`** with callback **`0x10fb08`**. The fixture records both the
virtual API arguments and the resulting work arguments; they agree. Its
configuration bytes are:

```text
02 00 00 00 40 30 20 10 80 70 60 50 40 00 44 00 45 00 07 00
```

Those bytes contain synthetic context words `0x10203040`, `0x50607080`,
channel key `0x40`, media-field word `0x00450044`, and derived flag byte `7`.
They demonstrate copying and selection; unknown word semantics are not assigned
codec or timing meanings.

The invalid-transaction fixture is a useful distinction: event `6` is emitted,
but transaction `0xff` prevents create work. The outer completion API still
returns zero. A zero return from the grant wrapper alone therefore does not
prove that a stream was created or started.

## 5. Static grant-selection branch, not an executed approval

There is a concrete static route from manager action `40` toward grant.
Action `40` at `0xf21ce` uses the current candidate at manager `+0x2c`, obtains
a policy child, and calls constructor `0x9ee34`. The constructor binds provider
`manager + 0x7c`, copies the peer and supplied category/flag values, and uses
child descriptor `0x233650`.

That descriptor declares initial state `1`, whose entry action is `8`.
Child action `8` at `0xf1ad2` selects the category-`0` branch. It queries
whether the manager is in state `2` or one of its descendants. When that query
is false and child flag byte `+0x45 != 1`, the code at `0xf1d5a` calls provider
slot `+0x0c`, the installed grant method. Flag value `1` uses a different
provider slot `+0x14`.

This explains a real caller of the grant endpoint and pins its conditions.
It does not prove that the queued START request traverses the intervening
manager policy states to event `85`, action `40`, or this child entry. No
fixture silently initializes a successful policy decision and labels it a
completed arbitration.

## Replay boundaries and remaining work

The 18 cases cover enabled/disabled table initialization, the selected
manager-state rejection, both peer-identity boolean outcomes, a failed
property-work submission, direct grant/reject endpoints, missing peer,
application states `0/2`, invalid transaction, audio states `1..5`, codec
mismatch, and invalid endpoint association. Nominal audio state `0` is covered
by the grant cases.

The replay explicitly substitutes logging backends, successful message
allocation, application lock/unlock boundaries, and the two peer-query results.
It records asynchronous work operation `0x29` and returns the fixture's result
without scheduling its callback. It stops at policy queue submission,
audio-create work submission, response construction, or error-event dispatch,
as recorded per case. The selected manager-state fixture delivers one original
queued message explicitly and disables the optional observer.

The next unresolved connections are complete grant arbitration, execution of
audio-create callback `0x10fb08`, and the ensuing stream/tracker configuration
and start operations. Existing local tracker restart evidence remains a
separate segment until those calls are actually connected.
