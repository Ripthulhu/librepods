# AirPods Pro 3 / 9B47 stem input protocol

This reference describes classified stem events and diagnostic touch/force telemetry established from the supplied 9B47 firmware and AirPods Probe captures. It documents a research protocol contract; it does **not** mean LibrePods already implements the Probe's raw-input negotiation or decoder. The diagnostic services below are separate from the production `devmotion6` motion path and from the audio codec, jitter buffer and game-mode configuration.

The same established WX feature route also carries the later
[IED state/collection and driver-ring diagnostics](ied-diagnostics.md). Those
formats require their own provider identity; an IED report 2 is not a Neo force
report or a neorelay sample merely because its numeric report ID matches.

See the [research index](README.md) for scope and evidence, [capture findings](capture-findings.md) for the comparisons and marked interactions, and [host features](host-features.md) for host capabilities, provider publication and other firmware leads.

Three evidence levels are used throughout:

- **Firmware:** established in the exact hashed image at the stated offsets.
- **Observed:** present in a captured packet or supported by marked physical interactions.
- **Guard:** a conservative Probe implementation rule. A guard or scheduling delay is not presented as a firmware requirement.

All report offsets include the report-ID byte at offset **0**. Multibyte report fields are little endian unless explicitly stated otherwise. `s16` means a signed, two's-complement 16-bit value. Keep unassigned bytes, original service identity and both host and device timestamps available for later interpretation.

## Connection and logical service lifetime

### Accepted service-4 handshake

The tested connection begins with this 16-byte request:

```text
00 00 04 00 01 00 03 00 00 00 00 00 00 00 00 00
```

The supported response is 18 bytes. Its first eight bytes are `01 00 04 00 00 00 01 00`; bytes 8–9 encode version `02 00` or `03 00`, followed by eight feature bytes. The two-byte status at offsets 4–5 must be zero. The actual Probe sessions used accepted version 1.3 responses. These shapes agree with `settingsConnectPacket()` and `successfulSettingsConnectResponse()` in the repository's pinned `PacketSafety.kt`.[^source]

**Guard:** send capability, discovery and diagnostic commands only after a supported acceptance. The Probe uses an eight-second handshake deadline, checks that deadline when a response arrives as well as on its timer, and never lets a duplicate or late response restart failed setup. Eight seconds is an application timeout, not an advertised lease.

### Peer service closure is terminal

The observed six-byte request and verified success response are:

```text
Peer request:  02 00 04 00 00 00
Host response: 03 00 04 00 00 00
```

This is a type-2 logical disconnect for service 4, rather than a type-4 message with opcode zero. Preserve the request's last two bytes as an opaque word: the traced receiver does not interpret them as a reason code. A Bluetooth socket can remain open after its logical service has ended.[^close]

The RKOF client branch at `0x4b944–0x4b9e2` builds the type-3 response, invokes the disconnect callback and removes the logical record. The independent server branch at `0x4c9b6` and builder `0x4ccc0` confirm the success response. On this request, retire readiness and service bindings immediately, cancel pending GETs and writes, attempt the one response for an accepted session, and finish the capture. A failed response write must not prevent local teardown. Do **not** send ordinary type-4 restoration commands to the retired service. Record any previously changed feature state as unconfirmed.[^close]

The approximately 300-second disconnect in one comparison capture does not establish a five-minute lease, missing keepalive, competing-client takeover or firmware timeout. Its cause was not determined.[^close]

## Classified events and gesture-control routes

### Control IDs are distinct from AACP opcodes

The tested control message is:

```text
04 00 04 00 09 00 CONTROL_ID VALUE0 VALUE1 VALUE2 VALUE3
```

Thus `0x05` and `0x39` below are **control identifiers inside opcode 0x09**. They are not standalone AACP opcodes and are not the raw feature report IDs described later.[^source]

| Route | Tested requests | Meaning and evidence |
|---|---|---|
| Classified gesture delegation | Control `39 = 3f 00 00 00` | Probe's six-bit delegation request. Ordinary presses were delivered in the first Pixel capture, but that capture contained no swipe events. The repository names this control `RAW_GESTURES_CONFIG`; it does not request numeric sensor samples. |
| Button Send Mode | First control `39 = 00 00 00 00`, then `05 = 01 00 00 00` | Isolated forwarding route that delivered the marked up/down swipes and later press/hold events. The Probe spaces these two writes by at least 200 ms; that spacing is an application choice. |

For **Button Send Mode**, zero is off and **every nonzero word is on**. RKOF stores the complete control value at `0x967e8/0x967fa`, then normalizes it through a nonzero test at `0x9464e–0x94654`. In particular, `05 = 02 00 00 00` remains enabled. Do not apply a generic Boolean encoding that uses `2` for false. The swipe-family consumer at `0x16bb44` checks this mode and routes internal swipe codes through the classified-event serializer.[^button]

Keep the two routes separately selectable when comparing behavior. On normal Stop, restore previously observed control values if available. If no prior value was observed, sending `05 = 0` followed by `39 = 0` clears the diagnostic requests; it is **not** restoration of a known original state. A TX record alone does not establish peer application. These controls can temporarily change the stem's ordinary actions.[^button]

### AACP 0x19 event namespace

The classified event is eight bytes:

```text
04 00 04 00 19 00 EVENT BUD
```

| `EVENT` | Observed classification |
|---:|---|
| `03` | Swipe up |
| `04` | Swipe down |
| `05` | Single press |
| `06` | Double press |
| `07` | Triple press |
| `08` | Press and hold |

For this message, marked examples establish `BUD = 01` as left and `02` as right. The four explicit calibration vectors are `0400040019000401`, `0400040019000301`, `0400040019000402` and `0400040019000302`, respectively left down/up and right down/up. The earlier capture includes ordinary single/double/triple/hold events, and later captures corroborate single, hold and swipe classifications.[^button][^calibration][^raw14][^raw15]

These are already classified actions. They do not carry continuous force or touch position. The numeric namespace differs from the internal classifier byte in Neo report 01 / relay D1; for example, internal code `3` is an observed hold classification, while AACP event `03` is swipe up.

The later [gesture ownership analysis](evidence/implementation-opportunities/gestures/FINDINGS.md)
maps all six `0x39` bits and proves a specific native-dispatch bypass. It also
establishes single-press delegation's secondary double/triple suppression and
the shared per-host mask across both buds. The separate swipe-family consumer
and context gates prevent a universal claim that every native action is
suppressed. See the [implementation follow-up](implementation-opportunities.md)
for the original app gaps and camera integration contract. Current app behavior
is documented in [Stem controls without media playback](../../android/PROTOCOL.md#stem-controls-without-media-playback):
the local control connection, current owner/session and call state govern host
actions; media playback and the selected audio output do not.

The separate [off-ear control investigation](off-ear-controls.md) shows that
ordinary forwarding (`0x05`/`0x39`), Neo recognition and raw report cadence are
different stages. T018 retains low-rate telemetry with inactive Neo processing.
The C0/DE activation candidate is not an implemented or hardware-validated
off-ear control, and clearing C0 does not immediately restore natural state.

## Discovery, priming and provider identity

### Observed Fast Connect and reconnect sequence

The minimal tested Fast Connect message is:

```text
04 00 04 00 45 00
```

RKOF's opcode-45 branch at `0x79840` consumes no additional payload fields. It performs a connection operation and queues a derived peer value that participates in later provider-category selection. The branch does not expose a host-written category-mask byte. WX request-all and the traced RemoteHID discovery command also provide no category-mask field.[^publication]

The successful Probe sequence was:

1. Open a control connection and obtain service-4 acceptance.
2. Send the minimal `0x45` message once on that first connection.
3. Allow the Probe's roughly one-second settling interval, close only that control socket, then allow its separate roughly one-second reopen gap.
4. Open a second control connection, obtain a fresh acceptance, and run ordinary capability/notification/discovery setup there. Do not repeat `0x45` on the second connection.
5. Wait for the actual advertised providers before enabling a raw experiment.

This sequence advertised 20 providers in the first prime/reconnect capture, compared with five in the preceding no-`0x45` comparison. The first prime message is TX record 17; the later combined descriptor packet is record 172. The existing five descriptors were unchanged. The setup used the LibrePods D7 host profile on Android, without an Apple-silicon identity.[^prime]

**Observed success does not isolate a unique cause.** Active-bud and timing differences, the lifetime of the peer record and when the sensor manager refreshes its cached metadata remain relevant. The direct AACP close/reopen paths can retain the derived budget if the same peer record survives; full peer teardown clears it. A control-only close is not proved to force every required sensor-manager transition. Neither one-second interval is a peer acknowledgement or a proven minimum. No inverse for `0x45` has been established. See [host features](host-features.md) for the bounded connection/category trace.[^publication]

Classified-event readiness and raw-service discovery are separate conditions: the first 20-service catalog arrived about 33 seconds after the Probe began accepting interaction markers. An absent provider must not be replaced with a guessed ID or a relaxed descriptor check.[^prime]

### Bind services dynamically

For this firmware, the reviewed service identities are:

| Provider name | HID descriptor bytes | Descriptor SHA-256 |
|---|---:|---|
| `drvcomm` | 15 | `0e6ad4fb956d68bc2daab261359a41f6b0f8a0e1cbb888098273333ccdfa5afc` |
| `mando` | 106 | `b02050cdef1b07cdc05cabc604d6c5ea64251c59aa86d171173b6f6d8419d16d` |
| `neo` | 86 | `af745453cc088783cfcae04eb404681f099fd2eea8092cc21ae16a16d075760c` |
| `neorelay` | 226 | `798e8466ebb3aa66435042157e311675e86474bc73d8bd1d363cd59b7fd126b7` |

Require the matching advertised name, Apple `VendorID = 1452` (`0x05ac`) and exact HID descriptor. Names alone are insufficient. Advertised service IDs are dynamic. IDs `1`, `8` and `9` used in the examples are observed drvcomm/Neo/neorelay assignments, not constants in the protocol.[^prime][^wx][^rtpf]

The drvcomm descriptor is exactly:

```text
06 e0 ff 09 ff a1 01 76 08 00 95 01 81 01 c0
```

It belongs to the RKOF kind-1/internal-ID-0 service constructed at `0x118214` and `0x11a4f8`. Its descriptor header is at file offset `0x26b96c`, and the 15-byte descriptor is at `0x23b9ac`. Internal ID 0 is not the dynamic host service ID.[^wx]

**Guard:** a raw attempt requires a unique verified drvcomm/neorelay pair in the same control connection, selected sensor transport and observed `LocationID`. The pinned Probe accepts known locations 1 and 2, requires equality and, for RemoteHID, keeps the transport's side/address bit in the binding. Keep immutable provider-generation objects for the lifetime of the attempt. Reannouncement, removal or a newly ambiguous pair invalidates the attempt; do not send queued writes or cleanup to an address whose previous identity has been retired.

`LocationID`, service ID and reported model do not by themselves establish physical left/right. The A3063/A3064 changes track the reporting/active bud in these sessions. Physical attribution of the raw stream comes from marked interactions. Native Neo and neorelay are two delivery routes for the same selected stream, not proof of two simultaneous raw stems. In the 0.1.4 and 0.1.5 captures, corresponding payloads match byte for byte after the report-ID byte.[^raw14][^raw15]

In particular, **do not transplant the ordinary AACP bud-byte convention into `LocationID`**. For the tested pair, the marked captures give:

| Capture | Reported model | Raw-provider `LocationID` | Raw response correlated with | Ordinary 0x19 `BUD` for that side |
|---|---|---:|---|---:|
| 0.1.4 / 183008 | A3063 | 1 | Right-side actions | 2 |
| 0.1.5 / 190311 | A3064 | 2 | Left-side actions | 1 |

These are session-scoped observations, not a model-to-side or location-to-side rule for every pair. The two identifier namespaces already differ in the observed examples.[^raw14][^raw15]

## WX report framing

The WX envelope uses AACP opcode `0x17`, the little-endian 32-bit descriptor `0x00100000`, a little-endian 16-bit protobuf-body length, and the body:

```text
04 00 04 00 17 00 00 00 10 00 LEN_LO LEN_HI <protobuf body>
```

Top-level protobuf field 1 is the sender's sequence value; field 2 carries log/type metadata. These are independent stream metadata, not request handles. Omitted scalar zero values are valid. The later captures show peer-sequence wrap at 16,384, but this observation does not add transaction correlation.[^wx][^raw14]

### Feature messages

Each operation is a length-delimited submessage in the stated top-level field:

| Operation | Top-level field | Nested field 1 | Nested field 2 | Nested field 3 |
|---|---:|---|---|---|
| SET request | 8 | Service, `uint32` | Report type, `uint32` | Full report, `bytes` |
| SET response | 9 | Service, `uint32` | Status, `uint32` | Absent |
| GET request | 10 | Service, `uint32` | Report type, `uint32` | Report ID, `uint32` |
| GET response | 11 | Service, `uint32` | Status, `uint32` | Full report, `bytes` |

Use report type **2** for the feature operations below. SET bytes include the report ID. GET requests carry the ID as a scalar and have no requested-length or report-payload field. GET response bytes include the ID followed by its value, **without a report-type prefix**. This differs from the internal/raw RemoteHID framing.[^wx]

Status is unsigned 32-bit. An omitted status means zero/success. Any nonzero status is failure; accompanying bytes must not be accepted as a valid feature value. For example, SET-response body `08 09` is service 9 with omitted zero status. It means the provider reported successful completion, not merely that the packet was routed. It still does not establish report delivery.[^wx]

Static schema example, GET report `82` from the currently discovered service 1, using arbitrary TX sequence 42:

```text
04 00 04 00 17 00 00 00 10 00 0b 00 08 2a 52 07 08 01 10 02 18 82 01
```

A schema-valid response with independent peer sequence 43, log metadata 3 and value zero is:

```text
04 00 04 00 17 00 00 00 10 00 0c 00 08 2b 10 03 5a 06 08 01 1a 02 82 00
```

These full envelopes are generated fixtures, not a quoted live request/response pair. Later hardware captures independently returned `82 00`, `82 01`, FA, D1 and D2 values through field 11.[^wx][^raw14]

**Guard:** permit one outstanding GET. Match current connection, immutable provider, transport/address, report ID, exact length and allowed value. Require unique fields of the proper protobuf wire type and bounded unsigned values. Do not use a peer sequence, a SET response or an unrelated provider response to complete the GET. Enforce the deadline on receive as well as timer callbacks. Probe uses 1,200 ms and one raw attempt per connection; timeout/error cancels the attempt, without automatic retries or unknown-state fallback writes.

### Descriptor and input messages

Observed WX field 5 carries a service descriptor submessage: field 1 is its service ID and field 2 its encoded dictionary. The dictionaries expose provider identity and HID descriptors. Field 4 with an empty submessage requests the catalog; it is not a request to change the firmware's internal category mask.[^publication]

The raw captures carry inputs in top-level field 7, with nested field 1 identifying the service and nested field 3 holding the full report including its ID. Preserve both fields. The generic WX decoder also supports packed field-3 records used by other input paths; their existence does not make the production motion stream a stem stream.[^raw14][^raw15]

## Feature state and raw-input negotiation

### The independent driver gate

RKOF's RTP input callback at `0x11a8f0` checks bit 0 of global `0x20114108 + 0x74` (`0x2011417c`) before forwarding inputs to their host-side HID object. The matching drvcomm feature controls that gate:[^wx]

| Operation | Full report | Valid total length |
|---|---|---:|
| Read gate | GET ID `82`; response `82 00` or `82 01` | 2 bytes |
| Enable | `82 01` | 2 bytes |
| Disable | `82 00` | 2 bytes |

The SET branch at `0x118c50` normalizes a nonzero second byte to 1; GET at `0x118d86` returns the current byte. Restrict guarded readback to 0 or 1. Firmware startup zeroing is not evidence that the gate is still zero when a host connects. Read it before changing it. The gate affects RTP HID forwarding generally, so preserve an already-enabled value rather than blindly clearing it on exit.[^wx]

The first successful raw capture read `82 00` at RX record 209, sent `82 01` at TX record 261, received its successful SET response at 262, and first received input at packet 265, approximately 54.395 ms after the enable TX. GET readback `82 01` followed at packet 383. This establishes the missing gate in that session; it does not retroactively establish its value in earlier sessions that never read it.[^raw14]

### Neo selector, generation and relay mask

| Feature | Owner | Full GET response / SET report | Contract |
|---|---|---|---|
| `D1` | Neo, reachable through neorelay | `d1 <selector>` | Exactly 2 bytes. Selector range 0–12. Save the current selector before changing it. |
| `D2` with selector 1 | Neo, reachable through neorelay | `d2 <8-byte LE value>` | Exactly 9 bytes. Parameter 1 accepts 64-bit 0 or 1 and gates telemetry generation. Select and verify D1 = 1 before accessing it. |
| `FA` | neorelay | `fa <mask>` | Exactly 2 bytes. Read/write the stored relay mask. |

D1/D2 are **feature reports** in this section. Input reports with the same IDs have different lengths and meanings. A feature response must never be treated as an input event just because it starts with D1 or D2.[^rtpf]

The RTPF neorelay handler at `0x27eec` handles FA itself and forwards other feature requests to Neo. D1 SET is `0x275f2`; D2 SET is `0x27606`, with parameter-1 handling at `0x2763a`. The telemetry builder at `0x29b48` tests that full stored 64-bit parameter against 1. D1 GET returns two bytes through `0x272ce/0x27382`; D2 GET for selector 1 returns nine bytes through `0x2725a/0x273e4/0x27382`. D2 GET with selector 0 is invalid.[^rtpf]

FA selects the following forwarding families:

| Mask bit | Source | Relayed input ID |
|---:|---|---:|
| `01` | Mando | Original Mando ID |
| `04` | Neo 01 | D1 |
| `08` | Neo 02 | D2 |
| `10` | Neo 03 | D3 |
| `20` | Neo 04 | D4 |
| `40` | Neo 05 | D5 |
| `80` | Neo 06 | D6 |

The diagnostic mask `FD` selects these seven bits and does not request bit `02`. Use `prior_mask | 0xfd` if preserving an existing mask. The RTPF mask handler stores the requested byte even if a callback-registration helper fails. Therefore a successful FA readback cannot by itself prove a functioning stream.[^rtpf]

### Guarded order used by the successful Probe

The dependencies are deliberate:

1. Bind the unique verified drvcomm/neorelay pair. GET and record prior **82**, **FA** and **D1**.
2. If necessary, SET D1 to 1. **GET D1 and require 1** before reading or writing D2. A successful-looking D2 value from a different selected parameter is not sufficient.
3. GET D2 and record the full eight-byte parameter-1 value. The pinned guard accepts only 0 or 1.
4. Enable generation if needed with `d2 01 00 00 00 00 00 00 00`; GET D2 and require 1.
5. Request the preserved relay mask; GET FA and require the exact requested mask.
6. Enable drvcomm 82 only if its prior value was 0; GET 82 and require 1. **The driver gate is enabled last.**
7. Record successful configuration readback separately from the first actual input report.

If any required baseline, selector verification or readback fails, cancel pending work and restore only the settings already changed for which a prior value is known. In particular, a failed selector SET must never release D2 access. The current Probe uses at least 200 ms between scheduled commands; this is a bounded diagnostic policy, not a measured protocol minimum.[^probe]

The three relay requests `D1=1`, `D2=LE64(1)` and `FA=FD` already received successful SET responses in the earlier no-input capture: TX 208/212/216, RX 209/213/218. Their validity was not the missing piece. The separate driver gate explains why feature completion, configuration readback and input delivery must remain distinct observations.[^failedraw][^raw14]

### Restoration and failure boundaries

For an intact provider binding, restore only known changed values. The Probe pauses a changed relay mask with `FA=0`, restores parameter-1 generation, restores the prior selector, restores a nonzero prior relay mask where needed, and restores a changed driver flag **last**. A driver flag that was already 1 is preserved. If the selector was changed but its D2 baseline never became valid, restore the selector without writing D2.[^probe]

Normal Probe cleanup is a bounded series of restoration requests. It has no final GET readback. Successful SET responses establish provider-reported completion; they do not upgrade this to readback-confirmed restoration. When the connection or provider identity is lost, do not write to the retired address and do not claim restoration. A peer service-4 disconnect has the stricter terminal behavior described above.[^close][^wx]

Some inputs can already be in flight when Stop is requested. Preserve raw RX during the closing grace period and distinguish packet receive time from the order in which the worker logs records. In the 0.1.5 capture, all 25 literal inputs without decoded records were logged after Stop; one had been received just before Stop and queued. This was an explained terminal tail, not unexplained loss in the active decoder.[^raw15]

## Input report layouts

Dispatch on **verified provider identity + report ID + exact length**. In particular, neorelay input ID `02` is Mando data, whereas native Neo input ID `02` is force telemetry. Never use an ID-only decoder.

The Neo descriptor declares input IDs 01/02/03/04/05/06/07 with lengths 20/28/11/94/35/70/101 bytes. The neorelay descriptor declares input IDs `0x01–0x12` and `0xD1–0xD3`; D4/D5/D6 are nevertheless established by the firmware callback remapping and observed raw deliveries. Their lengths come from the corresponding Neo serializers. An absent D4/D5/D6 descriptor entry is not permission to accept arbitrary lengths.[^rtpf][^sensors]

### Mando samples

For the reviewed Mando layout, and its original-ID neorelay route, report ID `n` in 1–8 carries `n` signed readings and has total length `13 + 2*n`:

| Offset | Width | Interpretation |
|---:|---:|---|
| 0 | 1 | Report ID / number of readings, `n` |
| 1 | 2 | Raw prefix word; no counter meaning is assigned here |
| 3 | 2 | Channel mask |
| 5 | 8 | Raw SCM source metadata pair, packed as a little-endian `uint64`; physical units remain unproved |
| 13 | `2*n` | `n` consecutive `s16` readings in wire order |

Actual raw captures contain short ID 02 reports, 17 bytes, and expanded ID 07 reports, 27 bytes. Preserve the channel mask and wire order; these observations do not establish electrode names, physical force/capacitance units or a universal mapping from channels to a physical stem.[^sensors][^raw14][^raw15]

### Common Neo header and timing

The observed Neo 01/02/04/05/06 and relay D1/D2/D4/D5/D6 reports share:

| Offset | Width | Interpretation |
|---:|---:|---|
| 0 | 1 | Original native or relay report ID |
| 1 | 1 | Report counter, unsigned; preserve wrap |
| 2 | 8 | Adjusted device-clock value; preserve as raw ticks |

Counters and device time belong to the sensor stream; WX sequence and host receipt time belong to the transport. Keep all of them separately. The captures show approximately 60 reports per second in the continuous sample/force/combined-touch streams and timestamp increments around 16,666 ticks. The aggregate ratio is consistent with approximately one microsecond per tick. Use raw tick names, or label a one-microsecond graph conversion as inferred. Host packet arrivals are batched and are not acoustic or end-to-end gesture latency measurements.[^sensors][^raw14][^raw15]

The later clock trace follows the header read to MMIO `0x44080008/0x4408000c`,
retaining 48 raw bits before a signed software offset. Its initialized scale
field is `1,000,000`, but the header read does not invoke the scale-conversion
methods. An optional backward-adjustment hold can return the same adjusted
value until raw time advances beyond the backward gap. This is proved by
controlled execution, not observed as the cause of a live repeated report.
The adjusted header value must not be restricted to 48 bits or equated with
Mando's separate SCM source pair.[^stem-time]

### Classified and physical stem events: Neo 01 / relay D1

**Exact total length: 20 bytes.**

| Offset | Width | Interpretation |
|---:|---:|---|
| 1 | 1 | Report counter |
| 2 | 8 | Adjusted device-clock value at report dispatch |
| 10 | 1 | Raw edge code |
| 11 | 1 | Raw internal classifier code |
| 12 | 8 | Raw little-endian `source_frame_word`: normalized SCM channel-1 metadata, carried through the input frame unchanged |

The final eight bytes are separate from the header clock at bytes 2–9. The
firmware copies Mando message words `+5/+9` into the input frame, retains them
at Neo engine `+0x30/+0x34`, and serializes that pair at report bytes 12/16.
The header pair is obtained through an adjustable-clock read when dispatching
the report.[^stem-completion]

The upstream trace now identifies the tail's source: the SCM decoder takes two
receive-ring metadata words, uses the second as low32, and masks the first with
`0x1fffffff` for high32. Mando's channel-1 callback saves the pair. The later
channel-0 data-read callback uses that saved pair rather than its own supplied
timestamp-shaped arguments. It then reaches message `+5/+9` and this report
unchanged. This establishes origin and packing, not a physical sample timestamp
or usable latency difference: units, common epoch, synchronization and reset
continuity remain unverified. The mask does not establish 61 meaningful counter
bits, and consumers should not mask an already delivered report value again.[^stem-time]

| Edge code | Classifier condition | Decoded category |
|---:|---|---|
| 1 | Any preserved value | Physical down edge |
| 2 | Any preserved value | Physical up edge |
| 0 | Nonzero | Classified gesture, not a physical edge |
| Other, or 0 with classifier 0 | — | Unknown; preserve both bytes |

The internal classifier namespace has the following 9B47 mappings. Four names
have marked raw-capture correlations. Double and triple click are now named by
the firmware's classifier completion paths; they were absent from those raw
captures and have not received new live validation.[^raw14][^raw15][^stem-completion]

| Internal code | Name | AACP 0x19 conversion | Evidence for name |
|---:|---|---:|---|
| 1 | Single press | 05 | Marked capture; named firmware path |
| 2 | Double press | 06 | Named firmware `DoubleClick` completion path |
| 3 | Press and hold | 08 | Marked capture |
| 4 | Triple press | 07 | Named firmware `TripleClick` completion path |
| 5 | Swipe up | 03 | Marked capture |
| 6 | Swipe down | 04 | Marked capture |

RTPF's double/triple completion paths write 2/4 into the same classifier byte
that becomes report byte 11. RKOF's shared conditional forwarding table maps
internal values 1–6 to `05 06 08 07 03 04`; this conversion is distinct from
unconditional host delivery. Preserve firmware-derived name provenance for
codes 2 and 4 and retain unknown future values as raw bytes.[^stem-completion]

Do not label every D1 record “squeeze”; swipes can produce an edge-0
classification with no down/up pair. Probe 0.1.5 retains `edge` and
`gesture_internal`, adds `event_kind`, and records its capture-derived
gesture-name provenance as `observed_marker_correlation_9B47`.[^raw14][^raw15]

### Force: Neo 02 / relay D2

**Exact total length: 28 bytes.**

| Offset | Width | Interpretation |
|---:|---:|---|
| 10 | 2 | Original force reading, `s16` |
| 12 | 2 | Processed force, `s16` |
| 14 | 2 | Force baseline, `s16` |
| 16 | 2 | Adjacent baseline state; preserve raw |
| 18 | 1 | Algorithm state code; numeric meaning remains unassigned |
| 19–24 | 6 | Preserve raw |
| 25 | 1 | Flags; preserve raw rather than treating every bit as established |
| 26–27 | 2 | Preserve raw |

Firmware support is specific: RTPF `0x26d4a` copies 18 bytes to report offset 10; `0x285c8` reads processed force with a sign-extending halfword load; `0x284b0` does the same for baseline. The telemetry rotation/store at `0x29bc4/0x29bc8` puts original/processed at offsets 10/12, while `0x29bba` puts the baseline at offset 14. The neighboring baseline halfword is separately cleared at `0x29ae4` and must not be merged into a 32-bit baseline.[^sensors]

Literal first-force example from raw capture 0.1.4, RX packet 265:

```text
d2 3c 72 9d 09 df 00 00 00 00 ab f3 fd ff aa f3 00 00 01 d2 00 07 00 00 00 00 38 11
```

The triplet is **−3157, −3, −3158**. Unsigned readings `65533` and `62378` would merely be the two negative words reinterpreted as unsigned; they are not physical spikes. Also, processed force is **not** simply original minus baseline: here that subtraction is +1, whereas processed force is −3. The firmware calibrates/transforms the values. Newtons, grams and a universal scaling factor have not been established.[^sensors][^raw14]

For compatibility with older exports, Probe 0.1.5 keeps `processed_force_u16` and `baseline_u16` as explicitly marked **raw-word** fields and adds authoritative `processed_force_s16` and `baseline_s16`. Messages use signed values. Its existing `water_lockout` display extracts bit 5 of byte 25, but the bounded sensor-layout review did not independently verify that semantic label; a reusable decoder should preserve the flag byte rather than cite this review as proof of the name.[^sensors]

### Compact touch: Neo 05 / relay D5

**Exact total length: 35 bytes.**

| Offset | Width | Interpretation |
|---:|---:|---|
| 10 | 8 | Context word from configuration `+0x1a8/+0x1ac`; preserve raw |
| 18 | 8 | Context word from touch object `+0x158/+0x15c`; preserve raw |
| 26 | 2 | Original touch reading, `s16` |
| 28 | 2 | Adaptive touch baseline, `s16` |
| 30 | 2 | Transformed/calibrated touch reading, `s16` |
| 32 | 2 | Transformed reading minus baseline, `s16` |
| 34 | 1 | Touch algorithm state code |

The serializer `0x26e22` copies 25 bytes from telemetry `+0x67` to report `+10`. Builder `0x29e84–0x29ed2` places the four halfwords and state. The signed calibration helper ends with `SXTH` at `0x2c51a`; the delta subtraction/store is `0x2b13e–0x2b144`, followed by signed use at `0x2b15e`. This supports the numerical names without establishing capacitance units.[^sensors]

Literal compact-touch example, 0.1.4 RX packet 265:

```text
d5 3b fe 9e 09 df 00 00 00 00 01 00 00 00 00 00 00 00 01 00 00 00 00 00 00 00 c8 fd 7f 04 81 04 02 00 01
```

It gives original **−568**, baseline **1151**, transformed **1153**, delta **+2**, state **1**. The first raw reading begins at offset **26**, not 25. D5 has no direct trajectory field. All 22,562 D5 reports in the 0.1.4 literal relay stream and all 11,398 in the 0.1.5 stream satisfy `s16(transformed - baseline) == delta`, including raw shutdown tails.[^raw14][^raw15]

### Trajectory and vector touch: Neo 04 / relay D4

**Exact total length: 94 bytes.**

| Offset(s) | Width | Interpretation |
|---|---:|---|
| 10, 18 | 8 each | Two context words; preserve raw |
| 26 | 1 | Touch algorithm state code |
| 27, 29, 31 | 2 each | Original three-channel vector, `s16` |
| 33, 35, 37 | 2 each | Adaptive baseline vector, `s16` |
| 39, 41, 43 | 2 each | Transformed vector, `s16` |
| 45, 47, 49 | 2 each | Transformed-minus-baseline vector, `s16` |
| 51 | 2 | Relative trajectory candidate, internal float × 100 stored as `s16` |
| 53 | 2 | Excursion/range candidate, internal float × 100 stored as `s16` |
| 55 | 2 | Adaptive-threshold candidate, internal float × 100 stored as `s16` |
| 57, 59, 61 | 2 each | Further internal floats × 100; semantic names unassigned |
| 63–93 | 31 | Preserve raw |

Serializer `0x26d00` copies telemetry `+0x13`, length 84, to report `+10`; builder `0x29d02` constructs this block. It reads the trajectory candidate from touch object `+0x22c`, the excursion from `+0x240` and threshold from `+0x164`. Helper `0x2ec9e` multiplies by the `100.0f` constant at `0x2a09c`, converts to a signed integer and stores a halfword. The extrema/excursion path is bounded by `0x2bf98–0x2bfde`; the threshold producer is `0x2c25c`.[^sensors]

The offset-51 trace tracks marked directional swipes in both captured physical-side experiments; detailed trial selection and orientation evidence belong in [capture findings](capture-findings.md). Preserve `trajectory_scaled_s16` with scale 100 and label any display as internal/uncalibrated. This is not established distance in millimetres, an absolute touch origin or a firmware-independent coordinate system. Offsets 53 and 55 should not be plotted as additional position samples.[^raw14][^raw15]

All 882 D4 reports in the 0.1.4 literal relay stream and all 2,412 in the 0.1.5 stream satisfy the three componentwise signed transformed-minus-baseline relations.[^raw14][^raw15]

### Mixed touch: Neo 06 / relay D6

**Exact total length: 70 bytes.** This is a separate layout, not D5 with extra bytes.

| Offset(s) | Width | Offline firmware interpretation |
|---|---:|---|
| 10, 18 | 8 each | Two context words; preserve raw |
| 26 | 1 | State code |
| 27 | 2 | Original single-channel touch reading, `s16` |
| 29 | 2 | Single-channel adaptive baseline, `s16` |
| 31 | 2 | Single-channel transformed reading, `s16` |
| 33 | 2 | Single-channel baseline-relative delta, `s16` |
| 35, 37, 39 | 2 each | Original three-channel vector, `s16` |
| 41, 43, 45 | 2 each | Baseline vector, `s16` |
| 47, 49, 51 | 2 each | Transformed vector, `s16` |
| 53, 55, 57 | 2 each | Baseline-relative delta vector, `s16` |
| 59–69 | 11 | Additional diagnostics; preserve raw |

Serializer `0x26e46` uses telemetry `+0x80`, length 60; construction is `0x29c1c–0x29cda`. The offline extractor's scalar and vector subtraction checks pass all 384 D6 reports in 0.1.4 and all 212 in 0.1.5. **Offset 51 in D6 is the third transformed vector component, not the D4 trajectory.**[^sensors][^raw14][^raw15]

Probe 0.1.5 deliberately retains D6 as an opaque 70-byte touch record. The table records verified offline research for future work; it does not claim that these fields are already exposed by the test app or LibrePods.

## Validation and implementation boundaries

The 0.1.5 decoder audit matched every one of 70,204 decoded input records to literal WX bytes, including complete dictionaries and source identities: 1,078,859 expected field values, zero mismatches. It also checked that no compact-touch fields leaked into D4/D6 and that negative force/touch values remained signed. The separate offline extractor verifies the RTPF hash and 23 instruction/data anchors before processing a capture.[^raw15][^sensors]

A future implementation should retain these distinctions:

- Provider discovery, successful SET completion, successful GET readback and actual input delivery are separate observations.
- Feature report IDs and input report IDs share numbers but not message kinds or layouts.
- AACP classified-event codes and Neo internal-classifier codes are separate namespaces.
- Native and relay copies are separate deliveries of matching content, not separate physical stems. Keep both in raw evidence; choose a documented canonical route for aggregate plots.
- A physical action label is external experimental metadata. It must not be manufactured from model number, `LocationID` or service ID.
- Known restoration, requested restoration without readback and unconfirmed state after identity/connection loss require different status wording.

No normal motion, audio or host-feature setting follows automatically from this diagnostic contract. Further integration requires its own lifecycle, interference and hardware validation.

## Evidence locators

The filenames below identify the original research artifacts and private input archives. Firmware and private captures are supplied separately and are not embedded in this document. The [index](README.md) and [capture findings](capture-findings.md) identify the compact evidence committed with this reference. A firmware address is an evidence locator in the exact image, not a host packet field or a suggested direct-memory write.

[^source]: Repository baseline `11280f29db30da3d5f56c2c56a614217b1e9951e`: `android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/PacketSafety.kt`, `packet/AACPPacket.kt`, `types/ControlCommand.kt`, and `AACPManager.kt`. In particular, the connect validator specifies the accepted 18-byte shape, and `ControlCommand` serializes one identifier plus four value bytes.

[^wx]: `rkof.bin`, 2,546,848 bytes, SHA-256 `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd`. Research files: `wx_findings.md`, `wx_protocol_evidence.json`, `wx_bounded_disassembly.txt`, `wx_extract_evidence.py` in the Probe source's `docs/raw-forwarding/`. Main anchors: service construction `0x118214/0x11a4f8`; descriptor `0x23b9ac`, header `0x26b96c`; gate callback `0x11a8f0`, SET `0x118c50`, GET `0x118d86`; WX schema `0x1da4a4`; SET request/response callbacks `0x186a64/0x186ae4`, encoders `0x186334/0x186384`; GET callbacks `0x186ba8/0x186bf8`, encoders `0x1863f4/0x186450`; provider SET completion/status `0x118bce–0x118c22`, `0x1884e0–0x1884e2`, `0x188680`.

[^rtpf]: `rtpf.bin`, SHA-256 `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`. Research files: `rtpf-raw-requests.md`, `rtpf-raw-request-evidence.json`, `rtpf-raw-request-disassembly.txt`, `extract_rtpf_raw_evidence.py` in `docs/raw-forwarding/`. Provider record `0x3a074–0x3a07c`, descriptor `0x33964`; handler `0x27eec`; FA length/read/store `0x27f0e–0x27f50`, `0x27fce`; Neo remapping `0x28026–0x2808a`, Mando callback `0x28180`; selector/generation SET `0x275f2–0x2763a`; GET `0x2725a`, `0x272ce`, `0x2737e–0x273e8`; generation condition `0x29b48–0x29b5e`.

[^sensors]: Same pinned RTPF image as the previous note. Research artifacts: `sensor-layout-findings.md`, `sensor-layout-evidence.json`, `firmware-proof.txt`, and `extract_sensor_layout.py` in `docs/raw-input/`; the extractor checks 23 byte anchors. Bounded producer/serializer paths are stated beside each table. The corresponding 0.1.5 numeric rerun is `firmware/sensor-layout-evidence.json` in `probe015-decoder-audit`.

[^close]: Same pinned RKOF image as [^wx]. `SERVICE-DISCONNECT-9B47.md`, `service-disconnect-evidence.json`, `service-disconnect-disassembly.txt`, `extract_service_disconnect.py`. Client receive/ACK/retirement `0x4b818–0x4ba12`, server receive `0x4c8b8–0x4ca18`, response builder `0x4ccc0`, normal sender `0x4d050–0x4d106`, completion/retirement `0x4cd48–0x4cdd4`. Observed private input: `AirPodsProbe-20261208-134922-9a63895b-add73dc1.zip`, SHA-256 `e14b4cb7bb4dab788658569be66b7f2552aa4988f27c5536db041f3244ce15c2`; disconnect at 300.137271 seconds. Its later markers cannot establish post-disconnect gesture behavior.

[^button]: Same pinned RKOF image as [^wx], control-05 store `0x967e8/0x967fa`, Boolean consumer `0x9464e–0x94654`, swipe-family consumer `0x16bb44`. `PIXEL-CAPTURE-2026-12-08.md` identifies the first Probe 0.1.0 capture by SHA-256 `15c7916136cb4f5d3019f4347f1a164fea9e084cd5f92916cd4b5036b0458f3c`: nine classified press/hold events, no 03/04 packets, and no raw provider. Later isolated-route evidence is in `CALIBRATED-SWIPES-2026-12-08.md` and the captures below.

[^calibration]: `AirPodsProbe-20261208-123055-8adee979-55cae07e.zip`, SHA-256 `624f3214a1b0a1317f2286489f969d62c49b389b70688485aa16245bd8535429`; `CALIBRATED-SWIPES-2026-12-08.md`. Four marked RX vectors at 9.544, 16.468, 29.987 and 37.894 seconds establish the AACP event/bud mapping. Marker-to-packet gaps include human action time and are not latency measurements.

[^publication]: Same pinned RKOF image as [^wx]. Research files under `docs/firmware-publication/`: `publication-followup.md`; `wire-edge/findings.md`, `category-propagation-evidence.json`; `wire-edge/remotehid/findings.md`, `wire-edge-evidence.json`; `wire-edge/remotehid/lifecycle/budget-lifecycle.md`, `budget-lifecycle-evidence.json`; corresponding bounded disassemblies/extractors. Main anchors: opcode `0x79840`, connection action `0x5fb20/0x31240`, derived-value callback `0x7a086`, peer setter/getter `0xa7e64/0xa7e88`, manager snapshot `0xebcbc–0xebd18`, category configuration `0xf5b30–0xf5b7c`; WX request-all `0x18684c`, exact internal discovery length check `0x18843c`; AACP close/reopen metadata paths `0xab7f4/0xab37a`, full peer erasure `0xa73ac–0xa73bc`. These traces qualify causal interpretation of the live priming sequence.

[^prime]: `AirPodsProbe-20261208-164613-f11001c8-c96c9da0.zip`, SHA-256 `8ecdb41d4d70811bcd17998b311fdfc3852d27fc5c81081a11987432ae1986e5`; `AirPodsProbe-0.1.3-Prime-Service-Discovery-20261208.md`. Key records: TX 17; descriptor packet 172 and target descriptor records 174/178/180; raw availability 181. No raw feature request was sent in that session. Comparison: `AirPodsProbe-20261208-160153-2a3eaa99-50b19279.zip`, SHA-256 `cf852398dbaff6afe465e55d3e527f829c541fa945af2f58086f41c89cec235e`.

[^failedraw]: `AirPodsProbe-20261208-172306-8267bec9-dfd1c291.zip`, SHA-256 `404bcae51e13f7e3b9d1cb72d272bb184d3034291077d32463afe093177e1cf3`; `RAW-REQUEST-CAPTURE-2026-12-08.md`. D1/D2/FA TX records 208/212/216, success replies 209/213/218; no WX input fields 3/7. This precedes driver-gate readback and must not be used to assert the unobserved earlier gate value.

[^raw14]: `AirPodsProbe-20261208-183008-4fcee5ef-596b0af0.zip`, SHA-256 `bcd2c6476dbba3896e1176602e8ffb1c92fbe5b420f81c2f2aa6a0865e399294`. Probe artifacts: `RAW-STEM-CAPTURE-2026-12-08.md`, `docs/raw-input/wire-findings.md`, `wire-audit.json`, `marker-findings.md`, `marker-analysis.json`, `sensor-layout-evidence.json`. Baseline/verification GET replies: records 209, 215, 221, 231, 237, 247, 257, 383; gate TX 261, successful SET response 262, first input packet 265. D1 classifier examples: packet 78890/code1, 91933/code3, 100307/code5, 104011/code6. Literal totals and marked-action subsets are deliberately separate in these artifacts.

[^raw15]: `AirPodsProbe-20261208-190311-36e18445-d70be9f4.zip`, SHA-256 `d9356bbb031ac1b28e257194d80de7071ee1db06a7aca6e6b751e3795b5c5a6b`. `probe015-decoder-audit/FINDINGS.md`, `decoder-audit.json`, `audit_decoder.py`, `extract_sensor_layout.py`, `firmware/sensor-layout-evidence.json`, plus the marked-side results summarized in [capture findings](capture-findings.md). All 70,204 decoded inputs match their literal payloads. Stop is record 126084; the 25 unmatched literal inputs are in packets 126098–126107, all logged after Stop. The final input receipt is 284.026296363 seconds. The 45 classifier/edge records per route use only raw code pairs `(1,0)`, `(2,0)`, `(0,1)`, `(0,3)`, `(0,5)`, `(0,6)`.

[^probe]: AirPods Probe 0.1.5 `ProbeProtocol.java`, SHA-256 `601b521d900d6cd6376a4bab4f8ff4d5b923188cc720005ceffdefcf1602ca83`. Its `RawRead`, `afterGet`, `featureReply`, provider-generation checks and `stopRaw` define the guarded sequence described here. These are implementation decisions, not newly inferred wire fields. The portable extractor scripts are offline research tools and are not substitutes for this live connection/state-management contract.

[^stem-completion]: Same pinned 9B47 RTPF/RKOF images as [^rtpf]/[^wx].
    [Stem completion and source-word evidence](evidence/protocol-audit-20261211/stem/FINDINGS.md),
    `verify_stem_completion.py`, `verified/verification.json` and
    `verified/bounded-proof.txt`. Named completion paths RTPF `0x28ad4/0x28af6`,
    classifier store `0x2ee1a`, output `0x293ea–0x293f6`; RKOF conversion table
    `0x24266c` and normal forwarder `0xe95ba–0xe95e2`; frame-word chain RTPF
    `0x25e16–0x25e26`, `0x266a2–0x266b6`, `0x26704–0x26716`,
    `0x26ce4–0x26cf4`, separate dispatch clock read `0x26cb8`.

[^stem-time]: [SCM source pair and adjustable header clock](evidence/protocol-followup-20261211/stem/FINDINGS.md), with [source verification](evidence/protocol-followup-20261211/stem/verified/verification.json), [metadata replay](evidence/protocol-followup-20261211/stem/replay-results.json) and [clock replay](evidence/protocol-followup-20261211/stem/header-clock-replay-results.json). The same pinned RTPF image is used; units, epoch and clock equivalence remain unproved.
