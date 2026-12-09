# Clock and validation for the 9B47 temporary charging window

## Result

The clock ambiguity in the original `0x59` research is closed for the ordinary synchronized firmware path. The DEOC window compares its two little-endian 64-bit values with the **UTC Unix seconds supplied by AACP `0x1B`**, advanced using the device's monotonic microsecond timer. It does not use a boot-relative epoch, Apple 2001 epoch, milliseconds, or timezone-adjusted local seconds.

The Unix epoch is independently grounded in the host writer and pinned capture researched in the sibling `host` and `capture` evidence. The firmware chain below grounds the absence of an epoch conversion and the shared clock used by `0x59`.

There is a material malformed-command side effect: some rejected window commands set a shared charge-policy guard but do not schedule its normal clearing timer. This is a reason to validate an encoder strictly and synchronize the clock before issuing a window. No command was sent to a device in this research.

## Exact source

AirPods Pro 3 9B47 earbud RKOF, 2,546,848 bytes, SHA-256:

`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.

Addresses in this document are raw firmware offsets. `proof-spec.json` pins 18 code regions (916 bytes) and seven literal/table values. `bounded-proof.txt` renders the exact instructions. `replay_clock_window.py` executes the unmodified firmware instructions with the explicitly listed external hooks; `replay-results.json` records **19 passing cases**.

## AACP `0x1B` reaches the clock used by `0x59`

| Stage | Exact anchor | Evidence |
| --- | --- | --- |
| Dispatch | Table halfword `0x792f6 = 0x3f4` | `0x792c2 + 2 * entry = 0x79aaa` for opcode `0x1b` |
| Parse | `0x79aaa..0x79afa` | Two little-endian u32 values, u16 text length, then text; text length must be below 256 |
| Callback | `0x79b74..0x79b82`, shared call `0x7a102` | Callback table slot `+0x50` receives the original parsed structure |
| Install | `0xe2ab0..0xe2ab4`; literal `0xe2ba8 = 0xe3115` | Installs Thumb callback `0xe3114` |
| Apply | `0xe3114..0xe311a` → `0x97c18` | Passes structure to the clock application function |
| Numeric base | `0x97c98..0x97cb8` | Nonzero seconds and nonempty text required; `base_us = seconds * 1_000_000 + microseconds` |
| Clock state | `0xd8a04..0xd8a3c` | Stores numeric base, monotonic snapshot, source `1`, and a separate timezone offset |
| UTC getter | `0xd8b5c..0xd8ba0` | `base_us + current_monotonic_us - captured_monotonic_us` |
| DEOC seconds | `0xd8ba8..0xd8bd2` | Divides UTC microseconds by `1_000_000`, returns the low 32-bit seconds value |
| Window handler | `0xb2d68` | Calls that same seconds getter |
| Window consumer | `0xb285c`, `0xb2886` | Calls that same seconds getter, absent its own explicit policy-time override |

The supplied calendar text is used to parse a trailing `+HH:MM` or `-HH:MM` into a separate offset. The local-time getter at `0xd8c1c` adds it. **DEOC calls the UTC getter instead.** Replay of `+01:00`, `+00:00`, and `-05:30` strings produced identical DEOC seconds, with correspondingly different local-time seconds. Advancing the timer by 1,250,000 microseconds advanced the tested UTC seconds as expected, preserving the initial fractional microseconds.

The no-sync clock returns zero. An explicit firmware override flag at `0x20114108 + 0x58` selects the word at `0x20114ac8 + 0x20` instead; the replay verifies this separately. The ordinary `0x1B` writer does not set that override flag.

## Window validation, exactly

The subtype-1 handler at `0xb2d24` receives the bytes after the subtype, so its accepted length is 16. It loads `A` and `B` as two little-endian u64 values.

1. A persistence object and policy state must exist.
2. The remaining payload length must equal 16.
3. It computes the unsigned 64-bit difference `B - A`, divides by 3600, narrows the quotient to u16, and rejects a zero narrowed value.
4. It obtains current UTC seconds and sets the shared guard byte at `0x20114088 + 0x5a` to `1`.
5. It rejects `B < A`.
6. It rejects `abs(A - now) >= 4_298_400` seconds. Equality is rejected; 4,298,399 seconds in either direction is accepted by this validation.
7. It supplies `A` and the narrowed duration in hours to the record store at `0xb32d4`.
8. The accepted path schedules timer ID `0x90` with delay argument `200` if it is not already scheduled. Timer behavior is handled in the sibling policy evidence.

The wire's u64 endpoints do **not** make arbitrary durations meaningful. A 7,199-second difference stores one hour, a 65,536-hour difference is rejected after narrowing to zero, and a 65,537-hour difference stores one hour. All three are reproduced by executing the actual instructions, including the firmware's division helper.

## Rejection side effect

The zero-duration and bad-length checks precede the guard assignment and leave a previously clear guard clear. The reversed-end and start-proximity checks follow the assignment. Those failing paths return through `0x1ca096`, which only unwinds the stack. They do not execute the accepted-path timer scheduling.

The bounded replay confirms:

| Case | Stored record | Guard after return | Timer scheduled |
| --- | --- | --- | --- |
| Valid one-hour window | Start and one hour | `1` | ID `0x90`, argument `200` |
| Remaining payload length 15 | None | `0` | None |
| Window shorter than one hour | None | `0` | None |
| End one hour before start | None | `1` | None |
| Start at the exact rejected proximity boundary | None | `1` | None |
| Current Unix window with no prior clock synchronization | None | `1` | None |

This shows the state left by these function invocations. It does not establish that no unrelated firmware path can later clear the guard. Do not use deliberately malformed or stale-clock commands as physical-device probes.

## Implications for a future encoder

- Use UTC Unix seconds matching the ordinary `0x1B` synchronization path.
- Synchronize the current connection before a temporary-window write; a host socket write alone is not device acknowledgment.
- Validate start/end ordering and a small integral-hour interval locally. The firmware's u16 narrowing is not a suitable validation policy.
- Avoid windows crossing the 32-bit seconds wrap; the comparison clock itself is u32 even though the wire endpoints are u64.
- A persistent timed DEOC window and clearing the current OBC prediction are separate mechanisms. This clock result does not itself establish a one-charge lifecycle or prove physical charging to 100%.

## Reproduction

Install Python `capstone` and `unicorn` (verified here with Capstone **5.0.7** and Unicorn **2.1.4**), then run:

```bash
python3 extract_clock_proof.py --rkof /path/to/rkof.bin --out /path/to/proof-output
python3 replay_clock_window.py --rkof /path/to/rkof.bin --out /path/to/replay-results.json
```

Both scripts require the exact whole-image SHA-256 above. The replay executes the actual clock setters/getters, window handler, and unsigned division instructions. Timer hardware, logging, notification, persistence, secondary-peer routing, and scheduling are bounded hooks described in the script and report. It neither models a complete accessory nor measures charge current.
