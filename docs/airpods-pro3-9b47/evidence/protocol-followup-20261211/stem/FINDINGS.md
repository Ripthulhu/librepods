# Pro 3 / 9B47: SCM provenance of the Neo source pair and adjustable header clock

## Scope and new result

This pass extends the already published `Mando message+5/+9 → Neo report 01+12/+16` proof upstream. The pair is assembled from **SCM receive-ring metadata for Mando's channel 1**, saved in the Mando wrapper, and reused when the separate channel 0 data-read callback runs. It is not read from the Mando ADC payload, and it is not the time at which the Neo serializer runs.

Calling this a **source/SCM timestamp candidate** is reasonable; the closed proof is its origin, packing, and copy path. The physical counter source, unit, epoch, reset behavior, and relationship to the report-header clock remain open. No latency interpretation follows from this pass.

The header field at report bytes 2–9 has a different, now better understood source: an **adjustable clock read** over two MMIO words. The software retains 48 raw bits, applies a signed software offset, and can optionally hold the returned time after a backward adjustment. The offset/hold mechanism is real code behavior, not evidence that a particular adjustment occurs during normal stem use.

Image: private extracted RTPF, 238,176 bytes, SHA-256 `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`. All code addresses below are image offsets. Initialized DATA maps file `0x38000` to RAM `0x20a00000`, as in the previous proof.

## 1. The source pair comes from a different SCM channel than the data-read completion

The constructor at `0x30760–0x3077e` gives the Mando object at RAM `0x20a1be48` a wrapper at RAM `0x20a1bdf0`. Its channel configuration pointers are:

| Wrapper field | Initialized configuration | Channel number at config +0x24 | Underlying config | Role established by callbacks |
|---|---|---:|---|---|
| +0x14 | RAM `0x20a02184` | 1 | RAM `0x20a01648` | Pair-saving callback `0x25b8a` |
| +0x18 | RAM `0x20a021b8` | 0 | RAM `0x20a015b4` | Data-read callback `0x25ae8` |

Both underlying configurations have byte +4 bit 0 set. The SCM configuration routine copies that bit into descriptor +0x5c bit 10 (`0xd532–0xd546`); this is byte +0x5d bit 2, tested by the receive decoder. The channel-configuration copy path is `0x17f14–0x17f20 → 0xcd84 →` SCM operation `0x14`; the dispatch table selects`0xd310`, which leads to that flag store.

Port setup stores the channel 1 port at wrapper+8 and the channel 0 port at wrapper+0xc. Registration at `0x2df4e–0x2dfb2` installs both callbacks with the same wrapper context.

### SCM metadata packing

When descriptor +0x5d bit 2 is set,`0xc938` consumes two receive-ring words before the payload:

```text
metadata_word0 = ring[next]
metadata_word1 = ring[next + 1]
output_low32  = metadata_word1
output_high32 = metadata_word0 & 0x1fffffff
```

The decisive instructions are`0xca18–0xca4e`. The upper three bits of the first word are stripped before the pair reaches the callback. This proves a software packing rule; it does **not** prove that the hardware counter has 61 meaningful bits.

### Callback and message route

| Stage | Evidence | What it does |
|---|---|---|
| SCM completion | `0x17d22–0x17d66` | Calls decoder `0xc938`, passes its paired metadata to the callback functor |
| Functor/ABI bridge | `0x25b6a`, `0x2ee08`, `0x2ebd0` | Loads the wrapper context and passes low/high words as stack arguments |
| Channel1 callback | `0x25b8a–0x25b94` | Stores the pair into wrapper+0x50/+0x54 |
| Channel0 data-read callback | `0x25b12–0x25b1a` | Reads wrapper+0x50/+0x54 and copies them into shared state RAM `0x20a2fbf8`+0x50/+0x54 |
| Mando thread packet build | `0x23ed6–0x23efa` | Copies shared low/high to outgoing message+5/+9, also saving them in Mando object+0x1d0/+0x1d4 |
| Message publication | `0x241d8–0x241e2`, `0x25952–0x2595a` | Sends the constructed packet through the local Mando provider |
| Existing adapter/Neo proof | `0x25e12–0x25e46` and previously published evidence | Copies message+5/+9 unchanged into the Neo frame and eventually report 01+12/+16 |

**The data-read callback uses the saved channel 1 pair, not the timestamp-shaped pair passed to the later channel 0 callback.** This distinction is directly tested in the machine-code replay: the later callback gets deliberately different stack arguments, and the shared Mando state still receives the earlier pair.

For this production route, the mathematical packing implies the upper three bits of report 01 byte 19 are clear. A consumer should preserve the delivered uint64; it does not need to mask it again. Other firmware versions or alternate input paths have not been checked here.

## 2. Report-header bytes 2–9 come from an adjustable 48-bit raw read

The earlier proof ended at Neo driver adapter`0x27aa8`, which selects the clock object at RAM `0x20a00700`. Its read vtable slot points at `0xf200`.

Initialized fields:

| Object field | Initial value | Use in read/conversion code |
|---|---:|---|
| +0x08 | `0x44080000` | MMIO base |
| +0x18 | `1,000,000` | Frequency/scale field used by conversion methods |
| +0x1c | `8` | Raw low-word register offset |
| +0x20 | `12` | Raw high-word register offset |
| +0x30/+0x34 | `0` | Software offset magnitude |
| +0x54 bit 0 | `0` | Subtract offset when set, add when clear |
| +0x55 bit 0 | `0` | Optional backward-adjustment hold gate |

`0xf2ac–0xf2ce` reads MMIO `0x44080008`, then MMIO `0x4408000c`, and truncates the high word to 16 bits. Interrupt masking surrounds those loads. This demonstrates the software read sequence and retained width; hardware latch/rollover guarantees are not established.

`0xf200–0xf236` then adds or subtracts the 64-bit offset. The returned report value is therefore **not restricted to 48 bits solely because the underlying read masks to 48 bits**.

The scale methods at `0xf184` and`0xf1a8` use reciprocal factors with constant `1,000,000`; the initial scale field makes these conversions identities. The header read does not call either conversion. Operation`0x3d` can change the scale field. These numerical facts do not close the SCM metadata's physical units or clock relationship.

### Backward adjustments and reset behavior

The virtual setter at `0xf094` has two paths:

- When the hold gate is clear, it immediately changes the signed offset to produce the requested time.
- When the hold gate is set and the requested time is behind the previous adjusted time, it saves the previous returned value and raw start time. Reads hold that value while elapsed raw time is **less than or equal to** the backward gap. Once elapsed raw time exceeds the gap, the read routine installs the new offset and resumes progress.

Operation`0x3e` enables/disables that hold gate. Operation`3` clears the software offset, held value, hold start, and gate; the next read returns the raw value again. This is a software clock operation, not a proven physical hardware reset or a proven routine step during every Mando reset.

Synthetic replay example with the raw counter at 2000 and a request to set time to 1000:

| Hold gate | Raw value at subsequent read | Returned header clock |
|---|---:|---:|
| Clear | 2000 | 1000 immediately |
| Set | 2000 | 2000 |
| Set | 2999 | 2000 |
| Set | 3000 | 2000 |
| Set | 3001 | 2001 |
| Set | 3100 | 2100 |

Those are arbitrary counter values supplied by the harness. They are not measurements of an AirPods session.

## 3. Reproducers and verification

`verify_source_timestamp.py` with adjacent `proof-spec.json` verifies the exact private RTPF SHA, 32 selected code regions totaling 1,498 bytes, 30 initialized words/pointers, two source-file strings, and operation dispatch targets. It emits `verified/bounded-proof.txt` and `verified/verification.json`. Capstone 5 decodes the selected regions in Thumb/MCLASS mode so the interrupt-mask instructions are included.

```sh
python3 verify_source_timestamp.py --rtpf /path/to/FTAB/rtpf.bin --out verified
```

`replay_source_timestamp.py` uses Unicorn 2.1.4 to execute the real decoder, generic callback, ABI bridge, pair-saving callback, and later data-read callback. It supplies four synthetic input pairs, including cleared metadata flags, maximum retained high bits, and zero. Only virtual hardware availability/consume/ack operations are stubbed. All four cases pass.

```sh
python3 replay_source_timestamp.py --rtpf /path/to/FTAB/rtpf.bin --out replay-results.json
```

`replay_header_clock.py` executes the real Neo clock adapter, vtable read, raw MMIO load, offset setter, optional hold and reset paths, and conversion methods. There are no firmware-service stubs; MMIO counter values are supplied by the harness. Six cases pass, including the equality boundary of the hold interval and the operation 3 reset.

```sh
python3 replay_header_clock.py --rtpf /path/to/FTAB/rtpf.bin --out header-clock-replay-results.json
```

Only these files should be copied to the public evidence package: this `FINDINGS.md`, `proof-spec.json`, the three verifier/replay scripts, their JSON results, and `verified/`. The private discovery helper, raw xref index, and full-image exploratory disassembly are not public evidence and must stay out of the repository.

## Documentation implications and remaining boundary

Safe doc additions:

1. Extend the source-pair provenance to SCM channel 1 metadata and distinguish it from the channel 0 read-completion arguments.
2. Record the `[masked high, low] → [low, masked high]` normalization before Mando publication.
3. Describe report-header time as the adjustable clock result, with a 48-bit raw hardware read underneath, rather than assuming it is the untouched hardware counter.
4. Keep separate raw source-pair and report-header fields in any diagnostic decoder. Do not label their difference as gesture duration or delivery latency.

Still open: which hardware counter SCM inserts, what event latches it, its unit/epoch, its behavior across SCM/power/Mando resets, whether it shares the raw clock source used by the header, and which header-clock adjustment operations occur in normal runtime. The two metadata words have been traced to a hardware receive-ring boundary; no physical-clock equivalence is claimed.
