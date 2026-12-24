/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import org.junit.Assert.*
import org.junit.Test

class FindMyVersionTest {
    // Reconstructed from the response number and four bytes emitted by the 9B47 case getter.
    private val response = byteArrayOf(0x0d, 8, 0, 0, 2, 0)

    @Test fun caseVersionUsesBothBytesOfMajorAndKeepsMinorAndRevisionSeparate() {
        assertEquals(FindMyVersion(2, 0, 0), FindMyVersion.decode(response))
        assertEquals(FindMyVersion(0xabcd, 254, 255),
            FindMyVersion.decode(byteArrayOf(0x0d, 8, -1, -2, 0xcd.toByte(), 0xab.toByte())))
        for (index in 2..5) for (value in 0..255) {
            val bytes = response.copyOf().apply { this[index] = value.toByte() }
            val expected = when (index) {
                2 -> FindMyVersion(2, 0, value)
                3 -> FindMyVersion(2, value, 0)
                4 -> FindMyVersion(value, 0, 0)
                else -> FindMyVersion(2 + value * 256, 0, 0)
            }
            assertEquals(expected, FindMyVersion.decode(bytes))
        }
    }

    @Test fun requiresTheCompleteVersionResponse() {
        for (size in 0..7) if (size != 6) assertNull(FindMyVersion.decode(response.copyOf(size)))
        assertNull(FindMyVersion.decode(response.copyOf().apply { this[0] = 8; this[1] = 13 }))
        assertNull(FindMyVersion.decode(response.copyOf().apply { this[1] = 0 }))
        assertNull(FindMyVersion.decode(response.copyOf().apply { this[0] = 12 }))
    }
}
