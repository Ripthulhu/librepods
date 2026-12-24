/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.app.Application
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothProfile
import android.content.Context
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.mockito.ArgumentMatchers.*
import org.mockito.Mockito.*
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [37], application = Application::class)
@Suppress("DEPRECATION")
class CaseSearchExtensionTest {
    private val context: Context = RuntimeEnvironment.getApplication()
    private val source = mock(BluetoothDevice::class.java)
    private val gatt = mock(BluetoothGatt::class.java)
    private lateinit var callback: BluetoothGattCallback

    private fun connect(onConnect: () -> Unit = {}) {
        `when`(source.connectGatt(eq(context), eq(false), any(BluetoothGattCallback::class.java),
            eq(BluetoothDevice.TRANSPORT_LE))).thenAnswer {
            callback = it.getArgument(2)
            onConnect()
            gatt
        }
    }

    private fun released() {
        val calls = inOrder(gatt)
        calls.verify(gatt).disconnect()
        calls.verify(gatt).close()
        verifyNoMoreInteractions(gatt)
        verify(source).connectGatt(eq(context), eq(false), any(BluetoothGattCallback::class.java),
            eq(BluetoothDevice.TRANSPORT_LE))
        verifyNoMoreInteractions(source)
    }

    @Test fun onlyFreshMatchingConnectableSetupSignalsCount() {
        val window = CaseSearchWindow()
        val at = 60_000_000_000L
        fun sample(t: Long, kind: SignalKind = SignalKind.IDENTIFIED_CASE) = NearbySignal(kind, -45, t)
        for (kind in SignalKind.entries - SignalKind.IDENTIFIED_CASE) {
            assertFalse(window.due(sample(0, kind), true, 0) { true })
        }
        assertFalse(window.due(sample(0), false, 0) { true })
        assertFalse(window.due(sample(1), true, 0) { true })
        assertFalse(window.due(sample(0), true, 2_000_000_001) { true })
        assertTrue(window.due(sample(0), true, 0) { true })
        assertFalse(window.due(sample(at-1), true, at) { error("too early") })
        assertFalse(window.due(sample(at), false, at) { true })
        assertTrue(window.due(sample(at), true, at) { true })
    }

    @Test fun immediateConnectionIsReleasedWithoutDiscoveryOrWrites() = runTest {
        connect { callback.onConnectionStateChange(gatt, 0, BluetoothProfile.STATE_CONNECTED) }
        doAnswer {
            callback.onConnectionStateChange(gatt, 0, BluetoothProfile.STATE_DISCONNECTED)
            null
        }.`when`(gatt).disconnect()
        assertTrue(extendCaseSearch(context, source) { true })
        released()
    }

    @Test fun failedLinkReportsFailureWithoutRetryingOnItsOwn() = runTest {
        connect { callback.onConnectionStateChange(gatt, 133, BluetoothProfile.STATE_DISCONNECTED) }
        assertFalse(extendCaseSearch(context, source) { true })
        released()
    }

    @Test fun timeoutAndLateCallbackCannotReopen() = runTest {
        connect()
        assertFalse(extendCaseSearch(context, source) { true })
        callback.onConnectionStateChange(gatt, 0, BluetoothProfile.STATE_CONNECTED)
        released()
    }

    @Test fun leavingFindClosesPendingAttemptEvenWithoutCallbacks() = runTest {
        connect()
        val job = launch(start = CoroutineStart.UNDISPATCHED) { extendCaseSearch(context, source) { true } }
        job.cancelAndJoin()
        released()
    }

    @Test fun busyOrChangedOwnerCancelsTheOperation() = runTest {
        assertFalse(extendCaseSearch(context, source) { false })
        verifyNoInteractions(source)
        var current = true
        connect { current = false }
        assertFalse(extendCaseSearch(context, source) { current })
        released()
    }

    @Test fun permissionLossDuringReleaseStillClosesTheClient() = runTest {
        connect { callback.onConnectionStateChange(gatt, 0, BluetoothProfile.STATE_CONNECTED) }
        doThrow(SecurityException()).`when`(gatt).disconnect()
        assertFalse(extendCaseSearch(context, source) { true })
        released()
    }
}
