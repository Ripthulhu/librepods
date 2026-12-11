# 9B47 audio PLL initialization, adjustment and reset

## Scope and reproducibility

This bundle closes the initialization and arithmetic behind the previously
identified `_translatePLLAdjustToFractionalDivisor` routine. It also distinguishes
ordinary correction errors from the local PLL reset callback's return behavior.
It does not establish a cause of audible glitches or a host command for recovery.

The source is the extracted AirPods Pro 3 9B47 `rkof.bin` member:

| Property | Value |
| --- | --- |
| Size | 2,546,848 bytes |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Address convention | Extracted image file offsets, unless explicitly labeled runtime RAM |
| Static evidence | 38 bounded regions, 2,166 selected bytes; 24 instruction anchors, 20 literal words, 27 direct branches and 10 named strings |
| Instruction replay | 18 PLL initialization/adjustment/reset cases, plus 9 encoding/readback vectors, using Unicorn 2.1.4 with explicit substitutions |

[`bounded-proof.txt`](bounded-proof.txt) records the selected instructions and
data. [`proof-spec.json`](proof-spec.json) pins their hashes, bytes, words and
names. The standard-library-only [`verify_pll.py`](verify_pll.py) checks those
against a locally supplied copy of the exact source member. Its result is
[`verification.json`](verification.json). The separate
[`replay_pll.py`](replay_pll.py) executes the selected paths, with the limitations
below; [`replay-results.json`](replay-results.json) contains every case and every
controlled call. A second script, [`replay_encoding.py`](replay_encoding.py),
executes the original encoders and getter with only register read/write methods
controlled; [`encoding-results.json`](encoding-results.json) records those
results. No complete firmware image is included.

## 1. Initialization gives the conversion fields concrete meanings

The bootstrap sequence at `0x62d6–0x6310` constructs the PLL object at runtime RAM
`0x2001126c`. Two `MOVW`/`MOVT` pairs establish the object base and reference:

| Instructions | Result |
| --- | --- |
| `0x62da`, `0x62e2`, then `0x6302` | `r5 = 0x20011260`; constructor object = `r5 + 0x0c` |
| `0x62f6`, `0x62fe` | `r6 = 0x02625a00`, or 40,000,000 |
| `0x630a`, `0x630c` | Pass the reference scalar on the stack to constructor `0x166a6c` |

The constructor saves that scalar at object `+0x20`, initializes `+0x24` and
`+0x2c` to zero, and installs vtable `0x242158` through helper `0x1d3d9c`.
The data word at `0x1da71c` also contains the runtime object address
`0x2001126c`.

The installed methods used here are:

| Vtable offset | Thumb pointer | Observed role |
| --- | --- | --- |
| `+0x28` | `0x161c89` | Initialization |
| `+0x34` | `0x161f09` | `_performReset` |
| `+0x58` | `0x1663dd` | Set fractional divider |
| `+0x60` | `0x1664d9` | Prepare fractional-divider address/value pair |
| `+0x64` | `0x166571` | Read current fractional divider |
| `+0x68` | `0x1665fd` | Read current integer divider |
| `+0x6c` | `0x166651` | Read reference divider |
| `+0x70` | `0x16669d` | Read output divider |

On the successful initialization path beginning `0x161c88`, the routine obtains
reference divider `R`, output divider `Q`, integer divider `N0` and fraction `f0`.
It requires nonzero `R`, `Q` and `N0`; the selected concrete class's predicate
methods at `0x166910` and `0x166914` return one.

For nonzero reference scalar `F = object[+0x20]`, the field assignments are:

| Field | Type | Initialized value |
| --- | --- | --- |
| `+0x20` | Unsigned 32-bit integer | Reference scalar `F`; bootstrap supplies 40,000,000 |
| `+0x24` | Binary32 float | Scale `S = float(R × Q) / float(F)` |
| `+0x28` | Binary32 float | Initial nominal frequency `B / S` |
| `+0x2c` | Binary32 float | Baseline divider `B = float(N0) + f0` |
| `+0x30` | Byte | Saved reference divider `R` |
| `+0x31` | Byte | Saved output divider `Q` |
| `+0x32` | Byte | Saved integer divider `N0` |
| `+0x34` | Binary32 float | Saved fractional divider `f0` |
| `+0x38` | Byte | Flag set after successful adjustment; cleared by successful local reset |

The scale is formed at `0x161d6e–0x161d8a`, with conversion helpers
`0x1cc216` and `0x1cc8da`. Baseline addition, nominal-frequency division and
stores are at `0x161db8–0x161de0`.

The static hardware-accessor evidence also limits the divider interpretation:
the integer getter extracts bits 17–21, the reference getter extracts bits 10–13,
and the output getter extracts bits 6–7 then indexes the byte table at
`0x24214c`. That table is **`[1, 16, 32, 64]`**. These are decoded firmware
operations, not observed divider settings on a live device.

## 2. A correction requests an offset from the initialized baseline

`_translatePLLAdjustToFractionalDivisor` at `0x162178` reads the current integer
divider through vtable `+0x68`, then computes at `0x16219e–0x1621b6`:

```text
target_fraction = (B + adjustment × S) − float(current_integer_divider)
```

The operations use binary32 VFP arithmetic; the multiply-add instruction is
`VMLA.F32`. `B` and `S` are the initialized fields above. The translator does not
read the current fraction when constructing the request. Repeating an identical
adjustment therefore requests the same target fraction, provided the integer
divider and initialized fields are unchanged. It does not accumulate another
copy of the adjustment on top of the last fraction.

The named readback routine `computeAudioPLLFrequency` at `0x162430` independently
reads the current integer and fractional dividers and computes, at
`0x162470–0x16248a`:

```text
computed_frequency = (float(current_integer_divider) + current_fraction) / S
```

Combining the two formulas, successful ideal programming gives approximately
`initial_nominal_frequency + adjustment`, subject to float rounding and the
actual hardware encoding. **The adjustment consequently has the same frequency
unit as the reference scalar `F`; this conversion is not a parts-per-million
scaling.** The bootstrap's 40,000,000 value is closed. Assigning a physical unit
or an acoustic effect still requires the surrounding frequency convention and
hardware context; no oscillator measurement is supplied by this bundle.

There is a signed source-side adapter: `0x13202e` moves its integer argument
into `s0`, obtains the backend object from `+0x21c`, and calls helper `0x1d2746`.
That helper applies `VCVT.F32.S32` before tail-calling `0x1622e4`, the named
`_performPrepareAdjustmentForDMA` routine. A second adapter at `0x132170` uses
an object at `+0x1bc`. The separate
[tracker-construction proof](../tracker/FINDINGS.md#1-installed-object-and-backend)
binds its `+0x21c` field to this bootstrapped PLL.

## 3. Zero is ordinary arithmetic at the PLL layer

Neither direct adjustment `0x162034` nor DMA preparation `0x1622e4` takes a
special reset branch for `adjustment == 0`. Both use the shared translator:
zero requests `B − current_integer_divider`. With an unchanged integer divider,
this is the saved initial fraction, subject to binary32 arithmetic. Successful
direct adjustment or DMA preparation sets byte `+0x38` to one, including for a
zero request.

This is specifically a statement about these PLL APIs. A caller may handle zero
before it reaches them. The separately traced tracker frontend has its own
completion shortcut; its presence does not change the local arithmetic or make
zero equivalent to the PLL's `_performReset` callback.

## 4. Out-of-range conversion fails before a write or prepared pair

For finite values, the translator's accepted interval is:

```text
−1 < target_fraction <= +1
```

At `0x1621ba–0x1621c2`, `BGT` rejects a fraction greater than `+1`. At
`0x1621c4–0x1621d0`, the routine computes the inverse difference and `BGE`
rejects it when it is at least `+1`, excluding fraction `−1`. A valid fraction
is stored through the output pointer at `0x1621d4`. The range-failure path loads
`0xe00002e8` at `0x16227c`. This finite-value claim is not a general assertion
about NaN sanitization.

Both adjustment wrappers first require positive initialized scale and baseline
fields. Their uninitialized-state return is `0xe00002d8`.

| Failure point | Direct adjustment | DMA preparation |
| --- | --- | --- |
| Translator cannot read current integer divider | Propagates accessor error; no setter call | Propagates accessor error; no pair-preparation call |
| Translator rejects range | Returns `0xe00002e8`; no setter call | Returns `0xe00002e8`; no pair-preparation call |
| Setter or pair-preparation callback fails | Propagates setter error | Propagates preparation error |
| Later integer-divider read fails | Propagates error after the earlier setter call | Propagates error after the earlier pair-preparation call |

The direct wrapper checks translation status at `0x16206a`, before the setter
at `0x162076`. The DMA wrapper checks at `0x16231e`, before its callback at
`0x16232e`. Its callback constructs an address/value result for a later DMA
operation; this wrapper itself does not establish completion of a hardware
write. Neither wrapper retries or initiates a reset in these local failure
paths. Source-side clamping belongs to the separate tracker frontend.

Acceptance by this translator, including exactly `+1`, does not establish a
matching software readback or a hardware operating condition. Section 7 closes
the encoder's arithmetic and finds that the accepted `+1` endpoint maps to a
word the shared getter decodes as zero.

## 5. The local reset callback reports success even if restoring fails

The named `_performReset` at `0x161f08` has a narrower operation than a receiver
or controller reset:

1. Load saved initial fraction `f0` from object `+0x34` at `0x161f14`.
2. Call the fractional-divider setter at `0x161f1e`.
3. If the setter succeeds, clear byte `+0x38` at `0x161f24`.
4. If the setter fails, enter the logging path at `0x161f2e`, leaving the byte
   unchanged.
5. Both paths return zero: the failure path at `0x161f48` rejoins
   `0x161f28`, which explicitly loads zero before the return epilogue.

The local return status therefore does not prove that the saved fraction was
restored. This differs from the ordinary adjustment wrappers, which propagate
the corresponding callback errors. The reset callback does not itself restore
an integer divider or reset the source PI state, decoder, receiver or audio
graph. Its actual use by a particular recovery sequence must be traced at the
caller. No evidence here says that a live setter failed, or that a user pausing
and resuming audio invokes this callback.

## 6. Controlled instruction replay and its limits

The replay uses Unicorn 2.1.4 with an ARM Thumb/VFP execution profile. Selecting
the emulator's Cortex-A15 profile enables the relevant instruction set; it is
not a claim about the AirPods CPU model.

The fixture uses `F = 40,000,000`, reference divider 2, output divider 16,
integer divider 10 and initial fraction 0.25. The latter four values are
synthetic. The resulting nominal frequency, 12,812,500, is **not an observed
AirPods operating frequency**. Output divider 16 is one of the source table's
four valid choices.

The actual initialization, float arithmetic, guards, field stores, error
literals and return decisions execute from the pinned image. Hardware-facing
callbacks are controlled:

| Entry | Replay substitution |
| --- | --- |
| `0x166650` | Return reference divider 2 |
| `0x16669c` | Return output divider 16 |
| `0x1665fc` | Return integer divider 10 or the injected error |
| `0x166570` | Return the controlled current fraction |
| `0x1663dc` | Record requested fraction; update the controlled fraction on injected success |
| `0x1664d8` | Record requested fraction; on injected success return synthetic pair `0x12345678` and the fraction's float bits |
| `0x168300`, `0x16834c` | Suppress lock/unlock implementation |

The synthetic DMA pair is only an observable test result. It is not a hardware
address, actual register encoding or device command. The concrete class's
constant-return predicates at `0x166910` and `0x166914` execute normally.

Logging/formatting regions are bypassed at these exact entry/resume pairs:

```text
161d3e → 161d5c       161d8e → 161db8
1621da → 16227c       16227e → 162298       1622a4 → 162298
1620e6 → 16209e       162100 → 16209e       16211a → 16209e
1620b0 → 1620b6       1620b8 → 16209e
1620ca → 1620d0       1620d2 → 16209e
161f30 → 161f48
16239e → 162356       1623b8 → 162356
```

Each exercised bypass is also listed in the JSON case. This is bounded
instruction replay with explicit substitutions, not complete unmodified
whole-firmware execution.

The 18 cases establish:

| Cases | Observed result |
| --- | --- |
| Initialize | Fields match the source-derived scale, baseline, nominal frequency and saved fraction |
| Offset; repeat identical offset | Both request the same fraction, approximately 0.33 |
| Read back after offset | Computed frequency follows nominal plus adjustment within the checked float tolerance |
| Direct zero | Ordinary setter call requests 0.25; previously cleared flag becomes one |
| Fraction `+1`; slightly above it | `+1` reaches controlled setter; above it returns `0xe00002e8` without setter |
| Fraction `−1`; slightly inside it | `−1` is rejected; the inside value reaches controlled setter |
| Reset setter failure; reset success | Failure returns zero and retains flag/fraction; success returns zero and restores fraction/clears flag |
| Direct setter failure | Injected error propagates |
| Current-integer read failure | Injected error propagates; no setter |
| DMA offset; DMA zero | Pair-preparation callback receives the expected fraction; controlled hardware fraction is unchanged |
| DMA range failure | Error propagates without pair preparation |
| DMA pair-preparation failure | Injected error propagates; caller outputs retain their sentinel bytes |
| Zero initialized scale | `0xe00002d8`, with no divider callbacks |

Reproduce the static check with Python's standard library. The replay also
requires `unicorn==2.1.4` in the selected Python environment:

```sh
python3 verify_pll.py --rkof /path/to/9B47/rkof.bin --out verification.json
python3 replay_pll.py --rkof /path/to/9B47/rkof.bin --out replay-results.json
python3 replay_encoding.py --rkof /path/to/9B47/rkof.bin --out encoding-results.json
```

## 7. The accepted positive endpoint does not round-trip through the encoder

The direct setter `_programFractionalDivisor` at `0x1663dc` and DMA callback
`_performTranslateDividerForDMA` at `0x1664d8` use the same encoding arithmetic.
For `M = 2^24 = 16,777,216`, their low-25-bit result is:

```text
if fraction >= 0:
    encoded = uint32(float(fraction × M))
else:
    encoded = uint32(float((fraction + 1) × M)) | 0x01000000
encoded_low25 = encoded & 0x01ffffff
```

The conversion uses `VCVT.U32.F32`. The direct setter masks to 25 bits before
calling its register-write method. The DMA callback reads the existing register,
replaces its low 25 bits with this encoding and returns the address/value pair.
Its prepared register address is the literal `0x4246e020` at `0x166560`. The
DMA merge preserves the other register bits. The direct setter supplies mask
`0x01ffffff` to its register-write method; that method's actual hardware effect
is outside this replay. No hardware write occurs in the DMA callback.

The getter at `0x166570` tests bit 24. With that bit clear it converts the low
24 bits and multiplies by `2^-24`. With it set, the routine negates the register
word, masks to 24 bits, then multiplies by `−2^-24` and adds zero. The relevant
constants are at `0x1665e4`, `0x1665e8` and `0x1665ec`.

This gives a concrete endpoint qualification to the translator's finite guard:

| Input fraction | Low 25 encoded bits | Getter's software result |
| --- | --- | --- |
| `0` | `0x00000000` | `0` |
| `+2^-24` | `0x00000001` | `+2^-24` |
| `+0.25` | `0x00400000` | `+0.25` |
| `1 − 2^-24` | `0x00ffffff` | `1 − 2^-24` |
| **`+1`** | **`0x01000000`** | **`0`** |
| `−2^-24` | `0x01ffffff` | `−2^-24` |
| `−0.25` | `0x01c00000` | `−0.25` |
| `−1 + 2^-24` | `0x01000001` | `−1 + 2^-24` |
| `−1` | `0x01000000` | `0`; this input is excluded by the translator |

[`replay_encoding.py`](replay_encoding.py) runs each vector through the original
direct setter, DMA encoder and getter. Only register methods `0x166196` and
`0x1661e8` are substituted, returning or updating a controlled register word.
The fixture starts that word at `0xa0000000` to check preservation of the upper
bits in the DMA merge. In the direct-setter case the test observes the supplied
mask and the substituted register-write method applies it. All encoding
arithmetic, masks, address/value stores, float conversions,
helpers and readback branches execute unchanged. No logging or lock regions
need to be bypassed on these successful paths. All nine vectors pass.

The **local software endpoint mismatch** is closed: a fraction of `+1` passes
the translator, encodes to `0x01000000`, and decodes as zero in the common
getter. It is not evidence that the tracker reaches that endpoint with its
ordinary clamps, that hardware interprets it identically to this software
getter, or that it caused the reported audio problem. It should be retained as
an exact edge condition in the protocol notes, rather than turning the
translator's accepted interval into a claim of safe end-to-end operation.

Remaining boundaries are the surrounding caller's mode/state selection, actual
hardware register effects, live divider values, convergence over real
timestamps, and recovery behavior on hardware. The bundle sends no device
requests and does not identify a safe new host control for those operations.
