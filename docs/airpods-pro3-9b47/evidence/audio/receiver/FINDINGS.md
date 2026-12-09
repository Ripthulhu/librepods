# A2DP source-clock controller: retained integral state and distinct resets

Read-only follow-up on the supplied AirPods Pro 3 / 9B47 RKOF image. The earlier
work had already traced the source tracker, target-buffer consumer, physical
clock-adjustment route, and first-history suppression. This pass resolves the
controller's arithmetic and separates three different reset behaviours.

## Source and scope

- `rkof.bin`: 2,546,848 bytes, SHA-256
  `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
- All addresses are raw image offsets. The source string at `0x25224d` names
  `A2DPSourceCorrectionCalculator.cpp`.
- Static instruction/data-flow analysis, with a binary32 arithmetic model.
  The model is not executable firmware replay and does not model the radio,
  DAC/PLL, audio scheduler, or a complete feedback loop.
- No new claim of a receiver fault, acoustic latency, correction cadence, or
  remotely writable clock-control property follows from this pass.

## 1. The source correction is a PI calculation with memory

The initialized calculator's vtable begins at `0x23ea68`. Its methods include:

| Slot | Method | Role in this trace |
|---:|---:|---|
| `+0x08` | `0x12ce04` | Initialize coefficients and clear the integral/state fields |
| `+0x1c` | `0x12ced0` | Start method; dispatches to `+0x08` |
| `+0x30` | `0x12ccb8` | Calculate residual, calculate output, then append history |
| `+0x34` | `0x12ceea` | Clear only the separate calculation counter at `+0x124` |
| `+0x38` | `0x12cef4` | Copy timing records and calculate the residual |
| `+0x3c` | `0x12d128` | Proportional/integral output calculation |

Construction at `0x1d5928` points the object to that vtable, sets up four
64-byte history entries inside the object, and seeds its history index at `+6`
with `0xffff`. The object is installed in the sequence manager's `+0x240` at
`0x1d760c–0x1d760e`.

The residual calculation converts the signed difference between the second and
first timing records' 64-bit audio-count words at `+0x10`, then subtracts the
requested target in the same clock domain. The target conversion is
`target_ms * 3 << 12`, or 12,288 ticks per millisecond. Key instructions are
`0x12cfce–0x12cfd4` and `0x12d07c–0x12d096`.

The output routine reads the previously retained integral before updating it:

```text
output = trunc_to_signed_int((old_integral + Kp * residual) / scale)
new_integral = old_integral + Ki * residual
```

The multiplication/addition and storage sequence is at `0x12d136–0x12d16e`;
`0x1cc8fe` performs signed float-to-integer conversion. The output uses the
**old** integral, not the just-updated value.

| Calculator field | Traced role |
|---:|---|
| `+0x128` | Requested target in the local clock domain |
| `+0x160` | Proportional coefficient |
| `+0x164` | Integral coefficient |
| `+0x168` | Retained integral accumulator |
| `+0x16c` | Floating-point output before signed integer conversion |
| `+0x170` | Residual divided by the literal approximately 12.288 |
| `+0x124` | Separate calculation counter; not the integral or history index |

The initialized raw tuning inputs are 1,050,000 at `+0x118`, 1,000 at `+0x11c`,
and 3,333 at `+0x120`. Their user-facing physical names are not established here.
Following the actual scalar arithmetic yields approximately:

- `Kp = 0.013194689527153969`
- `Ki = 0.000039478425605921075`
- `scale = 3.3329999446868896`

These are initialization-derived coefficients for the traced instance. They are
not established constants across all firmware, transport variants, or runtime
configuration. Their derivation is pinned by `0x12ce2c–0x12ce6c`, outlined helper
`0x1cacfe`, helper `0x1d3a60`, and the literal words in `proof-spec.json`.

## 2. Changing the requested target does not itself clear that memory

At `0x12cfd8–0x12cffc`, a changed target is logged and stored at `+0x128`.
This branch does not clear `+0x168`, reset the history index, or invoke the
coefficient-initialization method. The ordinary output calculation then uses
the retained integral with the new residual.

Consequently, a newly matching instantaneous target does not require the raw
correction to become zero on that same calculation. Residual and controller
output are different quantities. This is normal stateful-controller behaviour;
it is not evidence that the controller accumulates damage over a long session.

The accompanying source-derived model illustrates the distinction without
assigning an update cadence:

| Synthetic input, initialized coefficients | Raw output |
|---|---:|
| Initialized history, zero integral, residual −12,288 ticks | −48 |
| Initialized history, zero integral, residual −122,880 ticks | −486 |
| 100th active calculation at constant residual −122,880 ticks | −630 |
| Next calculation with residual zero after those 100 updates | −145 |

The last row comes from the accumulated integral. These are arithmetic
examples, **not observations of a bud**, not a closed-loop response, and not
millisecond or parts-per-million predictions. Real feedback changes subsequent
residuals. The first two results also agree with the previously retained
calculator replay examples; this pass does not claim another execution replay.

## 3. Initial history, tracker start, and a timing-offset hint are different

| Path | What it clears or suppresses | What must remain distinct |
|---|---|---|
| Constructor | Initializes history index `+6` to `0xffff` | Virgin-history state is created here |
| Output with index `0xffff` | Returns raw zero without changing the integral | The wrapper then appends the first history record and advances the index |
| Tracker start at `0x1414f0` | Calls calculator start, which reaches coefficient/state initialization `0x12ce04` and clears `+0x168`, `+0x16c`, and calculation counter `+0x124` | This initializer does not explicitly recreate the constructor's `+6 = 0xffff` sentinel |
| Pending timing-offset flag at tracker `+0x104` | Consumes the flag and calls calculator slot `+0x34`, which clears **only `+0x124`** | It leaves the PI integral and history index intact in this method |

The virgin guard is at `0x12d128–0x12d130`. The wrapper advances/wraps the
history index and writes a 64-byte record at `0x12cd26–0x12cda8`. The separate
calculation counter increments at `0x12d0fa–0x12d100`.

The tracker start chain is explicit:
`0x141548 → 0x1cd328 → vtable +0x1c → 0x12ced0 → 0x1cbda6 → vtable +0x08 → 0x12ce04`.
The preceding helper at `0x141542` binds the tracker owner through slot `+0x0c`.

The local sequence-manager timing-offset function at `0x133f70` adds the incoming
64-bit adjustment to a stored timing field. In its branch for internal selector 1 it arms tracker
`+0x104` at `0x133fc4`. The tracker consumes that flag at `0x141ac6–0x141adc`.
The exact external circumstances that invoke every timing-offset update are
not established by this bounded trace. In particular, do not equate that hint
with an AVDTP restart, a target-buffer write, or the decoder drop-samples API.

Finally, the next tracker layer maps **raw adjustment zero to native value 1**
in its ordinary branch at `0x141b4a–0x141b5c`. Thus a raw zero in an isolated
calculator fixture should not be called “no hardware request.” The physical
meaning of native value 1 is outside this new arithmetic proof.

## Practical implications

- Keep requested buffer target, measured timing residual, raw correction,
  accumulated controller state, and physical actuation separate in reports.
- A target write or DelayReport does not imply a reset of the controller's
  existing integral or an immediate playout-phase jump.
- A reset of a named bookkeeping counter must not be presented as a fresh
  clock-controller epoch. The inspected paths have different reset scopes.
- No clamp is visible in the bounded PI-output routine, but that says nothing
  about limits in the downstream clock actuator or other firmware layers.
- These findings support preserving the now-stable sender cadence while
  investigating the receiver. They do not justify adding target toggles, clock
  resets, packet drops, or new AACP commands to the app.

## Reproduction

```bash
python3 verify_clock_controller.py --rkof /path/to/rkof.bin --out /tmp/clock-proof
```

The verifier checks the complete image identity, twenty bounded region hashes,
seventeen instruction anchors, sixteen pointer/constant words, eight direct
branch targets, and the labelled arithmetic examples. It uses only Python's
standard library. `bounded-proof.txt` supplies the annotated disassembly for
manual review; `proof-spec.json` preserves the check inputs. Exact byte anchors
and manual data-flow review are not whole-program formal verification.
