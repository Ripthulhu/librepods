# Passive transport check against the supplied Tahoe capture

This pass rechecks the supplied Tahoe 26.7.3 / 25G342 Bluetooth capture described
as AirPods Pro 3 / firmware 9B47. It is an existing **Mac capture**, not a new
iPhone session. The firmware identity is supplied session provenance, not a
freshly decoded firmware response.

Capture size: 3,337,232 bytes. SHA-256:
`7399ceda2b62d7224ffdc2462bd5534d1ec84afe05d5297aaa9909ec787123d2`.

The standalone verifier checks that exact input, validates the pcapng blocks,
USB HCI ACL lengths, fragment boundaries and complete L2CAP reassembly. It
restricts the opcode inventory to the established AACP channel. It exports no
Bluetooth addresses, keys, audio data, HID samples or full captured packets.

## The ordinary AACP channel is established

Packaged frame **2519** requests L2CAP PSM **`0x1001`**, with host-local CID
`0x080a`. Packaged frame **2560** contains the successful matching connection
response with remote CID `0x0e0a`. Those CIDs belong only to this session.
They must not be used as hardcoded protocol identifiers.

On that channel the verifier finds the following type-4/service-4 AACP `0x17`
envelopes. Each has a u32 little-endian selector, a u16 little-endian body
length and exactly that body length.

| Direction | Selector | Count |
| --- | --- | ---: |
| Host to buds | `0x00000800` | 1 |
| Host to buds | `0x00100000` | 11 |
| Buds to host | `0x00100000` | 1,073 |

Representative frames are 2929, 2933 and 3132. The last is reassembled through
frame 3134; its body contains 508 bytes. This check is not based on searching
for a byte sequence inside unrelated media packets.

## MTIC telemetry is transported over ordinary AACP `0x4f`

The second verifier reconstructs **18 complete MTIC transfers** carried by
AACP `0x4f`: **12 on root endpoint 0 and six through downstream endpoint 2**.
It matches all **74 range responses** to their host requests and reconstructs
all **5,127 bytes** of the assets. The 18 asset offers, host acceptances, full
byte coverage and completion exchanges all verify. Endpoint numbers and asset
IDs belong to this session; endpoint 2 is not assigned a physical side here.

The message layers have different endianness:

| Layer | Captured framing |
| --- | --- |
| AACP | `04 00 04 00`, u16LE opcode `0x4f`, u16LE UARP length |
| UARP | u16BE message type, u16BE body length, u16BE sequence, body |
| Downstream UARP `0x1b`, when present | u16BE endpoint, then another complete UARP message |
| MTIC asset | Big-endian SuperBinary header and descriptors, followed by metadata and native payloads |

For each offered MTIC asset, the captured host uses this exchange:

| UARP type | Direction | Meaning established by the exchange |
| --- | --- | --- |
| `0x05` | Buds to host | 30-byte MTIC offer with flags, asset ID, version, byte size and part count |
| `0x0d` | Host to buds | Exact echo accepting that offer |
| `0x06` | Host to buds | Asset ID, byte offset and requested length |
| `0x07` | Buds to host | Status, asset ID, offset, requested/returned lengths, bytes |
| `0x09` | Host to buds | Completion for the asset, result 1 |
| `0x0f` | Buds to host | Matching completion acknowledgement, result 1 |

For example, the root endpoint's asset 1 is offered in frame **3222**, accepted
in **3340**, and read through four matching ranges. The host completes it in
**3484** and receives the acknowledgement in **3500**. Its 300-byte asset has
one 191-byte native payload. These are packaged capture frame numbers, not
newly recorded packets.

All 18 assets have one MTIC descriptor, 25 metadata bytes, model string
`A3064`, and a four-byte native event type. Metadata tags `0x20158200` and
`0x20158201` carry the model and native event type respectively.

| Native event type | Payload bytes | Occurrences |
| --- | ---: | ---: |
| `0x00010000` | 595 | 2 |
| `0x00140000` | 141 | 2 |
| `0x00160000` | 90 | 1 |
| `0x00170000` | 111 | 11 |
| `0x001e0000` | 191 | 2 |

**None is the firmware-derived audio-quality event `0x00110001` with a
451-byte payload.** The trace proves a functioning MTIC transport on the
ordinary paired connection. It does not show the desired PLC/GAP histograms
being delivered. A native event ID such as `0x00170000` is not AACP opcode
`0x17`, and `0x001e0000` is not the legacy logger subtype `0x1e`.

The public receipt contains transfer metadata, range offsets/lengths and
payload hashes, not native telemetry bytes or complete assets. The verifier
checks full source identity, outer channel, all lengths, offer/header version
agreement, descriptor bounds, nonoverlapping sections, matching range requests,
consistent overlaps, complete byte coverage and completion status.

## The separate diagnostic selectors are absent here

This session contains no AACP `0x17` envelope with controller-tunnel selector
`0x00000008` or `0x00000010`, and none with accessory-logging selector
`0x00000400`. Captured `0x00000800` is a different value from `0x00000008`.
The observed WX traffic does not establish an open controller tunnel or an
active accessory logger.

There is also no opcode `0x50` at the type-4/service-4 AACP opcode position on
this channel. Two SDUs on the same connection have a different AAP header and
are explicitly counted outside that opcode inventory.

These are bounded negative observations. A short existing Mac session cannot
establish that a diagnostic path is unavailable on retail buds or that an
iPhone never enables it. Absence of `0x50` also says nothing about telemetry on
other protocols: the MTIC exchanges above are a concrete positive example.
The firmware/host code supplies the separate audio-event producer and phone
bridge evidence.

## Reproduce

With Python 3.12 and the original supplied capture:

```bash
python3 -B verify_capture.py \
  --capture /path/to/tahoe-25G342-fast-connect-off.pcapng \
  --out /tmp/airpods-audio-transport-capture

python3 -B verify_mtic.py \
  --capture /path/to/tahoe-25G342-fast-connect-off.pcapng \
  --out /tmp/airpods-audio-transport-capture
```

`capture-evidence.json` and `mtic-evidence.json` are the sanitized receipts.
The scripts read only the supplied file and write optional local receipts. No
new capture, device request, firmware execution or network operation is involved.
