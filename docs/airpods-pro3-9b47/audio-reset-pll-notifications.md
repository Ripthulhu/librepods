# LRS reset, actual PLL preparation and correction notifications

This **12 December 2026** continuation advances three boundaries from the
[LRS service and periodic-update pass](audio-service-and-periodic-update.md).
It executes the ordinary LRS reset and its next resource transition, replaces
the periodic replay's opaque PLL-preparation reply with the actual encoder,
and follows a selected correction notification through its queue and outgoing
consumer gates.

The [evidence bundle](evidence/audio-reset-pll-notifications-20261212/README.md)
contains **22 finite fixtures** across three packages. All use the same pinned
AirPods Pro 3 / 9B47 image. Register values, synchronization and device interfaces
remain explicit inputs. These are firmware interoperability findings; physical
clock response, host delivery and the reported audio glitch are not established.

The later [channel, credit and PLL-disable continuation](audio-channel-credit-and-pll-disable.md)
advances the original boundaries recorded here: `audp` binds the actual PLL and
completes its selected disable before `pmgr`; the outgoing wrapper reaches an
internal channel6 queue; and the installed lower completion restores boolean
credit regardless of its supplied status. The receipts below remain unchanged.
The subsequent [UTP carrier and local-completion pass](audio-utp-carrier-and-completion.md)
adds the type4/service16 lower input, actual local capacity/error completion
producers, and the committed `pwrd` graph stage before LRS configuration removal.

## 1. LRS reset finishes its child transition, then reaches the audio port

The previously unresolved wrapper `0x1670f6` dispatches installed slot `+0x34`
to `0x164dc0`. The selected path requires a configured, disabled, initialized
service. It zeroes timing/counter inputs through original setters and issues
ten ordered requests to the controlled register interface:

| Order | Register offset | Requested value | Mask, when used |
| ---: | --- | ---: | --- |
| 1–2 | `0x40`, `0x38` | 0, 0 | — |
| 3–4 | `0x44`, `0x3c` | 0, 0 | — |
| 5–6 | `0x10`, `0x14` | 0, 0 | — |
| 7 | `0x04` | 8 | `0x08` |
| 8 | `0x00` | 0 | `0x1e` |
| 9–10 | `0x0c`, `0x08` | 0, 0 | — |

A successful local reset preserves the checked configuration, stored 64-byte
record and service state fields. In particular, an isolated disabled fixture
with trigger state 3 retains 3. In the connected cases, the preceding disable
had already cleared trigger and enabled state. Reset does not perform an
additional blanket clearing of those fields.

The tracker also retains its checked post-cancellation state. When the first
cancellation failed, it remains `updt`; when that cancellation succeeded, it
remains `idle`. The retained integral and history snapshot are unchanged.
The original resource graph commits `lrs0` to `pwrd` and then enters `audp`:

| State at the new boundary | Value |
| --- | --- |
| Component `lrsM`, current / intermediate | `runn` / `pwrd` |
| Child `lrs0`, current / aggregate vote | `pwrd` / `pwrd` |
| Child `audp`, current / aggregate vote | `runn` / `pwrd` |
| LP / BT state | 5 / 16 |
| LP completion message `0x105` | Not queued |

The next call is `audp`'s generic disable: call site `0x1388d8` reaches
`0x1670ac(..., 0)` through helper `0x1d1346`. Both connected fixtures stop before
that disable executes. The audio object remains an explicitly supplied handle;
its source-installed identity behind `audp+0x28` is the next question. The whole
resource graph and LP completion are still open.

Twelve controls cover the two connected histories, the completed-trigger case,
three original precondition rejections and six selected register-stage errors.
Each stage error returns the original error with precisely the preceding request
prefix; no later reset stage executes.

**Evidence:** [LRS reset, exact effects and control receipts](evidence/audio-reset-pll-notifications-20261212/lrs-reset/FINDINGS.md).

## 2. The normal correction now reaches the actual PLL encoder

The preceding periodic replay supplied an opaque address/word at `0x1622e4`.
The new replay executes original PLL initialization, divider getters, frequency
readback, signed adapter, translator and concrete encoder, then carries the
result through the original trigger builder and LRS submission.

The software-valid fixture supplies reference scalar `40000000`, reference
divider 2, output divider 16, integer divider 10 and fraction register
`0xa1d49518`. Original initialization calculates nominal frequency
`12288000.0`, scale `8.000000093488779e-07` and baseline
`9.830400466918945`. These are explicit inputs, not measured device settings.
All five controls start with nominal readback deviation zero and prior step zero.

| Raw PI output | Native request | Selected step / backend argument | Actual prepared word |
| ---: | ---: | ---: | --- |
| 0 | 1 | 1 | `0xa1d49530` |
| 48 | 48 | 48 | `0xa1d497a0` |
| -48 | -48 | -48 | `0xa1d492a0` |
| 486 | 486 | 122 | `0xa1d49b80` |
| -486 | -486 | -122 | `0xa1d48ec0` |

Every row selects address **`0x4246e020`** and preserves the supplied upper
`0xa0000000` portion. The exact words depend on initialization, current divider
and binary32 rounding; they are evidence vectors, not universal correction
commands. The independently supplied scheduling lead still yields `215000`.

The trigger record receives the actual prepared word at `+0x24` and address at
`+0x28`. Original submission passes the address to the controlled LRS register
interface at offset `+0x28`, and the word at offset `+0x2c`.

Preparation sets PLL byte `+0x38`, while the supplied PLL register remains
unchanged. This flag marks local preparation; it does not demonstrate a completed
DMA write or clock change. Each normal scanner returns with tracker `updt` and
LRS state 2, one armed request and no newly delivered completion.

The table's equality between selected step and backend argument is limited to
these nominal-readback, zero-prior-step inputs. The earlier total-cap and
nonzero-deviation rules remain applicable.

**Evidence:** [initialized PLL path, exact fractions and encoding receipts](evidence/audio-reset-pll-notifications-20261212/pll-preparation/FINDINGS.md).

## 3. Correction notifications have an outgoing path with a credit gate

The earlier original periodic callback produced a selector5, 16-byte notification
before the correction was capped. Wrapper `0x13b46c` supplies a temporary header
containing selector, length and payload pointer to `0x14315c`. The latter checks
ready state and copies the payload into an internal record:

| Queued offset | Field |
| --- | --- |
| `+0` | `u32 kind = 3` |
| `+4` | `u32 selector` |
| `+8` | `u16 payload length` |
| `+10` | Inline payload within a cleared 256-byte area |

Source setup gives the queue 20 usable entries and 266-byte copied records.
A successful enqueue signals its event. The consumer's branch table routes
**kind3 to the outgoing path**, separately from kind2's registered callbacks.
Selector5's expected length is 16. After popping that record, the consumer checks
the two connection/enable flag bytes and the selector's send credit.

With those conditions satisfied, it clears the credit **before attempting**
`0xddb18`. At that boundary the original code supplies:

| Outgoing argument | Selected value |
| --- | --- |
| Handle | Explicit fixture handle `0x0123` |
| Selector | 5 |
| Three-byte local header | `37 1d 03` |
| Length | 16 |
| Payload | Original periodic words `[215000, 0, 48, 0]` |

The positive fixture stops at that entry with no substituted return. Clearing
either flag, or starting with an exhausted credit, allows the record to be
consumed without reaching the outgoing call. Producer-inactive state instead
prevents enqueue. These are distinct ways for a produced correction to have no
outgoing attempt in the selected model.

All five controls overwrite the producer's input storage after enqueue. The
positive consumer still receives the original bytes, confirming that this
selected record owns a copied payload. A source-only failure branch restores
credit for a later attempt; it does not demonstrate immediate retransmission of
the dequeued record.

The local header is concrete evidence, but `0xddb18`'s implementation and final
framing remain unresolved. **Selector5 is not established as AACP opcode
`0x0005`, and `0x1d37` is not established as a host command.** The manager binding,
production connection/enable lifecycle and normal credit replenishment also
remain outside this replay. This path does not establish an MTIC audio record.

**Evidence:** [notification queue, gates, payload lifetime and boundary receipts](evidence/audio-reset-pll-notifications-20261212/notification-queue/FINDINGS.md).

## Verification and next boundaries

| Package | Finite fixtures | Declared regions | Selected bytes |
| --- | ---: | ---: | ---: |
| LRS reset | 12 | 38 | 2,392 |
| PLL preparation | 5 | 312 | 11,042 |
| Notification queue | 5 | 95 | 1,896 |
| Total | **22** | **445** | **15,330** |

Region/byte totals sum the three packages; ranges can overlap across packages.
They do not count a unique slice of the whole firmware. Earlier baseline suites
are pinned dependencies, not additional new fixtures. Each package includes a
bounded proof, source verifier, replay and recorded results. The aggregate
verifier checks all payload hashes and 17 unique earlier-file pins, and can
regenerate the six source/replay receipts without modifying the committed files.

This pass left the audio-service identity/disable, outgoing implementation and
ordinary credit callback open. The [later continuation](audio-channel-credit-and-pll-disable.md)
resolves those selected paths and moves their boundaries to `pmgr`, channel6
flush scheduling and the lower completion producer. Full provider lifecycle,
final notification framing and delivery remain open. PLL preparation reaches
the actual pair encoder; device handling of that armed pair and any relation
to audible distortion still require separate evidence.
