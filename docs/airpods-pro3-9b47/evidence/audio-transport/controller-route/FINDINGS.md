# A compiled AACP controller-command tunnel exists, behind a production-related gate

Static RE of supplied AirPods Pro 3 / 9B47 images, 9 December 2026. No device
requests, firmware writes, APK changes or firmware execution were performed.

**New result:** RKOF contains a bidirectional controller-command tunnel inside
AACP **`0x17`**, with envelope selectors **`0x08` and `0x10`**. Its request path,
controller completion observer, response serializer and outgoing AACP connection
writer are connected in code. The full vendor HCI opcodes `0xfe09` and `0xfe0b`
map to the already identified internal statistics command descriptors.

**Critical boundary:** the request path explicitly stops when helper `0x252e8`
returns nonzero. That helper reads `is_prod_override` and a platform value. This
pass does not establish that retail buds permit the tunnel, nor that ordinary
phone audio diagnostics use it. It is not a new working Android statistics API.

## Source identity and reproducibility

| Image | Bytes | SHA-256 |
| --- | ---: | --- |
| RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| ACIB | 1,066,208 | `c40f76a92fb0afbdeb2a77a6526e7a087ccf8b548535df73f18799a603558047` |

Code locators are file offsets with the checked zero-based Thumb interpretation;
addresses beginning `0x20…` below are RKOF RAM addresses, not file offsets.
`bounded-proof.txt` preserves 45 selected regions totaling 2,314 bytes, including
small out-of-line argument/reader/writer helpers. `proof-spec.json` pins their
bytes, hashes, direct branch targets, literals and command descriptors.

```bash
python3 -B verify_controller_route.py \
  --rkof /path/to/rkof.bin \
  --acib /path/to/acib.bin
```

This standard-library-only verifier checks both full image hashes, 45 regions,
143 direct branches, eight words, two strings, two command descriptors and six
explicit gate/selector anchors. It also reproduces labeled packet arithmetic.
It does not execute firmware or prove live acceptance. `extract_proof.py` is a
scratch extraction helper, not part of the publication payload allowlist.

## 1. This is a separate selector inside the already familiar `0x17` envelope

The incoming dispatcher `0x79228` recognizes opcode `0x17` at `0x79270`.
The connection value returned by `0x7a290` controls selector width: values up to
`0x10001` use a 16-bit selector; larger values use 32 bits. Both layouts then
read a little-endian 16-bit body length and that many body bytes
(`0x7928a–0x7929e`, `0x793d6–0x793f4`).

The branches at `0x793f4–0x79416` route selector **8 or 16** to the controller
tunnel. These values must not be confused with RemoteHID descriptor `0x00000800`
or WX descriptor `0x00100000`: neither equals 8 or 16.

The accepted request-body layout is:

| Offset | Field | Evidence |
| ---: | --- | --- |
| 0 | u8 message type, must equal **1** | `0x7942a–0x79430` |
| 1 | little-endian u16 full vendor HCI opcode | `0x79432–0x79440` |
| 3 | little-endian u16 parameter length | `0x79454–0x7945c` |
| 5 | Parameter bytes | `0x79462–0x79486` |

The raw-command wrapper `0x2fddc` rejects parameter lengths of **193 or more**
(`0x2fdfe–0x2fe00`). This is a compiled limit, not a recommendation to send
unvalidated commands. The two statistics requests have no parameters.

## 2. A concrete gate precedes command parsing and submission

At `0x79410`, the dispatcher calls `0x252e8`; the nonzero branch at `0x79416`
skips the tunnel body. This happens before the message type, opcode and
parameters are parsed.

The helper has a cached one-byte `is_prod_override` value. If bit 0 is set, it
returns 1. Otherwise it reads the platform word reached through the pointer at
RAM `0x20001b98 + 8`, offset `0x607c`. It returns 0 only when that word equals
`0xa050c030`; a different word returns 1 (`0x252e8–0x2533c`).

The literal name justifies describing this as a production-related gate. The
static image alone does not provide the live platform value or cached override
on the user's buds. No attempt was made to change either. Host profile spoofing
or successful WX sensor negotiation does not prove that this separate gate is
open.

## 3. The command namespace round trip is established

The request path adds `0x400` to the supplied u16 opcode and truncates it to u16.
It registers response callback `0x7a344` under that internal ID, carrying the
original AACP connection context (`0x79432–0x79444`). The same ID is recorded at
RAM `0x20114188 + 0x4a` for controller completion observation while the gate is
open (`0x79448–0x79450`).

The remaining parameters pass through `0x2fddc → 0x2fe68`. The queue stores the
ID, length and copied parameter bytes. Its sender ORs the ID with `0xfc00`
before controller submission (`0x2fbbc–0x2fbce`). Thus:

| Full opcode in tunnel | u16(opcode + `0x400`) | RKOF descriptor | Sent controller opcode |
| --- | --- | --- | --- |
| `0xfe09` | `0x0209` | file `0x22ade4`, key/flags `0x1609` | `0xfe09` |
| `0xfe0b` | `0x020b` | file `0x22addc`, key/flags `0x160b` | `0xfe0b` |

Both descriptors select normal Command Complete processing and handler
`0x2fc70`. These are not new AirPods over-air opcodes. They remain vendor
commands on the earbud's controller link; the newly traced AACP envelope is a
separate compiled route that can carry them if its gate and connection permit.

## 4. Controller completion can return to the same AACP connection

The previous controller pass established ACIB handlers returning 74 bytes for
`0xfe09` and 244 bytes for `0xfe0b`. This pass follows their common response
wrapper further: ACIB `0x1fd56 → 0x1fe28` emits HCI event **`0x0e`**, an event
parameter length of data length plus four, command credits, opcode, status,
and then the data. The command status is explicitly zero in these two handlers.

RKOF's event parser `0x2f54c` selects Command Complete at `0x2f58e`, reads the
opcode and status, and reduces the opcode to its lower ten-bit internal ID
(`0x2f606–0x2f640`). It finds the outstanding command and descriptor, then
compares the ID with RAM `0x20114188 + 0x4a`. A match calls observer dispatcher
`0x2f998` before the normal command-specific handler (`0x2f798–0x2f7b8`).

The observer traverses registered `{u16 id, callback, context}` records. For the
matching ID it calls the registered callback with the converted status, ID,
remaining data length, data pointer and original connection context
(`0x2f998–0x2f9e2`). The HCI opcode/status framing has already been consumed;
the forwarded lengths for these successful handlers are therefore 74 and 244.

`0x7a344` unregisters its callback, subtracts `0x400` from the internal ID with
u16 truncation, and serializes:

| Offset | Response-body field |
| ---: | --- |
| 0 | u8 message type **2** |
| 1 | little-endian u16 original full opcode |
| 3 | little-endian u16 returned-data length |
| 5 | Returned controller data |

It always selects outer descriptor **`0x08`**, even though the input accepted
8 or 16. The outgoing envelope routine `0x7a40c` writes AACP opcode `0x17`, the
connection-dependent selector width, body length and body
(`0x7a510–0x7a57e`). It submits through the common AACP connection writer
`0x7a598 → 0x4d2f0`; the packet is inserted into the connection transmit queue
and passed to its lower transport submission routine
(`0x4d3d8–0x4d444`, `0x4bc7e–0x4bc8a`, `0x4be92–0x4beae`).

This is a connected firmware request/response path, not merely a local CLI
command name. It still stops short of an observed over-air exchange on retail
hardware. The ordinary connection-state, packet-size and queue checks remain
in the common sender.

### Response absence is not an explicit protocol rejection

The callback tests returned-data length at `0x7a36e` and sends no envelope when
it is zero. Its nonzero converted status is only logged by this examined
callback (`0x7a3e6–0x7a3f0`), not inserted as a status field in the response
body. A timeout alone would therefore not distinguish a closed gate, a
zero-data completion, a controller failure, or a connection/queue problem.

## 5. What this does and does not change about audio diagnostics

The earlier `0xfe09` clear-after-submission and `0xfe0b` consuming pending-count
semantics still apply. A bridge does not turn them into passive lifetime
counters. No new proof establishes that the sink collector is populated during
ordinary Classic AAC-ELD audio.

This result refines the earlier boundary from “no bridge traced” to “a compiled
AACP controller tunnel is traced, with a production-related gate and no retail
acceptance established.” It does not show that the phone normally requests
these two collections, connect them to DSP PLC/gap properties, or identify them
as the payload of AACP `PERF_STATS` `0x50`. That opcode's incoming default case
and any separate outgoing performance/analytics producers are different paths.

`verification.json` contains source-derived request bytes and response prefixes
for passive recognition. They exclude the lower AACP transport header and are
explicitly **not captured or transmitted packets**. No phone-side probe or gate
modification is included in this work.
