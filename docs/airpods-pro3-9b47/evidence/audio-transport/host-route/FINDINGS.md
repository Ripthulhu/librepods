# iOS host audio-diagnostics transports: bounded evidence

## Result

The supplied **iOS 27.0.1 (24A446) `bluetoothd` contains a bidirectional UARP-over-AACP bridge**. AACP opcode **`0x4f`** transports a length-prefixed opaque UARP message. Received UARP data is delivered through an XPC event named **`UARPDataOverAACP`**, with **`kUARPDeviceUUID`** and **`kUARPData`** fields. The reverse XPC event handler sends the data back through the same AACP opcode.

This is the relevant compiled iPhone transport for the separate 9B47 firmware finding that audio metrics are exported as a UARP **`MTIC`** asset. This host evidence establishes the bridge; **it does not identify an MTIC decoder beyond the XPC boundary, prove feature enablement on the user's phone, or show an audio-quality asset in a live capture**. The parent investigation owns firmware producer and capture evidence.

Two other mechanisms must remain distinct:

1. A compiled **legacy analytics receiver** uses AACP `0x17`, debug selector `0x400`, record type `4`, subtype `0x1e`. Its audio decoder names PLC, GAP, malformed-packet, and overwait histograms. Its offsets correlate with the legacy firmware assembly buffer, but the currently installed 9B47 provider strips that buffer's prefix and uses the newer UARP exporter. **Matching offsets alone do not prove 9B47 sends this legacy record.**
2. AACP **`0x50`** receives connection/boot/audio-setup performance records. Its decoded fields do not establish a PLC-histogram query or a live-buffer-health polling command.

No device commands were sent. No app, repository, or device configuration was changed.

## Source and reproducibility

Source: supplied `ios-27.0.1-24A446/bluetoothd`.

SHA-256:

```text
5b90a9cb1f1b79cbc195476f0eeaecf2c9ffb47a7591465d8952693767cbf377
```

All addresses below are **preferred/unslid Mach-O virtual addresses**, not firmware image offsets. The evidence records corresponding file offsets, maps through `LC_SEGMENT_64`, and verifies selected `DYLD_CHAINED_PTR_ARM64E_USERLAND24` rebases and imported-symbol stubs. No ASLR slide is assumed.

Reproduce with Python's standard library:

```sh
python verify_host.py --bluetoothd /path/to/ios-27.0.1-24A446/bluetoothd --out /path/to/output
```

The verifier checks the complete source hash, bounded byte ranges, direct branch targets, selected switch entries, chained pointers, source strings, import names, and key opcode/count immediates. It does not execute or emulate Apple code. `bounded-proof.txt` is readable disassembly; newer instructions which Capstone does not decode remain explicit raw `.byte` entries.

## 1. UARP uses an opaque AACP `0x4f` body

Offsets in this table are relative to the **AACP opcode body**, after any outer AACP channel/service envelope.

| Body offset | Width | Meaning in the pinned host implementation |
|---|---:|---|
| `+0` | 2 bytes, little-endian | Opcode `0x004f` |
| `+2` | 2 bytes, little-endian | UARP data length `N` |
| `+4` | `N` bytes | Opaque UARP message |

The outbound serializer at `0x100263dcc` allocates `N+4`, stores `0x4f` at `0x100263e2c–0x100263e30`, stores the length at `0x100263e3c`, copies data to buffer `+4`, and hands the body to the common sender at `0x100189870`.

The AACP receive switch entry for `0x4f` lands at `0x100265cc0`. The valid-message path reads the length from body `+2`, copies body `+4`, and invokes the registered callback at table slot `+0x118` (`0x100266bf8–0x100266c10`). This analysis does not claim that every malformed-packet path validates or drops input safely; it records the intended framing and valid-data flow.

### Receive bridge to XPC

| Stage | Preferred VM address | Evidence |
|---|---|---|
| AACP callback table registration | `0x1004075d4` → `0x100261314` | Registers table `0x100ba23d8` |
| `0x4f` callback pointer | `0x100ba24f0` | Table `+0x118` resolves to `0x1004275bc` |
| Queued receive event | `0x1004275bc` | Copies connection address, length, and bytes into an owned object |
| Queue process method | `0x100430638` | Passes address, length, and payload to `0x100421048` |
| Manager to bridge | `0x100421048` | Resolves device UUID; invokes singleton virtual method `+0xd0` |
| Concrete bridge method | `0x10087a51c` → `0x10087a520` | Vtable `0x100bc7480`, slot `+0xd0` |
| XPC fields | `0x10087a584–0x10087a5ac` | Adds `kUARPDeviceUUID` using `xpc_dictionary_set_uuid` and `kUARPData` using `xpc_dictionary_set_data` |
| XPC event | `0x10087a5b0–0x10087a5c4` | Sends `UARPDataOverAACP` via `0x10011e9ac` |
| External boundary | `0x10011f858–0x10011f85c` | Calls imported `_xpc_connection_send_message` |

The bridge singleton is constructed by `0x100501eac`; its constructor at `0x100878b84` installs the matching vtable and initializes an XPC endpoint using the string **`com.apple.BTServer.le`**. Error strings in the reverse path explicitly refer to data received from **BTLEServer**. This establishes a host process boundary; it is not evidence that the final MTIC interpretation happens inside `bluetoothd`.

### Reverse direction

The XPC dispatcher compares the incoming event name to `UARPDataOverAACP` at `0x10087af58–0x10087af68`. Its branch at `0x10087e0d0` resolves the device from `kUARPDeviceUUID`, obtains bytes using `kUARPData`, copies the payload, and calls `0x100416b78`. That manager calls the UARP serializer `0x100263dcc`.

Thus the compiled daemon supports both halves of a UARP conversation; it is not just a one-way diagnostics sink. These methods carry opaque UARP messages and do not themselves define which asset is requested, when an asset is offered, or how the asset body is interpreted.

### Feature gate and scope

`Device::supportsUARPOverAACP` at `0x1005de460` returns the conjunction of:

- The OS feature named **`BluetoothFeatures` / `AACPTransportForUARP`**.
- A device-side DID-derived bit, according to the nearby log text. In the actual object representation, byte `+0x4ed` must equal `1`, then bit `3` of byte `+0x50e` is extracted.

The connection notification path at `0x10087941c–0x100879430` invokes that predicate before sending `UARPAACPTransportChange` for the device.

The **wire field that populates object byte `+0x50e` was not traced here**. It must not be described as wire DID byte `0x50e` or as a known AACP capability bit number. The literal object predicate is all this package proves. Nor does compiled support imply the OS feature is enabled on every device/build. This is specifically an iOS binary; the evidence is not contingent on an Apple-silicon Mac.

## 2. Legacy `0x17` analytics receiver and named histograms

The AACP `0x17` parser uses a **16-bit debug selector** for protocol version `<=0x00010001` and a **32-bit debug selector** for later versions. The selector is followed by a 16-bit payload length and the payload. This selector namespace is independent of the AACP opcode namespace and of dynamically discovered service identifiers.

For debug selector `0x400`, the compiled path is:

```text
0x17 AACP receive case → callback table +0x78 → 0x100426724
→ queued process 0x10042efc0 → 0x10041b604
→ logging manager 0x10056ae34 → record handler 0x100175218
→ record[0] == 4 → analytics parser 0x10056e968
```

The logging manager requires an existing per-device session. This trace is a receiving path, not an activation command. The specific `0x400` routing branch does not take the neighboring internal-build policy branch, but further session and analytics policies still exist. It would be incorrect to turn that limited observation into a universal retail-availability claim.

The analytics parser extracts **`record[3] & 0x3f`** as subtype and **`record[5]`** as version. For subtype `0x1e`, the pinned table has:

| Version | Expected length after removing the 4-byte record prefix | Total record length |
|---|---:|---:|
| 11 | 105 | 109 |
| 12 | 381 | 385 |

Versions 1–10 have zero entries for this subtype. The subtype handler zero-initializes a maximum-size destination, copies `record+4`, and generates **internal event `0x23`**. This `0x23` is an in-process event number, not an AACP opcode.

The internal consumer names these fields. Here **`P = record + 4`**, exactly the copied payload base:

| Name in host binary | Offset from `P` | Representation |
|---|---:|---|
| `plc_histogram` | `+0x21` | 5 unsigned 16-bit values |
| `gap_histogram` | `+0x2b` | 5 unsigned 16-bit values |
| `malformed_pkts_histogram` | `+0x35` | 5 unsigned 16-bit values |
| `overwait_histogram` | `+0x3f` | 5 unsigned 16-bit values |

At `0x100152a64–0x100152af8`, each call passes count `5`, width `2`, and unsigned flag `0` to helper `0x1001960d8`. That helper uses unsigned halfword loads on this branch.

The parallel firmware trace found DSP writes for **four** PLC and **four** GAP bins into a native report. A legacy assembly prefix of `0x1d` makes native report `+4` and `+0x0e` align with host `P+0x21` and `P+0x2b`. This is a useful structural cross-check. It does **not** identify the fifth bin or establish that a 9B47 UARP `MTIC` asset can be decoded by applying these host offsets directly. The installed firmware exporter selects another representation.

## 3. Logging controls found during the activation trace

`sendLogCommand` at `0x100568214` builds this separate legacy debug message:

| Field | Width |
|---|---:|
| AACP opcode | `0x17` |
| Debug selector | `0x200` |
| Data length | 6 |
| Data | `[command, device, module, submodule, type, level]` |

The data bytes are copied from per-manager configuration. Certain reason values overwrite `data[4]`; connection initialization uses reason `2`. Therefore there is no single universal six-byte activation packet established here.

The pinned command-name table provides:

| Command | Name |
|---:|---|
| 1 | Start |
| 2 | Stop |
| 3 | Set Level |
| 4 | Get Level |
| 5 | Dump |
| 6 | Dismiss |
| 7 | Send Logging VSC |
| 8 | Enable Limited Logging |
| 9 | Disable Limited Logging |

For a selected connection-initialization path, the host chooses command `8` or `9` based on **`AccessoryLogging` / `APLogCollectionEnabled`**, ORed with a host policy result. The send routine also requires a policy result or reason `1`, a running stack, an eligible device/session, and a non-busy manager. These paths are subject to product/platform conditions.

**This is not yet a proven MTIC subscription mechanism.** The parallel firmware trace has confirmed limited-logging state changes for commands `8/9`, but no causal link from those state changes to the MTIC audio exporter is claimed here. Likewise, the 16-byte messages under debug selector `1` found during this pass use `AdaptiveEQEnable` / `LoudnessCompensationEQEnable` preferences; their existence is not analytics-subscription evidence.

## 4. AACP `0x50` performance records are separate

The compiled host receive switch reads a subtype byte following opcode `0x50`, then interprets the subtype payload:

| Subtype | Payload bytes consumed | Named interpretation |
|---:|---:|---|
| 0 | 9 | Connection direction, baseband time, BBFC scan-request flag, 2.4 GHz/HRB connection counts, UTP state, RSSI, audio state |
| 1 | 11 | Boot type and five boot/setup timing values |
| 2 | 8 | A2DP AM setup, DSP setup, UTP configuration, snoop setup |
| 3 | 8 | SCO AM setup, DSP setup, UTP configuration, snoop setup |

For subtype `0`, byte `+7` is loaded using **`ldrsb`**, so the host sign-extends the RSSI field even though the format string uses `%u`. Subtype `1` has a first byte followed by five 16-bit values at `+1/+3/+5/+7/+9`; subtypes `2/3` have four 16-bit values at `+0/+2/+4/+6`. These offsets are relative to the **subtype payload**, after the opcode and subtype byte.

The named fields and sizes are established by decoder loads and log strings in `0x100420d58`. The timing units are not assigned here. No outbound request that produces these records was established. They should not be presented as a general command to poll PLC or buffer occupancy.

## Practical boundary for the next implementation

The best-supported transport target is the **existing UARP conversation over AACP `0x4f`**, with **MTIC asset collection and preservation** handled at the asset layer. The iOS daemon bridge shown here treats the contents as opaque. An implementation should keep that transport separate from a later, versioned MTIC metrics decoder.

The legacy `0x17/0x400` decoder remains useful corroborating documentation and may help recognize an actual legacy record if one is captured. It should not be substituted for an MTIC decoder or be described as an already observed 9B47 diagnostic stream. No activation or polling command is proposed as tested by this package.

## Package allowlist

Publish only `FINDINGS.md`, `bounded-proof.txt`, `host-evidence.json`, `verify_host.py`, `verification.json`, and `MANIFEST.json`. Development helpers and broad triage disassembly are not required for reproduction and are outside the evidence package.
