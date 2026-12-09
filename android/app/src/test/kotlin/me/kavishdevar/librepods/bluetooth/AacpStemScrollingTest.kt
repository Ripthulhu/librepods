/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.bluetooth

import android.Manifest
import android.app.Application
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothSocket
import me.kavishdevar.librepods.core.bluetooth.aacp.AACPManager
import me.kavishdevar.librepods.core.bluetooth.aacp.types.AppleEvent
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.data.StemSwipeAction
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.ConnectionState
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.shadow.api.Shadow

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, shadows = [ProtocolReportSocketShadow::class])
class AacpStemScrollingTest {
    private val scrolling = AppleSettings(leftSinglePressAction = StemAction.DO_NOTHING,
        stemSwipeAction = StemSwipeAction.SCROLL_SCREEN)

    @Test fun scrollingUsesTheCapturedButtonSendSequenceAndRestoresTheComposedClickMask() = withTransport(scrolling) { device, socket, output ->
        assertTrue(context(device, socket, true))
        assertTrue(device.configureHoldActions(socket))
        assertEquals(listOf(5 to 0, 0x39 to 0, 5 to 1), requests(output))
        for (bud in StemPressBud.entries) {
            assertEquals(StemAction.SCROLL_UP, device.hostStemAction(event(device, socket, StemPressType.SWIPE_UP, bud), "reader.app"))
            assertEquals(StemAction.SCROLL_DOWN, device.hostStemAction(event(device, socket, StemPressType.SWIPE_DOWN, bud), "reader.app"))
            assertEquals(StemAction.NEXT_TRACK, device.hostStemAction(event(device, socket, StemPressType.DOUBLE_PRESS, bud), "reader.app"))
            assertEquals(StemAction.CYCLE_NOISE_CONTROL_MODES, device.hostStemAction(event(device, socket, StemPressType.LONG_PRESS, bud), "reader.app"))
        }
        assertNull(device.hostStemAction(event(device, socket, StemPressType.SWIPE_UP), "other.app"))
        assertTrue(context(device, socket, false))
        assertEquals(listOf(5 to 0, 0x39 to 0, 5 to 1, 5 to 0, 0x39 to 7), requests(output))
        assertNull(device.hostStemAction(event(device, socket, StemPressType.SWIPE_UP), "reader.app"))
        assertEquals(StemAction.DO_NOTHING, device.hostStemAction(event(device, socket, StemPressType.SINGLE_PRESS), "reader.app"))
    }

    @Test fun freshPro3SessionClearsUnknownForwardingEvenWithoutASavedScrollChoice() {
        for (model in listOf(AirPodsModel.AIRPODS_PRO_3, AirPodsModel.AIRPODS_PRO_2_USBC, AirPodsModel.UNKNOWN)) {
            withTransport(AppleSettings(), model) { device, socket, output ->
                assertTrue(device.configureHoldActions(socket))
                val expected = if (model == AirPodsModel.AIRPODS_PRO_3) listOf(5 to 0, 0x39 to 0) else listOf(0x39 to 0)
                assertEquals(expected, requests(output))
                assertFalse(device.stemGestureControlState.value.scrollingActive)
                assertEquals(StemSwipeAction.VOLUME, device.settings.value.stemSwipeAction)
            }
        }
    }

    @Test fun aFailedButtonClearCannotRunActionsAndTheSameContextCanRetrySafely() = withTransport(scrolling) { device, socket, output ->
        context(device, socket, true)
        device.configureHoldActions(socket)
        output.bytes.reset()
        output.failWrites = true
        assertFalse(context(device, socket, false))
        assertNull(device.stemGestureControlState.value.requestedButtonSend)
        assertFalse(device.stemGestureControlState.value.scrollingActive)
        assertNull(device.hostStemAction(event(device, socket, StemPressType.SINGLE_PRESS), "reader.app"))
        assertEquals(0, output.bytes.size())
        output.failWrites = false
        assertTrue(context(device, socket, false))
        assertEquals(listOf(5 to 0, 0x39 to 7), requests(output))
        assertEquals(false, device.stemGestureControlState.value.requestedButtonSend)
    }

    @Test fun unsupportedSavedScrollingNeverRequestsButtonSendAndCannotBeAssigned() =
        withTransport(scrolling, AirPodsModel.AIRPODS_PRO_2_USBC) { device, socket, output ->
            context(device, socket, true)
            assertTrue(device.configureHoldActions(socket))
            assertFalse(device.setStemSwipeAction(StemSwipeAction.SCROLL_SCREEN))
            assertEquals(listOf(0x39 to 7), requests(output))
            assertNull(device.hostStemAction(event(device, socket, StemPressType.SWIPE_UP), "reader.app"))
            assertFalse(device.stemGestureControlState.value.scrollingActive)
        }

    @Test fun aSocketRetiredDuringButtonEnableCannotPublishOrWriteToTheReplacement() = withTransport(scrolling) { device, socket, output ->
        context(device, socket, false)
        device.configureHoldActions(socket)
        output.bytes.reset()
        val replacement = socket()
        try {
            output.beforeWrite = { output.beforeWrite = { bind(device.aacp, replacement) } }
            assertFalse(context(device, socket, true))
            assertEquals(listOf(0x39 to 0, 5 to 1), requests(output))
            assertNull(device.stemGestureControlState.value.requestedButtonSend)
            assertFalse(device.stemGestureControlState.value.scrollingActive)
            assertNull(device.hostStemAction(event(device, socket, StemPressType.SWIPE_UP), "reader.app"))
            assertEquals(0, Shadow.extract<ProtocolReportSocketShadow>(replacement).output.bytes.size())
        } finally { replacement.close() }
    }

    private fun context(device: AppleDevice, socket: BluetoothSocket, available: Boolean): Boolean =
        device.updateStemGestureContext(true, false, null, socket, device.state.value.controlSession,
            foregroundAppPackage = "reader.app", scrollingAvailable = available)

    private fun event(device: AppleDevice, socket: BluetoothSocket, type: StemPressType,
                      bud: StemPressBud = StemPressBud.LEFT) = AppleEvent.StemPress(type, bud, socket, device.state.value.controlSession)

    private fun requests(output: ProtocolReportOutput): List<Pair<Int, Int>> =
        output.bytes.toByteArray().toList().chunked(11).map {
            assertEquals(11, it.size)
            (it[6].toInt() and 255) to (it[7].toInt() and 255)
        }

    private fun socket(): BluetoothSocket = Shadow.newInstanceOf(BluetoothSocket::class.java).also { it.connect() }

    private fun bind(manager: AACPManager, socket: BluetoothSocket) {
        AACPManager::class.java.getDeclaredField("socket").apply { isAccessible = true }.set(manager, socket)
    }

    private fun withTransport(settings: AppleSettings, model: AirPodsModel = AirPodsModel.AIRPODS_PRO_3,
                              test: (AppleDevice, BluetoothSocket, ProtocolReportOutput) -> Unit) {
        val context = RuntimeEnvironment.getApplication()
        shadowOf(context).grantPermissions(Manifest.permission.BLUETOOTH_CONNECT)
        val adapter = context.getSystemService(BluetoothManager::class.java).adapter
        val device = AppleDevice(context, adapter, adapter.getRemoteDevice("00:11:22:33:44:55"), ConnectionState.CONNECTED)
        device.loadInitialState(AppleState(), settings, AppleMetadata(model = model))
        val socket = socket()
        bind(device.aacp, socket)
        device.aacp.processPacket(byteArrayOf(4, 0, 4, 0, 9, 0, 0x0d, 2, 0, 0, 0), socket)
        try { test(device, socket, Shadow.extract<ProtocolReportSocketShadow>(socket).output) }
        finally { device.aacp.disconnect(); socket.close() }
    }
}
