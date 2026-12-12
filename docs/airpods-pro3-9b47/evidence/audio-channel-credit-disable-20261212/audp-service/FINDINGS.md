# 9B47 audp binding and ordinary PLL-disable continuation

## Result and implementation relevance

The service behind `audp + 0x28` is the same PLL object used by periodic
correction: RAM `0x2001126c`, installed vtable `0x242158`. Its ordinary
enable/disable slot `+0x30` is the complete two-instruction function at
`0x166ea8`: `movs r0, #0; bx lr`. The generic wrapper then clears the software
enabled byte at PLL `+0x11`. No PLL register operation or baseline restore is
part of this slot.

The connected last-LP replay now completes the `audp` resource transition to
`pwrd` and reaches the next resource, `pmgr`, at native entry `0x12d304`,
operation `0x6a`. It stops before that body without supplying a return. Both
inherited initial-cancellation outcomes are preserved: the tracker remains
`updt` after the selected IRQ cancellation error and `idle` after successful
cancellation. Neither case has completed the overall component transition or
the LP close.

For the implementation, this removes another ambiguity in the recovery
ordering. An `audp` software disable is not evidence that the PLL's saved
divider baseline has been restored or that hardware has powered down. The
separate reset slot is `+0x34 -> 0x161f08`; it does not execute in these fixtures.
Resource state, tracker cancellation outcome and final provider closure must
remain distinct observations. This work adds no host packet or new wire opcode.

## Reproducible scope

The private source is `rkof.bin`, 2,546,848 bytes, SHA-256:

`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`

This package consists of seven evidence files:

- `FINDINGS.md`
- `proof-spec.json`
- `bounded-proof.txt`
- `verify_source.py`
- `verification.json`
- `replay_audp_service.py`
- `replay-results.json`

The verifier checks 24 bounded regions containing 494 selected bytes, 15 data
words, 47 instruction anchors and all 26 immediate branch targets in those
regions. Fourteen earlier files are pinned: thirteen inherited proof/replay
files and the published PLL preparation receipt used for explicit seed values.
The bounded proof SHA-256 is:

`c5454ce8329500df45627e1faa784066214005d7a496b5becdcd58e33944fd2a`

Four replay controls pass. Their union has 3,999 observed source hook addresses:
79 covered by local regions and 3,920 by pinned earlier regions, with zero
uncovered. Hook coverage includes constructors and intercepted entries; it is
not a retired-instruction count. The next `pmgr` entry is observed but its first
instruction does not execute.

Code and data addresses below are image offsets unless explicitly labeled RAM.

## 1. The source binds audp to the PLL

Early bootstrap forms guard RAM `0x20011260`, adds `0xc` for the PLL, and invokes
constructor `0x166a6c`. That constructor uses type `apll`, installs the vtable
header `0x242150` plus eight bytes, stores the reference scalar `40000000` at
`+0x20`, and stores the source-supplied bus at `+0x3c`.

| Source step | Established relationship |
| --- | --- |
| `0x62da`, `0x62e2`, `0x6302` | Form PLL RAM `0x20011260 + 0xc = 0x2001126c` |
| `0x6306`, generic constructor `0x166fa8` | PLL `+0x1c` holds guard RAM `0x20011260` |
| Literal `0x1da650`, then `0x166a7c` | PLL `+0x3c` holds bus RAM `0x2000e798` |
| `0x166a84`, `0x1d3d9c`, `0x1d3d9e` | Installed table is `0x242150 + 8 = 0x242158` |
| Literal `0x1d5834 -> 0x1da71c` | Selects stored PLL pointer `0x2001126c` |
| `0x1d56b2`, `0x1d56b4`, `0x1d56b6` | Save that pointer in bootstrap stack slot `+0x98` |
| `0x1d6fa6`, `0x1d6fa8` | Load the saved pointer into `audp + 0x28` |
| Literal `0x1d71d4` | `audp` itself is RAM `0x2007ec10` |

This replaces the previous continuation's deliberately unresolved named handle
`0x20188000`. The addresses identify software objects; they do not establish
physical port behavior or hardware effects.

## 2. Ordinary disable and PLL reset are different slots

The native `audp` method loads its service at `0x1388d4` and invokes helper
`0x1d1346` at `0x1388d8`. The helper sets argument 1 to zero and enters the
generic enable/disable wrapper `0x1670ac`.

The wrapper takes the object's guard, sets a local update flag to one, and
calls installed slot `+0x30` with requested enabled value zero. The PLL slot
returns zero directly and leaves the update flag intact. The original wrapper
therefore writes zero to PLL `+0x11`, releases the guard, and returns zero.
Neither its result nor the native resource result is substituted by the replay.

| PLL installed slot | Original entry | Behavior relevant here |
| --- | --- | --- |
| `+0x30` | `0x166ea8` | Ordinary enable/disable; returns zero directly |
| `+0x34` | `0x161f08` | Separate PLL reset; identified and not executed |

All four fixtures retain the seeded arithmetic bytes at PLL `+0x20..+0x3b`,
including changed byte `+0x38 = 1`, exactly. The saved nominal calibration comes
from the published ordinary initialized-PLL control: reference scalar
40,000,000; saved dividers `[2,16,10]`; baseline
`9.830400466918945`; saved fraction `-0.1696000099182129`. These are explicit
compatible seeds. The full boot, PLL initialization, and earlier periodic
preparation are not re-executed in this continuation.

The installed slot is unconditional, so a separate isolated control with
enabled byte already zero also returns zero and retains the other fields.
No error is invented for a method that contains no error path.

## 3. The graph commits audp, then reaches pmgr

After the original generic disable returns at `0x1388dc`, the `audp` native
method continues through its source-installed generic resource delegate
`+0x84 -> 0x15bf18`. The original property operations commit `audp` to `pwrd`.
The enclosing graph then calls `pmgr` through its native slot
`+0x88 -> 0x12d304`.

| Observation at the next boundary | Prior cancellation error | Prior cancellation success |
| --- | --- | --- |
| Tracker state | `updt` | `idle` |
| PLL software enabled byte | 0 | 0 |
| PLL changed byte | 1, retained | 1, retained |
| `lrs0` current / aggregate / lrsM vote | `pwrd / pwrd / pwrd` | `pwrd / pwrd / pwrd` |
| `audp` current / aggregate / lrsM vote | `pwrd / pwrd / pwrd` | `pwrd / pwrd / pwrd` |
| `pmgr` current / aggregate / lrsM vote | `runn / pwrd / pwrd` | `runn / pwrd / pwrd` |
| lrsM current C8 / intermediate C9 | `runn / pwrd` | `runn / pwrd` |
| LP / BT state | `5 / 16` | `5 / 16` |
| LP `0x105` queued | No | No |

The graph's child prechecks remain `audp`, `lrs0`, `pmgr`; its child state calls
have now reached all three in order `lrs0`, `audp`, `pmgr`. At the new boundary,
the pending native call has object RAM `0x2007e5a4`, requester `lrsM`, operation
`0x6a` and caller return `0x15be00`. The `pmgr` body and its service dependencies
remain unresolved here.

The two connected fixtures leave the tracker snapshot unchanged after the
initial cancellation. The later LRS disable/reset and this PLL bookkeeping
disable do not erase the earlier `updt` versus `idle` distinction.

## 4. Controlled interfaces and limits

The inherited cancellation, LRS register, queue and guard controls remain
explicit. The PLL uses the original generic guard wrappers against the same
finite synthetic guard interface, now bound to its source-established guard
RAM `0x20011260`. The only new controlled calls during PLL disable are guard
mode 1 and guard mode 0, each supplied status zero. There are no PLL register
calls in these receipts.

After the disable, diagnostic formatting `0x1388e0 -> 0x1388fe` is bypassed.
The original `ldrd r5,r6,[sp,#8]` at `0x1388fe` and `ldrd r4,r5,[sp]` at
`0x138912` execute. Logging interface `0x1b7124` receives a recorded zero for
caller return `0x138906`. No absence of production logging side effects is
claimed. The native state result and final resource delegate remain original.

The replay makes no claim about `pmgr` completion, final LP closure, hardware
power, restored PLL baseline, newly delivered workloop completion or playback.
The inherited Cortex-A15 emulator profile permits the UDIV helper; it is not a
physical CPU identification.

## Reproduction

With Capstone and Unicorn available, provide the private image and the checked
out evidence directory:

```bash
python verify_source.py --rkof /path/to/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out verification.json --proof bounded-proof.txt
python replay_audp_service.py --rkof /path/to/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out replay-results.json
```

Do not use Python `-O` or `-OO`; replay assertions are required. The scripts
perform no device or network I/O and do not require a live earbud.
