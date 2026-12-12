# Correction notification: installed service, channel 6 and copied message queue

This finite **12 December 2026** continuation advances the earlier outgoing
boundary at `0xddb18`. Three original-instruction fixtures bind the installed
service, execute its header adapter and reach an ordinary channel queue. The
positive fixture stops **before flush scheduling at `0x36b7c` executes**, without
supplying a return. The destination is still unclassified: this evidence does
not establish a host connection, inter-bud transport or final wire packet.

## Evidence and inherited input

| Property | Value |
| --- | --- |
| Image member | AirPods Pro 3 / 9B47 `rkof.bin` |
| Bytes | 2,546,848 |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| New finite fixtures | 3 |
| Declared source regions / bytes | 147 / 3,084 |
| Pinned words / instruction anchors / direct branches | 80 / 54 / 225 |
| Executed original firmware addresses covered | 839 |
| Bounded-proof SHA-256 | `e8d4abcd6f11dc9577524e334ac5420489c5774e1a6da1dc1be97dd7c8305423` |

[`replay_notification_transport.py`](replay_notification_transport.py) imports
the earlier [notification queue replay](../../audio-reset-pll-notifications-20261212/notification-queue/replay_notification_queue.py)
only after checking its exact SHA-256, and pins its
[receipt](../../audio-reset-pll-notifications-20261212/notification-queue/replay-results.json).
The baseline also enforces the original periodic receipt pin. The inherited
input is selector 5, local header `37 1d 03`, length 16 and payload
`d8470300000000003000000000000000` — the earlier periodic words
`[215000, 0, 48, 0]`. These are fixed evidence vectors, not newly solicited data.

[`proof-spec.json`](proof-spec.json), [`bounded-proof.txt`](bounded-proof.txt)
and [`verify_source.py`](verify_source.py) preserve the selected source and
service/table identities. Results are in [`verification.json`](verification.json)
and [`replay-results.json`](replay-results.json). The source verifier checks
complete Thumb instruction boundaries, direct branches, installation pointers,
the client/channel mapping and coverage of the executed original instructions.
Code and data remain separate. Addresses are image offsets unless labeled RAM.

## 1. The outgoing delegate is source-installed

The source setup retains manager RAM `0x20114b44` at `0x17ddac..0x17ddee`,
selects service RAM `0x200cbfb0` at `0x17dece`, stores that object in
manager+`0x50` at `0x17df54`, and installs final vtable `0x2330d0` at
`0x17df56..0x17df5a`. Vtable slot `+0x14`, word `0x2330e4`, is Thumb target
`0x0eff51`.

Original wrapper `0xddb18` reads manager+`0x50` and calls that installed slot.
It passes the service object, channel-like handle, selector, local-header
pointer, payload pointer and length. The new positive replay executes the
wrapper and the actual delegate at `0xeff50`; the vtable reply is not replaced
with an opaque success.

These are source identities, while their RAM installation is explicitly seeded
in the fixture. The full boot sequence is not executed. Source setup clears
the optional observation interface at service+`0x7c`; the replay supplies that
absent interface and executes the original no-observer path through `0xddaa4`.

## 2. Client `0x6d` maps to internal channel 6

The upper notification setup loads callback table `0x240fcc`, sets client
`0x6d` and calls registration wrapper `0xddae4` at `0x1261c6..0x1261ca`.
The installed registration slot is `0xeff04`. It maps clients `0x6c`, `0x6d`
and `0x6e` to channels 1, 6 and 3 using source literal `0x00030601`, selects
the associated callback table, then calls `0x36a40`.

For client `0x6d`, the selected channel callback table is `0x233134`.
`0x36a40` stores that table at
`0x200524a0 + 12*channel + 0x18` and creates a queue through `0x6e540`, storing
it at the next word. The fixture executes the original linked-queue constructor
and seeds the source-selected channel 6 table/queue slots. It does not rerun
complete client registration; the registration path is bounded static evidence.

This closes an important fixture distinction: the previous queue-only replay's
explicit handle `0x0123` was sufficient to stop at `0xddb18`, but it is not a
valid channel for the now-traced `0x37300` implementation. The new normal input
is **channel 6**, selected from the source registration mapping. Channel 6 is an
internal dispatch index here; this does not establish an L2CAP PSM, AACP opcode,
remote device identifier or host enable command.

## 3. Local header adaptation is concrete

`0xeff50` reads the three local-header bytes and constructs a different
three-byte descriptor for `0x37300`:

| Source input | Original operation | Selected result |
| --- | --- | --- |
| Byte 2 = `0x03` | Reverse bits, then shift right 30 | Descriptor byte 0 = `0x03` |
| Byte 0 = `0x37` | Selected `0x35..0x37` branch subtracts `0x24` | Descriptor byte 1 = `0x13` |
| Byte 1 = `0x1d` | Selected mapping emits `0x22` | Descriptor byte 2 = `0x22` |

Thus **`37 1d 03 → 03 13 22`** for the selected normal input. Original code
calls `0x37300(channel=6, selector=5, descriptor, payload, length=16)`.
Neither byte sequence is established as the final radio or host framing.

The adapter normalizes a nonzero result from `0x37300` to status 1. This is
demonstrated by the two normal negative controls below, not inferred from a
manufactured return.

## 4. The channel message owns another copy of the payload

The selected `0x37300` path checks a registered queue and local provider state.
The fixture supplies provider byte `0x200523f8+4 = 5`, which passes the
source's greater-than-four gate, and admission-state word
`0x20051b48+0x0c = 0`, which takes the original ordinary path. These are explicit
compatible software inputs; their production lifecycle is not reconstructed.

The original builder allocates an 80-byte message and uses the segment-vector
helpers `0x6f1c0 → 0x6f176` to append two segments:

| Segment | Storage chosen by original code | Bytes |
| --- | --- | --- |
| Channel / selector | Two bytes copied inline | `06 05` |
| Correction payload | A separate 16-byte allocation receives a copy | `d8470300000000003000000000000000` |

The resulting logical length is **18**, with internal logical bytes
`0605d8470300000000003000000000000000`. The message also retains descriptor
`03 13 22` in its metadata. This is a queued logical body, not a complete
wire packet.

Original linked-list enqueue `0x6e666`, including node construction and queue
head/tail/count stores, runs. The selected queue contains one message at the
boundary. Its payload survives two explicit lifetime controls: the earlier
producer input is reused before the notification consumer runs, and the
consumer's stack payload is overwritten after the lower message is queued.
The lower queued message remains unchanged. This establishes copied ownership
for this normal descriptor and selected payload.

The selected descriptor's flag sends execution to `0x36b7c(0)`, a flush
scheduling entry. The positive fixture stops before its first instruction.
No flush completion, outer function return, fresh send-completion event or
peer acknowledgment is supplied. The original upper selector credit has
already been consumed, as in the earlier notification consumer.

## 5. Three finite controls

| Fixture | Original result and boundary |
| --- | --- |
| Connected normal channel 6, provider state 5, registered queue | Runs the earlier producer/consumer, installed wrapper/adapter, message copying and linked enqueue. One message is queued; execution stops before `0x36b7c(0)`. No return is supplied. |
| Ordinary provider state 4, registered queue | `0x37300` returns original status `0xe14`; the adapter returns 1. No message is allocated or enqueued. |
| Ordinary provider state 5, channel queue absent | `0x37300` returns original status `0xe1d`; the adapter returns 1. No message is allocated or enqueued. |

The two negative controls invoke the original outgoing wrapper directly with
normal channel/selector/header/payload inputs. They do not execute the upper
consumer's error-side credit rearm and make no claim about that continuation.
Each still creates an empty compatible linked-queue object during fixture setup;
the absent-registration control leaves its channel table queue slot null.

## Controlled interfaces and remaining boundary

The heap allocator supplies finite buffers of the requested sizes. The original
allocation wrappers, segment choices, copy instructions and linked-list updates
execute. The critical-section entry at `0x418ac` is controlled. The positive
fixture stops before its matching release is reached; it does not claim a
completed balanced transaction. The original linked-list context check executes
with supplied nonzero byte `0x20114008+0x31`. Diagnostic output is controlled
in the two negative cases; the original error values and returns execute.

Earlier notification guard acquisition and event signaling remain the explicit
interfaces declared by the pinned queue package. The consumer is invoked
directly. The Cortex-A15 Unicorn profile supplies the relevant instruction set;
it does not identify the physical device CPU.

The next boundary is flush scheduling **`0x36b7c`** and the ordinary carrier
beyond the channel queue. This pass establishes neither a host-facing connection
nor an inter-bud destination. It does not assign an AACP opcode or a host command,
and it does not explain the reported audio glitch. Its immediate implementation
value is precise interpretation of local firmware traces: client/channel mapping,
header adaptation, copied message lifetime, queue admission and return-status
normalization are now source-backed rather than opaque.

## Reproduction

```sh
python3 replay_notification_transport.py \
  --rkof /path/to/9B47/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out replay-results.json
python3 verify_source.py \
  --rkof /path/to/9B47/rkof.bin \
  --out verification.json --proof bounded-proof.txt
```

The recorded environment is Python 3.12, Unicorn 2.1.4 and Capstone module
5.0.7 (distribution 5.0.9). Programs do not access devices or network services.
The full firmware, private paths and local preparation helper are not published.
Only ordinary fixed-size inputs are used; no malformed messages, unknown
selectors, queue exhaustion or thread contention are exercised.
