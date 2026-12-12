# 9B47 queued workloop delivery after tracker cancellation

## Result

The original clock workloop advances the stored schedule **before** its next
correction method checks the tracker state. A callback delivered after successful
cancel-and-stop or cancel-and-pause therefore still changes the stored time in
the controlled sequence, but its correction method rejects the new `idle` or
`paus` state. It reports `0xe00002c9` and does not submit another PLL trigger in
this local path.

A different result occurs when cancellation fails while the tracker is still
`updt`. Cancellation has already cleared the request words, but has not committed
the requested stopped/paused state. In two ordered fixtures, a subsequently
presented successful interrupt signals the workloop; nominal PLL readback then
makes the zero request complete `updt → runn`. The requested stop/pause is not
retrospectively committed by that completion. The original pending dynamic
configuration path also runs, clears its flag and copies its 24-byte record.

These are **controlled orderings**, not a concurrent scheduler, proof of a real
race, or evidence that this sequence caused the reported audio distortion. The
queue is a recording boundary and its delivery order is selected by the harness.
The production error reporter and optional tracker completion hooks are null in
this package. Claims about continued execution are conditional on those omitted
callbacks returning without changing the state under examination.

## Evidence and identities

The private input is `rkof.bin`, 2,546,848 bytes, SHA-256:

```text
576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd
```

The replay extends the previously published
`audio-lifecycle-20261211/pll/replay_scheduler.py`, pinned by SHA-256:

```text
28329feca1e19826b7e2205c60814984e647738b43af336462c75172e7c18c2d
```

That baseline supplies the installed LRS/tracker object tables and controlled
register, IRQ, lock and timing interfaces. The extension adds the actual tracker
state object, calculator, public cancellation methods and real next-step method.
It no longer substitutes a return at the next-step entry `0x141810`.

The new source verifier checks **27 bounded regions** containing 1,816 bytes,
**22 words**, **24 instruction anchors** and **13 direct branches**. The package
contains **10 passing replay fixtures**: two held-event sequences, six explicit
state probes and two failed-cancellation sequences. It supplies no full firmware,
new device trace or audio measurement.

## 1. The ordering is explicit and includes the original interrupt callback

For each successful-cancellation sequence the harness does the following:

1. Supplies the same installed LRS trigger record as the earlier scheduler
   replay, with software LRS state `2` and tracker state `updt`.
2. Executes original interrupt handler `0x164a14`. It performs its register
   reads, IRQ disable and trigger clear against the controlled interfaces.
3. Executes the original state recheck and callback path at
   `0x164cc8..0x164d16`, changes LRS state to `3`, invokes tracker callback
   `0x14141e`, copies the payload through `0x1413d4`, and signals the event source.
4. Holds that signal at the event-source boundary. No workloop instructions have
   run at this point; the tracker remains `updt`.
5. Executes public `cancelUpdateAndStop` (`0x1302f8`) or
   `cancelUpdateAndPause` (`0x130324`).
6. Explicitly consumes the one recorded signal and invokes original workloop
   callback `0x141446`.

Holding a recorded signal establishes the chosen sequence's software effects.
It does not establish that the real event source retains or schedules that signal
through cancellation, how it coalesces signals, or whether the same order is
reachable under the firmware's synchronization rules.

## 2. State rejection occurs after schedule mutation

Workloop adapter `0x141446` invokes installed tracker slot `+0x10c`, whose method
is `0x141324`. The latter performs these operations in order:

| Source | Operation |
| --- | --- |
| `0x141338..0x141348` | Get the configured interval and add `interval × 1000` to the stored time |
| `0x14135e..0x14136a` | Normalize native-clock wrap and store the updated time at `+0x60/+0x64` |
| `0x14136c..0x14137a` | Compute `+0x68 − +0x6c` and invoke installed next-step slot `+0x104` |
| `0x14181c..0x141832` | Read tracker state and accept only `paup`, `stup` or `updt` |
| `0x141904..0x141918` | Other states produce `0xe00002c9` after diagnostic formatting |
| `0x14137c..0x1413b8` | The workloop reports that error and, if reporting returns, returns zero |

The tested interval is `10`. Because cancellation has zeroed the time pair, the
delivered callback writes native value `10,000`, leaving request and previous-step
words zero. No physical time unit or public control setting is inferred here.

Both successful-cancellation sequences end as follows:

| Public operation after the interrupt | State after cancellation | State after held workloop | Local workloop result |
| --- | --- | --- | --- |
| Cancel update and stop | `idle` | `idle` | Reports `0xe00002c9`; no scheduler submission |
| Cancel update and pause | `paus` | `paus` | Reports `0xe00002c9`; no scheduler submission |

The original ordinary PLL zero request and calculator stop/pause execute during
the successful cancellation, with the setter's status controlled to success.
The later workloop does not read the PLL, call update completion, write trigger
registers or reach the tracker/LRS submission entries. The global reporter is
left null, so the observed workloop return is zero. This is not a guarantee of
the production reporter's behavior.

These fixtures start with a pending dynamic configuration. The successful
cancellation and subsequent rejected workloop leave its flag and active record
unchanged. That is a local observation, not a claim about a subsequent restart's
configuration processing.

## 3. Zero bookkeeping has state-dependent meaning

Six smaller fixtures directly present the workloop callback with the four
scheduling/request words zero. They do not claim that a real interrupt created
those fixtures. LRS state is supplied as `3`; pending configuration is absent.

| Initial tracker state | Next-step behavior | Final tracker state | New trigger |
| --- | --- | --- | --- |
| `idle` | State rejected; error reported | `idle` | None |
| `paus` | State rejected; error reported | `paus` | None |
| `runn` | State rejected; error reported | `runn` | None |
| `updt` | Nominal readback leaves bounded request zero; execute completion | `runn` | None |
| `paup` | Execute completion and deferred actual pause | `paus` | None |
| `stup` | Execute completion and deferred actual stop | `idle` | None |

The accepted states run `0x141810`, including its real cap calculations. The
controlled PLL getter returns exactly `12,288,000`, so the readback deviation is
zero. The zero request takes `0x1418bc..0x141902`, clears the previous step, and
tail-calls installed update-completion slot `+0x68 → 0x13098c`.

The source table contains the exact completion transitions:

```text
updt + ucmp → runn
paup + ucmp → paus
stup + ucmp → idle
```

The completion method also executes the deferred actual pause or stop for the
two pending states. The results are conditional on nominal readback and the
controlled ordinary PLL response. A different readback, populated callbacks or
another state is outside these fixtures.

## 4. Failed cancellation can be followed by completion of the still-updating state

The two final fixtures begin in `updt` with LRS state `2` and a populated pending
dynamic configuration:

| Requested operation | Injected boundary error | Immediate result |
| --- | --- | --- |
| Cancel update and stop | IRQ disable returns `0xe00002d6` | Public cancellation returns the error; tracker stays `updt`; LRS stays `2` |
| Cancel update and pause | Trigger-clear register write returns `0xe00002d6` | The same tracker/LRS state outcome |

In both cases the original cancellation at `0x141048` has already zeroed time,
request and previous-step words. The public preoperation exits on error before
actual stop/pause or the associated state transition. The pending configuration
flag remains set.

The harness then changes the controlled hardware reply to success and explicitly
presents the original interrupt handler. This is **not** a claim that hardware
will generate another interrupt after failed cleanup: in the clear-failure case
IRQ disable may already have succeeded. The presented handler completes the
record and signals the held event; the subsequent workloop takes the accepted
zero-request completion described above.

The final local tracker state is `runn`, rather than the cancelled operation's
intended stopped/paused state. This follows from the actual state remaining
`updt` after the failed request. The final workloop submits no new PLL trigger.
It advances the cleared time pair to `10,000` and leaves request and previous
step zero.

This narrows the interpretation of a possible late completion. Cleared request
words alone do not ensure that a delivered event is rejected: the tracker state
is decisive. It does not show that a real cancellation error is recoverable,
that production code retries one, or that audible playback recovers.

## 5. Pending dynamic configuration is executed, not silently omitted

The initial exploratory replay left tracker `+0x14` zero. The two failure
sequences in this package exercise its set state and the original cleanup route:

1. `_updateComplete` calls installed tracker `+0x6c → 0x130b20`.
2. That method tests pending flag `+0x14` and invokes installed `+0x9c`.
3. The concrete adapter `0x1416fc` dispatches calculator `+0x2c`, whose installed
   entry `0x12cee6` returns zero.
4. Original instructions clear the pending flag and copy **24 bytes** from the
   buffer referenced by tracker `+0x0c` into the buffer at `+0x10`.

The buffer layout is source-backed: bootstrap passes tracker `+0xa8` and
`+0xc0` through the constructors, and base constructor `0x131398` stores those
arguments into `+0x10` and `+0x0c`. The fixture therefore uses those actual
relative layouts. Its active record is `[1000,10,10,122,921,0]`; the pending
record is `[1000,15,10,122,921,0]`. These are explicit synthetic configuration
words, not captured values from a device. The interval stays `10` in both.

The replay asserts that the installed calculator callback executes, the flag
changes from one to zero, and all six words match the pending record afterward.
It does not run the producer or setter that originally queued this configuration.
Other optional tracker completion hooks at `+0x28/+0x30` remain null, as in the
earlier lifecycle replay. No production callback or asynchronous manager
completion is inferred from this local configuration test.

## Reproduction and limits

Source verification requires Python and Capstone 5. Execution additionally
requires Unicorn 2.x and the pinned baseline script. In a repository checkout,
the replay can locate the sibling lifecycle package; otherwise pass `--baseline`:

```sh
python3 verify_source.py --rkof /path/to/private/rkof.bin \
  --out verification.json --proof bounded-proof.txt
python3 replay_late_events.py --rkof /path/to/private/rkof.bin \
  --baseline /path/to/audio-lifecycle-20261211/pll/replay_scheduler.py \
  --out replay-results.json
```

The executable checks normal return at every top-level entry, callback/signal
counts, before/after state and configuration, request zeroing, error reporting,
and the absence of scheduler submission in the delivered-workloop stages.
Original instructions are not patched. Diagnostic-formatting skips are listed
in each receipt; register, IRQ, clock, reader-reference and lock replies remain
controlled boundaries. The selected instruction ordering is synchronous and
does not simulate OS queues, IRQ concurrency, firmware bootstrap, a media host,
radio transport, physical PLL settling or audible output.

The next unresolved question is whether the real event source can preserve and
deliver this already-signalled callback across each cancellation route, including
its queue removal, coalescing and lock rules. Production error/completion callback
effects must be added before treating these ordered local postconditions as the
eventual state of the complete system.
