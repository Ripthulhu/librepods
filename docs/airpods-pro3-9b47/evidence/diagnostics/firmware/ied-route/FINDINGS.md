# IED collection and wear-state queries through the existing WX route

8 December 2026. Bounded static review of the supplied AirPods Pro 3 / 9B47
RKOF and RTPF images. No device requests, app edits, repository changes or
modifications to prior evidence were performed by this review.

## Result

The previously proved native IED collection operations now have a concrete
route through the test app's established WX feature transport:

- Discover the Apple **ied** provider by name and exact descriptor.
- Send the already supported WX feature SET encoding, report type 2, with
  complete report bytes **E9 00** to start a collection and **EA 00** to flush
  and stop it.
- An output interval is **analytics HID input report 13**, total 85 bytes. It
  belongs to the separately advertised analytics provider, not the IED input
  report namespace.

These are supported candidates for an explicitly initiated, owned experiment.
They have not yet been observed succeeding on the user's hardware. The route
does not check the feature ID against the IED HID descriptor: the descriptor
advertises only feature1, but the concrete provider passes the report bytes to
the native IED handler without that whitelist. Runtime endpoint readiness,
request admission, queue execution, normal IED source sampling, the reporter
pointer, and incoming forwarding still determine success.

An additional useful result is a **read-only current wear-state GET D9**. Its
full native response is two bytes, **D9 followed by the state byte**. The earlier
description of a one-byte getter referred to its payload: the shared return
adds one for the preserved report ID. This is a separate read from collection
state; it cannot tell the app whether someone else had started an E9 interval.

## Source identity and reproducibility

| Source | Bytes | SHA-256 |
|---|---:|---|
| rkof.bin | 2546848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| rtpf.bin | 238176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |

TEXT offsets below are image offsets. RTPF DATA maps image `0x38000` to
RAM `0x20a00000`; RKOF DATA maps image `0x260000` to RAM `0x20000000`.
The original images are not distributed here.

`verify_ied_route.py --rkof /path/to/rkof.bin --rtpf /path/to/rtpf.bin --out /fresh/output`
uses only Python's standard library. The recorded run passed full-image hashes,
41 instruction anchors, 17 direct branch targets, 11 pointer/literal words,
eight selector targets and ten state names. It records hashes of 36 bounded
ranges. Optional `--disassemble` uses Capstone to regenerate `bounded-proof.txt`.
Those receipts support the manually reviewed paths; they do not execute firmware
or prove delivery on a physical device.

## 1. Concrete service binding

The exact IED descriptor is 41 bytes at RTPF `0x31cd8`, SHA-256:

`47121bd57a15da27cd92be6dd17403cdb672eaf830ea43c2b75efdac67f4a74e`

```text
0600ff0937a101850105200a0e0395017520b1020600ff0925a1010600ff092585027630058102c0c0
```

The successful service-catalog fixture already contains `AccessoryService=ied`,
VendorID 1452 and this descriptor. Its dynamic service ID was7 and LocationID2
in that capture. These values do not establish permanent service IDs or physical
left/right names. Bind the current connection, exact service identity, current
announcement generation and matching observed location. Reannouncement retires
the old identity even if the numeric service ID is reused.

For collection, require an exact analytics provider in the same scope as well:
descriptor SHA-256 `a94deda9e75f623d47c81e3dd1628c98233c5391406b66088fa0fe115724c821`.
The earlier captures establish raw incoming routing with the verified driver82
gate enabled. Require that state through the existing raw experiment rather
than introducing a second uncoordinated owner of driver82.

The native IED registration uses internal ID1 at RTPF `0x2e102–0x2e104`.
Its table begins at initialized RAM `0x20a01fc0` (file `0x39fc0`): handler
`0x221c9`, descriptor pointer `0x31cd8` and descriptor length41 are at
file `0x39fd4/+4/+8`. The internal ID1 is not the WX dynamic service ID.

## 2. WX SET reaches the native IED handler

The existing schema uses top-level field8 with nested fields1=service,
2=reportType and3=complete report bytes. Field9 returns service and status.
Use the established feature report type2. The new bounded path is:

| Stage | Concrete evidence |
|---|---|
| WX decoder | RKOF `0x186a64` uses schema `0x1da384`; bytes callback `0x186d44` copies the complete length-bounded report. It builds internal kind3 and stores reportType at packet byte4. |
| Relay SET dispatch | `0x188432` selects kind3. `0x188466` checks the current service identity; `0x1884c4` loads the provider from relay+0x38. `0x1884d2–0x1884e0` passes reportID, full report pointer and full length through provider slot+0x7c. |
| Concrete provider | Constructor `0x11a94e–0x11a952` installs vtable `0x23b928`; slot+0x7c is `0x11a8bd`. Node pointer is installed at provider+0x34 by `0x11a9a6`. |
| Feature adapter | `0x11a8bc` loads that node and tail-calls `0x118b84`. It drops the report-type argument; there is no descriptor lookup or report-ID whitelist in this adapter. |
| Native submission | The nonlocal-provider branch at `0x118bce` passes operation0x80 and the original full report pointer/length into `0x118798`. That helper rejects lengths above500 and checks ring admission before copying the request. E9/EA are each two bytes. |
| Native dispatch | RTPF frame consumer `0x186ec–0x18716` checks its transport header and selects the registered internal service through `0x188b0`. Registration `0x18b6c` installs common callback `0x1560d` plus the service callback pointer. |
| IED callback | `0x1560c` accepts native operations0x80/0x81 and calls the service handler. IED `0x221c8` dispatches operation0x80 to `0x4624`, passing full report bytes at request+8 and the full u16 length. |

This establishes why an unadvertised E9 selector is not automatically rejected
by the inspected route. The code still has ordinary service/transport/runtime
admission requirements; this analysis does not bypass or alter any of them.

Native construction `0x2218a–0x221be` writes the 16-bit values0x00e9 or0x00ea
and calls the same IED handler with length2. That supplies the second zero byte
without guessing a new argument. SET table `0x465c` maps E9 to `0x493a` and
EA to `0x4854`.

E9 enqueues the pair `[0,1]`; EA enqueues `[0,0]`. Worker `0x4090–0x40b4`
chooses the existing algorithm's start/stop slots+0x2c/+0x30, which resolve to
`0x2a12`/`0x2ac8`. Therefore a successful SET response establishes completion of
the request handler, not execution of its subsequent queued collection work.

## 3. Collection lifetime and output

E9 clears the interval staging buffer and most running statistics, initializes
min/max tracking and sets the collection-active byte. It can discard an already
active interval. There is no demonstrated GET of that active byte: E9 and EA
GET selectors both reach unsupported case `0x4b38`.

EA serializes the statistics through the reporter when present, then clears
the active byte at algorithm+0x920. It does not check that collection was active
before emission. Repeating EA can emit old statistics again. The reporter at
`0x2251c` builds analytics HID13; wrapper `0x22578` forwards it to analytics
sender `0x155cc`.

Incoming RTPHID callback RKOF `0x11a8f0` checks bit0 of the established driver82
gate at RAM `0x2011417c`. If that gate has been cleared during Stop before the
analytics output reaches RKOF, the report can be discarded. The IED experiment
must finish and allow a bounded reply/drain phase before restoring that gate.

The previous IED lifecycle proof remains relevant: B's mean/M2/count survive
ordinary E9/EA intervals on the same algorithm object. Its min/max restart.
Do not label all fields as exclusive to the latest host interval or attempt to
derive a fresh-window B mean from the serialized report alone.

## 4. GET D9 preserves its report ID

This path needs no guessed reply format:

1. RKOF `0x118cce` writes the requested report ID into a one-byte request body.
   `0x118cf0–0x118cf4` submits native operation0x81, length1.
2. RTPF `0x221e4–0x221ec` passes the request's full report buffer as both input
   and output to `getReport`.
3. `getReport` retains the buffer at `0x4aac` and sets its payload pointer to
   **buffer+1** at `0x4aae`.
4. D9 table target `0x4d88` loads the algorithm state at object+8. Shared write
   `0x4d94` stores it to payload+0, leaving the requested D9 at buffer+0.
5. Payload length1 at `0x4d9a` reaches `0x4e02`, which stores **1+1=2** as the
   full result length.
6. RKOF `0x118d64–0x118d7a` bounds and copies the full native reply. The existing
   WX GET response wrapper preserves those bytes.

The response is **D9 state**, total2. A nonzero response status is failure,
regardless of any accompanying bytes. Require current provider identity, exact
length and matching D9; preserve unexpected states without inventing meanings.
The ten exact names from table `0x30e10` are:

| Value | Firmware state name |
|---:|---|
| 0 | DISABLED |
| 1 | IN_EAR |
| 2 | IN_EAR_DETECT |
| 3 | TABLETOP |
| 4 | IN_CASE_LID_CLOSED |
| 5 | IN_CASE_LID_OPEN |
| 6 | OFF_EAR |
| 7 | POCKET |
| 8 | IN_EAR_MAYBE |
| 9 | IN_EAR_TWO_LEDS |

The adjacent D1 case, D2 lid and ED motion getters use the same one-byte payload
and two-byte full result. Their getters are at `0x4d70`, `0x4d82`, `0x4d90`.
Raw values can be retained; this review does not give full semantic enum labels
for them. No SET of D9/D1/D2/ED is proposed: those would override input/state.

GET D9 reads the classifier's current state; it is not an independent physical
measurement or a readback of E9's collection-active flag. Native result delivery
for these queries has not yet been captured from the user's hardware.

## 5. Application ownership requirements

The static findings support the following concrete experiment design:

- Separate deliberate Start IED action, with a bounded timer and explicit UI
  statement that it starts a fresh diagnostic interval; prior collection state
  cannot be read or restored.
- One E9 request per owned interval. No retries on missing ACKs. Permit no
  overlapping interval, raw reconfiguration or competing feature operation.
- On timer expiry or explicit stop, send EA at most once while the original
  IED provider identity remains valid. Retain the same analytics and driver
  identities until output or a bounded wait completes, then resume normal raw
  cleanup/export.
- Treat provider retirement/reannouncement, ambiguity, control-service closure
  or socket loss as invalidation. Do not send cleanup to a reused numeric ID;
  record that cleanup could not be confirmed.
- Record full IED/analytics payloads, request timing, marker context, provider
  generations, statuses and report13 presence. Do not claim successful
  collection merely because an SET response status was zero.

WX SET acknowledgements have service/status but no report ID, and the peer's
sequence is independent. A late E9 acknowledgement can arrive during an EA
phase. Service-only ACKs should be logged as observations, not used as definitive
proof of which phase completed. A matching analytics13 report is useful
evidence of an output interval, with the remaining causality/lifetime caveats.

Current-state GET snapshots can use the existing single-outstanding-read
discipline with exact report-ID validation. Repeated queries should remain
bounded/manual, or use a small explicitly limited comparison sequence. The
route proof does not justify scanning unrelated selectors.

## Evidence boundary

The service identity is capture-backed. The new E9/EA route and D9 reply format
are instruction-backed predictions awaiting a successful native transaction.
The separate analytics schema and lifecycle findings describe how to interpret
the output. No camera control, firmware text-console stream, audio counter
route, physical wavelength, health measurement or calibrated acceleration unit
is established by this addition.
