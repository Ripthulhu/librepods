# 9B47 audio teardown and completion-order evidence

This **12 December 2026** bundle supports the
[audio teardown and ordering chapter](../../audio-teardown-and-ordering.md).
It continues published baseline
`687dc1d80511b08b9d9ca525e9a44166d76a7740` with **19 finite replay fixtures**.
It contains bounded source proofs, independent source verifiers, original-code
replay programs, recorded receipts and exact dependencies on earlier packages.

## Input identity

| Item | Value |
| --- | --- |
| Product / firmware under study | AirPods Pro 3 / 9B47 |
| Input file | `rkof.bin` |
| Input bytes | 2,546,848 |
| Input SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Prior published documentation commit | `687dc1d80511b08b9d9ca525e9a44166d76a7740` |

The image is supplied locally when reproducing. The complete image and private
environment paths are excluded. The hash identifies the analyzed input; these
programs do not independently authenticate an Apple release.

## Packages

| Package | Bounded regions | Selected bytes | Fixtures | Established continuation |
| --- | ---: | ---: | ---: | --- |
| [Retained completion ordering](restart-ordering/FINDINGS.md) | 324 | 8,580 | 7 | Separately ordered new update before old completion, busy/zero-remainder effects, fresh-event coalescing, and the original completion-first two-source scan |
| [ST5 application effects](st5-stream-effects/FINDINGS.md) | 356 | 11,712 | 8 | Actual A2DP/HFP context stores, readiness/lookup controls, and original app receiver queuing internal policy `0x10c` |
| [LP graph and resource votes](lp-idle-effects/FINDINGS.md) | 346 | 8,232 | 4 | Generic component idle request, source dependency ordering, resource-vote aggregation, first exclusive lower-service boundary and original-success controls |
| **Total** | **1,026** | **28,524** | **19** | |

Region and byte totals sum the packages. Shared helpers can appear more than
once, so these numbers are not unique firmware coverage. The LP package also
records 3,587 source instruction-hook addresses, including setup and intercepted
entries. That metric is explicitly different from retired original instructions
or coverage of the substituted service bodies.

Each package contains seven publication files: `FINDINGS.md`, `proof-spec.json`,
`bounded-proof.txt`, `verify_source.py`, `verification.json`, its named replay
program and `replay-results.json`. This bundle adds this README, `verify_bundle.py`
and `manifest.json`. The manifest checks the exact 23-file payload and ten unique
earlier dependency files. It excludes itself from its payload hashes.

## What the experiments establish

### Retained completion ordering

After local restart, a separately invoked new update can be armed before the
retained old completion is scanned. Under that chosen order, the actual callback
uses current request words. A multi-step request reaches the original lower busy
error and software update-complete cleanup while the new LRS request stays armed.
A small request can finish the software update without the busy error. A later
fresh completion then encounters the tracker's `runn` guard.

The original workloop supplies a crucial counterexample: when both actual sources
are pending before one scan, completion is listed first and is consumed before
the periodic source begins the next update. That control stops at calculator
entry `0x1419fc`. It does not complete the periodic PI calculation. Thus the
selected problematic local call order is not established as a production race.
Fresh-interrupt coalescing and draining the old completion first provide two
additional ordering controls.

Native correction and time are explicit inputs. PLL preparation/readback,
hardware responses and inherited interface boundaries are controlled. No
physical PLL result, audio artifact or corruption of the reset PI integral is
inferred from these cases.

### ST5 application effects

Actual lower A2DP/HFP APIs clear selected context state and stream-ID fields
under matching-ID and readiness conditions. Actual receiver `0x8f988` queues
internal policy `0x10c` with the original ID captured before clearing. Independent
readiness gates allow a later notification even when the lower context was not
cleared in a control case.

Only two A2DP cases continue the earlier last-Bluetooth/other-LP lifecycle; the
other six isolate ST5 handling. In the failed-cancellation lifecycle case, the
checked lower tracker remains `updt` with its seeded PI values while the app
context clears. Comparisons cover the supplied context spans and selected tracker
fields, not all memory or all intermediate writes.

Policy `0x10c` remains queued. The reached analytics interface has a controlled
return; physical export and MTIC framing are unresolved. Newly controlled entries
`0x418ac`, `0x41990` and `0xdf86c` retain opaque semantics. Synthetic residual
notification bytes are not asserted as a canonical wire format.

### LP graph and resource votes

The original generic graph handles the last-LP `lrsM` idle request. Its resource
clients are distinct from the LP provider's client list. With exclusive `lrsM`
votes, the first `pwrd` step reaches installed `lrs0` operation `0x128b84`, wrapper
`0x1d1346` and lower service `0x1670ac(..., 0)`. Both such cases stop before that
callee's first instruction; no return is supplied.

The already-idle and other-clients-running controls obtain zero from original
graph code. When the other clients hold `runn`, `lrsM` completes four descending
steps and releases its votes while all three resource aggregate/current states
stay `runn`. Original LP `0x105` delivery then reaches LP 0 and queues BT `0x109`.
BT `0x109` remains pending, so these LP controls do not also execute ST5 delivery.

The compatible initial states/votes, finite registry, absent property observers
and opaque lower-service handle are explicit inputs. The failed-cancellation
tracker snapshot stays unchanged. Logical component idle and LP completion
therefore establish neither a tracker reset nor physical resource shutdown in
these finite configurations.

## Reproduction

Use Python 3 with Capstone and Unicorn installed, without `-O` or `-OO`; replay
assertions are required. The reviewed environment used Python 3.12 and Unicorn
2.1.4. The aggregate verifier never overwrites committed receipts. From this
bundle's directory:

```bash
# Public-file integrity, dependency pins, and recorded receipt counts only.
python3 verify_bundle.py

# Also reproduce all three bounded-source verification receipts.
python3 verify_bundle.py --rkof /path/to/private/rkof.bin

# Also reproduce all three replay receipts: 19 fixtures in total.
python3 verify_bundle.py --rkof /path/to/private/rkof.bin --replay
```

The final command runs six programs and compares their output with the recorded
JSON. Only Unicorn-version metadata is excluded from canonical comparisons.
All three source receipts and all 19 fixtures were reproduced during review;
the bounded proof renderings were independently regenerated byte-for-byte.

Each package's `FINDINGS.md` documents individual program arguments, state seeds,
controlled entry points, inherited limitations and its precise stop conditions.
Its source verifier checks image identity and bounded instruction/data evidence
separately from execution. Baseline replay scripts and, where used, baseline
source manifests are pinned by SHA-256 in the package and aggregate manifest.

No program in this bundle performs network or device I/O. These are finite,
single-thread experiments under explicit interface inputs. They do not prove
production scheduling, full startup or teardown, hardware recovery, the cause
of Game Mode distortion, or a tested playback fix.
