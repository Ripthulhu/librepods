package me.kavishdevar.librepods.core.bluetooth.aacp

import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

private val serviceCloseTimer by lazy {
    Executors.newSingleThreadScheduledExecutor { task ->
        Thread(task, "LibrePods-service-close").apply { isDaemon = true }
    }
}

/** Fixed terminal clear for a deliberate stop of an accepted service, never a peer close. */
internal fun stemGestureReleasePacket(): ByteArray = byteArrayOf(4, 0, 4, 0, 9, 0, 0x39, 0, 0, 0, 0)

internal fun stemButtonSendReleasePacket(): ByteArray = byteArrayOf(4, 0, 4, 0, 9, 0, 0x05, 0, 0, 0, 0)

/** Readiness must already be retired. Closing BluetoothSocket aborts a blocked write. */
internal fun finishLogicalServiceClose(writeResponse: () -> Unit, close: () -> Unit,
    timeoutMillis: Long = 250) {
    val closed = AtomicBoolean()
    val closeOnce = { if (closed.compareAndSet(false, true)) close() }
    var timeout: ScheduledFuture<*>? = null
    try {
        timeout = serviceCloseTimer.schedule({ closeOnce() }, timeoutMillis, TimeUnit.MILLISECONDS)
        writeResponse()
    } finally {
        timeout?.cancel(false)
        closeOnce()
    }
}
