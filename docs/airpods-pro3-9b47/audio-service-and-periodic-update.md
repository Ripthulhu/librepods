# LRS service disable, periodic correction and current Android contracts

This **12 December 2026** continuation follows
[audio teardown and retained-completion ordering](audio-teardown-and-ordering.md).
It connects the LP resource's lower service to the installed LRS object, runs
the ordinary periodic callback through the actual PI calculator, and compares
the accumulated protocol evidence with the current Android implementation.

The firmware work is finite offline execution with explicit interface inputs.
The Android work is a source audit pinned to commit
`f47e29a6283a8ad4eaa123afb7b27d2ce0f14cd6`. Neither establishes a live audio fix.

The later [reset, PLL preparation and notification pass](audio-reset-pll-notifications.md)
advances three boundaries recorded here: generic LRS reset now completes its
`lrs0` child transition and reaches `audp` disable; ordinary periodic correction
runs the actual PLL encoder; and the notification queue reaches a credit-gated
outgoing entry. This chapter's original receipts remain unchanged.
The subsequent [channel, credit and PLL-disable pass](audio-channel-credit-and-pll-disable.md)
executes the outgoing service into channel6, traces status-independent credit
rearm and binds `audp` to the actual PLL before the next `pmgr` transition.
The later [UTP carrier and completion-source pass](audio-utp-carrier-and-completion.md)
identifies type4/service16 framing and local capacity/error credit producers,
then advances the resource graph through pmgr to LRS configuration removal.

## 1. The LP resource uses the same LRS object as the tracker

The earlier last-LP graph replay stopped at `0x1670ac` with the object behind
`lrs0+0x28` unresolved. Bootstrap now identifies that object as RAM
**`0x20011008`**, the same LRS object installed at tracker `+0x218`.

Generic disable `0x1670ac(..., 0)` dispatches through the installed service's
slot `+0x30` to `0x1625f8`. Under the selected initialized/configured state, the
ordinary disable path clears a nonzero trigger through the existing cancellation
routine and then invokes installed slot `+0x60 → 0x164fb4`. The latter reaches the
existing register interface with value `6` at offset `4`, followed by value `0`
at offset `0`. Register and IRQ replies remain controlled inputs.

The connected failed-cancellation control demonstrates a useful distinction:
the first IRQ-disable attempt fails, leaving the tracker in `updt`; a later
attempt from the resource-disable path succeeds. The LRS trigger state changes
from numeric `2` to `0`, and its software-enabled byte changes from `1` to `0`,
while the checked tracker state and PI snapshot remain unchanged.

The same native `lrs0` operation then reaches **generic reset `0x1670f6`**.
The connected controls stop before that entry executes and supply no reset
return. This moves the unresolved boundary forward; it does not complete the
resource graph, reach LP state 0, or establish physical shutdown.

| Selected control | Established result |
| --- | --- |
| Prior cancellation fails; later resource disable succeeds | LRS trigger/enable state clears while tracker retains post-error `updt` and PI state; stops at reset |
| Prior cancellation succeeds; later resource disable succeeds | Tracker is already `idle`; service disable reaches the same reset boundary |
| Completed LRS trigger, numeric state `3` | Selected service disable clears its trigger state to `0` |
| Service already disabled | Source error `0xe00002e2`; no selected hardware-interface calls |
| IRQ-disable interface error | Trigger state and enabled byte remain set |
| Trigger-clear write error | Trigger state and enabled byte remain set, while the preceding successful IRQ-disable effect has already occurred in the supplied interface model |

The LRS trigger state, service-enabled byte, tracker FourCC state and component
graph state describe separate objects or fields. A successful operation on one
does not establish that all the others have reset.

**Evidence:** [six LRS service controls](evidence/audio-service-periodic-20261212/lp-service/FINDINGS.md).

## 2. The normal periodic callback now executes the PI calculation

The preceding ordering control stopped at calculator entry `0x1419fc`. This
continuation executes the selected ordinary path through sample and target
acquisition, residual calculation, proportional/integral output, history append,
notification, limiting and LRS submission.

Original manager callback `0x13b486` converts a supplied field value `15000` to
target `15`; the calculator converts that to `184,320` native audio-count ticks.
An independent object behind tracker `+0x2a8` supplies an audio-count offset.
Original getter code adds that offset to the source count before calculating
the remote-minus-source difference. These compatible objects and sample/reference
records are fixture inputs; their complete production initialization is outside
the replay.

### Raw output, notification and first step are different values

| Selected inputs | Raw output stored in history | Internal notification | First submitted step |
| --- | ---: | ---: | ---: |
| Residual `12,288`, initialized coefficients, zero integral | 48 | 48 | 48 |
| Residual `122,880`, initialized coefficients, zero integral | 486 | 486 | 122 |
| Zero residual and zero integral | 0 | 1 | 1 |
| Virgin history and residual `12,288` | 0 | 1 | 1 |
| Zero residual and retained integral `125.25` | 37 | 37 | 37 |

History is written before the tracker remaps raw zero to native request `1`.
The internal notification is sent before the downstream cap selects the first
step. Its controlled consumer receives the pre-limit request, so its value is
not a measurement of applied PLL change. This record has no established AACP
or MTIC encoding in the current evidence.

The virgin guard suppresses PI output while the residual/counter path still
runs. History then advances from `0xffff` to slot 0 and records raw zero before
the tracker requests `1`. These examples use nominal readback and the selected
`122 / 921` limits; other readback/cap inputs can still reduce a request to zero,
as the earlier limit package establishes.

### The timing hint preserves integral memory

Paired controls start with integral `125.25`, calculation counter 19, history
index 0 and residual zero. Both calculate and submit `37`. Without a pending
hint, the counter ends at 20. With tracker flag `+0x104` set, the original path
consumes that flag, calls the counter-reset method and ends at counter 1.

Both retain the integral and append history at index 1. This verifies the
counter-only reset in the normal periodic path. It does not identify a host
command that sets the hint or equate it with media pause/resume.

### Completing the two-source scan preserves completion-first order

With both installed sources pending, the original scanner consumes and rejects
the old completion in `runn` first. The periodic source then begins `updt`,
calculates `48`, appends history, notifies and arms the new request. The scanner
returns normally with both pending bits clear. Tracker is `updt`, LRS is numeric
state `2`, and request words are `[215000, 0, 48, 48]` under the supplied timing.

The prior separately arranged new-update-before-old-completion experiment still
has an unresolved production-ordering requirement. Completing the ordinary
calculator path supplies a stronger counterexample to assuming that order merely
because both events are pending.

**Evidence:** [nine periodic-update controls](evidence/audio-service-periodic-20261212/periodic-update/FINDINGS.md).

## 3. Current Android behavior changes the implementation priorities

The [source contract audit](evidence/audio-service-periodic-20261212/implementation-contract/FINDINGS.md)
checks 20 source/document files at the preceding published commit and preserves
the older audits as historical evidence.

### Internal firmware identifiers are not AACP opcodes

ST5, application events `5`/`9`, policy message `0x10c`, and the selected analytics
records use internal firmware namespaces. The Android header guard and dispatch
do not establish a wire mapping for them. AACP opcode `0x0005` is an ear-detection
request; `0x0009` is a control command. Equal numeric values across these layers
do not supply a new host command.

### Logical-service closure is already handled

The current receiver handles the exact outer type-2/service-4 close request
before sensor delivery and ordinary-message validation, after checking socket
ownership. Retirement clears readiness and pending work. A terminal success
response is captured only for the accepted settings socket, with a bounded
closing path that also closes after a write failure.

The older missing-handler audit remains valid for its stated revision. It no
longer describes the current implementation. This source behavior does not prove
physical Bluetooth ACL loss, automatic reconnection or a receiver audio reset.

### Bounded raw MTIC retention exists; histogram interpretation needs qualification

The existing session already supports optional diagnostic capture, a bounded
memory archive and manual JSON export, including unknown schemas. Capture starts
disabled. Opening its screen or changing its toggle does not itself solicit an
asset. The documentation now records its caps, omission markers and session/token
guards, and separates local validation from accessory acknowledgement.

A current interpretation gap remains: `MticAudioQualityParser` checks the
model/event/firmware/length family but labels selected fields as PLC/GAP without
a collection-mode provenance gate. The earlier firmware evidence demonstrates
alternate values at those same positions in modes 4/5. Family acceptance alone
therefore does not establish histogram meanings for a particular record.

The runtime parser, UI and exporter retain their current labels in this
documentation-only change. Qualifying those interpretations is an implementation
follow-up; the existing raw copies remain useful evidence. No live receipt of
the target audio row is claimed by this audit.

## Remaining boundaries

The connected service path now stops at generic reset `0x1670f6`, followed by
the remaining graph transitions and resource dependencies. The normal periodic
calculation is connected under explicit inputs, but actual source/reference
delivery, scheduling during playback and physical clock response remain open.
ST5 policy `0x10c` consumption and successful START arbitration retain their
earlier boundaries.

The [combined evidence bundle](evidence/audio-service-periodic-20261212/README.md)
contains 15 firmware fixtures and the separate pinned Android source audit.
No app runtime change, hardware measurement or verified playback recovery is
part of this checkpoint.
