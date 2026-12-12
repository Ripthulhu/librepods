# UTP carrier, local completion and pmgr-stage evidence

This **12 December 2026** bundle supports the [protocol continuation](../../audio-utp-carrier-and-completion.md).
It advances the normal channel6 drain, identifies the UTP service envelope,
executes two local completion-event routes and advances the resource graph
through `pmgr`. It contains **10 finite ordinary audio fixtures**, with no
firmware image, device capture, build artifact or live hardware result.

## Input and packages

All four packages use AirPods Pro 3 / 9B47 `rkof.bin`:

- Bytes: **2,546,848**.
- SHA-256: `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
- Code addresses are image offsets; RAM addresses are explicitly identified.

| Package | Fixtures | Regions / selected bytes | Established continuation |
| --- | ---: | --- | --- |
| [Notification drain](notification-drain/FINDINGS.md) | 3 | 181 / 4,188 | Original scheduled drains build the mode3/channel6/selector5 frame; timer-reuse and empty-queue controls; stop before carrier submission |
| [Notification carrier](notification-carrier/FINDINGS.md) | 2 | 120 / 3,528 | Original application registration, type4/service16 header, vector, queue and ACL lookup; stop before lower L2CAP send, plus inactive-module control |
| [Completion sources](notification-completion-source/FINDINGS.md) | 2 | 120 / 3,412 | Compatible local-availability/error events execute original producers and callbacks through credit rearm; stop inside channel completion |
| [pmgr service](pmgr-service/FINDINGS.md) | 3 | 42 / 746 | Ordinary operation0x6a commits the resource and component `pwrd` stage, then reaches the next LRS configuration-removal boundary; isolated repeat control |
| Total | **10** | **463 / 11,874** | Selected original instructions with explicit interfaces and stop boundaries |

Region/byte totals sum the specifications and may overlap across packages.
The drain, carrier and completion packages cover 1,288, 739 and 584 observed
original instruction addresses. The pmgr replay covers 4,167 source hook
addresses: 155 local and 4,012 inherited, with zero uncovered. These include
observed intercepted entries and are not retired-instruction counts or whole-
firmware coverage. Prior suites are dependencies, not extra new cases.

## Transport and completion boundaries

The normal drain explicitly delivers the two callbacks registered by original
scheduling code. Original copying builds the twenty-byte frame
`03000605d8470300000000003000000000000000` and consumes the source vector.
Queue-node releases and synchronization are checked. Descriptor `13 22` stays
metadata. The positive fixtures stop before `0x4d2f0`, without a carrier
result or completion.

The carrier fixture supplies a compatible frame and established-link state,
executes original registration and lookups, and creates the lower input
`0400100003000605d8470300000000003000000000000000`. The first four bytes mean
outer type4/logical service16, named UTP in the source. Cold registration
source selects PSM `0x1001`. The frame segment references the existing buffer;
it is not copied again. The fixture stops before `0x668c0`, so final L2CAP/HCI
headers, transmission and receipt remain unexecuted. Its synthetic peer does
not identify a phone or another bud.

The completion package starts from explicit source-shaped scheduled events
and compatible outstanding records. Original `0x66854` clears pending fields
and constructs status0; original local-error wrapper `0x4c0ce` forwards the
selected status `0x19a`. Both traverse installed service/carrier/channel
callbacks and restore selector5 credit1. Static producer ranges tie these
events to local capacity/error conditions; the finite fixtures do not execute
a continuous submission-to-radio lifecycle. They stop before `0x36b7c` inside
the channel callback, leaving outer fragment/record cleanup and callback
returns unexecuted. Even zero-status credit is not a peer-delivery metric.

The aggregate verifier compares the drain's actual boundary frame, descriptor
and handle with the carrier's explicit input. It also checks the outer vector
and both completion cases' compatible service/frame fields. This is a
cross-package contract check, not a claim that the separate fixtures ran as
one uninterrupted transmission.

## Resource boundary

The pmgr package executes native operation0x6a and the actual generic resource
commit without adding a controlled return or a new diagnostic skip. Its four
source-installed lower references are preserved, but operation0x6a bypasses
their enable/disable loops. Both connected cases commit component `pwrd`,
begin `pw1 `, and stop before LRS configuration wrapper `0x1629a8` with request0.
The `LRS+0x94` backend is identified only as the next static dependency.

The tracker preserves its initial cancellation outcome, PLL saved arithmetic
and changed state persist, and LP5/BT16 remain with no queued LP0x105. Neither
physical power-off nor complete provider closure is established.

## Reproducible checks

[manifest.json](manifest.json) pins **30 payload files**: this README, the
aggregate verifier and seven files per package. It also pins **23 unique prior
evidence files**. The source image is required to reproduce execution; the
checked-in file hashes, receipts and cross-package contracts can be checked
without it.

```bash
python verify_bundle.py
python verify_bundle.py --rkof /path/to/rkof.bin
python verify_bundle.py --rkof /path/to/rkof.bin --replay
```

The last command checks the source identity and reproduces all four source
receipts and all four replay receipts into temporary output, comparing them
with the committed results. Capstone and Unicorn must be importable; the
recorded environment uses Unicorn2.1.4 and Capstone module5.0.7. Do not run
Python with `-O` or `-OO`, because inherited replays use assertions. Individual
commands, controls and dependency pins are recorded in each package.

| Package | Bounded-proof SHA-256 |
| --- | --- |
| Notification drain | `cc363718c719084dec013908d11342ceece5f3f2deb4fee3ef5d0a5c5a5eaeb4` |
| Notification carrier | `2d0cf87bf2ecaf01ff13cc42e92dad2d779f251dc7698559d190ee1bda0232a9` |
| Completion sources | `2ccf5d03da870578f294106ffcf37734e0b7999542fcc9d74236dddd1d99317c` |
| pmgr service | `50aec70d7d269c35b56ae5af33157221e8ee54af9a1afaa5f3b681c1c3277daa` |

Preparation helpers, private image paths and dependency directories are
excluded. The bundle establishes version-specific ordinary software behavior;
it supplies no new host opcode, tested subscription or audio-stability result.
