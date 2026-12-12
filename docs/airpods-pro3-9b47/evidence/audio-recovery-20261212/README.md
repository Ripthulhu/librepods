# 9B47 audio recovery evidence — 12 December 2026

This bundle supports [Audio recovery](../../audio-recovery.md) and continues
the [11 December lifecycle package](../audio-lifecycle-20261211/README.md).
It closes installed diagnostic/completion callbacks, checks ordered delayed
events, and traces the selected internal receiver-target update route.

## Input and scope

All three packages use the same private AirPods Pro 3 / 9B47 `rkof.bin`:

| Bytes | SHA-256 |
| ---: | --- |
| 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |

The pin identifies the input; it is not Apple signature validation. The
complete image and original captures are excluded. The packages contain
bounded derived excerpts, synthetic objects, offline scripts and receipts.
No device requests were sent and no runtime application code was changed.

| Package | Source validation | Original-instruction fixtures | Main result |
| --- | --- | ---: | --- |
| [Installed callbacks](callbacks/FINDINGS.md) | 37 code and 16 data regions; 21 words; five clock states and four actions | 4 | Installed error recorder logs the failure; completion propagates status zero through the clock notification boundary despite the selected cancellation error |
| [Delayed events](late-events/FINDINGS.md) | 27 bounded regions; 22 words; 24 instruction anchors and 13 branches | 10 | Successful cancel-stop/pause meets a state guard; failed cancellation has a different later completion under explicit readback and ordering conditions |
| [Target update](target-update/FINDINGS.md) | 41 code and 18 data regions, installed bindings and complete target-event ancestry | 171 | Selected internal target events use actions without state replacement and reach the stored target; the isolated calculator target branch retains other inspected fields |

There are **139 checked bounded ranges**; ranges can overlap, so this is not
disjoint firmware coverage. The **185 passing fixtures** include **157 target
state-engine cases**, each beginning in one synthetic stored state. The count
is not 185 hardware tests or an exhaustive asynchronous execution.

The three packages are complementary, not one end-to-end simulation. The
callback package uses installed diagnostic/completion callbacks with a
controlled scheduler result. The delayed-event package executes scheduler
paths but leaves optional tracker/report callbacks null. The target package
controls its optional state-engine callback, asynchronous queue and selected
lower-layer boundaries. Each findings file names the exact stops and mocks.

## Check the public files

From this directory, with Python 3:

```sh
python3 verify_bundle.py
```

This checks [manifest.json](manifest.json), exact file coverage, recorded
success/counts, target source/replay state-set agreement, and the identities
of the preceding lifecycle replay dependencies. It cannot verify private
firmware source bytes without the input image.

## Verify source and reproduce the execution receipts

With Capstone 5 and Unicorn 2.x importable:

```sh
python3 verify_bundle.py --rkof /path/to/private/rkof.bin --replay
```

The recorded replays used Unicorn 2.1.4. The runner verifies the input and
runs all three source verifiers and all three replayers. It writes results
to a temporary directory, compares them with the committed receipts and
removes the temporary outputs. It does not overwrite the published files or
modify the input firmware. Individual package commands are documented in
their findings.

The source verifiers for callbacks and target update use the standard
library. The delayed-event source verifier uses Capstone. Replays use
Unicorn. The callback and delayed-event scripts import hash-pinned scripts
from the sibling `audio-lifecycle-20261211` directory; retain that directory
when copying this evidence elsewhere.

## Review boundaries retained

- Clock completion reports completion of the selected callback accounting;
  it does not carry the original cancellation error. Subscriber processing
  beyond notification API `0xfe334` is not executed.
- Successful-cancellation delayed callbacks are rejected before reading the
  PLL, but the outer callback advances the scheduled time first.
- The accepted zero-request delayed cases use nominal PLL readback and
  configured caps. Other readback values can alter the cap calculation.
- A later interrupt is explicitly presented after injected hardware errors;
  a successful IRQ disable can prevent a real new interrupt. Real queue
  preservation, coalescing and concurrent reachability remain unresolved.
- Target-event state sweeps use a null optional engine callback. The lower
  target path stops after the field store, before generic property observers.
- Calculator retention is checked at the target-change branch, before the
  remainder of a normal controller calculation.
- Host ReceiveBuffer/Game Mode and AVDTP ingress are not connected to the
  internal target API by this pass. No new host reset opcode, measured audio
  performance or device-tested recovery procedure is claimed.
