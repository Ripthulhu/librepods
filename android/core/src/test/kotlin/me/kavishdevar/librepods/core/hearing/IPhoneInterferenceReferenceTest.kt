/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.hearing

import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.Point
import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.Trial
import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.coordinate
import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.select
import org.junit.Assert.assertEquals
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.zip.CRC32
import kotlin.math.nextDown
import kotlin.math.nextUp

class IPhoneInterferenceReferenceTest {
    @Test fun onlyAnEmptyRowInheritsInterferenceAndFourMixedCleanAnswersClearIt() {
        val first = Point(12.0, 0.0)
        val clean = Point(3.0, 0.0)
        val empty = Point(18.0, 0.0)
        val crossings = listOf(first, clean, empty)
        val flagged = Trial(first, heard = false, interference = true)
        val heard = Trial(clean, heard = true, interference = false)
        val missed = heard.copy(heard = false)
        val inherited = listOf(first, empty)
        assertEquals(inherited, select(crossings, listOf(flagged, heard, missed, missed)))
        assertEquals(inherited, select(crossings, listOf(flagged, heard, heard, heard, heard)))
        assertEquals(listOf(first), select(crossings, listOf(flagged, heard, missed, missed, missed)))
        assertEquals(crossings, select(crossings, listOf(flagged)))
        assertTrue(select(crossings, emptyList()).isEmpty()) // New ear starts clear.
    }

    @Test fun bothOrdersOfAll570ResponseAndInterferenceCountCasesMatchTheArm64Replay() {
        // 24A446, 0x2809e6f2c through row advance. One byte per replay in loop order.
        // A preceding row sets the incoming bit. An empty successor reveals the outgoing bit.
        val seed = Point(12.0, 4.0)
        val row = Point(2.0, 4.0)
        val next = Point(18.0, 4.0)
        val crc = CRC32()
        for (carry in listOf(false, true)) for (n in 0..8) {
            val crossings = if (carry) listOf(seed, row, next) else listOf(row, next)
            for (heard in 0..n) for (flagged in 0..n) {
                val trials = List(n) { Trial(row, heard = it < heard, interference = it >= n - flagged) }
                for (order in listOf(trials, trials.reversed())) {
                    val selected = select(crossings, order + Trial(seed, heard = true, interference = true))
                    crc.update((if (row in selected) 1 else 0) + (if (next in selected) 2 else 0))
                }
            }
        }
        assertEquals(0x48cfc52dL, crc.value)
    }

    @Test fun eachTrialMustMeetBothInclusiveWindowsWithoutRounding() {
        // Fixed model coordinates isolate the interval math from platform asinh rounding.
        val hz = listOf(250, 500, 1000, 2000, 3000, 4000, 6000, 8000)
        val windows = listOf(
            Triple(2.4327906486489863, 0.07908447597969959, 4.7864968213182735),
            Triple(4.550916823162454, 2.350918025837314, 6.750915620487593),
            Triple(7.702773976459156, 5.731497951328733, 9.67405000158958),
            Triple(11.513378832591185, 9.818629332630707, 13.208128332551663),
            Triple(13.874630047636519, 12.351230928573987, 15.39802916669905),
            Triple(15.575071734898074, 14.175069622028898, 16.97507384776725),
            Triple(17.989337701787818, 16.76453312418283, 19.214142279392807),
            Triple(19.708905833596873, 18.608886222745113, 20.808925444448633),
        )
        for ((i, window) in windows.withIndex()) {
            val (u, lo, hi) = window
            assertEquals(u, coordinate(hz[i].toDouble()), 1e-13)
            val rows = listOf(Point(u, 20.0))
            fun flag(x: Double, y: Double) = Trial(Point(x, y), heard = true, interference = true)
            assertEquals(rows, select(rows, listOf(flag(lo, 7.5))))
            assertEquals(rows, select(rows, listOf(flag(hi, 32.5))))
            val outside = listOf(flag(lo.nextDown(), 20.0), flag(hi.nextUp(), 20.0),
                flag(lo, 7.5.nextDown()), flag(hi, 32.5.nextUp()))
            assertTrue(select(rows, outside).isEmpty())
        }
    }

    @Test fun clampCrossingsBeforeSelectingNeighborsAndEmittingTheRow() {
        val crossings = listOf(Point(5.0, -50.0), Point(15.0, 120.0))
        val trials = listOf(Trial(Point(5.0, 7.5), false, true), Trial(Point(15.0, 57.5), true, true))
        assertEquals(listOf(Point(5.0, -5.0), Point(15.0, 70.0)), select(crossings, trials, -5.0, 70.0))
    }

    @Test fun invalidInputsCannotSilentlyBehaveLikeEmptyNeighborhoods() {
        for (bad in listOf(Double.NaN, Double.POSITIVE_INFINITY, Double.NEGATIVE_INFINITY)) {
            assertThrows(IllegalArgumentException::class.java) { coordinate(bad) }
            assertThrows(IllegalArgumentException::class.java) { Point(bad, 0.0) }
            assertThrows(IllegalArgumentException::class.java) { Point(1.0, bad) }
            assertThrows(IllegalArgumentException::class.java) { select(emptyList(), emptyList(), maximum = bad) }
        }
        assertThrows(IllegalArgumentException::class.java) { coordinate(0.0) }
        assertThrows(IllegalArgumentException::class.java) { select(emptyList(), emptyList(), 5.0, 5.0) }
        assertThrows(IllegalArgumentException::class.java) { select(listOf(Point(40.0, 0.0)), emptyList()) }
    }
}
