# 9B47 stream-to-clock lifecycle: start/stop and internal pause/resume

## Result

The firmware has a closed, installed route from the shared audio-stream state
machine, through the A2DP synchronization object, into the clock-tracker
implementation. That route uses **different requests for tracker disable and
tracker pause**. The distinction is present in the callers and state tables,
not inferred from the names of DSP properties.

The new upper-layer closure is:

| Layer | Start / enable | Stop / disable | Internal pause / resume |
| --- | --- | --- | --- |
| Shared stream | State `5`, entry action `14`, invokes sync `+0x0c` | Late teardown state `39`, entry action `38`, invokes sync `+0x14` | No host/UI pause equivalence established here |
| Installed A2DP sync | Method `0x1021a4` posts message `0x100` | Method `0x102204` posts message `0x101` | State `19` entry/exit actions `32`/`33`; state `66` entry/exit actions `44`/`45` |
| Sync → clock manager | Actions `27` and `50` invoke manager `+0x1c`, with request type `0` or `1` | Action `42` invokes manager `+0x20` with a saved request handle | Manager `+0x14` / `+0x18` |
| Clock-manager messages | `0x100` | `0x101` | `0x107` / `0x108` |
| Installed implementation | `0x10af1c` | `0x10af84` | `0x10ae1c` / `0x10ae9c` |

The pause/resume pair is used on **entry to and exit from internal
synchronization states**. It is not a recovered translation of an AVDTP
Suspend or player Pause command. This is a material boundary: the existence
of firmware methods called pause/resume cannot establish what happens when
the user pauses music.

The companion tracker-lifecycle analysis owns the downstream implementation
methods and their LRS operations. This package stops at those exact method
boundaries. It does not equate any tracker state with a DSP graph node's
`prme` state.

## Source and verification

Image: supplied AirPods Pro 3 9B47 `rkof.bin`, 2,546,848 bytes, SHA-256:

```text
576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd
```

Code and table addresses are image-relative addresses/file offsets. Runtime
object addresses are explicitly identified as RAM. `proof-spec.json` pins
46 code regions and 76 data/table regions; `bounded-proof.txt` renders the
selected bytes, disassembly, and 41 decoded state records. The independent
standard-library verifier checks these regions, 53 direct branches, the
installed table pointers, selected virtual slots, and the relevant action
and transition-table entries.

Eleven bounded Unicorn cases execute original Thumb instructions with
synthetic objects carrying the firmware's vtables. Message allocation and
the asynchronous queue are explicitly substituted; implementation methods
are recorded at entry, without executing the downstream tracker. No device
commands are sent.

## 1. Installed object identities and the factory's exact scope

The A2DP stream class reports stream type `2` at `0x103ae0`. Factory
`0x1061ac` calls the stream-type virtual slot `+0x14` through helper
`0x1cd372`; entry `2` of its halfword branch table at `0x1061cc` targets
`0x106420`. This factory branch then distinguishes the stream byte at
`+0xc0`. The branch for value **`1`** reaches `0x106a90` and installs the
sync object examined here. This package does not assign that byte a codec
name or prove that every A2DP codec uses the same sync implementation.

The installation is explicit:

| Item | Installation evidence |
| --- | --- |
| Sync state-machine descriptor `0x23a394` | `0x106ae4` loads the descriptor and `0x106ae8` calls `0x10210c` |
| Sync vtable `0x237a88` | Literal `0x106c70 = 0x237a80`; `0x106af6` adds eight and `0x106af8` stores it |
| Associated stream at sync `+0x9c` | Store at `0x106b52` |
| Clock-manager pointer at sync `+0x88` | `0x106b74` loads RAM `0x200742e8`, then `0x106b76` stores it |
| Sync attached to stream `+0x48` | Factory `0x106bc4` passes the sync object as argument `r3` to `0x10493c`; `0x104942` stores it |

Descriptor `0x23a394` contains state table `0x239bb8`, transition table
`0x23a058`, and Thumb callback pointer `0x1147f1`. The class-table slot
`+0x10` points at `0x1021d0`, whose assertion references source filename
`stream_sync_a2dp.cpp` through literal `0x102200`.

Bootstrap constructs the clock manager at RAM **`0x200742e8`**, with
vtable **`0x2373f8`** and descriptor **`0x23954c`**, in the block
`0x11066a..0x1106a6`. Descriptor fields are:

| Field | Pointer |
| --- | --- |
| State table | `0x2394bc` |
| Transition table | `0x239504` |
| Action dispatcher | `0x113a94` Thumb |

The manager's implementation pointer at `+0x40` is RAM
**`0x2011598c`**, stored at `0x110698`. Earlier in the same bootstrap,
`0x1104da..0x1104ea` installs vtable **`0x238b48`** at that object and
stores its backing context at `+4`. The raw clock-kind field at `+8` is
initialized to **`1`** at `0x1104de`, using the one set at `0x1104ba`.
That is an initialization fact, not proof that the field cannot later
change or that Game Mode selects a particular clock profile.

## 2. Shared-stream start and late teardown invoke different sync methods

The previously established shared stream descriptor is `0x23b308`, with
state table `0x23b0dc`, transition table `0x23b224`, and action dispatcher
`0x115e84`. This pass extends the already documented teardown snapshot
and completion route; it does not reclassify those report events.

State `5` enters action `14`. The action halfword table at `0x115e96`
resolves it to `0x115fb4`, which obtains stream `+0x48`, loads sync
virtual method `+0x0c`, and invokes it. Installed slot `0x237a94` points
to **`0x1021a4`**. That method allocates a message and, through helper
`0x1c9ff4`, stores **`0x100` at message `+4`** before queuing it to the
sync object.

State `39`, in the shared stream's teardown branch, enters action `38`.
The same action table resolves it to `0x116120`, which obtains stream
`+0x48` and invokes sync virtual method **`+0x14`**. Installed slot
`0x237a9c` points to **`0x102204`**. Helper `0x1ca152` constructs message
**`0x101`**, which is queued to the sync object.

These are internal message numbers. The shared state-machine message
adapter dispatches their low byte, so they become sync events `0` and
`1`. They are not AACP opcodes or AVDTP signal identifiers.

The ordering is narrower than "a pause resets the tracker": the sync
stop request is a **late action of the identified full stream-teardown
branch**. No mapping from an ordinary player's Pause button to entry into
that branch has been proved.

## 3. Sync actions choose enable, disable, or paired pause/resume

Sync action `27` resolves to `0x114c14`. It obtains the clock manager
from sync `+0x88`, reads a provider byte through sync `+0x84`, and invokes
manager slot `+0x1c` with **request type `0`**. Action `50` resolves to
`0x114c7a`; it reads the corresponding byte through sync `+0x80` and uses
**request type `1`**. Helper `0x1d0658` performs the provider-byte load
at provider `+0x30` and resolves the manager method. Both paths save the
returned request handle to sync **`+0xb0`**.

The companion selector evidence establishes that clock request type `0`
later supplies LRS path selector `1`, while request type `1` supplies
selector `2`. Only the former has the already established source-tracker
configuration delivery. This package retains that distinction.

Sync action `42`, at `0x114c24`, first requires a non-null decoder pointer
at the associated stream's `+0x40`. It loads the saved handle from sync
`+0xb0` and invokes manager **`+0x20`**, the disable-request method. The
selected state-table records show this action on entry to sync states
`45`, `82`, `105`, `113`, and `131`.

A small concrete stop edge is closed without assuming the whole machine's
asynchronous reachability: sync state `10` has transition
`(0xff, 1, 45)`. Thus **a stop event delivered while that state is active
enters the disable action**. State `45` then waits for event `24` before
moving to state `46`. More complicated stop paths exist in the table;
this evidence does not assert that every synthetic or real state will
converge identically under missing callbacks or errors.

The paired pause/resume actions are different:

| Sync state | Entry action | Exit action | Verified clock-manager calls |
| --- | ---: | ---: | --- |
| `19` | `32` | `33` | `+0x14` on entry, `+0x18` on exit |
| `66` | `44` | `45` | The same methods, with an additional sync flag/child operation |

For state `19`, actions `32`/`33` resolve to `0x1148e2`/`0x1148da`.
Helper `0x1cde4c` loads sync `+0x88`; the actions select manager virtual
slots `+0x14`/`+0x18`. State `66` additionally writes sync byte `+0x4d`
on entry and calls `0x107c7c` after the resume request on exit. Neither
pair calls the full disable method at manager `+0x20`.

These internal synchronization states can be entered or exited by their
own event flow. Their names and use must not be broadened into a claim
that every playback interruption is a clock-tracker pause.

## 4. The clock manager preserves the distinction through installed calls

The relevant installed manager and implementation slots are:

| Operation | Manager slot | Request method | Message | Implementation slot | Implementation entry |
| --- | ---: | --- | --- | ---: | --- |
| Enable | `+0x1c` | `0xfe26c` | `0x100` | `+0x10` | `0x10af1c` |
| Disable | `+0x20` | `0xfe2a4` | `0x101` | `+0x14` | `0x10af84` |
| Pause | `+0x14` | `0xfe214` | `0x107` | `+8` | `0x10ae1c` |
| Resume | `+0x18` | `0xfe240` | `0x108` | `+0x0c` | `0x10ae9c` |

Enable allocates a request generation from the manager's byte at `+0x46`,
places the request type at message `+8`, the provider byte at `+0x0c`, and
the generation at `+0x0e`. Manager action `0` copies that generation to
manager `+0x48` and invokes implementation `+0x10`. It passes
`&manager[0x44]` for the backend handle, the provider byte in `r2`, and
request type in `r3`.

Disable method `0xfe2a4` first compares the supplied generation with
manager `u16 +0x48`; mismatch takes the assertion path. Thus the saved
sync handle matters: this is not an unscoped global "reset" message.
The manager's active-state records `4` and `5` both contain
`(9, 1, 6)`. Action `9` invokes implementation `+0x14`, again with the
backend-handle pointer at manager `+0x44`.

For pause, state `4` contains **`(10, 7, 5)`**. Action `10` resolves to
`0x113b8e`, obtains the backend handle's current `u16` value, and invokes
implementation **`+8`**. For resume, state `5` contains
**`(11, 8, 4)`**; action `11` resolves to `0x113b86` and invokes
implementation **`+0x0c`**. Pause and resume therefore preserve the
same clock-manager active branch and use separate implementation methods
from disable.

The source-backed inference is limited but useful: the firmware is capable
of suspending and resuming clock tracking without taking the same upper
route as full tracker disable. Which route a particular host action takes
still needs the host ingress or a live event trace.

## 5. Replay coverage and practical limits

`replay_stream_lifecycle.py` executes the following original paths:

| Cases | Execution scope | Checked result |
| --- | --- | --- |
| `2` | Shared stream dispatcher/action and installed sync method | Messages `0x100` and `0x101`, recipient is the sync object |
| `5` | A2DP sync dispatcher/action and installed manager request method | Messages `0x100`, `0x101`, `0x107`, `0x108`; enable payload and returned generation |
| `4` | Clock-manager dispatcher/action | Correct installed implementation entry and arguments for enable, disable, pause, resume |

The synthetic queue records the destination and request bytes, then returns
success. Allocation returns one controlled message buffer. The firmware's
message-building helpers and virtual lookups execute unchanged. The replay
does not drive the complete state engine, OS worker queues, asynchronous
completion callbacks, or live Bluetooth traffic.

This establishes a more precise investigation plan, not an Android or
Linux audio fix. The open boundaries are:

- The ordinary AVDTP Start/Suspend/Stop ingress is not identified in this
  package. No packet fields or host commands are added to the protocol.
- AVRCP Pause, a player's UI pause, local codec starvation, a buffering
  interruption, and full stream teardown are not proved equivalent.
- The effect of Game Mode or a ReceiveBuffer change on the choice of these
  paths remains unclosed.
- The paired tracker pause/resume paths are not DSP-node state `prme`.
- The new result does not guarantee audible recovery on resume or show
  that any particular user-observed glitch was caused by this path.

To reproduce, substitute the path to the private pinned image:

```sh
python3 verify_stream_lifecycle.py --rkof /path/to/rkof.bin
python3 replay_stream_lifecycle.py --rkof /path/to/rkof.bin
```

The verifier requires only Python's standard library. The replay requires
Unicorn 2.x. The committed bounded disassembly was rendered with Capstone 5;
the verifier checks its selected source regions against the pinned image.
