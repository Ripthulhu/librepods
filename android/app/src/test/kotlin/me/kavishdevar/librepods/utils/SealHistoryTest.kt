/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import me.kavishdevar.librepods.core.bluetooth.aacp.EarTipFit
import org.junit.Assert.*
import org.junit.Test
import java.time.ZoneOffset

class SealHistoryTest {
    private val medium = TipSizes(TipSize.M, TipSize.M)
    private val ear = EarTipFit.Ear(-3f, 0f, .5f, List(20) { 1f })
    private val result = EarTipFit.Result(ear, ear)
    private fun test(day: Int, l: Float, r: Float, sizes: TipSizes = medium, run: Int = 0): SealEntry {
        val time = 86_400_000L * day + run
        fun reading(tip: TipSize, score: Float) = SealReading(tip, score, List(20) { day + run / 100f })
        return SealEntry(time, reading(sizes.left, l), reading(sizes.right, r))
    }

    @Test fun onlyConfidentCompleteResponsesAreAccepted() {
        fun from(ear: EarTipFit.Ear) = SealEntry.from(result.copy(left = ear), medium, 1)
        assertNotNull(from(ear))
        assertNull(from(ear.copy(confidence = -3.1f)))
        assertNull(from(ear.copy(filterPower = emptyList())))
        for (i in 2..4) assertNull(from(ear.copy(filterPower = List(20) { if (i == it) 0f else 1f })))
        assertNull(SealEntry.from(result.copy(right = ear.copy(confidence = -4f)), medium, 1))
    }

    @Test fun missingOptionalPowersStayMissingAndRatiosUsePowerNotAmplitude() {
        val old = ear.copy(filterPower = List(20) { if (it == 9) -1f else 1f })
        val changed = ear.copy(filterPower = List(20) {
            when (it) {
                1 -> .1f
                6 -> Float.NaN
                7 -> Float.POSITIVE_INFINITY
                8 -> 0f
                19 -> 10f
                else -> 1f
            }
        })
        val a = SealEntry.from(result.copy(left = old), medium, 1)!!
        val b = SealEntry.from(result.copy(left = changed), medium, 2)!!
        val plot = listOf(a,b).compareFits(true).single().changes
        assertEquals(19, plot.size)
        assertEquals(-10f, plot.first()!!, 0.001f)
        assertEquals(10f, plot.last()!!, 0.001f)
        assertEquals(List<Float?>(4) { null }, plot.subList(5, 9))
        assertEquals(0f, plot[1]!!, 0f)
        assertEquals(1, listOf(a, b).compareFits(false).single().count)
    }

    @Test fun keepsSidesAndSizesIndependentEvenAfterRetaggingAnIdenticalFilter() {
        val a = test(1, 0f, -2f)
        val b = test(2, 4f, 0f, medium.copy(left = TipSize.S))
        val data = listOf(a, b, test(3, 7f, 2f, TipSizes()), a.copy(left = a.left.copy(tip = TipSize.XS)))
        assertEquals(listOf(TipSize.S, TipSize.M), data.compareFits(true).map { it.size })
        val right = data.compareFits(false).single()
        assertEquals(1, right.good)
        assertEquals(-1f, right.median, 0f)
        assertNull(right.referenceTime)
        assertTrue(right.changes.isEmpty())
        val left = (data + test(4, -1f, 2f)).compareFits(true).last()
        assertEquals(a.timeMillis, left.referenceTime)
        assertEquals(2, left.count)
        assertEquals(1, left.good)
    }

    @Test fun dailyMedianRequiresThreeDaysAndARealDecrease() {
        val d1 = listOf(test(1, 4f, 2f), test(1, 3f, 2f, run = 1), test(1, -3f, 2f, run = 2))
        fun summary(log: List<SealEntry>) = log.compareFits(true, ZoneOffset.UTC).single()
        assertFalse(summary(d1).falling)
        val d2 = d1 + test(2, 2f, 2f)
        assertFalse(summary(d2 + d1.first().copy(timeMillis = 86_400_000L * 3)).falling)
        assertFalse(summary(d2 + test(3, 2f, 2f)).falling)
        val d3 = summary(d2 + test(3, 1f, 2f))
        assertTrue(d3.falling)
        assertEquals(listOf(3f, 2f, 1f), d3.dailyScores)
        assertFalse(summary(d2 + test(3, 1f, 2f) + test(4, 3f, 3f)).falling)
    }

    @Test fun repeatedMismatchRequiresFreshDataOnBothSidesAndTheSameSizes() {
        val a = test(1, -.001f, 0f)
        val b = test(2, -1f, .1f)
        assertNull(listOf(a).repeatedLooseSide())
        assertNull(listOf(a, b.copy(right = a.right)).repeatedLooseSide())
        assertNull(listOf(a, b.copy(left = b.left.copy(tip = TipSize.S))).repeatedLooseSide())
        assertEquals(LooseSide.LEFT, listOf(a, b).repeatedLooseSide())
        assertNull(listOf(a, b, b).repeatedLooseSide())
        val c = test(3, 1f, -1f)
        assertNull(listOf(a, b, c).repeatedLooseSide())
        assertEquals(LooseSide.RIGHT, listOf(c, test(4, 0f, -1f)).repeatedLooseSide())
        assertNull(listOf(a, b, test(5, -1f, -1f)).repeatedLooseSide())
        assertNull(listOf(test(1, -1f, 0f, TipSizes()), test(2, -1f, 0f, TipSizes())).repeatedLooseSide())
    }

    @Test fun comparesBothEarsWithOneSharedBaselineAndCancelsCommonChanges() {
        val sizes = TipSizes(TipSize.S, TipSize.L)
        val poor = test(1, -.001f, 0f, sizes)
        val firstGood = test(2, 0f, .4f, sizes)
        val otherSize = test(3, 0f, .2f)
        val common = test(4, 2f, 2.4f, sizes)
        val log = listOf(poor, firstGood, otherSize, common)
        assertNull(log.dropLast(1).balanceChange())
        val balanced = log.balanceChange()!!
        assertEquals(firstGood.timeMillis, balanced.referenceTime)
        assertEquals(List(19) { 0f }, balanced.changes)
        val last = test(5, 1f, 1f, sizes)
        val shifted = last.copy(left = last.left.copy(powers = List(20) {
            when (it) {
                7 -> 50f
                8 -> 0f
                else -> 5f
            }
        }))
        val changes = (log + shifted).balanceChange()!!.changes
        assertEquals(10f, changes[6]!!, .001f)
        assertNull(changes[7])
        assertNull((log + shifted.copy(right = common.right)).balanceChange())
    }
}
