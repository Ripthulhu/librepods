# Ordinary notification scheduling, drain and single-frame construction

## Result and boundary

The original firmware carries the selected ordinary correction notification from
the previously demonstrated channel6 queue through both scheduling layers. It
constructs this **20-byte inner frame** and supplies it to the next service
interface at `0x4d2f0`:

```text
03 00 06 05 d8 47 03 00 00 00 00 00 30 00 00 00 00 00 00 00
```

The positive replay stops **before `0x4d2f0` executes**. It supplies no return from
that interface. At the stop, the channel queue and carrier queue have each
released their list node, while the fragment record, frame buffer and original
channel message remain allocated. Selector5 credit remains clear; no completion
or credit restoration is fabricated.

Evidence: [source proof](bounded-proof.txt), [source verification](verification.json),
[replay receipt](replay-results.json), and [finite replay](replay_notification_drain.py).

## Exact selected input

The baseline is the published ordinary notification-transport package from
`f0ac973`. Its replay module and receipt are pinned by SHA-256, together with the
earlier notification-queue and periodic-payload evidence. The selected source
input remains client `0x6d`, channel6, selector5, local header `37 1d 03`, and the
same sixteen-byte periodic payload. The earlier adapter produces descriptor
`03 13 22` and an 18-byte logical body `06 05` followed by that payload.

This continuation executes the original producer and upper consumer again; it
does not substitute a prebuilt lower message. It also executes the original
linked-queue constructor for the carrier queue. Full boot and link establishment
remain supplied state. The explicit compatible carrier inputs are route word0,
MTU1024 and composite connection handle `0x00100040`. The carrier object address
`0x201b0000` is a fixture allocation address; it is not asserted to be its runtime
production address.

## Original control flow

| Stage | Source addresses | Observed ordinary behavior |
| --- | --- | --- |
| Source flush scheduling | `0x36b7c`, especially `0x36bf0..0x36bf2` | Registers Thumb callback `0x36c6d`, context0 and delay0. The output handle word is `0x20114304 + 0x10`. |
| Matching upper release | `0x3748c..0x37496` | The scheduling call returns, the explicit critical-section release interface at `0x41990` balances the inherited entry, and the original channel submission returns0. |
| Source timer callback | `0x36c6c`, timer reset `0x36a10` | Clears its handle and sets its deadline word to `0xffffffff`, then selects the actual channel6 message from its original queue. |
| Single-frame choice | `0x36d98..0x36dd2` | The body length18 plus two header bytes fits the supplied MTU. The original code selects mode3 and calls `0x48efc`. |
| Frame creation | `0x48efc..0x49018` | Allocates a fragment record and frame buffer, copies the body through `0x6f24c`, retains the original message pointer, appends the fragment to the carrier queue, and schedules its drain. |
| Carrier scheduling | `0x4903c`, especially `0x49094..0x49096` | Registers Thumb callback `0x490fd`, context0 and delay0. The output handle word is `0x20114380 + 0x48`. |
| Carrier timer callback | `0x490fc`, timer reset `0x49450` | Clears its timer, observes one queued fragment and follows the unaggregated branch. The original queue-pop wrapper `0x1d1dec` removes the list node. |
| Next service interface | `0x491c8..0x491f4` | Route word0 selects `0x4d2f0`, passing the actual frame and its retained context. Execution stops at that interface entry. |

The source construction at `0x36206..0x36260` establishes the holder
`0x20114380`, the carrier queue at object+`0x30`, and callback table `0x22b584` at
object+`0x20`. The replay supplies that object layout and installed identity; it
does not replay the full construction routine. The original queue-constructor
wrapper `0x1cb32c` sets both callbacks to zero and calls `0x6e540`.

The helper `0x1cf0ea` is a **queue-count accessor**: it loads the queue at carrier
object+`0x30` and tails to `0x6e6fa`. Consequently, the comparison against20 in
the source drain and against1 in the carrier drain concern queue occupancy. They
are not carrier state, connection status or peer capability checks. With one
queued fragment, this replay naturally follows the unaggregated path.

## Frame layout and ownership

| Offset | Selected bytes | Source meaning in this finite path |
| --- | --- | --- |
| `0` | `03` | Mode3 selected when the complete body fits one frame. |
| `1` | `00` | Explicitly cleared; the mode3 path does not insert fragmentation indices. |
| `2` | `06` | Original body channel byte. |
| `3` | `05` | Original body selector byte. |
| `4..19` | `d8 47 03 00 00 00 00 00 30 00 00 00 00 00 00 00` | The pinned sixteen-byte periodic payload. |

The descriptor passed to the frame builder is `13 22`. Its second byte is not
`21`, so the original conditional OR of `0x40` into the first frame byte is not
taken. Descriptor `13 22` is retained as metadata at fragment+`0x10`; it is not
appended to this inner frame.

The original positive allocation sequence is stable within this fixture:

| Object | Fixture address | State at the next interface |
| --- | --- | --- |
| Original channel queue | `0x201a0000` | Empty. |
| Original channel message | `0x201a0100` | Live; retained by fragment+`0x0c`. |
| Message payload copy | `0x201a0200` | Live. The receipt deliberately overwrites it after frame construction to verify the frame owns another copy. |
| Original source list node | `0x201a0300` | Freed through the declared heap-free interface. |
| Original carrier queue | `0x201a0400` | Empty after the carrier callback pops the fragment. |
| Fragment record | `0x201a0500` | Live, mode3, length20, original message pointer retained. |
| Frame buffer | `0x201a0600` | Live, containing the exact 20 bytes above. |
| Original carrier list node | `0x201a0700` | Freed through the declared heap-free interface. |

`0x6f24c` copies **and consumes** the segment vector: it advances its cursor and
decreases the remaining logical length to0. Physical segment storage and the
message allocation remain present. Receipt fields distinguish that remaining
length from stored segment bytes.

The input buffer and upper consumer stack payload are reused before framing,
and the copied message payload is reused after framing. The resulting frame is
unchanged. These are finite ownership checks, not a claim about concurrent
execution or general lifetime safety.

## Exact call at the stopping boundary

| Location | Value |
| --- | --- |
| `r0` | `0x00100040`, read from carrier object+`0x1c`. |
| `r1` | `0x201a0600`, the actual frame buffer. |
| `r2` | `20`, loaded from fragment+8. |
| `r3` | `1`, set by the original caller. |
| `[sp]` | `0x201a0510`, pointing to descriptor bytes `13 22`. |
| `[sp+4]` | `0x201a0500`, the fragment record. |

The retained message pointer at fragment+`0x0c` is `0x201a0100`. This package
establishes the outgoing context shape without executing a completion callback.
The supplied composite handle does not identify a real peer.

## Finite replay cases

| Case | Check |
| --- | --- |
| `connected_single_frame_reaches_carrier_interface` | Executes the original producer, upper consumer, two schedulers and explicitly delivered callbacks. Reaches `0x4d2f0` with the exact frame and retained context. |
| `same_deadline_reuses_original_timer` | Repeats the ordinary source scheduling request at the same clock value. The original code retains the existing timer handle without registering another timer, then reaches the same frame boundary. |
| `empty_channel_drain_does_not_frame` | Delivers a normally registered source callback while the source queue is empty. The callback clears its timer and returns without creating a fragment or carrier timer. |

All three pass. The source verifier covers **1,288 executed firmware instruction
addresses**, **181 bounded source/data regions**, **4,188 selected bytes**,
**55 words**, **55 instruction anchors** and **359 direct branch targets**. It
also verifies five baseline dependency pins. The bounded proof SHA-256 is
`cc363718c719084dec013908d11342ceece5f3f2deb4fee3ef5d0a5c5a5eaeb4`.

## Controlled interfaces and limits

Heap allocation/free, timer registration, a fixed compatible clock and scheduler
mutex acquisition/release are controlled interfaces. Inherited guard, event and
critical-section entry interfaces remain controlled; the continuation explicitly
handles the matching critical-section release. The receipt records balanced
critical depth0 and scheduler mutex depths0. The two inherited diagnostic-skip
hooks are retained but neither is reached by these fixtures; this continuation
skips no diagnostic block.

The original schedulers calculate and store their deadlines and register their
actual callback pointers. The harness then delivers those callbacks explicitly,
once each, in source order. This does not reproduce scheduler timing, concurrent
tasks or a physical link.

The 20-byte result is an **inner frame at a service call boundary**. This package
does not establish the next service's outer framing, final L2CAP bytes, peer
identity, host accessibility, an AACP opcode or a host-enable command. It also
does not execute fragmentation, aggregation, other channel families, malformed
inputs, actual transmission, completion or credit restoration.

## Reproduction

The private image must be exactly 2,546,848 bytes with SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
It is not included. Supply the published evidence root containing the five
pinned dependencies. The source verifier requires Capstone; the replay requires
Unicorn. The recorded execution used Unicorn2.1.4 and Capstone module5.0.7.

From this package directory, with `RKOF` and `EVIDENCE_ROOT` pointing to those
inputs:

```sh
python3 verify_source.py --rkof "$RKOF" --evidence-root "$EVIDENCE_ROOT" \
  --out /tmp/notification-drain-verification.json \
  --proof /tmp/notification-drain-proof.txt
python3 replay_notification_drain.py --rkof "$RKOF" --evidence-root "$EVIDENCE_ROOT" \
  --out /tmp/notification-drain-replay.json
```

Compare those outputs with `verification.json`, `bounded-proof.txt` and
`replay-results.json`. There are exactly seven publication files; no complete
firmware image, device data or preparation script is included.
