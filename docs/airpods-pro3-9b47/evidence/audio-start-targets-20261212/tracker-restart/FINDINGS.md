# Local tracker restart resets the integral but retains a pending completion

AirPods Pro 3 / **9B47**, **12 December 2026**. This follows the earlier
workloop-queue finding that successful stop disables the source without clearing
its pending byte. It executes the next local reconfiguration/start sequence and
the original scanner, with the same tracker and event-source objects throughout.

## Result and boundary

**A successful local restart can re-enable and deliver the completion retained
across stop. In the tested ordering, its callback is rejected in `runn` and does
not rearm the PLL trigger.** Restart first executes the real PI initializer,
resetting the integral and calculation counter. The rejected completion does not
undo that reset. Pause/resume instead retains those selected PI fields.

This does not join a host START packet to a complete device restart. It starts
with a supplied, previously configured tracker, uses original public APIs in the
order seen in the selected LRS setup branch, and keeps the companion reader and
upper stream managers outside the fixture. No new tracker update is interleaved
before the retained callback. That restriction matters: this is not a claim that
retained work is harmless under every possible later ordering.

## Input and evidence

Private `rkof.bin`: **2,546,848 bytes**, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code/table addresses below are raw image offsets. The `0x200...` and `0x201...`
objects are RAM; the workloop owner is synthetic. Hashes identify the input,
without asserting independent signature verification.

The source verifier pins **247 regions / 6,028 bytes**, 80 words, 19 instruction
anchors and 284 direct branches. Some regions are small executed helper ranges;
the count is not a count of independent discoveries. The replay has **five
ordered fixtures** and imports the prior workloop and scheduler scripts only
after checking their exact hashes.

## 1. Start after stop requires reconfiguration

The installed tracker transition table distinguishes `idle`, `conf`, `redy` and
`runn`. Successful cancel-stop (`0x1302f8`) reaches `idle`. The public start API
alone (`0x1301b4`) is not accepted there: the real state lookup and error path
return **`0xe00002e2`**. Both sources stay disabled, and the PI initializer does
not execute.

The selected source branch of LRS setup explicitly uses this ordering at
`0x13ac4c..0x13ac82`:

| Step | Installed public entry | Local transition |
| --- | --- | --- |
| Supply 48-byte static configuration | `0x1303f0`, callback `0x131060` | `idle → conf` |
| Supply 24-byte dynamic configuration | `0x13041c`, callback `0x130f58` | `conf → redy` |
| Start | `0x1301b4`, preoperation `0x131228` | `redy → runn` |

These tracker configuration callbacks run synchronously through generic command
dispatcher `0x130dac`. Describing `0x1303f0` as an asynchronous queue submission
would be inaccurate. Upper audio work queues are a different boundary.

The static-configuration callback validates the length and required pointers,
calls installed concrete method `0x141698`, then copies the 48-byte record into
the configured destination. Its concrete method uses tracker flag `+0x39` to
avoid repeating initial source/workloop attachment. The fixture supplies this
flag as one because the starting tracker is already configured and updating.
Original ordinary stop does not clear it. The original source constructors,
initializers and attachment execute through the pinned workloop fixture.

The dynamic callback copies the six new words, marks the pending configuration,
and applies it immediately in `conf` through `0x130b20` and the installed
calculator callback. The applied record is `[1000,15,10,122,921,0]`; the previous
record is `[1000,10,10,122,921,0]`. These are supplied native configuration words,
not a captured host control or device profile.

## 2. PI initialization and event enable are separate effects

The start preoperation executes `_performStart` at `0x1414f0`. It clears three
tracker input flags at `+0x104`, `+0xfc` and `+0xd8`, invokes the installed
calculator initialization/start methods, then calls source-enable helper
**`0x14101c`**. Those input flags are distinct from the event wrappers' pending
bytes.

The actual calculator initializer at `0x12ce04` executes its state and
coefficient stores. The synthetic integral **125.25** and counter **19** become
zero. The selected target/reference words `+0x128/+0x12c` and history index `+6`
remain unchanged, as in the earlier isolated lifecycle finding. This is a
specific reset scope; it is not every calculator field or a hardware PLL reset.

Enabling the original source does not clear its pending byte. If pending is one,
the original enable path wakes the attached owner. The two restart fixtures
differ in whether the real scanner already consumed the old wake while the
tracker was stopped. Both produce the same result after start:

| Point | Tracker state | First completion source | Scheduling/request words |
| --- | --- | --- | --- |
| Presented completion interrupt | `updt` | Enabled, pending `1` | Prior request bookkeeping |
| Successful cancel-stop | `idle` | Disabled, pending `1` | All four zero |
| Optional stopped scan | `idle` | Still disabled, pending `1` | All four zero |
| Static and dynamic reconfiguration | `redy` | Still disabled, pending `1` | All four zero |
| Successful start | `runn` | Enabled, pending `1`; owner woken | All four zero |
| Original scan after start | `runn` | Enabled, pending `0` | `[10000,0,0,0]` |

The final scan invokes original callback `0x141446`. Its continuation advances
software schedule bookkeeping by the configured interval before next-step
`0x141810` tests the tracker state. In this ordering, `runn` rejects that
continuation and reports **`0xe00002c9`**. The callback returns zero to the
scanner, so it remains consumed rather than being re-pended.

The scan does not call the PLL getter, update completion, tracker/LRS trigger
submission or register-write boundaries. The initialized integral and counter
remain zero. This demonstrates neither a fresh trigger from this retained event
nor an observed audio-recovery mechanism. The global error reporter is null in
the fixture, so downstream diagnostic policy is outside the result.

## 3. Pause/resume retains the PI state with either tested scan ordering

Two further fixtures present the same interrupt, then execute public
cancel-pause (`0x130324`) and resume (`0x130350`). The source remains enabled.

| Scan ordering | State when pending callback runs | Result |
| --- | --- | --- |
| Scan before resume | `paus` | State error `0xe00002c9`, consumed once |
| Resume before scan | `runn` | Same state error, consumed once |

Resume executes the installed calculator resume no-op; it does not call the PI
initializer. The selected integral remains **125.25** and counter **19**. The
rejected callback submits no new PLL trigger. These are local API orderings;
the mapping of a music application's Pause button to them remains unproved.

## Reproduce and interpret

```sh
python3 verify_source.py --rkof /path/to/rkof.bin \
  --out verification.json --proof bounded-proof.txt
python3 replay_tracker_restart.py --rkof /path/to/rkof.bin \
  --out replay-results.json
```

Under the repository evidence tree the script locates the pinned dependencies.
Otherwise supply `--workloop-baseline` and `--scheduler-baseline` explicitly.
The verifier requires Capstone; execution requires Unicorn, recorded as 2.1.4.

Original code executes configuration validation/copying, state lookup and
transitions, PI initialization, source enable/pending/wake/list logic, the
uncontended RTK scanner, and the retained completion callback. Two diagnostic
regions inside PI initialization and recorded diagnostic-formatting paths are
bypassed. Firmware instructions are not patched.

The initialized starting tracker, old PI values, workloop owner, clock values,
hardware and PLL responses, tracker guard locks, null optional completion hooks
and null global reporter are explicit controls. No RTK thread is launched. Only
the first of the two event sources is signalled; the second is attached and
enabled/disabled but its callback is outside the fixture. Hardware races,
contention, a new update arriving before the scan, full host-to-DSP restart,
physical settling and acoustic output remain unresolved.
