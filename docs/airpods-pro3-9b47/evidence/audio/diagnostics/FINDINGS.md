# Decoder diagnostic lifecycle and histogram semantics

This pass extends the earlier 9B47 `AudioDecodeNode` counter analysis. It resolves
the previously unnamed reset notification and the zero-input histogram case.
It also identifies an internal shutdown statistics log. No Bluetooth readout of
these properties is established, and no device request was sent.

## Source and verification

The supplied `sbd1.bin` is 1,582,080 bytes, SHA-256
`c8db94988a85b38004b9700ecd1c1e4042c05d25fcf9722ce34ead9727fd55bf`.
Code addresses below are raw file offsets in that exact image. The explicit
`fwsg` footer maps executable TEXT at VM `0x01000000`; the vtable resides in
initialized D1DATA and must use that segment's mapping rather than the TEXT
bias.

Run the standard-library-only verifier with:

```bash
python3 verify_audio_diagnostics.py --sbd1 /path/to/sbd1.bin
```

It checks the complete image identity, 22 bounded code regions, 31 direct branch
targets, 21 byte anchors, six decoded state-rank constants, and the installed
decoder vtable. `bounded-proof.txt` preserves the reviewed instructions. The
small histogram cases are explicitly source-derived models, not firmware
emulation or measurements from the user's listening session.

## 1. Notification 5 is the local primed-to-running reset boundary

The earlier analysis proved that decoder notification value 5 resets the
statistics but left its origin unknown. The local graph state dispatcher now
connects that value to concrete states.

`0x1f770` assigns these state ranks from FourCC values:

| State FourCC | Rank |
|---|---:|
| `idle` | 2 |
| `pw0 ` | 3 |
| `pw1 ` | 4 |
| `pwrd` | 5 |
| `prme` | 6 |
| `runn` | 7 |

The node dispatcher beginning at `0x20574` retains the old node state from
`object+0x40` and computes the newly selected state. It calls `0x1f3c8` at
`0x206e8` to determine whether `rank(old) < rank(new)`. The helper at `0xf23a0`
passes the old state and this direction Boolean to `0x1fa14`.

For old state `prme`, the branch at `0x1facc–0x1fad8` selects notification
**5 when moving upward**, or `0x6a` in the other direction. Since `runn` is
the only higher valid state in this table, the upward case is the local
`prme → runn` transition. The dispatcher calls virtual slot `+0x110` at
`0x20700–0x2070c` with the translated notification in argument 2.

This is bound to the concrete decoder rather than assumed from a generic
vtable: its constructor at `0x9bd40–0x9bd48` installs VM vtable
`0x011527e8`, which maps to file `0x1347e8`. Slot `+0x110` contains
`0x0109a2d8`, the decoder's notification handler. That handler tests argument
2 for 5 at `0x9a2fc` and branches to the previously traced reset block.

That block clears both histogram arrays and scalar counters, resets gap and
recovery bookkeeping, and resets the decoder's sample-position state. Thus
these statistics are scoped to this graph-running epoch, not lifetime totals.
An epoch change can invalidate a simple subtraction between successive reads.

**Boundary:** this proves a local audio-graph lifecycle boundary. It does not
prove that every AVDTP Start, Suspend, reconnect, buffer-target update, or
host-only encoder reset causes this particular graph transition.

### The initial concealment budget is deliberately already exhausted

At `0x9a454–0x9a458`, the same reset copies the configured maximum-consecutive
concealment value at `+0x2d0` into the consecutive-attempt field at `+0x2dc`.
The default maximum is 2 (`0x9be80`, `0x9bea0`). The gap-fill gate compares
these fields at `0x9ba20–0x9ba2c` and rejects concealment while the attempt
count is at or above the maximum.

The ordinary output-accounting tail at `0x9ad00–0x9ad08` clears the gap run
and the consecutive-attempt/dropped-unit words. Consequently, immediately
after the reset, this gate does not grant concealment merely because the
default budget is two. Normal output handling can clear the initial state.
Other anchoring and source-readiness conditions still apply. This is a startup
policy in the decoder, not a reason to change a working sender's primer or PLC
configuration.

## 2. The PLC histogram's final bucket really includes zero attempts

The helper at `0x9bbb0` maps positive run lengths into four bins. It maps zero
to the final bin as well. This is not just an unused mathematical edge case:
the recovery caller supplies the consecutive concealment-attempt count without
requiring it to be nonzero.

The decoded-output recovery tail first requires a nonzero **gap run** at
`0x9abb8–0x9abbc`. Once that guard passes, it performs both updates:

1. `0x9acbc–0x9acdc` buckets gap run `+0x2d4` into the GAP histogram at
   `+0x310`.
2. `0x9ace0–0x9acfc` unconditionally buckets consecutive concealment-attempt
   count `+0x2dc` into the PLC histogram at `+0x308`.

Each destination is four uint16 values; each increment saturates at 65,535.
Both updates precede clearing the run bookkeeping.

| Bin | Actual helper input |
|---:|---|
| 0 | 1 |
| 1 | 2–3 |
| 2 | 4–7 |
| 3 | **0 or 8 and above** |

A concrete source-derived counterexample follows the existing score cutoff:
start with zero consecutive attempts, a configured maximum of 2, and recovery
score above 9. A qualifying positive gap increments the gap run before testing
the concealment gates (`0x9ba08–0x9ba38`). The score gate selects zero fill
without incrementing the attempt word. If ordinary decoded-output recovery
then reaches the histogram tail with gap run 1 and attempt count 0, it increments
**GAP bin 0 and PLC bin 3**.

That sequence has no concealment invocation in the illustrated gap, yet the
PLC histogram's last bucket increases. It would be wrong to present that bin
as an unqualified count of “eight-or-more PLC bursts,” or to use it alone as
evidence of severe radio loss. For the GAP histogram, the caller's nonzero-run
guard excludes zero at this update site; the ambiguity specifically affects
the unguarded PLC input here.

### The scalar PLC counter and PLC histogram have different inputs

The attempt word is incremented **before invoking the codec** at
`0x9ba3c–0x9ba40`. In contrast, scalar property `kPLCCounter` increments only
after the codec returns nonzero output with status 5 at `0x9b0f0–0x9b100`.
The histogram therefore summarizes attempt-run bookkeeping, not necessarily
the number of codec outputs that qualify for the scalar counter. Neither
quantity is a direct radio-packet loss total.

## 3. There is an internal statistics log on a downward powered transition

The same translator selects notification **`0x6b`** when the old state is
`pwrd` and the selected state moves downward (`0x1faac–0x1fad8`). The decoder
handler explicitly handles `0x6b` at `0x9a304–0x9a308`. Provided its codec
object and associated library handle are valid, it follows a codec operation
and reads:

- GAP scalar property and all four GAP histogram halfwords;
- PLC scalar property and all four PLC histogram halfwords.

The reads at `0x9a32c–0x9a360` feed the formatter at `0x9bc6c` and the normal
internal logger at `0xd3438`. This is a concrete diagnostic emission site,
additional to the ordinary property getters. The examined read/log branch
does not itself clear those fields.

**Boundary:** the internal logger is not a demonstrated Bluetooth report or
AACP response. No over-air subscription, payload schema, node identifier,
or Android query for these statistics has been established by this pass.
The separate generic audio-framework command parser is also insufficient
proof of a reachable phone interface without its transport and authorization
path.

## Practical implications

Any future receiver-health export should retain a graph epoch or otherwise
detect resets before showing deltas. It should preserve the four native PLC
bucket values and label the final bucket's zero/large-run ambiguity. Scalar
PLC counts and histogram attempt counts must remain separate measurements.

These results improve interpretation of future receiver diagnostics. They do
not identify the cause of an audible glitch in a specific capture, establish
15 ms acoustic latency, or justify changing the currently stable playback path.
