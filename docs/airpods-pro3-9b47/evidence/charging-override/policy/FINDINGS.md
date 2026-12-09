# Timed full-charge override: downstream charging policy

## Result and scope

The stored `deocOff` window feeds the actual five-byte case-target computation in AirPods Pro 3 firmware 9B47. It can change the returned target from `80` to `100` while both the ordinary `0x3B` preference and its effective enable flag remain enabled. An independent OBC prediction can still hold the returned target at `80`; clearing that prediction allows `100` in the same fixture.

This establishes two distinct policy inputs. It does **not** establish a token that is consumed after exactly one charge cycle. The complete window consumer expires records by time. Replayed `CHARGED`, `UNDOCK`, and `TIMEOUT` session actions retain the window.

These are static findings and bounded offline executions of actual Thumb code. No device received a packet, and no physical charging cycle was measured. Hardware status, clocks, persistence, publication, timers, and diagnostic output are explicitly controlled or stubbed in the replay. The real case input enum and all physical charging constraints are not reconstructed here.

### Pinned source

| Field | Value |
|---|---|
| Image | AirPods Pro 3 9B47 `rkof.bin` |
| Length | 2,546,848 bytes |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Code | ARM Thumb; file offsets equal the addresses used below |
| Static verifier | Capstone 5.0.7 |
| Function replay | Unicorn 2.1.4 |

The complete manifest is [proof-spec.json](proof-spec.json). [bounded-proof.txt](bounded-proof.txt) contains annotated slices; [verification.json](verification.json) records the verified hashes, literals, calls, and direct-reference sets. [case-policy-replay.json](case-policy-replay.json) contains 19 asserted replay cases and the controlled-call inventory for each.

## The two-policy contrast

The replay executes the actual case-target routine at `0xb1b94`, its policy query at `0xb161c`, the effective-DEOC query at `0xb2b20`, the complete window consumer at `0xb2848`, and the actual OBC remaining-time provider at `0xb38c8`. Only the latter provider's clock, at `0xb36f4`, is supplied as a controlled input.

The common fixture has learned DEOC flag `1`, ordinary `0x3B` preference `1`, effective enable preference `1`, raw current and previous case inputs `0`, and zero responses from two hardware-status callbacks. The human meaning of raw case value `0` is **not assigned**. For active-window cases, the collection contains one record starting 60 seconds before the controlled current time, with an eight-hour duration.

| Window | OBC remaining time | Effective DEOC | Target byte | Duration in response | Ordinary preference |
|---|---:|---:|---:|---:|---:|
| Absent | 0 ms | 1 | 80 | 0 ms | 1 |
| Absent | 10,800,000 ms | 1 | 80 | 0 ms | 1 |
| Active | 0 ms | 0 | 100 | 0 ms | 1 |
| Active | 10,800,000 ms | 0 | 80 | 10,800,000 ms | 1 |

The OBC fields are seeded as a prediction duration, remaining duration, and deadline. Their presence is evaluated by the real provider rather than a substituted boolean. An additional case begins with the active-window/OBC-present combination, executes the actual OBC clear function `0xb3864`, then queries the case target again. The target changes from `80` to `100`, all three 64-bit OBC fields are zero, and both DEOC preference bytes remain `1`.

This replay begins at the OBC clear helper. The incoming custom-command descriptor, `0x20000` payload, and preference-preserving host operation are investigated separately. A direct helper call is not a Bluetooth packet acceptance test.

### Data flow into the case response

`0xb2b20` starts with the learned flag at `[0x201147dc + 0x4c] + 0x2e`. When `0xb2848` reports a present window with zero whole hours until its start, the query clears only the returned effective flag. It does not write either preference byte.

`0xb161c` copies that effective flag into case-policy object byte `+0x2e`. It independently calls `0xb38c8` and writes the returned OBC duration at `+0x17`. The case-target routine also independently derives its OBC-present byte `+0x2d` before assembling the boolean decision inputs. Its final lookup table at `0x2300fd` contains `fe 50 64 ff`; the replayed fixture selects `0x50` or `0x64`. No meaning is assigned here to the two sentinel values.

At `0xb2030..0xb2044`, target `100` forces returned duration to zero. The case-request wrapper at `0x172b04` decodes the request, calls this target routine at `0x172b26`, and writes a five-byte response: 32-bit duration followed by the target byte. This connects the override to a case-target response, rather than only to an internal preference report. It does not prove that the case MCU has physically obeyed that target.

## Normal preference preservation and cancellation

| State | Address or path |
|---|---|
| Ordinary `0x3B` preference byte | `0x20061b04 + 0x1c` |
| Ordinary getter | `0xb2bf0` |
| Ordinary setter | `0xb2c0c` |
| Delayed preference application | `0xb269c` → `0xb20ac` |
| Effective enable preference | `0x20118b08 + 0x32` |
| Ordinary persistence key | `deoc` |
| Override collection | `0x2010ebe8`, reached through `0x201147dc + 0x50` |
| Override persistence key | `deocOff` |

The normal setter stores its byte, optionally synchronizes ordinary preference through peer message `0x7a`, schedules timer `0x8f` with delay `200`, and persists normal state. Its delayed callback maps ordinary value `1` to effective enable `1` and value `2` to effective enable `0`. `0xb20ac` returns immediately when the effective enable value is unchanged.

**Repeating ordinary `0x3B = 1` is not a demonstrated cancellation operation.** The replay executes the actual setter and delayed callback with an active window. The record remains byte-for-byte unchanged, and the next case query still returns `100`. The setter, callback, and traced effective-enable change path do not clear `deocOff`.

The standalone script also seeds the raw `0x3B` byte and effective enable byte explicitly and asserts that they remain `1` after every case-target replay. This avoids conflating the learned policy flag, the user's preference, and the temporary effective policy result.

### Constructed expired-record cancellation experiment

An additional offline experiment inserts a well-formed record for the same three-byte peer key with start `now − 7200 seconds` and duration `1 hour`. It executes the real record-store function `0xb32d4`, including replacement and sorted insertion, then the real consumer and case-target computation.

| Initial records | Replacement key | Result after store and consumer |
|---|---|---|
| Active `abc` | `abc` | Expired replacement is removed; collection empty; target 80 |
| Active `abc`, active `def` | `abc` | `abc` removed; `def` remains active; target 100 |
| Active `abc` | `def` | Expired `def` removed; active `abc` remains; target 100 |

This is a **constructed per-key cancellation experiment**, not an Apple-observed cancellation command or a physical test. The script starts at the record store and does not itself replay the complete `0x59` packet validation path. A record with a different peer key remains active in the two-key fixture; this is not a global cancellation command or an exhaustive multi-host guarantee. Clearing a DEOC record also does not restore a previously cleared OBC prediction. It should therefore not be advertised as an established global “Cancel charge to full” command.

## Window consumption and lifetime

The complete consumer at `0xb2848` requires a window object, a nonzero current-clock result, and transient guard `0x20114088 + 0x5a` equal to zero. It can also use a nonzero controlled-time override at `0x201147dc + 0x5c`.

The collection has a version byte at `+8`, a count at `+9`, and 13-byte records at `+0xa`, with a record-array pointer at `+4`. A record consists of a three-byte peer key, 64-bit start, and 16-bit whole-hour duration. The store compares the key with bytes `3..5` of its six-byte peer argument and replaces an existing record for that key. The collection holds up to ten records, sorted by descending start time. The consumer examines the **last**, earliest-starting record.

The three-byte key is not read by the consumer. There is no current-connected-host lookup or per-host eligibility check anywhere in this function. The replay uses an arbitrary key and synthesizes no connected-host state. After acceptance, this policy calculation therefore depends on local stored data and clock state. Complete real-world behavior after phone disconnection, lid closure, deep sleep, reboot, or power removal is not established by this function replay alone.

For each selected record, the consumer calculates `end = start + hours × 3600`:

- Inside the interval, including exactly `end`, it returns a present window with zero whole hours until start.
- After `end`, it deletes that record through `0xb34d8`, persists the modified collection, and checks the next record.
- Before `start`, it returns the floor of `(start − now) / 3600`, subject to a future-gap bound. Consequently, a start less than one hour in the future can already suppress effective DEOC: the caller treats a present result with zero whole hours as active.

The replay checks one second before start, one hour before start, exactly the stored end, and one second after end. It confirms `100`, `80`, `100`, and `80` respectively, with expired record removal in the final case. These are stored-record boundaries; the separate receipt-handler analysis determines how host start/end timestamps become the integer-hour record.

### Session completion does not consume this record in the traced path

The action-name table identifies `0xb1a18` action `1` as `CHARGED`, `2` as `UNDOCK`, and `3` as `TIMEOUT`. Physical-event code calls the wrapper `0xb1b78` with `1` at `0x16b05c` and `2` at `0x16a534`; the timeout callback calls it at `0xe9456`.

All three actual action routines are replayed with an active window. They update runtime session state, and their hardware/publication callbacks are stubbed. In all three cases the window remains, ordinary preference remains enabled, and a subsequent case-target query returns `100` under the controlled fixture.

The static direct-reference scan finds indexed record deletion only from expiry, same-key replacement, capacity eviction, and a debug command. Whole-collection clear is reached from invalid boot-state recovery or a broader policy reset; that reset also has debug callers. This scan covers syntactic direct `BL`/`B.W` references, not every possible indirect control flow. It supports the narrower conclusion that the traced completion/undock routines do not implement a one-charge-cycle expiration mechanism.

## Persistence and earbud synchronization

The `deocOff` persistence writer is `0xe9470`; its loader is `0xe9498`. Boot code at `0x181ebe..0x181efa` checks the loaded version and 132-byte size. Invalid or missing state follows the collection-reset path. This establishes that the firmware contains persistence and reload behavior, not that every real power transition has been tested.

`0xb2e84` exports the 132-byte collection through `0xb358c`, then sends peer message `0x7b` with secondary routing value `0x92`. Accepted local writes can invoke it, and connection synchronization also invokes it. Boot registers `0xb27ac` as the `0x7b` receiver; ordinary preference has separate message `0x7a` and callback `0xb2774`.

The actual `0xb27ac` import is replayed with a valid 132-byte, version-1 collection. It copies the records/count, invokes persistence, and permits the next case query to return `100`. Length 131 and version 2 are separately rejected in the bounded replay. Other malformed inputs are not tested or recommended.

This is evidence of **earbud peer replication**. It is not proof that the case MCU stores the original `0x59` record. The traced case-facing data is the computed duration/target response.

## OBC cancellation flag is not a durable disable preference

The actual OBC provider `0xb38c8` obtains a 64-bit clock, derives remaining time from the token deadline at `0x20116908 + 0x40`, stores remaining duration at `+0x38`, and retires an expired token through `0xb3864`. The clear helper zeros six words, representing original duration, remaining duration, and deadline. The persistence key for those 24 bytes is `obctknv`.

The zero-token path can set byte `0x20114088 + 0x5f`. Its traced read is in status serialization at `0x173550`, parallel to active-window status handling. It can invoke `0xb21a0` to clear a runtime session latch and contribute a bit-5 indication at output `+0x3c`, with an additional condition from `0xdd330` whose full semantics are outside this proof. Neither the OBC provider nor the case-target routine reads this byte as a durable preference that blocks future predictions.

Calling it a cancellation/status indication is supported. Calling it a persistent OBC-disable switch is not. A newly supplied prediction must be investigated independently; this evidence does not justify assuming that future host plans are automatically ignored for the entire DEOC window.

## Reproduce

Supply the separately obtained, hash-matching firmware image. No firmware image or binary patch is included here. Install the two Python dependencies in a local environment, then run:

```sh
python -m pip install capstone==5.0.7 unicorn==2.1.4
python verify_policy.py --rkof /path/to/rkof.bin --out /path/to/results
python replay_charge_policy.py --rkof /path/to/rkof.bin --out /path/to/results
```

The verifier checks 40 bounded regions, 18 literals, and 25 direct calls against the pinned source. The replay checks 19 named cases with an instruction cap per call. Each script rejects a firmware image with the wrong length or SHA-256.

The Unicorn A15 setting supplies an instruction-set profile with `UDIV` support; it is not a hardware CPU-identification claim. All RAM starts zero, followed by explicit fixture initialization. The JSON report lists every external stub and controlled provider and the calls used in each test. No network, Bluetooth, app, or device operation is performed.
