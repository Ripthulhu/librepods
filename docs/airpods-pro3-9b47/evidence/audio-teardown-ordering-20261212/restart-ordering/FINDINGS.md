# Retained completion versus a newer tracker update

AirPods Pro 3 / **9B47**, **12 December 2026**. This follows the
[local restart package](../../audio-start-targets-20261212/tracker-restart/FINDINGS.md).

## Result and production-ordering limit

**A retained completion can consume bookkeeping belonging to a newer update in
the separately ordered local experiment.** After original stop/reconfiguration/
start, the fixture executes the real `ustr` transition and submits a new
correction before scanning the old completion. The scan can return the tracker
to `runn` while the newer LRS request is still armed in state `2`. A subsequently
presented interrupt completes that LRS request, but its tracker continuation is
then rejected in `runn`.

**This is not established as a production race.** The source-order control is
material: when both installed event sources are already pending before the same
scan, the actual workloop visits the completion source first, consumes the old
event, and only then enters the periodic-update source. The latter runs the real
begin-update wrapper before this control stops at its calculator entry. That
observed order does not produce the separately arranged new-update-before-old-
completion sequence. Real interleaving, alternative callers and live audio
causation remain unproved.

The new-update experiments call original begin-update `0x130850` and next-step
`0x141810` with supplied correction/time inputs. They do not execute the full
periodic PI calculation to derive those inputs. The checked PI integral remains
zero after restart, or `125.25` in the pause/resume control; this package does not
demonstrate integral corruption.

## Input and evidence

Private `rkof.bin`: **2,546,848 bytes**, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code and table addresses are image offsets. Addresses beginning `0x200` or
`0x201` identify supplied RAM objects. The complete image is not included.

The source package pins **324 regions / 8,580 bytes**, **104 words**, **26
instruction anchors** and **471 direct branches**. All **2,114 reached firmware
instruction addresses**, excluding substituted interfaces and deliberate stop
entries, are covered by those ranges and bound to the replay receipt. Region
counts include small helper fragments and are not counts of independent results.

**Seven fixtures pass.** The replay imports the prior tracker-restart script
only after checking its SHA-256, which in turn checks the workloop and scheduler
scripts. The source verifier additionally decodes the real `runn + ustr → updt`
and `updt + ucmp → runn` table entries.

## 1. The old completion outlives stop; the new update changes its context

The fixture presents the original LRS interrupt at `0x164a14`, which copies its
24-byte completion payload through `0x14141e` / `0x1413d4` and sets the first
event source pending. Original cancel-stop then enters `idle`, disables the
sources and clears request words. The established static/dynamic/start sequence
resets the checked PI fields, enters `runn`, and re-enables the pending source.
The same tracker, event objects and copied old payload are used throughout.

Before scanning, the experiment calls:

| Entry | Original operation |
| --- | --- |
| `0x130850`, installed tracker slot `+0x64` | Validates and commits command `ustr`, taking `runn → updt` |
| `0x141810`, installed slot `+0x104` | Applies the real request cap and invokes trigger preparation |
| `0x141154`, installed slot `+0x108` | Builds the new scheduled request using the supplied time and controlled PLL preparation |
| `0x163040`, actual LRS submit | Runs the register/IRQ submission sequence against controlled lower interfaces and enters state `2` |

The selected input is a native correction amount of `275` at native scheduling
value `200000`. These numbers are not ReceiveBuffer milliseconds or a measured
hardware timing profile. Under supplied nominal readback and configuration,
the actual cap selects first step `122`. The original store leaves request
words `+0x60..+0x6c` as `[200000, 0, 275, 122]`. The old completion is still
pending; no fresh completion has been presented.

## 2. Scanning the retained event advances the new request

The scanner clears pending before invoking original callback `0x141446`. Its
continuation `0x141324` advances the **current** schedule by the configured
interval and subtracts the **current** previous-step amount. Thus it offers
remaining correction `153` at scheduling value `210000` to `0x141810`.

The tracker now satisfies that method's `updt` guard. The executed continuation
does not match the retained payload against an update-generation identifier.
This is a statement about the selected route, not a whole-firmware absence claim.

| Selected correction | First step | Old scan's remaining correction | Result before any fresh interrupt |
| ---: | ---: | ---: | --- |
| `275` | `122` | `153` | Attempts another submission; LRS is busy; update completion returns tracker to `runn` |
| `100` | `100` | `0` | Takes the ordinary zero-remaining completion branch and returns tracker to `runn`, without a new submission or error |
| `-275` | `-122` | `-153` | Same busy-submission/error-completion behavior as the positive multi-step case |

For `275`, LRS `+0x2c` is still `2`. The real busy check at
`0x16314c..0x163156` returns **`0xe00002e2`** before further register or IRQ work.
The next-step error branch at `0x141934..0x141954` calls helper `0x1cc70c`, which
invokes installed update-completion slot `+0x68 → 0x13098c`. The actual `ucmp`
transition takes `updt → runn`. The outer workloop reports the busy error through
the original null-reporter path and returns zero, leaving the old event consumed.

At this point the new LRS arm and its stored 64-byte record are unchanged.
Request words are `[210000, 0, 153, 122]`; tracker state is `runn`, LRS state is
`2`, and first-source pending is zero. For correction `100`, the analogous words
are `[210000, 0, 0, 0]`, with the same tracker/LRS state mismatch but no busy error.

The pause/resume case repeats the `275` ordering without reinitializing the PI
integral or counter. It reaches the same mismatch while retaining the supplied
`125.25` / `19`, showing that the observed bookkeeping effect does not require
the preceding PI initialization.

## 3. The later fresh interrupt cannot finish that tracker update

The experiment next supplies fresh clock/capture inputs and invokes the original
interrupt handler for the still-armed request. LRS enters state `3`, the shared
completion payload changes, and the original source becomes pending again.

The following real scan reaches the next-step guard with tracker state `runn`.
It reports **`0xe00002c9`** and consumes the fresh event. It does not read the
PLL, execute update completion, or submit another trigger. In the `275` case,
the schedule advances again to `220000`, while the remaining/previous-step words
stay `153/122` because the state guard precedes those stores.

The supplied PLL readback after the fresh interrupt is `12288000` plus the
selected first step (`122`, `100` or `-122`). It is an independent controlled input,
not an inferred effect of the opaque preparation reply. The rejected late scan
does not read it.

## 4. Ordering controls and the installed workloop limit

Two completed controls produce the expected continued update:

* **Fresh interrupt before the first scan:** the new interrupt overwrites the
  shared completion payload while pending remains one. The one callback then
  sees completed LRS state `3`, advances the current request and successfully
  rearms the next step. Tracker remains `updt`, LRS returns to `2`, and no busy
  error occurs in this scan.
* **Drain the old event before beginning the new update:** the old scan first
  rejects `runn`. Subsequent begin/submit, fresh interrupt and scan continue the
  new correction normally under the same supplied hardware inputs.

The final control uses both sources constructed and attached by original code.
Their actual list order is completion at tracker `+0x268`, followed by periodic
update at tracker `+0x288`. Both are enabled and pending before the same scan.
The original list walker visits:

1. Completion callback `0x141446`: rejects `runn` and consumes the old event.
2. Periodic callback `0x14144e`: sees first-source pending already zero.
3. Installed periodic method `0x1417b0` → wrapper `0x141988` → begin `0x130850`.
4. Calculator entry **`0x1419fc`**, where this control deliberately stops.

No calculator result or completed second callback is supplied. The scanner is
still inside its callback at that terminal boundary. This confirms the order
of these two already-pending sources; it does not prove that every possible
external call, interrupt arrival during a scan, or lifecycle interleaving has
the same order.

## Controls and exclusions

The parent fixture supplies a previously configured tracker, initialized RAM
links and PI history. Original source constructors, workloop attachment, local
lifecycle, state transitions, request caps, scanner, LRS scheduler and IRQ
control flow execute. Clock samples, hardware register accessors, IRQ enable/
disable results, selected lock interfaces and PLL readback remain controlled.

New boundary `0x1622e4` returns opaque prepared address `0x4246e020` and word
`0x00800000`. Those values are not asserted to encode the requested correction.
The code uses them to exercise record construction and busy-state decisions;
no physical PLL update, DMA or radio operation occurs.

The global error reporter and optional tracker callbacks are null. The inherited
diagnostic-only bypasses remain, plus `0x1412ec → 0x1412b0`, which omits formatting
after the actual submission error is saved in `r6` and preserves its return.
No callback, state guard, failure status, request cleanup or scanner behavior is
replaced to obtain the reported outcome.

The separately ordered experiments are local calls with supplied inputs, not a
complete host START sequence or a demonstrated RTOS/IRQ race. Establishing
production reachability, including the actual caller/thread ordering around the
two sources, is required before assigning this mechanism to the reported glitch.

## Reproduction

Requires Python, Capstone for source verification, and Unicorn for execution.
Run without `-O` or `-OO`. Dependencies resolve from the repository evidence
tree; explicit `--restart-baseline`, `--workloop-baseline` and
`--scheduler-baseline` paths are also accepted.

```sh
python verify_source.py --rkof /path/to/rkof.bin \
  --out /tmp/ordering-source.json --proof /tmp/ordering-proof.txt
python replay_restart_ordering.py --rkof /path/to/rkof.bin \
  --out /tmp/ordering-replay.json
```

Publication allowlist: `FINDINGS.md`, `proof-spec.json`, `bounded-proof.txt`,
`verify_source.py`, `verification.json`, `replay_restart_ordering.py`,
`replay-results.json`. Preparation helpers and exploratory outputs are excluded.
