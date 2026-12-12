# 9B47 internal target update: no sync or clock state transition

## Closed result

The installed A2DP stream target method reaches the timing target through
**action-only message handling** in both the A2DP synchronization machine and
the clock manager. Those target messages do not select a new state, run a
pause/resume entry or exit action, or invoke the tracker's enable/disable
implementation in the traced handlers.

This remains true when the target event is injected into the internal pause
states that already appeared in the lifecycle evidence: sync states `19` and
`66`, and clock state `5`, accept the target message while retaining their
current state. A target update therefore does not itself constitute an
internal resume on this route.

The lower installed route stores the target in `HeadsetLRSClientManager`,
property `0x207`, field `+0x1c8`. The configured source-tracker getter reads
that field, converts it back to milliseconds, and supplies the calculator's
target argument. The calculator's changed-target branch updates its target
field without clearing its integral or history, consistent with the earlier
[receiver analysis](../../audio/receiver/FINDINGS.md).

**This is an internal API closure.** This package does not connect a host
ReceiveBuffer write, a Game Mode control, an AVDTP Start/Suspend packet, or a
player's pause button to that API. The earlier
[ReceiveBuffer parser proof](../../protocol-audit-20261211/receive-buffer/FINDINGS.md)
and the target route proved here remain separate at their unresolved ingress
boundary.

## Source pin and address convention

Earbud 9B47 `rkof.bin`: **2,546,848 bytes**, SHA-256
`576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.
Code and table addresses are offsets in that private image. Addresses beginning
`0x200...` or `0x201...` identify runtime RAM objects. The source pin identifies
the analyzed file; it does not verify an Apple signature.

This package contains bounded excerpts, verification code and synthetic
offline replays. It does not contain complete firmware, device traffic or
an acoustic measurement.

## 1. Stream target gate and message construction

The installed A2DP stream table at `0x237d6c` binds virtual slot `+0x4c` to
`0x103b22` through word `0x237db8 = 0x103b23`. The low bit in the stored pointer
selects Thumb execution.

The method has two gates:

1. If stream field `+0x48` is null, it returns without posting a target message.
2. Otherwise it calls stream virtual `+0xc4`. The installed word
   `0x237e30 = 0x103f85` selects a test of stream pointer field `+0xe0`.
   A non-null `+0xe0` also causes the target method to return.

For a present sync object and a null `+0xe0`, the instructions at
`0x103b38..0x103b46` multiply the supplied target by **1,000** and tail-call
`0x10272c` on the sync object. That setter allocates a message, stores halfword
**`0x111`** at message `+4`, stores the scaled target at `+8`, and queues it.
The successful-allocation path is the path replayed here. Allocation-failure
behavior is outside this package's result.

The target API itself contains no 15–1000 range check. The replay uses `15`,
`150` and `1000` as useful examples; it does not assert that every caller of
this internal virtual method is governed by the host parser's validation.

## 2. Target messages leave the state unchanged

Message adapter `0x807d4` selects the byte at message `+4`. Thus message
`0x111` is sync event `0x11`, and message `0x103` is clock event `3`.
These are internal message numbers, not AACP opcodes.

The state engine at `0x7efee` searches a state's three-byte rows and then its
parents. Its row fields are `(action, event, destination)`. At
`0x7f0d0..0x7f10a`, a destination of `0xff` skips the transition routine and
invokes the selected action directly. No entry or exit action is performed
by that branch. Both installed descriptors have zero guarded-transition
records for the examined tables.

There is a separate optional engine callback at object `+8` (engine `+4`).
The engine can invoke it before a handled action at `0x7f0ac..0x7f0ce`, and
for an unhandled event at `0x7f11a..0x7f136`. The fixtures explicitly set that
callback to null. The result establishes the selected transition rows and
actions; production side effects of that optional callback are not replayed.

| Machine | State declaring the target row | Row | States inheriting or declaring that handler | Result |
| --- | ---: | --- | --- | --- |
| A2DP sync | `18` | `(4, 17, 255)` | `18–34` | Post clock message `0x103`; keep current sync state |
| A2DP sync | `57` | `(4, 17, 255)` | `57–81` | Same action and unchanged sync state |
| Clock manager | `1` | `(3, 3, 255)` | `1–6` | Call target implementation; keep current clock state |

The verifier decodes all **148** sync records and all **9** clock records.
The replay executes the original adapter and hierarchical state engine from
each synthetic starting state. It records **42** handled sync states and
**6** handled clock states, exactly matching the table inheritance above.
Every other tested starting state returns unhandled for this target event;
its current state also remains unchanged.

Sync action `4` resolves through table entry `0x114810` to `0x114bc2`. It
loads the target from message `+8` and calls clock-manager virtual `+0x24`.
The installed target is `0xfe2ec`, which constructs clock message `0x103`
with the same value at `+8`.

Clock action `3` resolves through byte table entry `0x113aa9` to `0x113b78`.
It loads the implementation pointer at manager `+0x40`, the saved handle at
`+0x44`, and the target at message `+8`, then calls implementation virtual
`+0x18`. Word `0x238b60` binds that slot to **`0x10afa8`**.

The internal pause states identified in the
[stream lifecycle package](../../audio-lifecycle-20261211/stream/FINDINGS.md)
are useful controls: a target message in sync state `19` or `66` does not run
their resume exit actions, and a target in clock state `5` does not take
resume event `8` or disable event `1`. This result concerns handling of this
one message. It does not prevent an independent lifecycle message from
arriving before or after it.

## 3. Installed lower route stores property `0x207`

The next boundary is concretely bound:

| Stage | Exact route |
| --- | --- |
| Clock implementation | `0x10afa8`, target argument in `r2` |
| Sequence object | RAM `0x20076388`, installed vtable `0x23c198` |
| Sequence virtual slot | `+0x148`, word `0x23c2e0 = 0x1347b1` |
| Formatter | `0x1347b0`, four-byte property payload containing the target |
| Component/property | `lrsM` (`0x6c72734d`), property **`0x207`** |
| LRS owner | RAM `0x20081e50`, installed vtable `0x23e1fc` |
| LRS property setter | Virtual `+0x4c`, word `0x23e248 = 0x12c201` |
| Target switch branch | Entry `0x12c242` resolves to `0x12c5bc` |
| Target store | `0x12c5f0` writes the supplied value to LRS `+0x1c8` |

The LRS/sequence object identities and bootstrap bindings are independently
documented in the
[tracker selector package](../../protocol-followup-20261211/tracker-selector/FINDINGS.md).
The slot numbers in this table are receiver-specific; identical offsets on
different classes must not be interchanged.

The lower-chain replay executes the real clock action, implementation,
sequence formatter, LRS property switch and target store. It substitutes
only graph component lookup and logging helpers. The graph substitution
checks the actual component, property, payload length and value before
tail-dispatching to the installed LRS property setter.

The replay stops at **`0x12c5f6`**, immediately after the field is stored and
before the generic property-bookkeeping call. Consequently it proves that
the selected route reaches and performs the target store; it does not claim
to emulate all later property bookkeeping or observers.

## 4. The source tracker reads the target through a configured callback

Getter **`0x13b486`** reads LRS `+0x1c8`, performs unsigned division by
**1,000**, and writes the result to the supplied output pointer. The target
is retained in microseconds at the LRS field and consumed in milliseconds
at this calculator boundary. No lifecycle operation appears in the getter.

Setup `0x13aaa0` builds the source tracker's 48-byte static configuration at
stack `+0x78`. The record carries callback `0x13b487` at record `+0x18` and
the LRS object at record `+0x1c`; the exact stores are at `0x13ab3c` and
`0x13ab0a`. The source-tracker branch sends this record through virtual
`+0x3c` at `0x13ac4c..0x13ac58`.

The installed static-config method `0x1303f0` queues callback `0x131060`.
On that callback's accepted path, the configuration is copied to the
destination stored at tracker `+0x18`. Bootstrap and the base constructor
bind that destination to tracker `+0x78`. The target callback and context
therefore become tracker **`+0x90`** and **`+0x94`**.

The update code reads those two fields at `0x141a6a` and `0x141a76`, and
invokes the callback at `0x141a7c` with an output word at stack `+0x54`.
It later loads that word into `r3` at `0x141afa` and calls the calculator's
virtual `+0x30` at `0x141b10`.

Calculator RAM `0x200771b0` is installed with vtable `0x23ea68`, saved at
bootstrap stack `+0x38`, and bound to LRS `+0x240`. That pointer becomes
source static-config `+4`, hence tracker `+0x7c`. The actual virtual `+0x30`
is wrapper `0x12ccb8`; its `+0x38` call reaches **`0x12cef4`**. The wrapper
preserves the target argument, and `0x12cf0c` saves that `r3` argument for
the target conversion at `0x12cfce`.

This is a source-backed connection between the LRS property and the
calculator input. The replay does not execute setup, the entire tracker
update and the entire calculator in one continuous run.

## 5. The changed-target branch preserves existing calculator memory

At `0x12cfce..0x12cfd4`, the supplied milliseconds become
`target_ms × 3 × 4096`, or **12,288 ticks per millisecond**. If the stored
target differs, the branch logs the change and writes the new target at
calculator `+0x128`.

Three original-instruction branch replays use new targets of `15`, `150`
and `1000` ms and an old target of `99` ms. The checked object range is
`+0x120..+0x173`: all bytes remain identical except the four-byte target
field at `+0x128`. That checked range includes the calculation counter at
`+0x124`, the history-related words starting at `+0x138`, and the integral
at `+0x168`.

The range is seeded with distinct synthetic bytes to detect unintended
writes; it is not a valid complete PI-controller state. Execution stops at
`0x12d000`, before later update work. A normal complete calculation can
still advance history and integrate new error. The result is specifically
that **the changed-target branch does not clear those fields**; it is not
a claim that all subsequent calculations leave them unchanged.

## 6. Reproduction and limits

`verify_target_update.py` uses only Python's standard library. It checks the
whole-image identity, selected code/data hashes, literal and installed
binding words, direct branch targets, target action-table entries, and all
state ancestry relevant to these target events. Run with a local copy of
the pinned image:

```sh
python3 verify_target_update.py --rkof /path/to/rkof.bin --out verification.json
python3 replay_target_update.py --rkof /path/to/rkof.bin --out replay-results.json
```

The second command requires Unicorn; the recorded run used version `2.1.4`.
Its 171 cases comprise five stream-gate/value cases, 157 original
state-engine cases, three lower-chain stores, three subsequent getter calls,
and three isolated calculator target branches. Message allocation succeeds
in the fixture. The queue records messages without scheduling them; clock
implementation is a recording success stub during the state-engine sweep
and real code during the separate lower-chain cases. Unexpected entry to
the known clock pause, resume, enable or disable implementations, or to
the state-transition routine, fails the replay.

Remaining gaps are explicit:

- The host ReceiveBuffer setter at `0xa2cc0` has not been connected here to
  stream virtual `+0x4c`. This package does not identify a Game Mode write
  as its producer.
- Actual AVDTP Start/Suspend/Close/Abort ingress and ordinary player-pause
  behavior remain unassigned to the internal stream/sync events.
- Synthetic starting states demonstrate table behavior, not production
  reachability or the order of independently queued messages. The optional
  state-engine callback is null in the fixtures; its production side effects
  remain outside the replay.
- The lower-chain run stops before generic property bookkeeping; allocation
  failures and all property error paths are not exercised.
- No result establishes physical buffer depth, end-to-end delay, audible
  stability, convergence, or a hardware-tested recovery procedure.
