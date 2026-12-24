/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.devices

import java.util.concurrent.atomic.AtomicReference

/** System queries must never hold the monitor that publishes motion samples. */
internal class SettingsAudioIdle(private val monitor: Any, private val nowNs: () -> Long,
    private val readIdle: () -> Boolean) {
    private data class Snapshot(val startedNs: Long, val idle: Boolean)
    private val snapshot = AtomicReference<Snapshot?>()

    fun isIdle(): Boolean = checkIdle(null)

    /** A route change can block the first idle query. Retry only our own expired positive read. */
    fun afterRouteChange(onExpired: (Long) -> Unit): Boolean = checkIdle(onExpired)

    private fun checkIdle(onExpired: ((Long) -> Unit)?): Boolean {
        if (!Thread.holdsLock(monitor)) {
            val pending = Snapshot(nowNs(), false)
            snapshot.set(pending)
            val result = read(pending) ?: return false
            if (onExpired != null && snapshot.get() === result) {
                val age = nowNs() - result.startedNs
                if (age > MAX_AGE_NS) {
                    onExpired(age)
                    val retry = Snapshot(nowNs(), false)
                    if (!snapshot.compareAndSet(result, retry) || read(retry) == null) return false
                }
            }
        }
        val observed = snapshot.get() ?: return false
        return observed.idle && nowNs() - observed.startedNs in 0..MAX_AGE_NS
    }

    private fun read(pending: Snapshot): Snapshot? {
        val result = pending.copy(idle = runCatching(readIdle).getOrDefault(false))
        if (!result.idle) {
            snapshot.set(result)
            return null
        }
        // A slower, older query cannot replace a newer busy result.
        snapshot.compareAndSet(pending, result)
        return result
    }

    private companion object {
        const val MAX_AGE_NS = 250_000_000L
    }
}
