# The supplied session offers MTIC without an MTIC solicitation

Date: 2026-12-09. Passive reconstruction of the existing Tahoe 25G342 / AirPods
Pro 3 session supplied with firmware provenance 9B47. This is the same Mac
recording used by the earlier audio-transport evidence, not a newly captured
iPhone or Android session.

## Result

The host sends UARP type-`0x11` solicitations for **`HSML`** and **`VERS`**,
but **none for `MTIC`**. Nevertheless the capture contains **18 complete MTIC
transfers**. The first MTIC offer is in frame **3222**, before the first HSML
request in frame **3316**.

This establishes that these assets appeared without an MTIC solicitation in
this capture, and that the later HSML exchange did not precede the first offer.
It does **not** rule out retained state from an earlier session or another
host, or establish that every individual metric has the same prerequisites.
In particular, the target
audio-quality metric **`0x00110001` / 451 bytes is absent**, as established by
the separate [MTIC capture verifier](../../audio-transport/capture/FINDINGS.md).
The recording therefore cannot show how that missing audio metric was enabled.

## Input and verification scope

The only input is the original supplied pcapng file:

- Size: 3,337,232 bytes.
- SHA-256: `7399ceda2b62d7224ffdc2462bd5534d1ec84afe05d5297aaa9909ec787123d2`.

The standalone verifier requires that exact identity. It checks the pcapng
blocks, USB HCI ACL lengths, fragment boundaries and complete L2CAP reassembly.
It locates the established paired AACP channel from the matching L2CAP request
and response in frames `2519` and `2560`: PSM `0x1001`, host-local CID `0x080a`,
remote CID `0x0e0a`. Those CIDs belong to this session only.

Only type-4/service-4 AACP `0x4f` traffic on that channel enters this UARP
inventory. It checks outer little-endian lengths, inner big-endian UARP headers
and the supported downstream `0x1b` wrapper. The verifier reconstructs assets
in memory, matches offers and acceptances, matches range replies to requests,
checks consistent overlaps and complete coverage, and requires the `0x09` /
`0x0f` completion exchange with result `1` for every reconstructed asset.

The output contains transfer metadata and hashes. It does not write complete
assets, raw payloads, Bluetooth addresses, keys, audio, HID samples or full
captured packets. The locale string discussed below is an observed language
selection, not a decoded interpretation of the adjacent opaque value.

## Captured startup and solicitations

The observed root-endpoint host startup includes type `0` with an empty body
at frame `3097` and type `1` requesting protocol `7` at frame `3174`. A request
is not, by itself, proof that every following peer used protocol version 7.

| Host request frame | Requested tag | Accessory acknowledgement frame | Acknowledgement status |
| ---: | --- | ---: | ---: |
| `3316` | `HSML` | `3333` | `0` |
| `3337` | `VERS` | `3376` | `0` |

Each request is UARP type **`0x11`**, with a four-byte ASCII tag. Each reply is
type **`0x12`**, with a four-byte big-endian status and four-byte tag. These
types are distinct from AACP opcodes and native metric identifiers.

There are **zero `MTIC` solicitations** anywhere in the inventoried paired
UARP session. The first MTIC offer precedes both requests; MTIC transfer
handling is separately established by its matching host acceptance, reads and
successful completion. This is stronger evidence than merely finding the
letters `MTIC` in an unrelated packet.

## Complete non-MTIC transfers

The same exchange contains these three additional completed assets:

| Asset owner | Tag | Session asset ID | Bytes | Descriptor parts | Offer frame | Completion / acknowledgement frames |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| Accessory | `HSML` | `2` | `2,171` | `23` | `3345` | `3542` / `3560` |
| Accessory | `VERS` | `3` | `132` | `0` | `3378` | `3448` / `3469` |
| Host | `HSML` | `2` | `145` | `1` | `3610` | `3686` / `3688` |

The asset-owner direction is part of the transfer key: the accessory-owned
and host-owned asset `2` are different transfers. Asset IDs and endpoint
numbers are session-local and must not be assigned fixed physical meanings.

The sanitized `verification.json` includes every matched request/reply range,
offer and completion frame, together with the reconstructed asset SHA-256.
The reconstructed bytes themselves are excluded from this publication.

## What the HSML metadata actually establishes

Both HSML assets use a 44-byte SuperBinary header and 40-byte descriptors.
The accessory asset has format value **2** and **23** descriptors; the host
asset has format value **3** and **one** descriptor. All of these HSML
descriptors have **zero payload length**. Their data is in metadata sections.
The verifier checks descriptor and TLV bounds and rejects overlapping sections.

| Metadata tag | Observed structure |
| --- | --- |
| `0x608b0e01` | Five-byte locale string; the host selects `en-US` |
| `0x608b0e02` | Twenty-byte opaque value; the host value matches one accessory entry |
| `0x608b0e03` | Host value is two bytes, `00 01` |
| `0x608b0e08` | Global metadata value is two bytes, `00 02`, in both assets |

The selected locale and opaque value match accessory descriptor index **21**
(zero-based). The opaque bytes are not reproduced. Their length and equality
do not establish that they are a hash, token, identity, language-resource key
or audio-logging capability. The flag's product meaning is also unresolved.

This is evidence of a matching metadata selection. It is not evidence that
HSML enables the current audio-quality metric. The first MTIC offer predates
the later HSML request in this captured session. That ordering does not rule
out prior-session or other-host HSML state, a historical requirement, or
metric-specific and indirect effects.

## Boundaries for implementation

1. **Unsolicited assets already matter.** A collector should preserve offers
   and content received through the normal session; it should not wait for an
   experimental solicitation before recording MTIC.
2. **This capture does not validate the static MTIC request.** The firmware
   [solicitation trace](../solicitation/FINDINGS.md) supplies that separate
   evidence and explains why its acknowledgement is not proof of collection.
3. **Successful transport does not establish the target producer.** Eighteen
   other MTIC assets do not prove that the audio-provider peer gate passed,
   that a stream reached its report trigger, or that the audio row was queued.
4. **Do not infer data that is missing.** The absent audio row is not a
   measurement of zero PLC, zero gaps or error-free playback. No audio sample,
   latency or new listening result was obtained in this pass.

## Reproduce

From this directory, using Python 3.12 and the original capture:

```sh
python3 -B verify_enablement_capture.py \
  --capture /path/to/tahoe-25G342-fast-connect-off.pcapng \
  --out /tmp/airpods-enablement-capture-check
```

The verifier uses only Python's standard library, refuses optimized execution,
and rejects an output path inside this evidence directory. The supplied
`verification.json` records a successful run against the original capture.

The missing audio-row assertion belongs to the previous, complementary
`audio-transport/capture/verify_mtic.py` check; this verifier inventories
solicitations and reconstructs the non-MTIC exchange. To reproduce that
separate assertion, run the earlier verifier against the same original input.

Publication allowlist: `FINDINGS.md`, `verify_enablement_capture.py`,
`verification.json`, and `MANIFEST.json`. Scratch HSML/VERS binaries, exploratory
JSON and the full capture are excluded. The manifest hashes the allowlisted
files except itself. No network request, new capture or device operation is
performed.
