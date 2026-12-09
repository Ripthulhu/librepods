# Source audit excerpts
Source code is unchanged by the docs publication; each complete source file is pinned below.

## android/app/src/main/kotlin/me/kavishdevar/librepods/services/LibrePodsAccessibilityService.kt:29-69
SHA-256 of complete file: `462c3e7ced36fadb4ea180ac5bb63ab6190bab33f0f6612aee2e83add7a5f599`
```kotlin
class LibrePodsAccessibilityService: AccessibilityService() {
    companion object {
        val instance = MutableStateFlow(null as LibrePodsAccessibilityService?)

        val isCameraOpen = MutableStateFlow(false)

        val cameraPackages = mutableSetOf(
            "com.google.android.GoogleCamera",
            "com.sec.android.app.camera",
            "com.android.camera",
            "com.oppo.camera",
            "com.motorola.camera2",
            "org.codeaurora.snapcam"
        )
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance.value = this
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        try {
            if (event?.eventType == AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
                val packageName = event.packageName?.toString() ?: return
                val isCamera = cameraPackages.contains(packageName) || packageName.contains("camera", ignoreCase = true)
                isCameraOpen.value = isCamera
            }
        } catch (e: Exception) {
            Log.e("OptionalAccessibility", "Error handling accessibility event", e)
        }
    }

    override fun onInterrupt() {}

    override fun onUnbind(intent: Intent?): Boolean {
        instance.value = null
        isCameraOpen.value = false
        return super.onUnbind(intent)
    }
}
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/presentation/screens/apple/CameraControlScreen.kt:20-81
SHA-256 of complete file: `0c3f38cbb688cba068dd68643d7343ed4cf2bf91d3078ab15736f9a954af0f8b`
```kotlin

//@Composable
//fun CameraControlScreen(viewModel: AppleViewModel) {
//    val context = LocalContext.current
//    val currentCameraAction by viewModel.cameraAction.collectAsState()
//
//    fun isAppListenerServiceEnabled(context: Context): Boolean {
//        val am = context.getSystemService(Context.ACCESSIBILITY_SERVICE) as AccessibilityManager
//        val enabledServices =
//            am.getEnabledAccessibilityServiceList(AccessibilityServiceInfo.FEEDBACK_ALL_MASK)
//        val serviceComponent = ComponentName(context, AppListenerService::class.java)
//        return enabledServices.any {
//            it.resolveInfo.serviceInfo.packageName == serviceComponent.packageName &&
//                it.resolveInfo.serviceInfo.name == serviceComponent.className
//        }
//    }
//
//    fun handleSelection(action: StemPressType?) {
//        if (action != null && !isAppListenerServiceEnabled(context)) {
//            context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
//        } else {
//            viewModel.setCameraAction(action)
//        }
//    }
//
//    val cameraOptions = remember(currentCameraAction) {
//        listOf(
//            SelectItem(
//                name = "Off",
//                selected = currentCameraAction == null,
//                onClick = { handleSelection(null) }
//            ),
//            SelectItem(
//                name = "Press once",
//                selected = currentCameraAction == StemPressType.SINGLE_PRESS,
//                onClick = { handleSelection(StemPressType.SINGLE_PRESS) }
//            ),
//            SelectItem(
//                name = "Press and hold AirPods",
//                selected = currentCameraAction == StemPressType.LONG_PRESS,
//                onClick = { handleSelection(StemPressType.LONG_PRESS) }
//            )
//        )
//    }
//
//    val backdrop = rememberLayerBackdrop()
//
//    StyledScaffold(
//        titleRes = stringResource(R.string.camera_control)
//    ) { spacerHeight ->
//        Column(
//            modifier = Modifier
//                .fillMaxSize()
//                .layerBackdrop(backdrop)
//                .padding(horizontal = 16.dp),
//            verticalArrangement = Arrangement.spacedBy(16.dp)
//        ) {
//            Spacer(modifier = Modifier.height(spacerHeight))
//            StyledSelectList(items = cameraOptions)
//        }
//    }
//}
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AppleDevice.kt:973-1024
SHA-256 of complete file: `13fcc36ceb5e7f7a8c25ba1c8aa4447c78a209f8dbffdf38fcab1df636992915`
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

    fun renameDevice(newName: String, expected: BluetoothSocket? = aacp.captureAudioSocket()): Boolean =
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AppleDevice.kt:1120-1137
SHA-256 of complete file: `13fcc36ceb5e7f7a8c25ba1c8aa4447c78a209f8dbffdf38fcab1df636992915`
```kotlin

    fun sendRawPacket(data: ByteArray): Boolean = aacp.sendRawPacket(data)

////    private val _cameraAction = MutableStateFlow(
////        sharedPreferences.getString("camera_action", null)
////            ?.let { value -> StemPressType.entries.find { it.name == value } })
////
////    val cameraAction: StateFlow<StemPressType?> = _cameraAction
////
////    fun setCameraAction(action: StemPressType?) {
////        sharedPreferences.edit {
////            if (action == null) remove("camera_action")
////            else putString("camera_action", action.name)
////        }
////        _cameraAction.value = action
////    }

}
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/services/LibrePodsService.kt:1267-1291
SHA-256 of complete file: `239bb19bb27afab80370de2bc22fd89930acdeee713f3d48c3e5feafed5db912`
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
        device.events.collect { event ->
            val (reversed, name) = when (event) {
                is AppleEvent.ShowNearbyUi -> false to event.deviceName
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/packet/StemPressPacket.kt:1-35
SHA-256 of complete file: `b80c340a7ddbcae0d9fda9717570543df05ae68085b35a2e1f05fe94b0545f91`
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
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/data/StemAction.kt:24-58
SHA-256 of complete file: `716d7ab36034a4d4c0131f0bb70607426d2802165e69c70d694b3ddd40cf9890`
```kotlin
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

