# MTIC audio-quality fields depend on the collector mode

Date: **11 December 2026**. Scope: extracted **AirPods Pro 3 / 9B47 RKOF**.

## Correction

The existing DSP-to-MTIC proof establishes the offsets of the two eight-byte
arrays, but their **histogram meaning is conditional on the `dwn0` collection
branch**. The common callback also accepts successful results from modes `4`
and `5`. Those branches put other property values into the same positions and
leave the four positions normally used for PLC bins zero.

Consequently, the model, native event `0x00110001`, version and 451-byte length
identify the reviewed container/layout, but **do not by themselves establish
that these fields contain the four-bin `dwn0` PLC/GAP histograms**. A decoder should
retain the words as uninterpreted values until it establishes the producing
branch, or proves that the particular exported row can only come from `dwn0`.
The current trace does not establish a reliable mode discriminator elsewhere
in the delivered record. It also does not prove that no such discriminator
exists.

This is a firmware/code correction, supported by execution of the actual
collector and callback with controlled input providers. It is **not** a newly
captured audio-quality asset or proof that modes `4`/`5` reach an MTIC offer in
a normal live session. Normal A2DP/HFP teardown reachability, collection mode,
shared-cache freshness, peer eligibility and successful UARP delivery remain
separate questions.

## Identity and reproduction

| Image | Length | SHA-256 |
| --- | ---: | --- |
| RKOF | 2,546,848 bytes | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |

Code and table addresses are extracted-image offsets. Explicit `0x200…` and
`0x201…` values are runtime RAM addresses. Stored Thumb function pointers have
bit zero set.

Run the static verifier with Python's standard library:

```sh
python3 verify_collector_modes.py --rkof /path/to/rkof.bin --out /tmp/mtic-mode-verification.json
```

Run the instruction replay with Unicorn **2.1.4** installed:

```sh
python3 replay_collector_modes.py --rkof /path/to/rkof.bin --out /tmp/mtic-mode-replay.json
```

The checked-in [proof specification](proof-spec.json),
[bounded disassembly](bounded-proof.txt), [static receipt](verification.json),
and [replay results](replay-results.json) retain only bounded derived evidence
and synthetic inputs. They contain no complete firmware or private telemetry.
The static verifier checks the complete input identity, 15 bounded-region
hashes, seven pointer/literal words, and 46 exact instruction anchors. The
static arithmetic examples are explicitly separate from the instruction replay.

## 1. The installed collector has three data paths

Singleton `0x20076388` uses vtable `0x23c198`; slot `+0x24c`, stored at
`0x23c3e4`, points to collector `0x135cec`. Quality callback `0x10a8bc` calls
that installed slot after zeroing its `0x34`-byte output buffer.

The collector obtains a mode through `0x13bdc0`, which calls virtual slot
`+0x1c4`. The installed getter at `0x13559c` copies 28 bytes beginning at
sequence-object `+0x124`; the collector tests the first word of that result.
The comparisons at `0x135d3e–0x135d44` dispatch as follows:

| Mode tested by collector | Graph component | Collection path |
| --- | --- | --- |
| `4` | `0x64756c6c` (`dull`) | Property `0x132`, 56-byte reply; selected 32-bit words are narrowed/combined |
| `5` | `0x64756c74` (`dult`) | Property `0x132`, 20-byte reply; selected 32-bit words are narrowed/combined |
| Every other tested value | `0x64776e30` (`dwn0`) | Properties `0x1b4` and `0x1b3`, eight bytes each, provide the previously traced GAP/PLC arrays |

These are internal graph selectors and property numbers, not host wire
commands. This pass does not assign a public transport or codec name to modes
`4` and `5`.

Both alternate branches also read properties `0x136`, `0x135` and `0x137`.
The claim here concerns the exact words selected from `0x132`; their complete
source semantics are not newly assigned by this pass.

## 2. Exact alternate-mode mapping

Let `R[n]` be the little-endian 32-bit word at byte offset `n` in the relevant
property-`0x132` reply. `low16(x)` means the low 16 bits, including after the
32-bit addition. The actual `strh` instructions narrow these values; they do
not perform the decoder histogram's saturation operation.

| Collector output | Quality-cache offset | Decoded MTIC payload offset | `dwn0` branch | Mode `4` | Mode `5` |
| --- | --- | --- | --- | --- | --- |
| `+0x20…+0x27` | `+0x04…+0x0b` | `+0x55…+0x5c` | Four PLC bins | Four zeros | Four zeros |
| `+0x18` | `+0x0e` | `+0x5f` | GAP bin 0 | `low16(R[0x20])` | `low16(R[0x04])` |
| `+0x1a` | `+0x10` | `+0x61` | GAP bin 1 | `low16(R[0x24])` | `low16(R[0x08])` |
| `+0x1c` | `+0x12` | `+0x63` | GAP bin 2 | `low16(R[0x28] + R[0x2c])` | `low16(R[0x0c] + R[0x10])` |
| `+0x1e` | `+0x14` | `+0x65` | GAP bin 3 | Literal zero | Literal zero |

Mode `4` reads its 56-byte reply at `0x135d90–0x135da2`, then selects and
narrows these fields at `0x135daa–0x135dca`. Mode `5` reads its 20-byte reply
at `0x135e2a–0x135e3a`, then selects and narrows at `0x135e42–0x135e60`.
Both reuse the `strh` at `0x135e60` for the summed field. Neither branch reads
properties `0x1b3`/`0x1b4` or writes collector output `+0x20…+0x27`.

The common callback's stores at `0x10a8ec–0x10a8fe` do not test the mode. They
copy output `+0x20…+0x27` to cache `+4…+0xb`, output `+0x18…+0x1f` to
cache `+0xe…+0x15`, and output `+0x28…+0x2f` to cache `+0x2c…+0x33`.

The two following slots, cache `+0x0c` and `+0x16` (MTIC `+0x5d` and `+0x67`),
remain unwritten by this callback in all three paths. This does not identify
other writers or their values in a real record.

The existing [DSP-to-MTIC proof](../../audio-transport/dsp-route/FINDINGS.md)
establishes the installed provider's 72-byte cache copy, its common 370-byte
native body, metric ID/version and the body offset `0x51` within the 451-byte
payload. The same provider/copy anchors are pinned here. There is no
mode-specific transformation in these cache-copy/body-copy methods. The
payload offsets in the table are derived through that established route;
this replay does not execute the UARP asset builder.

## 3. Instruction replay results

The replay runs the original RKOF instructions beginning at callback
`0x10a8bc`, including the zero fill, installed collector dispatch, mode
comparisons, alternate-branch arithmetic, halfword stores and common cache
copies. It supplies controlled graph-property replies and a controlled mode
API result. The mode value `0` is a synthetic representative of the `dwn0`
branch, not a claim that mode `0` was observed on hardware.

| Controlled mode | Four words at cache `+4` / eventual MTIC `+0x55` | Four words at cache `+0xe` / eventual MTIC `+0x5f` |
| --- | --- | --- |
| `0` (`dwn0` branch) | `55, 66, 77, 88` | `11, 22, 33, 44` |
| `4` | `0, 0, 0, 0` | `9, 10, 23, 0` |
| `5` | `0, 0, 0, 0` | `2, 3, 1, 0` |

For example, mode `5` receives `R[0x0c] = 0x4ffff` and
`R[0x10] = 0x50002`. The actual instructions add them to `0xa0001` and
store `1` in the third halfword. This is narrowing, not saturation. The
cache is prefilled with `0xa5` so that unwritten fields remain distinguishable
from freshly written zeros. The two following slots retain that sentinel.

Precisely controlled/stubbed boundaries are:

- Graph properties at fake vtable slots `+0x2c`/`+0x30`: synthetic successful
  replies of the exact requested widths; there is no DSP/device interaction.
- Mode API `0x13bdc0`: synthetic successful 28-byte result. The mode tests and
  all subsequent data routing execute as firmware instructions.
- Lock helpers `0x1ccd78` and `0x1cd32e`: synchronization suppressed in this
  single-threaded replay.
- Stream lookup `0x1cec8e`, completion allocation `0x1ce434` and delivery
  `0x1c8c08`: controlled stream/buffer addresses and suppressed completion I/O.
  The actual callback writes event `0x121` into the allocated synthetic buffer.

No collector decision, arithmetic/store instruction or cache copy is stubbed.
The A15 execution profile supplies the needed Thumb ISA in Unicorn; it is not
a hardware CPU identification. The harness stops at a controlled return
address and rejects the known error/assertion paths.

## 4. What is established, and what remains open

**New:** The cached field interpretation depends on the collector branch.
Modes `4`/`5` use alternate 32-bit inputs, low-16-bit narrowing, a combined
counter and explicit zeros. Consequently, zeros in the apparent PLC slots
cannot establish zero concealment when the producing branch is unknown.
Likewise, run-length buckets and saturation cannot be applied to all rows
solely because native ID/version and length match.

**Previously established and unchanged:** The `dwn0` branch's four PLC/GAP
histogram meanings and offsets, the installed native ID/version/body size,
the transport framing, the peer SDP gate, normal A2DP/HFP teardown collection,
and solicitation's queue-retry behavior.

**Still open:** A trustworthy on-record discriminator or an independently
established restriction to `dwn0` for a particular emitted record; the live
reachability of the alternate branches through normal export; per-session
freshness; successful delivery of any native `0x00110001` row; and the full
meanings of the alternate counter words. The fetched mode record is not
copied by the snapshot callback. Collector `+0x30`, sourced independently
from sequence `+0x16c`, is also not copied; this field is not identified here
as a mode tag. These local omissions are not proof that every other field in
the entire 451-byte payload lacks a discriminator.

A practical observer should retain the complete native payload and associated
connection/stream context first. It may recognize the pinned audio-quality
record family while keeping these words unlabeled. Add PLC/GAP histogram
labels only after establishing `dwn0` provenance; do not infer that provenance
from the zeros or numerical shape of the fields themselves.
