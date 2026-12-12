# Ordinary LRS reset and the next last-LP resource boundary

## Result

The selected last-LP continuation now executes generic reset `0x1670f6`, installed slot `+0x34` target `0x164dc0`, both selector setters, the zero counter setter and the final timing writer. With the stated interface inputs, reset returns zero and the original graph finishes `lrs0`'s transition to `pwrd`. It enters `audp` and stops before that resource's generic disable `0x1670ac`. No return is supplied at the new boundary.

Reset preserves the checked LRS configuration, 64-byte stored record, trigger state, enabled flag and initialized flag. In connected cases, disable has already set trigger/enabled/IRQ fields to zero before reset. An isolated disabled fixture with completed trigger state `3` retains `3` after reset. The checked tracker snapshot stays exactly as it was after the first cancellation, including the failed-cancellation `updt` snapshot.

Evidence: [bounded proof](bounded-proof.txt), [source verification](verification.json), [twelve replay receipts](replay-results.json), [manifest](proof-spec.json), [verifier](verify_source.py), and [replay](replay_lrs_reset.py). The baseline is the published `audio-service-periodic-20261212/lp-service` package. This package pins that replay/proof pair and its nine dependencies by SHA-256; it edits none of them.

## Source identity and inputs

| Item | Value |
|---|---|
| Image | AirPods Pro 3 / 9B47 `rkof.bin` |
| Size | 2,546,848 bytes |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Shared LRS object / vtable | RAM `0x20011008` / image offset `0x241ea0` |
| Guard / register bus | RAM `0x20010ff0` / RAM `0x2000e708` |
| Source members selecting LRS | Tracker `+0x218` and `lrs0 +0x28` |
| Configuration words `+0x20/+0x24/+0x28` | Explicit seed `[1, 12288000, 1]` |
| Initialized / diagnostic level | Explicit bytes `+0x3d = 1`, `+0x3c = 3` |
| Stored record `+0x50..+0x8f` | Opaque sentinel bytes `00..3f`, not a valid submission or wire-format claim |

Code/data addresses below are private-image file offsets unless identified as RAM or fixture handles. Source identities are inherited from the pinned service package; full boot and service registration are not replayed. A Cortex-A15 emulator execution profile supports the original `UDIV` helper. It is not a physical CPU identification. Work is finite, offline and single-threaded, without device or network I/O.

## Reset dispatch and preconditions

The original generic wrapper constructs and destroys its guard wrapper and calls `0x1d146c`. This dispatcher loads slot `+0x34`; word `0x164dc1` at `0x241ed4` selects Thumb entry `0x164dc0`. The installed reset checks configuration word `+0x20` and enabled byte `+0x11`. Its first selector wrapper checks initialized byte `+0x3d`.

| Selected precondition | Original result | Register requests |
|---|---:|---:|
| Configuration word `+0x20 = 0` | `0xe00002e2` | 0 |
| Configuration present, enabled byte `+0x11 = 1` | `0xe00002d5` | 0 |
| Configuration present, disabled, initialized byte `+0x3d = 0` | `0xe00002d5` | 0 |
| Configuration present, disabled, initialized | Continue through reset | See below |

The error bases at `0x164ee4`, `0x162e30` and `0x1639e4` are pinned. The unconfigured reset path adds thirteen to `0xe00002d5`. Original status loads, arithmetic and epilogues execute under the diagnostic omissions below; no service status is substituted.

## Ordered register requests

Reset sends zero 64-bit inputs for selectors `0x61` and `0x62` through wrapper `0x1638a8`. Slot `+0x78`, word `0x1652a1`, selects native setter `0x1652a0`. Original division/remainder helpers use divisor `1250`; zero input produces two zero requested words. Wrapper `0x162d04` next receives zero in `r2/r3` and dispatches slot `+0x68`, word `0x165043`, to `0x165042`. Pair writer `0x16534c` issues two zero requests and a masked commit request follows. Reset then clears mask `0x1e` at offset zero and calls final timing writer `0x165376` with another zero pair.

| Order | Original stage | Bus offset | Requested value | Mask |
|---:|---|---:|---:|---:|
| 1 | Selector `0x61` | `0x40` | `0` | — |
| 2 | Selector `0x61` | `0x38` | `0` | — |
| 3 | Selector `0x62` | `0x44` | `0` | — |
| 4 | Selector `0x62` | `0x3c` | `0` | — |
| 5 | Counter pair | `0x10` | `0` | — |
| 6 | Counter pair | `0x14` | `0` | — |
| 7 | Counter commit request | `0x4` | `8` | `0x8` |
| 8 | Reset control request | `0x0` | `0` | `0x1e` |
| 9 | Final timing writer | `0xc` | `0` | — |
| 10 | Final timing writer | `0x8` | `0` | — |

Recorded interface entries are `0x166148`, `0x1cadcc`, `0x1cf3b8` and `0x166270`. Guard/register statuses are explicit inputs. Original callers, dispatch, arithmetic and early returns execute; register-bus implementation, physical register effects and concurrency are outside the fixture. Successful reset makes eight balanced guard-mode interface calls across the outer wrapper and three nested setters.

## State and record effects

All twelve cases compare the selected service snapshot at reset entry with the snapshot after its original return. The snapshots are equal, including the register-stage error controls.

| Checked field | Connected reset entry/return | Distinguishing isolated control |
|---|---|---|
| Enabled byte `+0x11` | `0` | Enabled rejection retains `1` |
| Trigger byte `+0x2c` | `0` | Successful disabled/completed control retains `3`; enabled rejection retains `2` |
| Initialized byte `+0x3d` | `1` | Uninitialized control retains `0` |
| IRQ port flag `+0x1c` | `0` | Enabled rejection retains seeded `1` |
| Configuration words | `[1, 12288000, 1]` | Unconfigured control retains `[0, 12288000, 1]` |
| Stored record `+0x50..+0x8f` | Exact sentinel bytes `00..3f` | Same bytes in every control |

Connected variants still execute the actual earlier cancellation and later lower service disable. An initial IRQ error `0xe00002bc` leaves the tracker `updt`; an initial zero status leaves it `idle`. Later disable and reset preserve either checked tracker snapshot. Both retain PI integral `125.25`, counter `19`, history index `5`, scaled residual `-17.5`, and words `0x12345678/0x11223344`. Scheduling request words were cleared by the earlier cancellation and stay zero. No pending-completion scan, new PI correction or tracker reinitialization is run.

## Connected resource continuation

After reset returns zero at `0x128cbc`, native `lrs0` proceeds through slot `+0x84`, word `0x15bf19` at `0x23dbe8`, to the original generic resource delegate. Its property operations finish this child's `runn` to `pwrd` step. The dispatcher enters `audp` native entry `0x138800`, operation `0x6a`, for requester `lrsM`.

At `0x1388d4`, native `audp` loads its lower service from member `+0x28`. Call site `0x1388d8` invokes `0x1d1346`, which sets argument 1 to zero and tail-branches to generic disable `0x1670ac`. Both connected cases stop before the first instruction at that entry for this audio object; the return address is `0x1388dc`.

| Object / field | Value at the new boundary |
|---|---|
| `lrsM` current `C8` / intermediate `C9` | `runn` / `pwrd` |
| `lrs0` current `64` / aggregate `65` / requester vote | `pwrd` / `pwrd` / `pwrd` |
| `audp` current `64` / aggregate `65` / requester vote | `runn` / `pwrd` / `pwrd` |
| `pmgr` current `64` / aggregate `65` / requester vote | `runn` / `runn` / `runn` |
| Child precheck order | `audp`, `lrs0`, `pmgr` |
| Native transition order reached | `lrs0`, then `audp` |
| LP / BT state | `5` / `16` |
| LP message `0x105` | Not queued |

The inherited audio object `0x20188000` is a **named fixture handle**. It is not resolved to the source-installed audio-service RAM identity, and its installed disable delegate is not executed. Resolving `audp +0x28` is the next concrete boundary. Overall graph completion, LP completion and playback consequences remain unresolved.

## Controls and explicit omissions

| Case group | Count | Check |
|---|---:|---|
| Connected prior cancellation error / success | 2 | Ten reset requests; retained `updt` / `idle`; same `audp` boundary |
| Disabled, completed-trigger reset | 1 | Zero status, ten requests, trigger state `3` retained |
| Unconfigured, enabled, uninitialized controls | 3 | Original status before any register request |
| Selector `0x61` first write error | 1 | One request, `0xe00002d6` return |
| Selector `0x62` second write error | 1 | Four requests, `0xe00002d6` return |
| Counter first word / counter commit errors | 2 | Five / seven requests, `0xe00002d6` return |
| Control mask / final timing second word errors | 2 | Eight / ten requests, `0xe00002d6` return |

For every register-interface error, the request list is exactly the successful list's prefix ending at the selected failed request. No later reset stage runs. These are isolated input controls; production reachability or hardware fault behavior is not established.

Receipts enumerate every omitted reset diagnostic span. Original status loads, saves and epilogues remain. Selected second-word error controls execute the original restoration at `0x1c97ac`; only their downstream logging interface `0x1b7124` receives an explicit recorded zero return. Normal reset needs no reset diagnostic bypass at the selected diagnostic level.

Connected post-reset diagnostics are bypassed from `0x128cc2` to `0x128ce0` and from `0x128cea` to `0x128cee`. Original `ldm` at `0x128ce6` restores `r4/r5/sb`, and the original load at `0x128cee` restores `r6`. Both restorations are checked as executed. These diagnostic omissions do not establish absence of production logging or observer side effects. The inherited reader, queue, IRQ, guard and observer boundaries remain explicit in the pinned baseline.

## Reproduction and bounded coverage

Use Capstone and Unicorn, the local private image, and Python without optimization. From a staging location, supply the repository's `docs/airpods-pro3-9b47/evidence` directory as `--evidence-root`.

```bash
python verify_source.py --rkof /private/path/rkof.bin \
  --evidence-root /path/to/repository/docs/airpods-pro3-9b47/evidence \
  --out verification.json --proof bounded-proof.txt
python replay_lrs_reset.py --rkof /private/path/rkof.bin \
  --evidence-root /path/to/repository/docs/airpods-pro3-9b47/evidence \
  --out replay-results.json
```

| Validation item | Result |
|---|---:|
| Replay fixtures | 12 PASS |
| Bounded regions / bytes | 38 / 2,392 |
| Literal / installed-table words | 8 |
| Instruction anchors | 43 |
| Immediate branch checks | 200 |
| Pinned baseline files | 11 |
| Source-hook addresses | 4,016 |
| Covered by this package / pinned baseline regions | 431 / 3,585 |
| Uncovered source-hook addresses | 0 |

Source-hook counts include setup, intercepted interface entries and diagnostic skip points; they are not counts of retired original instructions. Bounded proof SHA-256:
`5a7e535c24af8542f13d10c52c0df9320cf83be0cdc11fe191b4de578a85462f`.
