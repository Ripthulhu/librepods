# The second policy: Apple's temporary Optimized Battery Charging request

## Result and source qualification

Apple's temporary DEOC action also calls PowerUI to temporarily disable
Optimized Battery Charging (OBC). The two operations must be considered
separately. A DEOC window alone does not clear an existing OBC prediction.

This audit uses four public decompiled files from iOS 26.1 (23B85), at immutable
repository commit `90aa0cfe59d9682b4265e1354c8b19ec3c7823ab`. The source URLs,
complete SHA-256 identities, independently matched Git blob IDs and selected
line-region hashes are in [source-spec.json](source-spec.json). Full decompiled
files are not included. Decompiled Objective-C has missing types and arguments;
the actual 9B47 receiver and instruction replay establish the supported body
format. This audit is not original Apple source or a claim that every newer
host branch is supported by 9B47.

## API and protocol selection

`PowerUISmartChargeClientAudioAccessories.temporarilyDisableSmartChargingForDevice:`
sends XPC state `3` to `com.apple.powerui.audioAccessorySmartChargeManager`.
State `0` is permanent disable, `1` enables, and `2` is a distinct temporary
enable-charging request. A prox-card helper selects either the DEOC setter or
the OBC setter; its final argument is missing in the decompilation, so this
audit does not invent that argument.

`PowerUIAudioAccessorySmartChargeManager` chooses between protocol generations:

| Host-selected generation | Temporary-state behavior | Accessory body |
| --- | --- | --- |
| Protocol 2 | Retain host enabled state, record a temporary-until date, call `setOBCState(false)` | Prefix `01` and eight zero bytes |
| Protocol 3 | Retain enabled state, record now plus 24 hours, send state marker 254 | Prefix `02`; a newer state-coded format |

The protocol-2 disabled-until helper chooses the next local 06:00, advancing
the calendar day when the current hour is at least six. That differs from the
DEOC helper's `now + 86400` followed by calendar construction. The host-selected
generation also depends on device classification and a feature flag.

**The exact 9B47 handler accepts prefix `01` and ignores prefix `02`.** The newer
state-coded command must therefore not be copied from PowerUI into a 9B47
implementation. See the [firmware OBC evidence](../obc/FINDINGS.md).

## What goes over Bluetooth

The selected PowerUI methods submit nine bytes through custom-message client
type `0x00020000`. Ordinary nonzero OBC predictions convert seconds to
milliseconds. The supplied 27.0.1 transport preserves the selector and data in
the modern `0x17` envelope, independently verified in the
[host evidence](../host/FINDINGS.md#5-modern-custom-message-transport-preserves-selector-0x20000).

For 9B47, the receiver grounds the body as a one-byte version followed by an
unsigned little-endian 64-bit duration in milliseconds. Version `1`, duration
zero clears the current persisted OBC token. It is not a permanent DEOC-setting
write and does not create a durable prohibition on later host predictions.
That distinction matters if an Apple host later sends another prediction.

The public host keeps OBC's normal enabled preference while recording its
temporary state. LibrePods does not currently run Apple's prediction service;
clearing one accessory token must not be presented as reproducing that entire
host-side learning and rescheduling system.

## Reproduction

Obtain the four exact files from the URLs in `source-spec.json`, keeping their
listed filenames in a source directory, then run:

```bash
python3 verify_sources.py --source-dir /path/to/sources --out /path/to/verification.json
```

The verifier checks source identity and bounded-region integrity. It does not
prove decompiler correctness or physical charging. No device requests were
sent.
