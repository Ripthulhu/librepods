# Pinned public application source excerpts

Source checkout commit: `12c7de6763dfa473e0d0afcce3ba94f385272449`.

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/AACPManager.kt (319–335)

```kotlin
        if (ownsAudioSocket(expected)) {
            Log.i(TAG, "initializing connection hearingSupport=${settings.experimentalHearingCapability} " +
                "macSource=${settings.experimentalMacSourceAnnouncement}")

            if (!connectService4(expected)) return false
            delay(200.milliseconds)
            if (!sendSourceFeatureCapabilities(expected, settings.experimentalHearingCapability)) return false
            if (settings.experimentalMacSourceAnnouncement && !sendPacket(AACPPacket.createUnknownPacket(
                    MessageOpcode.DEVICE_INFO, macSourceAnnouncementPayload()), expected)) return false
            delay(200.milliseconds)
            if (!sendNotificationRequest(expected)) return false
            if (!sendCapabilitiesRequest(expected)) return false
            if (!device.configureHoldActions(expected)) return false
            delay(200.milliseconds)
            if (!sendCountryCode(expected)) return false
            delay(200.milliseconds)
            if (!sendRequestMagicKeys((MagicKeyType.IRK.value + MagicKeyType.ENC_KEY.value).toByte(), expected)) return false
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/AACPManager.kt (864–883)

```kotlin
            MessageOpcode.STEM_PRESS -> {
                val packet = StemPressPacket.parse(packet)

                publishForTransport(this, sourceSocket, ::captureAudioSocket) {
                    // Retirement cancels an emission if a subscriber makes it suspend.
                    connectionScope?.launch(start = CoroutineStart.UNDISPATCHED) {
                        device.emitEvent(
                            AppleEvent.StemPress(
                                pressType = packet.stemPressType,
                                bud = packet.stemPressBud,
                                sourceSocket = sourceSocket
                            )
                        )
                    }

                    device.updateState {
                        it.copy(
                            aacpPackets = it.aacpPackets + packet
                        )
                    }
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/AACPManager.kt (1403–1419)

```kotlin
    fun sendRawGesturesConfig(
        singlePressCustomized: Boolean = false,
        doublePressCustomized: Boolean = false,
        triplePressCustomized: Boolean = false,
        longPressCustomized: Boolean = false
    ): Boolean {
        val value = (
            (if (singlePressCustomized) 0x01 else 0) or
            (if (doublePressCustomized) 0x02 else 0) or
            (if (triplePressCustomized) 0x04 else 0) or
            (if (longPressCustomized) 0x08 else 0)
        ).toByte()

        return sendControlCommand(
            ControlCommandIdentifier.RAW_GESTURES_CONFIG.value, value
        )
    }
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AppleDevice.kt (974–1022)

```kotlin
    private val holdActionLock = Any()
    private var holdActionSocket: BluetoothSocket? = null
    private var rawHoldActions = false

    /** 0x39 delegates only holds; normal single/double/triple presses stay native. */
    fun configureHoldActions(expected: BluetoothSocket): Boolean = synchronized(holdActionLock) {
        applyHoldActions(expected, settings.value)
    }

    private fun applyHoldActions(expected: BluetoothSocket, choice: AppleSettings): Boolean {
        val customized = choice.leftLongPressAction == StemAction.DIGITAL_ASSISTANT ||
            choice.rightLongPressAction == StemAction.DIGITAL_ASSISTANT
        if (!aacp.ownsAudioSocket(expected)) return false
        if (holdActionSocket === expected && rawHoldActions == customized) return true
        val packet = ControlCommandPacket.create(
            ControlCommand(
                ControlCommandIdentifier.RAW_GESTURES_CONFIG, byteArrayOf(if (customized) 8 else 0)))
        if (!aacp.sendPacket(packet, expected) || !aacp.ownsAudioSocket(expected)) return false
        holdActionSocket = expected
        rawHoldActions = customized
        return true
    }

    fun setLongPressAction(side: String, action: StemAction,
                          expectedSocket: BluetoothSocket? = aacp.captureAudioSocket(),
                          expectedSession: Long = state.value.controlSession): Boolean = synchronized(holdActionLock) {
        val left = when (side.lowercase(java.util.Locale.ROOT)) { "left" -> true; "right" -> false; else -> return@synchronized false }
        if (action !in setOf(StemAction.CYCLE_NOISE_CONTROL_MODES, StemAction.DIGITAL_ASSISTANT)) return@synchronized false
        val expected = expectedSocket?.takeIf {
            aacp.ownsAudioSocket(it) && state.value.controlSession == expectedSession
        } ?: return@synchronized false
        val choice = if (left) settings.value.copy(leftLongPressAction = action) else settings.value.copy(rightLongPressAction = action)
        if (!applyHoldActions(expected, choice)) return@synchronized false
        updateSettings { if (left) it.copy(leftLongPressAction = action) else it.copy(rightLongPressAction = action) }
        true
    }

    fun hostHoldAction(event: AppleEvent.StemPress): StemAction? = synchronized(holdActionLock) {
        if (event.pressType != StemPressType.LONG_PRESS || !rawHoldActions ||
            holdActionSocket !== event.sourceSocket || !aacp.ownsAudioSocket(event.sourceSocket)) return@synchronized null
        if (event.bud == StemPressBud.LEFT) settings.value.leftLongPressAction else settings.value.rightLongPressAction
    }

    fun cycleHoldListeningMode(event: AppleEvent.StemPress): Boolean = synchronized(holdActionLock) {
        if (hostHoldAction(event) != StemAction.CYCLE_NOISE_CONTROL_MODES) return@synchronized false
        val mode = state.value.nextHoldListeningMode(settings.value, metadata.value) ?: return@synchronized false
        aacp.sendPacket(ControlCommandPacket.create(
            ControlCommand(ControlCommandIdentifier.LISTENING_MODE, byteArrayOf(mode.toByte()))), event.sourceSocket)
    }
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/data/StemAction.kt (23–58)

```kotlin
// TODO: make DeviceComponent, BatteryComponent, and StemPressBud the same with helpers to parse from byte for specific messages
enum class StemPressBud(val value: Byte) {
    LEFT(0x01), RIGHT(0x02);

    companion object {
        fun fromByte(byte: Byte): StemPressBud? = entries.find { it.value == byte }
    }
}

enum class StemPressType(val value: Byte) {
    SINGLE_PRESS(0x05), DOUBLE_PRESS(0x06), TRIPLE_PRESS(0x07), LONG_PRESS(0x08);

    companion object {
        fun fromByte(byte: Byte): StemPressType? = entries.find { it.value == byte }
    }
}

@Serializable
enum class StemAction {
    PLAY_PAUSE,
    PREVIOUS_TRACK,
    NEXT_TRACK,
    DIGITAL_ASSISTANT,
    CYCLE_NOISE_CONTROL_MODES;
    companion object {
        fun fromString(action: String): StemAction? {
            return entries.find { it.name == action }
        }
        val defaultActions: Map<StemPressType, StemAction> = mapOf(
            StemPressType.SINGLE_PRESS to PLAY_PAUSE,
            StemPressType.DOUBLE_PRESS to NEXT_TRACK,
            StemPressType.TRIPLE_PRESS to PREVIOUS_TRACK,
            StemPressType.LONG_PRESS to CYCLE_NOISE_CONTROL_MODES,
        )
    }
}
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/packet/StemPressPacket.kt (1–36)

```kotlin
package me.kavishdevar.librepods.core.bluetooth.aacp.packet

import me.kavishdevar.librepods.core.bluetooth.aacp.types.MessageOpcode
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.devices.PacketDestination

data class StemPressPacket(
    val stemPressBud: StemPressBud,
    val stemPressType: StemPressType,
    override val payload: ByteArray,
): AACPPacket {
    override val destination: PacketDestination = PacketDestination.HOST

    override val type: AACPPacketType = AACPPacketType.MESSAGE
    override val service: Byte = 0x04

    override val opcode = MessageOpcode.STEM_PRESS

    companion object {
        fun parse(
            packet: ByteArray,
        ): StemPressPacket {
            if (packet.size != 8) {
                throw IllegalArgumentException("Data array too short to parse Stem Press Response")
            }

            val payload = packet.copyOfRange(6, packet.size)

            val bud = StemPressBud.fromByte(payload[1])?: throw IllegalArgumentException("Invalid bud value: ${payload[1]}")
            val type = StemPressType.fromByte(payload[0])?: throw IllegalArgumentException("Invalid type value: ${payload[0]}")

            return StemPressPacket(bud, type, payload)
        }
    }
}
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AppleSettings.kt (31–39)

```kotlin
    val headGesturesHorizontalOffset: Int = 28,
    val headTrackingInterval: Duration = 40.milliseconds,
    // Old saved values were never sent to the accessory; keep captured defaults until explicitly changed.
    val headTrackingIntervalConfigured: Boolean = false,

    val leftLongPressAction: StemAction = StemAction.CYCLE_NOISE_CONTROL_MODES, // left_long_press_action
    val rightLongPressAction: StemAction = StemAction.CYCLE_NOISE_CONTROL_MODES, // right_long_press_action

    val showIslandPopup: Boolean = true, // show_island_popup
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/services/LibrePodsService.kt (1266–1288)

```kotlin

    fun observeStemActions(device: AppleDevice): Job = serviceScope.launch(Dispatchers.IO, start = CoroutineStart.UNDISPATCHED) {
        device.events.collect { event ->
            if (event !is AppleEvent.StemPress) return@collect
            fun current() = !destroying && devices.value[device.macAddress] === device &&
                isNearbyDeviceAudioConnected(device) && device.aacp.ownsAudioSocket(event.sourceSocket)
            if (Log.isLoggable(STEM_ACTIONS_TAG, Log.DEBUG))
                Log.d(STEM_ACTIONS_TAG, "hold=${event.pressType}/${event.bud} current=${current()} action=${if (current()) device.hostHoldAction(event) else null}")
            if (!current()) return@collect
            when (device.hostHoldAction(event)) {
                StemAction.DIGITAL_ASSISTANT -> withContext(Dispatchers.Main.immediate) {
                    if (current() && device.hostHoldAction(event) == StemAction.DIGITAL_ASSISTANT &&
                        !AssistantLauncher.launch(this@LibrePodsService))
                        Toast.makeText(this@LibrePodsService, R.string.assistant_launch_failed, Toast.LENGTH_LONG).show()
                }
                StemAction.CYCLE_NOISE_CONTROL_MODES -> device.cycleHoldListeningMode(event)
                else -> Unit
            }
        }
    }

    /** Another host took the audio route through the buds: show the "Moved to …" island (upstream parity). */
    fun observeRoutingEvents(device: AppleDevice): Job = serviceScope.launch(Dispatchers.IO, start = CoroutineStart.UNDISPATCHED) {
```
