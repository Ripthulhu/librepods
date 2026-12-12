# Installed clock-tracker lifecycle, PI retention, and disable failure

## Scope and input

This continues the installed-source-tracker and selector proofs from the prior
`protocol-followup-20261211/tracker` and `tracker-selector` bundles. It adds the
public lifecycle wrappers, their actual state table, the pause/resume/disable
property routes, and the behavior after an injected cancellation failure.

Input: AirPods Pro 3 / 9B47 earbud `rkof.bin`, 2,546,848 bytes, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code/table addresses below are raw image offsets. Addresses beginning `0x200`
or `0x201` describe RAM. No device commands or firmware patches were used.

The strongest correction is that **pause, resume, start, stop, and disable do
not have one uniform reset behavior**. Some state transitions only rescind a
pending operation. Ordinary stop clears a scaled-residual field but retains
the integral. Disable uses a cancellation operation, and its outer handler
can continue after that cancellation fails.

## 1. Installed interface to LRS lifecycle properties

The previous selector proof binds `lrsM` (`0x6c72734d`) to
`HeadsetLRSClientManager`, RAM `0x20081e50`, vtable `0x23e1fc`. Its source tracker
at owner `+0x23c` is RAM `0x20076f00`, vtable `0x23f3a8`. Bootstrap installs that
source pointer at `0x1d7612..0x1d7614` from the saved tracker constructed at
`0x1d58a4..0x1d5914`.

The clock interface stores its request type at `0x20118154 + 0x18`.
Request type zero selects path one; type one selects path two. Type two uses
different sequence methods and is outside this source-path lifecycle claim.

| Interface operation | API and sequence slot | LRS property and formatted payload | Installed handler |
|---|---|---|---|
| Enable callback `0x10b024`, record byte `+0x10 == 1` | `0x13c2c0`, sequence `+0x134` | `0x200`, setup record already closed in the previous selector proof | `0x13aaa0`, source config then tracker start |
| Disable wrapper `0x10af84` queues the same callback with record byte `+0x10 == 0` | `0x13c328`, sequence `+0x138`, formatter `0x134640` | `0x201`, 16 bytes: callback `+0`, context `+4`, completion byte `+8`, path `u32 +0xc` | `0x13ae04`, cancel-update-and-stop |
| Pause interface `0x10ae1c` | `0x13c380`, sequence `+0x13c`, formatter `0x13469c` | `0x202`, 16 bytes: zero callback/context, zero completion byte `+8`, path `u32 +0xc` | `0x13aea8`, tracker pause |
| Resume interface `0x10ae9c` | `0x13c3d0`, sequence `+0x140`, formatter `0x1346f8` | `0x203`, 8 bytes: zero completion byte `+0`, path `u32 +4` | `0x13af68`, tracker resume |

Only the named byte is initialized in the completion-byte words; their
remaining padding bytes should not be given protocol meaning.

Property method `0x12c200` indexes the halfword branch table by
`property - 0x1f4`. The property `0x201/0x202/0x203` entries at
`0x12c236/0x12c238/0x12c23a` select virtual slots `+0xa8/+0xac/+0xb0`, whose
installed pointers are `0x13ae05/0x13aea9/0x13af69` respectively.

The LRS handlers select their active objects using **stored owner `+0x258`**.
For source path one, the companion reader is owner `+0x230` and the source
tracker is owner `+0x23c`. Pause invokes the reader first, then tracker slot
`+0x1c`. Resume invokes both objects' slot `+0x28`. Disable invokes helper
`0x13b3e4` for both objects; its `0x1cefea` dispatch selects slot `+0x20`,
**cancelUpdateAndStop**, rather than the ordinary stop wrapper at slot `+0x18`.

These are internal APIs/properties. They are not new externally writable AAP
opcodes. The source-path routing fixtures require the consistent stored state
request-type zero / owner path one. The sibling stream-lifecycle proof owns
the stream-manager callers above these interface methods.

## 2. State-dependent meaning of the public methods

The installed public entries are:

| Tracker slot | Entry | Command FourCC | Preoperation callback |
|---|---:|---|---:|
| `+0x14` | `0x1301b4` | `strt` | `0x131228` |
| `+0x18` | `0x1301dc` | `stop` | `0x1311fc` |
| `+0x1c` | `0x130274` | `paus` | `0x1311cc` |
| `+0x20` | `0x1302f8` | `ucls` | `0x131198` |
| `+0x24` | `0x130324` | `uclp` | `0x131164` |
| `+0x28` | `0x130350` | `resm` | `0x131148` |

The generic dispatcher `0x130dac` validates the command against the current
state, runs its preoperation callback, runs an optional operation, and only
then commits the transition through `0x130cea`. A nonzero callback/operation
result prevents that transition.

The final state-object vtable is `0x240e44`; lookup slot `+0x10` points to
`0x13134c`. It scans ten fixed records starting at `0x23ec50`, stride `0x90`.
Those records contain **59 accepted transitions**, not a guessed state model.
The complete table is preserved as data in `bounded-proof.txt` and checked
against an explicit expected table in `verify_source.py`.

The transitions most relevant to interruption and recovery are:

| Current state | Command | Next state | Actual local work before transition |
|---|---|---|---|
| `redy` | `strt` | `runn` | `_performStart`, including PI initialization |
| `runn` | `paus` | `paus` | Ordinary PLL-zero request, then PI pause no-op |
| `paus` | `resm` | `runn` | PI resume no-op; no local PLL request |
| `updt` | `paus` | `paup` | Save completion callback/context; defer actual pause |
| `paup` | `resm` | `updt` | Rescind the pending pause; **skip** actual resume |
| `paup` | `ucmp` | `paus` | Transition, then actual pause in `_updateComplete` |
| `updt` | `stop` | `stup` | Save completion callback/context; defer actual stop |
| `stup` | `strt` | `updt` | Rescind the pending stop; **skip** actual start and PI initialization |
| `stup` | `ucmp` | `idle` | Transition, then actual stop in `_updateComplete` |
| `updt`, `paup`, or `stup` | `ucls` | `idle` on success | Cancel pending update, then actual stop |
| `updt` or `paup` | `uclp` | `paus` on success | Cancel pending update, then actual pause |

In particular, `stup + strt` does not follow the same implementation as
`redy + strt`. This does not establish that every host start request can reach
the former combination; upstream configuration operations impose their own
conditions.

`_updateComplete` at `0x13098c` remembers the old state, applies pending dynamic
configuration, commits `ucmp`, and then performs the deferred stop for old
`stup` or deferred pause for old `paup`. Its optional update callback runs
before that deferred operation; a stored completion callback can run after it.
The lifecycle replay uses null callbacks and no pending dynamic configuration.

## 3. Exact calculator and clock effects

The calculator vtable is `0x23ea68`. The source tracker holds that calculator
at `+0x7c`. The original instruction fixtures seed a nonzero integral,
calculation counter, history index, target-area words, and scaled residual so
that retention is observable rather than inferred from initially zero RAM.

| Actual implementation | Memory/clock effects in the traced local path |
|---|---|
| Start `0x1414f0` | Clears tracker bytes `+0x104/+0xfc/+0xd8`; binds the tracker at calculator `+0x10`; calculator start reaches `0x12ce04`, clears integral `+0x168`, output `+0x16c`, counter `+0x124`, and intermediate words `+0x140/+0x144/+0x158/+0x15c`; recomputes coefficients; starts reader references |
| Stop `0x141588` | Requests ordinary zero adjustment via tracker `+0xf0`; calculator `0x12ced4` clears **only `+0x170`**; stops reader references; the outer stop wrapper's static/dynamic cleanup implementations return zero |
| Pause `0x141614` | Requests the same ordinary zero adjustment; calculator `0x12cede` is a return-zero no-op; no reader-stop-reference call in this implementation |
| Resume `0x131f80` | Dispatches calculator `+0x28` to `0x12cee2`, a return-zero no-op |

**Calculator `+0x170` is the scaled residual, not an owner pointer.** Its writer
at `0x12d142..0x12d156` divides the residual by the float literal at `0x12d184`,
approximately `12.288`, then stores it at `+0x170`. The owner pointer is
calculator `+0x10`, written by `0x12cc92`.

Stop, pause, and resume retain integral `+0x168`, history index `+6`, and the
target-area words examined here. Start clears the integral but does not
recreate the constructor's virgin-history sentinel at `+6`, nor does its
initializer clear `+0x170`. These are concrete distinctions from a full
reconstruction of the calculator.

The zero adapter is `0x132060`: load tracker `+0x21c`, load floating-point
zero, tail-call `0x162034`. It is an ordinary PLL-adjustment request and is
distinct from PLL reset `0x161f08`. The sibling PLL proof owns the backend
meaning and hardware error behavior. A requested zero is not proof that the
physical clock has been restored.

## 4. Failure propagation is different for pause/stop and disable

### Ordinary zero-adjustment failure

Both `_performStop` and `_performPause` check the result of the ordinary PLL
zero request. A nonzero result follows diagnostic-formatting branches
`0x1415b6..0x1415c8` or `0x141644..0x141658`, then continues into the calculator
stop/pause method. Those methods return zero, so the public operation can still
finish with success and commit `idle` or `paus`.

The replay injects `0xe00002bc` at the ordinary PLL boundary. It observes the
diagnostic branch and the subsequent successful state transition, with the
integral retained. It does not assert that a real PLL failure occurred.

### Cancellation failure and apparent outer disable completion

Cancellation `0x141048` unconditionally zeroes tracker scheduling words
`+0x60/+0x64/+0x68/+0x6c` **before** checking the scheduler and invoking cancel.
Tracker slot `+0xd0` at `0x131fdc` is a predicate testing whether the scheduler's
byte `+0x2c` is two; it is not a reset. If active, slot `+0xd8` reaches
`0x162850`.

The public `cancelUpdateAndStop` replay injects a nonzero scheduler result.
The generic dispatcher reports the error and returns it without executing
actual stop or changing tracker state. From an initial `updt`, the resulting
local state is therefore **still `updt`, with all four scheduling words
already zero**. This path retains the integral and scaled residual.

The enclosing disable path adds a further distinction:

1. `0x13b3e4` invokes cancel-update-and-stop. On failure it calls the error
   reporter, then continues to its completion-callback handling.
2. `0x13ae04` ignores the helper result and proceeds to clear owner `+0x258`
   and activity byte `+0x200`.
3. The shared clock callback sets stored request type to four at `0x10b14e`
   and returns zero.

The fourth interface-routing fixture executes that bounded failure path.
It ends with request type four, owner path zero, and public return zero,
while the tracker remains `updt` with cleared scheduling words. Both actual
error-reporter calls execute with the installed global reporter pointer set
to null; only subsequent diagnostic formatting is skipped. The continuation
claim is conditional on error reporting returning normally.

There is an additional completion boundary: the routing fixtures leave the
per-object completion callback at global `+0x20` null. Bootstrap instead
installs `0x12d64d` at `0x110616..0x110622`. For request types zero/one,
`0x12d64c` decrements global `+0x28`; when that counter reaches zero it can
invoke global `+8`, initialized to `0x10b1f5`. That callback path and subsequent
asynchronous manager handling are not replayed here. The documented direct
state writes describe the disable handler if callbacks return normally;
they do not describe all effects of a complete installed completion cycle.

This identifies a specific internal-state divergence to instrument during
recovery experiments. It is not proof of the user's audio fault, a frequency
of occurrence, or justification for an automatic stop/restart workaround.

## 5. Verification and reproduction

`verify_source.py` checks the image pin, 72 bounded code/data regions, 51
literal/virtual-table words, four property branch targets, and all 59 state
transitions. Its proof renderer rejects incomplete instruction boundaries
and renders the transition table as data, not code.

`replay_lifecycle.py` executes original Thumb instructions for:

- All 59 accepted state-table edges and ten rejected-command fixtures.
- Twelve lifecycle sequences: ready start; ordinary and pending pause/resume;
  deferred pause completion; pending stop/start; deferred stop completion;
  ordinary stop; cancel-stop and cancel-pause; PLL failures during ordinary
  pause/stop; and cancellation failure during cancel-stop.

`replay_routing.py` adds four original interface/API/formatter/property/LRS
fixtures: normal pause/resume, pending pause/resume, disable during update,
and disable with cancellation failure.

Both replay programs execute the installed tracker/calculator methods and
the actual lookup/transition/history logic. No firmware instructions are
patched. The controlled boundaries are lock acquisition, history timestamps,
reader reference operations, ordinary PLL result, and scheduler-cancel result.
Routing additionally substitutes graph name lookup, companion-reader success,
and the LRS hardware-register helper `0x13b2e4`. That helper writes raw
`0x42034004 <- 2` and `0x42034008 <- 0`; this bundle does not assign those
registers a hardware meaning. Routing uses a null per-object completion
callback in place of the installed callback described above. Source-proven object pointers
and state fixtures are populated directly rather than running full bootstrap.
Logging formatting is skipped at documented addresses; coefficient arithmetic
and state writes remain original instructions. There is no concurrent IRQ,
radio, DMA, decoder, media host, or physical PLL in these fixtures.

With Capstone and Unicorn importable:

```sh
python3 verify_source.py --rkof /path/to/rkof.bin --proof bounded-proof.txt --output source-verification.json
python3 replay_lifecycle.py --rkof /path/to/rkof.bin --output replay-lifecycle.json
python3 replay_routing.py --rkof /path/to/rkof.bin --output replay-routing.json
```

The JSON results retain per-call before/after state and the visited operations.
The image pin is an input identifier, not Apple signature validation. The
bounded excerpts and reproducible scripts are the deliverable; the full
firmware image is not included.
