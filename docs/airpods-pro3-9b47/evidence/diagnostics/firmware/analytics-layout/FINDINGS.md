# Additional analytics and interval diagnostic reports — AirPods Pro 3 / 9B47

## Result and boundary

The pinned RTPF firmware contains **five confirmed internal families carried by analytics HID Input report 2**: `6`, `7`, `8`, `13`, and `14`. It also contains a separate **HID Input report 13**, an 85-byte summary of an explicitly collected IED diagnostic interval. **HID report ID 13 and report-2 family 13 are different messages.**

The newly traced messages are suitable for **passive, narrowly bound offline decoding**. They have not appeared in the five supplied recordings. This work performed no device communication, app changes, APK builds, or changes to the delivered 0.1.6 release. Native IED start/stop payloads below are evidence, not commands that were transmitted or automatic steps for the app.

Every firmware offset below is a **raw file offset in `rtpf.bin`**, little-endian Thumb code where executable; it is not a host VM address. Exact image:

- Size: 238,176 bytes.
- SHA-256: `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`.
- Analytics descriptor: file offset `0x3128c`, 34 bytes, SHA-256 `a94deda9e75f623d47c81e3dd1628c98233c5391406b66088fa0fe115724c821`.

`diagnostic-schemas.json` is the machine-readable layout and control receipt. `proof-regions.json`, `diagnostic-verification.json`, and `firmware-proof.txt` give bounded source identities and instruction excerpts. The supplied verifier checks 82 byte identities, pointers, selector targets, lengths, names, and schema relationships. Semantic conclusions still rely on the reviewed instruction flow; the verifier does not claim to decompile the firmware automatically.

## What the recordings contain

The separate literal-packet inventory, `capture-inventory.json`, SHA-256 `961ff676ab833626e4964c0a6a8a39e903784558c1b7cb60989a140f5f27868e`, found:

| Capture identifier | App | Analytics inputs |
|---|---|---|
| `160153` | 0.1.3 | None |
| `164613` | 0.1.3 | None |
| `172306` | 0.1.3 | None |
| `183008` | 0.1.4 | 4 report-2/family-8 and 6 report-2/family-13 |
| `190311` | 0.1.5 | 8 report-2/family-8 and 21 report-2/family-13 |

There were zero inventory parse errors in these five inputs. No HID report 13, report-2/family-6, -7, or -14 was present. `capture-presence.json` includes all five exact ZIP hashes and these bounded counts without packet archives or device identifiers. These counts reuse the already completed literal-packet inventory; they do not represent a new hardware experiment or prove absence under other conditions.

## Binding and namespace

The analytics descriptor declares only two **Input** reports:

| HID report ID | Payload bits excluding ID | Total bytes including ID |
|---|---:|---:|
| `0x02` | 1296 | 163 |
| `0x0d` | 672 | 85 |

It declares no Feature or Output report. Internal analytics module number `7` is selected by sender `0x155cc`; this is **not the session service route**. The captures use route 3 for `analytics` and route 7 for `ied`. A decoder should identify the name, vendor, and exact descriptor, then use that session's route. Do not equate any of these numbers with a physical bud side.

A hidden analytics selector `0x80` has storage/readback code at `0x15588–0x155c2`. It writes one byte to `0x20a03708` for a two-byte report payload and reads it for a one-byte selector payload. This investigation **did not establish a causal producer enable dependency** on that byte. The analytics sender has no direct check of it. The reviewed gesture reports already arrived without a newly invented analytics enable write. This hidden byte should not be called an established enable control.

## Separate HID report 13: IED interval statistics

### Proven framing and source

Adapter `0x2251c` requires exactly `0x52`/82 source bytes. It constructs:

```text
wire[0]       = 0x0d
LE16(wire+1)  = 82
wire[3:85]    = 82 source bytes
```

The adapter uses a larger local temporary, but shared sender `0x22578` reads the encoded length and sends **82+3=85 bytes**. It does not send the unused local tail. The source is the IED algorithm interval structure at `this+0x824`; method `0x2ac8` builds it and calls the reporter's vtable slot `+0x10`, resolved to `0x2251c` by vtable `0x31da4`.

All 18 identified fields are **IEEE-754 little-endian float32**, including the unaligned wire offsets. Keep the 82 source bytes in the original log. No physical calibration, sensor axis orientation, transmitted sample count, interval duration, or wall-clock timestamp has been established for this payload.

### Exact field map

| Wire offsets | Fields, in order | Producer meaning |
|---|---|---|
| `3, 7, 11, 15` | A minimum, maximum, mean, population SD | Native IED type-7 input channel A |
| `19, 23, 27, 31` | B minimum, maximum, mean, population SD | Native IED type-7 input channel B |
| `35, 39` | Acceleration input-axis 0 mean, population SD | Firmware input order; physical orientation and units unproved |
| `43, 47` | Acceleration input-axis 1 mean, population SD | Same |
| `51, 55` | Acceleration input-axis 2 mean, population SD | Same |
| `59, 63, 67, 71` | A/B-derived minimum, maximum, mean, population SD | Clamped ratio, with producer default for zero divisor |
| `75–84` | 10 uninterpreted bytes | Reset zeroes them; reviewed flush does not populate them |

**Collection-window limitation:** reset method `0x2a12` does **not** clear channel B's M2/mean/count at algorithm offsets `+0x8d8`, `+0x8dc`, and `+0x8e0`. It clears the corresponding A, acceleration, and ratio running statistics and reseeds B min/max, but B mean/SD can include earlier collection periods. This is a proved omission in this reset path, not a live-demonstrated firmware bug or proof that no other path ever clears those fields. Do not describe every value as belonging exclusively to the latest E9→EA interval.

The mean/M2/count updater at `0x590a` is Welford's recurrence. The interval flush computes `sqrt(M2/n)` using helper `0x2ea46` and `vsqrt.f32` at `0x17e8`; it outputs `0.0` for `n<2`. These are **population standard deviations**, not sample standard deviations or RMS values. Counts remain in the algorithm object and are not among the transmitted fields identified here.

The three acceleration means/SD pairs come from the same three float inputs that subsequently populate the `[IED] Acc: %d, %d, %d` debug values. The shared input path is at `0x1f30–0x202c`, and the named debug consumer at `0x23e2–0x23f0`; the string is at `0x33ffc`. This supports the acceleration interpretation but does not establish g-units or left/right orientation.

The two other channels enter the type-7 branch at `0x1dfe–0x1ee6`. Both must pass the source acceptance checks before statistics are updated. The producer uses bounds `-100.0` and `24565.0` and clamps accepted values before accumulation. Their physical units and specific optical/skin-detection channel identities are not established here; use A/B labels. The ratio path at `0x2292–0x22f2` uses a default `10.0` if B is zero and bounds `[-200.0,200.0]`. Thus the reported ratio statistics are not an unrestricted mathematical quotient. Min/max trackers are seeded from the algorithm's bound/current-state fields at reset; publish the producer values, not independently recomputed extrema.

### Exact native start/stop chain

The IED descriptor is at `0x31cd8`, length 41. Its initialized registry entry at `0x39fd4` points to request handler `0x221c9`; the adjacent entry at `0x39fd8` points to that descriptor. Handler `0x221c8` dispatches firmware request opcode `0x80` to `SpockEngineCore::setReport` at `0x4624`, or `0x81` to getReport at `0x4a9c`. The actual report bytes start at firmware request structure `+8`; this offset is not a complete host/AACP packet specification.

| IED report payload | Direct firmware evidence | Effect |
|---|---|---|
| `e9 00` | Native builder `0x2218a–0x221be`; setReport table target `0x493a` | Enqueues pair `[0,1]`; worker invokes start/reset |
| `ea 00` | Same native builder; setReport table target `0x4854` | Enqueues pair `[0,0]`; worker invokes stop/flush |

The second zero byte is present in the firmware's own two-byte construction. It should not be replaced with a guessed parameter or an unrelated analytics control. The setReport cases themselves do not examine that second byte.

The queue consumer `0x4090–0x40b4` resolves the start/stop pair to algorithm vtable slots `+0x2c`/`+0x30`, which point to `0x2a12`/`0x2ac8` in table `0x30d98`:

- **Start resets** the 82-byte interval structure and most associated running mean/M2/count accumulators (exception below), seeds min/max trackers, and sets collection flag `this+0x920` to one. Starting again discards an earlier interval. It does not merely subscribe a host callback.
- **Collection** adds statistics only when the normal IED source input paths run and their validity checks pass. No extra sample activation or guaranteed rate is proved by the start operation itself.
- **Stop serializes and emits** the report if the reporter pointer is present, then clears the collection flag. It does not continuously stream report 13. The stop method has no guard requiring the flag to be one and does not reset all accumulated statistics afterward. Repeating stop may emit the same or stale interval; it is not a demonstrated harmless no-op.
- **No demonstrated prior-state readback:** both IED getReport selectors `E9` and `EA` go to the unsupported-report path `0x4b38`. The test app cannot promise to restore someone else's prior collection state from these controls.

The descriptor advertises Feature report 1, **not E9/EA**. The native implementation nevertheless contains the request handler and native payload construction above. That is strong evidence for an optional, explicitly initiated future diagnostic experiment, but it is not live verification that a particular Android host route accepts those writes. Keep the already verified transport framing and descriptor binding; do not send a guessed full packet or enable these requests during ordinary capture initialization. An eventual experiment must own a start/stop interval and label its resulting report as diagnostic statistics, not raw stem telemetry.

## Other report-2 families

All families use report ID 2, encoded payload length `0x00a0`, total length 163, zero-initialized bytes 3–18, and an LE16 internal family at wire offset 19. These family-specific layouts must not be interpreted by the gesture decoder solely because their report ID is 2.

### Family 6: IED completed-state statistics

Serializer `0x224b8` copies 40 source bytes to wire offsets **49–88** and a separate word to **141–144**; the rest of the reviewed body remains zero. Source method `0x4474`, named `_submitDailyDiagsStat` by its firmware log string, builds ten four-byte entries:

| Entry field | Wire offset | Type |
|---|---|---|
| Completed-state interval count | `49 + 4*i` | LE u16 |
| Quantized accumulated duration | `51 + 4*i` | LE u16 |

The producer converts each unsigned 64-bit accumulated tick duration to float, divides by `1,000,000.0`, truncates, and coarsens the integer downward to two decimal significant digits before storing its low 16 bits. Keep the unit name `duration_ticks_div_1e6_decimal_quantized`; seconds require an independently established clock rate. Counts and durations have the width/wrap/truncation limits of this serializer.

The state names are from table `0x30e10`, used by the same state logger at `0x428c`:

| Index | Firmware state name |
|---:|---|
| 0 | `DISABLED` |
| 1 | `IN_EAR` |
| 2 | `IN_EAR_DETECT` |
| 3 | `TABLETOP` |
| 4 | `IN_CASE_LID_CLOSED` |
| 5 | `IN_CASE_LID_OPEN` |
| 6 | `OFF_EAR` |
| 7 | `POCKET` |
| 8 | `IN_EAR_MAYBE` |
| 9 | `IN_EAR_TWO_LEDS` |

Accounting `0x3da6–0x3dea` increments the **previous** state's count and elapsed duration when its state changes. Therefore these entries summarize completed intervals; they are not instantaneous wear status or guaranteed complete occupancy durations for an interval still open at flush time. The word at wire 141 originates in IED core `+0x40`; its semantic meaning remains unassigned.

The source method **resets the ten accumulated counts/durations** with `0x593e` after building the payload. It can run from a periodic condition at `0x3e10–0x3e3c` or IED setReport selector **E2** at `0x4964`. E2 is a mutating flush, not a feature read. No active request is proposed in this follow-up; passive decoding is sufficient.

### Family 7: sampled Neo summary

Builder `0x268cc` can emit a summary with useful baseline fields plus driver statistics. It first advances an LFSR state and takes a modulo using config `+0x190`; non-selected samples are skipped. The call site at `0x2687c` depends on the force algorithm's `+0x16c` flag. This is not a guaranteed per-gesture message.

The builder requests driver statistics through virtual method `+0x2c`, whose implementation `0x27c98` requests report **E3** from the underlying driver. No direct host E3 command is proposed; that is an internal producer dependency. It also calls force algorithm method `0x29854`.

| Wire offsets | Bounded interpretation |
|---|---|
| `29,31,33,35,41,43,45` | Unsigned halfwords passed through decimal coarsening helper `0x281f0`; detailed driver counter names unresolved |
| `37` | Signed16 converted baseline minus configured reference |
| `39` | Signed16 converted force baseline |
| `47` | Raw u16 from touch-object `+0x2ac`; meaning unresolved |
| `49` | Signed32 sign extension of touch-object s16 `+0x2ae`; meaning unresolved |
| `53,57,61` | Zero-extended driver u16 values stored in 32-bit slots; meaning unresolved |

The baseline pair's byte order is deliberate: the builder rotates the two halfwords returned by `0x29854` before writing offset 37. The fields are algorithm-domain values, not gram force or the raw D2 baseline. Preserve the unresolved words numerically/raw; do not infer friendly counter names from plausible values. Body bytes 21–28 and 65–162 are zero in this builder. Strict passive decoding also checks that the signed32 value at49 is within signed16 range and that the upper16 bits of slots53/57/61 are zero; these are proved extension forms, not unrestricted32-bit counters.

### Family 14: water-ingress lockout algorithm telemetry

The producer is `_evaluateWaterIngressLockout` code `0x2a190–0x2a34a`; the serializer is `0x26da8`. The force pipeline gate at `0x2858a–0x2859c` requires configuration byte `+0x1c6 == 1` and passes **signed16** input A from force-object `+0x176` and input B from `+0x174`. The algorithm can queue subtype 1 or 2 and increment their separate counters. This is an algorithm's diagnostic event, not an independently calibrated physical water measurement, moisture percentage, or damage indication.

| Wire offset | Type | Source-backed interpretation |
|---:|---|---|
| 21 | u16 | Algorithm subtype, producer values 1 or 2 |
| 29 | s16 | Input A minus selected reference |
| 31 | s16 | Input A |
| 33 | s16 | Input B minus selected reference |
| 35 | s16 | Input B |
| 37 | u16 | Subtype-2 count |
| 39 | u16 | Subtype-1 count |

The counter ordering comes from a 16-bit rotate of the packed two-counter word at `0x2a32e–0x2a336`; it must not be guessed from ascending subtype numbers. The producer places the leading subtype at byte 21 and copies the remaining 12 bytes to offsets 29–40. **Unlike family 13 swipes, it does not duplicate six bytes into 23–28.** Bytes 23–28 and 41–162 are zero-initialized. The queued 14-byte source is copied and then cleared by `0x2a0a0–0x2a0de`/`0x2a16c`.

### Previously reviewed families 8 and 13

These remain the only analytics families with native fixtures in the supplied captures. Family 8 carries force classifications; family 13 carries swipe classifications. The existing 0.1.6 decoder supports the reviewed classifier pairs 1/3 and 5/6. This follow-up adds **no double-/triple-press enum claim for codes 2 or 4** and does not change the prior result that the swipe coordinate recorded at classification is **not** the finger-lift endpoint.

## Implementable passive scope

A separate offline decoder can safely identify the exact descriptor plus these exact lengths/header shapes, expose the source-backed fields above, and leave all other bytes and unknown families available verbatim. New families have firmware fixtures only; synthetic examples must be labelled synthetic and must not be counted as device validation.

For report 13, export finite float values together with their original four-byte bit patterns; retain NaN/infinity or unfamiliar tails as raw evidence rather than producing invalid JSON or claiming measured values. For family 6, use firmware state names with the completed-interval and quantization limitations. For family 7, retain unknown counter names as offsets. For family 14, describe the algorithm subtype and raw signed values without reporting detected physical water as fact.

The direct sender routes reviewed here are the Spock wrapper `0x22578 → 0x155cc` and Neo callback `0x27d0c → 0x155cc`, plus their builders. The five-family inventory is scoped to these traced producers in this pinned RTPF image. The generic transport can carry dynamically supplied data; this is not a promise that every firmware image, driver, or host will use only these families.

## Reproduction

Place the six evidence files and verifier together. The original firmware is intentionally excluded. With the exact image available locally:

```sh
python3 verify_analytics_diagnostics.py --rtpf /path/to/rtpf.bin --out /path/to/reproduced-evidence
```

This uses only Python3's standard library. To regenerate the bounded disassembly as well, install Capstone in the chosen Python environment and add `--disassemble`:

```sh
python3 verify_analytics_diagnostics.py --rtpf /path/to/rtpf.bin --out /path/to/reproduced-evidence --disassemble
```

The script resolves its schema and proof-region inputs relative to its own location. It rejects a different firmware hash before interpreting offsets. It does not load the original private captures, access a device, send a command, or alter application sources. `SHA256SUMS` records the allowlisted package files; exploratory disassembly scratch files are not part of this receipt.
