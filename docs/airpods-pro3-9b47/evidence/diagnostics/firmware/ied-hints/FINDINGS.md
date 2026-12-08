# IED state hints: host-written flag, immediate publication, and later clear

## Main finding

The `_stateHint` byte in the 28-byte IED state report has a concrete
software-controlled source in the supplied 9B47 firmware. **IED SET selector
0xEB accepts exactly one byte, 0 or 1, writes it into the algorithm's hint
field, and immediately invokes the existing state-report producer for either
accepted value.** The input worker later consumes a pending nonzero hint and
clears it. This supplies no intrinsic gesture or physical wear-state meaning
for hint 1. [H3–H11]

A key correction to state-event interpretation follows: **a report with hint 0
does not, by itself, prove an autonomous state transition.** SET EB 00 can
publish the current unchanged state with hint 0. SET EB 01 can publish hint 1
immediately and leave it pending for a subsequent processed input, which can
produce another same-state report before the hint is cleared. These are
producer/control-flow conclusions, not a guarantee of how many external WX
packets will be delivered. [H4, H7–H11]

**GET EB is unsupported in this handler.** It does not expose a prior hint
value for a save-and-restore transaction. No EB command was sent to hardware
during this work. [H12–H15]

## Source and verification

This analysis is limited to the supplied RTPF image:

- Length: **238,176 bytes**.
- SHA-256: `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`.
- Core global pointer: `0x20a013a8`.
- Algorithm pointer: core + `0x10`.
- Algorithm state: algorithm + `8`.
- Algorithm hint: algorithm + `0x0a`.
- State-report hint field: byte **22**, including the external HID report ID.

The verifier pins the complete image and checks 21 instruction anchors,
13 branch destinations, 12 pointer/constant words, 3 strings and 3 selector
entries. The bounded disassembly covers 26 explicitly named regions. The
register and control-flow explanations below are the manual analysis that
those byte receipts support; assertions alone are not semantic proof.

References such as `[H4]` correspond to named regions in `bounded-proof.txt`
and `hint-evidence.json`. Only selected instruction ranges are disassembled;
dispatch tables, pointer values and strings are treated as data.

## Exact SET EB admission and result

`SpockEngineCore::setReport` starts at file offset `0x4624`. It reads the report
selector, advances the data pointer by one byte and computes the remaining
length as full report length minus one. Its 0xd0-relative dispatch table has
entry `0x01a0` for selector 0xEB, targeting **0x499c**. [H3–H4]

| Native report presented to the handler | Result |
|---|---|
| `EB 00`, exactly 2 bytes | Write hint 0 and immediately invoke the state producer |
| `EB 01`, exactly 2 bytes | Write hint 1 and immediately invoke the state producer |
| EB with a remaining payload length other than 1 | Native handler return `0x2c2` |
| EB with one payload byte greater than 1 | Native handler diagnostic/error path, return `0x2c2` |

Accepted requests reach the common success return **0**. These numbers are
**native handler return values**, not newly observed WX response statuses.
This pass does not assert an end-to-end wire error-code mapping. The malformed
length statement applies after an EB selector is available to this handler;
it is not a claim about a zero-byte request before outer transport validation.
[H3–H6]

At `0x49ae`, the accepted byte is written to algorithm + 0x0a. The conditional
branch at `0x49b0` skips only a debug-print block when the value is zero; it
does **not** skip event production. Both values proceed to the clock helper
at `0x49c0` and the call to state producer **0x428c** at `0x49ca`. The setter
does not clear the hint before returning, and it does not write algorithm
state +8. It overwrites a transient flag; it is not a side-effect-free read.
[H4–H5]

The image contains explicit supporting debug strings:

```text
[IED] IED State Hint: %d
[IED] SpockEngineCore unknown IED state hint: 0x%02X
[IED] SpockEngineCore::_state = %d %s, ::_stateHint = %d
```

The accepted input domain is a scalar **0/1**. The worker tests zero versus
nonzero, and the producer serializes the whole byte. No bitmask interpretation,
larger enumerated hint set or physical action label is established. A decoder
should preserve it as a u8, including unknown values, rather than inventing
meanings or discarding a future firmware variant.

## Initialization, consumption and clearing

The bounded trace identifies these concrete object-relative writes:

| Address | Write | Context |
|---|---|---|
| `0x38b6` | Zero u16 at allocated algorithm +0x0a | Constructor initializes hint and the following byte |
| `0x49ae` | Accepted byte 0 or 1 at algorithm +0x0a | SET EB |
| `0x3ed4` | Zero u8 at algorithm +0x0a | Worker clears a nonzero hint after input processing |

The constructor's allocated object is subsequently installed at core +0x10
at `0x3a6e`, establishing that its initialization applies to the same algorithm
field used by the setter and worker. This is a concrete writer trace, not an
exhaustive alias-analysis proof excluding every possible memory write in the
image. [H1–H2, H4, H9]

After invoking the algorithm's input method, the worker takes the state-report
path when **the method returned nonzero OR the current hint is nonzero**.
The traced ordinary optical input path returns the comparison of current state
at +8 and previous state at +9. Therefore a pending hint can reach the producer
even when that input caused no state change. The producer reads and serializes
the hint before the worker clears it at `0x3ed4`. [H7–H11, H16–H17]

A possible sequential history, assuming no intervening writes or concurrent
changes, illustrates the distinction:

1. The algorithm is in state X with hint 0.
2. EB 01 writes hint 1 and immediately invokes the producer for `(X, 1)`.
3. A later processed input leaves state X unchanged. Its zero change result
   still reaches the producer because hint 1 is pending, producing `(X, 1)`.
4. The worker clears the hint. A further unchanged input with hint 0 can skip
   the state-report path.

EB 00 instead immediately invokes the producer for `(X, 0)` and leaves no
nonzero hint pending. Neither example predicts exact packet multiplicity,
timing or delivery under real concurrency and forwarding configuration.

## GET EB cannot provide a restoration baseline

The GET dispatch table at `0x4ada` uses entry `0x002f` for selector EB, leading
to the common unsupported path **0x4b38**. That path returns native status
**0x2c7**, sets the value payload length to zero and reaches common length
accounting that includes the report ID. It does not load or serialize the hint.
[H12–H13, H15]

GET D9 remains a read of algorithm +8, the classifier state. It is not a read
of algorithm +0x0a. No non-mutating hint-baseline getter is established by this
bounded pass. This does not claim that every possible aggregate or indirect
interface has been exhaustively excluded. A previously received passive hint
is also not a reliable current baseline for an asynchronous transient flag.
Documentation must not describe EB writes as save-and-restore operations.
[H14]

## Publication scope and decoder consequence

SET EB reuses the already traced state producer, so its native output has the
same **28-byte `02 04 01 10` form** as the captured state reports. Grouping,
full state and hint remain at offsets 20, 21 and 22. Its two established
publication adapters are `0x222d0` and `0x22324`; native internal service ID 1
is the IED service. The externally advertised WX service number is dynamic.
[H10–H11, H18–H23]

Calling the producer is not proof of external delivery. Native publication,
type gates, the known driver forwarding gate and the live WX connection still
matter. This pass did not activate any of them or test EB on a device.

For protocol documentation, describe these as **algorithm-state reports** and
retain the raw hint byte. Preserve evidence about whether a host requested a
hint alongside a capture. Do not equate every event with a physical removal,
insertion, or even a change from the previously reported algorithm state.

## Small secondary finding: Input2 type 12

The same IED worker also contains a bounded candidate with prefix
**`02 0c 01 11`**: report ID 2, internal type 12, version 1, a 17-byte body
and **29 bytes total** using the existing header-length-plus-12 publisher.
The timestamp occupies bytes 4–11; the algorithm supplies bytes 12–28. [S1, H18]

The concrete serializer at `0x2bfa` supplies exactly 17 bytes by one of two
branches: it either copies the stored block at algorithm +0x7d9 through
+0x7e9, or writes the byte at +0x7be followed by four little-endian u32 values
from +0x7c0, +0x7c4, +0x7c8 and +0x7cc. The stored-block branch clears the
separate byte at +0x7ea after copying. Register binding is verified through
helper `0x2f798`. [S2–S3]

This is a static candidate for recognizing a future captured input. No field
physical meanings, enable command or native device delivery are established
here. It is not evidence that these bytes appeared in either recent capture.

## Reproduce

From the shared workspace root:

```bash
PYTHONPATH=firmware-review/pydeps python re-pass3-20261208/ied-hints/verify_ied_hints.py \
  --firmware firmware-review/extracted/earbuds/FTAB/rtpf.bin \
  --out re-pass3-20261208/ied-hints \
  --disassemble
```

Without `--disassemble`, the verifier needs only Python's standard library.
The public evidence bundle contains this analysis, the verifier, bounded
disassembly, evidence JSON and verification receipt. It contains no firmware
image, private device identifiers, app edits, APK build or device traffic.
