/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.utils.SealTestVolume.State.*
import org.junit.Assert.*
import org.junit.Test

class SealTestVolumeTest {
    private var level: Int? = 16
    private val writes = mutableListOf<Int>()
    private fun volume(original: Int = 16, apply: Boolean = true): SealTestVolume =
        SealTestVolume(original, 25, { level }) { writes.add(it); if (apply) level = it }

    private fun start(test: SealTestVolume) {
        assertEquals(WAIT, test.prepare(0))
        assertEquals(WAIT, test.prepare(20))
        assertEquals(WAIT, test.prepare(219))
        assertEquals(READY, test.prepare(220))
    }

    @Test fun consecutivePixelChecksCanStartAboveOrBelowHalf() = runBlocking {
        for (original in listOf(16, 16, 6)) {
            level = original
            val test = volume(original)
            start(test)
            assertEquals(12, level)
            assertEquals(READY, test.prepare(221))
            assertTrue(test.restore())
            assertTrue(test.restore())
            assertEquals(original, level)
        }
        assertEquals(listOf(12, 16, 12, 16, 12, 6), writes)
    }

    @Test fun alreadyAtTargetNeverWritesAndMuteCannotStart() = runBlocking {
        level = 12
        val test = volume(12)
        assertEquals(READY, test.prepare(0))
        assertTrue(test.restore())
        assertThrows(IllegalArgumentException::class.java) { volume(0) }
        assertThrows(IllegalArgumentException::class.java) { volume(26) }
        level = null
        assertEquals(UNAVAILABLE, volume().prepare(0))
        assertTrue(writes.isEmpty())
    }

    @Test fun deniedOrDelayedWriteNeverStartsAtOriginalVolume() = runBlocking {
        val delayed = volume(apply = false)
        assertEquals(WAIT, delayed.prepare(0))
        assertEquals(WAIT, delayed.prepare(499))
        assertEquals(UNAVAILABLE, delayed.prepare(500))
        assertFalse(delayed.restore())
        assertEquals(listOf(12), writes)
    }

    @Test fun manualChangesAreRespectedAndLostRoutesStayUnconfirmed() = runTest {
        for (change in listOf(9, null, 0)) {
            level = 16
            val test = volume()
            start(test)
            level = change
            assertEquals(if (change == null) UNAVAILABLE else CHANGED, test.prepare(221))
            level = 12
            assertEquals(change != null, test.restore())
        }
        level = 16
        val test = volume()
        start(test)
        level = null
        assertFalse(test.restore())
        assertEquals(listOf(12, 12, 12, 12), writes)
    }

    @Test fun aPinnedTrackDoesNotAuthorizeTheReplacementMediaRoute() = runTest {
        for (replacement in listOf(12, 9)) {
            var selected = true
            level = 16
            val test = SealTestVolume(16, 25, { if (selected) level else null }) {
                writes += it
                level = it
            }
            start(test)
            selected = false
            level = replacement
            assertEquals(UNAVAILABLE, test.prepare(225))
            selected = true
            level = 12
            assertFalse(test.restore())
        }
        assertEquals(listOf(12, 12), writes)
    }

    @Test fun routeLostDuringSetupCannotRestoreToAReplacement() = runTest {
        for (confirmed in listOf(false, true)) {
            level = 16
            val test = volume()
            assertEquals(WAIT, test.prepare(0))
            if (confirmed) assertEquals(WAIT, test.prepare(10))
            level = null
            assertEquals(UNAVAILABLE, test.prepare(20))
            level = 12
            assertFalse(test.restore(25))
        }
        assertEquals(listOf(12, 12), writes)
    }

    @Test fun drainDistinguishesUserAdjustmentFromLostRouteAndNeverRetriesOnReplacement() = runTest {
        for (change in listOf(9, 0, null)) {
            level = 16
            val test = volume()
            start(test)
            launch { delay(190); level = change }
            assertEquals(change != null, test.restore())
            assertEquals(change, level)
            level = 12
            assertEquals(change != null, test.restore())
        }
        assertEquals(listOf(12, 12, 12), writes)
    }

    @Test fun unacknowledgedRestoreCannotReportSuccessOnASecondCleanup() = runTest {
        val test = SealTestVolume(16, 25, { level }) { value ->
            writes += value
            if (value == 12) level = value
        }
        start(test)
        assertFalse(test.restore())
        assertFalse(test.restore())
        assertEquals(listOf(12, 16), writes)
    }

    @Test fun aChangeDuringSetupDoesNotGetReversed() = runBlocking {
        val test = volume()
        assertEquals(WAIT, test.prepare(0))
        assertEquals(WAIT, test.prepare(5))
        level = 16
        assertEquals(CHANGED, test.prepare(60))
        assertTrue(test.restore())
        assertEquals(listOf(12), writes)
    }

    @Test fun cancellationDuringSetupWaitsForTheOutstandingWriteAndThenRestores() = runTest {
        for (lag in listOf(0L, 20L, 51L, 150L, 490L)) {
            level = 2
            writes.clear()
            val test = SealTestVolume(2, 25, { level }) { value ->
                writes += value
                if (value == 12) launch { delay(lag); level = value } else level = value
            }
            assertEquals(WAIT, test.prepare(0))
            assertTrue(test.restore(0))
            assertEquals(listOf(12, 2), writes)
            assertEquals(2, level)
        }
    }

    @Test fun pendingSetupCannotWriteAcrossMuteUserChangeOrRouteLoss() = runTest {
        for (change in listOf(0, 3, null)) {
            level = 2
            val test = volume(2, apply = false)
            assertEquals(WAIT, test.prepare(0))
            launch { delay(10); level = change }
            assertEquals(change != null, test.restore(0))
            assertEquals(change, level)
        }
        assertEquals(listOf(12, 12, 12), writes)
    }

    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
    @Test fun cleanupUsesOnlyTheRemainingSetupTimeAndReportsUncertainty() = runTest {
        val test = volume(apply = false)
        assertEquals(WAIT, test.prepare(10))
        assertFalse(test.restore(460))
        assertEquals(50L, testScheduler.currentTime)
        assertEquals(listOf(12), writes)
    }

    @Test fun cancelledWhileWaitingForTheBudsRestoresTheLevel() = runBlocking {
        val test = volume()
        val waiting = CompletableDeferred<Unit>()
        val task = launch {
            try {
                start(test)
                waiting.complete(Unit)
                awaitCancellation()
            } finally { withContext(NonCancellable) { test.restore() } }
        }
        waiting.await()
        task.cancelAndJoin()
        assertEquals(listOf(12, 16), writes)
    }
}
