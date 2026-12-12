# Last-LP lower service: shared LRS binding and original disable effects

## Result

The previously opaque service behind `lrs0+0x28` is the **same LRS object at RAM
`0x20011008` that the source tracker uses through member `+0x218`**. Its installed
vtable is `0x241ea0`. Generic enable/disable wrapper `0x1670ac` dispatches its
slot `+0x30` to `0x1625f8`.

That actual disable body now runs in two connected last-LP cases. The earlier
tracker cancellation also executes original `0x162850` on this same LRS object;
the earlier package's whole-cancellation return stub is superseded here.

With an explicit initial IRQ-disable error `0xe00002bc`, the tracker remains
`updt` and the LRS trigger remains state 2. Later, the original last-LP graph's
disable path retries the lower clear with successful interface inputs. It moves
LRS trigger state 2 → 0 and enabled byte 1 → 0 while the checked tracker remains
at its post-error `updt`/PI snapshot.

The same `lrs0` operation next calls generic reset **`0x1670f6`**. Both connected
cases stop before that callee's first instruction, without supplying a return.
Component/current resource state has not yet committed the downward step; LP
remains 5, BT remains 16, and no LP completion `0x105` is queued. Complete resource
teardown remains open.

Four isolated controls separately cover completed trigger state 3, an
already-disabled service, IRQ failure and trigger-clear register failure.
Evidence is in [bounded-proof.txt](bounded-proof.txt),
[verification.json](verification.json) and [replay-results.json](replay-results.json).

## Source identity and scope

| Item | Value |
| --- | --- |
| Image under study | AirPods Pro 3 / 9B47 `rkof.bin` |
| Input bytes | 2,546,848 |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Prior published documentation | `f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6` |
| Replay cases | 6 |
| Bounded regions / selected bytes | 51 / 2,120 |
| Checked literal/table words | 41 |
| Instruction anchors / direct branches | 39 / 86 |
| Pinned baseline files | 9 |

This continues the [LP graph and resource-vote package](../../audio-teardown-ordering-20261212/lp-idle-effects/FINDINGS.md).
Its replay script and source manifest, plus its seven dependencies, are pinned
by hash. The baseline loader does not execute the previous command-line suites.
The earlier [scheduler package](../../audio-lifecycle-20261211/pll/FINDINGS.md)
documents the register/IRQ interface boundaries reused here.

Across setup and these six cases, all **3,574 source instruction-hook addresses**
are covered: 229 by this package and 3,345 by pinned baseline regions, with zero
uncovered. This includes constructors and intercepted entries; it is not a
retired-instruction count or execution of the controlled interface bodies.
Some bounded regions establish static provenance and are not replayed.

Unless labeled RAM, code and data addresses below are image file offsets.

## 1. Both higher objects bind the same LRS instance

The early wrapper constructor forms RAM `0x20010ff0`, then constructs LRS at
wrapper `+0x18` through `0x16551c`. Its final installed table is the header at
`0x241e98` plus eight bytes, giving `0x241ea0`.

The later bootstrap uses a shared saved pointer for both bindings:

| Source step | Observed relationship |
| --- | --- |
| Literal at `0x1da718` | Contains LRS RAM `0x20011008` |
| `0x1d56bc` / `0x1d56be` | Load that pointer into `sl` |
| `0x1d5766`, then `0x1d57c4` | Preserve it through `fp` into stack slot `+0x84` |
| `0x1d590a` / `0x1d590c` | Store the saved pointer at tracker `0x20076f00 + 0x218` |
| `0x1d6e42` / `0x1d6e44` | Store the same saved pointer at resource `0x2007e870 + 0x28` |

The wrapper/bootstrap also supplies guard RAM `0x20010ff0`, IRQ-port RAM
`0x200110e0`, IRQ-info RAM `0x200110a8` and register-bus RAM `0x2000e708`.
Those are source-backed identities. Their physical implementations are not
inferred from these addresses; the replay's interfaces are explicitly controlled.

| LRS slot | Original entry | Role in this package |
| --- | --- | --- |
| `+0x30` | `0x1625f8` | Enable/disable implementation, executed with requested value 0 |
| `+0x34` | `0x164dc0` | Next reset delegate, identified statically and not executed |
| `+0x54` | `0x164f10` | Trigger-control clear, executed where required |
| `+0x60` | `0x164fb4` | Final enable/disable register caller, executed on successful clear paths |

The LRS reset slot is distinct from the separate PLL reset entry `0x161f08`.
Identifying the slot does not establish its complete effects or a PI reset.

## 2. Generic disable and trigger clear are different operations

Wrapper `0x1670ac` constructs an original guard wrapper, invokes installed slot
`+0x30`, and preserves its return. It writes the requested value to enabled byte
`+0x11` only when the return is zero and the local change flag permits the store.

For requested value 0, `0x1625f8` checks initialization byte `+0x3d`, nonzero
configuration words `+0x20`, `+0x24` and `+0x28`, and whether the requested value
differs from the current enabled byte. These fixtures use compatible ready
configuration words `1`, `12288000`, `1`; complete configuration/startup is not
replayed.

If trigger-state byte `+0x2c` is nonzero, the disable body calls original
`0x162850`. That clearer disables the IRQ interface if its port flag is 1, calls
installed trigger-clear slot `+0x54`, and writes trigger state 0 only after those
selected operations succeed.

The concrete trigger-clear caller requests register offset `0x04 = 4`, then a
masked write at offset `0x00` with mask `0x1e` and value 0. Successful generic
disable then invokes slot `+0x60`, which requests offset `0x04 = 6` followed by
offset `0x00 = 0`. These are interface calls; no physical register or trigger
engine is emulated.

The disable test is **nonzero trigger state**, whereas the previously established
tracker active predicate compares the state with 2. The isolated completed-state-3
control therefore also performs the lower clear and reaches state 0. This package
does not scan or retract a retained tracker-completion event.

An already-disabled request is refused with original code `0xe00002e2`, without
a register or IRQ call. That numerical error value is recorded without assigning
it a universal meaning across other firmware APIs.

## 3. Connected first cancellation and last-LP disable

Both connected cases start with the actual LRS object enabled, trigger state 2,
and the IRQ port flagged enabled. The original source-tracker cancellation reaches
`0x162850` directly. Only the IRQ/register interface replies are controlled; no
whole-cancellation success or error return is substituted.

| First cancellation input | State after first cancellation | Later last-LP disable |
| --- | --- | --- |
| IRQ-disable status `0xe00002bc` | Tracker `updt`; LRS state 2, enabled 1, IRQ flag 1 | Original retry clears LRS state to 0; final disable clears enabled to 0 |
| IRQ-disable status 0 and successful clear writes | Tracker `idle`; LRS state 0, enabled 1, IRQ flag 0 | Skips the already-zero trigger clear, then clears enabled to 0 |

The existing original broker, radio-completion input and LP sequence then reach
the generic `lrsM` idle request. Its first resource operation is `lrs0` operation
`0x6a`. The original call through `0x1d1346` invokes the newly executed disable
wrapper and obtains zero at return site `0x128cb0`.

Original call `0x128cb8` then invokes **`0x1670f6`** on that LRS object. The replay
stops at entry. Neither the reset wrapper nor its installed slot `+0x34` executes,
and no reset return is supplied. At that boundary:

- LRS enabled byte and trigger state are both zero, and its IRQ flag is zero.
- `lrsM` current state remains `runn`; its intermediate state is `pwrd`.
- The `lrs0` aggregate target and its `lrsM` vote are `pwrd`, while its current
  resource state remains `runn`.
- LP remains 5 and BT remains 16; LP `0x105` is absent.
- Only the first resource's native operation has been entered. The remaining
  resource operations have not executed.
- The checked tracker snapshot equals the snapshot after the first cancellation.
  In the failed-cancellation case it remains `updt`, integral `125.25`, counter
  `19`, history index `5`, scaled residual `-17.5` and the recorded reference words.

The 64-byte stored LRS record and the three configuration words are unchanged
in all six cases. The record is an opaque sentinel used to check preservation;
its bytes are not asserted as a valid trigger submission or wire payload.

## Replay matrix

| Case | Return or stop | Final LRS enabled / trigger / IRQ flag |
| --- | --- | --- |
| Connected initial IRQ failure, then successful disable | Disable returns 0; stop before generic reset | `0 / 0 / 0`; tracker retains post-error `updt` |
| Connected successful initial cancellation, then disable | Disable returns 0; same reset boundary | `0 / 0 / 0`; tracker retains post-cancel `idle` |
| Isolated completed trigger state 3 | Wrapper returns 0 after original clear and disable | `0 / 0 / 0` |
| Isolated already-disabled service | Wrapper returns `0xe00002e2`; no register/IRQ calls | `0 / 0 / 0`, unchanged |
| Isolated active service, IRQ-disable error | Wrapper returns `0xe00002d6`; no register calls | `1 / 2 / 1` |
| Isolated active service, first clear-register error | Wrapper returns `0xe00002d6`; final disable writes absent | `1 / 2 / 0` |

The last row distinguishes partial progress: IRQ disable has succeeded before
the clear write fails. The software enable flag and trigger state remain set.
It does not demonstrate how often such an interface error occurs on hardware.

## Controlled boundaries and limits

The pinned inherited graph, queue, radio, reader, PLL, timestamp and diagnostic
boundaries remain as documented by their original packages. This package replaces
the earlier whole-LRS-cancellation stub with original execution, and supplies the
source-bound LRS pointer to both higher objects before the connected sequence.

Source constructors and bootstrap establish identities, layouts and field roles;
the complete boot, global registration and service-configuration sequence are not
executed. Current states and votes remain explicit finite fixtures. Initialized
byte `+0x3d = 1`, diagnostic level `+0x3c = 3`, the current configuration words,
and each case's enabled/trigger/IRQ flags are seeded inputs. Original generic
guard construction/destruction executes against a synthetic guard interface that
returns zero. Guard concurrency and physical interrupt behavior are not modeled.

Register/IRQ entries `0x166148`, `0x1cadcc`, `0x1cf3b8` and `0x1644b8` record their
arguments and receive the explicit case statuses. A successful IRQ-disable input
updates the fixture flag. No register hardware is run, and neither the LRS disable
method nor the graph receives a manufactured success return.

Selected error diagnostic portions are bypassed. For a failed lower clear,
`0x162800 → 0x1626f4` preserves the error already saved by original `0x1627fe`.
For the already-equal enabled state, `0x1627b2 → 0x1627b8` and
`0x1627c6 → 0x1626f4` preserve the original literal-plus-13 error computation.
Those explicit omissions do not establish that production logging or observers
have no other side effects.

The four isolated cases do not constitute additional complete teardown traces.
No case completes the new reset boundary, LP release, the remaining resource
transitions or a host-to-speaker recovery sequence. Pending-event ordering, full
PLL restoration, playback effects and the cause of Game Mode distortion remain
outside this package.

## Reproduction and publication

Use Python 3 with Capstone and Unicorn, without `-O` or `-OO`. From the intended
package directory, the default evidence root resolves the pinned sibling files:

```bash
python verify_source.py --rkof /path/to/private/rkof.bin \
  --out /tmp/lp-service-source.json --proof /tmp/lp-service-proof.txt
python replay_lp_service.py --rkof /path/to/private/rkof.bin \
  --out /tmp/lp-service-replay.json
```

For a separate staging directory, add `--evidence-root` pointing to the repository's
`docs/airpods-pro3-9b47/evidence` directory to both commands. The source verifier
checks image identity, bounded hashes, decode boundaries, literals, branches and
independent binding/slot expectations. The replay separately asserts the six
cases and complete source-hook coverage against this package or pinned baselines.

Publish only `FINDINGS.md`, `proof-spec.json`, `bounded-proof.txt`,
`verify_source.py`, `verification.json`, `replay_lp_service.py` and
`replay-results.json`. Preparation helpers, caches, private paths and complete
firmware images are excluded.
