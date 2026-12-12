# 9B47 ordinary periodic correction through initialized PLL preparation

## Result and scope

The original periodic PI calculation, tracker limit path, signed PLL adapter,
initialized PLL arithmetic, DMA pair encoder and LRS submission can now execute
together in one finite offline replay. The earlier periodic package substituted
an opaque address/word at PLL preparation `0x1622e4`. This package executes that
entry and its concrete encoder instead. Its output reaches the original trigger
record and the inherited controlled trigger-register interfaces unchanged.

Five controls cover native request `1`, positive and negative corrections, and
both signs of a request selected by the step cap. They use explicit register
inputs that the original software decodes to reference divider 2, output divider
16, integer divider 10 and a negative fractional divider. Original initialization
then computes a nominal frequency of `12288000.0`. These are supplied software
inputs, not observed divider settings on an AirPods device.

No PLL register is programmed by these controls. Preparation sets the object's
changed byte and returns an address/word; the supplied PLL register remains
unchanged. The subsequent scheduler is exercised only against controlled device
interfaces. There is no fresh completion after the arm, DMA execution, measured
clock change, feedback convergence or audio-quality result.

This continues the existing
[PLL baseline and encoding evidence](../../protocol-followup-20261211/pll/FINDINGS.md)
and the
[ordinary periodic-update evidence](../../audio-service-periodic-20261212/periodic-update/FINDINGS.md).
It does not extend the earlier artificially ordered completion cases.

## Source and reproducibility

| Property | Value |
| --- | --- |
| Input member | AirPods Pro 3 / 9B47 extracted `rkof.bin` |
| Bytes | 2,546,848 |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Address convention | Extracted image file offsets; runtime addresses are labeled RAM |
| Bounded source | 312 regions; 11,042 bytes; 115 words; 65 instruction anchors; 583 direct branches |
| Replayed source coverage | 2,675 distinct original instruction addresses |
| Finite controls | 5 |
| Pinned replay dependencies | 5 |
| Emulator | Unicorn 2.1.4, ARM Thumb/VFP execution profile |

[`proof-spec.json`](proof-spec.json) declares source hashes, complete code/data
ranges, instruction anchors, direct branches, pointer/literal words, executed
addresses and the five baseline script identities.
[`verify_source.py`](verify_source.py) checks those against the supplied source
and baseline files. It also checks every executed address against a complete
decoded instruction boundary. [`bounded-proof.txt`](bounded-proof.txt) renders
the selected code and data separately; [`verification.json`](verification.json)
contains the source verification receipt.

[`replay_pll_preparation.py`](replay_pll_preparation.py) imports the pinned
periodic replay and overrides only the stated PLL boundary. Its five results,
including initialization and scanner observations, are in
[`replay-results.json`](replay-results.json). The full firmware is not included.
The selected Cortex-A15 emulator profile enables the relevant instruction set;
it is not a claim about the device CPU model.

```sh
python3 replay_pll_preparation.py \
  --rkof /path/to/9B47/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out replay-results.json
python3 verify_source.py \
  --rkof /path/to/9B47/rkof.bin \
  --evidence-root /path/to/docs/airpods-pro3-9b47/evidence \
  --out verification.json --proof bounded-proof.txt
```

The replay requires `unicorn==2.1.4`; the verifier requires Capstone with the
documented Thumb syntax used in the proof. The exercised environment used
Capstone module 5.0.7. Neither script contacts a device or network service.

## 1. Explicit register inputs feed original initialization

The fixture uses the bootstrapped PLL's RAM address, `0x2001126c`, and seeds its
source-established object header: installed vtable `0x242158`, reference scalar
`40000000`, an opaque lock object and an opaque register-interface object. The
tracker's backend pointer at `+0x21c` points at this same PLL. Full boot
construction and the real interface provider are not replayed.

After the inherited local restart and the old completion's ordinary drain,
original initializer `0x161c88` runs. Its divider getters run normally, including
the original register-read argument adapter `0x1cd786`. Only final read interface
`0x166196` returns the following declared words:

| PLL register offset | Supplied word | Original software interpretation |
| --- | --- | --- |
| `+0x14` | `0x00000840` | Reference divider 2; output-divider index 1 |
| `+0x1c` | `0x00140000` | Integer divider 10 from bits 17–21 |
| `+0x20` | `0xa1d49518` | Fraction `-0.1696000099182129`; upper bits retained as supplied |

The output-divider getter maps index 1 through source table
`[1, 16, 32, 64]` at `0x24214c`, giving output divider 16. The fractional getter
decodes the low 25 bits of its supplied word. The `0xa0000000` upper portion is
an explicit fixture value that makes merge preservation visible.

All scale, baseline, nominal-frequency and saved-divider stores then execute
as original instructions:

| PLL field | Original initialized value |
| --- | --- |
| `+0x20`, reference scalar `F` | `40000000` |
| `+0x24`, binary32 scale `S = float(R × Q) / float(F)` | `8.000000093488779e-07` |
| `+0x28`, binary32 nominal frequency | `12288000.0` |
| `+0x2c`, binary32 baseline `B = float(N) + fraction` | `9.830400466918945` |
| `+0x30`, saved reference divider | 2 |
| `+0x31`, saved output divider | 16 |
| `+0x32`, saved integer divider | 10 |
| `+0x34`, saved fractional divider | `-0.1696000099182129` |
| `+0x38`, changed byte before correction | 0 |

Two existing initializer diagnostic ranges are skipped:
`0x161d3e → 0x161d5c` and `0x161d8e → 0x161db8`. The surrounding divider reads,
float arithmetic and stores remain original. Lock entry `0x168300` and the
inherited unlock boundary receive controlled success. Each substitution appears
in the replay receipt.

## 2. The tracker passes the selected step in these nominal controls

The original periodic source and one-pass workloop scanner run as in the pinned
periodic package. The PI calculation reads the supplied sample and reference
records. A raw zero output becomes native request `1` before the tracker limit
path. Each case begins with prior step `0`, configured step cap `122`, total cap
`921`, and the ordinary initialized PLL readback above.

Readback entry `0x162430` is no longer replaced during the periodic scan. It
executes both concrete divider getters and computes `(N + fraction) / S` from
the supplied register. All five controls return `12288000.0`, so the current
deviation from the tracker's nominal constant is zero. In this specific state,
the signed argument reaching tracker adapter `0x13202e` equals the selected
step. Helper `0x1d2746` then executes `VCVT.F32.S32` before tail-calling
preparation `0x1622e4`. These small signed integers convert exactly.

This does not change the already documented general limit rule. When the
readback deviation `D` is nonzero, the total cap acts on `D + request`; when the
previous step is nonzero, the backend argument can include `D` in addition to
the new selected step. Those branches are covered by the separate
[tracker-limit evidence](../../protocol-followup-20261211/tracker/FINDINGS.md).
The five new controls do not assert that every production preparation argument
is equal to the latest PI output or latest step.

The source-side scheduled value remains `215000`: the supplied sample's second
value `200000` plus the independent configured lead `15 × 1000`. The clock
sample, target provider, source-count offset object and reference state retain
the explicit assumptions of the pinned periodic replay.

## 3. Original translation and encoding select the actual pair

Preparation calls shared translator `0x162178`. It uses the initialized scale
and baseline and reads the current integer divider:

```text
target_fraction = (B + float(backend_argument) × S) − float(current_integer_divider)
```

The source operation is binary32 `VMLA.F32` followed by subtraction. These
finite ordinary cases remain well inside the previously established translator
range. None exercises an endpoint, malformed value or invalid divider.

The installed preparation callback, vtable `+0x60 → 0x1664d8`, now executes its
actual fraction encoding and original register read. For the negative fractions
in this selected fixture, it adds one, scales by `2^24`, converts to unsigned
integer and sets bit 24. It replaces only the low 25 bits of the existing
register word and returns the fixed selected address `0x4246e020`, loaded from
literal `0x166560`. The upper bits survive the merge.

| Source-count residual | Raw PI output | Native request | Selected step / float backend argument | Prepared fraction | Prepared word |
| ---: | ---: | ---: | ---: | ---: | --- |
| 0 | 0 | 1 | 1 | `-0.16959857940673828` | `0xa1d49530` |
| 12288 | 48 | 48 | 48 | `-0.16956138610839844` | `0xa1d497a0` |
| -12288 | -48 | -48 | -48 | `-0.16963768005371094` | `0xa1d492a0` |
| 122880 | 486 | 486 | 122 | `-0.16950225830078125` | `0xa1d49b80` |
| -122880 | -486 | -486 | -122 | `-0.16969680786132812` | `0xa1d48ec0` |

The correction sign and fraction sign are distinct: all five target fractions
are negative because of the explicitly selected initialized divider. The table
does not imply a negative correction for the positive native requests.

The words depend on the initialized fields, current integer divider and supplied
register upper bits. They are concrete evidence vectors, not universal words
for those corrections on every device. The native request `1` remains a valid
ordinary arithmetic input; this replay does not relabel it as a reset or infer
a physical one-unit frequency change. Binary32 rounding and the divider word's
quantization remain visible in the exact fractions and words above.

## 4. The exact pair reaches the original scheduler

Preparation returns success after its subsequent integer-divider check and sets
PLL byte `+0x38` to one. The concrete encoder only reads the current register;
it does not program the returned value. The fixture explicitly rejects entry to
the PLL register-write method `0x1661e8`, and every supplied PLL word is checked
to remain unchanged after the periodic scan.

The original tracker preparation builder `0x141154` places this actual pair in
the trigger record. Original LRS submission `0x163040` copies and schedules it:

| Location / interface | Value reaching it |
| --- | --- |
| Trigger record `+0x24` | Actual prepared word from the table |
| Trigger record `+0x28` | Actual selected address `0x4246e020` |
| Controlled LRS register write at offset `+0x28` | Selected address `0x4246e020` |
| Controlled LRS register write at offset `+0x2c` | Actual prepared word from the table |

All five scanner calls return success, leave the tracker in `updt`, leave LRS
state 2 with the new request armed in the software model, and consume the
pending workloop source. No opaque PLL preparation or readback reply occurs
within those scans. Their completion is deliberately not delivered.

The changed flag is therefore evidence of successful local preparation in this
path, not evidence that a DMA write or clock change has already happened.

## Remaining boundaries

The new connection removes the opaque PLL preparation/readback reply from the
ordinary periodic scan. It retains explicit register values and a controlled
register-read interface. The full boot sequence, production lock/register
providers and live divider configuration remain outside the replay.

The inherited setup still uses its controlled ordinary zero/baseline adjustment
while stopping the previous request. The original PLL paths are enabled only
after local restart and old-completion drain; this package makes no broader
claim about that stop operation. Timing, LRS hardware interfaces, IRQ handling
and notification consumption also retain their stated controlled boundaries.
At `0x1cd786`, the original adapter executes for the supplied PLL interface,
while inherited LRS reads remain substituted at that entry; the receipt marks
it as a partially controlled address.

The next evidence boundary is what the independently supplied hardware and
completion interfaces do with the armed pair. No result here establishes the
physical interpretation of the supplied upper bits, actual PLL programming,
clock response, production timing, audio behavior or a host-visible recovery
command.
