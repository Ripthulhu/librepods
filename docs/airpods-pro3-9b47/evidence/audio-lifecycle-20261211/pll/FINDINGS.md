# 9B47 LRS scheduler completion and PLL recovery boundaries

## Result

The source tracker has a concrete **prepare → program trigger → enable IRQ → completion callback → next step** lifecycle. Preparing a PLL address/value pair or returning successfully from submission does not establish that the hardware write completed, that the PLL settled, or that audio recovered.

Cancellation and completion have different state transitions and different failure boundaries. In particular, tracker cancellation clears its request bookkeeping **before** hardware cancellation is attempted. A failed hardware clear can leave the LRS object marked active (`state 2`) while those tracker fields are already zero. The companion tracker lifecycle investigation closes the outer consequence: cancellation failure can abort `cancelUpdateAndStop` before the actual stop method runs.

The ordinary tracker pause/stop baseline request is also now distinguished from the PLL object's local reset method. Tracker slot `+0xf0` calls **ordinary direct PLL adjustment with float32 zero**. It does not dispatch the local `_performReset` slot.

All statements below refer to the bounded source in this bundle and to controlled instruction replay. None establishes a new host command, actual hardware failure frequency, audible root cause, or a hardware-tested recovery procedure.

## Source identity and validation

The input is the private 9B47 RKOF image, 2,546,848 bytes, SHA-256:

`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`

The bundle contains:

- `bounded-proof.txt`: selected disassembly windows and literal/vtable words; no whole firmware image.
- `proof-spec.json`: hashes for 20 bounded code regions, 20 instruction anchors, 17 literal words and 16 direct branches.
- `verify_scheduler.py` and `verification.json`: standard-library-only verification of the private input, selected source, constructor binding and installed slots. The 20 hashed regions cover 3,288 bytes.
- `replay_scheduler.py` and `replay-results.json`: **21 passing** original-instruction cases using Unicorn 2.1.4. The tests execute installed tracker/LRS vtables and original control flow, with the explicitly described external boundaries controlled.

Reproduce with a locally held input image:

```sh
python3 verify_scheduler.py --rkof /path/to/private/rkof.bin --out verification.json
python3 replay_scheduler.py --rkof /path/to/private/rkof.bin --out replay-results.json
```

The replay needs Unicorn. The verifier needs only Python's standard library. Neither command modifies the input image, sends packets or accesses hardware.

## 1. Concrete object and virtual-slot closure

The early constructor forms wrapper RAM address `0x20010ff0` at `0x6280/0x6288`, then calls `0x4d16`. That wrapper constructs the LRS object at `wrapper + 0x18`, or **RAM `0x20011008`**, through `0x16551c`. Its final installed table is **`0x241ea0`**, from header literal `0x241e98 + 8`. The existing tracker bootstrap evidence binds that same LRS object to tracker `+0x218`; the bound literal is at `0x1da718`.

The corresponding source tracker is RAM `0x20076f00`, table `0x23f3a8`, with PLL pointer `+0x21c` to RAM `0x2001126c`. That tracker/PLL binding was established in the earlier follow-up bundle; this bundle pins the relevant installed methods and runtime-address literals.

| Object and slot | Concrete entry | Meaning proved here |
|---|---:|---|
| Tracker `+0xd0` | `0x131fdc` | Predicate: LRS byte `+0x2c` equals `2` |
| Tracker `+0xd4` | `0x131fea` | Delegate to LRS `setTrigger`, `0x163040` |
| Tracker `+0xd8` | `0x131ff2` | Delegate to LRS `clearTrigger`, `0x162850` |
| Tracker `+0xf0` | `0x132060` | Ordinary PLL adjustment `0x162034`, with float32 zero |
| Tracker `+0x108` | `0x141154` | Prepare the PLL pair and submit a scheduled trigger |
| Tracker `+0x10c` | `0x141324` | Workloop continuation for the next correction step |
| Tracker `+0x110` | `0x1413d4` | Copy completion payload and signal an event source |
| LRS `+0x14` | `0x164a14` | `handleInterruptEvent` |
| LRS `+0x54` | `0x164f10` | Clear hardware trigger control |
| LRS `+0x6c` | `0x16505e` | Program trigger address/value, routing, time and enable bits |

**Correction to a tempting slot interpretation:** tracker `+0xd0` is an active-trigger predicate, not a reset delegate. It reads LRS `+0x2c`, subtracts `2`, and converts equality to a Boolean.

## 2. Preparation, programming and acceptance are separate stages

Tracker `0x141154` first calls slot `+0xe4`, obtaining a prepared PLL address pair and encoded value. It then reads the relevant time source, checks scheduling lead, and may retime a request into the allowed window. The trigger record it submits has these useful fields:

| Trigger-record offset | Content in this path |
|---|---|
| `+0x00/+0x04` | Scheduled time pair |
| `+0x08/+0x09` | Source/capture identifiers from the tracker getter |
| `+0x0a` | `1`, enabling captured timing |
| `+0x10` | `0` in this correction path |
| `+0x20` | `1`, enabling the prepared address/value update |
| `+0x24` | Prepared encoded PLL value |
| `+0x28/+0x2c` | Prepared address pair |
| `+0x30` | Callback pointer `0x14141f` |
| `+0x34` | Tracker context pointer |

`setTrigger` (`0x163040`) requires the LRS object to be initialized, enabled, and to have its relevant callback/workloop pointer. It rejects an already active trigger (`state 2`) with `0xe00002e2`, and checks the requested lead against `+0x40/+0x44` and `+0x48/+0x4c`.

It then executes these stages in this order:

1. Call installed LRS `+0x6c` (`0x16505e`) to program the trigger engine.
2. Enable the interrupt port with `0x1644b8(..., 1)`.
3. Copy the 0x40-byte trigger record into LRS `+0x50`.
4. Set LRS byte `+0x2c` to `2`.

The concrete programmer first calls `0x164f10` to clear the previous trigger controls. For an update record with byte `+0x20 == 1`, it writes the prepared address's low word to register offset **`0x28`** and the prepared value to register offset **`0x2c`** through the register interface. It then programs routing, converts the scheduled time into the trigger engine's representation, and writes the final control flags. In the correction record used by the replay, that final flag value is `0x1a`.

These are writes to the trigger engine's registers. They are not a CPU call to the ordinary PLL setter. The trigger programmer consumes the prepared address's low word; this bounded routine does not use the record's address-high word.

### Submission error boundaries

The replay runs the full `setTrigger → installed programmer` path with controlled register replies:

| Controlled result | LRS state/record outcome |
|---|---|
| All programming and IRQ enable succeed | Record copied; state becomes `2`; no completion callback yet |
| Address, value, or final arm-register write fails | Error returned before IRQ enable; the record/state acceptance stores do not execute |
| IRQ enable fails after programming succeeds | Error returned after the arm write; record/state acceptance stores do not execute; this routine performs no compensating clear |
| Entry is already state `2` | Busy error before hardware programming |

The IRQ-enable failure case is a **source-level rollback gap within this routine**, not proof that real hardware remains armed indefinitely. A caller or another subsystem might perform additional recovery; that is outside this bounded replay.

## 3. Completion requires successful interrupt cleanup

The installed `handleInterruptEvent` (`0x164a14`) first requires LRS `+0x2c == 2`. It reads the captured timing registers, handles the relevant clock-source conversion, disables the interrupt port, and calls the hardware clearer.

Only after those operations succeed does it reach the completion delivery path:

1. Optionally invoke object `+0x98`, virtual slot `+0x58`.
2. Release the guard's lock mode.
3. Recheck that LRS state is still `2`.
4. Write state `3`.
5. Invoke the stored callback at LRS `+0x80` with its context at `+0x84` and a 24-byte timing payload.

For this tracker, that callback is `0x14141e`. It calls tracker `+0x110` (`0x1413d4`), which copies the timing payload to tracker **`+0x48..+0x5c`** and signals the event source at tracker `+0x40`.

| Controlled interrupt result | State and delivery |
|---|---|
| Capture-register read fails | State remains `2`; no tracker callback or workloop signal |
| IRQ disable fails | State remains `2`; no tracker callback or workloop signal |
| Trigger clear fails | State remains `2`; no tracker callback or workloop signal; IRQ disable may already have succeeded |
| Optional `+0x98` hook returns an error | Diagnostic path, then normal state recheck and callback delivery continue |
| Controlled state change to `0` while guard is released | Recheck suppresses callback and state-3 store |
| Normal success | State becomes `3`; exactly one payload copy and workloop signal in this bounded invocation |
| Entry is not state `2` | No capture-register work or callback |

The controlled state-change case writes the state field at the lock boundary. It is not a concurrent thread test, a real cancellation race, or proof that all already queued callbacks are drained. The source does show that there is a second state check before callback delivery.

A hardware completion interrupt is stronger evidence than pair preparation, but it still is not a measurement that the PLL's target frequency has settled. The replay supplies captured register values; it does not simulate or execute DMA.

## 4. The callback drives the next cap-limited step

The event-source callback `0x141446` dispatches tracker `+0x10c` (`0x141324`, `_LRSEvent`). This continuation:

- Gets the configured interval through tracker slot `+0xc8`.
- Adds **interval × 1000** to the scheduled time at tracker `+0x60/+0x64`, using the native clock wrap `0x1388000000`.
- Computes **remaining request = tracker `+0x68` − tracker `+0x6c`**.
- Calls tracker `+0x104` (`0x141810`) with the remaining request and next time.

With a controlled interval value of `10`, the replay confirms a `10,000`-unit advance, including wraparound. It supplies requested correction `275` and previous step `125`, and observes a remaining request of `150`. These are native values; this bundle does not independently establish a conversion of those time units into milliseconds or a public control parameter.

If the next tracker step returns an error, `_LRSEvent` calls the error reporter through `0x1cc83e → 0x132d10`. The reporter looks up an optional globally registered callback through `0x20116a70 + 0x14`. **That callback is an unresolved behavior boundary.** If the reporter returns, the continuation performs its remaining diagnostics and returns zero.

The replay's error case leaves the reporter callback pointer null, executes the original reporter instructions, and bypasses only later formatting. It proves the zero-return continuation under that controlled condition. It does not prove that the configured production error reporter cannot trigger recovery, abort, or other side effects.

## 5. Cancellation clears tracker bookkeeping before hardware cleanup

Tracker cancel `0x141048` clears all four words at **`+0x60`, `+0x64`, `+0x68`, `+0x6c`** before calling its active-trigger predicate.

If LRS state is `2`, it calls tracker `+0xd8 → 0x162850`. That LRS clearer:

- Disables the interrupt port if its enabled byte requires it.
- Invokes installed LRS `+0x54 → 0x164f10`.
- Sets LRS state to `0` only after successful cleanup.
- Returns a disable/clear error without writing state `0` if either operation fails.

Consequently:

| Cancellation case | Tracker request/time words | LRS state | Returned status |
|---|---|---:|---|
| Active trigger, cleanup succeeds | All zero | `0` | Zero |
| Active trigger, IRQ disable fails | All zero | `2` | Hardware error |
| Active trigger, clear write fails | All zero | `2` | Hardware error |
| Already completed (`3`) | All zero | `3` | Zero; no hardware clear requested by tracker |
| Inactive (`0`) | All zero | `0` | Zero; no hardware clear requested by tracker |

All five cases run the original tracker cancel method, original installed predicate/delegate, original LRS clearer, and original hardware-clear routine. Only the register and IRQ interfaces are controlled. These cancellation routines do not explicitly call the ordinary PLL baseline adjustment or local reset; only the shown trigger-register cleanup is proved.

The companion tracker evidence adds the public-state-machine result when `clearTrigger` fails: the outer `cancelUpdateAndStop` can return its error with the tracker still updating and without invoking ordinary stop. The already cleared bookkeeping is not rolled back. This bundle supplies the concrete lower-level half of that result.

## 6. Ordinary zero adjustment is separate from local PLL reset

The tracker stop and pause methods call tracker `+0xf0`; their outer state/error behavior is covered in the tracker lifecycle bundle. The installed adapter at `0x132060` does only this:

```text
PLL = tracker[+0x21c]
s0 = float32(0)
tail-call ordinary adjustment 0x162034
```

The earlier PLL bundle already replayed the ordinary zero adjustment: it requests the captured baseline through the ordinary fractional-divider setter, and its normal error behavior differs from local reset. This new adapter closes the concrete tracker-to-PLL route without repeating those arithmetic cases.

The separate local `_performReset`, `0x161f08`, is installed at **PLL table `0x242158 + 0x34`**. Generic component wrapper `0x1670f6` obtains the component guard and dispatches slot `+0x34` through helper `0x1d146c`. This identifies a callable virtual route to local reset when the supplied object is the PLL.

**The remaining caller limit:** this investigation has not closed an ordinary tracker pause/stop/start path that supplies the concrete PLL object to that generic reset wrapper. There are direct callers using LRS/cluster component objects; their existence is not evidence that tracker pause or stop invokes the PLL local reset. An exhaustive whole-firmware absence claim is not made.

The previously proved local-reset setter-error behavior remains separate: local reset logs a setter failure and rejoins its zero return, retaining its changed flag. That must not be used to describe the ordinary direct-zero method or the LRS cancellation status.

## Replay boundaries and remaining questions

The replay maps the original image, uses the installed tracker/LRS tables, and executes the original scheduling, state, bookkeeping, callback-copy and return instructions. It controls:

- Register-interface reads/writes, with explicit synthetic values and failure positions.
- IRQ enable/disable replies.
- Clock acquisition and conversion results.
- Lock/guard operations and event-source signalling.
- The optional completion hook and the next tracker-step return.
- The reporter's callback pointer, left null only for the next-step error case.
- Selected diagnostic-only formatting regions, listed in each result row.

The prepared address/value in submission replay is deliberately synthetic (`0x12345678` / `0x00123456`). That proves forwarding, ordering and status handling. The actual PLL prepared-register address was established separately in the earlier encoder/PLL bundle.

The next useful closure is recovery above these failure boundaries: who retries or cancels an LRS trigger after a read/disable/clear failure; what the installed global error reporter does; and whether a late workloop event can encounter cleared tracker bookkeeping after force cancellation. Host pause, game-mode changes and these internal state changes are not interchangeable without the separate host-to-sequence call graph.
