# ReceiveBuffer reaches a controller gap monitor through internal command FC35

AirPods Pro 3 / **9B47**, inspected on **12 December 2026**. This follows the
validated AACP control `0x0B` beyond its peer-property setter. It identifies
one of its downstream consumers in a second firmware image. No device was
contacted and no command was sent to earbuds.

## Source identities and scope

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| ACIB | 1,066,208 | `c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047` |

Code/table addresses below are zero-based offsets in the named image. Explicit
RAM and MMIO addresses are separate. The bounded proof contains selected
instructions and data, not either complete firmware image.

The preceding validation pass establishes that the local handler consumes the
low 16 bits and accepts **15–1000 inclusive**. Keep the canonical four-byte
value encoding; this result does not add an on-air two-byte form.

## 1. Storage success and controller propagation are separate branches

RKOF `0x96e74` calls property setter `0xa2cc0`. A nonzero status is logged;
execution then rejoins the same continuation at `0x96e8a`. The valid handler
does not return immediately on a storage failure, nor does the setter's
unchanged-value return prevent the later controller branch.

The controller branch has additional gates:

1. Peer lookup through `0x1ceea2 → 0x77378` must return an object.
2. Its halfword at `+8` must be nonzero.
3. Descriptor query `0x783b0` must return zero.
4. Connection lookup `0x1cf1de → 0x5fb40` must return zero.

The successful continuation constructs this six-byte payload at
`0x9707e–0x97092`:

| Offset | Width | Producer |
| ---: | ---: | --- |
| 0 | u16 LE | First halfword of the returned connection object |
| 2 | u16 LE | Original validated ReceiveBuffer value, retained in `r8` |
| 4 | u16 LE | Descriptor halfword obtained from the prior query |

It submits internal operation **`0x35`** through `0x2fe68` with ordering
callback `0x2fe2d`. The request builder preserves the opcode, six-byte payload
and callback in its queued request. The sender at `0x2fbbc–0x2fbce` ORs the
operation with `0xfc00`, truncates to 16 bits, and calls command API `0x61af8`
with **`0xfc35`**. The first and third fields' complete public protocol names
are not assigned here; the controller's actual uses are closed below.

This is **an internal controller command**. It is not AACP opcode `0x35`, an
alternative phone encoding of control `0x0B`, or an established host reset
command. Queue completion and actual interprocessor delivery are outside the
segmented replay. Other valid-handler branches remain separate, including
the peer category update and conditional internal operation `0xE2`.

## 2. A separate controller dispatch table resolves FC35

ACIB dispatcher `0x18964` does not use its 446-entry main table for every
opcode. The original range test selects an alternate table when
`uint16(opcode + 0x3f0) < 0x8d`, exactly **`0xfc10–0xfc9c`** inclusive.

| Item | Location / result |
| --- | --- |
| Alternate key table | `0xf1d50`, 35 halfwords |
| Alternate function table | `0xf1cc4`, 35 pointers |
| FC35 entry | Index 32, key `0xfc35` |
| Handler | Thumb pointer `0x1f9f9`, code `0x1f9f8` |

Like the main table, key comparison masks to 14 bits, while upper bits affect
dispatch behavior. Merely searching the main table would miss this command.
The existing main-table result for FE09/FE0B remains valid.

The FC35 handler passes payload halfword 0 to real connection lookup
`0x5c2d4`. A matching active connection is required. Lookup checks the handle
encoding, an eight-entry map, a matching connection field and a connection
state in the allowed interval. Failure reaches the command-complete serializer
with status **2** and does not call the configuration function.

For a valid connection, its byte at `+7` selects the controller slot. Payload
halfwords 2 and 4 are passed unchanged to **`0x13058`**. The handler then
reaches the command-complete serializer with status **0**. This is the local
controller status at `0x1fcd8`; the replay stops that serializer and does not
establish receipt by RKOF or a host-visible AACP acknowledgment.

## 3. The command resets gap-monitor state, including on an unchanged value

Configuration `0x13058` uses RAM base **`0x1000b494`** and a **`0xc4`-byte
slot stride**. Its effects are direct stores, followed by a 64-byte zero fill:

| Destination | Effect |
| --- | --- |
| Selected slot `+0xb8` | Store the requested 16-bit value |
| Selected slot `+0xba` | Store the payload's third halfword |
| Selected slot `+0xbc` | Clear the previous matching-packet counter word |
| Selected slot `+0xc0` | Clear the last diagnostic counter word |
| Global base `+0x739` | Clear the shared history write index |
| Global base `+0x73c..+0x77b` | Clear all eight eight-byte history entries |

There is **no equality check** in this configuration function. Repeating a
valid FC35 with the same value still clears these words and the shared
history. Four original-instruction configuration cases, including unchanged
15, verify precisely these stores across the monitored 0x800-byte block;
neighboring slot contents are preserved. Three invalid-connection cases
verify no change to that block.

That does not make repeating AACP controls a demonstrated audio recovery
technique. The preceding gates and command queue remain relevant, and the
state cleared here belongs to the controller gap monitor. It is distinct
from the source-clock PI integral that the earlier target-update trace found
to be retained.

## 4. The value controls a packet-gap diagnostic threshold

The consumer in ACIB `0x12d74–0x12f48` explains the stored fields:

- A zero threshold bypasses this monitor. This is an internal branch; the
  validated host control does **not** accept zero.
- The packet halfword at `+0x14` must equal the configured selector at slot
  `+0xba` for the matching-packet timestamp and threshold comparison.
- The first matching sample initializes slot `+0xbc` without reporting a gap.
- Subsequent matching samples compute the **unsigned 32-bit counter
  difference**, divide it by **1000**, and compare that result against the
  stored request. Equality reaches the gap branch.
- On the returning continuation, matching samples update slot `+0xbc`.
  Samples traversing this enabled monitor, including a selector mismatch,
  append the packet selector and scaled low counter to the shared eight-entry
  history. The reporting case depends on the error interface returning, as
  explicitly supplied by the gap replay.

The counter comes from internal API `0x8c`. Its registered wrapper is
`0x80148`, leading to acquisition `0x7f204`, which reads latched hardware
counter registers. This closes the software producer. The physical unit of
those hardware registers is **not calibrated by this evidence**. The replay
therefore labels its supplied numbers as native counters and does not report
measured milliseconds, packet delays or acoustic latency.

The gap path also obtains diagnostic API `0x115` data. If its secondary
throttle permits reporting, it emits three trace calls and reaches error
interface `0x740a8` with **`0x806f`**. A nonzero last-diagnostic word activates
a further 64-bit-difference/divide comparison against `0x6acfc1`; the
comparison uses the signed low quotient word. The raw comparison is retained
without assigning a physical interval. The recent-diagnostic replay executes
the original integer-division routine and verifies suppressed reporting.
The gap path updates slot `+0xc0` even when this reporting is suppressed.

If error interface `0x740a8` returns, this local continuation reaches
`0x12f48` before packet delivery; the gap replay explicitly supplies that
return. Later generic error handling is unresolved, so this is not proof
that packet delivery continues under every production error policy. This
segment does not establish a buffer allocation, source-clock
target update, decoder reset, packet discard or a cure for distorted audio.
Other ReceiveBuffer branches may have additional effects and remain open.

## 5. Error 806F is not proved to be an inert print

The error wrapper at `0x740a8` calls a recorder and then `0x74304`. Because
`0x806f >= 0x8040`, that latter function sets a diagnostic latch at RAM
`0x100215f4 + 0x26`. If no first error is already recorded, it stores the
error at `+0x34` and a hardware counter at `+0x28`.

With a separate byte at `+0x38` enabled, a previously clear latch also reaches
backend `0x7513c` after writing control value 2. Later generic error handling
at `0x74364` is outside the replay. Four separate original-instruction cases
verify first-error retention and this conditional boundary, with the backend
reply controlled to zero. Consequently these findings must not be summarized
as “just logging,” nor as a proven reset or failure policy. Actual runtime
configuration and subsequent error handling remain unresolved.

## Reproduction and limits

```sh
python3 verify_source.py --rkof /path/to/rkof.bin --acib /path/to/acib.bin
python3 replay_receive_buffer_controller.py \
  --rkof /path/to/rkof.bin --acib /path/to/acib.bin
```

The standard-library verifier checks both complete input identities,
**42 bounded regions / 3,118 bytes**, 22 literal words and 17 instruction
anchors. It independently checks the alternate dispatch table, its ordered
keys, all 65,536 values of the table-selection predicate, the selected handler
and the RKOF opcode construction.

The **25 fixtures** execute original instructions using Unicorn 2.1.4:

| Group | Cases | Boundary |
| --- | ---: | --- |
| RKOF payload builder and opcode sender | 3 | Two disconnected instruction slices per value; queue and command API are stopped |
| ACIB real dispatcher, connection lookup and configuration | 7 | Synthetic connection RAM; command-complete and buffer release controlled |
| ACIB gap comparison/history | 11 | Synthetic packet context; time/diagnostic/trace/error APIs controlled; stops before delivery |
| ACIB diagnostic latch | 4 | Separate error stage; optional backend returns zero; stops before generic error continuation |

Gap cases cover values 15/150/1000 just below and exactly at the comparison,
first sample, selector mismatch, zero bypass, a throttled report and low-word
counter wrap. These are deterministic source fixtures, not a radio trace,
concurrent scheduler test or end-to-end AACP transaction. The configuration
cases run the original zero-fill routine. The raw firmware, captures and
private local paths are not included.
