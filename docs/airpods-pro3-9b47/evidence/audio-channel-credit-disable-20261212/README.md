# Channel6, completion credits and PLL disable evidence

This **12 December 2026** bundle supports the [protocol continuation](../../audio-channel-credit-and-pll-disable.md).
It advances the previous outgoing-notification and audio-port boundaries with
**10 finite ordinary audio fixtures**. It contains no firmware image, device
capture, build artifact or live hardware result.

## Input and packages

All three packages use the same AirPods Pro 3 / 9B47 `rkof.bin`:

- Bytes: **2,546,848**.
- SHA-256: `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
- Code addresses are image offsets; RAM addresses are explicitly identified.

| Package | Fixtures | Regions / selected bytes | Established continuation |
| --- | ---: | --- | --- |
| [Notification transport](notification-transport/FINDINGS.md) | 3 | 147 / 3,084 | Source client0x6d/channel6, installed header adapter, copied message construction and original linked-queue push; positive stop before flush scheduling |
| [Notification credit](notification-credit/FINDINGS.md) | 3 | 89 / 1,744 | Original registration and lower completion callback lookup; zero and nonzero statuses both restore boolean credit1; already-set callback control |
| [Audio-port service](audp-service/FINDINGS.md) | 4 | 24 / 494 | `audp+0x28` binds the actual PLL; ordinary disable clears software enabled state and advances the connected graph to `pmgr` |
| Total | **10** | **260 / 5,322** | Selected original instructions with explicit interfaces and stop boundaries |

Regions and bytes are sums of the three specifications and can overlap across
packages. The audio-port replay also executes ranges declared by pinned prior
specifications: its 3,999 observed instruction addresses comprise 79 locally
covered addresses and 3,920 inherited addresses. The transport and credit
packages cover 839 and 412 observed original addresses respectively. These are
source hook addresses, not retired-instruction counts or whole-firmware coverage.

## What remains explicit

The transport package executes the original producer and upper consumer into the
installed service. It replaces the prior boundary-only handle0x0123 with the
source-derived channel6. Local header `37 1d 03` becomes descriptor `03 13 22`,
and the copied logical body is `06 05` plus the original sixteen-byte payload.
Neither sequence is asserted to be a final wire packet. The positive fixture
stops before `0x36b7c`; critical-section release and outer drain return remain
unexecuted. Provider-state4 and absent-channel-queue controls return original
lower errors, normalized to adapter result1.

The credit package starts its completion cases from compatible carrier events
after executing real client/channel registration and selected connection-field
storage. It does not join the unreplayed transmission lifecycle to an invented
completion. Registry/guard synchronization, allocation, time, buffer cleanup
and record release are controlled. Its already-set-credit control invokes the
installed callback directly, without reusing a freed carrier record. Restored
credit is not a host-delivery acknowledgment or immediate retransmission.

The audio-port package binds the real PLL and executes its two-instruction
ordinary service slot and generic enabled-byte clearing. Saved arithmetic and
prepared/changed state remain intact. Both connected cancellation histories
reach `pmgr` operation0x6a at `0x12d304`, where execution stops without a return.
LP remains5, BT remains16 and LP completion0x105 is not queued. The selected
ordinary disable is separate from PLL reset and physical power or clock state.

## Reproducible checks

[manifest.json](manifest.json) pins **23 payload files**: this README, the
aggregate verifier and seven files per package. It also pins **17 unique prior
evidence files**. The original source image is required to reproduce execution;
the checked-in receipts and hashes can be checked without it.

```bash
python verify_bundle.py
python verify_bundle.py --rkof /path/to/rkof.bin
python verify_bundle.py --rkof /path/to/rkof.bin --replay
```

The last command checks the image identity and reproduces all three source
receipts and all three replay receipts into temporary files. It compares them
with the committed results instead of replacing those results. Capstone and
Unicorn must be importable; the recorded environment uses Unicorn2.1.4 and
Capstone module5.0.7. Do not run with Python optimization because an inherited
replay uses assertions. Individual commands and exact controls are recorded in
each package's FINDINGS file.

| Package | Bounded-proof SHA-256 |
| --- | --- |
| Notification transport | `e8d4abcd6f11dc9577524e334ac5420489c5774e1a6da1dc1be97dd7c8305423` |
| Notification credit | `d22a8afa00fb9dbfe052a7171b64c00a2927ca1b2229bca564c61e521f394a74` |
| Audio-port service | `c5454ce8329500df45627e1faa784066214005d7a496b5becdcd58e33944fd2a` |

The preparation helpers, local dependency directories and private image paths
are excluded. No AACP opcode, live host feedback feature, physical PLL effect
or audio-stability fix is inferred from this bundle alone.
