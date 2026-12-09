# Controller statistics: dispatch, destructive reads and a bounded error ring

Static RE of supplied AirPods Pro 3 / 9B47 images, 9 December 2026. This pass
extends the earlier RKOF command-name/queue trace into the **ACIB controller
implementation**. Nothing was sent to a device. These are earbud-internal
controller commands; no Android-to-earbud bridge is established.

## Source identities and address interpretation

| Image | Bytes | SHA-256 |
|---|---:|---|
| RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| ACIB | 1,066,208 | `c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047` |

Addresses are file offsets unless explicitly called RAM addresses. ACIB's reset
vector at file `+4` is `0x109`, entering the Thumb code at `0x108`. Its
PC-relative literals, registered handler pointers and decoded call targets
independently support the zero-based code interpretation. RAM addresses are not
treated as file offsets.

`controller-evidence.json` holds selected bytes, branch targets and table
entries. `bounded-proof.txt` records the reviewed disassembly. Run
`verify_controller.py --rkof /path/to/rkof.bin --acib /path/to/acib.bin` with
Python 3.12 to check the pinned images and those assertions. The verifier uses
the standard library, sends no requests, and does not emulate firmware.

## The controller handlers are now identified

RKOF's named `rf_sink_read_stats` and `rf_read_error_stats` branches build
zero-payload commands `0x209` and `0x20b`. The common sender ORs these with
`0xfc00`, producing controller opcodes `0xfe09` and `0xfe0b`.

ACIB's dispatch at `0x18964` selects opcode keys at `0xf1928` and handler
pointers at `0xf1230` for these commands. It compares the lower 14 bits;
the upper key bits also control dispatcher behaviour. The registered table
contains 446 entries and is strictly ordered after the comparison mask.

| Controller opcode | Key index | Handler | New result |
|---|---:|---:|---|
| `0xfe09` | `0xb1` | `0x1e8ac` | Serializes 74 data bytes, then clears its collected state |
| `0xfe0b` | `0xb3` | `0x1eb20` | Returns a 244-byte error-ring snapshot and consumes its pending-count accounting |
| `0xff67` | `0x14c` | `0x1c3cc` | Registered target of RKOF's separate `enable_audio_stats` command |

The third command is not just a Boolean payload: RKOF `0x72fe0`–`0x73010`
parses three arguments, serializes three 16-bit words and submits six bytes.
Their complete operational semantics are outside this result. No instruction
here authorizes treating these controller opcodes as AACP commands.

## Sink statistics are cleared after response submission

`0xfe09` obtains the state pointer from `0x60288`: RAM `0x1000de04`. Its
handler combines fields and computes several ratios into a **74-byte data
payload** at `0x1e8ac`–`0x1e9c8`. The size excludes the response's HCI event
framing, opcode, status and command-credit fields.

Immediately after calling response helper `0x1fd56`, execution calls
`0x60290`. That routine zero-fills `0x6b` bytes at the same state address and
then zeroes byte `+0x6b`: **all 108 bytes of this collection state are cleared**.
There is no branch around that clear based on the response helper's return
value, nor a wait for a remote host to confirm receipt.

This establishes a destructive observation boundary. Repeated reads must not
be interpreted as independent samples of a monotonically increasing lifetime
total. Another reader can also change the apparent interval. It does not
establish that every serialized field is a counter, that the collection is
atomic, or that a successful response was delivered over Bluetooth.

The updater at `0x5fe48` first calls `0x62030`; a nonzero result skips its
collection body. That helper uses an initialized callback-bearing object and
returns 1 when it is inactive. Thus the compiled read handler alone does not
prove that this state is populated during ordinary Classic AAC-ELD playback.
The meaning and units of individual fields remain unassigned.

## Error statistics contain thirty records, with consuming read accounting

The `0xfe0b` handler calls `0x874b4` and then supplies exactly `0xf4` (244)
bytes to the same response path. This is a fixed RAM block at `0x10001b5c`:

| Payload offsets | Shape | Proven behaviour |
|---|---|---|
| `0..239` | Thirty eight-byte slots | Ring records; unwritten/stale slots must not all be counted as new events |
| `240` (`0xf0`) | u8 | Current write index, wrapping at 30 |
| `241` (`0xf1`) | u8 | Pending record count, capped at 30 by the writer |
| `242..243` | Two u8 fields | Flags consulted by the writer; no public feature names assigned |

Writer `0x87318`–`0x87398` advances the ring index before writing the record.
The eight-byte record contains one 32-bit caller value, then four one-byte
values derived from other arguments. This pass does not label the first word
as a time unit or assign names to the error bytes.

The snapshot getter copies all 244 bytes and retries if the observed write
index changed during the copy. It then uses a critical-section path and sets
the **live** pending count to the modular index distance since the copied
position. With no intervening writer that becomes zero; with a few new records
it retains that number. The copy handed to the caller preserves the earlier
pending count, while the actual record slots are not cleared.

The bounded proof includes critical-section helpers `0x6dc88` and `0x6dd04`.
Their calls into `0xe5862` and `0xe5874` save/conditionally set and restore
`PRIMASK`; those instructions require Thumb M-class decoding. This supports
the interrupt-masking claim for the accounting update, not atomicity of the
preceding whole-block copy.

Consequently this is not a passive lifetime-error counter, and it is not the
same reset behaviour as `0xfe09`. Re-reading can return the same slot bytes
with different pending-count metadata. A full ring wrap can hide the number
of intervening events; a stable index check does not prove a globally atomic
snapshot or an unlimited lossless log.

## AACP PERF_STATS is not a demonstrated request path

The repository names AACP opcode `0x50` as `PERF_STATS`. In the **reviewed
incoming RKOF AACP dispatcher** at `0x79228`, its switch entry at `0x79360`
is `0x169`, leading directly to default target `0x79594`. That target cleans
up the parsing object and returns. There is no opcode-specific getter in this
case.

This is a specific bound on one receiver, not proof that no outgoing
performance message, alternative service or engineering route exists. It
does show that sending a bare `0x50` here cannot be justified as an established
way to read either controller statistics or DSP PLC/gap properties.

## Practical implication

A future diagnostic bridge must retain the origin, exact response size and
read semantics of each source. DSP node counters, controller sink summaries
and the controller error ring have different collection/reset boundaries.
Their numeric namespaces cannot be substituted for one another. This pass
provides a reproducible controller-side foundation, while normal phone access
and the relationship to this user's interference test remain unobserved.
