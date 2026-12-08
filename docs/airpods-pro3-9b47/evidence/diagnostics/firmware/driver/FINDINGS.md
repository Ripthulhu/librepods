# 9B47 second pass: drvcomm output limits, ring snapshots and counters

## Result

This pass closes the normal Bluetooth relay's allocation path for `drvcomm` GET81 and identifies the eight words returned by GET83.

* **GET81 has room for at most 24 complete internal-node records on the traced successful allocation path.** Its handler does not enforce that limit. The normal successful publication sequence in these images predicts ten records, but discovery does not prove the actual internal list length. Keep GET81 out of automatic collection.
* **GET83 returns two shared-ring snapshots:** committed write cursor, read cursor, byte capacity and high-water byte occupancy, first RTP→RKOF and then RKOF→RTP. These are internal processor-communication buffers. They are not RF retries, audio-buffer latency or cumulative byte counters.
* **The remaining four GET81 words now have update-site meanings.** Together with the preceding pass, all ten positions have bounded code-based labels. Several are overlapping transaction counters; they must not be added together as a loss total.

No device requests, resets, app changes, repository changes or builds were performed. The GET81 and GET83 results themselves have not been collected from the user's hardware. References such as `[C1]` below identify bounded regions in `driver-evidence.json` and `bounded-proof.txt`.

## Pinned sources and reproduction

| Artifact | Bytes | SHA-256 |
|---|---:|---|
| `rkof.bin` | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| `rtpf.bin` | 238,176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |

These are the supplied AirPods Pro 3 / 9B47 images. TEXT virtual addresses equal file offsets. RKOF DATA file offset `0x260000` maps to VA `0x20000000`; RTPF DATA file offset `0x38000` maps to VA `0x20a00000`. A pointer to BSS is not a file offset.

Run the dependency-free, read-only verifier with local copies of those exact images:

```sh
python verify_driver.py --rkof /path/to/rkof.bin --rtpf /path/to/rtpf.bin
```

It checks both full-image hashes, all 63 bounded-region hashes, the transport vtable targets, the native ID/name table, eight registration call sites, and the conservative capacity calculation. Its small arithmetic checks reproduce the cited operations; they are not a firmware emulator or hardware tests. `validation.json` records the successful run. `FINAL_MANIFEST.json` is the frozen artifact allowlist; exploratory dumps are excluded.

## 1. GET81 capacity: the previously missing transport call is resolved

### Owner and virtual methods

The relay's field `+0x34` is an `AFKHIDTransport`, installed after the dynamic cast using type information at RAM `0x2000d6b0`. It is separate from the HID provider at relay `+0x38`. The Bluetooth transport installs vtable `0x243dc4`; its `+0x78` slot is Thumb function `0x1890f8`, which calls virtual `+0x94` (`0x189a34`) with selector **1**. `[C2–C5, P1]`

That distinction matters: the HID provider has its own similarly positioned virtual slots. Its `+0x78` is not the allocation-budget function.

### Exact size flow

For selector 1, `0x189a34` selects fixed base **1001 (`0x3e9`)**, not the `StreamingDataLength` property used by selector 0. It constructs a sizing header with flags 1 and a sequence masked to 14 bits, calls WX encoder `0x1860d4` in sizing mode and subtracts the encoded header length. The two scalar fields need **at most five bytes**. This report does not depend on whether a zero sequence is omitted by the encoder. `[C6–C9]`

Let `h` be that encoded sizing-header length, on the successful sizing/allocation path:

| Stage | Size or address | Proof |
|---|---|---|
| Transport budget | `1001 − h` | `0x189a42`, `0x189aa8`, `0x189adc` |
| Relay's allocation argument | `996 − h` | subtract 5 at `0x18857c` |
| Actual requested allocation size | `996 − h` | `0x18c8d2..0x18c8ec` |
| Reserved header before report | 5 bytes | `0x188580`; stored at packet `+0x10` by `0x18c8f2` |
| Provider output destination | allocated-data pointer + 5 | `0x1885bc..0x1885ce` |
| Usable report storage | **`991 − h`, at least 986 bytes** | preceding allocation and destination |
| Initial length passed to provider | `996 − h` | same stack word created at `0x188582` and passed at `0x1885c6..0x1885ce` |

The wrapper chain is `0x18c9c8 → 0x1d1c66 → 0x1cf85c → 0x18c8a4`. The initializer allocates the specified size and reserves headroom within that size. The provider's nominal input length therefore exceeds the remaining storage by five bytes in this route. GET81 does not consult even that nominal length. `[C1, C10–C13]`

GET81 overwrites the length with 1, emits report ID `81`, and copies **40 bytes per list node** until the pointer becomes null. Its copy helper fixes the copy size at `0x28`; no capacity comparison appears in the loop. `[C14–C15]`

The necessary storage condition is:

```text
1 + 40*N <= 991 - h
```

For every header size from 0 through the proven maximum 5, **24 records fit (961 bytes); 25 do not (1001 bytes)**. The successful normal path can accommodate the fixed 33-byte GET83 result with a large margin. This is a buffer-size proof for the traced route, not a proof that GET81 is safe in every live runtime state. An allocator's undocumented rounding would not be a valid extra capacity contract.

## 2. Internal nodes can be related to services, but not by WX catalog position

### How the list is constructed

RKOF begins with a statically allocated `comm` node at RAM `0x20005500`, internal ID 0. It then constructs a **different** local `drvcomm` node of kind 1, also internal ID 0. `[N1–N3]`

RTPF's native descriptor publisher `0x15698` takes an internal ID, places it in the F0 publication header, and obtains the name from its native table at `0x312b0`. RKOF's F0 consumer extracts that ID. ID 0 reuses the static `comm` node; every nonzero-ID publication passes through node constructor `0x11a4f8`. `[R1–R2, N5–N7]`

The constructor zeros the 40-byte counter block and inserts the node by ascending internal ID. Equal IDs are allowed; insertion continues past equal values. Provider creation follows insertion, so a failed provider creation also cannot be assumed to remove the already inserted node from these shown paths. `[N4, N8–N9]`

RTPF's normal registration path does reject an already registered native dispatch ID before publishing its descriptor. There are eight normal registration call sites in the pinned image, with IDs **1, 2, 3, 4, 5, 7, 8 and 9**, plus a separate direct `comm` ID0 publication. ID6 (`antenna`) exists in the name table but has no corresponding normal registration call site in this image. This is narrower than claiming that every name-table entry is a live service. `[R3–R5, PUB1–PUB5, PUB7–PUB9]`

### Conditional clean-publication order

If the traced successful initialization has occurred once, with one publication for each of those eight services and no extra nodes, the result would contain **ten records / 401 bytes**, in this order:

| Expected record index | Internal ID | Name | WX service ID in both successful captures |
|---:|---:|---|---:|
| 0 | 0 | `comm` | 10 |
| 1 | 0 | `drvcomm` | 1 |
| 2 | 1 | `ied` | 7 |
| 3 | 2 | `neo` | 8 |
| 4 | 3 | `neorelay` | 9 |
| 5 | 4 | `kadabra` | 5 |
| 6 | 5 | `mando` | 6 |
| 7 | 7 | `analytics` | 3 |
| 8 | 8 | `ttr` | 2 |
| 9 | 9 | `actin` | 4 |

This table joins the firmware's **native name/ID relation** to the names in the prior verified catalogs. `driver-evidence.json` includes the descriptor hashes and the exact sanitized catalog receipt hash for that join. The WX numbers above are capture observations, not globally fixed service IDs. The other ten visible WX services are not represented by these particular native node creation sites.

**This is an expected order, not a validated decode of a GET81 response.** GET81 returns no IDs or names beside its blocks. Discovery exposes provider objects, while the getter traverses an internal node list. The consumer allows repeated equal-ID nodes and no count guard was proved. The normal producer's registration rejection reduces the plausible duplication path, but it does not establish the entire live restart/reannouncement lifecycle or the actual list length before a GET. A 20-service catalog is neither evidence for 20 GET81 blocks nor a proof that there are at most 24 internal nodes.

Consequently, do not implement a public decoder that silently binds block index to current WX discovery order. Preserve blocks without identities unless the session has an independently established internal-node sequence. **GET81 remains excluded from the probe's automatic request plan.**

## 3. GET83: exact eight-word meaning

The full successful report is **33 bytes**: ID `83` followed by eight little-endian u32 values. Each group copies source offsets `0`, `4`, `0x14` and `0x18`. The getter first reads pointer `[0x20114d34 + 8]`, then `[0x20114d34 + 4]`. A null pointer makes its whole group zero. `[G1–G3]`

| Full-report byte offset | Direction | Source offset | Code-based meaning |
|---:|---|---:|---|
| 1 | RTP→RKOF | `00` | committed write cursor, bytes |
| 5 | RTP→RKOF | `04` | read cursor, bytes |
| 9 | RTP→RKOF | `14` | ring-data capacity, bytes |
| 13 | RTP→RKOF | `18` | maximum observed occupied bytes |
| 17 | RKOF→RTP | `00` | committed write cursor, bytes |
| 21 | RKOF→RTP | `04` | read cursor, bytes |
| 25 | RKOF→RTP | `14` | ring-data capacity, bytes |
| 29 | RKOF→RTP | `18` | maximum observed occupied bytes |

### Why those labels and directions are supported

RKOF's incoming reader loads global `+8`, reads bytes through `0x118f9e`, and advances the read cursor modulo the capacity. Its outgoing writer loads global `+4`, stages bytes using the cursor at source `+8`, then copies that provisional cursor to source `+0` at commit. After commit it calculates the wrapped byte distance between write and read cursors and replaces source `+0x18` only when that distance is larger. `[G5–G9]`

RTPF independently implements the same provisional writer, commit, occupancy getter and maximum update. Its reader advances the opposite ring's read cursor modulo the same capacity. The data begins at structure `+0x1c`, so the cursor and capacity units are established by byte-address arithmetic and byte-copy lengths. `[R11–R13]`

The shared-pointer mailbox binds index 0 to RKOF global `+8` and index 1 to `+4`. RTPF publishes its outgoing-to-host ring first with index 0, and its incoming-from-host ring with index 1. `[G4, R6–R7, R10]`

### Initialization, wrap and snapshot limits

The pinned RTPF initialization zeros write/read/provisional cursors, packet counters and high-water occupancy. Its default incoming-to-RTP ring at `0x20a097d8` receives capacity **1504 (`0x5e0`)**; the outgoing-to-RKOF ring at `0x20a0a2a8` receives **32740 (`0x7fe4`)**. The first reset is conditional on the incoming pointer still being the default one. These are initialized capacities in this image, not observed GET83 values. `[R8–R10, R14]`

Cursor updates wrap modulo capacity. High-water occupancy is a maximum, not a saturating event count; it persists until ring initialization or another untraced reset/replacement. GET83 itself contains no reset. Its source ring also holds produced and consumed packet counters at `+0x0c` and `+0x10`, but **GET83 does not include those counters**.

The getter does not take a coherent two-ring snapshot and assembles some source words from individual byte loads. Concurrent producer/consumer changes can make the read internally inconsistent. A decoder should retain all eight raw words. Computing `(write - read) mod capacity` can produce a useful approximate occupancy when the fields are plausible, but must not be presented as an atomic measurement or a packet-loss counter. An all-zero group can mean the getter saw a null ring pointer; it is not proof of no traffic.

## 4. All ten GET81 counter positions

These names describe the shown update sites. Each position is an unsigned little-endian u32; the block begins at node `+0x28`.

| Block offset | Node offset | Supported label | Update sites / qualification |
|---:|---:|---|---|
| 0 | `28` | SET requests admitted for submission to RTP | `0x1189d2..0x1189e4`, after admission checks; the only caller with even operation is SET `80` |
| 4 | `2c` | GET requests admitted for submission to RTP | `0x1189e6..0x1189f2`; the only caller with odd operation is GET `81` |
| 8 | `30` | SET waits completed without the timeout result | `0x118c1a..0x118c20`; includes completion-error responses |
| 12 | `34` | GET waits completed without the timeout result | `0x118d52..0x118d58`; includes completion-error responses |
| 16 | `38` | SET wait timeouts | `0x118c0c..0x118c16` |
| 20 | `3c` | GET wait timeouts | `0x118d46..0x118d4e` |
| 24 | `40` | SET submission or completion errors | `0x118bee..0x118bf6`, `0x118c24..0x118c28` |
| 28 | `44` | GET submission or completion errors | `0x118cfa..0x118d00`, `0x118d62` branch |
| 32 | `48` | received input packets matching this internal node | `0x118654..0x11865a`, before checking that callbacks exist; not a host-delivery acknowledgement |
| 36 | `4c` | request admission failures | `0x1189a8..0x1189b4`, when free-space or derived pending-packet admission check fails |

The submitted counters' low-bit branch is tied to the only two direct callers of `0x118798`: SET at `0x118be8` with operation `80`, and GET at `0x118cf4` with operation `81`. Admission failures occur before those submitted counters increment. The pending-packet comparison uses a threshold of 10 and a derived produced/consumed distance; this report does not promote its wrap-boundary arithmetic to a separate exported queue-depth metric. `[S1–S5, S7]`

All ten shown increments use the carry-guarded pattern that leaves `FFFFFFFF` unchanged. The constructor zeroes all ten words, and the existing explicit SET81 `CLEAR` branch zeroes each node's block. **GET81 does not clear them.** No clear/reset command was sent in this pass. `[N4, S6]`

The local `drvcomm` feature route bypasses the remote SET/GET submission function, so reading its own features need not increment its block's corresponding remote counters. This is another reason a zero block cannot be classified by guessed traffic activity. These counters concern the internal feature/input path; their names should not be reused for Bluetooth link errors, codec concealment or audible crackles.

## 5. Collection boundary and next useful evidence

The receipt's allowlist separates fixed-result, structurally read-only candidates from requests still excluded:

| `drvcomm` feature | Full expected report | Current standing |
|---|---:|---|
| GET80 | 2 bytes | Existing static evidence; value remains opaque |
| GET82 | 2 bytes | Existing live-validated input-forwarding state |
| GET83 | 33 bytes | Fixed-size ring snapshot now semantically mapped; no live validation yet |
| GET81 | `1 + 40*N` | **Excluded from automatic requests** until actual runtime `N` is independently bounded |

These remain service-scoped feature reports (report type 2), with the report ID included in response bytes. Accept only the discovered `drvcomm` identity, successful transport status and exact fixed response lengths where specified. A fixed-size read is not permission to scan neighboring reports, clear counters or mutate TTR/comm state.

A future explicitly coordinated collection can establish whether GET83 returns the expected initialized capacities and how its occupancy maxima behave during a long raw-input session. GET81 needs independent count/lifecycle evidence before a hardware request; receiving a purported response length afterward cannot prevent the already executed unchecked copy. No new request implementation is included here.
