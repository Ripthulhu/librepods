# Ordinary periodic update through PI calculation and correction submission

AirPods Pro 3 / **9B47**, **12 December 2026**. This follows the
[retained-completion ordering package](../../audio-teardown-ordering-20261212/restart-ordering/FINDINGS.md).

## Result

The original periodic event now executes beyond the previous calculator-entry
stop: workloop scan, begin-update, sample/target acquisition, original PI residual
and output, history append, internal notification, cap calculation and LRS arm.
The sample records, reference validity, prior calculator state and external
interfaces are explicit inputs. This is a finite arithmetic/control-flow replay,
not a live clock-feedback or audio simulation.

Three correction representations must be distinguished:

| Selected case | History raw output | Internal notification correction | First submitted step |
| --- | ---: | ---: | ---: |
| Positive residual `12,288` | 48 | 48 | 48 |
| Positive residual `122,880` | 486 | 486 | 122 |
| Active calculator, zero residual and integral | 0 | 1 | 1 |
| Virgin history, residual `12,288` | 0 | 1 | 1 |
| Zero residual, retained integral `125.25` | 37 | 37 | 37 |

The internal notification precedes the downstream cap. History is appended
before zero-to-one remapping. Neither record should be reported as a measured
physical PLL change. The notification is an internal callback record, with its
consumer left controlled; no AACP opcode or MTIC wire mapping is established.

The ordinary two-pending-source control now **completes the whole scan**. It
consumes/rejects the old completion in `runn` first, then calculates and arms the
new correction. This strengthens the prior scanner-order counterexample. It
does not establish the separately arranged new-update-before-old-completion
ordering as a production sequence.

## Input and reproducibility

| Item | Value |
| --- | --- |
| Image | `rkof.bin` |
| Bytes | 2,546,848 |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Earlier published baseline | `f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6` |
| Replay fixtures | 9 |
| Bounded regions / selected bytes | 331 / 9,546 |
| Literal/table words | 99 |
| Instruction anchors / direct branches | 36 / 491 |
| Reached original firmware instruction addresses | 2,310 |
| Pinned prior replay files | 4 |

Code/data addresses below are image offsets; supplied RAM objects are identified
as RAM. The image hash identifies the analyzed input, not an independently
verified Apple release. Full firmware and private environment paths are excluded.

The replay checks the ordering baseline's hash before importing it. That baseline
checks the restart replay, which checks the workloop and scheduler replays.
`proof-spec.json` pins bounded code/data separately, including constructor layout,
installed vtables, omitted diagnostic blocks and all reached original instruction
addresses outside the explicitly controlled entries. The source verifier checks
those ranges independently of running the nine cases.

## 1. The ordinary periodic call chain is connected

Original callback `0x14144e` invokes periodic method `0x1417b0`. Its installed
wrapper `0x141988` first calls begin-update `0x130850`, taking `runn + ustr` to
`updt`, then dispatches calculation through tracker slot `+0x128 → 0x1419fc`.

The selected ordinary branch uses remote-reference-valid byte `+0xd8 = 1`,
override byte `+0xfd = 0`, and compatible reference fields `+0xe0..+0xf4`.
Reference delivery and validation upstream of these fields are not replayed.
The calculator at tracker `+0x7c` has installed vtable `0x23ea68`, with original:

| Slot | Method | Executed role |
| --- | --- | --- |
| `+0x30` | `0x12ccb8` | Residual/output dispatch and history append |
| `+0x34` | `0x12ceea` | Calculation-counter reset for a pending hint |
| `+0x38` | `0x12cef4` | Timing-record copies, residual and counter increment |
| `+0x3c` | `0x12d128` | Virgin-history guard or proportional/integral output |

The supplied history has the source constructor's four-slot capacity and pointer
to calculator `+0x18`. Its initial index is 0 for ordinary controls and `0xffff`
for the virgin control. Coefficients are produced by the inherited original
start/initializer path; integral and counter are then seeded as stated per case.
This does not reconstruct the full boot sequence or all earlier history entries.

## 2. Source count, target and scheduling lead have separate inputs

Clock sample entry `0x163400` supplies the explicit three-word, 64-bit record
`[200123, 200000, 1000000]`. Original getter `0x131ffa` calls installed offset
getter `0x131f94`, which reads a separate object behind tracker `+0x2a8`. Helper
`0x1cc46e` adds its 64-bit value to the sample's audio-count word at `+0x10`.

The fixture gives that offset getter a minimal compatible RAM object. Its full
production owner, initialization and lifetime are not reconstructed. Eight
cases supply zero; one supplies `12,288`. In that control the same remote count
that otherwise produces residual `12,288` instead produces residual zero.

The original manager callback `0x13b486` reads supplied manager field `+0x1c8 =
15000`, divides by `1000`, and supplies target `15`. The calculator converts this
to `184,320` native audio-count ticks. It subtracts this target from the signed
remote-minus-source count difference after the source offset has been applied.
The target conversion and PI arithmetic agree with the
[earlier calculator analysis](../../audio/receiver/FINDINGS.md).

Scheduling uses a different field: the live dynamic record's value at tracker
`+0xac` is also seeded to `15` in the inherited configuration. Original code
multiplies that value by `1000` and adds it to sample time `200000`, producing
scheduled value `215000`. The target provider and scheduling lead are independent
inputs despite having the same numeric value in these fixtures. These numbers
do not establish a hardware timing profile or a mapping to Game Mode.

## 3. History, notification and actuation represent different stages

The original residual path copies both 24-byte records, updates the target
reference and increments the calculation counter. The original PI output uses
the old integral in the output and updates the integral separately. For residual
`12,288`, initialized coefficients and zero integral yield raw output `48` and
new integral approximately `0.48511088`.

Wrapper `0x12ccb8` then advances the ring index and appends the 64-byte history
entry. Selected row fields are residual at `+0x34` and raw output at `+0x38`.
All nine controls check these stored values independently of the later request.

The tracker subsequently maps raw zero to native request `1`. It calls the
original forwarding callback `0x13b46c` with a 16-byte notification before
invoking the limit method. Its sink at `0x14315c` records the header and selected
payload and supplies a controlled return. No receiver body or transport runs.
Only the selected time/correction fields are interpreted; the complete record
and supplied callback selector are not declared a canonical wire schema.

With nominal PLL readback `12,288,000` and selected caps `122 / 921`, raw `486`
remains the pending correction while the first step becomes `122`. Notification
still carries `486`, and the selected history row also carries raw `486`.
For raw zero, the history row carries `0` while notification and the selected
new request carry `1`. The earlier
[limit evidence](../../protocol-followup-20261211/tracker/FINDINGS.md) separately
shows that limiting can reduce a request back to zero under other readback/cap
inputs; this package's nominal controls do not override that result.

The original next-step and scheduler routines construct and arm the correction.
PLL preparation returns an opaque register/word pair, independent of the nominal
readback input. Hardware, IRQ and clock interfaces have controlled replies.
No later fresh completion is delivered after this new arm in these nine cases.

## 4. A timing hint resets the counter while retaining the integral

The paired controls begin with residual zero, history index 0, counter 19 and
integral `125.25`. Without a pending hint, the original calculation leaves counter
20. With tracker flag `+0x104 = 1`, the periodic path consumes the flag and calls
calculator `+0x34`, clearing the counter before the residual path increments it
to 1.

Both cases retain integral `125.25`, append history at index 1, and calculate,
notify and submit correction `37`. This connects the earlier static counter-only
reset finding to the normal periodic path. It does not map that hint to a host
Pause button, an AVDTP restart, or a requested target-buffer change.

The virgin-history control is different again. Residual calculation and counter
increment still execute; the output method's `0xffff` guard returns raw zero
without changing integral or scaled-residual state. The wrapper appends the
first history row at index 0. Only then does the tracker remap raw zero to `1`.

## 5. Completed two-source ordering control

The source constructors, attachment and local stop/reconfiguration/start path
are inherited from the pinned earlier replays. With retained completion and
the periodic source both pending before one scan, original code:

1. Consumes the completion source and reports its `runn` guard error
   `0xe00002c9`, without running the calculator.
2. Consumes the periodic source, whose callback sees completion pending already
   zero, and performs the real begin-update transition.
3. Calculates raw `48`, appends history, notifies, and arms the new LRS request.
4. Returns from the scanner with wake, source pending bits and mutex/scanning
   bookkeeping clear.

The final tracker is `updt`, LRS is state 2 and the request words are
`[215000, 0, 48, 48]`. Thus completing the previously stopped calculator does not
change the completion-first result. Other callers, interrupt timing during a
scan and live lifecycle interleavings remain outside this finite execution.

## Replay matrix

| Case | Residual after offset | Raw output | Submitted step | Counter after | History index after |
| --- | ---: | ---: | ---: | ---: | ---: |
| Positive residual | 12,288 | 48 | 48 | 20 | 1 |
| Negative residual | -12,288 | -48 | -48 | 20 | 1 |
| Zero residual/integral | 0 | 0 | 1 | 20 | 1 |
| Virgin history | 12,288 | 0 | 1 | 1 | 0 |
| Positive step limit | 122,880 | 486 | 122 | 20 | 1 |
| Retained integral, no hint | 0 | 37 | 37 | 20 | 1 |
| Retained integral, hint | 0 | 37 | 37 | 1 | 1 |
| Both sources pending | 12,288 | 48 | 48 | 20 | 1 |
| Source offset cancels difference | 0 | 0 | 1 | 20 | 1 |

## Explicit boundaries

In addition to inherited controlled interfaces, the new diagnostic skips are
`0x12cf14 → 0x12cfce`, `0x12cfe0 → 0x12cffc`, `0x12d006 → 0x12d020`,
`0x12d09a → 0x12d0fa`, and `0x141ba6 → 0x141bc2`. Their formatting/submission and
incidental diagnostic side effects are excluded. The original residual store,
target/timing copies, counter increment, output/integral stores, history append,
zero remapping and downstream dispatch remain executed.

The global error reporter and optional callbacks remain null. Samples, remote
reference validity/content, compatible offset-object contents, target/lead and
prior calculator state are explicit inputs. No recorded field is promoted to a
new host command, and no physical clock response, closed-loop stability, glitch
cause or playback fix is claimed.

## Reproduction

Use Python 3, Capstone and Unicorn without `-O` or `-OO`. From the intended
evidence location, dependencies resolve automatically from the evidence tree:

```bash
python verify_source.py --rkof /path/to/private/rkof.bin \
  --out /tmp/periodic-source.json --proof /tmp/periodic-proof.txt
python replay_periodic_update.py --rkof /path/to/private/rkof.bin \
  --out /tmp/periodic-replay.json
```

For a separate staging directory, add `--evidence-root` to the replay. Publication
allowlist: `FINDINGS.md`, `proof-spec.json`, `bounded-proof.txt`, `verify_source.py`,
`verification.json`, `replay_periodic_update.py`, `replay-results.json`.
Preparation scripts, exploratory probes, full images and caches are excluded.
