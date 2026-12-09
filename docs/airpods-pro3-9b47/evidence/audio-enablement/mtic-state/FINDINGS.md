# Native MTIC logger state and export eligibility — AirPods Pro 3 / 9B47

## Result

The native metrics parent has an **initialization-complete guard**, a queue, and
separate transport/export eligibility checks. The inspected parent enqueue and
export paths do **not** contain an additional host subscription bit. This is a
bounded result: the audio producer has an earlier gate, investigated separately,
and the absence of an audio row does not establish that this earlier gate passed.

The internal event reached by a host MTIC solicitation is a **state-dependent
request to reconsider already queued metrics**. It does not construct an audio
report, set the parent's initialization flag, or enable the upstream producer.
Successful enqueue already posts another event with the same queue-check effect
in the applicable state.

No device command was sent and no firmware was executed for this work.

## Source identity and address conventions

This package inspects the supplied 9B47 `rkof.bin`:

- Length: `2,546,848` bytes.
- SHA-256: `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.

Code and table addresses are offsets in that extracted Thumb image. Explicit
`0x200…` / `0x201…` addresses denote runtime RAM, not file offsets. All structure
offsets are **bytes**. Numeric states, action IDs, and transport tokens below are
internal firmware namespaces, not AACP opcodes or UARP wire message types.

`bounded-proof.txt` contains the disassembly and table excerpts;
`proof-spec.json` pins their hashes, instruction anchors, direct branches, and
state-table data. `verify_mtic_state.py` checks the original image with only the
Python standard library. The source-derived state lookup is not an emulator.

## 1. Parent `+0x160` is initialized locally

The parent singleton is runtime `0x200cda00`. Constructor code loads this address
at `0x17ed8e`, supplies state-machine descriptor `0x23641c` to `0x80684`, and
installs the UARP adapter at parent `+0x2c`. The constructor's zero register flows
from `FP = 0` at `0x17e0ce`, through `SB = FP` at `0x17e2d8`; the store at
`0x17ee9c` clears the halfword at parent `+0x160`, encompassing `+0x160` and
`+0x161`. This is a constructor clear, not a demonstrated per-host reset command.

The subsequent initialization region `0x16d5ee–0x16d858` loads the same singleton,
checks that `+0x160` has not already become `1`, obtains local configuration and
adapter metadata, then writes **`1`** at `0x16d846`.

| Local initialization input | Evidence | Stored field |
| --- | --- | --- |
| Local key `awd_bm` | Helper `0xd1dbc`, key pointer `0xd1dec → 0x250a46`; called at `0x16d61c` | Parent `+0x164` |
| Local key `awd_ftu` | Key pointer `0x16d750 → 0x256201`; read at `0x16d640` | Parent `+0x168` |
| Local key `cpl_ftu` | Key pointer `0x16d760 → 0x256209`; read at `0x16d686` | Parent `+0x16c` |
| Adapter metadata | Virtual calls `+0x20`, `+0x24`, `+0x28`, and smaller getters at `0x16d772–0x16d7c4` | Several metadata fields |
| Initialization completion | Immediate `1` at `0x16d842`; `STRB` at `0x16d846` | Parent `+0x160` |

Failures of the shown key reads select zero fallback values and continue to the
completion store. These strings are preserved as literal local key names; this
package does not assign invented policy meanings to their abbreviations. The
bounded initialization path does not parse a remote subscribe command.

The outer startup routine and every possible alias write were not reconstructed
exhaustively. The positive initialization path is sufficient to avoid interpreting
the enqueue guard alone as a missing phone opt-in.

## 2. Enqueue eligibility is distinct from audio generation

The native enqueue implementation at `0xd1f3c` requires:

1. Nonzero parent `+0x160` (`0xd1f46–0xd1f4c`).
2. A nonnull payload pointer (`0xd1f4e–0xd1f50`).
3. Nonzero payload length (`0xd1f52–0xd1f56`).
4. Successful allocation for the payload and native entry prefix
   (`0xd1f7c–0xd1f88`).

On success it fills the native entry, appends it to the pending linked list at
parent `+0x88`, increments the pending count at `+0x8e`, and posts event `0x103`
(`0xd1fc8–0xd2028`). The event helper at `0x1ca4c8` writes the event value; its
post helper at `0x1c8afe` dispatches through the parent's event queue.

This function does not check the upstream audio-provider enablement byte,
Apple-host identity, or an audio-specific host subscription. Those can prevent a
report from ever reaching this function and must be investigated at their own
call sites. In particular, proving the parent queue is initialized is not proof
that native metric `0x11` has been produced.

## 3. MTIC solicitation retries the existing queue

The separately traced MTIC request worker reaches `0x86a3c`; this bounded worker
gets the native parent through `0xd21b8` and posts **event `0x105`** using helper
`0x1ca63c`. This package starts at that internal worker boundary; the upstream
UARP command registration and packet encoding belong to the separate solicitation
trace.

The generic dispatcher at `0x807d4` reads event **byte** `+4`. Consequently this
state machine sees event `5` for `0x105`, event `3` for enqueue event `0x103`, and
event `4` for pending-data event `0x104`.

The parent constructor installs this actual descriptor:

| Descriptor field | Value |
| --- | --- |
| State rows | `0x2363bc` |
| Three-byte transition rows | `0x2363f4` |
| Action callback | Thumb pointer `0x000f89b5` → code `0xf89b4` |

The generic lookup at `0x7efee` uses each state row's transition start/count and
parent fallback. A transition row is `[action, event, target_state]`. Relevant
rows are:

| Current numeric state | Transition index | Row | Meaning in this implementation |
| --- | --- | --- | --- |
| `4` | `6` | `ff 03 04` | Enqueue notification reenters state `4` |
| `4` | `7` | `ff 04 05` | Pending-data notification enters state `5` |
| `4` | `8` | `ff 05 04` | MTIC solicitation reenters state `4` |

`0xff` means there is no separate transition action here. Reentry still invokes
the target state's entry action, as shown by `0x7f13a–0x7f266`. State `4` has
entry action `4`; state `5` has entry action `5`. The actual TBB action dispatch
at `0xf89c4` maps these to `0xf89e0` and `0xf8a76`, respectively.

Entry action `4` checks initialization and the pending count at `+0x8e`. An
empty queue only takes the log/return path. A nonempty queue posts `0x104` through
helper `0x1cce1e`, leading to state `5` and its normal offer attempt.

**Event `5` has no matching transition in numeric states `0`, `1`, `2`, `3`,
`5`, or `6`, including their parent fallback.** Therefore a solicitation is not
an unconditional flush and should not be described as enabling telemetry.
The numeric state labels are intentionally not given unproven product names.

## 4. Offering still requires an available transport and queued data

The state-5 entry action beginning at `0xf8a76` is independent of the audio
producer. It requires the initialized parent and calls adapter virtual slot
`+0x38` to obtain a transport token. The installed vtable is `0x242e34`:

| Slot | Installed function | Role proved here |
| --- | --- | --- |
| `+0x38` | `0xee9ec` | Return readiness and write an internal transport token |
| `+0x40` | `0xeea2c` | Submit the constructed UARP asset |

If readiness is false, the scheduler does not offer. If parent `+0x130` is
already `1`, it also skips a new offer. Otherwise it sets that field to `1`,
prepares an asset descriptor with literal **`MTIC`**, and moves a queued entry
into the in-flight queue. The queue extraction requires a nonzero pending count
and no in-flight entry in that queue. Only a nonzero assembled entry count
reaches adapter `+0x40` (`0xf8cb0–0xf8cd6`). Failure/empty handling and the later
event path remain present; this is not a guaranteed successful transfer.

The readiness implementation `0xee9ec` chooses between two paths according to
another installed interface predicate at `[adapter+4]+0x30`, virtual `+0x20`:

- One path calls `0xd6158`. It searches two 20-byte records rooted at runtime
  `0x20117d78+0x5c`; a populated record produces token `0x0d`. If those are empty,
  it searches two 8-byte records rooted at `0x20115da0+0x14`; a populated record
  produces token `4`. If neither collection contains a populated record, it
  returns false.
- The other path requires a nonnull pointer at runtime `0x20114ac8+8`, returns
  that object's `+0x10` value as the token, and returns true.

The internal token values **are not assigned public transport names here**.
Identifying the earlier interface predicate and every record-registration path
would require further tracing. These checks nevertheless demonstrate a separate
connection/transport-availability boundary; they are not a write to the parent's
initialization flag or to the audio-provider gate.

## Practical interpretation and limits

This evidence supports treating native audio metrics as a pipeline with separate
questions: did the audio producer generate a record, did it enqueue successfully,
and was a transport ready to export it? Receiving other MTIC assets only answers
part of the transport question. It does not prove that the audio producer was
eligible in that session.

A host MTIC solicitation may help drain already queued reports in the applicable
state. It cannot be used as evidence that new audio-quality sampling was enabled.
No additional host subscription operation was identified in the parent and
scheduler regions inspected here. This conclusion must not be extended to all
firmware paths or all AirPods firmware revisions.

## Reproduce the static checks

Run against the original extracted firmware, with output outside this package:

```sh
python verify_mtic_state.py --rkof /path/to/FTAB/rkof.bin --out /tmp/mtic-state-check
```

The verifier rejects Python `-O` / `-OO`, rejects output paths inside the evidence
package, and validates the exact source identity before inspecting offsets.
`verification.json` is the recorded successful run. `MANIFEST.json` hashes the
published files and excludes itself.
