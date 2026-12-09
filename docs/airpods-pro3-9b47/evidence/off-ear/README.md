# Off-ear controls: evidence and reproduction

The [protocol reference](../../off-ear-controls.md) separates continued
tabletop telemetry, Neo classification policy, IED source policy and motion
output. The Android playback prerequisite fix is independent of these firmware
findings. No keep-awake/off-ear override is implemented or hardware-validated.

| Evidence | Reproducible scope |
| --- | --- |
| [Capture](capture/FINDINGS.md) | Exact T018 ZIP/events hashes, literal native Neo cadence, advancing clock/counter, IED receipts and companion reports; no removal marker |
| [IED](ied/FINDINGS.md) | 22 instruction-byte anchors, four dispatch routes and initialized source rows; six unchanged-instruction replay cases for the native D9 setter/getter and adapter requests |
| [Neo](neo/FINDINGS.md) | 33 instruction anchors, ten feature routes, state/mode mappings and timer defaults; 18 replay cases for C0, DE/D0, activation/output gates and timer application |
| [Motion](motion/FINDINGS.md) | 21 instruction-byte anchors, 11 set-report targets and vtable facts separating source demand from output eligibility; static proof only |

The original captures and full firmware are not included. The allowlist contains
only these findings, offline scripts, bounded JSON receipts and selected
disassembly. `MANIFEST.json` records every published file's size and SHA-256.

## Pinned firmware

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| `rtpf.bin` | 238176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |
| `rkof.bin` | 2546848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| `aopf.bin` | 753440 | `8163cfe8a09c76c8ff1dbc5792f4a364ed342c0ad4ec22fa24dff3931c73760f` |

These are the supplied AirPods Pro 3 / 9B47 extracted images. The hashes pin the
inputs; they are not independent Apple signature verification. Addresses in
the proofs are image-relative code/file offsets, except explicitly identified
runtime RAM fields. Initialized RTPF DATA maps file `0x38000` to RAM
`0x20a00000`.

## Reproduction

Run from this directory with the matching private inputs. The capture checker
and basic IED verifier use only Python's standard library. The bounded
disassembly was regenerated with **Capstone 5.0.7**; the instruction replays
use **Unicorn 2.1.4**. Install these dependencies in your own analysis
environment. Every script performs offline reads and writes local evidence;
none contains Bluetooth or network device control.

```bash
python3 capture/analyze_capture.py --capture /path/to/T018.zip --out /tmp/offear-cadence.json

python3 ied/verify_ied_state_setter.py --rtpf /path/to/rtpf.bin --disassemble --out /tmp/offear-ied
python3 ied/replay_ied_state_setter.py --rtpf /path/to/rtpf.bin --out /tmp/offear-ied/replay.json

python3 neo/verify_neo_operation.py --rtpf /path/to/rtpf.bin --out /tmp/offear-neo
python3 neo/replay_neo_policy.py --rtpf /path/to/rtpf.bin --out /tmp/offear-neo/replay.json

python3 motion/verify_motion_demand.py --rkof /path/to/rkof.bin --aopf /path/to/aopf.bin --out /tmp/offear-motion
```

The publication check independently reran the Neo verifier and all 18 Neo
replay cases, and the motion verifier; their generated receipts/proofs match
the retained originals byte-for-byte. The IED verifier/six replay cases and
T018 hash/cadence audit were also rerun before integration. Motion verification
is static, not an instruction replay.

## Interpretation limits

The replays execute unchanged selected firmware instructions in synthetic
runtime objects. Clock, logging, native writes, timers and other external
services are explicitly hooked. The Neo output replay supplies already-computed
edge/classifier values; it does not compute a real gesture from sensor inputs.
The IED replay does not run later classification that can overwrite injected
state. Neither replay establishes radio delivery, physical scan behavior or
automatic cleanup after a lifecycle change.

C0 clear does not immediately restore Neo's current natural state. D9 state
injection does not add a persistent override latch. A retained request or a
successful feature reply is distinct from fresh telemetry, ordinary AACP
gesture delivery and restoration. These distinctions are part of the proof
scope, not additional features supplied by the offline scripts.
