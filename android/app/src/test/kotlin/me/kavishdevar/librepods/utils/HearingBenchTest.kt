/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import kotlin.math.abs
import kotlin.math.log10
import java.util.zip.CRC32
import org.junit.Assert.*
import org.junit.Test

class HearingBenchTest {
    @Test fun sweepAlternatesEarsWithTheSameThreePulsesAndNoGainChange() {
        val bands = listOf(250, 500, 1000, 2000, 3000, 4000, 6000, 8000)
        assertEquals(7..22, HearingBench.sweepTrials)
        // 24A446 mono renderer at -66 dBFS, 48 kHz. First 86,400 frames rounded to
        // little-endian Q31, excluding 16,081 trailing zero frames. No route gain.
        val reference = listOf(0x88474762L, 0x8d27a73aL, 0xe0d622d5L, 0x77d8871dL,
            0x7e5e57e4L, 0xbf642722L, 0xc11ef86bL, 0x94f50bceL)
        for ((band, hz) in bands.withIndex()) {
            val checksum = CRC32()
            val left = HearingBench.sweepPulses(7 + 2 * band)
            val right = HearingBench.sweepPulses(8 + 2 * band)
            assertEquals(86_400 * 2, left.size)
            assertEquals(left.size, right.size)
            for (i in 0 until 86_400) {
                val value = left[2*i]
                assertTrue(value.isFinite() && abs(value) < .00051f)
                val bits = Math.rint(value * 2147483648.0).toInt()
                repeat(4) { checksum.update(bits ushr (8 * it)) }
                assertEquals(left[2*i], right[2*i+1], 0f)
                assertEquals(0f, left[2*i+1], 0f)
                assertEquals(0f, right[2*i], 0f)
            }
            assertEquals("$hz Hz", reference[band], checksum.value)
        }
        for (invalid in listOf(0, 6, 23, Int.MAX_VALUE))
            assertThrows(IllegalArgumentException::class.java) { HearingBench.sweepPulses(invalid) }
    }

    @Test fun onlyThreeFixedQuietBurstsReachTheSelectedEar() {
        listOf(-66.0, -104.668527, -109.75).forEachIndexed { index, peak ->
            val pcm = HearingBench.pulses(index)
            val ear = if (index == 2) 1 else 0
            val onset = 4800 + if (ear == 1) 0 else 239
            val maxima = DoubleArray(3)
            assertEquals(86400 * 2, pcm.size)
            for (i in 0 until pcm.size / 2) {
                val relative = i - onset
                val burst = relative / 19200
                val sample = abs(pcm[2*i+ear].toDouble())
                assertEquals(0f, pcm[2*i+1-ear], 0f)
                if (relative < 0 || burst >= 3 || relative % 19200 >= 11280) {
                    assertEquals(0.0, sample, 0.0)
                } else maxima[burst] = maxOf(maxima[burst], sample)
            }
            maxima.forEach { assertEquals(peak, 20 * log10(it), 0.0001) }
        }
        assertThrows(IllegalArgumentException::class.java) { HearingBench.pulses(3) }
    }
}
