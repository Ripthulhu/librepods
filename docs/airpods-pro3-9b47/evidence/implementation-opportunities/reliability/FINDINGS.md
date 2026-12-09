# Service-4 closure: an implementation gap in current LibrePods

## Result

The protocol already documents the terminal service-4 request
`02 00 04 00 00 00` and its success response `03 00 04 00 00 00`.
The current application's receive path does not handle that request: after
offering the bytes to the sensor framer, it rejects the six-byte request as a
malformed ordinary AACP message and returns. There is no acknowledgement or
logical-service retirement in that path. This is a source finding at revision
`12c7de6763dfa473e0d0afcce3ba94f385272449`, not a newly reproduced device failure.

The source audit complements the firmware and capture evidence in
[Stem input: peer service closure](../../../stem-input.md#peer-service-closure-is-terminal)
and [Host features: logical disconnect](../../../host-features.md#logical-service-disconnect-is-terminal).
The request's final word remains opaque. Neither its value nor the timing of
one earlier disconnect establishes a reason code, lease, or missing keepalive.

## Bounded source proof

The complete source file identities and exact excerpt ranges are in
`source-spec.json`; `source-excerpts.txt` preserves the reviewed lines.

| Source | Relevant behavior |
| --- | --- |
| `PacketSafety.kt` | `successfulSettingsConnectResponse` requires 18 bytes; `validAacpMessage` requires outer type 4 and service 4. The six-byte type-2 request fails both receive-path checks. |
| `AACPManager.processPacket` | Checks current socket identity, feeds sensors, recognizes the connect response, then logs and returns when the ordinary-message predicate fails. No disconnect-type branch intervenes. |
| `SensorFrames.kt` and `RTBuddyManager.feedLocked` | The sensor consumer recognizes the `04 00 04 00 17 00` prefix and handles RemoteHID/WX data. It does not provide a separate logical-disconnect dispatcher. Before parsing, `feedLocked` reconciles head tracking; that path can start/stop motion and send ordinary sensor commands. |
| `AACPManager.captureAudioSocket`, `ownsAudioSocket`, `captureSettingsSocket` | Readiness uses the current physical socket, pending-connect identity, settings exchange, and control session. Those predicates contain no independent logical-service-close flag. |
| `AACPManager` read loop | EOF or a read exception eventually calls the existing disconnect routine. Therefore the source does not establish a permanent stuck connection; it establishes a missing immediate response to logical closure while the socket remains open. |
| `AACPManager.disconnectInternal` | Existing retirement clears settings readiness, pending work and live state, advances the connection epoch, can notify the device when `notifyDevice` is true, and closes the retired socket/sensor manager. This provides a lifecycle to integrate with. |
| `AACPPacket.kt` | Packet-type constants for request 2 and response 3 already exist. Defining those constants is separate from recognizing them in the receive path. |

## Proposed implementation contract

Recognize the validated service-4 control envelope before passing the bytes to
the sensor consumer or requiring an ordinary type-4 message. Otherwise the
sensor consumer's reconciliation can send normal commands before the close
branch runs. Bind handling to the exact current socket and control session.
Revoke readiness and cancel pending work atomically so concurrent senders cannot
continue ordinary writes to a logically closed service. Attempt one success
response for the accepted session, and finish retirement even if that write
fails. The response needs a narrow session-bound path that does not reopen
ordinary sending after readiness is revoked.

Use the existing reconnect policy after retirement. Do not send normal type-4
gesture/sensor restoration commands to the retired service. If a prior feature
change lacks readback, keep its restoration status unconfirmed rather than
asserting success. This is useful infrastructure for delegated gestures,
sensor streams and firmware/telemetry transfers, not evidence that the missing
branch caused any previous audio problem.

An implementation should cover receipt on the active session, a stale-socket
receipt after replacement, acknowledgement failure, and concurrent in-flight
work. Those are future behavioral checks; this package only verifies the
source material used for the audit.

## Reproduce the source receipt

```bash
python3 -B verify-source.py --repo /path/to/librepods --out /tmp/close-source-receipt.json
```

This compares complete file hashes and exact line excerpts. It reads no device,
does not execute app or firmware code, and does not infer a runtime outcome
from a standalone model of the predicates. `verification.json` records the
successful source-identity check at the audited revision. A newer checkout is
acceptable only when the audited files have identical contents.
