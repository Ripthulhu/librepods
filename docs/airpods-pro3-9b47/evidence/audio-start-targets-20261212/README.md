# 9B47 audio target, START policy and restart evidence

This **12 December 2026** bundle supports the
[target and restart follow-up](../../audio-start-and-targets.md). It extends the
earlier ingress, recovery and lifecycle packages without replacing their pinned
receipts or turning separate fixtures into a single live-device trace.

## Contents

| Package | Source regions | Selected bytes | Instruction fixtures | Main result |
| --- | ---: | ---: | ---: | --- |
| [ReceiveBuffer active target](receive-target/FINDINGS.md) | 164 | 3,174 | 20 | Common-tail host propagation into the LRS target store; minimum-only second check and cache/active-stream gates |
| [START policy](start-policy/FINDINGS.md) | 235 | 8,069 | 18 | Installed policy request, selected manager rejection, and separate grant/reject continuation through codec configuration to audio-create work |
| [Tracker restart](tracker-restart/FINDINGS.md) | 247 | 6,028 | 5 | Local reconfiguration/start resets selected PI fields and re-enables retained pending completion; the tested scan rejects its running-state continuation |
| [Bluetooth completion](bt-completion/FINDINGS.md) | 75 | 3,448 | 6 | Last-BT backend completion, second-provider release, final-LP graph-idle boundary and selected ST5 consumers |
| **Total** | **721** | **20,719** | **49** | Sums include overlapping selections and small helper ranges |

Each package contains findings, bounded disassembly/data, a machine-readable
source specification, a verifier, an original-instruction replay and receipts.
Fixture counts describe controlled cases, not independent discoveries or
coverage of every production state.

## Exact private input

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| `rkof.bin` | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |

Code/table addresses are file offsets; runtime addresses are identified as RAM.
The digest pins the input without independently verifying an Apple signature.
The complete firmware and private captures are excluded.

## Reproduction

Check the committed file set, receipt structure and earlier dependencies:

```sh
python3 verify_bundle.py
```

Check all new source assertions against the private image:

```sh
python3 verify_bundle.py --rkof /path/to/rkof.bin
```

Also rerun all 49 instruction fixtures and compare their receipts:

```sh
python3 verify_bundle.py --rkof /path/to/rkof.bin --replay
```

The bundle verifier and ReceiveBuffer/START source verifiers use Python's
standard library. Tracker/BT source verification additionally uses Capstone;
execution uses Unicorn. The recorded environment is Python 3.12, Capstone
distribution 5.0.9 (module 5.0.7), and Unicorn 2.1.4. No network or device access
is needed. Reproduction writes temporary output and compares committed receipts.

Tracker restart imports ingress `replay_workloop.py` and lifecycle
`replay_scheduler.py`. Bluetooth completion imports ingress
`replay_clock_subscribers.py` and lifecycle `replay_lifecycle.py` /
`replay_routing.py`. Exact hashes are checked before use and in the manifest.
All dependencies resolve within the repository evidence tree.

## Material execution boundaries

ReceiveBuffer begins with a normalized host control. Peer flag/application
lookup, cache update, active-stream selection and the selected target action/store
execute. Persistence, locks, allocation, queues and graph lookup are controlled.
Selected work is explicitly delivered; configuration message `0x108`, callback
`0x112268`, E2 and later property bookkeeping are not executed. The earlier packet
parser and later PI calculation remain separate proofs.

START's wire-to-request and grant/reject-to-create segments are separate. One
supplied manager state rejects the queued request through the real state engine.
The static child-construction/grant route does not establish a general arbitration
decision. Audio-create work and response transport remain boundaries.

Tracker restart begins with a previously configured tracker, supplied PI state
and a synthetic workloop whose original constructors/attachment run. Original
configuration, initialization, enable and scan execute. It excludes a new update
before the retained callback, the second source's callback, real thread
contention and non-null global reporter effects.

Bluetooth completion uses selected waiting states and explicitly delivered
messages/backend completion. With another LP client present it follows selected
subscribers through ST5 under successful and failed lower cancellation. The
last-LP case stops before generic `lrsM` graph-idle effects. Selected ST5 handling
reaches lower A2DP/HFP APIs with controlled returns before recording application
notifications; it does not prove those APIs have no reset effects.

A queued request, cached target, stored active target, upper completion or local
PI reset is therefore not presented as observed audible recovery.
