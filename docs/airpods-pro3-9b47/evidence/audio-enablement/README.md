# Audio telemetry enablement evidence

This package supports the [audio telemetry enablement reference](../../audio-enablement.md),
dated **9 December 2026**. It follows the existing
[MTIC/UARP transport evidence](../audio-transport/README.md) with the producer's
stream-stop trigger, its Device ID SDP gate, native queue behavior, the UARP
solicitation route, and the current application's receive boundary.

The compiled normal teardown path requests a DSP snapshot before the report
event. A host solicitation can reconsider queued metrics in the applicable
state; it does not enable the producer or request a new snapshot. The existing
app can consume MTIC for battery-health extraction but does not archive unknown
records or decode the audio-quality schema at the pinned source revision.
These are static and existing-capture findings. They do not establish a newly
observed Android audio-quality record or a tested activation recipe.

## Package map

| Group | Proof and boundaries |
| --- | --- |
| [Audio trigger](audio-trigger/FINDINGS.md) | Shared stream teardown requests a quality snapshot, waits for completion, and later reaches A2DP/HFP report events; alternate paths and shared-cache attribution remain bounded |
| [Peer gate](peer-gate/FINDINGS.md) | Remote Device ID SDP fields feed the provider predicate; the existing Apple-identity setting supplies an accepted pair, with initialized/cached state and multipoint limitations |
| [Native MTIC state](mtic-state/FINDINGS.md) | Local initialization, enqueue and transport-readiness checks; solicitation event `0x105` retries pending data only in the matching numeric state |
| [Solicitation](solicitation/FINDINGS.md) | UARP type `0x11` with tag `MTIC` reaches the registered callback and queue event; acknowledgement is distinct from producing or receiving an audio record |
| [Existing capture](capture/FINDINGS.md) | The Mac session has no MTIC solicitation, while MTIC offers precede its HSML request; auxiliary HSML/VERS transfers are verified without publishing complete assets |
| [App source audit](app-audit/FINDINGS.md) | Connection-owned discovery can consume MTIC, preserves only recognized battery fields, and has no built-in type-`0x11` sender in the two audited UARP classes |

Each group publishes a file allowlist, bounded evidence, an offline verifier,
and a recorded result. Firmware listings contain selected instruction/table
ranges. App excerpts are pinned to public repository source. Capture receipts
contain structural metadata and hashes. Complete firmware, captures, auxiliary
assets, native telemetry payloads, and analysis-time extraction scripts are
excluded.

## Original inputs

| Input | Bytes | SHA-256 or source revision |
| --- | ---: | --- |
| AirPods Pro 3 / 9B47 RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Existing Tahoe 25G342 capture | 3,337,232 | `7399ceda2b62d7224ffdc2462bd5534d1ec84afe05d5297aaa9909ec787123d2` |
| LibrePods source | Per-file lengths/hashes in each source specification | [`bc556f1111cf98b838dd7d57e4605353ce15517e`](https://github.com/Ripthulhu/librepods/commit/bc556f1111cf98b838dd7d57e4605353ce15517e) |

Model/build labels are supplied provenance. Hash checks establish source
identity, not independent Apple signature verification. RKOF code/table values
are extracted-image offsets; RAM addresses are marked separately. The source
verifiers compare the relevant complete files and excerpts, so a later checkout
is acceptable only if those audited files still match the pinned contents.

## Reproduce

With Python 3.12 or later, from this directory, check the exact published file
set and all nested manifest hashes:

```bash
python3 -B verify-evidence.py
```

To repeat every source-backed check, supply the two original private inputs and
a repository checkout containing the pinned source files:

```bash
python3 -B verify-evidence.py \
  --rkof /path/to/rkof.bin \
  --capture /path/to/tahoe-25G342-fast-connect-off.pcapng \
  --repo /path/to/librepods \
  --out /tmp/airpods-audio-enablement-verification
```

Inputs are read-only. Receipts go outside this evidence package. The aggregate
verifier runs every group for which all required inputs are supplied and compares
the returned JSON with the published receipt. The peer-gate aggregate check
requires both RKOF and repository source so its full receipt is comparable;
its individual verifier also supports an explicitly partial firmware-only run.
Missing source checks are listed, and `all_source_checks_run` distinguishes a
complete source recheck from package integrity alone.

All verification uses the Python standard library. Run without `-O`, `-OO`, or
`PYTHONOPTIMIZE`. No verifier accesses a device/network, executes app or firmware
code, or writes raw telemetry. Selected byte, source and state-table checks
reproduce the documented evidence; they do not prove whole-program behavior,
live gate state, all-path snapshot freshness, or an acoustic diagnosis.

## Interpretation constraints

- UARP message type `0x11`, native metric `0x11` with version `1`, AACP opcode
  `0x4f`, and internal state events occupy separate namespaces.
- A successful solicitation acknowledgement is not proof of an MTIC offer,
  a new DSP snapshot, or the target audio-quality record `0x00110001`.
- The normal stop path's snapshot ordering does not establish that a UI pause
  tears down a stream, or that every alternate report path has fresh data.
- A matching Device ID pair supplies one predicate's inputs. The gate's
  initialized/cached state and global ownership during multipoint remain
  separate from the current host identity and downstream transfer readiness.
- The first MTIC offer precedes that captured session's later HSML request.
  This establishes their order in the session; it does not exclude retained
  prior-session or other-host effects, or settle individual metric dependencies
  and all HSML semantics.
- Unknown MTIC data can be consumed successfully by the pinned app and still
  be discarded. Transfer completion alone is not an audio-record archive.
