# Clock notifications through the selected A2DP subscriber and shared teardown

## Result

The installed A2DP synchronization subscriber translates clock namespace
`0x4354`, code `7`, into **sync event 24**, provided the notification's
generation matches sync `+0xb0`. In the selected waiting state `45`, that event
advances the sync machine to `46` and requests release of its BT-clock client.
It does not retry the failed tracker cancellation at this stage.

A connected, controlled execution now continues the earlier cancellation-error
fixture through the original broker, subscriber and state engines. With another
BT-clock client still active, the selected client release completes locally;
the sync machine reaches `109`, the shared stream reaches terminal state `40`,
and the stream emits namespace `0x5354`, code `5` (ST5). **The underlying
source tracker remains `updt`, with zero scheduling words and unchanged checked PI fields.**
The upper teardown notification therefore still does not establish that the
lower cancellation succeeded.

Two limits materially qualify this result. A last-BT-client fixture waits for
additional BT backend work instead of immediately reaching ST5. Clock code `6`
also has a different use in another sync state: event `30` in state `91` enters
`89` and queues a **new type-1 clock-enable request**. That is a demonstrated
context-dependent request, not proof of repairing the failed source-tracker
cancellation. Its lower enable implementation is outside this replay.

The broker contains only the selected A2DP listener in these fixtures. Other
production subscribers, downstream observer implementations, ST5 consumers,
and live asynchronous ordering remain outside the result. The supplied waiting
states are source-compatible synthetic starts; the replay does not establish
their concurrent production reachability or an acoustic recovery outcome.

## Source, verification and execution

The private input is the same 9B47 `rkof.bin`: **2,546,848 bytes**, SHA-256:

```text
576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd
```

Addresses below are image-relative code/data offsets unless marked RAM.
The source verifier checks **84 code regions, 25 data regions, 6,260 selected
bytes, 47 words and 85 direct branches**. It independently decodes 9 clock,
148 sync, 20 BT-clock and 41 shared-stream state records, and verifies the
selected action targets and notification routes.

The new replay imports the earlier lifecycle `replay_lifecycle.py` and
`replay_routing.py`, with their exact hashes recorded in `proof-spec.json`.
It preserves their controlled tracker, reader, PLL, scheduler and graph
boundaries. Five new sequences pass. The original source instructions are not
patched, and no device requests are sent.

## 1. The clock notification is a synchronous broker dispatch

Clock API `0xfe334` builds a small notification containing namespace `0x4354`,
the code as a word at payload `+4`, and the saved request generation as a
halfword at `+8`. The inspected payload does not carry the earlier cancellation
error. It obtains the broker through the clock's embedded publisher at
manager `+0x30` and calls the broker's first virtual method.

The installed broker table is `0x22e4e4`:

| Slot | Installed implementation | Behavior |
| --- | --- | --- |
| `+0` | `0x80464` | Publish to matching listeners |
| `+4` | `0x804b4` | Add a namespace to a listener's subscription mask |

Publisher constructor `0x80538` records its namespace and obtains a bit in the
broker's namespace table. Subscription uses the same lookup at `0x804d4`.
The publisher and listener masks are 64 bits. Publication verifies that the
payload's namespace matches the publisher's namespace, walks the linked list,
and calls listener virtual `+8` when the masks intersect. It filters by
namespace, not by notification code. The listener itself interprets code `7`
or `6`.

Thus `0xfe334` does not itself enqueue a generic notification. It invokes the
matching listener synchronously; that listener can subsequently enqueue a
message. The queue boundary used later in this package is the listener's
ordinary active-object queue.

Clock bootstrap takes broker RAM **`0x20074200`**, previously stored in
bootstrap stack `+0x74`, and constructs its `0x4354` publisher at
`0x11067c..0x110690`. The source loads and stores are pinned separately from
the synthetic replay setup.

## 2. The selected factory installs and registers the A2DP listener

This continues the exact selected A2DP factory branch already identified by
the lifecycle package. It does not claim that every stream type or every A2DP
configuration uses this implementation.

| Binding | Source |
| --- | --- |
| Sync descriptor `0x23a394` and class table `0x237a88` | `0x106ae4..0x106af8` |
| Embedded listener at sync `+0x60` | `0x106b08..0x106b1a` |
| Listener table `0x237ad4` | Literal `0x106c78 = 0x237acc`, plus eight |
| Listener owner at listener `+0x18` = sync `+0x78` | `0x106b0a` |
| Link into broker RAM `0x20074200` | `0x106afc..0x106b1a` |
| Subscribe to clock namespace `0x4354` | `0x106b28..0x106b2c` calls `0x1cb1b0` |
| Installed listener `+8` | Word `0x237adc = 0x1024dd`, selecting `0x1024dc` |

The replay executes the original factory registration fragment
`0x106aec..0x106b30`, including the list links and namespace subscriptions.
It also executes the original broker and publisher constructors. Namespace-bit
positions are allocated within this fixture; their numeric positions are not
claimed to match a live boot's registration order.

The listener's clock branch at `0x10254c` selects these two paths:

| Clock code | Generation gate | Queued sync message |
| --- | --- | --- |
| `7` | Payload `u16 +8` must equal sync `u16 +0xb0` | `0x118`, low-byte event **24** |
| `6` | No generation comparison on this branch | `0x11e`, low-byte event **30** |

Code `7` reaches `0x1026aa` and then the generation comparison at
`0x1026ae..0x1026b4`. Code `6` reaches `0x1026a4` and bypasses that comparison.
The real message allocator is a controlled success boundary, but original
instructions construct the event bytes, select the queue method and post the
message. A wrong-generation code-7 case produces no queued sync message.

## 3. Clock completion now executes both its transition action and entry action

The earlier installed-callback package drove clock actions separately. This
extension instead delivers `0x105` and `0x109` through original message adapter
`0x807d4` and hierarchical state engine `0x7efee`:

| Starting clock state / event | Original route |
| --- | --- |
| State `6`, event `5` | Inherit parent `1`; action `6` queues `0x109` |
| State `6`, event `9` | Action `12` emits clock code `7`; transition to state `0` |
| Enter state `0` for event `9` | Entry action `19` invalidates backend handle `+0x44` with `0xffff` and emits code `6` |

For this actual event-driven transition, entry action `19` receives event
register `r3 = 9`, so its `r3 != 0xff` condition is satisfied. Both notifications
execute through the actual broker and installed A2DP listener. The fixture
records `0x118` followed by `0x11e`; it later chooses their delivery order
explicitly. This closes the earlier static-only state-zero entry observation.

The optional engine callback is populated with its source-installed wrapper:
clock and sync use `0x807ff`, BT clock uses `0xfdb95`, and shared stream uses
`0x1047bd`. These wrappers execute. Their downstream interface at object
`+0x24`, virtual `+0xc`, is a recording success stub. The shared-stream wrapper
also has event-specific payload handling in its original code; it is not
replaced with the generic wrapper. Production effects beyond this observer
interface are still not covered.

## 4. Selected code-7 continuation releases the BT-clock client

In sync state `45`, event `24` has row `(255,24,46)`. State `46` enters action
`43`, resolved to `0x114920`. The action loads sync handle `+0xae` and provider
pointer `+0x84`, then calls the provider's virtual `+0x1c`.

The selected factory binds that provider to RAM **`0x20074840`**. Bootstrap
constructs it through `0xfdad4`, installing the `bt_clock.cpp` class table
`0x237308`. Its slot `+0x1c` is **`0xfda60`**, which constructs message
`0x102`, placing the client handle at message `+6`, and queues it to the
BT-clock object.

The connected fixture supplies BT-clock state `9`. In that state, event `2`
selects action `7` without replacing the state. Original action code
`0x1136e0` marks the matching client pending in its session list, then counts
the remaining active clients:

| Session-list condition | Executed result |
| --- | --- |
| Another active client remains | `0xfdf66` removes a pending client and returns its handle; namespace `0x4243`, code `1`, is emitted for that handle |
| No other active client remains | Message `0x105` is queued to the BT-clock machine; the requested client remains pending |

The first condition permits a locally completed client release without
executing the last-client backend shutdown. In the second fixture, the replay
ends with that BT message queued. Static tables show its next event `5` route
from state `9` to `11`, whose entry action `26` reaches the BT backend. That
next queue delivery, backend call and physical clock behavior are not executed.

The session list has the constructor-backed layout at BT object `+0x60`,
four bytes per entry, with capacity at `+0x74`. The replay supplies three
slots, one selected handle `0x2222`, and either another active handle `0x3333`
or an empty slot. These are synthetic handles and client-lifetime assumptions.

## 5. BT completion reaches the shared stream's ST5 boundary

The same A2DP listener also subscribes to namespace `0x4243`. It accepts a
notification handle matching sync `+0xae` or `+0xac`; code `1` queues
**`0x117`, event 23**, to the sync machine.

The selected continuation is now executed through the original state engines:

| Stage | Original transition / call |
| --- | --- |
| Sync `46`, event `23` | Enter sync state `109` |
| Sync `109`, entry action `55` | Invoke associated stream virtual `+0x5c` |
| Installed A2DP stream `+0x5c` | `0x10425c` builds stream message `0x126` |
| Shared stream `39`, event `38` | Enter terminal shared state `40` |
| Shared `40`, entry action `39` | Invoke stream virtual `+0x7c → 0x104390` |
| Stream completion method | Call `0x1044b4` with namespace `0x5354`, code `5`, and stream ID |

This joins the selected clock-completion route to the ST5 boundary previously
documented by the audio-trigger package. It does not execute the later ST5
subscribers, app forwarding, audio-link report action or quality exporter.

The successful-cancel and injected-error sequences have the same upper
notifications and shared terminal state. Their source trackers differ:

| Observation | Lower cancel succeeds | Lower cancel returns `0xe00002bc` |
| --- | --- | --- |
| Tracker after lower operation | `idle` | `updt` |
| Scheduling words | Four zero words | Four zero words |
| Error records | None | `Tracker.cpp:896` and `HeadsetLRSClientManager.cpp:499` |
| Clock notifications | Codes `7`, then `6` | Codes `7`, then `6` |
| Selected BT release, another client present | Code `1` | Code `1` |
| Shared stream completion | State `40`, ST5 | State `40`, ST5 |
| Tracker after all selected deliveries | Still `idle` | Still `updt` |

The replay checks that the tracker snapshot stays identical to its post-lower-
operation snapshot throughout this new continuation. It also checks exactly
one scheduler cancellation call, and no actual tracker stop or PI initialization
in the failure sequence. The installed subscriber route does not repair that
local failure before ST5 under these controls.

## 6. Code `6` can request enable in a different waiting state

The complete selected sync table has eight event-24 handlers:

```text
45 → 46    82 → 83    105 → 107    106 → 108
113 → 115  114 → 116  131 → 133    132 → 134
```

Those destinations have different entry actions. The detailed teardown replay
above covers `45 → 46`; it is not an all-starting-states teardown proof.

The table has exactly one event-30 handler: **`91 → 89`**. State `89` enters
action `50`, which invokes clock enable with request type **1**, using the
provider byte from sync `+0x80`. The installed enable builder `0xfe26c` allocates
a new request generation, saves it back to sync `+0xb0`, and queues clock
message `0x100`.

The dedicated fixture supplies sync `91`, clock `0`, provider byte `0xa0`, and
next generation `2`. Code `6` produces the type-1 enable message even when its
notification generation differs from the sync object's saved generation.
That new clock request is recorded but not delivered. The earlier lifecycle
selector evidence distinguishes type `1` from the source-tracker type `0`
setup used by the failure fixture, so this must not be described as a proven
retry or reset of that failed source path.

In the selected teardown sequence, code `6` is delivered in state `46` and is
unhandled; state `46` remains unchanged. This state dependence rules out the
broader claim that clock code `6` always repairs a cancellation or is always
inert.

## 7. Other subscribers and remaining scope

This is a selected installed-subscriber closure, not an exhaustive audit of
every object that can subscribe to this namespace. Source inspection also
identifies secondary listener families. The secondary-clock calibration
listener at `0x1014a0` rejects clock codes above `5`, so codes `6` and `7` return
on that inspected branch. The automation listener forwards the namespace and
code to `0xfd622`; that method calls its configured downstream target only
when owner byte `+0x38` equals `1`. That target is not executed here. The other
dynamic sync implementations and any runtime subscriber replacement also
remain outside these fixtures.

Consequently this pass establishes that the selected A2DP/shared-stream route
can announce teardown while the controlled tracker failure remains. It does
not establish that every production listener is inert, that a later start
cannot initialize the tracker, or that the device eventually retains this
state. The pending last-client BT operation, observer implementations and ST5
consumers are concrete next boundaries.

## Reproduction and explicit controls

The verifier requires Python's standard library. The replay additionally needs
Unicorn 2.x and the pinned lifecycle baseline files:

```sh
python3 verify_source.py --rkof /path/to/private/rkof.bin \
  --lifecycle-dir /path/to/audio-lifecycle-20261211/tracker \
  --out verification.json
python3 replay_clock_subscribers.py --rkof /path/to/private/rkof.bin \
  --lifecycle-dir /path/to/audio-lifecycle-20261211/tracker \
  --out replay-results.json
```

The five cases are the two success/error sequences with another BT client,
the cancellation-error sequence with the last BT client, wrong-generation
code `7`, and code `6` in waiting sync state `91`. The complete teardown
sequences contain **seven explicitly driven queue deliveries**; the last-client
sequence contains five, and the isolated code-6 case one.

The lower operation starts from a supplied dequeued disable record. Clock
state `6`, sync `45`, shared stream `39` and BT clock `9` are seeded; the earlier
requests that put those objects into their waiting states are not replayed.
The prior reader, scheduler-cancel, ordinary PLL, graph, timestamp, lock and
raw-register boundaries remain controlled. New controls are successful message
allocation, selected queue delivery, the downstream observer interface,
bounded `%s` formatting for the installed error recorder, and diagnostic-only
formatting skips. Queue receipt records include recipient and message bytes.

The actual error recorder, lower completion callbacks, clock action and entry
logic, broker mask filtering, selected listener, message builders, virtual
lookups, state-table inheritance, state transitions and tested BT session-list
operations execute unchanged. No OS concurrency, whole boot, device commands,
radio transport, PLL settling or audible output is simulated.

Integrate only `FINDINGS.md`, `bounded-proof.txt`, `proof-spec.json`,
`verify_source.py`, `verification.json`, `replay_clock_subscribers.py` and
`replay-results.json`. Scratch generators, inspectors and complete firmware
are excluded.
