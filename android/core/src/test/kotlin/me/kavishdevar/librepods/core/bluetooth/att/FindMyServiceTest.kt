/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.att

import org.junit.Assert.*
import org.junit.Test

class FindMyServiceTest {
    private val service = byteArrayOf(7, 0x40, 1, 0x50, 1)
    private val end = byteArrayOf(1, 8, 0x50, 1, 10)
    private fun entry(slot: Int, id: Int = slot, properties: Int = 0x28): ByteArray {
        val declaration = 0x41 + (slot - 1) * 3
        // Explicit wire order, independent of production UUID construction.
        return byteArrayOf(declaration.toByte(), 1, properties.toByte(), (declaration+1).toByte(), 1,
            0x7a, 0x42, 4, 3, 0x73, 0x2f, -44, -66, -17, 0x49, 0x3b, -108, id.toByte(), 0, -122, 0x4f)
    }
    private fun probe(vararg responses: ByteArray): FindMyService {
        val replies = ArrayDeque(responses.toList())
        val outcome = discoverFindMyService { request, opcode ->
            when (opcode) {
                7 -> assertArrayEquals(byteArrayOf(6, 1, 0, -1, -1, 0, 0x28, 0x44, -3), request)
                9 -> {
                    assertEquals(7, request.size)
                    assertTrue(request.u16(1) in 0x140..0x150)
                    assertEquals(0x150, request.u16(3))
                    assertEquals(0x2803, request.u16(5))
                    assertEquals(8, request.first().toInt())
                }
                else -> error("Only discovery is allowed")
            }
            replies.removeFirst()
        }
        assertTrue(replies.isEmpty())
        return outcome
    }
    private val header = byteArrayOf(9, 21)

    @Test fun macDirectoryMatchesAcrossThreeSyntheticPages() {
        // Only the handles, properties and UUIDs come from the macOS Bluetooth directory.
        // The page boundaries are synthetic. No cached values are included.
        val starts = mutableListOf<Int>()
        val entries = (1..5).map { slot -> entry(slot).also {
            val handle = 0x2d + (slot - 1) * 3
            it[0] = handle.toByte(); it[1] = 0
            it[3] = (handle + 1).toByte(); it[4] = 0
        } }
        val pages = ArrayDeque(entries.chunked(2).map { group -> group.fold(header) { data, item -> data + item } })
        val result = discoverFindMyService { request, opcode ->
            if (opcode == 7) byteArrayOf(7, 0x2c, 0, 0x3b, 0)
            else {
                assertEquals(9, opcode)
                assertEquals(0x3b, request.u16(3))
                starts += request.u16(1)
                pages.removeFirstOrNull() ?: byteArrayOf(1, 8, 0x3a, 0, 10)
            }
        }
        assertEquals(listOf(0x2c, 0x31, 0x37, 0x3a), starts)
        assertEquals(FindMyService.EXPECTED, result)
    }

    @Test fun recognizesCompleteDirectoryAcrossPagesWithoutReadingAnyValue() {
        assertEquals(FindMyService.EXPECTED, probe(service,
            header + entry(1) + entry(2), header + entry(3) + entry(4), header + entry(5), end))
    }

    @Test fun pairingEntryIsIndependentOfTheOtherFourDeclarations() {
        val first = header + entry(1) + entry(2) + entry(3) + entry(4)
        for (tail in listOf(byteArrayOf(), entry(5, 4), entry(5, 6), entry(5, properties = 0x20))) {
            assertEquals(FindMyService.PAIRING_VISIBLE, probe(service, first + tail, end))
        }
        assertEquals(FindMyService.PAIRING_VISIBLE, probe(service, header + entry(1), end))
        for (group in listOf(entry(2), entry(1) + entry(2, 1), entry(1, properties = 0x20))) {
            assertEquals(FindMyService.DIFFERENT, probe(service, header + group, end))
        }
    }

    @Test fun rejectsADeclarationThatReusesThePrimaryServiceHandle() {
        val alias = entry(1).apply { this[0] = 0x40 }
        assertThrows(ATTFailure::class.java) { probe(service, header + alias, end) }
    }

    @Test fun onlyAnExplicitNoAttributeReplyMeansHidden() {
        assertEquals(FindMyService.SERVICE_ONLY, probe(service, end))
        assertEquals(FindMyService.DIFFERENT, probe(service, header + entry(1, id = 6), end))
        assertEquals(FindMyService.NOT_VISIBLE, probe(byteArrayOf(1, 6, 1, 0, 10)))
        for (failure in listOf(byteArrayOf(1, 6, 1, 0, 5), byteArrayOf(1, 8, 1, 0, 10),
            byteArrayOf(1, 6, 0, 0, 10), service + service.copyOfRange(1, 5))) {
            assertThrows(ATTFailure::class.java) { probe(failure) }
        }
        assertThrows(ATTFailure::class.java) { probe(service, header + entry(1), header + entry(1)) }
        assertThrows(ATTFailure::class.java) { probe(service, header + entry(1).dropLast(1).toByteArray()) }
    }
}
