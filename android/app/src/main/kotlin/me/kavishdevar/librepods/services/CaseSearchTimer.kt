/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.content.Context
import android.os.SystemClock
import android.provider.Settings
import me.kavishdevar.librepods.core.devices.AppleSettings

internal const val CASE_SEARCH_DAY_MS = 24 * 60 * 60 * 1_000L

// If BOOT_COUNT is unavailable, still use elapsed time throughout this process.
private val processBoot = -System.currentTimeMillis()
internal fun caseSearchBoot(context: Context): Long = try {
    Settings.Global.getInt(context.contentResolver, Settings.Global.BOOT_COUNT, -1)
        .takeIf { it >= 0 }?.toLong() ?: processBoot
} catch (expected: SecurityException) { processBoot }

internal fun AppleSettings.withoutCaseSearch() = copy(
    caseSearchEnabled = false, caseSearchUntilMs = 0, caseSearchElapsedUntilMs = 0,
    caseSearchBoot = null, caseSearchLidOpen = null,
)

/** Use wall time only for the displayed date and to bridge a reboot or an older saved row. */
internal class CaseSearchTimer(
    private val boot: Long,
    private val wall: () -> Long = System::currentTimeMillis,
    private val elapsed: () -> Long = SystemClock::elapsedRealtime,
) {
    fun remainingMs(saved: AppleSettings): Long {
        if (saved.caseSearchUntilMs <= 0) return 0
        val sameBoot = saved.caseSearchBoot == boot
        val end = if (sameBoot) saved.caseSearchElapsedUntilMs else saved.caseSearchUntilMs
        val now = if (sameBoot) elapsed() else wall()
        return if (end > now && end <= now + CASE_SEARCH_DAY_MS) end - now else 0L
    }

    fun restore(saved: AppleSettings): AppleSettings {
        if (!saved.caseSearchEnabled || saved.caseSearchUntilMs == 0L || saved.caseSearchBoot == boot) return saved
        // Keep even a recently elapsed deadline. A batched open observation can predate it.
        val now = wall()
        val end = saved.caseSearchUntilMs
        val deadline = if (end in 1..(now + CASE_SEARCH_DAY_MS)) {
            (elapsed() + (end - now)).coerceAtLeast(0L)
        } else 0L
        return saved.copy(caseSearchBoot = boot, caseSearchElapsedUntilMs = deadline)
    }

    fun start(saved: AppleSettings): AppleSettings =
        if (saved.caseSearchEnabled && saved.caseSearchUntilMs == 0L) saved.copy(
            caseSearchUntilMs = wall() + CASE_SEARCH_DAY_MS,
            caseSearchBoot = boot, caseSearchElapsedUntilMs = elapsed() + CASE_SEARCH_DAY_MS,
        ) else saved

    // A replayed open state, even after a restart, cannot grant another day.
    fun lid(saved: AppleSettings, open: Boolean, observedNanos: Long): AppleSettings {
        if (!saved.caseSearchEnabled || saved.caseSearchLidOpen == open) return saved
        val next = restore(saved).copy(caseSearchLidOpen = open)
        val reopened = open && saved.caseSearchLidOpen == false
        return if (reopened && next.caseSearchUntilMs != 0L && observedNanos / 1_000_000L >= next.caseSearchElapsedUntilMs) {
            next.copy(caseSearchUntilMs = 0, caseSearchElapsedUntilMs = 0, caseSearchBoot = null)
        } else next
    }
}
