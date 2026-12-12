# 9B47 AVDTP ingress: Start policy and selected stream stop paths

## Result and scope

The actual AVDTP signaling receive path is now connected to the audio
application callbacks. **A valid incoming Suspend command can request the
shared stream stop event `2`**, through audio work operation `0x17`, a
stream-list message `0x102`, and a separate shared-stream message `0x102`.
Incoming Close and Abort reach the same selected application cleanup path.
This is a connection from the protocol parser, beyond the earlier internal
method-name evidence.

The selected stop route requires a matching endpoint and application
context, the application's enabled guard, application state byte `+0x0a`
equal to `4`, and audio state byte `+0x5e` in `1..3`. Close additionally uses
the existing-media-channel branch in the replay. Other application states,
transport states and failure routes are not silently included in that claim.

**Incoming Start has a different boundary.** It becomes application event
`5`; application state `0` becomes `1`, the transaction label is saved, and
the code invokes a policy callback. This package reaches the actual
indirect-call site with a synthetic policy-table target. It does not
identify the installed policy implementation, synthesize approval, or
establish a direct Start-to-internal-resume mapping.

The replay uses synthetic three-byte signaling payloads and synthetic
runtime objects. It is not a recording from a device. Successful stop
fixtures end at audio-work submission before response completion; the
work callback and message delivery are then replayed as separate stages.
No acknowledgment sent on the wire, completed media-channel shutdown,
completed stream teardown, or tracker-reset timing is established by
those fixtures.

## Evidence identity

All firmware evidence is from the private RKOF image, length **2,546,848
bytes**, SHA-256:

```text
576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd
```

Addresses below are image-relative code/data offsets unless explicitly
labeled RAM. The package pins **91 code regions, 5,238 code bytes, 114
data regions, 1,422 data bytes, 205 direct branches and 99 literal words**.
`bounded-proof.txt` renders code and data separately; `proof-spec.json`
records the exact hashes and decoded state records.

The standard-library verifier passes. **76 Unicorn cases pass**, including
the original header parser, bounded reader, endpoint-to-handle conversion,
application-context linked-list lookup and installed callback bodies.
The Cortex-A15 Unicorn execution profile is an emulation choice, not a
claim about the physical CPU model.

## 1. Registered receive path and installed callbacks

Bluetooth SIG's [Assigned Numbers, section 2.5](https://www.bluetooth.com/wp-content/uploads/Files/Specification/HTML/Assigned_Numbers/out/en/index-en.html)
assigns PSM `0x0019` to AVDTP. The official
[AVDTP test suite, revision p22](https://files.bluetooth.com/wp-content/uploads/dlm_uploads/2025/02/AVDTP.TS_.p22.pdf)
identifies Start, Close, Suspend and Abort as signal IDs `0x07`, `0x08`,
`0x09` and `0x0a`. Those references supply the public protocol names; the
address and behavior mappings here come from the firmware evidence.

Bootstrap `0x993b2..0x993b6` passes PSM `0x19` and initializer `0x4f611`
to registration function `0x6847c`. The registration function validates
the PSM bit pattern and stores a halfword key and callback pointer in an
eight-byte table record. Initializer `0x4f610` installs receive callback
`0x4f645` at the supplied interface `+4`.

Receive function `0x4f644` tests packet-type bits `header & 0x0c`. Its
single-packet branch at `0x4f67c..0x4f68a` forwards the original channel
key, payload pointer and length to `0x4f838`. The latter reads the actual
header and signal bytes, obtains the transaction label from `header >> 4`,
and obtains message type from `header & 3`. For command type `0`, its TBB
at `0x4f8d4` selects the signal handler and calls it with:

| Register | Value at the signal-handler call |
| --- | --- |
| `r0` | Channel key from the receive callback |
| `r1` | Bounded reader, positioned after the two-byte signaling header |
| `r2` | Transaction label |
| `r3` | Message type |

Bootstrap also installs core callback table RAM `0x200029a4` at core
AVDTP-module `+0x0c`, at `0x993c8..0x993ca`. The module is obtained from
core registry RAM `0x20114380`, member `+0x60`. The DATA descriptor at
file offset `0x26dc60` maps runtime base `0x20000000` to file base
`0x260000`, with initialized length `0xdc28`; the table's bytes are
therefore at file offset `0x2629a4`.

| Wire command | Signal handler | Core callback slot | Installed callback | Incoming callback arguments |
| --- | --- | --- | --- | --- |
| Start `0x07` | `0x501b4` | `+0x30` | `0x76b04` | Transaction label, array of 16-bit handles, count |
| Close `0x08` | `0x50350` | `+0x28` | `0x76a48` | Transaction label, handle |
| Suspend `0x09` | `0x50488` | `+0x38` | `0x76c68` | Transaction label, array of 16-bit handles, count |
| Abort `0x0a` | `0x50698` | `+0x54` | `0x76f40` | Transaction label, handle |

The core handler extracts an endpoint identifier with `payload_byte >> 2`.
Lookup `0x50d58` matches both the endpoint identifier and channel key.
Function `0x4f0a8` converts the matching endpoint record to the internal
handle. Those lookups execute in the nominal replay; they are not replaced
by a successful-return stub.

The incoming Start handler requires endpoint state byte `+0x52 == 3`;
Suspend requires `+0x52 == 4`. Close accepts `3` or `4` and sets it to `5`
on the selected existing-channel branch. Abort sets a matching endpoint's
state to `6` before invoking its incoming callback. The successful Suspend
fixture stops while its core endpoint state still equals `4`, before
the callback's response path. This package does not equate that observed
intermediate state with the state after protocol completion.

## 2. Selected Suspend, Close and Abort cleanup

Incoming Suspend callback `0x76c68` checks application enable field RAM
`0x200523f8 + 0x18`, resolves a handle through `0x772e8`, then calls
`0x77ab8(context, 0, 0)`. The scope here is a single endpoint. The callback's
behavior for arbitrary multi-endpoint input is not generalized from that
fixture.

Incoming Close callback `0x76a48` and Abort callback `0x76f40` perform the
same enable check and context lookup. Each reaches helper `0x1cf84e`,
which clears context bytes `+0x1b` and `+0x62`, then calls the same
`0x77ab8(context, 0, 0)` cleanup routine.

For application state byte `+0x0a == 4`, cleanup `0x77ab8` takes the
`0x77b18` branch, sets that state byte to `0`, and calls `0x77bd4`.
The latter checks audio state `+0x5e`. Values `1`, `2` and `3` become `4`
and invoke the application module's callback at `+0x7c`, with the stream
identifier from context halfword `+0x60`. Audio states `0` and `4` do not
submit another stop request on this branch.

This application callback table is separate from the core AVDTP callback
table. Flash table `0x238fc0` is copied into application module `+0x5c`
at `0x111bf6..0x111bfe`, using registry RAM `0x20114570`, member `+0x3c`.
Table `+0x20` therefore becomes module `+0x7c` and contains `0x10f625`.
Function `0x10f624` packs the 16-bit stream identifier and submits:

| Audio-work field | Observed value |
| --- | --- |
| Work operation | `0x17` |
| Callback | `0x10f9fc` |
| Payload | Stream identifier, 16 bits |

`0x17` in this table is an internal audio-work selector. It is neither the
AVDTP signal number nor an AACP opcode.

The successful original-instruction examples use transaction labels
`0`, `1`, `7` and `15`. For label `7`, endpoint identifier `0x0b`, channel
key `0x40` and internal handle `1`:

| Synthetic signaling payload | Observed boundary |
| --- | --- |
| `70 08 2c` | Close callback; audio work `0x17`, callback `0x10f9fc` |
| `70 09 2c` | Suspend callback; audio work `0x17`, callback `0x10f9fc` |
| `70 0a 2c` | Abort callback; audio work `0x17`, callback `0x10f9fc` |

These are AVDTP signaling payloads supplied to the recovered receive
function. They are not complete L2CAP frames or instructions to transmit
anything to a device.

## 3. Work callback, stream-list event and shared-stream event

The work callback `0x10f9fc` reads the stream identifier and invokes
stream-list virtual `+0x1c`. Bootstrap installs stream-list vtable
`0x238268` at RAM object `0x20074bc0`; the selected slot is `0x105570`.
The method finds the stream in the object's linked list and posts
**message `0x102` to the stream-list object**, with the identifier at
message `+6`. An unknown identifier returns without posting this message.

The common message adapter at `0x807d4` passes the low byte of message
`+4` to the HSM. Stream-list descriptor `0x23b330` points to state table
`0x23b31c`, transition table `0x23b324`, and action dispatcher `0x1161ac`.
Its sole state declares row `(action=2, event=2, destination=0xff)`.

Action `2`, at `0x116264`, looks the stream up again and calls stream
virtual `+0x48`. For the installed A2DP stream class, vtable `0x237d6c`,
this is `0x103afe`. It optionally invokes an operation on a non-null child
at stream `+0xe0`, then calls shared base method `0x104190`. The replay's
child pointer is null; that optional child side effect is not executed.

Base method `0x104190` allocates and posts **another message `0x102`, this
time addressed to the shared stream**. It then has a notification tail.
The segmented replay stops at this second queue boundary, before that tail.
The two `0x102` messages have distinct receivers; the list request's stream
identifier is not a shared-stream state number.

## 4. Which shared-stream transition receives that event?

Shared-stream descriptor `0x23b308`, state table `0x23b0dc`, transition
table `0x23b224` and action dispatcher `0x115e84` are the same installed
structures used in the earlier lifecycle evidence. The new incoming
message selects **event `2`**. Selected exact table consequences are:

| Starting shared-stream state | Event `2` consequence |
| --- | --- |
| `0`, `2`, `3`, `4`, `6`, `7`, `10`, `11`, `14`, `17`, `18` | State `40` |
| `5` | State `39`, the already identified late sync-stop entry |
| `8`, `9` | State `9` |
| `12`, `13` | State `13` |
| `15`, `16` | State `16` |
| `19`, `20` | State `20` |
| `21` | State `33` |
| `22`, `23` | State `23` |
| `24..28` | Transition action `5`, destination `27`, via state `24` |
| `1`, `29..40` | No matching event-`2` row in their ancestry |

These are table consequences for synthetic starting states, not a claim
that each is externally reachable at Suspend time. The original HSM
executes in all 41 cases, but its shared-stream actions are replaced with
recorders so that table behavior is isolated from asynchronous work.

State `24` contains `(5, 2, 27)`. State `27` waits for event `29` or `30`;
either row targets teardown parent `29`, whose default child is state
`30`. Separate original-HSM cases verify that descent. The prior lifecycle
evidence places the quality snapshot and eventual sync stop later in this
teardown branch, with sync-stop action `38` on entry to shared-stream
state `39`. This package does not skip the intervening completion events
or assert that a queue submission has already disabled the tracker.

The earlier internal synchronization pause/resume paths use different
actions and clock-manager methods. The recovered selected AVDTP Suspend
ingress requests shared-stream stop; the evidence does not justify naming
an arbitrary player Pause button, an AACP control, a Game Mode change, or
every interruption as that same wire command.

## 5. Start's exact remaining boundary

Start callback `0x76b04` accepts the nominal single-handle case, clears
context halfword `+0x64`, builds application event `5`, and calls event
dispatcher `0x77c2c`. Event `5` selects `0x77c80`. With application state
`0`, code at `0x7802a` stores state `1`, saves the received transaction
label at context `+0x13`, and invokes a callback from:

```text
application module = [RAM 0x20114570 + 0x3c]
policy table       = [application module + 0]
callback           = [policy table + 0x0c]
arguments          = (application context, [application module + 4])
```

The nominal replay uses a synthetic non-null callback target and stops
there. The observed `70 07 2c` payload reaches this boundary with
transaction label `7`, application state `1`, and audio state `0`.

Static continuation evidence identifies application event `6` at
`0x77e04`. Its selected state/transaction/audio-state gates lead through
configuration preparation to `0x781ec..0x781fc`, which calls application
module `+0x70` with device identifier, prepared configuration pointer and
the output stream-identifier address. The copied audio table binds that
slot to `0x10f598`, the A2DP create API. **The caller that authorizes and
delivers event `6` remains the next unresolved Start boundary.** Neither
that delivery nor the policy decision is replayed here.

## Reproduction and bounded substitutions

From this directory, with the private image available:

```bash
python3 verify_avdtp_ingress.py --rkof /path/to/rkof.bin --out verification.json
python3 replay_avdtp_ingress.py /path/to/rkof.bin --output replay-results.json
```

The first command requires only Python's standard library. The second
requires Unicorn; the checked run uses version `2.1.4`. Full image hashes
are checked before either script proceeds.

The 76 cases comprise 30 receive-path cases, two audio-work callback
cases, one original stream-list HSM dispatch, 41 shared-stream event-`2`
table cases, and two state-`27` completion table cases. Receive cases cover
the four commands and selected labels, audio-state gates, invalid endpoint
states, an unknown endpoint, empty Start/Suspend payloads and the disabled
application guard. They do not form a protocol conformance or fuzzing suite.

Logging backends and successful message allocation are substituted.
Message queues are recorded, and asynchronous stages are invoked
separately. Endpoint/channel tables and the application list are synthetic
but their recovered lookup instructions execute. The work queue's
submission implementation, full transport/channel establishment,
fragment reassembly, wire response transmission, media-channel shutdown
and production scheduler ordering are outside the replay.

The HSM observer at object `+8` / engine `+4` is zero in the fixtures.
Original code may call it before a handled action
(`0x7f0ac..0x7f0ce`) and for an unhandled event
(`0x7f11a..0x7f136`). Production observer side effects are not replayed.
Shared-stream table cases record action invocations without executing
their bodies, so their state changes must not be presented as complete
device teardown runs.

## Deliverable allowlist

The bounded package consists only of:

- `FINDINGS.md`
- `bounded-proof.txt`
- `proof-spec.json`
- `verify_avdtp_ingress.py`
- `verification.json`
- `replay_avdtp_ingress.py`
- `replay-results.json`
- `MANIFEST.json`

Exploratory files and the local evidence builder are excluded. The private
firmware image, dependencies and raw full-image disassembly are excluded.
