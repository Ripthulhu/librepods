# MTIC solicitation reaches the native metrics queue

Date: 2026-12-09. Static analysis of AirPods Pro 3 / 9B47 RKOF.

## Result

The compiled UARP receiver handles **message type `0x11` with the four-byte
tag `MTIC`**. Its registered callback selects internal work type `0x16`; the
worker posts **event `0x105`** to the native metrics parent. The receiver
constructs a type-`0x12` acknowledgement before invoking that callback.

The sibling [metrics-state trace](../mtic-state/FINDINGS.md) establishes the
meaning of that final event: in the applicable state it rechecks the existing
metrics queue. It does **not** create an audio snapshot, initialize the parent,
or enable the audio producer. Accordingly this is a **queued-asset solicitation
route**, not a demonstrated command for starting continuous audio statistics.

No device command was sent. The supplied capture contains no MTIC solicitation
and no target audio-quality record; the static route has not been demonstrated
on the user's Android connection. Acknowledgement alone would not establish
that the requested record existed, that work was accepted, or that an asset
was successfully delivered.

## Source and address conventions

The sole binary input is the supplied `rkof.bin`:

- Size: 2,546,848 bytes.
- SHA-256: `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`.

Code and table addresses below are offsets in this extracted Thumb image.
Explicit `0x200…` / `0x201…` addresses denote runtime RAM. Structure offsets
are byte offsets. `bounded-proof.txt` contains the disassembly; `proof-spec.json`
pins the original bytes, hashes, branches, literals, strings and dispatch entries.
The verifier checks those bytes without executing or emulating the firmware.

The namespaces must remain distinct:

| Value | Namespace and meaning here |
| --- | --- |
| `0x4f` | Outer AACP opcode carrying UARP; established by the earlier transport trace |
| `0x11` | UARP message type for this tag solicitation |
| `MTIC` | Four ASCII body bytes, `4d 54 49 43` |
| `0x12` | UARP acknowledgement message type |
| `0x16` | Internal platform work-item type selected by the `MTIC` tag |
| `4` | Internal worker wake event |
| `0x105` | Internal native-metrics parent event |
| `0x00110001` | Target audio metric/type-version metadata, identified from the firmware's MTIC serialization path |

The shared number `0x11` does not make the UARP solicitation an audio-specific
record request. Its four-byte tag selects the MTIC asset family, not a native
metric ID or a PLC histogram.

## Bounded dispatch chain

### 1. UARP type dispatch and acknowledgement

The receiver at `0x11d892–0x11d8f4` requires the six-byte UARP header and enough
received bytes for the declared body. Its type dispatch uses the halfword
branch table at `0x11d8f4`. Entry `0x11` resolves to `0x11e4e6`.

That branch requires **at least four body bytes**. At `0x11e4f6` it selects
acknowledgement type `0x12` and constructs a 14-byte message, comprising the
six-byte UARP header and eight-byte acknowledgement body. The body contains a
zero status and the four-byte tag. The response submission call at `0x11e538`
precedes the callback lookup at `0x11e53c`. Allocation failure and a null
callback have their own return paths.

The callback is read from accessory object `+0xa4`; the call receives the tag
pointer after the UARP header. This ordering is why an acknowledgement cannot
stand in for evidence of downstream collection or completed transfer.

### 2. The installed callback is concrete

Initialization builds the callback table at stack `+0x98` and writes Thumb
pointer `0x8204d` at stack `+0x110`. Initializer `0x11fe9c` receives that table
and copies it into accessory object `+0x2c`. The resulting callback slot is:

```text
0x2c + (0x110 - 0x98) = 0xa4
```

Thus the callback invoked by the receiver is **`0x8204c`**, rather than an
unresolved virtual method. That callback checks its context pointers and calls
platform handler `0xd5090` with the tag.

### 3. The tag selects queued work

Handler `0xd5090` compares the tag against literal four-character names.
The comparator at `0xd6f20` uses a length of four through `0x1d1eee` and
returns an equality Boolean. The `MTIC` literal is at `0x250978`.

The matching branch at `0xd50de–0xd50e6` sets internal work type **`0x16`**.
The handler fills its work-item context and calls enqueue helper `0xd5530`.
That helper requires runtime byte **`0x20114108 + 0x47 == 1`**, then submits
to the queue at **`0x201170c8 + 0x1c`**. It posts worker event **`4`** using
`0x85890`; queue-result handling remains separate. These checks are a runtime
boundary, not evidence that the current retail connection satisfies them.

This package does not assign a product meaning to the earlier numeric
platform-state check or reconstruct every lifecycle transition that sets the
queue-readiness byte.

### 4. The worker reaches the metrics parent

Worker-object registration at `0x20f08–0x20f20` installs callback `0x85900`.
The registration implementation stores it at object `+0x40`.

| Stage | Verified branch or operation |
| --- | --- |
| Outer worker event | Dispatcher at `0x85944`, table `0x85948`, event `4` → `0x8698c` |
| Work context | `0x8698c–0x869be` prepares the destination context; execution proceeds into the queue read |
| Queue read | `0x869be–0x869da` reads from the same queue and obtains the work type |
| Work-type dispatch | Subtract one at `0x869de`; table `0x869ee`, index `0x15` → `0x86a3c` |
| Parent lookup | `0x86a42` calls singleton getter `0xd21b8` |
| Parent event | Allocate eight bytes through `0x1cc844`, store `0x105` at message `+4` through `0x1ca63c`, then post through `0x1c8afe` |

The worker branch therefore connects the on-wire MTIC tag to the same parent
event examined in the metrics-state evidence. It does not call the DSP-quality
collector or rewrite the audio-provider gate in this bounded route.

## Interpretation and limits

- **An existing queue is the target.** The parent consumes event `0x105` only
  in the states shown by the separate state-machine trace; it is not an
  unconditional flush. Successful enqueue already posts another queue-check
  event.
- **Eligibility stays separate.** A producer must first create and enqueue a
  record, and the asset transport must be available to offer it. This route
  establishes neither the Apple-host peer classification nor the report trigger.
- **The acknowledgement precedes downstream work.** It cannot certify that an
  audio report was collected or even present in the queue.
- **The static route is not a recorded experiment.** No MTIC solicitation was
  observed in the supplied session, and no new packet was sent. The captured
  `HSML` and `VERS` solicitations demonstrate the message-family framing for
  different tags; they do not prove runtime MTIC behavior.
- **No transport boilerplate is implied by these numbers.** A caller still
  needs an established UARP session, its actual endpoint and sequence handling,
  and the ordinary offer/range/completion consumer. This evidence does not
  establish a universal packet that can be pasted into a raw AACP sender.

The next useful implementation remains retaining and decoding unknown MTIC
assets in the existing receive path. A solicitation can only be evaluated
meaningfully once that path preserves any returned audio record.

## Reproduce

From this directory, using Python 3.12 and the original extracted firmware:

```sh
python3 -B verify_solicitation.py \
  --rkof /path/to/earbuds/FTAB/rkof.bin \
  --out /tmp/airpods-solicitation-check
```

The verifier uses only Python's standard library. It rejects optimized Python
execution and output inside the evidence directory. `verification.json` records
the successful run against the original: **26 bounded regions / 936 code
bytes, 46 direct branches, 35 literal words, three tag literals, three dispatch
tables and ten semantic anchors**. The worker-entry context is included so the
outer dispatch target connects continuously to the queue-read excerpt.

The publication allowlist is `FINDINGS.md`, `bounded-proof.txt`,
`proof-spec.json`, `verify_solicitation.py`, `verification.json`, and
`MANIFEST.json`. The complete firmware and scratch extraction script are not
included. The manifest hashes every listed file except itself.
