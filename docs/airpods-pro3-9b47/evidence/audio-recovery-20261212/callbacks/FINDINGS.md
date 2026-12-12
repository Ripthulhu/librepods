# Installed reporter and disable-completion continuation

## Result and scope

This **12 December 2026** pass closes two callback boundaries left open in the
11 December lifecycle evidence. It uses the same private AirPods Pro 3 / 9B47
RKOF image: 2,546,848 bytes, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.

The installed error reporter is a **circular crash-log recorder**. The selected
callback records source, source line, error value and timestamp, then returns
zero. It does not retry the tracker or reset the PLL in that callback.

The actual installed disable-completion callback preserves the previously
observed distinction between cancellation and upper-layer completion. In the
controlled source-path failure sequence, it counts both component callbacks,
queues a success-valued completion message, and allows the clock-manager
completion action to publish its notification even while the underlying
tracker remains `updt` with its four scheduling words cleared.

This is stronger than the previous null-callback fixture, but remains bounded.
The asynchronous queue is recorded and delivery is driven explicitly.
Hardware, a full bootstrap, the full state engine and notification subscribers
do not run. The result does not show that the injected error occurred on the
user's hardware or exclude later recovery outside the examined continuation.

## 1. The installed reporter records errors instead of repairing the tracker

Dispatcher `0x132d10` loads the object pointer from RAM
`0x20116a70 + 0x14`, obtains a timestamp, and invokes that object's slot `+8`.
Bootstrap now closes the pointer that the previous fixture left null:

| Binding | Source |
| --- | --- |
| Error-log owner base, RAM `0x20115ef0` | Literal `0x1d536c`, loaded at `0x1d5326` and saved in stack `+0xa0` at `0x1d5332` |
| Ring buffer, RAM `0x20075e58`; capacity 20 | `0x1d5324..0x1d5336`: capacity `0x14`, pointer store, counter zero |
| Reporter object, owner `+0x20` = RAM `0x20115f10` | `0x1d53a0..0x1d53ae` installs its table and stores its address to reporter global `+0x14` |
| Reporter vtable `0x23ec3c` | Bootstrap literal `0x1d5540 = 0x23ec34`, plus eight |
| Reporter vtable `+8` -> `0x128629` Thumb | Word at `0x23ec44` |

The complete bounded method at `0x128628` atomically increments object `+0xc`,
selects `old_count % capacity`, and writes a **48-byte** record: source line at
`+0`, error at `+4`, timestamp words at `+8/+0xc`, and at most 31 source-name
bytes plus terminator at `+0x10`. It returns zero through `0x1cc75c`.

Its only direct call is the string formatter at `0x1a1d1e`. No tracker/PLL
recovery dispatch exists in this selected callback. This is not a claim that
every crash-log consumer is inert or the pointer can never be replaced.

The direct reporter replay starts count 19 and submits three reports. Original
atomic/ring instructions write slots **19, 0, 1** and leave count 22.
Timestamp acquisition and exact `%s` formatting are controlled; object/vtable
selection, arithmetic, field writes and return are original instructions.

## 2. Completion accounting is not cancellation-status accounting

The normal source-path setup provides a count pointer through
`0x13c2c0 -> 0x1345d8`, pointing to RAM `0x20118154 + 0x28`. After two source
components are successfully configured/started, `0x13ad4c..0x13ad7a` writes
**2** through that pointer. This explains the two callbacks expected by the
source-path disable fixture.

Bootstrap installs singleton `+0x20 = 0x12d64d` (per-component completion) and
`+8 = 0x10b1f5` (forwarded clock completion). The guard and stores are pinned
at `0x1104ec..0x1104f8` and `0x1105fc..0x110628`. A replay also executes both
bounded callback-installation fragments with source-proven predecessor
register/stack values and checks the resulting pointers.

LRS disable calls `0x13b3e4` for the companion reader and source tracker. This
helper reads the old object state, invokes `cancelUpdateAndStop`, reports a
nonzero result, then reaches the payload completion callback if present. It
marks payload byte `+8` completed. The callback receives context, object and
old state, **not the cancellation error as a status argument**.

For request types zero or one, `0x12d64c` decrements the stored component
count. At zero it calls singleton `+8` with **`r0 = 0`** and the current handle
in `r1`. The zero value at `0x12d68c` is set locally, not inherited from the
cancellation result. Unexpected types, an already-zero count and type-two
behavior are separate paths outside the source-path sequences here.

## 3. Installed completion messages reach the clock notification boundary

Callback `0x10b1f4` requires an active clock-manager pointer at
`0x20114cb8 + 0x10` and a zero first argument. With successful allocation it
builds internal **`0x105`**, handle at `+6`, zero status at `+8`, and queues it
to clock manager RAM `0x200742e8`. These are internal messages, not AACP.

| State/event | Selected route |
| --- | --- |
| Active state `4` or paused state `5`, disable event `1` | Action `9`, then state `6` |
| State `6` inherits parent `1`; parent handles event `5` | Action `6`, no state replacement |
| Action `6`, `0x113b0e` | Require matching backend handle and zero status; queue `0x109` |
| State `6`, event `9` | Action `12`, then state `0` |
| Action `12`, `0x113aea` | Reach notification API `0xfe334` with code `7` and saved request generation |

The verifier checks action-table targets and selected state/transition records.
The notification API's original code places the notification in namespace
`0x4354`. The replay records that API's entry arguments and returns success
there; its subscriber dispatch is not executed.

The subsequent state-zero entry action `19`, `0x113ad6..0x113aea`, writes
`0xffff` to clock-manager backend handle `+0x44`. If callback register `r3`
is not `0xff`, it also reaches notification code `6`. This body has no
tracker/PLL repair dispatch. Its state-engine callback arguments and timing
are not replayed; this static observation is separate from the two-stage
controlled completion replay.

The two queued stages are delivered manually: `0x105` to original action `6`,
then `0x109` to original action `12`. This checks the selected actions and
arguments without executing the OS/state engine or establishing all possible
asynchronous interleavings.

## 4. Controlled success and cancellation-error comparison

Both sequences begin with source tracker `updt`, request type zero, component
count two, nonzero PI state and pending-update words. The companion reader
returns success. The only difference is the controlled scheduler-cancel result.

| Observation | Cancel succeeds | Cancel returns `0xe00002bc` |
| --- | --- | --- |
| Actual tracker stop | Runs | Skipped |
| Tracker final local state | `idle` | `updt` |
| Pending words `+0x60/+0x64/+0x68/+0x6c` | Zero | Zero |
| PI integral | Retained | Retained |
| Scaled residual | Cleared | Retained |
| Crash-log records | None | `Tracker.cpp:896` and `HeadsetLRSClientManager.cpp:499`, both holding the injected error |
| Completion count | `2 -> 1 -> 0` | `2 -> 1 -> 0` |
| Queued completion | `0x105`, status zero | `0x105`, status zero |
| Outer request type / owner path | `4` / `0` | `4` / `0` |
| Driven clock continuation | `0x109`, notification code `7` | `0x109`, notification code `7` |

The failure sequence never reaches actual stop or PI initialization, and these
installed callbacks do not repair its local state before the notification
boundary. A "disable completed" notification therefore cannot establish that
the lower cancellation operation succeeded.

## 5. Reproduction and exact boundaries

The package verifies **37 code regions and 16 data regions**, totaling
**1,672 selected bytes**, plus 21 literal words, five clock states and four
action-table entries. These are bounded source ranges, not whole-firmware
coverage. Four controlled sequences pass:

1. Bootstrap callback-installation fragments.
2. Installed reporter ring wrap.
3. Source disable through installed callbacks with cancellation success.
4. The same source disable with an injected cancellation error.

Use the pinned private input and the preceding published lifecycle scripts:

```sh
python3 verify_source.py --rkof /path/to/private/rkof.bin \
  --lifecycle-dir ../../audio-lifecycle-20261211/tracker
python3 replay_recovery_callbacks.py --rkof /path/to/private/rkof.bin \
  --lifecycle-dir ../../audio-lifecycle-20261211/tracker \
  --out /tmp/recovery-callbacks-replay.json
```

The verifier uses the Python standard library. The replay needs Unicorn 2.x
and imports `replay_lifecycle.py` and `replay_routing.py` from that preceding
package. Their SHA-256 identities are recorded in `proof-spec.json` and checked
before replay. Recorded execution used Unicorn 2.1.4.

Inherited controls remain: locks, history timestamps, reader references,
companion-reader success, ordinary PLL result, scheduler-cancellation result,
graph component lookup and the LRS raw-register helper. Earlier diagnostic
formatting skips remain. This extension also skips diagnostic formatting at
`0x12d658..0x12d670`, controls `%s` formatting at `0x1a1d1e`, supplies successful
message allocations, records queue calls and stops subscriber processing at
`0xfe334`. The registered reporter and per-component disable callback are
**installed concrete implementations**, no longer null callbacks. No input
firmware instructions are patched.

The setup sequence itself is not executed. Component count two is seeded from
the proven successful setup path. The whole reader implementation and real LRS
cancel routine are also not executed in these new sequences; the previous
lifecycle package owns the concrete cancellation evidence. Here the actual
tracker calls the explicitly controlled scheduler-cancel boundary.

Only publish: `FINDINGS.md`, `bounded-proof.txt`, `proof-spec.json`,
`verify_source.py`, `verification.json`, `replay_recovery_callbacks.py` and
`replay-results.json`. Exclude scratch inspectors/generators, full firmware,
source captures and unrelated files. No device requests were sent and no
runtime application code was changed.

The remaining question is what subsequent subscribers, already-queued events
and real hardware do after this notification. This package closes installed
local callback behavior; it does not establish a measured cause or a recovery
procedure for distorted audio.
