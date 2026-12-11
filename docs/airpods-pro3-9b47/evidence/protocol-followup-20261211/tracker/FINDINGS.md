# A2DP tracker limits downstream of the PI calculation

## Scope and input

This is an offline analysis of AirPods Pro 3 / 9B47 `rkof.bin`, 2,546,848 bytes,
SHA-256 `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
All code addresses below are offsets in that pinned image. A matching hash
identifies the analyzed input; it is not an Apple signature verification.

The earlier receiver evidence proved that changing the target retains the PI
integral/history and did not establish downstream limits. This follow-up closes
one installed tracker's limit stage and its link to the audio PLL backend.
It does not establish a cause or a hardware-tested fix for an audio glitch.

## 1. Installed object and backend

Bootstrap `0x1d58a4..0x1d5914` builds tracker RAM `0x20076f00` and installs vtable
`0x23f3a8`. Its methods include:

| Slot | Bound method | Role used here |
|---|---|---|
| `+0x40` | `0x13041c` | Dynamic configuration setter |
| `+0x68` | `0x13098c` | `_updateComplete` |
| `+0x6c` | `0x130b20` | Apply pending dynamic configuration |
| `+0xc0` | `0x131fc6` | Read tracker `+0xb4`, step cap |
| `+0xc4` | `0x131fcc` | Read tracker `+0xb8`, total-deviation cap |
| `+0xe4` | `0x13202e` | Prepare PLL adjustment |
| `+0xe8` | `0x13204a` | Read PLL frequency |
| `+0x104` | `0x141810` | Limit and dispatch a correction |
| `+0x108` | `0x141154` | Prepare/schedule an adjustment |

The PLL link is an actual constructor binding. At `0x1d56b2..0x1d56b6`, bootstrap
loads the word at `0x1da71c`, whose value is `0x2001126c`, and saves it at stack
`+0x98`. At `0x1d5904..0x1d5906`, that value becomes tracker `+0x21c`.
The frequency getter calls PLL method `0x162430` on that object. The adjustment
backend calls `0x1d2746`, which converts a signed integer to float and branches
to PLL DMA-preparation wrapper `0x1622e4`.

This is a binding to the same initialized PLL object examined in the separate
PLL evidence. It is not a claim that every stream type uses this tracker.

## 2. Two distinct limits

The PI caller at `0x141b4a..0x141b60` replaces a raw zero with native value `1`.
At `0x141bc2..0x141bca`, it invokes the installed `+0x104` limit method.

Method `0x141810` first accepts tracker states with numeric FourCC values
`0x70617570` (`paup`), `0x73747570` (`stup`) or `0x75706474` (`updt`). Other states
take error `0xe00002c9`. These are internal tracker states, not proof of how a
host media pause maps to firmware state.

For finite valid readback, nonnegative caps and ordinary signed values without
32-bit overflow, the arithmetic is:

```text
D = trunc(PLL frequency readback) - 12,288,000
q = requested correction
M = tracker[+0xb8]       # total-deviation cap
S = tracker[+0xb4]       # per-operation step cap
old_step = tracker[+0x6c]

bounded_request = clamp(D + q, -M, M) - D
```

The actual instructions store the bounded request at `+0x68`. If it is nonzero,
they clamp that request again to `[-S, S]` and store the result at `+0x6c`.
The argument sent to `+0x108` is:

```text
step = clamp(bounded_request, -S, S)
backend_argument = step + (D if old_step != 0 else 0)
```

That last condition is material: the method does not always forward just the
step, nor does it always add the current deviation. The fixture explicitly
checks both branches with the same `D = 900` and request `20`: prior step zero
sends `20`; prior step nonzero sends `920`.

The first clamp limits the proposed total deviation. The second limits the
size of this operation. Neither is an integral clamp inside the PI calculator.
Do not infer controller anti-windup, convergence, scheduling cadence or a
stream-wide stability guarantee from this bounded routine.

## 3. Zero after limiting completes an update

If the bounded request becomes zero, `0x1418bc..0x141902` clears `+0x6c` and
tail-calls `_updateComplete` through slot `+0x68`. It does not invoke the
scheduled PLL-adjustment method in this branch.

This can happen even after the caller remaps raw zero to one: for example,
readback deviation `921`, positive request `100`, and total cap `921` produce
bounded request zero. The two zero behaviors therefore belong to different
layers:

- PI caller: raw zero is replaced with `1` before entering this method.
- Tracker limit: a request reduced to zero takes `_updateComplete`.
- PLL translator: if reached directly with zero, it performs ordinary baseline
  arithmetic, as the separate PLL replay proves.

The tracker branch is not a request to reset the PLL. The `_updateComplete`
state machine itself is not emulated in this bundle.

## 4. Setup selects the two cap values

`HeadsetLRSClientManager` method `0x13aaa0` builds a 24-byte dynamic record at
stack `+0x60`. It delivers that record to the tracker through `+0x40` at
`0x13ac60..0x13ac6c`, when its separate path selector at argument `+0x0c` selects
the source-tracker route. The cap values come from another selector, argument
`+0x10`:

| Raw selector | Record `+0x0c`: step cap | Record `+0x10`: total cap |
|---|---:|---:|
| `0` | `122` | `921` |
| `1` | `614` | `122,880` |
| Other values, synthetic branch only | `614` | `0` |

The third row records the routine's fallback arithmetic; it does not establish
that the installed producer supplies such a value or that it is a supported
operating mode. The separate selector proof identifies the closed producer's
two cases as ASRC (`0`) and PLL (`1`), not Game Mode or ReceiveBuffer values.

The record-to-field connection is explicit. Construction gives tracker
`+0x10` the live configuration at tracker `+0xa8`, and tracker `+0x0c` the pending
configuration at tracker `+0xc0`. The setter at `0x13041c` queues callback `0x130f58` through literal
`0x130440 = 0x130f59`; its label is `setDynamicConfig`. That callback copies
24 bytes to the pending record. When applied, method `0x130b20` copies those 24 bytes to the
live record. Consequently record `+0x0c` and `+0x10` become tracker `+0xb4` and
`+0xb8`, exactly the fields read by the cap getters.

These are native frequency-adjustment values, not milliseconds. The nominal
comparison is 12,288,000. For scale only, dividing a native limit by 12,288,000
and multiplying by one million gives approximately 9.93/74.95 ppm for the
122/921 pair, and 49.97/10,000 ppm for the 614/122,880 pair. Those ppm figures
are derived comparisons; they are not the representation sent to the backend.

## 5. Reproduction and limits

`verify_tracker_source.py` checks the pinned image, 29 bounded regions, 18
binding/literal words and three strings. `bounded-proof.txt` renders instruction
ranges separately from data and literal pools.

`replay_tracker_limits.py` executes the original Thumb instructions with the
installed tracker table. Nineteen cases cover both signs, exact/exceeded caps,
zero after limiting, both prior-step branches, all three accepted states and
the state rejection. Three setup cases execute the original record assembly
through the raw-selector branch.

Controlled boundaries are explicit in the script and results:

- PLL frequency readback supplies a chosen float.
- Scheduled adjustment and `_updateComplete` record calls and return success.
- Error logging is suppressed; the original state error return still executes.
- Setup's two preliminary methods return success; execution stops before
  path selection and configuration delivery.

The replay is not a simulation of hardware clock dynamics, asynchronous
scheduling, packet arrival, buffer fill or the complete pause/resume sequence.
No live AirPods commands were sent.
