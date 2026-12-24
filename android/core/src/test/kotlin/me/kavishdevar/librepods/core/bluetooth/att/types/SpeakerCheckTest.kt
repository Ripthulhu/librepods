/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.att.types

import java.nio.ByteBuffer
import java.nio.ByteOrder
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SpeakerCheckTest {
    private val speaker = 1 shl 9
    private val before = HearingSelfCheckBaseline(100uL, 101uL)

    private fun saved(
        leftTime: Long = 110, rightTime: Long = 111,
        leftWord: Int = 0, rightWord: Int = 0,
        leftScore: Int = 23, rightScore: Int = 87,
        product: Int = 0x2027,
    ): SavedHearingDiagnostics {
        val bytes = ByteBuffer.allocate(71).order(ByteOrder.LITTLE_ENDIAN)
            .put(8).putLong(leftTime).putLong(rightTime).putInt(leftWord).putInt(rightWord)
            .put(leftScore.toByte()).put(rightScore.toByte()).put(91).put(92).array()
        return requireNotNull(parseSavedHearingDiagnostics(bytes, product))
    }

    @Test fun physicalScoresAndSpeakerBitsRemainIndependent() {
        val after = saved(leftWord = speaker or 1, rightWord = (1 shl 8) or 1)
        val expected = SpeakerPair(SpeakerReading(23, true), SpeakerReading(87, false))
        assertEquals(expected, freshSpeakerCheck(before, after))
        assertEquals(expected, freshSpeakerCheck(saved(100, 101), after))

        val tied = saved(leftScore = 50, rightScore = 50, rightWord = speaker or 1)
        assertEquals(SpeakerPair(SpeakerReading(50, false), SpeakerReading(50, true)),
            freshSpeakerCheck(before, tied))
    }

    @Test fun changedBytesAndFaultsCannotRefreshAnUnchangedTimestamp() {
        assertNull(freshSpeakerCheck(before, saved(100, 101, speaker or 1, 0, 100, 0)))
        val leftOnly = saved(rightTime = 101)
        val rightOnly = saved(leftTime = 100)
        assertNull(freshSpeakerCheck(before, leftOnly))
        assertNull(freshSpeakerCheck(before, rightOnly))
        assertEquals(SpeakerReading(23, false),
            freshSpeakerEar(before.left, leftOnly.left, leftOnly.rawAnc[0]))
        assertEquals(SpeakerReading(87, false),
            freshSpeakerEar(before.right, rightOnly.right, rightOnly.rawAnc[1]))
        assertNull(freshSpeakerEar(before.right, leftOnly.right, leftOnly.rawAnc[1]))
    }

    @Test fun clocksCanGoBackOrMatchAcrossEarsButCannotBeZero() {
        val expected = SpeakerPair(SpeakerReading(23, false), SpeakerReading(87, false))
        assertEquals(expected, freshSpeakerCheck(before, saved(90, 90)))
        assertEquals(expected, freshSpeakerCheck(saved(0, 0), saved()))
        assertNull(freshSpeakerCheck(before, saved(leftTime = 0)))
        assertNull(freshSpeakerCheck(before, saved(rightTime = 0)))
    }

    @Test fun rejectReusedFlagsAbortsAndInvalidGeneralStatusOnEitherSide() {
        // Status 1 can carry the previous speaker flag despite being marked completed.
        for (invalid in (1..7).map { it shl 3 } + (2..7)) {
            val word = speaker or invalid
            assertNull(freshSpeakerCheck(before, saved(leftWord = word)))
            assertNull(freshSpeakerCheck(before, saved(rightWord = word)))
        }
    }

    @Test fun unsupportedOrMissingSpeakerFlagsCannotPassAsClear() {
        assertNull(freshSpeakerCheck(before, saved(product = 0x201b)))
        val after = saved()
        val incomplete = after.left.copy(componentFlags = mapOf("frequency" to false))
        assertNull(freshSpeakerCheck(before, after.copy(left = incomplete)))
        assertNull(freshSpeakerEar(before.left, incomplete, 0))
    }

    @Test fun keepConfirmedFlagsEvenWhenTheSeparateScoreIsUnavailable() {
        val valid = saved(leftScore = 0, rightScore = 100)
        assertEquals(SpeakerPair(SpeakerReading(0, false), SpeakerReading(100, false)),
            freshSpeakerCheck(before, valid))
        val invalid = saved(leftWord = speaker or 1, leftScore = 255, rightScore = 101)
        assertEquals(SpeakerPair(SpeakerReading(null, true), SpeakerReading(null, false)),
            freshSpeakerCheck(before, invalid))
        assertEquals(SpeakerReading(null, true), freshSpeakerEar(before.left, invalid.left, null))
        assertEquals(SpeakerReading(null, true), freshSpeakerEar(before.left, invalid.left, -1))
    }
}
