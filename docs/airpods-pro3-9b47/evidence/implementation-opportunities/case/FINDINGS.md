# Case and charging feature research

**Historical baseline:** this pass audited commit `12c7de6`. Status-6 decoding
and distinct charging labels subsequently shipped in pixel220. The
[temporary full-charge follow-up](../../charging-override/README.md)
resolves the host payload, Unix clock and two-policy firmware effect with
bounded instruction replay. The original findings and evidence below remain
as the record of what was known at this pass; physical charging validation is
still outstanding.

## Result and priority

Two useful gaps survive comparison with the current Android app:

1. **Represent battery status 6 and distinguish it from status 5.** The supplied Apple host explicitly identifies these as Optimized Battery Charging (OBC) and Dynamic End of Charging (DEOC), respectively. The 9B47 firmware produces both values in the ordinary battery report. The current app treats 6 as unknown and labels 5 generically as optimized charging. This is the strongest immediately implementable result.
2. **Investigate a temporary DEOC-off window carried by AACP message 0x59.** This is a real parser, persistent record, and policy-consumer route in 9B47, rather than a string-only lead. Its accepted payload structure is recovered. The timestamp epoch, clock setup, physical charging effect, and matching Apple host payload writer remain unresolved, so this is not ready for a user-facing control.

The host also calls status 0 fully charged. However, the current app deliberately calls 0 unknown after an observed Pro 3 failure. Status 0 therefore needs context-aware handling and a captured valid observation before a blanket semantic change across models. Status 6 can be addressed independently.

No app code, firmware, or device configuration was changed. No command was sent to a device. All conclusions are static and tied to the exact inputs below.

## Current app baseline

The audit uses repository commit `12c7de6763dfa473e0d0afcce3ba94f385272449` and the current `android/README.md` and Kotlin sources. Historical upstream documentation was not used as the current feature inventory.

Already implemented features include case sound enable/disable and volume; optimized charging configuration through **control identifier 0x3B**; encrypted case-opening battery observations; and battery-health displays for capacity, cycles, temperatures, charge duration, and wireless charging share. These are not new feature proposals.

AACP **message opcode 0x59** is distinct from control identifier 0x3B. The message has an enum entry in `types/Opcodes.kt`, but the inspected app has no dedicated 0x59 send/receive implementation. The existing charging toggle uses 0x3B.

The relevant source identities and bounded excerpts are in [current-app-audit.txt](current-app-audit.txt) and [proof-spec.json](proof-spec.json). The latter pins ten complete app files by SHA256, including the packet parser, shared status enum, AACP manager, current README, battery-health decoder, BLE decoder, navigation binding, and battery-health screen.

## 1. Ordinary battery reports expose more charging state than the app accepts

### Wire shape and firmware producer

RKOF function `0x95808`, with the bounded send path at `0x9585a..0x958cc`, constructs a battery message as:

| Field | Width |
| --- | ---: |
| Message opcode `0x0004` | 2 bytes, little endian |
| Record count | 1 byte |
| Records | 5 bytes each |

This describes the service message body after the common AACP header. The firmware copies each five-byte record unchanged. In a record, the battery percentage is at offset 2 and charging status at offset 3. The current Kotlin parser independently uses this exact structure.

The builder `0x168f20` calls the common status helper `0x16906c` for the local bud, peer bud, and case and stores its result at record offset 3 (`0x168fc4`, `0x169010`, `0x169038`). The helper has explicit outputs 6 and 5 at `0x16909e` and `0x1690a4`; these are selected by internal charge-policy values 1 and 2. A separate path can yield 0 via `0x1cf0e2`. That helper returns 1 for a zero argument and 0 otherwise. These values are real firmware outputs, not unused host enum strings.

### Apple host interpretation

In the supplied iOS bluetoothd, the update-battery path at preferred VM `0x1001af470..0x1001af51c` reads record byte 3 and compares it against 1, 0, 5, and 6. Those comparisons supply the named arguments of the battery update log. The create-battery path repeats the same comparisons. A caller at `0x1001b5340..0x1001b53e4` iterates five-byte records and calls the update function.

| Wire status | Meaning explicitly named by this host | Current packet parser |
| ---: | --- | --- |
| 0 | Fully charged | `UNKNOWN` |
| 1 | Charging | `CHARGING` |
| 5 | DEOC charging; separate host name “Dynamic End of Charging Engaged” | `OPTIMIZED_CHARGING` |
| 6 | OBC charging; separate host name “Optimized Battery Charging Engaged” | `UNKNOWN` |

The named format string is at host file offset `0xab6187`; the equivalent create format is at `0xab6218`. The separate DEOC/OBC names occur at `0xa56e7c` and `0xa56e9c`. The instruction-to-format-argument correspondence, rather than those names alone, grounds the mapping.

This research does not assign a new meaning to status 3. The existing level-255 and status-4 disconnected handling should remain part of the validity rules.

### Practical implementation

The strongest next change is to retain raw status and model DEOC and OBC as separate accepted states, with an explicit mapping for status 6. Update both `BatteryInfoPacket.parse` and `BatteryStatus.fromAirPodsByte`, then carry the accepted state through battery cards and the battery-health screen. Keep the existing rules for stale, unavailable, and disconnected observations.

This also fixes a concrete downstream consequence: `mergeBatteryReports` can replace an unknown observation with the previous percentage marked disconnected when a prior valid observation exists. A valid status-6 observation currently takes that path. The source does not establish that this happened in a particular captured session; it establishes the conditional behavior of the current code.

Status 0 deserves a separate decision. `Types.kt` contains an explicit comment that it was observed after a Pro 3 crash. A host interpretation of fully charged does not prove that every zero-valued report is trustworthy. A future implementation should use a fresh, valid battery record and retained raw code, preserve the failure/staleness path, and validate a real full-charge observation before treating all status-0 reports as full. This package supplies no new device capture.

Do not infer remaining charging minutes, an exact percentage limit, or whether physical current is zero from status 5 or 6 alone. Those are different claims from the recovered host state labels.

## 2. Message 0x59 carries a persistent DEOC window

### Host framing

The Apple host function at preferred VM `0x1002646e4..0x100264828` serializes:

| Field | Width |
| --- | ---: |
| Opcode `0x0059` | 2 bytes, little endian |
| Payload length `N` | 2 bytes, little endian |
| Payload | `N` bytes |

It rejects a null payload or zero length before serialization. Its caller identifies the operation as sending a Dynamic End of Charge message. This establishes transport framing, not the inner command meaning.

### Firmware route

The following chain is grounded by the dispatch table, callback installation, worker literal, and direct branches in the bounded proof:

| Stage | RKOF location | Result |
| --- | --- | --- |
| AACP jump table | entry `0x79372` | Opcode 0x59 selects `0x79d2e` |
| Message dispatcher | `0x79d2e..0x79d54` | Uses callback-table slot `+0xe8` |
| Callback installation | `0xe29f2..0xe29f8`, literal `0xe2b30` | Installs Thumb function `0xe3594` |
| Callback wrapper | `0xe3594`, worker literal `0xe35ac` | Copies the peer address/body and queues `0xe3860` |
| Worker | `0xe3860..0xe3878` | Passes owned body and u16 length to `0xb2cb8` |
| Subtype dispatcher | `0xb2cb8..0xb2d16`, table `0x230118` | Only subtype 1 has a handler |
| Subtype-1 handler | `0xb2d24..0xb2e5c` | Validates and records a two-value time window |

The implemented inner payload is a subtype byte `01`, followed by **exactly 16 bytes**. The handler loads the first eight bytes and second eight bytes as little-endian 64-bit quantities. Call them `A` and `B` until the host epoch is recovered.

The code:

- Computes a duration from `(B - A) / 3600`, narrows that quotient to 16 bits, and rejects a zero narrowed duration.
- Rejects `B < A`.
- Compares the absolute distance between `A` and the local clock result against `0x4196a0`; values at or beyond this bound are rejected.
- Stores a 13-byte record containing three bytes of the peer key, `A` as 64 bits, and the narrowed duration as 16 bits.
- Uses a persistence interface whose write/read implementations name **`deocOff`**. The persisted collection is 132 bytes.

The ordering of validation and narrowing matters: this is not evidence that every arbitrary large duration is sensibly bounded. No production encoder should be written from the field widths alone.

### Consumer and bounded meaning

Function `0xb2848` reads the stored record and computes `A + duration * 3600`. It compares the local clock with the resulting bounds and takes the expiration path after a window ends. Function `0xb2b20` calls that consumer and clears its charge-policy output flag while the window is active. The consumer and policy-output relationship is preserved in the bounded proof; the final physical charging decision remains to be traced.

This supports the description **temporary DEOC-off window** as an interpretation grounded in the persistent key and policy behavior. It does not yet establish a user-facing promise such as “charge to 100% now,” “disable all optimized charging,” or “finish charging at this time.” Other charging state, OBC behavior, clock validity, and case behavior may still matter.

The clock helper `0xd8ba8` divides an internal time value by one million or returns an override value. Division by 3600 in the window code strongly suggests an hours-based policy over a seconds-like clock, but the epoch and synchronization contract were not recovered. Treat that unit interpretation as an inference, not an established host timestamp format.

### Next investigation

The next useful step is to find an Apple host writer or a matched capture of subtype 1, identify the clock epoch/setup, and trace the policy flag through the final charging decision. Until then, keep 0x59 as a research candidate. There is no ready-to-send charging command or app change in this package.

## Source identities and reproducibility

| Input | Size | SHA256 |
| --- | ---: | --- |
| AirPods Pro 3 9B47 earbud RKOF | 2,546,848 bytes | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| iOS 27.0.1 (24A446) ARM64e bluetoothd | 13,058,800 bytes | `5b90a9cb1f1b79cbc195476f0eeaecf2c9ffb47a7591465d8952693767cbf377` |

No supplied case firmware was needed to establish these two conclusions. This package makes no newly proven claim about a local case locator, case sound playback command, or independent case charge control.

Run the standard-library verifier with external copies of the exact source inputs:

```sh
python3 verify_case.py \
  --rkof /path/to/rkof.bin \
  --ios-bluetoothd /path/to/ios-27.0.1-24A446/bluetoothd \
  --repo /path/to/librepods \
  --out /path/to/verification-output
```

The included [verification.json](verification.json) reports **all 100 checks passed**: 31 bounded regions containing 2,350 bytes, six strings, fifteen literal/table words, ten app source files, and additional branch/instruction/source anchors. [bounded-proof.txt](bounded-proof.txt) contains the human-readable disassembly. [MANIFEST.json](MANIFEST.json) pins the publication payload files.

This verifier checks source identity and static evidence integrity. It does not execute the firmware, prove all possible runtime paths, or validate physical charging behavior. The original binaries and local preparation helper are excluded from publication.
