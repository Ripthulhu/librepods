/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.aacp

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

/** One opportunity per witnessed Classic link loss, scoped to this paired device instance. */
internal class NextStemLink(private val now: () -> Long) {
    class Attempt(val automatic: Boolean, val until: Long)
    private var active: Attempt? = null
    private val deadline = MutableStateFlow(0L)
    val expiresAt = deadline.asStateFlow()
    private var dropped = false

    @Synchronized fun arm() {
        active = null
        dropped = false
        deadline.value = now() + 120_000L
    }

    @Synchronized fun cancel() {
        active = null
        deadline.value = 0L
        dropped = false
    }

    @Synchronized fun disconnected(classic: Boolean, automatic: Boolean = false) {
        if (!classic) return
        active = null
        if (automatic || deadline.value > now()) dropped = true else cancel()
    }

    // Consume on the first new control attachment, even if it is busy or fails.
    // A settings-only reconnect is never a reason to run the experiment.
    @Synchronized fun take(automatic: Boolean = false): Attempt? {
        val start = now()
        val until = if (automatic) start + 12_000L else deadline.value
        val allowed = dropped && until > start
        cancel()
        return if (!allowed) null else Attempt(automatic, until).also { active = it }
    }

    // The live socket may take time to open. Recheck consent at the write,
    // and spend the attempt even when the outcome of that write is unknown.
    @Synchronized fun claim(attempt: Attempt, automatic: Boolean): Boolean {
        if (active !== attempt) return false
        active = null
        return automatic == attempt.automatic && now() < attempt.until
    }
}
