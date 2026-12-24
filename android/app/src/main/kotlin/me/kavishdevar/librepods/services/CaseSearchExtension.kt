/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothGatt
import android.bluetooth.BluetoothGattCallback
import android.bluetooth.BluetoothProfile
import android.content.Context
import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.withTimeoutOrNull
import java.util.concurrent.atomic.AtomicLong

private const val RENEW_NANOS = 480_000_000_000L
private const val RETRY_NANOS = 60_000_000_000L
private const val BUSY_NANOS = 2_000_000_000L
private const val MAX_AGE_NANOS = 2_000_000_000L

internal fun NearbySignal.freshForCaseLink(now: Long) = now - observedNanos in 0L..MAX_AGE_NANOS

/** Shared by Find and the background timer for one pair. Never retain a device or scan result. */
internal class CaseSearchWindow {
    private val nextCheck = AtomicLong()

    fun due(reading: NearbySignal, connectable: Boolean, now: Long, idle: () -> Boolean): Boolean {
        val deadline = nextCheck.get()
        if (!connectable || reading.kind != SignalKind.IDENTIFIED_CASE) return false
        if (reading.observedNanos < deadline || !reading.freshForCaseLink(now)) return false
        // The first sighting can already be near the end of the case's ten-minute window.
        // Reserve the retry interval before starting so cancellation also backs off.
        val ready = idle()
        return nextCheck.compareAndSet(deadline, now + if (ready) RETRY_NANOS else BUSY_NANOS) && ready
    }

    fun connected(started: Long) {
        nextCheck.set(started + RENEW_NANOS)
    }

    fun waiting(observed: Long) = observed < nextCheck.get()
}

private fun trace(event: String) {
    if (Log.isLoggable(FIND_TAG, Log.DEBUG)) Log.d(FIND_TAG, "extend_$event")
}

/**
 * On 9B47 a disconnect while the case is still advertising for setup rearms
 * its timer. No discovery, bonding, characteristic access or auto-connect.
 * Link callbacks confirm only the link. Only a new scan can update Find.
 */
@SuppressLint("MissingPermission")
@Suppress("DEPRECATION") // The direct LE overload is available on API 33 and later.
internal suspend fun extendCaseSearch(context: Context, source: BluetoothDevice, current: () -> Boolean): Boolean {
    val connected = CompletableDeferred<Boolean>()
    val disconnected = CompletableDeferred<Unit>()
    val callback = object : BluetoothGattCallback() {
        override fun onConnectionStateChange(gatt: BluetoothGatt, status: Int, newState: Int) {
            if (newState == BluetoothProfile.STATE_DISCONNECTED) disconnected.complete(Unit)
            if (status != BluetoothGatt.GATT_SUCCESS || newState == BluetoothProfile.STATE_DISCONNECTED) {
                connected.complete(false)
            } else if (newState == BluetoothProfile.STATE_CONNECTED) {
                connected.complete(true)
            }
        }
    }
    try {
        currentCoroutineContext().ensureActive()
        if (!current()) return false
        trace("start")
        val link = source.connectGatt(context, false, callback, BluetoothDevice.TRANSPORT_LE)
            ?: run { trace("unavailable"); return false }
        try {
            val result = try {
                withTimeoutOrNull(4_000) {
                    while (!connected.isCompleted && current()) {
                        withTimeoutOrNull(200) { connected.await() }
                    }
                    connected.isCompleted && connected.await()
                }
            } finally {
                link.disconnect()
            }
            when (result) {
                true -> {
                    trace("connected")
                    if (withTimeoutOrNull(1_000) { disconnected.await() } != null) trace("disconnected")
                    else trace("released")
                }
                false -> trace("ended")
                null -> trace("timeout")
            }
            return result == true
        } finally {
            link.close()
        }
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (expected: SecurityException) {
        trace("denied")
    } catch (expected: IllegalStateException) {
        currentCoroutineContext().ensureActive()
        trace("unavailable")
    }
    return false
}
