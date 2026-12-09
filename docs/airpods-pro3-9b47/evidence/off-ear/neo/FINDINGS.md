# Neo off-ear scan and classified-control policy — AirPods Pro 3 / 9B47

## Result and scope

The pinned firmware has a **Neo-local automatic-event inhibit control (C0)** and a **mapped-state injection control (DE)**. Mapped state **DE=2** selects the fast scan policy and enables the Neo edge/classifier output path. This is a more relevant research candidate for off-ear camera presses and scrolling swipes than raising the raw report rate with D0 alone.

This is **not yet a validated off-ear control feature**. Clearing C0 does not immediately restore the current physical state. The downstream RKOF/AACP and Android paths also require independent validation. This firmware investigation sent no device commands and added no runtime override.

## Evidence identity

- Image: `rtpf.bin`, 238,176 bytes.
- SHA-256: `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`.
- All addresses below are RTPF file/code offsets unless explicitly labeled runtime memory.
- Initialized DATA: file `0x38000` maps to runtime `0x20a00000`; size `0x21ec`.
- Static verifier passes **33 instruction anchors**, **10 feature-dispatch routes**, vtable bindings, state tables and timer defaults.
- Bounded Unicorn replay passes **18 cases** using unchanged instructions and synthetic runtime objects. Physical sensors, numerical gesture classification, timers, native transmission and radio delivery are not emulated.

## Separate state namespaces

| Field/control | Runtime field | Established meaning |
|---|---|---|
| Neo C0 | Neo object +4 | Boolean inhibit for the Neo callback receiving aprelay type-2 events |
| Neo DE | Neo engine +0x1bb; algorithm +0xd4 | Mapped Neo event/state value, accepted range 0–7 |
| Neo D0 | Neo engine +0x1b8 | Operation mode, accepted range 0–5 when initialized |
| Neo force report's `algorithm_state` | Algorithm +0x14 | Active processing status; ordinary transition 0/1 is controlled by mapped state DE=2 |
| Mando E9 | Mando object +0x17 | Low-level scan mode, accepted range 0–6 |

These are not interchangeable with native IED D9's 0–9 classifier state, ordinary AACP ear-detection component states, or the internal gesture code in Neo report 01. In particular, D0 does not directly set `algorithm_state`.

## C0 gates the automatic Neo event callback

The Neo SET dispatch is `0x27404`, with its halfword target table at `0x2742c`. Report C0 resolves to `0x274a6`:

1. Require exactly one value byte after the report ID. Complete report length is **2**.
2. Normalize zero to 0 and every nonzero byte to 1.
3. Store the boolean at Neo object +4 (`0x274b8`).
4. Log and return success. There is no state-policy call in this handler.

C0 GET resolves to `0x271c0`, reads the same byte, and returns **`c0 value`**, length 2. This C0 GET path itself lacks the explicit output-capacity guard used by D0/DE; normal callers must supply sufficient capacity. No malformed-capacity behavior is suggested for experimentation.

The service registration at `0x2e35c–0x2e360` pairs the name `aprelay` (string at `0x3673f`) with callback `0x25d0c`. The common wrapper `neo_intracommServiceDataCB` at `0x25c4c` checks the 32-bit type at packet +2 and admits type 2 for this callback (`0x25c76–0x25c7e`).

The callback at `0x25d0c` checks C0 before consuming the event. When C0=1 it returns before reading packet +6, updating the mapped state, informing the algorithm or applying scan policy. Otherwise it maps the byte through table `0x337b4` and calls the state handler at `0x279f0`.

| Aprelay input byte | Mapped Neo state DE |
|---:|---:|
| 0 | 1 |
| 1 | 4 |
| 2 | 3 |
| 3 | 2 |
| 4 | 5 |
| 5 | 7 |
| 6 | 6 |

Do not assign this event namespace IED state names. The independent [IED callback cross-check](../ied/FINDINGS.md#aprelay-namespace-cross-check) shows the same aprelay family carries mixed case/motion/lid events. Input 3 produces no IED report in that callback; this trace does not name it a wear event. The initial Neo callback comparison also admits input 7, but that index reads adjoining byte `0xd0`, which the downstream Neo state handler rejects; it is not an established eighth event mapping.

## DE=2 controls the classifier as well as scanning

DE SET resolves to `0x2752e`, requires one value byte, constructs a timestamped state event and calls `0x279f0`. That function:

1. Accepts mapped state 0–7 and stores it at engine +0x1bb.
2. Calls algorithm vtable +8. The pinned vtable at `0x33a50` binds this to `0x294cc`, which stores the mapped state at algorithm +0xd4.
3. Chooses operation mode through `0x26a94` and applies a changed mode through `0x26ab4`.

DE GET returns **`de value`**, length 2, from engine +0x1bb (`0x27342`).

On the next Mando frame, `processNewFrame` (`0x28254`) checks mapped state:

- At `0x28286`, DE=2 changes algorithm status +0x14 from 0 to 1 and calls the activation/reset path `0x2a5a0`.
- At `0x282a4`, leaving DE=2 changes status 1 to 0 and calls `0x2a61a`.
- Active force processing has a further status==1 gate at `0x2865e`.
- The `_sendAlgsOutput` block at `0x293c6` requires **DE=2** before copying either a physical edge result or an internal classified-gesture result into the output structure. Nonzero edge goes to output +1; classifier goes to +2; output-valid is set at +0.

`onNewMandoData` (`0x26694`) consumes that valid structure at `0x266f8–0x26728` and calls Neo vtable +0x2c. The kind-0 serializer at `0x26cd6–0x26cfe` constructs the known **20-byte Neo report 01**. This links the mapped-state gate to the classified output family. It does not yet prove the later RKOF consumer forwards that output as AACP 0x19 while physical wear state remains off-ear.

The replay verifies the distinction with synthetic already-computed edge/classifier values: D0=4 with DE=1 leaves the algorithm inactive and suppresses both outputs; DE=2 activates it on the next frame and permits those outputs. The numerical algorithms that create real edge/swipe decisions were not replayed.

## Fast versus slow scan policy

The normal selector uses table `0x33c90`:

| DE state | D0 operation mode |
|---:|---:|
| 0 | 2 |
| 1 | 3 |
| 2 | 4 |
| 3 | 3 |
| 4 | 3 |
| 5 | 2 |
| 6 | 2 |
| 7 | 2 |

The selector has other overrides: a nonzero argument selects mode 1, and engine flag +0x1bc (Neo DF) selects mode 0 on the ordinary path. DF semantics and combined cleanup are not established here; it must not be labeled a keep-awake option.

D0 SET requires one value byte and invokes `_setNeoOperationMode` (`0x26ab4`), named by the literal at `0x36779`. It requires the initialized byte at Neo object +0x2f to equal 1 and accepts modes 0–5. An uninitialized object can return success without applying a mode, so SET status alone is not activation evidence.

The mode setter calls the Mando adapter at `0x26c28`. Its driver vtable at `0x338c4` maps +0x0c to `0x27b10`, which sends native **Mando `e9 mode`**. Mando SET E9 (`0x24ec4`) stores its mode and calls `0x247ec`, selecting a 42-byte policy row. Initialization copies seven rows from `0x320e8` at `0x2dc54–0x2dc64`.

| Neo D0 mode | Mando mode | Initialized period | Approximate nominal scan rate |
|---:|---:|---:|---:|
| 0 | 0 | 0 | No periodic timer from this row; mode 0 also applies other settings |
| 1 | — | Separate transition timer | Not a steady rate mapping |
| 2 | 2 | 2,000,000 µs | 0.5 Hz |
| 3 | 3 | 1,000,000 µs | 1 Hz |
| 4 | 4 | 16,666 µs | 60 Hz |
| 5 | 1 | 8,333 µs | 120 Hz |

These are **initialized defaults**, not guaranteed output rates under every runtime setting. Additional Mando rows 5/6 also initialize to 16,666 µs, but ordinary D0 mode selection does not directly select them in the shown mapping.

Timer units are independently traced: `0x247ec` passes the row period to periodic timer `0x13e1c`. That timer calls clock vtable +0x1c, bound to `0xf1a8`, which converts using clock frequency / 1,000,000 (`0xf1b4–0xf1c0`, divisor at `0xf1c8`). The initialized clock object has frequency 1,000,000 at file `0x38718`. Bounded replay separately confirms Mando modes 3/4 request timer periods 1,000,000/16,666.

The separate [T018 capture analysis](../capture/FINDINGS.md) observed an approximately 60 Hz to 1 Hz change while device timestamps and sample counters continued advancing. This firmware policy is consistent with that throttle. The capture does not demonstrate a successful C0/DE override.

## Cleanup and the remaining implementation boundary

The replay demonstrates that C0=1 suppresses a subsequent aprelay event, and clearing C0 afterwards leaves DE, D0 and algorithm mapped state unchanged. **C0 clear permits future events; it does not query/reapply the current physical state.** A later accepted aprelay event does restore its corresponding mapped policy.

Consequently:

- Restoring an old D0 or DE snapshot can leave stale policy if the physical state changed during the session.
- IED D9 cannot be naively translated to DE: aprelay input is a mixed event namespace.
- A scoped off-ear gesture mode needs a verified return-to-automatic/resynchronization procedure, not only a remembered original value.
- Disconnect, active-bud handover, provider reannouncement, case insertion, process termination and timer expiry have not been proven to release this override.
- D0 alone is insufficient for classified controls. C0 plus DE=2 is a concrete experimental candidate, not an already demonstrated user feature.
- Existing provider identity and generation guards still apply. The actual host provider numbers are dynamic, and raw-provider availability may require the separate previously documented publication path.
- Normal press/swipe output should be tested directly; continuous raw telemetry is supporting diagnosis and is not required as the product's control mechanism.

## Reproduce the local verification

Run `verify_neo_operation.py --rtpf /path/to/rtpf.bin --out verified` with Capstone installed, then `replay_neo_policy.py --rtpf /path/to/rtpf.bin --out verified/replay.json` with Unicorn installed. Both scripts require the exact image hash and do no device I/O.

Publication allowlist: this file, `verify_neo_operation.py`, `replay_neo_policy.py`, `verified/verification.json`, `verified/bounded-proof.txt`, and `verified/replay.json`. Keep the separate app lifecycle audit as implementation context rather than firmware proof.
