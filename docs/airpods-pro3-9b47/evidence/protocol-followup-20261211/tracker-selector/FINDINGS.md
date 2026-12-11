# 9B47 tracker setup selector: PLL/ASRC request context

## Closed result

The selector consumed at argument `+0x10` by `0x13aaa0` has a closed installed
producer. On that route it is a boolean derived from the clock-kind field
which the producing callback explicitly labels **PLL** versus **ASRC**:

| Producer's clock-kind field | Log label | Setup argument `+0x10` | Dynamic step cap | Dynamic total cap |
| --- | --- | ---: | ---: | ---: |
| `1` | `PLL` | `1` | `614` | `122,880` |
| Any other value in the analyzed producer | `ASRC` | `0` | `122` | `921` |

These are PLL/ASRC **setup profiles** in this source route. This does not
identify a ReceiveBuffer value or a Game Mode flag. It also does not prove
that the log label alone describes the physical backend active at every
instant; the downstream installed tracker and PLL binding are separate
evidence in the companion tracker-limit package.

The method owner is **`HeadsetLRSClientManager`**, component **`lrsM`
(`0x6c72734d`)**, RAM **`0x20081e50`**. The identical virtual slot number in
the installed sequence manager refers to a different method and record.

## Source pin

9B47 earbud `rkof.bin`: 2,546,848 bytes, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code and table offsets in this note are raw file offsets. `0x200...` and
`0x201...` object addresses are runtime RAM values. The package includes
bounded excerpts and synthetic replay results, not the complete firmware
or live audio/telemetry.

## 1. Owner and route-specific binding

At `0x1d7582..0x1d759c`, bootstrap loads vtable base-minus-eight `0x23e1f4`
from literal `0x1d774c` and object RAM `0x20081e50` from `0x1d7750`. It installs
vtable `0x23e1fc`. During construction the base vtable `0x23ffe4` is installed
at `0x1d7636..0x1d763a`; the derived table is restored at `0x1d7668`.

Both tables bind slot `+0xa4` to `0x13aaa0`:

| Vtable | Word for `+0xa4` | Thumb function pointer |
| --- | --- | --- |
| `0x23e1fc` | `0x23e2a0` | `0x13aaa1` |
| `0x23ffe4` | `0x240088` | `0x13aaa1` |

Installed initialization method `0x13a194` references filename
`HeadsetLRSClientManager.cpp`, through `0x13a1f0 -> 0x252c67`.
Bootstrap `0x1d7764..0x1d7770` calls component initializer `0x15b30c` with
identifier `0x6c727330 + 0x1d = 0x6c72734d` (`lrsM`). That initializer calls
`0x15db78`, which stores the supplied identifier at object `+0x18`.

The installed property-set method is `0x12c200` (word `0x23e248`, slot
`+0x4c`). Its TBH table is indexed by `property - 0x1f4`. The entry for
**property `0x200`**, at `0x12c234`, is `0x01a7`, targeting `0x12c56a`.
That branch calls virtual slot `+0xa4` with the original property data
pointer, reaching `0x13aaa0`.

This must not be confused with sequence singleton `0x20076388`, vtable
`0x23c198`, slot `+0xa4`. That slot's word `0x23c23c` is `0x1335ed`:
method `0x1335ec` copies only eight input bytes to sequence `+0x20/+0x24`.
It is the target of API `0x13bd18`, and is unrelated to the LRS setup's
24-byte argument record.

## 2. Producer of the selector

Clock-tracker request wrapper `0x10af1c` builds a 20-byte queued callback
record. It loads a raw clock-kind word from its interface object `+8` at
`0x10af38` and places it at request `+4` at `0x10af46`. Pointer
`0x10b025` at `0x10af78` selects callback `0x10b024`. The wrapper's own
source filename is `clock_tracker_impl_rtk.cpp` (`0x10af80 -> 0x251465`).

When request byte `+0x10` equals one, callback `0x10b024` copies request
word `+4` into global `0x20118154 + 0x1c` (`0x10b036..0x10b03c`). Its
logging code then loads that same field and selects strings as follows:

```text
0x10b05c: load raw clock kind from global +0x1c
0x10b060: r3 = pointer to "PLL"  (0x252287)
0x10b062: r2 = pointer to "ASRC" (0x25228b)
0x10b064: compare raw kind with 1
0x10b068: if equal, replace r2 with r3
```

For callback request type zero or one (global `+0x18`), the setup branches
at `0x10b12a` and `0x10b11e` load the same raw clock-kind field. They subtract
one at `0x10b12e`, then call helper `0x1d4538`:

```text
clz  r0, r0
lsrs r2, r0, #5
bx   lr
```

For 32-bit operands, this gives `r2 = 1` only if the subtraction result was
zero; otherwise it gives zero. Consequently the third argument supplied
to API `0x13c2c0` is **`raw_clock_kind == 1`**. This is a source-backed
boolean, not a guessed enumeration.

## 3. API-to-setup argument construction

API `0x13c2c0` calls sequence singleton `0x20076388`, virtual slot `+0x134`.
Word `0x23c2cc` binds that slot to formatter `0x1345d8`.

The API stores its third argument at caller stack `+0x0c` at `0x13c2d4`.
Formatter `0x1345d8` loads that word through its frame pointer at `+0x14`
and writes it to its local property record `+0x10`, at `0x1345e6..0x1345e8`.
It submits the 24-byte record to graph set-property slot `+0x34`, component
`lrsM`, property **`0x200`**, at `0x134600..0x13460a`.

The source route therefore is:

```text
clock callback's raw kind == 1
  -> r2 at API 0x13c2c0
  -> caller stack +0x0c
  -> formatter 0x1345d8, property payload +0x10
  -> lrsM property 0x200
  -> base property switch 0x12c200
  -> HeadsetLRS virtual +0xa4, method 0x13aaa0
```

The formatter payload's word `+0x0c` is a **different path selector**.
Callback request type zero supplies one; request type one supplies two.
Method `0x13aaa0` constructs the cap values before reading that path
selector, but only the path with `+0x0c == 1` delivers the 24-byte dynamic
record to the source tracker at object `+0x23c` through virtual `+0x40`.
The other path must not be treated as that same configuration delivery.

The source-tracker pointer binding is explicit: bootstrap saves tracker
RAM `0x20076f00` at its stack `+0x3c` at `0x1d592e`, then loads that saved
pointer into HeadsetLRS object `+0x23c` at `0x1d7612..0x1d7614`.

## 4. Verification and boundaries

`verify_selector_source.py` checks 22 bounded code/data regions, 21
literal/binding words, 17 anchors and four source strings against the full
image pin. `bounded-proof.txt` renders the TBH table separately from code.

`replay_selector.py` executes original instructions from either selected
callback branch through helper `0x1d4538`, API `0x13c2c0`, formatter
`0x1345d8`, and installed property switch `0x12c200`. It stops on entry to
`0x13aaa0`, before executing setup. The only substituted call is graph
lookup, which resolves the already source-proven `lrsM`/`0x200` target to
the installed LRS object and invokes its real property method.

Eight synthetic cases combine request types zero/one with raw clock kinds
`0`, `1`, `2`, and `0xffffffff`. Every case produces the expected boolean
at setup argument `+0x10` and the distinct path selector at `+0x0c`. Values
`2` and `0xffffffff` are boundary examples, not claims that upstream
construction supports all such clock-kind values.

The companion tracker-limit replay separately executes the raw setup
branches and the limit arithmetic. This selector replay does not execute
the callback queue, initial logger, full graph registry lookup, dynamic
configuration delivery, physical clock correction, or audio recovery.

The profile names are now closed for this route. ReceiveBuffer/Game Mode
selection, a physical cause of glitches, recovery effectiveness and
steady-state clock behavior remain unproved by this package.
