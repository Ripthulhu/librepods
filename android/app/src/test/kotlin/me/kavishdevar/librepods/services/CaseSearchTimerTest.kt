/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import me.kavishdevar.librepods.core.devices.AppleSettings
import org.junit.Assert.*
import org.junit.Test

class CaseSearchTimerTest {
    private var wall = 1_800_000_000_000L
    private var elapsed = 2_000L
    private val armed = AppleSettings(caseSearchEnabled = true)
    private fun timer(boot: Long = 1L) = CaseSearchTimer(boot, { wall }, { elapsed })

    @Test fun oneDayStartsOnceAndIncludesSleep() {
        val timer = timer()
        val saved = timer.start(armed)
        assertEquals(wall + CASE_SEARCH_DAY_MS, saved.caseSearchUntilMs)
        elapsed += CASE_SEARCH_DAY_MS - 1
        assertSame(saved, timer.start(saved))
        assertEquals(1L, timer.remainingMs(saved))
        elapsed++
        assertEquals(0L, timer.remainingMs(saved))
        assertEquals(AppleSettings(), saved.withoutCaseSearch())
    }

    @Test fun clockCorrectionCannotExtendOrShortenTheDayEvenAcrossReload() {
        val saved = timer().start(armed.copy(caseSearchLidOpen = false))
        wall += 26 * 3_600_000L
        elapsed += 23 * 3_600_000L
        assertEquals(3_600_000L, timer().remainingMs(saved))
        val early = timer().lid(saved, true, elapsed * 1_000_000L)
        assertEquals(saved.caseSearchUntilMs, early.caseSearchUntilMs)
        wall -= 3 * 3_600_000L
        elapsed += 3_600_000L
        assertEquals(0L, timer().remainingMs(early))
        assertSame(early, timer().lid(early, true, elapsed * 1_000_000L))
        val closed = timer().lid(early, false, elapsed * 1_000_000L)
        val next = timer().lid(closed, true, (elapsed + 1) * 1_000_000L)
        assertEquals(0L, next.caseSearchUntilMs)
        assertEquals(CASE_SEARCH_DAY_MS, timer().remainingMs(timer().start(next)))
    }

    @Test fun rebootBridgesOnlyRemainingTimeAndThenIgnoresWallChanges() {
        val saved = timer().start(armed)
        wall += CASE_SEARCH_DAY_MS - 90_000L
        elapsed = 10L
        val restored = timer(2).restore(saved)
        assertEquals(90_000L, timer(2).remainingMs(restored))
        wall -= 60_000
        elapsed += 60_000
        assertEquals(30_000L, timer(2).remainingMs(restored))
        elapsed += 30_000
        assertEquals(0L, timer(2).remainingMs(restored))
    }

    @Test fun delayedLidAndUnknownLidAfterUpgradeCannotRearmAnExpiredDay() {
        val saved = timer().start(armed)
        elapsed += CASE_SEARCH_DAY_MS
        val at = elapsed * 1_000_000L
        assertEquals(saved.caseSearchUntilMs, timer().lid(saved, true, at).caseSearchUntilMs)
        val closed = saved.copy(caseSearchLidOpen = false)
        assertEquals(saved.caseSearchUntilMs, timer().lid(closed, true, at - 1).caseSearchUntilMs)
        assertEquals(0, timer().lid(closed, true, at).caseSearchUntilMs)
    }

    @Test fun migratingAnExpiredDeadlineStillRejectsABatchedOpenFromBeforeExpiry() {
        val old = armed.copy(caseSearchUntilMs = wall - 100, caseSearchLidOpen = false)
        val saved = timer().restore(old)
        assertEquals(0L, timer().remainingMs(saved))
        val at = (elapsed - 100) * 1_000_000L
        assertEquals(old.caseSearchUntilMs, timer().lid(saved, true, at - 1).caseSearchUntilMs)
        assertEquals(0L, timer().lid(saved, true, at).caseSearchUntilMs)
    }

    @Test fun invalidDeadlinesCannotOpenAWindow() {
        for (invalid in listOf(-1L, wall - 1, wall + CASE_SEARCH_DAY_MS + 1, Long.MAX_VALUE, Long.MIN_VALUE)) {
            val restored = timer().restore(armed.copy(caseSearchUntilMs = invalid))
            assertEquals(0L, timer().remainingMs(timer().start(restored)))
        }
    }
}
