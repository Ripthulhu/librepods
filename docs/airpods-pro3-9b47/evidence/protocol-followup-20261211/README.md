# 11 December 2026 clock and sensor follow-up evidence

This bundle supports [Clock limits, receiver modes and stem timestamp provenance](../../clock-and-sensor-followup.md).
It extends the preceding [protocol audit](../protocol-audit-20261211/README.md)
without changing its historical evidence receipts.

## Findings and reproducible checks

| Group | Closed result | Source regions | Controlled instruction cases |
|---|---|---:|---:|
| [Tracker limits](tracker/FINDINGS.md) | Installed total-deviation and step caps, zero completion, configuration fields and actual PLL instance binding | 29 | 19 limit/state cases + 3 setup cases |
| [Tracker selector](tracker-selector/FINDINGS.md) | PLL/ASRC Boolean producer, `lrsM` property dispatch and separate path selector | 22 | 8 |
| [PLL](pll/FINDINGS.md) | Initialization, baseline-relative correction, error/reset behavior and fractional encoding endpoint | 38 | 18 PLL cases + 9 encoding/readback vectors |
| [MTIC mode source](mtic/FINDINGS.md) | Cached mode producer and installed ULLA/ULLA Lite component identities | 22 | 10 request/copy scenarios |
| [Stem time provenance](stem/FINDINGS.md) | SCM channel-1 metadata, delayed Mando reuse and separately adjustable header clock | 32 | 4 metadata cases + 6 header-clock cases |

There are **143 selected source regions** across the five bundles and **77
controlled cases/vectors**. Region counts include separate data/table regions
where relevant; they are not whole-image coverage. The mode harness additionally
executes the accepted 28-byte copy block within its applicable scenarios.

All checks passed against these inputs:

| Firmware member | Bytes | SHA-256 |
|---|---:|---|
| `rkof.bin` | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| `rtpf.bin` | 238,176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |

These are the supplied AirPods Pro 3 / 9B47 images. The hashes identify the
analyzed inputs and do not independently verify their Apple signatures.
Code/table addresses refer to extracted-image offsets unless explicitly labeled
as runtime RAM or MMIO. Complete images, captures and exploratory disassemblies
are excluded.

## Reproduce

Each group contains a pinned `proof-spec.json`, bounded readable proof and a
source verifier. The tracker, selector, PLL and MTIC source checks require only
Python's standard library. The stem source verifier additionally uses Capstone
5 to render Thumb/MCLASS instructions. Replays use **Unicorn 2.1.4**.

From this directory, with privately held matching source images:

```sh
python3 tracker/verify_tracker_source.py --rkof /path/to/rkof.bin
python3 tracker-selector/verify_selector_source.py --rkof /path/to/rkof.bin
python3 pll/verify_pll.py --rkof /path/to/rkof.bin
python3 mtic/verify_mode_source.py --rkof /path/to/rkof.bin
python3 stem/verify_source_timestamp.py --rtpf /path/to/rtpf.bin --out /tmp/stem-source-check

python3 tracker/replay_tracker_limits.py --rkof /path/to/rkof.bin
python3 tracker-selector/replay_selector.py --rkof /path/to/rkof.bin
python3 pll/replay_pll.py --rkof /path/to/rkof.bin
python3 pll/replay_encoding.py --rkof /path/to/rkof.bin
python3 mtic/replay_mode_request.py --rkof /path/to/rkof.bin
python3 stem/replay_source_timestamp.py --rtpf /path/to/rtpf.bin
python3 stem/replay_header_clock.py --rtpf /path/to/rtpf.bin
```

The recorded JSON results describe each harness's controlled boundaries. Most
substitute hardware access or scheduler calls; the header-clock replay supplies
MMIO counter values without firmware-service stubs. The source checks and
machine-code replays are separate evidence levels. Neither is a full runtime
simulation, live telemetry delivery, hardware measurement or a listening test.

[manifest.json](manifest.json) pins the public evidence files. It can be checked
without firmware, Capstone or Unicorn:

```sh
python3 verify_bundle.py
```

## Review and scope

The tracker arithmetic and bindings were independently reviewed and replayed.
Review closed a missing selected-evidence link between `setDynamicConfig` and
its callback. The PLL analysis and both replays were independently reviewed,
including the finite range, unchanged flag on failed reset, and actual versus
controlled register-write behavior. The integrated clock/MTIC documentation was
reviewed against the final evidence. Root also reran the source checks and
replays supporting the new selector, PLL and stem conclusions.

The result is a documentation and offline-tool update. It does not change app
settings, build an APK, send AirPods commands, enable a new audio path, or
establish that a newly found edge case caused the reported persistent glitch.
Open boundaries remain beside each finding rather than being inferred from
unrelated firmware paths.
