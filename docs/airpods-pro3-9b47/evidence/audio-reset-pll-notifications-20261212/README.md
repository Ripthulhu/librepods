# 9B47 LRS reset, PLL preparation and notification-queue evidence

This **12 December 2026** package continues the
[LRS service / periodic update evidence](../audio-service-periodic-20261212/README.md).
The [reference chapter](../../audio-reset-pll-notifications.md) explains the
results and their protocol implications. All three tracks are finite offline
firmware interoperability analysis using explicit interface inputs.

## Contents and exact scope

| Package | Fixtures | Declared regions / bytes | Result |
| --- | ---: | ---: | --- |
| [LRS reset](lrs-reset/FINDINGS.md) | 12 | 38 / 2,392 | Original configured/disabled reset and selected error prefixes; `lrs0` reaches `pwrd`; connected graph stops before `audp` disable. |
| [PLL preparation](pll-preparation/FINDINGS.md) | 5 | 312 / 11,042 | Ordinary periodic correction through actual initialization, readback arithmetic and encoder into the original scheduler's controlled register interface. |
| [Notification queue](notification-queue/FINDINGS.md) | 5 | 95 / 1,896 | Copied 16-byte selector5 payload, ready/flag/credit gates and outgoing boundary `0xddb18`; no transport return is supplied. |
| Total | **22** | **445 / 15,330** | Package sums; selected source ranges may overlap across packages. |

Each package has seven files: findings, source specification, bounded proof,
source verifier/receipt, and replay/receipt. The manifest hashes all **23 payload
files** including this README and aggregate verifier. It also pins **17 unique
earlier evidence files**. Prior suites remain dependencies rather than new
fixtures; the original proofs and receipts are unchanged.

All three tracks received independent code/source review and independent receipt
reproduction. Source instructions, controlled interface entries and source-only
findings remain distinguished in each track. In particular, LRS reset's coverage
counts source hook addresses including interceptions; its 4,016-address coverage
is not a count of retired instructions. PLL and notification packages separately
report 2,675 and 506 executed original instruction addresses.

## Pinned input

| Property | Value |
| --- | --- |
| Member | AirPods Pro 3 / 9B47 `rkof.bin` |
| Bytes | 2,546,848 |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Address convention | Extracted image file offsets unless explicitly labeled RAM or fixture handle |
| Replay environment | Python 3.12; Unicorn 2.1.4; Cortex-A15 instruction-set profile |
| Proof environment | Capstone module 5.0.7 (distribution 5.0.9) |

The execution profile does not identify the physical device CPU. The full image,
private paths, device captures and preparation probes are not included. Source
hash consistency does not independently establish release-signature provenance.

## Reproduction

A complete repository checkout contains the required earlier evidence files.
For manifest, dependency and recorded-proof checks without the firmware:

```sh
python3 verify_bundle.py
```

To regenerate the three source-verifier receipts and all 22 selected replay
fixtures using your local pinned image:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 verify_bundle.py \
  --rkof /path/to/9B47/rkof.bin --replay
```

The verifier runs each program into a temporary directory, compares its result
with the committed receipt and leaves the committed artifacts unchanged. It
normalizes only the recorded Unicorn-version metadata. It does not connect to
hardware or a network. Source checks require Capstone and replays require Unicorn;
use the recorded versions for exact reproduction. Individual commands and
explicit inputs appear in each package's findings.

| Bounded proof | SHA-256 |
| --- | --- |
| LRS reset | `5a7e535c24af8542f13d10c52c0df9320cf83be0cdc11fe191b4de578a85462f` |
| PLL preparation | `49673dd9a6a37f059e247e88e95da690bbe64dfeb79b4f782f424bb60710d058` |
| Notification queue | `359afd8cb6b17e533d0173e213badf0407422c28d2b8069ab249f59b2ca97044` |

## Boundaries that remain open

- LRS reset completes one resource step. The audio service behind `audp+0x28`
  remains an explicit fixture handle, and its disable body is not executed.
  The connected fixtures do not complete the entire graph or queue LP `0x105`.
- PLL registers are supplied read inputs. The actual encoder returns a pair and
  sets its preparation flag, while the source register remains unchanged. No
  DMA execution, fresh completion, physical clock correction or audio result is
  established. Preparation words are fixture-specific evidence vectors.
- The notification's manager binding, flags and handle are supplied state. Event
  signaling and guard acquisition remain controlled; the queue consumer is
  explicitly invoked. The positive case stops before `0xddb18` executes.
  Header `37 1d 03` and selector5 describe local call arguments, not a confirmed
  AACP opcode, final wire message or host-enable command.
- Normal credit replenishment and lower transport remain source questions.
  Static failure-side credit restoration does not establish immediate resend of
  the dequeued notification. No new MTIC capture or Android runtime behavior is
  claimed by this documentation update.
