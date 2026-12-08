# IED and diagnostic evidence

This directory supports [IED and diagnostics](../../ied-diagnostics.md). It
contains selected native messages from two Probe 0.1.8 recordings and bounded
proofs from the supplied Pro 3 / 9B47 images. It does not contain complete
recordings, personal device identifiers, firmware images, signing material,
application source, or APKs.

## Native captures

| ID | Input SHA-256 | Physical context and result |
|---|---|---|
| E018 | `a701ba8c337b001a295e57f1a32d9629779d56618bdbe79fdee73b7169a89dbb` | User reports active left in ear/right on table. Fourteen IED events, D9 IN_EAR, populated report 0x0d, GET83. Diagnostics finish before the log cap; final cleanup is not observable. |
| T018 | `2a4b8b1f1566686a54b99e5ca4fc64a8c8bccb469d8ae778b103dbc5d36f0503` | User reports active left/both on table. Native TABLETOP event and D9, empty optical reset extrema, GET83, and five status-0 raw-cleanup replies without final GET readback. |

The [capture index](capture-index.json) binds these labels to exact fixture
hashes, source event-file hashes, record counts and separately stated physical
context. [E018](captures/E018.json) and [T018](captures/T018.json) retain only
selected diagnostic payloads, provider bindings, packet hashes and relative
receive times. They are replay fixtures, not commands to execute against a
device. Original private inputs are not publicly linked or promised to be
downloadable.

Neither recording contains action markers or an EB state-hint request. The
physical setup is operator testimony; it does not come from LocationID or a
model-number convention. All clocks in the capture chronology use the phone's
monotonic relative time. Native clock words are retained with unknown units and
epoch.

## Proof map

| Directory | Evidence |
|---|---|
| [data-mapping](firmware/data-mapping/FINDINGS.md) | Explicit `fwsg` footer, initialized DATA boundaries, startup corroboration and object-pointer checks |
| [ied-sampling](firmware/ied-sampling/FINDINGS.md) | Ten initialized state-policy rows, Kadabra StopScan route, IED acceleration interval gate, DWR row selection and E9's separate collection path |
| [ied-hints](firmware/ied-hints/FINDINGS.md) | Exact EB 0/1 setter, unsupported getter, producer invocation and worker clear; unobserved type-12 subtype candidate |
| [ied-state](firmware/ied-state/FINDINGS.md) | Native 28-byte state-message layout and publication routes, declared 167-byte descriptor shape |
| [ied-route](firmware/ied-route/FINDINGS.md) | WX-to-native E9/EA path, complete D9 reply format, state enum and ownership limits |
| [ied-inputs](firmware/ied-inputs/FINDINGS.md) | Calibrated Kadabra A/B sources, signed Q16.16 acceleration, retained B moments |
| [analytics-layout](firmware/analytics-layout/FINDINGS.md) | Report 0x0d field order and additional report-2 analytics layouts |
| [driver](firmware/driver/FINDINGS.md) | Internal ring directions, feature 83 layout and transport limits |
| [empty-window](firmware/empty-window/empty-window-proof.json) | Native T018 reset extrema, constructor/reset seeds and accepted-input update paths |

Earlier proof conclusions remain as originally recorded and may state that a native report had
not yet been observed when that pass was written. E018/T018 and the current
protocol reference supply the subsequent native observations. Their old absence
claims are bounded to their earlier capture sets. The included E018/T018
statistics JSON files provide sanitized inputs to the older standalone
verifiers; they do not contain the full logs.

The new pass extends previous work by pinning TABLETOP's input policy, EB hint
semantics and the image-declared DATA mapping. Its native service-local writes
are static firmware paths, not new captured phone commands or a request to add
unvalidated control writes to an application.

## Verify without private inputs

From this directory, with Python 3.12 (verified here with 3.12.16):

```bash
python3 verify-evidence.py
```

This checks the top-level file manifest and both published native fixture sets.
It independently decodes the diagnostic feature submessages, sixteen state
payloads, both 18-float summaries, two D9 replies, two ring snapshots, and T018's
five cleanup requests/replies. It also checks the empty-interval and B-history
counterexamples. It cannot prove the integrity of omitted original log bytes.

## Verify against the original firmware

Provide local copies of the exact images identified below:

```bash
python3 verify-evidence.py \
  --rtpf /path/to/rtpf.bin \
  --rkof /path/to/rkof.bin \
  --out /tmp/librepods-9b47-verification
```

All nine firmware verifiers run with the Python standard library. The source
images remain read-only; generated receipts go under `--out`. Supplying only
RTPF runs its seven checks and explicitly skips the two requiring RKOF. The
individual verifiers also accept the arguments shown by `--help`; most support
optional `--disassemble` when Capstone is installed. Disassembly is not required
for the ordinary hash, instruction-anchor, pointer, branch and fixture checks.

| Image | Bytes | SHA-256 |
|---|---:|---|
| RTPF | 238,176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |
| RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |

These are identities of the supplied inputs, not independent verification of
Apple signatures or extraction provenance. Exact anchors support bounded manual
control/data-flow review; the scripts are not firmware emulators or whole-program
formal verification. No verifier connects to a device or uses the network.

## Publication boundaries

`MANIFEST.json` hashes every delivered file in this directory except itself.
Nested manifests describe the published proof copies. Disassembly trailing
whitespace is normalized for the repository; the
[normalization receipt](publication-normalization.json) retains the original
artifact hashes and dependent manifest/checksum updates. Instruction bytes,
addresses, native payloads and verifier code are unchanged by that formatting.
Public derived payloads and their packet hashes provide reproducible examples
while omitting addresses, serials and arbitrary raw packet logs. No new
radio/audio claim follows from these IED and internal-ring observations.
