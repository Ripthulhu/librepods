# 9B47 receiver diagnostics: DSP properties reach a native MTIC telemetry asset

Static reverse engineering, 9 December 2026. This artifact traces the supplied
AirPods Pro 3 9B47 images. It does not execute firmware, contact an AirPod, modify
the app, or establish that a particular listening session produced a report.

## Finding

The selected decoder's PLC and GAP histograms have a concrete firmware export
consumer. RKOF reads the downlink graph properties, copies four `uint16` bins of
each into its audio-quality record, and supplies that record to a telemetry
provider. The **installed provider submits native metric ID `0x11`, version
`1`, in a `MTIC` UARP asset**. The resulting per-payload data is **451 bytes**.
Within that payload, the copied PLC bins begin at **`0x55`** and the GAP bins
begin at **`0x5f`**.

An intermediate caller supplies an older-looking subtype `0x1e`, but the actual
installed adapter discards that argument and submits its own native metric ID.
Matching the intermediate layout to an Apple host's older AACP logging parser
would therefore be insufficient to establish the active transport. This pass
follows the installed virtual tables through the UARP serializer and its data
read callback instead. See the bounded proof's provider, parent logger,
scheduler, UARP transport and reader sections.

The lower Bluetooth/AACP envelope and any live capture observations are outside
this artifact. They should be established independently from host code and
captures. A valid `MTIC` transfer by itself does not prove that native metric
`0x11` occurred in it.

## Image identities and address convention

| Image | Length | SHA256 |
|---|---:|---|
| RKOF | 2,546,848 bytes | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| SBD1 | 1,582,080 bytes | `c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf` |

Code and table addresses below are **extracted-image file offsets**. RKOF is
Thumb code; stored function pointers have bit zero set. Explicit `0x200…` and
`0x201…` values are firmware global addresses, not file offsets. SBD1 is
AArch64, and its file-relative disassembly is not its runtime virtual address.

## 1. Graph-level collection

The SBD1 `DownLinkClientMgr` switch at `0x899c8–0x899f4` dispatches through the
halfword table at `0x103bcc`. The selected decoder is held at `this+0x98`.

| Downlink proxy | Decoder property | Switch target | Value |
|---|---|---|---|
| `0x19f` | `0x25c` | `0x89cbc` | PLC scalar counter |
| `0x1a0` | `0x25d` | `0x89e8c` | GAP scalar counter |
| `0x1b3` | `0x262` | `0x89dcc` | PLC histogram, 8 bytes |
| `0x1b4` | `0x263` | `0x89a44` | GAP histogram, 8 bytes |

These names and the four-bin source interpretation continue the prior decoder
analysis. The current proof independently pins the proxy switch, decoder
property constants and histogram storage registration at
`0x9bea4–0x9bec8`. They are graph properties, **not wire opcodes**.

RKOF's collector at `0x135cec` first reads common graph state and obtains a
mode. Modes `4` and `5` have separate collection branches. The branch at
`0x135e66`, used for other modes, selects numeric graph identifier
`0x64776e30` (`dwn0`) and reads the four properties above:

| Proxy | Collector output offset | Requested size |
|---|---:|---:|
| GAP scalar `0x1a0` | `+0x10` | scalar accessor |
| PLC scalar `0x19f` | `+0x14` | scalar accessor |
| GAP histogram `0x1b4` | `+0x18` | 8 bytes |
| PLC histogram `0x1b3` | `+0x20` | 8 bytes |

The collector is not merely an unreferenced helper. Initialization installs
vtable `0x23c198` on singleton `0x20076388`; slot `+0x24c`, stored at
`0x23c3e4`, points to `0x135cec`. The audio-quality callback at `0x10a8bc`
calls precisely that slot.

## 2. Native audio-quality snapshot

The request interface at `0x10a898` queues callback `0x10a8bc`. Its context
contains the metrics lock, destination record, stream identifier and interface
object. On a successful collector call, the callback locks the destination
and performs these copies:

| Source in the collector result | Destination in the native quality record |
|---|---|
| PLC histogram `+0x20…+0x27` | `+0x04…+0x0b` |
| GAP histogram `+0x18…+0x1f` | `+0x0e…+0x15` |
| Additional fields `+0x28…+0x2f` | `+0x2c…+0x33` |

The metrics manager is singleton `0x20074e10`. Its lock is at `+0x18`,
and its 72-byte quality record is at `+0x24`. Initialization at
`0x111942–0x1119a8` installs the request interface and clears that record.
The manager is published at `[0x20114cb8+0x28]` by `0x111b4e–0x111b50`.

The **scalar** PLC and GAP values read by the collector are **not copied by
this callback**. The path proves histogram export, not an export of those
scalar counters. Likewise, only four bins are supplied by the decoder here.
The following two-byte slots at quality-record `+0x0c` and `+0x16` are not
written by this callback. Do not invent a fifth DSP bucket or label its meaning
from a five-slot host structure. This pass does not prove that those slots
remain zero under every other writer or every mode.

After the copy, the callback attempts to post internal completion event
`0x121` to its stream. That event is not a host message. This pass does not
establish a periodic sampling interval or exactly when an app should expect a
fresh quality snapshot.

## 3. Report assembly and the crucial installed adapter

Provider method `0xe00c8` loads the same manager through
`[0x20114cb8+0x28]`, takes its lock, and copies 72 bytes from manager `+0x24`.
The report assembler at `0x8fe7c` calls this provider method with destination
`P+0x1d` (`0x8feda–0x8fee4`). Consequently, in that intermediate buffer the
PLC and GAP first-four-bin arrays begin at `P+0x21` and `P+0x2b`.

The assembler passes arguments subtype `0x1e`, pointer `P`, and length
`0x18f` (399) to provider slot `+8` at `0x8ff1a–0x8ff2a`. Initialization
binds that slot to **`0xe00be`**, through vtable `0x23268c`. This implementation
does the following:

1. Select the embedded logger at provider `+4`.
2. Replace the source pointer with **`P+0x1d`**.
3. Copy **`0x172` (370) bytes**, ignoring the caller's `0x1e` and `0x18f`.
4. Submit the embedded logger's registered ID and body length to its parent.

The embedded logger is initialized at `0x17f0a6–0x17f0c8` with **ID `0x11`**
and **length `0x172`**. Its parent is singleton `0x200cda00`. The parent virtual
slot `+0x14` resolves to `0xd1f3c`. These bindings establish which implementation
the intermediate caller actually reaches.

This is why the older-shaped `0x1e` call is not a sufficient wire-format
definition for this firmware.

## 4. Native record, MTIC metadata, and exact payload offsets

Parent method `0xd1f3c` obtains a 16-bit version from table `0x24282c` indexed
by the low byte of the native ID. Entry `0x11` is **1**. It combines the values
as `(ID << 16) | version`, producing **`0x00110001`**.

The method allocates and clears a native queued record of `body length+0x5b`.
For this report, that is **461 bytes**. It stores the combined ID/version at
native-entry `+0x56` and copies the 370-byte body at native-entry `+0x5b`.
Additional common metadata occupies the prefix. This is a queued native
record, not the raw Bluetooth frame.

Scheduler `0xf89b4` prepares a UARP asset tagged by numeric value `0x4349544d`,
whose little-endian bytes spell **`MTIC`**. It describes a payload length of
native-entry size minus `0x0a`, and supplies the combined native ID/version
as payload metadata. The transport is a concrete installed interface:

| Binding | Evidence |
|---|---|
| Parent `+0x2c` is the UARP adapter | `0x17ed76–0x17edae` |
| Installed adapter vtable | `0x242e34` |
| Adapter send slot `+0x40` | word `0x242e74` → `0xeea2c` |
| MTIC tag recognition and builder | `0xeeb6a–0xeeb8a` → `0x11fdbc` |
| UARP asset registration/offer | `0xeebb4–0xeebda` → `0x12057c` |

The adapter contains referenced `UARPL3Accessory.c` assertions, including the
asset descriptor magic and nonzero payload count checks. The MTIC builder
passes the combined native ID/version through `REV32` before adding the
four-byte metadata value, so the value bytes are **`00 11 00 01`**.

The adapter checks the optional reader at asset descriptor `+0x2c`
(`0xeeace–0xeeae0`) and selects `0xd4a1c` when that field is zero.
The traced scheduler initializes this descriptor through adapter slot `+0x2c`
(`0xee9a6` → `0x81b54`), which clears all `0x38` bytes, including that optional
field. The scheduler fills its descriptor fields without replacing this
callback with a nonzero value: it also explicitly stores zero at parent
`+0x124`, which is descriptor `+0x2c`, at `0xf8b20`.
Thus this path selects the default reader; a caller supplying a
nonzero callback would select that callback instead.
The default reader's MTIC branch finds the queued record and computes the returned
source as **native-entry + requested offset + `0x0a`** at
`0xd4b68–0xd4b6c`. It then copies the requested byte count. This proves the
ten-byte prefix removal and the resulting offsets, rather than inferring them
from a coincidental payload length.

| Quantity | Value |
|---|---:|
| Native metric ID / version | `0x11` / `1` |
| Combined MTIC metadata value | `0x00110001` |
| Per-payload data length | **451 bytes** |
| Native audio-quality body begins | `+0x51` |
| Four copied PLC `uint16le` bins | `+0x55`, `+0x57`, `+0x59`, `+0x5b` |
| Next PLC structure slot, not written by this DSP copy | `+0x5d` |
| Four copied GAP `uint16le` bins | `+0x5f`, `+0x61`, `+0x63`, `+0x65` |
| Next GAP structure slot, not written by this DSP copy | `+0x67` |

All offsets in this table are relative to the **decoded MTIC payload data**,
after parsing the UARP asset and its per-payload descriptors/metadata. They
are not relative to an AACP packet, a UARP response, or the whole MTIC asset.
Require the native ID, version, tag and length together before decoding.

## 5. Bounded trigger and gating facts

The assembler's event filter is exact: it requires the event's first halfword
to equal **`0x4153`**, and accepts a byte at event `+2` for which
`(byte | 2) == 0x17`. The only accepted byte values are **`0x15` and `0x17`**.
This artifact has not assigned semantic names such as play, pause, disconnect,
or stream end to those values.

The installed provider also checks the byte at global `0x2000b37c+0x17`
before submission (`0xe00a4`), and the native queue requires the parent's
state at `+0x160` (`0xd1f46`). Those are real runtime conditions. This artifact
does not establish their complete lifecycle, all possible overrides, or a
host command that forces quality reports. Related analysis of peer-identity
gating belongs in a separate evidence set and should not be confused with
normal AACP debug-log subscription controls.

## Practical interpretation and remaining boundary

The useful collection target is now concrete: preserve `MTIC` assets, retain
the per-payload native type/version and length, and recognize the exact 451-byte
native audio-quality layout when it occurs. Preserve unknown payloads rather
than interpreting every telemetry record as this one. Compare histograms with
the decoder's previously established lifecycle and reset semantics before
calculating deltas.

Still unproven here: a live occurrence of native metric `0x11`/version `1`,
semantic names for the assembly-trigger subtypes, sampling cadence, and whether
all phone profiles permit the provider gate. No new graph-property request,
logger activation command, or firmware write is proposed by this artifact.

## Reproduction

`bounded-proof.txt` contains selected code and table evidence.
`proof-spec.json` pins bounded regions, pointer words, branches, strings,
the SBD1 proxy table and layout observations.

```bash
python3 -B verify_dsp_route.py \
  --rkof /path/to/rkof.bin \
  --sbd1 /path/to/sbd1.bin \
  --out /tmp/airpods-dsp-route-check
```

The verifier requires only Python's standard library, refuses `-O`/`-OO`, and
rejects an output directory inside this evidence package. A passing result means
the specified code/data and source-derived layout match these exact images;
it is not a live-device test or firmware emulation.
