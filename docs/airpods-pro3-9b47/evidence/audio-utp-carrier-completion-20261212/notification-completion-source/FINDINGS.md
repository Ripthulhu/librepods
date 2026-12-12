# Ordinary correction credit follows a local transport-completion chain

This **12 December 2026** continuation identifies actual source paths into the
previously supplied lower completion at `0x36a94`. An ordinary scheduled local
availability event produces status zero itself; a scheduled local send error
reaches the same callback chain with a nonzero status. Both finite continuations
restore selector5 credit to one and stop before the inner flush scheduler.

**Implementation consequence:** even zero-status completion is not a peer- or
host-delivery measurement. The source includes a local queue-capacity cause for
that zero-status callback, while local send failures can also restore credit.
Credit therefore describes eligibility for another correction report. This work
does not add a host ACK command, classify the final destination or demonstrate
physical clock correction or a distortion fix.

## Evidence and reproducible scope

| Property | Value |
| --- | --- |
| Image member | AirPods Pro 3 / 9B47 `rkof.bin` |
| Bytes | 2,546,848 |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| New finite fixtures | 2 |
| Declared nonoverlapping regions / selected bytes | 120 / 3,412 |
| Pinned words / instruction anchors / direct branches | 93 / 132 / 271 |
| Observed original instruction addresses covered | 584 |
| Bounded-proof SHA-256 | `2ccf5d03da870578f294106ffcf37734e0b7999542fcc9d74236dddd1d99317c` |

The seven package files are this document, [proof-spec.json](proof-spec.json),
[bounded-proof.txt](bounded-proof.txt), [verify_source.py](verify_source.py),
[verification.json](verification.json),
[replay_notification_completion_source.py](replay_notification_completion_source.py)
and [replay-results.json](replay-results.json). The replay pins the published
credit replay and receipt, its two upper-queue dependencies and the earlier
periodic-payload receipt. Earlier fixtures are dependencies, not additional new
cases. Hook-address coverage includes observed entries and is not a retired-
instruction count or whole-firmware coverage.

All code and table addresses are image offsets unless explicitly labeled RAM.

## 1. The source installs a longer completion chain

The selected normal service has composite handle `0x00100040`: service16 in
the high half and the compatible lower identifier `0x0040` in the low half.
These are distinct from application client `0x6d`, internal channel6 and
notification selector5. None is newly assigned an AACP opcode here.

Bootstrap uses initialized callback-table RAM `0x2000b740`. The image's DATA
descriptor maps file `0x260000` to RAM `0x20000000` for `0xdc28` bytes, so this
table is sourced from file `0x26b740`. Its `+8` word is `0x489e9`.

| Layer | Source installation or lookup | Selected completion |
| --- | --- | --- |
| Lower channel | `0x668c0` retains its callback argument at lower object `+0x14` | `0x4c094` |
| Common transmit record | `0x4bbc0` stores the callback at record `+0x68`; the ordinary service passes literal `0x4cd49` | `0x4cd48` |
| Registered service16 | `0x4cf2c` finds the service record; `0x4ce64` loads its callback table's `+8` slot | `0x489e8` |
| Carrier callback table | Carrier object `+0x20` points to `0x22b584`; slot `+0x0c` contains `0x36a95` | `0x36a94` |
| Internal channel6 | Installed descriptor `0x233134`, slot `+0x10` | `0xf017c` |
| Registered application | Original client lookup selects callback `0x142958` | Credit store `0x1429ac` |

`0x4c094` obtains the transmit record from the supplied vector's owner backlink
at `vector+8`. It sets the record's queue-context `+8` flag to one, then invokes
record `+0x68` without changing the incoming status in `r3`.

For original record type4, `0x4cd48` reconstructs the registered service callback
arguments from that record: composite handle, frame pointer at `+0x4c`, frame
length at `+0x48`, incoming status and fragment cookie at `+0x60`. The type4 value
is internal transmit-record metadata, separate from notification kind3.

For the selected ordinary fragment mode3, `0x489e8` loads the carrier's callback
table and calls its `+0x0c` slot at `0x48a44`. It passes the original status as
`r0` and the channel message retained in fragment `+0x0c` as `r1`. The previously
verified `0x36a94` path then reaches the original credit setter. Its application
callback still ignores the normalized status, payload and length.

## 2. A zero status can originate from local queue availability

`0x66854` is a concrete status producer. It resolves the lower identifier with
`0x6665c`, loads pending callback `+0x14`, vector `+0x18` and length `+0x10`, then
clears all three fields before invoking anything. With all required values
present, it executes **`movs r3, #0` at `0x66888`** and calls the stored callback.
The zero value is produced by these original instructions, not supplied by the
finite availability fixture.

Two bounded source paths request a scheduled call to this producer:

| Local cause | Source behavior |
| --- | --- |
| Selected lower send returns `0x19c`, with its first stack argument zero | `0x66a30..0x66a68` stores the pending callback/vector/length, posts wrapper `0x66b2c`, and returns zero |
| A queue pop crosses its configured capacity threshold | `0x690b0` observes the count before the pop, removes the queued item and calls `0x69164`; that posts wrapper `0x69184`, which reaches `0x66854` |

The ordinary queue-clear path at `0x6943a` can also request the same threshold
notification. Both event wrappers extract the lower identifier from their
scheduled argument and enter `0x66854`. Scheduling and event timing themselves
are outside these replays.

The local meaning of `0x19c` is supported by a selected queue branch inside
`0x6a214`. It compares the pre-append queue count with the configured threshold,
rejects an already-full queue with `0x19a`, otherwise copies the source into a
lower record and appends it. The selected accepted branch returns zero when
the pre-append count equals threshold-minus-one and `0x19c` when it is below
that point. The queue's drain is also requested before this function returns.
Consequently, a locally generated zero callback can follow an accepted enqueue
with remaining capacity; its source does not establish a peer acknowledgment.

These producer and queue-condition ranges are bounded **static source**.
The finite availability fixture begins with the corresponding compatible
scheduled event and pending fields, then executes its wrapper, lookup, clearing
and actual status-zero callback. It does not invent an intervening submission,
radio event or continuous queue-to-delivery trace.

## 3. Local send errors also reach the callback

The common send routine calls `0x668c0` at `0x4beae`. A nonzero return other than
`0x19c` follows `0x4bece..0x4bef0`, which constructs a local error event and
requests scheduled wrapper **`0x4c0ce`**. That wrapper extracts the stored lower
identifier, vector pointer, length field and status, then enters `0x4c094`.

One source of `0x19a` is an already-present pending callback at lower object
`+0x14`: the ordinary check at `0x66916..0x66920` returns that value. The selected
lower queue's full condition also uses it. The finite error fixture supplies
the source-shaped posted event with status `0x19a`; it does not execute the
earlier failing submitter or manufacture a radio failure.

There is a separate immediate error route at the outer carrier drain. After
`0x4d2f0`, status `0x19a` causes requeue, while other nonzero results call
`0x489e8` directly at `0x49382`. This is a different layer from the common
routine's posted error event. The same numeric value must not be assigned a
single delivery meaning across these call sites.

## 4. Two finite event continuations

Both cases use the normal frame
`03000605d8470300000000003000000000000000` (20 bytes), the corresponding
transmit-vector length24, and the original selector5 payload words
`[215000, 0, 48, 0]`. The fragment retains the ordinary channel-message pointer;
the common transmit record retains the fragment cookie and source callback.

| Finite input | First transmit callback status | Registered credit callback status | Selector5 credit |
| --- | ---: | ---: | --- |
| Scheduled local availability wrapper `0x66b2c`, compatible pending callback | Original `0x66854` constructs 0 | 0 | 0 → 1 |
| Posted local send-error wrapper `0x4c0ce`, stored status `0x19a` | Original wrapper forwards `0x19a` | 1 | 0 → 1 |

The availability case verifies original clearing of pending callback, vector
and length before the completion chain. The error case begins with those fields
absent, as no successful pending-callback registration is claimed for its failed
submit. Both cases verify the original queue-context flag becoming one and the
same unchanged 20-byte frame.

The posted error event's length field is zero, exactly as initialized by its
source construction. The registered service callback still receives length20
from transmit-record `+0x48`; it does not reinterpret that event field as frame
length. The availability callback initially receives the retained vector length24.

## 5. Explicit inputs and remaining boundary

The service16 registration/connection fields, lower-channel lookup entry,
outstanding transmit record, fragment and scheduled event are compatible
explicit inputs. The callback table's words come from the original initialized
DATA mapping. Full bootstrap and lower-service registration do not execute in
this continuation. The inherited original client `0x6d` and channel6 registration,
callback copying and selected connection-field store do execute.

No additional runtime interface is substituted beyond the published credit
replay's controls: allocator, registry/notification synchronization, critical
entry/exit, timestamp, diagnostic sink, channel-buffer cleanup and channel-record
release. The original source lookup and every callback dispatch in the table
above execute.

Both fixtures stop **before `0x36b7c(0)` executes**, inside the inner channel
completion. Channel-message buffer cleanup and record release have been
requested through controlled interfaces. The outer `0x489e8` fragment cleanup,
`0x4c094` transmit-record cleanup and both enclosing callback returns remain
unexecuted. Their observed entry addresses remain absent from replay coverage.

The new evidence establishes local completion producers and the callback ABI,
not production event timing, peer/host destination, physical transmission,
acknowledgment at a lower radio layer or successful receipt. No host application
ACK requirement follows from credit rearm.

## Reproduction

With Capstone and Unicorn available:

```bash
python verify_source.py --rkof /path/to/rkof.bin \
  --out verification.json --proof bounded-proof.txt
python replay_notification_completion_source.py --rkof /path/to/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out replay-results.json
```

Use the ordinary Python interpreter without `-O` or `-OO`. The recorded
environment uses Unicorn2.1.4 and Capstone module5.0.7. No private image, scheduler
runtime, device traffic or network operation is included in this package.
