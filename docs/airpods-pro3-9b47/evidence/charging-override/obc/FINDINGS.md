# AirPods Pro 3 9B47: clearing the current OBC token without changing the saved charge-limit preference

## Result and scope

The exact 9B47 firmware accepts custom-message descriptor `0x20000` with a nine-byte body consisting of prefix `01` and a little-endian 64-bit duration. **A zero duration clears the current optimized battery charging (OBC) token and persists the cleared token.** It does not write the ordinary `0x3B` charge-limit preference or the separate DEOC temporary-window records in this receive path.

This is useful alongside the separate temporary DEOC window: the firmware's case-target policy can still request an 80% target while an OBC token is present, even when the DEOC window suppresses the learned charge limit. See the adjacent policy proof for the combined decision. The zero-token command removes that OBC input while retaining the user's ordinary preference.

The exact firmware callback accepts prefix `1` only. It rejects prefix `2`, including the prefix used by the newer host-side OBC protocol with state markers. The zero-token route is the older host protocol's relevant operation for this firmware; its association with the host's temporary-disable action comes from the independently pinned Apple host-source proof, not from firmware naming alone.

This directory contains static excerpts and a bounded replay of unmodified firmware instructions. It contains no device capture of this command and no physical charging test. The replay controls external firmware boundaries and does not establish real Bluetooth delivery, NVRAM reliability, the timing of the next case update, or behavior of another connected host.

## Source identity and reproducibility

All addresses are offsets in the flat RKOF image, mapped at address zero for Thumb/M-class disassembly and replay.

| Source property | Value |
|---|---|
| Product/build | AirPods Pro 3, 9B47 |
| File | `rkof.bin` |
| Size | 2,546,848 bytes |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Disassembler used | Capstone 5.0.7 |
| Emulator used | Unicorn 2.1.4 |

Both scripts reject a different source hash. The extractor records each bounded region's hash and checks its literal values. The binary and Python dependencies are not included.

```bash
python3 extract_obc_proof.py --rkof /path/to/rkof.bin --out /path/to/proof-output
python3 replay_obc.py --rkof /path/to/rkof.bin --out /path/to/replay-results.json
```

The first command requires `capstone`; the second requires `unicorn`. No other third-party Python imports are used. Paths are caller supplied. The checked-in `proof-spec.json`, `bounded-proof.txt`, and `replay-results.json` were generated with these commands and versions.

## Wire route and exact callback

| Anchor | Evidence |
|---|---|
| `0x79270..0x7929e` | AACP opcode `0x17` is special-cased before the normal opcode table. A peer protocol value from `0x7a290` greater than `0x10001` selects a 32-bit descriptor; the older branch reads 16 bits. |
| `0x793d6..0x7940e` | The modern branch reads an LEu32 descriptor, LEu16 body length, allocates a body buffer, and copies that many bytes. Descriptor `0x20000` falls through the special descriptors to the generic callback. |
| `0x794d8..0x794e8` | The generic route invokes callback slot `+0x48` with peer, descriptor, length, and body pointer. |
| `0xe2ab8..0xe2aba`, literal `0xe2bb0` | Slot `+0x48` is installed as the Thumb callback `0xe3069`. |
| `0xe3068..0xe30b0` | The wrapper copies the body into an owned message and queues worker `0xe46fc`, whose Thumb address appears at `0xe30b4`. |
| `0x16e014..0x16e01c` | Initialization registers callback `0xb3975`, descriptor mask `0x20000`, context zero. |
| `0x97760`, `0x1ce900` | The registration helper writes a 12-byte entry: callback, descriptor mask, context. |
| `0xe46fc..0xe4760` | The worker invokes each callback whose mask intersects the incoming descriptor, then releases the owned body. |
| `0xb3974..0xb39a4` | The OBC callback reads the first body byte and accepts only `1`. It saves the six-byte peer address and passes the remaining eight bytes to `0xb39b0`. |
| `0xb39b0..0xb39d8` | An external role/eligibility gate (`0xdd330`) controls processing. The accepted path loads the next eight bytes as LEu64, attempts peer forwarding, then calls the local token setter `0xb374c`. |

The nine-byte body for clearing the token is:

```text
01 00 00 00 00 00 00 00 00
```

Using the modern descriptor width, the custom-message portion after the AACP opcode is:

```text
00 00 02 00  09 00  01 00 00 00 00 00 00 00 00
| descriptor | len | prefix + LEu64 zero
```

The registered callback does not validate `length == 9` before its byte and 64-bit reads. These proofs use valid nine-byte bodies only. The prefix comparison is decisive: bodies beginning `00`, `02`, or `ff` leave the token unchanged in the replay.

The registration dispatcher tests mask intersection, not equality. The replay registers the actual `0x20000` entry through the real registration helper; a `0x40000` message does not reach that callback. It does not simulate every other firmware custom-message subscriber.

## Token representation and effects

The token starts at `0x20116908 + 0x30`. These three 64-bit quantities are persisted together under the NVRAM key `obctknv`:

| Offset from `0x20116908` | Meaning established by the code |
|---|---|
| `+0x30`, `+0x34` | Original/clamped duration, milliseconds |
| `+0x38`, `+0x3c` | Remaining duration, milliseconds |
| `+0x40`, `+0x44` | Deadline in the OBC millisecond clock domain |

The setter at `0xb374c` caps a nonzero duration at **86,400,000 milliseconds (24 hours)**. It reads the OBC clock from `0xb36f4`, computes `deadline = now + duration`, resets the cancellation/status indication at `0x20114088 + 0x5f` to zero, requests a policy refresh through `0xb1b88`, and persists the token through `0xb3890`. A missing OBC clock makes the nonzero request clear the token instead of constructing a deadline.

In its ordinary clock branch, `0xb36f4` calls the UTC microsecond getter `0xd8b5c` and divides by 1,000 through `0x1c9f82`. A separate configured-clock branch uses a stored millisecond base and elapsed monotonic time. The replay hooks this clock directly, while the separate clock proof establishes the normal AACP `0x1B` UTC synchronization path.

For a zero duration, the setter calls `0xb3864`, which clears **all 24 token bytes** and tail-calls the persistence routine. If the previous deadline was nonzero, it first sets the byte at `0x20114088 + 0x5f` to `1`. If no token was present, it leaves that byte as it was. Repeating the zero command after a clear therefore leaves the cancellation/status indication set.

The zero branch does **not** call `0xb1b88` itself. That call occurs only on the accepted nonzero-token path. The next policy evaluation can observe the cleared token; the receive path alone does not establish exactly when the case is sent its next target. Clearing the token does not require an established host clock.

The byte at `+0x5f` is a cancellation/status indication, not a durable prohibition on future tokens. The status serializer's use of the flag, and its relationship with the DEOC window indication, are covered by the adjacent policy proof. In particular, a later nonzero OBC prediction clears this flag and creates a new token. The firmware receive path therefore cannot by itself promise suppression of a later prediction from another connected host.

Peer forwarding is present at `0xb39e0`: when a secondary route is available, it serializes the eight-byte duration and emits event `0xd9`. The replay controls `0xdd3a0` to report no secondary route. It establishes local token behavior, not physical peer delivery.

## What remains unchanged in the bounded replay

Every replay message starts with or retains explicit sentinels for the following firmware state, and asserts byte-for-byte preservation after the actual callback returns:

| State | Fixture address |
|---|---|
| Raw ordinary `0x3B` preference | `0x20061b04 + 0x1c`, initialized to `1` |
| Effective charge-limit preference | `0x20118b08 + 0x32`, initialized to `1` |
| Learned DEOC flag | `[0x201147dc + 0x4c] + 0x2e`, initialized to `1` |
| Stored DEOC window payload | 132 bytes at `0x2010ebe8 + 8`, version 1 with one populated record |

The replay captures the actual NVRAM helper call made by the zero path. Its only token write is key `obctknv`, length 24, value all zero. It reports persistence success at that boundary; this does not emulate NVRAM failure handling or a subsequent reboot.

## Replay coverage and external boundaries

`replay-results.json` contains **16 passing cases**:

- Clear an active token and persist its 24 zero bytes.
- Repeat the clear and preserve the cancellation indication.
- Accept a later two-hour prediction, rearm the token, and clear that indication.
- Clear when no prior token exists.
- Ignore prefixes `0`, `2`, and `255`.
- Accept durations of 1 millisecond, one hour, and 24 hours; cap 24 hours plus 1 millisecond and `UINT64_MAX` at 24 hours.
- Leave state unchanged when the external eligibility gate is false.
- Avoid dispatch for a nonmatching descriptor.
- Clear an existing token even with an unset clock.
- Clear rather than establish a nonzero prediction when the clock is unset.

The replay executes the actual registration helper, callback-table writer, owned-message dispatcher, prefix callback, role-gated body parser, peer-forwarding function's no-peer branch, token setter, token clear, and token persistence caller. The outer Bluetooth parser and queue allocator are established statically above; the replay constructs their documented owned-message layout directly.

External boundaries are explicit in the script and report: logging is ignored; the role gate is controlled true/false; secondary peer availability is false; the OBC clock is controlled; the NVRAM write is captured and reports success; the policy-refresh call is counted; diagnostic histogram persistence is ignored; and the body-release call is recorded. Unexpected firmware aborts fail the replay. The preference and DEOC-window checks are sentinels in mapped RAM, not substituted implementations of the OBC logic.
