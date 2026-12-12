# 9B47 pmgr stage 0x6a and the completed pwrd graph stage

## Result and implementation relevance

The original `pmgr` native operation `0x6a` now executes after the previously
verified LRS reset and `audp`/PLL disable. It calls its original generic
resource delegate, commits `pmgr` to `pwrd`, and returns zero. This completes
the first downward graph stage: the component's committed C8 state advances
from `runn` to `pwrd`.

**This operation does not disable the four lower power-service objects.** The
native method selects its enable loop for operation 1 and its disable loop for
operation `0x6d`. Operation `0x6a` bypasses both. Their real source-installed
count and pointer list are now bound, but none of those four objects executes.

The graph then requests `pw1 ` and reaches an ordinary LRS configuration-removal
call at `0x1629a8`, from `0x128d04`, requesting configuration 0. Both connected
fixtures stop before that body without supplying a return. The tracker still
preserves the initial cancellation outcome: `updt` following the selected
cancellation error, and `idle` following successful cancellation. LP closure
has not completed.

For recovery implementation and trace interpretation, the distinction matters:
a committed component `pwrd` stage proves more progress than the earlier
uncommitted `runn / pwrd` graph snapshot, but it does not prove physical power
off, tracker quiescence, or completed provider closure. The next required work
is explicit LRS configuration removal, rather than an assumed successful lower
power shutdown. No host command or new wire opcode is introduced by this work.

## Evidence scope

Source: AirPods Pro 3 / 9B47 `rkof.bin`, 2,546,848 bytes, SHA-256:

`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`

The seven publication files are `FINDINGS.md`, `proof-spec.json`,
`bounded-proof.txt`, `verify_source.py`, `verification.json`,
`replay_pmgr_service.py` and `replay-results.json`.

The verifier checks **42 bounded regions / 746 selected bytes**, 21 data words,
60 instruction anchors, all 51 immediate branch targets in those regions, and
16 exact baseline-file hashes. Its independent expectations check the native
operation selection, installed delegates, real lower-service array, generic
state commit and next configuration call. Bounded-proof SHA-256:

`50aec70d7d269c35b56ae5af33157221e8ee54af9a1afaa5f3b681c1c3277daa`

Three fixtures pass: two connected cancellation histories and one isolated
ordinary resource request with a repeated-request control. Their union has
4,167 source hook addresses: 155 covered locally and 4,012 by pinned previous
regions, with zero uncovered. Hook coverage includes setup and intercepted
entries; it is not an instruction-retirement count. The next configuration
wrapper entry is observed but its first instruction does not execute.

Code and data addresses below are image offsets unless explicitly labeled RAM.

## 1. pmgr has separate state and lower-service operations

The resource is RAM `0x2007e5a4`, installed vtable `0x23daac`. Native slot
`+0x88` is `0x12d304`; generic resource slot `+0x84` is `0x15bf18`.

The helper at `0x1d2304` preserves the operation argument in `sl`. The native
method then compares it against 1 and `0x6d`. The source routes are distinct:

| Native operation | Selected source route | Executed here |
| --- | --- | --- |
| 1 | Lower-service enable loop at `0x12d34c` | No |
| `0x6d` | Lower-service disable loop at `0x12d31c` | No |
| `0x6a` | Direct generic resource continuation at `0x12d408` | Yes |

For the selected operation, original instructions call `0x15bf18`. That
delegate writes zero through the caller's change-flag pointer and copies
aggregate target property `0x65` to current property `0x64`. The original
native epilogue returns the resulting zero status. Neither the native return
nor the resource commit is substituted by the replay.

No additional controlled interface or diagnostic bypass is introduced in this
`pmgr` continuation.

## 2. Four real lower-service references are installed

Bootstrap `0x1d6cbe..0x1d6cd8` writes four source pointers into RAM
`0x20115f60`. The later stores at `0x1d6cf8` and `0x1d6d2c` install this array
at `pmgr + 0x2c` and count 4 at `pmgr + 0x28`.

| Array index | Source pointer word | Referenced object RAM |
| --- | --- | --- |
| 0 | `0x1da700` | `0x2000e7d4` |
| 1 | `0x1da704` | `0x2000e818` |
| 2 | `0x1da708` | `0x2000e85c` |
| 3 | `0x1da70c` | `0x2000e8a0` |

The separate enable/disable loops load an array entry using `0x1ce794`, then
enter generic enable/disable wrapper `0x1670ac` with requested value 1 or 0.
That is static source evidence. None of these loop instructions is selected
by operation `0x6a` in the replay.

Only the count, list pointer and list entries are seeded. The four objects'
internals and later `pmgr` service/property bindings remain uninitialized and
unexecuted. Their list is unchanged in every receipt. This avoids treating the
earlier fixture's unspecified zero count as evidence that no services exist,
while making no hardware-power claim.

## 3. The first graph stage commits; pw1 starts next

The two connected cases inherit the existing real LRS and PLL objects, ordinary
resource constructors, client maps and the same three-child graph. After the
`pmgr` return, the component commits `pwrd`, begins `pw1 `, and runs all three
child prechecks for that next state. Its first next-stage child call is `lrs0`.

| Observation at the new stop | Prior cancellation error | Prior cancellation success |
| --- | --- | --- |
| Tracker state | `updt` | `idle` |
| lrsM committed C8 / intermediate C9 | `pwrd / "pw1 "` | `pwrd / "pw1 "` |
| `pmgr` current / aggregate / lrsM vote | `pwrd / pwrd / pwrd` | `pwrd / pwrd / pwrd` |
| `audp` current / aggregate / lrsM vote | `pwrd / pwrd / pwrd` | `pwrd / pwrd / pwrd` |
| `lrs0` current / aggregate / lrsM vote | `pwrd / "pw1 " / "pw1 "` | `pwrd / "pw1 " / "pw1 "` |
| PLL software enabled / changed bytes | `0 / 1` | `0 / 1` |
| LP / BT state | `5 / 16` | `5 / 16` |
| LP `0x105` queued | No | No |

The exact state tag is four bytes `pw1 `, including its trailing space.

Child prechecks are `audp, lrs0, pmgr` for each of the two attempted states.
Child state calls are `lrs0, audp, pmgr` for `pwrd`, then `lrs0` for `pw1 `.
The tracker snapshot remains identical to its snapshot after initial
cancellation; the later resource work does not erase the earlier error/success
distinction. Saved PLL arithmetic and changed byte remain intact.

## 4. The next stop is a valid configuration-removal request

Native `lrs0` code loads its source-bound LRS pointer and sets requested
configuration to zero before calling `0x1629a8`. The receipt captures:

| Field | Value at wrapper entry |
| --- | --- |
| LRS object RAM | `0x20011008` |
| Requested configuration | 0 |
| Caller return | `0x128d08` |
| Current configuration `+0x20` | 1 |
| Stored frequency `+0x24` | 12,288,000 |
| Stored divider `+0x28` | 1 |
| Software enabled byte `+0x11` | 0 |
| Initialized byte `+0x3d` | 1 |
| Wrapper body executed / return supplied | No / No |

Static inspection explains why this is a distinct boundary. The wrapper checks
initialization and the enabled/configuration relationship before its setter.
Its callback `0x162b50` dispatches installed slot `+0x5c -> 0x164f44`.
That method's selected disable prefix loads another backend from `LRS + 0x94`
and calls generic enable/disable `0x1670ac`. This additional backend is not
resolved or emulated here. All of this next-wrapper/delegate inspection is
static; none of those bodies executes in the connected fixtures.

## 5. Isolated ordinary request and repeat control

The isolated case calls original resource requester `0x15bcb8` with requester
`lrsM`, state `pwrd`, and valid writable change-flag storage. The first request
executes `pmgr` operation `0x6a`, commits only that resource, clears the flag and
returns zero. The same request is then repeated. Original code returns zero
without reentering the native `pmgr` method; the resource snapshot is unchanged.

This control does not drive the component graph or LP close and does not alter
the tracker. The caller supplies real writable output storage, matching the
connected caller's pointer semantics.

## Limits and reproduction

The inherited explicit IRQ, register, guard, queue and diagnostic controls
remain in effect for the earlier LRS/audp prefix. The inherited Cortex-A15
Unicorn profile permits UDIV and does not identify the physical CPU. No device
or network I/O occurs.

The package does not execute `pmgr` operation `0x6d`, disable its four lower
objects, reset the PLL baseline, run the next LRS configuration setter, complete
LP closure, deliver a queued completion or establish playback behavior.

```bash
python verify_source.py --rkof /path/to/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out verification.json --proof bounded-proof.txt
python replay_pmgr_service.py --rkof /path/to/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out replay-results.json
```

Run without Python `-O` or `-OO`; replay assertions are required. The baseline
files are read and hash-checked, not modified.
