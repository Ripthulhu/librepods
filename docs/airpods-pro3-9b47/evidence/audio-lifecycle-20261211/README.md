# 9B47 audio lifecycle evidence — 11 December 2026

This bundle supports [Audio lifecycle](../../audio-lifecycle.md). It continues
the earlier [clock/PLL follow-up](../protocol-followup-20261211/README.md) with
installed stream callers, tracker state transitions, scheduling/cancellation
failure boundaries, and DSP client-state aggregation.

## Inputs and evidence boundary

| Private input | Bytes | SHA-256 |
| --- | ---: | --- |
| Earbud `rkof.bin` | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| DSP `sbd1.bin` | 1,582,080 | `c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf` |

A hash pin identifies the input; it is not Apple signature validation. The
full firmware, private captures, identifiers and signing material are not
included. Each proof retains selected disassembly/table data and explicit
object or section mappings. Code and data are rendered separately.

The original-instruction replays use controlled objects and external replies.
They do not run the whole firmware, hardware, concurrent queues, radio or media
host. Separate fixtures close adjacent boundaries; they are not one end-to-end
playback simulation. No device requests were sent and no audible recovery was
tested. Internal component properties and messages are not new wire commands.

## Packages

| Package | Source validation | Original-instruction fixtures | Main result |
| --- | --- | --- | --- |
| [Tracker](tracker/FINDINGS.md) | 72 code/data regions, 51 words, 4 property routes, 10 states and 59 accepted edges | 59 accepted lookup edges + 10 rejected commands; 12 lifecycle sequences; 4 interface/property sequences | State-dependent initialization, PI retention, ordinary baseline requests, cancellation and outer-disable failure boundaries |
| [PLL scheduler](pll/FINDINGS.md) | 20 code regions, 20 anchors, 17 words, 16 branches | 21 scheduler/callback/cancellation cases | Prepared, programmed, accepted and completed correction are separate stages |
| [Stream callers](stream/FINDINGS.md) | 46 code + 76 data/table regions, 53 branches, 41 selected states | 11 action/message-routing cases | Installed selected A2DP sync and clock-manager routes distinguish disable from internal pause |
| [DSP graph](graph/FINDINGS.md) | 30 code/data regions, 20 branches, 2 installed pointers, rank table and property binding | 12 node-request cases + 12 state/direction cases | Guarded maximum-request aggregation, asymmetric downward steps, local callback-error effects |

In total, the source specifications contain **244 bounded regions**. Some
regions overlap within or across packages; this is a count of checked ranges,
not disjoint firmware coverage. The results contain **141 passing fixtures**;
59 of them are individual accepted tracker-table edges, and each DSP
state/direction fixture checks two helper calls. This count is not a claim of
141 device tests or exhaustive asynchronous coverage.

## Verify without private firmware

```sh
python3 verify_bundle.py
```

This checks [manifest.json](manifest.json), all published file identities,
reported result counts, and the declared firmware identities. It cannot verify
that source bytes correspond to the private input without that input.

## Verify source and rerun controlled execution

With Python 3, Capstone 5 and Unicorn 2.x importable:

```sh
python3 verify_bundle.py \
  --rkof /path/to/private/rkof.bin \
  --sbd1 /path/to/private/sbd1.bin \
  --replay
```

The source checks require Capstone for the tracker verifier; the other three
source verifiers use only the standard library. The recorded replays used
Unicorn 2.1.4. The bundle runner writes new intermediate results to a temporary
directory and checks them against the committed receipts without overwriting
published evidence. Individual commands and controlled boundaries are listed
in each package's findings.

## Review corrections retained in this pass

Independent source/replay review corrected several tempting interpretations:

- Tracker `+0xd0` tests the scheduler state; it is not a PLL reset delegate.
- The scheduler copies a 64-byte descriptor, including its opaque trailing word.
- LRS state `2` means software still marks the trigger active; it does not prove
  the physical hardware remains armed after a failed cleanup.
- The outer-disable fixture omits an installed completion callback and controls
  a hardware-register helper. Its direct local continuation is not the complete
  production completion cycle.
- The graph equality shortcut runs after the pending-target guard; equality
  alone is insufficient during an incompatible pending transition.
- Upward notification failure restores target to the old **current** state,
  which can differ from the previously pending target.
- The graph current property is concretely bound to node `+0x40` during
  initialization; this is not merely a synthetic fixture assumption.

The unresolved production reporter, disable completion cycle, host ingress,
late queued events, and real DSP client requests are identified in the
[chapter's next investigation](../../audio-lifecycle.md#7-what-this-changes-for-implementation-and-the-next-investigation).
