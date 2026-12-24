/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import org.junit.Assert.*
import org.junit.Test
import kotlin.math.pow

class SealMeshTest {
    private fun ear(n: Int, upper: Float = 0f, score: Float = 12f, size: TipSize = TipSize.M) =
        SealReading(size, score, List(20) { bin ->
            when (bin) {
                1 -> n.toFloat()
                in 2..4 -> 10f.pow(score / 10f)
                in 12..19 -> 10f.pow(upper / 10f)
                else -> 1f
            }
        })

    private fun run(n: Int, left: Float = 0f, right: Float = 0f) =
        SealEntry(n.toLong(), ear(n, left), ear(n, right))

    private val reference = listOf(run(1), run(2, .5f, -.3f))

    @Test fun detectsASustainedBandOnEitherSideAndReportsReturnOnce() {
        val history = reference + listOf(run(3, 10f), run(4, 8f), run(5), run(6),
            run(7, 0f, 9f), run(8), run(9))
        val expected = mapOf(2 to MeshEvent.CHECK_LEFT, 3 to MeshEvent.CHECK_LEFT,
            4 to MeshEvent.RETURNED_LEFT, 6 to MeshEvent.CHECK_RIGHT, 7 to MeshEvent.RETURNED_RIGHT)
        assertEquals(expected, history.meshEvents())
        history.indices.forEach { index ->
            assertEquals(expected.filterKeys { it <= index }, history.take(index + 1).meshEvents())
        }
    }

    @Test fun declinesLooseTipsBroadGainAndShiftsSharedByBothEars() {
        val trial = run(3, 9f)
        for (invalid in listOf(
            trial.copy(left = ear(3, 9f, -1f)),
            trial.copy(right = ear(3, 0f, -.001f)),
            trial.copy(left = ear(3, 9f, 21f)),
            trial.copy(left = ear(3, 9f, 2f)),
            run(3, 9f, 9f), run(3, -9f), run(3, 9f, 4f), run(3, 6.25f), run(3, 0f, -10f),
        )) assertTrue((reference + invalid).meshEvents().isEmpty())
    }

    @Test fun twoConsistentEarlierFitsWithTheSameLabelsAreRequired() {
        val trial = run(3, 10f)
        assertTrue((reference.take(1) + trial).meshEvents().isEmpty())
        assertTrue(listOf(run(1, 10f), run(2), trial).meshEvents().isEmpty())
        for (size in listOf(TipSize.UNKNOWN, TipSize.XS)) {
            assertTrue((reference + trial.copy(left = ear(3, 10f, size = size))).meshEvents().isEmpty())
            assertTrue((reference + trial.copy(right = ear(3, size = size))).meshEvents().isEmpty())
        }
        assertEquals(mapOf(3 to MeshEvent.CHECK_LEFT),
            listOf(run(1, 10f), run(2), run(3), run(4, 10f)).meshEvents())
    }

    @Test fun ignoresStaleDataOnEitherSideAndDoesNotRecycleAPreviousReturn() {
        val trial = run(3, 10f)
        assertTrue((reference + trial.copy(right = reference.last().right)).meshEvents().isEmpty())
        val repeated = trial.copy(timeMillis = 4, right = ear(4))
        val old = reference.first().copy(timeMillis = 5)
        assertEquals(mapOf(2 to MeshEvent.CHECK_LEFT), (reference + listOf(trial, repeated, old)).meshEvents())
    }

    @Test fun rejectsIncompleteSpectraAndNarrowSpikes() {
        val trial = run(3, 10f)
        val missing = trial.left.copy(powers = trial.left.powers.toMutableList().apply { set(16, 0f) })
        assertTrue((reference + trial.copy(left = missing)).meshEvents().isEmpty())
        for (count in 0..8) {
            val partial = trial.left.copy(powers = trial.left.powers.mapIndexed { i, p -> if (i < 12 + count) p else 1f })
            val log = reference + trial.copy(left = partial)
            assertEquals("rising bins: $count", count >= 6, log.meshEvents().isNotEmpty())
        }
    }

    @Test fun anotherSizeCannotClearAnEarlierResponseChange() {
        val other = run(4).copy(right = ear(4, size = TipSize.XS))
        val log = reference + run(3, 10f) + other + run(5)
        assertEquals(mapOf(2 to MeshEvent.CHECK_LEFT, 4 to MeshEvent.RETURNED_LEFT), log.meshEvents())
    }

    @Test fun aLargeSealChangeOnTheOtherSideSuppressesAnAlertButNotABandReturn() {
        val moved = run(3, 10f).copy(right = ear(3, score = 7f))
        assertTrue((reference + moved).meshEvents().isEmpty())
        val returned = run(4).copy(right = ear(4, score = 7f))
        assertEquals(mapOf(2 to MeshEvent.CHECK_LEFT, 3 to MeshEvent.RETURNED_LEFT),
            (reference + run(3, 10f) + returned).meshEvents())
    }
}
