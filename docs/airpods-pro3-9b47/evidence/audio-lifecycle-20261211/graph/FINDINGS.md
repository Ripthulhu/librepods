# DSP graph client requests, effective state, and reset boundaries

## Result and scope

A changed client request does not necessarily change a DSP node's effective
state. The installed node request method first updates the requesting client's
record, then selects the **highest-ranked requested state across registered
clients**, with an `idle` floor and `undf` entries ignored. After the pending-target
and allowed-step guards accept the request, an aggregate equal to the current
state returns success without invoking the lifecycle notification handler.

This extends the earlier decoder diagnostic proof, which mapped notification
`5` to an effective upward `prme → runn` transition. It explains a concrete
condition under which changing one client's request cannot trigger that reset
notification: another client's request can keep the aggregate at `runn`.
The client identifiers here are internal registered-client identifiers; this
pass does not identify them with phones, applications, or Bluetooth links.

The local state progression is asymmetric. Upward steps include
`pwrd → prme → runn`; the downward step from `runn` goes **directly to `pwrd`**.
The node rejects an effective `runn → prme` request in the tested direct entry.
The label `prme` must not be used as a synonym for the separate RKOF tracker's
`paus` state or for a user's media Pause action.

Source: private AirPods Pro 3 / 9B47 `sbd1.bin`, 1,582,080 bytes, SHA-256
`c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf`.
Addresses below are file offsets unless explicitly labeled VM. The `fwsg`
footer maps TEXT at VM `0x01000000`; the decoder table is in D1DATA and must
use that section's mapping, not the TEXT bias.

## 1. Concrete installed node and notification methods

The existing decoder constructor proof at `0x9bd3c..0x9bd50` installs the
AudioDecodeNode vtable at VM `0x011527e8`, corresponding to file `0x1347e8`.
This pass pins two relevant 64-bit slots:

| Slot | Installed VM target | File entry |
| --- | --- | --- |
| `+0xf8` | `0x01020574` | Generic node `_requestStateChange`, `0x20574` |
| `+0x110` | `0x0109a2d8` | Decoder notification handler, `0x9a2d8` |

The request method takes node pointer, client identifier, requested FourCC
state, and an output-flag pointer. Node `+0x38` points to the client request
container, node `+0x40` stores the current state, and node `+0x18` points to the
property table. Property `0x65` is the pending target used by this method;
property `0x64` is updated through the current-state helper.

Initialization at `0x20a4c` binds property `0x64` to a typed pointer-backed
value at node `+0x40`: `0x20a6c..0x20a7c` installs the type and backing address,
and helper `0xf04a4` stores that pointer into property `+8`. The same initializer
sets current state and target property `0x65` to `idle`. The replay's backing
layout therefore matches the concrete source, though its properties have no
listeners.

The replay uses these actual installed vtable pointers. Client lookup and
property lookup return synthetic, consistently registered fixture objects;
the original request reading, updating, ranking, validation, notification
selection, and failure logic execute unchanged.

## 2. Aggregation precedes the effective transition

The important sequence in `0x20574` is:

1. Read the old current state and this client's old request (`0x20598`,
   `0x205c0 → 0x1fdb0`).
2. Normalize and validate the new requested state.
3. Write this client's new request (`0x205ec → 0x1fc58`).
4. Iterate all client entries, ignore `undf`, and retain the greatest valid
   state by rank (`0x205f0..0x20660`, comparison `0x1faf4`).
5. Check the pending target and allowed effective step.
6. If the aggregate has the same rank as the current state, return zero
   without calling the node's notification method (`0x206d0..0x206d4`).
7. Otherwise store the aggregate as target, translate current state plus
   direction into a notification, and call installed slot `+0x110`.

The table at `0x103f64` and rank helper `0x1f770` give:

| State | Rank | Accepted normal state |
| --- | ---: | --- |
| `undf` | 0 | No |
| `err ` | 1 | No |
| `idle` | 2 | Yes |
| `pw0 ` | 3 | Yes |
| `pw1 ` | 4 | Yes |
| `pwrd` | 5 | Yes |
| `prme` | 6 | Yes |
| `runn` | 7 | Yes |

For example, with current `runn` and requests `{11:runn, 22:runn}`, client
11 can request `prme`. The record for 11 changes, but client 22 keeps the
aggregate at `runn`. There is no node notification. Changing client 11 back
to `runn` also produces no notification. These are synthetic identifiers,
not an assertion that two real media hosts were connected.

With current `prme` and requests `{11:prme, 22:idle}`, client 11 requesting
`runn` does produce notification `5` at the installed decoder entry. The
previous decoder proof traces that notification into the statistics/startup
reset block at `0x9a40c..0x9a478`. The new replay deliberately records and
returns at that decoder boundary; it does not pretend to run a decoder or
acknowledge asynchronous completion.

## 3. Downward state progression skips `prme`

The next-state helper `0x1f42c` usually chooses the next rank. Its downward
branch explicitly substitutes `pwrd` when rank-minus-one equals six
(`0x1f4c4..0x1f4d0`). The transition guard `0x1f6d0` uses this helper to check
allowed single steps. Therefore "neighboring ranks" alone is not the rule.

| Current | Next upward | Upward notification | Next downward | Downward notification |
| --- | --- | ---: | --- | ---: |
| `idle` | `pw0 ` | `1` | `undf` | `0` |
| `pw0 ` | `pw1 ` | `2` | `idle` | `0x6d` |
| `pw1 ` | `pwrd` | `3` | `pw0 ` | `0x6c` |
| `pwrd` | `prme` | `4` | `pw1 ` | `0x6b` |
| `prme` | `runn` | `5` | `pwrd` | `0x6a` |
| `runn` | `undf` | `0` | `pwrd` | `0x6a` |

The `undf` endpoints indicate no valid next normal state; they are not valid
requests. Notification values are the translator's outputs for the supplied
state/direction, not a claim that invalid endpoint transitions are dispatched.

Twelve original-instruction helper fixtures check both directions for every
normal state. The full node fixtures additionally confirm that an effective
`runn → pwrd` request reaches notification `0x6a`, while an effective
`runn → prme` request returns `0xe00002c9` before notification.

A client record can still contain `prme` while the aggregate remains `runn`.
That permitted record update is different from accepting `prme` as the next
effective downward state.

## 4. Pending transitions and failure handling

### Pending target guard

If target property `0x65` differs from the current state, the computed new
aggregate must match that existing target. A different target returns
`0xe00002bc`. A matching target can proceed to another notification in this
local function; duplicate suppression or pending-completion behavior outside
this function is not established by that observation.

Because the client record is updated before these checks, a rejected request
can leave its new record value installed. Two original-instruction cases
show this local postcondition:

| Initial situation | Request | Result from this method |
| --- | --- | --- |
| Current `prme`, pending target `runn`, client's old request `runn` | Request `prme` with no other higher request | `0xe00002bc`; target stays `runn`, current stays `prme`, client record is now `prme` |
| Current/target `idle`, both clients initially `idle` | Request `runn` directly | `0xe00002c9`; target/current stay `idle`, client record is now `runn` |

This is not a claim that the full graph framework leaves those values forever
or never repairs a rejected sequence.

### Notification callback error

After a nonzero notification result, the dispatcher takes different actions
according to transition direction (`0x20794..0x207d0`):

| Direction | Local behavior after the callback returns an error |
| --- | --- |
| Upward | Restore target to the old current state and restore this client's old request |
| Downward | Copy target into current property `0x64`; leave the new client request installed |

Both branches return the original callback error. The controlled fixtures
use `0xe00002d6` and observe rollback for `prme → runn`, versus current-state
commit for `runn → pwrd`. A failed downward callback therefore must not be
summarized as "the graph stayed in the old state".

For a zero callback result, this local function does not itself copy target
to current. The notification handler and completion path are outside the
new replay. Its successful-dispatch fixture can thus finish with old current
and new target without proving any production failure to acknowledge them.

## 5. Verification and limitations

`verify_graph.py` uses only the Python standard library. It checks the full
image identity, 30 finite code/data regions, 20 direct branches, two installed
vtable entries, the rank table, key update/dispatch instructions, and the
explicit TEXT/D1DATA mappings. `bounded-proof.txt` renders code and data
separately. The complete firmware is not included.

`replay_node_requests.py` uses Unicorn 2.1.4 and records **24 passing fixtures**:
12 node-request cases and 12 state/direction cases. The latter each execute
both the next-state helper and notification translator. The controlled
boundaries are documented in the script and JSON result:

- Registered-client lookup (`0x1fc28`) and property lookup (`0x1c2cc`).
- Decoder handler entry (`0x9a2d8`), with a chosen return status.
- Logging virtual calls and listed formatting-only skips.

The original client record updates, aggregation loop, typed property
getters/setters, direction and allowed-step checks, error construction,
notification dispatch and callback-error recovery remain active. Property
fixtures have no listeners. These tests are synchronous, deterministic
software experiments; there is no radio, decoder execution, real registered
client population, concurrent graph manager, or physical audio device.

```sh
python3 verify_graph.py --sbd1 /path/to/sbd1.bin --output verification.json
python3 replay_node_requests.py /path/to/sbd1.bin --output replay-results.json
```

The remaining high-value closure is the exact client-manager sequence caused
by a real host's playback interruption, including which other clients remain
registered and their requested states. This evidence does not establish that
Game Mode changes these transitions or that an ordinary host pause causes a
DSP diagnostic reset.
