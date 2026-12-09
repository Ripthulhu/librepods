# Off-ear streaming: bounded host/devmotion6 investigation

Research date: 2026-12-09. Firmware scope: AirPods Pro 3 9B47. This firmware
investigation sent no device commands and added no runtime override.

## Result

The ordinary motion request already asks the firmware to keep a motion stream
active. This investigation did **not** establish a second, supported host
command that overrides off-ear sensor policy. In particular, repeatedly sending
the same interval is not a demonstrated keep-awake mechanism: the matching RKOF
driver caches the requested interval and returns before its scheduling update
when it is unchanged.

The AOP motion driver has both a demand state and a separate output-enable gate.
Demand is sufficient to subscribe to source dependencies in one bounded
function. Actual report production additionally requires `self+0x165 == 1`.
The source of that Boolean is a generic device owner-event callback; its
relationship to wear state, if any, remains unknown. This is a useful next
reverse-engineering target, not a discovered off-ear flag.

## Pinned primary images

| Image | Length | SHA256 |
| --- | ---: | --- |
| `rkof.bin` | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| `aopf.bin` | 753,440 | `8163cfe8a09c76c8ff1dbc5792f4a364ed342c0ad4ec22fa24dff3931c73760f` |

Addresses below are zero-relative file/code addresses in these images.
The original firmware is not redistributed.

`verify_motion_demand.py` checks the image pins, 21 named instruction-byte
anchors, 11 set-report dispatch targets, and three literal/vtable facts. It
emits the bounded disassembly in `verified/bounded-proof.txt` and the machine
readable checks in `verified/verification.json`. The verifier was run
successfully against the local originals. It is static verification, not a
hardware experiment or an emulation of the entire runtime.

## What the ordinary request does

The existing [motion contract](../../../../../android/SENSOR-PROTOCOL.md)
requests a 20,000-microsecond interval on native WX with its existing FIFO
sequence. Retained earlier Tahoe 9A348 research records feature 4 as
`04 01 00 00 00`, followed by feature 1 as `01 20 4e 00 00`; stop restores FIFO
10 and interval zero. That older research also reports a matching 9B47
descriptor/layout replay. Its original capture and full replay script are not
part of this evidence package. The independently reproducible claims here are
the following bounded 9B47 setter and output-gate checks.

The matching RKOF `devmotion6` callback at `0x185c3c` reads its new requested
interval and compares it with `sensor+0x78`. Equality branches at `0x185c50`
straight to the epilogue at `0x185cba`. A changed value is saved at `0x185c7e`
and the scheduling function `0x184d28` is called. A further check combines a
FastPath flag at `sensor+0x74` with the exact 20,000 microsecond interval. This
selects the cached-pose path; it is not a separate user-selected awake policy.

The existing Bluebird investigation also traces `DeviceStreaming`, demand
counts and Bluetooth no-sniff acquisition. Those are transport/demand facts.
They must not be used as evidence that the underlying IMU is producing fresh
off-ear samples.

## AOP source-demand and output controls

The `devmotion6` vtable starts at `0x96e84`. Its set-report callback is
`0x5034c` (Thumb pointer `0x5034d` at `0x96ea4`). Four-byte internal reports are
dispatched via the TBB table at `0x5039e`. These are internal service report
numbers, not AACP opcodes.

| Internal selector | Bounded behavior | Scope |
| --- | --- | --- |
| `0x00` | Writes primary interval to `self+0x178`, calls reconfigure | Ordinary source demand |
| `0x16` | Writes `self+0x180`, calls reconfigure | Used in the batching ratio; no awake interpretation |
| `0xD3` | Normalizes a Boolean into `self+0x1b8`, calls reconfigure | Cached-poll/FastPath demand |
| `0xD5` | Writes mode `0` or `1` at `self+0x1f0` | Report packing mode |
| `0xD9` | Normalizes a Boolean into `self+0x1f8`; no demand reconfigure | Consumed during report construction |
| `0xDB` | Writes secondary interval to `self+0x17c`, calls reconfigure | Separate internal demand; no supported host use established |

Reconfigure at `0x505d0` examines the primary interval. A special 200,000
microsecond value takes a different dependency path; its broader semantics
are not established. Otherwise, when the primary interval is zero, it checks
the cached-poll flag and secondary interval. Only when all three are zero does
this conditional enter the source-stop path at `0x5071e`.

For live demand it computes 5,000 microsecond divisors and starts/checks the
underlying subscriptions. Depending on an existing source selector
`self+0x164`, these subscriptions are held at `self+0x28` / `self+0x60` or
`self+0xe0`. The stop path calls `0x4ba84` on the corresponding dependencies.
There is no direct wear-state check in this bounded function. That does not
exclude source policy, owner state, or another layer gating data elsewhere.

### A separate output gate

Both motion producer paths have a concrete Boolean gate:

- `0x5091e` reads `self+0x165`, and `0x50924` skips report production unless it
  equals `1`. This path also checks another readiness byte at `self+0x16a`.
- `0x50a42` reads the same `self+0x165`, and `0x50a48` loops back to consume
  another source item unless it equals `1`.

The setter at `0x505a8` converts its `r2` argument to a Boolean and writes that
byte. It is installed at vtable offset `+0x54`. The base dispatcher at
`0x1cab0`, specifically `0x1cb32..0x1cb50`, calls this slot for owner event
`2`, passing an event argument through. It first verifies that the sender is
the stored device owner (`self+8`). The investigation has **not** established
the upstream event producer, whether off-ear transitions clear this flag, or
a distinct host command for overriding it. It may simply represent service
owner/transport activation.

### Why the FF feature is not an awake discovery

RKOF `0x18585c` delegates normal feature IDs to the standard descriptor-aware
setter at `0x194b10`. A special feature ID `0xFF`, with feature report type `2`
and a nontrivial payload, instead strips the first byte and forwards the rest
to internal report `0xD6`.

The AOP `0x5034c` handler accepts a variable-length D6 payload only on the
relevant branch when its first byte is `0xD9` and it has at least five bytes.
It then reads a Boolean from the next four bytes into `self+0x1f8`. That is
the same field as direct internal D9. The setter does not reconfigure demand.
`0x50c9e..0x50cca` shows that byte deciding whether part of a motion output
record is filled. Thus the concrete trace supports a report-production flag;
calling it an off-ear keep-awake bit would be unsupported. Full semantics of
that flag have not been decoded here.

## Internal SensorPower CLI lead

RKOF contains the strings `sensor_pwr` at `0x24fb33`, `SensorPower Commands`
at `0x24fb3e`, and a registered CLI handler pointer `0xb0761`. The submenu
contains `imu`, `kadabra`, `actin`, and `help` in the table around `0x230048`.
The option handler at `0xb07ec` sends internal event messages `0x101` (imu),
`0x102` (actin), and `0x103` (kadabra) to a manager stored at
`[0x201149cc+0x60]`. The kadabra helper is `0xcd76c`. The target object is
initialized near `0x181e34` at RAM `0x2010eba0` with a state table at
`0x235f2c`; action dispatch is `0xf832c`.

This is an incomplete internal tracing lead. A known command name alone does
not establish what its event does, that a production host can invoke it, that
it can force sampling off-ear, or that it can be restored safely. **Do not
expose any of these names/events as host controls on this evidence.** The CLI
trace is not included in the verified motion claims above.

## Narrow next investigation

1. Trace the upstream producer of the devmotion6 owner event `2` and verify
   whether its Boolean changes off-ear while the feature interval remains
   nonzero.
2. Compare actual device timestamps/cadence on devmotion6 with the already
   observed continued tabletop raw-sensor reports. A connected transport or
   stale pose cache cannot establish active sampling.
3. Keep any IED classifier override experiment separate: changing wear state
   can change firmware behavior globally, whereas a dedicated motion-demand
   control would be a different mechanism.

The separate [T018 evidence](../capture/FINDINGS.md) establishes continued
raw force/touch reports at about 1 Hz with advancing timestamps in the
user-reported tabletop capture. It does not establish off-ear `devmotion6`
sampling; the capture and this static motion proof have separate scopes.

## Static verification command

```bash
python3 verify_motion_demand.py --rkof /path/to/rkof.bin \
  --aopf /path/to/aopf.bin --out /tmp/offear-motion
```
