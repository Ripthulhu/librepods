# 9B47 LRS service, periodic-update and Android contract evidence

This **12 December 2026** bundle supports the
[LRS service and periodic-update chapter](../../audio-service-and-periodic-update.md).
It adds **15 finite firmware fixtures** and a separate source-only audit of the
Android implementation at published baseline
`f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6`.

## Evidence packages

| Package | New bounded regions | Selected firmware bytes | Fixtures | Result |
| --- | ---: | ---: | ---: | --- |
| [LRS service disable](lp-service/FINDINGS.md) | 51 | 2,120 | 6 | Shared LRS binding, actual cancellation/disable bodies, selected interface errors, and connected no-return stop before generic reset |
| [Ordinary periodic update](periodic-update/FINDINGS.md) | 331 | 9,546 | 9 | Original PI residual/output/history, zero remapping, pre-limit notification, capped submission, timing hint and completed two-source scan |
| **Firmware total** | **382** | **11,666** | **15** | |

The [implementation contract audit](implementation-contract/FINDINGS.md) separately
checks **20 source/document files, 35 excerpts and 958 selected lines** at the
pinned Git commit. Its 51,848 selected source bytes are not firmware bytes. It
adds **zero firmware fixtures and zero app runtime tests**.

Firmware region counts sum the packages' declared regions. They are not unique
whole-image coverage and do not recount the inherited packages as new results.
The service package combines its new source regions with nine pinned baseline
files for hook coverage; that measure includes setup/intercepted entries and
must not be treated as an original-instruction retirement count. The periodic
package separately covers 2,310 reached original instruction addresses after
excluding its controlled entries.

Each firmware package contains seven publication files: `FINDINGS.md`,
`proof-spec.json`, `bounded-proof.txt`, `verify_source.py`, `verification.json`,
its named replay program and `replay-results.json`. The Android audit contains
five files: `FINDINGS.md`, `source-index.json`, `source-excerpts.txt`,
`verify_source.py` and `verification.json`. This README and the aggregate verifier
complete the manifest's **21-file payload**; `manifest.json` is excluded from its
own hashes. Thirteen unique earlier dependency files are pinned separately.

## Inputs

| Input | Identity |
| --- | --- |
| Firmware | AirPods Pro 3 / 9B47 `rkof.bin` |
| Firmware bytes | 2,546,848 |
| Firmware SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Android repository | `Ripthulhu/librepods` |
| Android/source baseline | `f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6` |

The private image is supplied locally and is not included. Its digest identifies
the analyzed file without independently authenticating an Apple release. The
Android verifier reads the pinned Git objects, so later working-tree changes do
not alter the source evidence.

## Findings and boundaries

### LRS service

Bootstrap binds `lrs0+0x28` and tracker `+0x218` to the same LRS RAM object
`0x20011008`. Original generic disable dispatches to installed method `0x1625f8`.
The connected cases now execute the initial cancellation as well as the later
resource-disable path. When an initial IRQ-disable failure is followed by a
successful later attempt, trigger state and software-enabled state clear while
the checked tracker retains its post-error `updt`/PI snapshot.

After successful disable the connected path reaches generic reset `0x1670f6`
and stops before its first instruction, with no reset return supplied. LP
completion has not been reached. The installed reset target is `0x164dc0`;
its semantics are not imported from the separate PLL reset routine.

Isolated controls cover a completed trigger, already-disabled status and two
interface errors. A failed trigger-clear write can follow a successful IRQ
disable, leaving a partial interface effect alongside unchanged trigger/enable
state. Hardware replies and synchronization remain controlled. These results do
not establish physical power or clock changes.

### Ordinary periodic calculation

Original scanner and periodic wrapper now execute residual/output calculation,
history append, internal notification, limiting and arm under supplied samples,
reference fields, target/lead values, compatible offset object and prior PI state.
Raw history output, notified correction and first submitted step are distinct:
the fixtures show raw/notification `486` versus first step `122`, and raw history
zero versus notified/submitted `1` under the selected nominal inputs.

The timing hint resets the calculation counter while retaining the integral.
The both-pending control consumes the old completion first, then completes the
new periodic calculation and returns from the scanner. This remains a
counterexample to inferring the earlier separately arranged ordering from pending
flags alone. It does not establish a production race or a physical feedback loop.

The listed diagnostic blocks, notification sink, sample provider, PLL replies
and inherited lower interfaces remain controlled. Their incidental effects are
outside the claim. The new arm receives no later fresh completion in this package.

### Current Android contract

The source audit keeps internal ST5/app/policy identifiers distinct from AACP
opcodes. It corrects older current-facing descriptions: logical service closure
is handled early, and optional bounded MTIC capture/archive/manual export already
exists. Historical audit receipts retain their original revision pins.

The current audio parser still labels shared fields as PLC/GAP after family
recognition without establishing collection-mode provenance. Later firmware
evidence gives alternate meanings for those positions in modes 4/5. This is
recorded as an implementation follow-up; no runtime code is changed, and no live
target audio asset is claimed.

## Reproduction

Use Python 3, Capstone and Unicorn for the firmware programs. The reviewed
environment used Python 3.12 and Unicorn 2.1.4. The Git-source verifier uses
Python's standard library and local Git objects. Do not use Python `-O` or `-OO`;
replay assertions are required.

From this bundle's directory:

```bash
# Payload/dependency integrity and recorded receipt counts only.
python3 verify_bundle.py

# Also reproduce the Android source-audit receipt from pinned Git objects.
python3 verify_bundle.py --repo /path/to/librepods

# Reproduce all five receipts: two source verifiers, two replays and Git audit.
python3 verify_bundle.py --rkof /path/to/private/rkof.bin --replay \
  --repo /path/to/librepods
```

The aggregate verifier writes reproduction output to a temporary directory and
compares it with the committed receipts. Only Unicorn-version metadata is omitted
from canonical JSON comparisons. The private-image source verifiers can also run
without the replay option. Both bounded proof renderings were independently
regenerated byte-for-byte; each package documents individual reproduction flags.

No device is contacted. The bundle does not supply a tested playback fix, a
complete host START/teardown trace, a new wire command or live timing measurements.
