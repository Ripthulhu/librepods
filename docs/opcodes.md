# AACP opcodes

AACP messages on service `0x04` normally start with `04 00 04 00`, followed by
a little-endian 16-bit opcode and its payload. The [Android opcode enum](../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/types/Opcodes.kt)
also names messages for which LibrePods has no implemented feature. Opcode,
control-identifier, capability-entry and HID-report numbers are separate
namespaces even when their numeric values coincide.

Firmware stream-broker notifications such as ST5, application events `5`/`9`
and policy message `0x10c` also have separate internal namespaces. The reviewed
firmware paths establish no direct AACP encoding for them. See the
[firmware-to-Android namespace contract](airpods-pro3-9b47/evidence/audio-service-periodic-20261212/implementation-contract/FINDINGS.md).

The later [correction-notification transport](airpods-pro3-9b47/audio-utp-carrier-and-completion.md)
uses internal kind3/selector5 and maps client0x6d to channel6. Its installed
carrier is named **UTP**, with outer type4/logical service16 and cold source
registration on PSM0x1001. The selected lower L2CAP input begins
`04 00 10 00 03 00 06 05`, followed by the copied 16-byte payload; descriptor
`13 22` remains metadata. Logical service `0x10` is distinct from service4
smart-routing opcode `0x0010`. Neither selector5, channel6 nor `0x1d37` is an
established service4 opcode, and no table entry is added. Peer identity and
delivery remain unresolved. Local availability or local error can restore
credit; the callback establishes no host application ACK command.

## Outer packet types

The opcode table below applies to **type 4** messages. Outer types `0x00` and
`0x01` are connect request and response, while `0x02` and `0x03` are logical
service disconnect request and response. In the observed service-4 shape:

```text
02 00 04 00 00 00    disconnect request
03 00 04 00 00 00    successful disconnect response
```

This is not opcode zero, and it does not by itself establish physical Bluetooth
ACL loss. The request's trailing word is uninterpreted; do not label it a reason
code or derive a lease from the disconnect's timing. The pinned 9B47 client and
server receivers retire the logical service, so later type-4 restoration writes
would target a retired service. See the
[firmware locators and lifecycle boundary](airpods-pro3-9b47/host-features.md#logical-service-disconnect-is-terminal).
The [historical app audit](airpods-pro3-9b47/evidence/implementation-opportunities/reliability/FINDINGS.md)
identified an unhandled receive case at commit `12c7de6`. At the later audited
commit `f47e29a`, the validated request is handled before sensor delivery and
the ordinary-message guard. Retirement clears readiness and pending work; a
terminal response is selected only for an accepted settings socket, with a
bounded closing path even if writing fails. The
[current implementation contract](airpods-pro3-9b47/evidence/audio-service-periodic-20261212/implementation-contract/FINDINGS.md)
records those conditions without implying physical ACL loss or audio recovery.

## Type-4 service-4 opcodes

| Opcode | Message | Reference |
| --- | --- | --- |
| `0x0001`, `0x0002` | Capabilities request and report | [Connection state and parsing](../android/PROTOCOL.md#connection-state-and-parsing) |
| `0x0003`, `0x0004` | Battery request and report | [Captured battery format](AAP%20Definitions.md#battery), [5/6 DEOC/OBC mapping](airpods-pro3-9b47/evidence/implementation-opportunities/case/FINDINGS.md); status-6 support was implemented in pixel220 |
| `0x0005`, `0x0006` | Ear-detection request and report | [Captured ear-detection format](AAP%20Definitions.md#ear-detection) |
| `0x0007`, `0x0008` | Primary-bud role request and report | [Primary bud and handover](../android/PROTOCOL.md#primary-bud-and-coordinated-handover) |
| `0x0009` | Control command | [Command identifiers and payloads](control_commands.md) |
| `0x000D`, `0x000E` | Audio-source request and report | [Source report validation](../android/PROTOCOL.md#connection-state-and-parsing) |
| `0x000F` | Request notifications | [Captured subscription packets](AAP%20Definitions.md#requesting-notifications) |
| `0x0010`, `0x0011` | Smart-routing relay and response | [Relay validation](../android/PROTOCOL.md#connection-state-and-parsing) |
| `0x0014` | Connection-priority list | Android opcode enum |
| `0x0017` | RTBuddy/debug multiplex: WX/RemoteHID, OBC, legacy logging and a gated controller tunnel | [Sensor framing](../android/SENSOR-PROTOCOL.md), [9B47 stem input](airpods-pro3-9b47/stem-input.md), [OBC selector 0x20000 and prefix-1 token](airpods-pro3-9b47/evidence/charging-override/obc/FINDINGS.md), [IED diagnostics](airpods-pro3-9b47/ied-diagnostics.md), [separate logging/tunnel selectors](airpods-pro3-9b47/audio-transport.md) |
| `0x0019` | Classified stem action: press, hold or swipe | [Press and Hold](../android/PROTOCOL.md#press-and-hold), [captured action mapping](airpods-pro3-9b47/stem-input.md), [delegation and native-action bypass](airpods-pro3-9b47/evidence/implementation-opportunities/gestures/FINDINGS.md) |
| `0x001A` | Rename device | [Device name](../android/PROTOCOL.md#device-name) |
| `0x001B` | Host timestamp | [Host clock and sensors](../android/PROTOCOL.md#host-clock-and-sensors), [Unix clock used by temporary charging windows](airpods-pro3-9b47/evidence/charging-override/clock/FINDINGS.md) |
| `0x001D` | Accessory information | [Device information](device-info.md) |
| `0x0022`, `0x0023` | Case information request and report | Android opcode enum |
| `0x0024` | Host device information | [Host identity experiments](../android/PROTOCOL.md#host-identity-experiments) |
| `0x0029` | Set country code | [Android ATT access](../android/PROTOCOL.md#android-att-access) |
| `0x002B` | Stream-state information | Android opcode enum |
| `0x002D`, `0x002E` | Connected-host list request and report | [Host-list validation](../android/PROTOCOL.md#connection-state-and-parsing) |
| `0x0030`, `0x0031` | Proximity key request and response | [Android parser](../android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/packet/MagicKeysResponsePacket.kt) |
| `0x0045` | Fast Connect Complete (`FAST_CONNECT_COMPLETE`) | [Minimal observed frame, connection side effect and limits](airpods-pro3-9b47/host-features.md#opcode-0x45-minimal-frame-and-measured-boundaries) |
| `0x004B` | Conversation Awareness state | [Conversation Awareness](../android/PROTOCOL.md#conversation-awareness) |
| `0x004D` | Source feature capabilities | [Host identity experiments](../android/PROTOCOL.md#host-identity-experiments) |
| `0x004F` | UARP data, including MTIC telemetry assets | [9B47 audio exporter, iOS bridge and captured asset transfers](airpods-pro3-9b47/audio-transport.md), [identity, teardown trigger and MTIC solicitation](airpods-pro3-9b47/audio-enablement.md), [paired MTIC implementation](../android/PROTOCOL.md) |
| `0x0050` | Performance statistics (`PERF_STATS`) | [iOS connection/boot/A2DP/SCO setup records; 9B47 incoming default case, no established PLC getter](airpods-pro3-9b47/audio-transport.md#6-controller-diagnostics-and-perf_stats-remain-separate) |
| `0x0053` | Headphone Accommodations | [Preset and readback behavior](../android/PROTOCOL.md#headphone-accommodations) |
| `0x0058` | Microphone stream | [Call audio and microphone routing](../android/HQ-COMMUNICATION.md), [9B47 native AMP body and batching](airpods-pro3-9b47/audio-runtime.md) |
| `0x0059` | Dynamic End of Charge message | [Unix-seconds temporary window, independent OBC clear, retained preference and expiry](airpods-pro3-9b47/charging-override.md); offline firmware policy replay, physical charging test pending |
| `0x0063` | Custom EQ | Android opcode enum |

AACP capability entry `0x23` inside the `0x0002` response maps to Apple's
`cameraControlCapability` in the pinned host image. It is not opcode `0x0023`,
control `0x23`, or a camera activation command. See the
[camera mapping and unresolved activation](airpods-pro3-9b47/host-features.md#camera-capability-advertised-activation-unresolved).
