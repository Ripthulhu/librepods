/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.hearing

import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.Point
import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.Trial
import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.coordinate
import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.select
import me.kavishdevar.librepods.core.hearing.IPhoneResultReference.Ear
import me.kavishdevar.librepods.core.hearing.IPhoneResultReference.End
import me.kavishdevar.librepods.core.hearing.IPhoneResultReference.Route
import me.kavishdevar.librepods.core.hearing.IPhoneResultReference.frequencies
import me.kavishdevar.librepods.core.hearing.IPhoneResultReference.project
import me.kavishdevar.librepods.core.hearing.IPhoneResultReference.route
import org.junit.Assert.*
import org.junit.Test
import java.util.zip.CRC32
import kotlin.math.nextUp

class IPhoneResultReferenceTest {
    private val grid = frequencies.map { coordinate(it.toDouble()) }
    private val levels = frequencies.associateWith { 30.0 }
    private val clear = project(grid, emptyList())
    private val ordinary = Ear(levels, clear, End.COMPLETED)

    @Test fun projectedRowsMatchTheIndependentLabForAll1024Masks() {
        // airpods-protocol-lab/lab/hearing_results.py project_mask. One byte per frequency in order.
        val coordinates = (2..20 step 2).map { it.toDouble() }
        val receipt = CRC32()
        repeat(1 shl coordinates.size) { mask ->
            val selected = coordinates.filterIndexed { i, _ -> mask and (1 shl i) != 0 }
            val flags = project(coordinates, selected)
            frequencies.forEach { receipt.update(if (flags.getValue(it)) 1 else 0) }
        }
        assertEquals(0x832d0ffeL, receipt.value)
    }

    @Test fun anInteriorLevelCanBeBoundedWhileTheSameNumberInTheOtherEarIsUnbounded() {
        val rows = grid.map { Point(it, 30.0) }
        val input = listOf(Trial(rows[2], heard = true, interference = true))
        val flags = project(grid, select(rows, input).map { it.u })
        val flagged = Ear(levels, flags, End.COMPLETED)
        assertEquals(30.0, flagged.lower?.get(1000))
        assertTrue(ordinary.lower!!.isEmpty())
        assertEquals(Route.AMBIGUOUS, route(ordinary, flagged))
        assertEquals(Route.ORDINARY, route(ordinary, ordinary))
        assertEquals(clear, project(grid, listOf(grid[2].nextUp())))
    }

    @Test fun unresolvedFlagsAndBoundsStayDistinctFromExactThresholds() {
        assertEquals(Route.UNRESOLVED, route(ordinary, Ear(levels, null, End.COMPLETED)))
        val values = levels + mapOf(250 to -10.0, 500 to -5.0, 1000 to 20.0, 8000 to 85.0)
        val flags = clear + (1000 to true)
        val ear = Ear(values, flags, End.LIMIT)
        assertEquals(mapOf(250 to -10.0, 1000 to 20.0), ear.lower)
        assertEquals(mapOf(8000 to 85.0), ear.upper)
        assertEquals(Route.ORDINARY, route(ear, ordinary))
        val over = Ear(values + (1000 to 20.0.nextUp()), flags, End.INVALID_INPUTS)
        assertEquals(Route.AMBIGUOUS, route(over, ordinary))
    }

    @Test fun combinedReasonsPrioritizeInvalidInputThenMissingAnswers() {
        for (left in End.entries) for (right in End.entries) {
            val expected = when {
                left == End.INVALID_INPUTS || right == End.INVALID_INPUTS -> Route.INVALID_INPUTS
                left == End.NO_INPUTS || right == End.NO_INPUTS -> Route.NO_INPUTS
                else -> Route.ORDINARY
            }
            assertEquals(expected, route(Ear(levels, clear, left), Ear(levels, clear, right)))
        }
    }

    @Test fun malformedGridsAndMissingResultsCannotBecomeCleanObservations() {
        for (bad in listOf(grid.reversed(), listOf(4.0), listOf(5.0, Double.NaN), listOf(2.0, 2.0)))
            assertThrows(IllegalArgumentException::class.java) { project(bad, emptyList()) }
        assertThrows(IllegalArgumentException::class.java) { Ear(levels - 500, clear, End.COMPLETED) }
        assertThrows(IllegalArgumentException::class.java) { Ear(levels, clear - 500, End.COMPLETED) }
    }
}
