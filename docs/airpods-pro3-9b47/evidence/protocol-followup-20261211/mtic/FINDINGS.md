# 9B47 MTIC follow-up: sequence-mode writer and ULLA proxy identities

## Result and what is new

The collector's two non-`dwn0` alternatives can now be named from actual
object registration and installed vtables:

| Cached sequence mode | Collector component | Registered receiver proxy |
| --- | --- | --- |
| `4` | `0x64756c6c` (`dull`) | `UllaRxClientMgrProxy.cpp` |
| `5` | `0x64756c74` (`dult`) | `UllaLiteRxClientMgrProxy.cpp` |

The earlier audit proved that these modes supply different, shorter counter
layouts to the same quality-cache slots. This follow-up closes the receiver
identities and an installed producer of the mode word. It does **not** close
live delivery of either alternative into a native MTIC asset, a complete
record discriminator, or an Android control that selects these receivers.

The selected word is the first word of the sequence manager's cached 28-byte
audio configuration at `sequence + 0x124`. One installed audio-mode callback
reads that record, changes its first word, and passes the entire record to
the installed setter. The setter copies the requested configuration into
that cache before later transition/apply processing. Therefore this is
configuration-selection context; it is not, by itself, a proof of the
receiver that was physically active when a particular exported sample was
produced.

## Pinned source and reproducibility

Image: earbud `rkof.bin`, 9B47; size **2,546,848 bytes**; SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
All instruction addresses are Thumb code/raw file offsets in that image;
addresses beginning `0x200...` are runtime RAM objects, not file offsets.
Function pointers retain the Thumb bit in data tables.

`proof-spec.json` pins 22 bounded source regions, 21 literal/binding words,
23 instruction/table anchors and two source filename strings. The package
contains no complete firmware, captured device telemetry or secrets.

```bash
python3 verify_mode_source.py --rkof /private/path/rkof.bin --out source-checks.json
python3 replay_mode_request.py --rkof /private/path/rkof.bin --out replay-results.json
```

The first command requires only Python's standard library. The second uses
Unicorn 2.x; this pass ran it with **2.1.4**. Its Cortex-A15 emulation profile
is only an execution profile, not a hardware CPU identification.

## 1. Installed writer of the cached sequence mode

### Request interface and callback

The audio-mode interface initialized at `0x1106c4..0x1106de` installs
`0x238ab0 + 8` as its vtable and stores that interface pointer at
`[0x20074338 + 0x2c]`. Vtable word `0x238ab8` is `0x10a77d`.

Request wrapper `0x10a77c` queues an eight-byte request containing its two
arguments to callback `0x10a7bc` through `0x810b0`; callback pointer
`0x10a7bd` is at `0x10a7b0`.

The callback obtains the old 28-byte configuration via `0x13bdc0`, then
switches on the request's word at `+4`. Its TBB is at `0x10a7d6`; the six
table bytes at `0x10a7da` are `03 0b 07 09 05 4d`.

| Request input type | Selected first word | Source branch | Qualification |
| --- | --- | --- | --- |
| `0` | `0` | `0x10a7fa` | Default zero selection |
| `1` | `1` | `0x10a7e0` | Direct |
| `2` | `3` | `0x10a7f0..0x10a7f6` | Requires nonzero return from `0x10dcc8`; otherwise assertion path |
| `3` | `4` | `0x10a7e8` | Selects the collector's ULLA receiver path |
| `4` | `5` | `0x10a7ec` | Selects the collector's ULLA Lite receiver path |
| `5` | `6` | `0x10a7e4` | Direct |
| `6` | none | `0x10a874` | Assertion branch before the setter |

Unsigned inputs greater than six also choose zero before the setter, but
the later completion-event selection asserts for those out-of-range input
types (`0x10a80c..0x10a80e -> 0x10a868`). This is **not** an additional valid
request range.

The callback writes only the first word at `0x10a7fc`, then calls the setter
API at `0x10a800`. Its remaining six words originate from the getter.
These are internal audio-mode request types; they have not been equated to
stream-type bytes or a public user-facing enumeration.

### Setter binding and copy

The API setter `0x13bd60` loads singleton `0x20076388` and calls virtual slot
`+0x1c0` at `0x13bd84..0x13bd8a`. Installed vtable `0x23c198` holds
`0x135259` at `0x23c358`, selecting setter `0x135258`.

That setter obtains the current `cAud` (`0x63417564`) property into a local
28-byte record at `0x135270..0x135276`, uses the requested configuration
through `fp`, and sets `r8 = sequence + 0x124` at `0x1352a2`. After successful
property setting through virtual slot `+0x20` and a transition check through
slot `+0x2d0`, it executes:

```text
0x1353ca: mov r0, r8       ; destination = sequence + 0x124
0x1353cc: mov r1, fp       ; source = caller's requested configuration
0x1353ce: bl  0x1cf94a     ; copies 28 bytes
```

The copy happens before subsequent virtual `+0x2d4` processing at
`0x1353f8..0x135408` and the later graph-application call `0x13734c` at
`0x1354a4` on the applicable path. Other paths increment a pending-reference
count and call virtual `+0x340` at `0x1354de..0x1354f8`. We have not modeled
all those branches or established an atomic cache/physical-graph invariant.

The getter API `0x13bdc0` calls slot `+0x1c4`. Word `0x23c35c` binds this to
`0x13559c`, which copies from `sequence + 0x124` using the same 28-byte
helper. Collector `0x135cec` calls that API at `0x135d32`, reads the first
word and tests `5`, then `4`, at `0x135d3e..0x135d44`.

Startup also prepares a zero-filled 28-byte local record at
`0x1101c4..0x1101c6` through helper `0x1cb8ae` and supplies it to the setter
at `0x1102f2..0x1102f4`. This establishes a startup request, not a claim that
the full setter can never fail or that every physical graph is already idle.

## 2. Component registration closes the names

### Mode 4: ULLA receiver

At `0x1d5d16..0x1d5d5c`, startup constructs object `0x2007a560`. It installs
vtable `0x23cf64 + 8 = 0x23cf6c`, constructs the base and reinstalls that
vtable. At `0x1d5d56`, literal `0x1d5ea4` supplies component identifier
`0x64756c6c`; `0x1d5d5c` invokes initializer `0x124ac2` with this object and
identifier.

Initializer `0x124ac2` calls `0x15c054`, which calls `0x15db78`. The latter
stores the supplied identifier at object `+0x18` (`0x15dba2`). This is the
same property identifier passed to the generic initialization chain, not a
coincidental nearby string.

Vtable slot `+0x48` is word `0x23cfb4 = 0x13b6bd`. Installed method
`0x13b6bc` refers to `UllaRxClientMgrProxy.cpp` through literal
`0x13b730 = 0x252c94`. The collector's mode-4 branch requests component
`0x64756c6c`. The object registration and installed method therefore bind
that component to the ULLA receiver proxy.

### Mode 5: ULLA Lite receiver

The adjacent startup block `0x1d5d76..0x1d5dbe` constructs object
`0x2007a770` with vtable `0x23cff8 + 8 = 0x23d000`. At `0x1d5db2` it loads
`0x64756c6c`, adds eight at `0x1d5db8`, and calls the same initializer with
identifier `0x64756c74`.

Vtable slot `+0x48` is word `0x23d048 = 0x13d7e5`. Installed method
`0x13d7e4` refers to `UllaLiteRxClientMgrProxy.cpp` through literal
`0x13d858 = 0x252f95`. The collector's mode-5 branch performs the same
`dull + 8` calculation at `0x135dea`.

The source establishes the two receiver-family names. It does not expand
the acronym, identify these as Bluetooth LE Audio, or show that LibrePods'
15 ms A2DP game-mode command selects either one.

## 3. Executed checks and their boundary

`replay_mode_request.py` executes the unmodified callback, real getter API,
installed getter, 28-byte memcpy and setter API wrapper. It stops upon entry
to the installed setter, verifying its object and input record. External
boundaries are explicit: the scoped lock is synthetic, optional log-record
lookup returns null, and type-2's gate is controlled.

Ten cases cover input types zero through seven, `0xffffffff`, and type two
with the gate clear. For ordinary branches, the selected first word is
correct and the six unrelated words are preserved. Type six and gated-off
type two reach their respective assertion branches. Inputs seven and
`0xffffffff` are only tested to the setter boundary, before their subsequent
invalid completion-event checks.

A separate bounded execution starts at `0x1353ca` with `r8` and `fp`
explicitly initialized. It proves that the original copy block puts all
28 supplied bytes into `sequence + 0x124`. This is intentionally separate
from complete setter validation; it does not pretend the caller passed
all graph transition preconditions.

No device, Bluetooth command, packet capture, real DSP reply, queued
completion or final MTIC export was involved.

## 4. Preserved boundaries for the protocol documentation

The previous audit's mode-sensitive counter derivation and shared-cache
export proof remain unchanged. The new names improve their provenance.
The following limitations still apply:

- No reliable delivered-record discriminator for the sampled collector mode
  is established. This is an open question, not a proof that no such field
  exists anywhere in the complete native record.
- Quality-cache bytes zero and one are already known lifecycle context:
  stream type and a codec-related byte from `stream + 0xc0`, initialized by
  `0xff070`'s stream event-2 handling. With the existing payload-body mapping,
  they correspond to native MTIC payload `+0x51` and `+0x52`. This is offset
  composition of old facts, not a new stream/codec discovery and not a
  demonstrated collector-mode tag.
- No export restriction has been proved that makes every `0x00110001`,
  451-byte record necessarily a `dwn0` sample. Conversely, source reachability
  of these alternate collector branches is not proof of their live export.
- Stream type, audio-mode input type, and sequence configuration mode are
  separate namespaces. Numeric values must not be substituted between them.
- The complete names and units of the alternate receivers' property
  `0x132` counters remain open. They must not be labeled as `dwn0` GAP/PLC
  duration histograms merely because the same cache slots carry them.

Suggested doc correction: replace the old “unidentified mode 4/5 receiver
branches” wording with the source-backed ULLA/ULLA Lite proxy names and add
the installed configuration-writer chain. Keep the existing live-delivery,
shared-cache provenance and Android implementation gates.
