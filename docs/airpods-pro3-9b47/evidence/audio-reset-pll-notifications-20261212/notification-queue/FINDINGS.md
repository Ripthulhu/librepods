# Ordinary periodic correction notification queue and outgoing boundary

Five original-instruction fixtures continue the ordinary 16-byte periodic correction callback from `0x13b46c`. The positive fixture stops at outgoing entry `0x0ddb18` without executing it or supplying a return. No final wire framing or physical delivery is established.

The private 9B47 `rkof.bin` image has SHA-256 `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` and 2,546,848 bytes. [`proof-spec.json`](proof-spec.json) declares 95 regions / 1,896 bytes, 30 words, 30 anchors and 147 direct branches. [`verify_source.py`](verify_source.py) verifies the source, complete instruction ranges, selected branch table, object/callback identities and all 506 distinct executed original instruction addresses. Data ranges remain separate in [`bounded-proof.txt`](bounded-proof.txt); the source receipt is [`verification.json`](verification.json).

[`replay_notification_queue.py`](replay_notification_queue.py) pins the [earlier periodic receipt](../../audio-service-periodic-20261212/periodic-update/replay-results.json) by SHA-256 `226d52e0510ecd9d21091e35c8b518ab6bd890ac86090ddf59f8d9719c744f50`. It verifies that the earlier `positive_residual` case produced selector5, length16 and payload `d8470300000000003000000000000000` before using that explicit input. This is a separate producer/consumer replay; the full periodic suite is not run in the same machine instance. Results are in [`replay-results.json`](replay-results.json).

## Producer, queue setup and lifetime

`0x13b46c` loads manager+`0xf8`, forms a ten-byte input header (`u32 selector`, `u16 length`, `u32 payload pointer`) and calls `0x14315c`. The sink checks object+`4` equals 1. Its ready path copies the payload into a stack record with `u32 kind=3` at +0, `u32 selector` at +4, `u16 length` at +8, and inline payload at +10. For the selected 16-byte input this yields a copied payload, not a queued borrowed payload pointer. The record's 256-byte payload area was cleared before the copy.

Setup block `0x1261fe` passes object+`0x80`, capacity argument `0x14`, and record length `0x10a` to `0x15b4d8`. The original queue initializer reaches `0x1b9970 → 0x1b4f94`; the latter allocates `(20+1)*(266+1)` bytes, initializes the indices and clears each slot's occupancy byte. This is capacity 20 with 21 backing slots, each with a one-byte occupancy tag plus the 266-byte copied record. `0x12620c..0x12621a` registers drain callback `0x142b61` and the object context on event+`0x60`, then enables that event. `0x126242` writes object+`4`=1 and initialized byte+0=1.

The setup object literal is `0x20076688` (literal `0x1263dc`). The singleton slot at `0x20114db0+0x10` receives that object at `0x1261b8..0x1261ba`. These are exact source identities; this inspection did not close the manager+`0xf8` initialization chain, so a replay that seeds it must continue to label that compatible binding explicit.

Enqueue `0x15b544 → 0x1b9a38 → 0x1b50a8` copies the full configured record and publishes its occupied tag. On successful enqueue `0x1431bc` signals event+`0x60` through `0x159340`; an enqueue error returns through its diagnostic path without the signal. The ready check is independent of the later connection/enable/credit checks in the consumer.

## Consumer and namespace distinction

Drain `0x142b60` repeatedly checks queue count through `0x15b620 → 0x1b9be4 → 0x1b514c` and pops through `0x15b514 → 0x1b99d8 → 0x1b4fce`. At `0x142bea`, a TBB has table bytes `02 7d 1d 2d` at `0x142bee`. For kind3, the target is `0x142c48`; for kind2, it is `0x142c28`. These must not be conflated.

Kind2 loads the registered function from object+`0xa0+4*selector` and its context from object+`0xd8+4*selector`. Kind3 from the periodic producer follows the outgoing path instead. The selector5 in this local notification namespace is not established as an AACP opcode or an app/ST5 event.

The selected kind3 selector5, length16 path does the following:

1. Reads length at record+8 and selector at record+4. It obtains flag byte object+2 under the existing guard interface.
2. Compares length with the `u16` table at `0x240f80`. The selector5 entry is 16. The normal selector5 passes the <=13 check.
3. At `0x142d6c`, requires a nonzero bitwise intersection of object+1 and the captured object+2 flag.
4. Creates a three-byte local header with `u16 0x1d37` followed by byte3 (`37 1d 03` in source memory).
5. Under the guard, loads credit object+`0x110+4*selector`; for selector5 this is object+`0x124`. A nonzero credit is cleared before attempting the outgoing call. Zero credit consumes the queued notification without an outgoing call.
6. At `0x142df8`, calls `0x0ddb18` with `r0=object+8` as a 16-bit value, `r1=selector`, `r2=three-byte-header pointer`, `r3=inline payload pointer`, and `[sp]=length`.
7. A zero return continues draining. A nonzero return calls `0x1429ac` to restore the selected credit, then logs and continues. The credit rearm path also exists independently at `0x142958 → 0x1429ac`; its triggering transport event is not established here.

`0x142b28` initializes all fourteen selector credits to one; the setup block calls it before queue initialization. Two successive selector5 notifications without a credit rearm can therefore produce only one outgoing attempt even when both were successfully enqueued and popped. This is a per-selector gate, not evidence that enqueue failure occurred.

## Five finite controls

| Fixture | Enqueue / consumer result |
| --- | --- |
| Active, both flags set, credit present | Queue copies the record and invokes the controlled event signal. Consumer pops it, clears credit and stops at `0xddb18` with header `37 1d 03`, selector5 and the original payload. |
| Producer inactive | No record enters the queue and no signal is invoked; the subsequent empty drain returns normally. |
| First consumer flag clear | Record is queued and popped; the flag intersection prevents the outgoing call and credit remains present. |
| Second consumer flag clear | Record is queued and popped; the flag intersection prevents the outgoing call and credit remains present. |
| Selector5 credit already consumed | Record is queued and popped; no outgoing call occurs, and zero credit remains zero. |

Every fixture overwrites the original 16-byte producer input with `a5` bytes after enqueue and before consumer execution. The positive fixture still reaches the boundary with the original payload, demonstrating the lifetime of the selected copied record. Its unused payload tail is zeroed.

Original queue initialization, copying, no-waiter atomic/wake fast paths, count/pop and selected consumer branch execute. Queue initialization uses the source's capacity20 / record266 arguments. Original `0x142b28` initializes all fourteen credits; the no-credit control then explicitly seeds selector5 as already consumed.

The fixture's allocator supplies the finite backing buffer. Guard entry `0x12643c` supplies a compatible single-thread guard layout without executing real synchronization. Event entry `0x159340` records the source's signal request without running an asynchronous event owner. The consumer is invoked explicitly after enqueue. Active state, flag bytes and handle `0x123` are supplied fixture inputs. The manager+`0xf8` binding is explicit; full manager construction and production connection/enable lifecycle are not executed.

Two diagnostic-only blocks on the no-credit branch are skipped: `0x142dbe → 0x142dda` and `0x142e30 → 0x142bb4`. The first preserves `r4=0` for the credit branch; both omit formatting/logging without changing the queued record or live queue/context state. Their complete source ranges are included. Logging side effects are excluded.

The Cortex-A15 Unicorn profile enables the relevant instruction set and atomics; it does not identify the physical device CPU. No malformed message lengths, unknown selectors, queue exhaustion or thread contention are exercised.

## Reproduction and remaining boundary

```sh
python3 replay_notification_queue.py \
  --rkof /path/to/9B47/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out replay-results.json
python3 verify_source.py \
  --rkof /path/to/9B47/rkof.bin \
  --out verification.json --proof bounded-proof.txt
```

The recorded environment uses Unicorn 2.1.4 and Capstone module 5.0.7. Neither program contacts a device or network service. The full firmware is not included.

The outgoing implementation at `0x0ddb18` remains the execution boundary. A call reaches it with a three-byte local header, selector and payload; this does not establish final packet framing, controller/radio behavior, Bluetooth transport or host receipt. Source-only inspection of the failure branch establishes credit restoration for a later attempt, not immediate retransmission of the dequeued record. The positive replay supplies no transport return.

The kind3 record and selector5 retain their internal namespace. They must not be added as AACP opcodes or treated as a proved host-enable sequence. Normal credit replenishment and the manager/provider connection remain follow-up questions.
