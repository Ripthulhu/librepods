# ReceiveBuffer is a validated 16-bit value in the 9B47 handler

## Source and scope

Read-only inspection of AirPods Pro 3 / 9B47 `rkof.bin`, 2,546,848 bytes,
SHA-256 `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
All addresses below are raw image offsets. The executable instructions are
little-endian ARM Thumb. The evidence contains bounded excerpts, not a copy of
the firmware.

The protocol repository at `23963b9edb260006433498cea80f08b8b966def6`
currently describes the first value byte of control `0x0B` as the requested
target in milliseconds. The local 9B47 command handler establishes a wider
field and a precise validation interval.

## 1. Opcode 9 preserves a little-endian value through dispatch

The incoming body parser is `0x79228`. Its argument `r2`, retained as `r8`, is
the body length. The reader is initialized over exactly that buffer and reads
the opcode as a two-byte integer. Its halfword branch table is at `0x792c2`,
indexed by opcode minus one. For opcode 9, entry eight at `0x792d2` is
`0x049d`, reaching `0x79bfc`.

That arm first reads the control ID using unsigned byte reader `0x3ccea`.
It then accepts exactly these body shapes:

| Body length | Body fields | Value reader |
| ---: | --- | --- |
| 4 | Two-byte opcode, one-byte ID, one-byte value | `0x3ccea`, called at `0x7a052` |
| 7 | Two-byte opcode, one-byte ID, four-byte value | `0x3cd3c`, called at `0x79c22` |
| Other | — | Branches to error path `0x7a206` |

Reader `0x3cd3c` copies four sequential bytes into a local word and loads that
word without byte reversal. Its direct-buffer copy route is `0x3cc94` through
`0x1d106a`; it preserves byte order. This is the little-endian variant, unlike
the neighboring reader at `0x3cd50`, which explicitly executes `REV`.

The normal four-byte AACP prefix is outside this parser's opcode body. With
that prefix, the two forms occupy eight or eleven total bytes. **Keep the
canonical eleven-byte encoding.** A two-byte-only value field would produce
a five-byte body and fail this parser, even when the particular control's
consumer uses only the low halfword. This is a scoped compatibility fact about
9B47, not a reason to change host encoders.

The callback route preserves the read value:

| Stage | Bounded evidence |
| --- | --- |
| Callback table installation | `0x99b20–0x99b30` installs RAM `0x20070f44` at RAM `0x2005ef6c`. |
| Control callback registration | Constructor `0xe29c0` writes Thumb pointer `0xe2d4d` at table `+0x20`; literal at `0xe2bd8`, store at `0xe2ae2`. |
| Parsed-value arguments | `0x1d2394` preserves the value in `r2`; `0x7a05a–0x7a060` calls table `+0x20` with control ID in `r1`. |
| Normalized record | `0xe2d52` stores the ID at request `+6`; `0xe2d5e` stores the unchanged 32-bit value at request `+0x0c`. |
| Deferred handler | `0xe2d6c–0xe2d6e` supplies handler `0x9640c` to `0x9d910`; `0xd8944` copies the 24-byte record without reinterpretation. |

The earlier `audio-transport/normal-subscription` evidence had already traced
the opcode-9 callback route when distinguishing control ID 9 from debug
activation. This pass rechecks that route, resolves the value readers and
extends it into the ReceiveBuffer-specific consumer.

## 2. The control table identifies the ReceiveBuffer handler

At `0x9642e`, the dispatcher reads the control ID from normalized request `+6`,
subtracts one, rejects indices above `0x41`, then uses a halfword branch table
at `0x9643c`. Slot ten, for ID `0x0B`, is the halfword `0x026f` at `0x96450`:

```text
0x9643c + (2 × 0x026f) = 0x9691a
```

## 3. It reads a halfword and permits 15 through 1000, inclusive

The complete initial validation block is small:

| Address | Instruction or effect |
| --- | --- |
| `0x9691a` | `ldrh r6, [r4, #0xc]`: zero-extended 16-bit value |
| `0x9691c` | Preserve that value in `r8` |
| `0x9691e` | Compare with 15 |
| `0x96920` | Unsigned below 15 branches to `0x9692a` |
| `0x96922` | Compare with 1000 |
| `0x96926` | Unsigned at most 1000 branches to `0x96e74` |
| `0x9692a–0x96930` | Log and branch to common tail `0x97046` |
| `0x96e74–0x96e78` | Pass the unchanged halfword to setter `0xa2cc0` |

Thus values **15–1000** reach the setter. Values **0–14 and 1001–65535**
skip it. In this block there is no saturation to 15/1000 and no zero-as-default
branch. This is a validation boundary, not a measured physical buffer floor,
a promise of end-to-end setter success, or proof of a minimum stable latency.
The wire acknowledgement/error behavior is not established by this block.

The upper two bytes of the normalized 32-bit value are not read by this
target-specific validation or setter call. That is narrower than saying the
whole dispatcher ignores them: its earlier logging reads the entire word,
and the common tail can perform additional request handling. Canonical host
commands should keep the upper two bytes zero.

| Target | Canonical four-byte value | Local range branch |
| ---: | --- | --- |
| 0 | `00 00 00 00` | Skips target setter |
| 14 | `0e 00 00 00` | Skips target setter |
| 15 | `0f 00 00 00` | Reaches target setter |
| 150 | `96 00 00 00` | Reaches target setter |
| 256 | `00 01 00 00` | Reaches target setter |
| 1000 | `e8 03 00 00` | Reaches target setter |
| 1001 | `e9 03 00 00` | Skips target setter |

These are source-derived local branch examples, not commands sent to buds.

## 4. Subsequent storage and propagation preserve the halfword

Setter `0xa2cc0` reads a 20-byte property record via helper `0x1c9b60`
(internal property selector 2). It compares the halfword at record `+4`,
replaces that halfword only when changed (`0xa2ce8`), and invokes the property
writer via `0x1cbcea`. Storage errors can prevent that update. This is not a
proof that all range-valid inputs become active audio targets.

The valid command path also places the original target halfword at offset 2
of a six-byte internal message (`0x9707e–0x97092`, internal operation `0x35`).
That is another local namespace, not AACP opcode `0x35` and not a new host
command. These independent consumers retain more than the first byte.

There is a conditional category update at `0x96ea2–0x96ebe`: values below 150
select 1, 150–219 select 2, and 220 or above select 3. Its runtime condition
and user-facing meaning are not established in this pass. It does not clamp
the target supplied to the earlier setter.

## 5. Relationship to the earlier audio findings

The accepted 15 ms target remains 15; this result does not justify replacing
it with 30 or 60 ms. Conversely, the firmware accepts no sub-15 value through
this handler. Existing statements that a requested target is distinct from
measured latency and that target changes retain the source-clock controller's
integral remain valid.

No decoder reset, listening result, control cadence, physical actuator unit or
cause of the user's prior audio distortion follows from this correction.

## Reproduce

```sh
python3 verify_receive_buffer.py --rkof /path/to/rkof.bin --out verification.json
```

The verifier requires only Python's standard library. It checks the complete
source SHA-256, 28 bounded range hashes, 12 instruction/data anchors,
49 direct branch destinations and 72 consumed literal words. The bounded code
totals 1,070 bytes. It decodes both opcode and control table targets, LDRH
width, both immediate comparisons, and the unsigned conditional branch targets
from the original bytes. A source-derived branch model checks all 65,536
halfword values and finds precisely 986 values reaching the setter. The
additional parser model checks the short and canonical body forms, a rejected
two-byte-only field, and upper-halfword preservation through normalization.

The model does not execute firmware, contact a device or test radio/audio
behavior. `bounded-proof.txt` was rendered with the Capstone Python distribution
5.0.9 (module version 5.0.7) and can be independently reproduced from the
pinned bytes.
