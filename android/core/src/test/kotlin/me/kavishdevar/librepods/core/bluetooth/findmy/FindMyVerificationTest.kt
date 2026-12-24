/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyVerification.NetworkId
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyVerification.Part
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyVerification.SerialCheck
import me.kavishdevar.librepods.core.devices.DeviceComponent
import org.junit.Assert.*
import org.junit.Test

class FindMyVerificationTest {
    private fun command() = byteArrayOf(0x0a, 4, 1, 0) + ByteArray(84)

    private fun group() = ByteArray(115).apply {
        this[0] = 0x0c
        this[1] = 1
        this[2] = 3
        // Case first, then left and right. All addresses are deliberately identical.
        for ((row, id) in listOf(2, 0, 1).withIndex()) {
            val start = 3 + 28 * row
            this[start + 19] = (id + 1).toByte()
            this[start + 26] = id.toByte()
            this[start + 27] = if (id == 2) 1 else 0
        }
    }

    private fun populated() = command().apply {
        this[3] = 3
        for (slot in 0..2) {
            this[23 + 21 * slot] = (slot + 1).toByte()
            this[24 + 21 * slot] = 1
        }
    }

    @Test fun comparesByExplicitGroupIdIgnoringAddressOrderAndUnusedFourthRow() {
        val group = group().apply { fill(91, 87) }
        val verification = populated()
        val allSame = requireNotNull(FindMyVerification.compareGroup("A3064", "9B47", group, verification))
        verification[4] = 9 // Different first byte of the left serial, even though its status is paired.
        verification[65] = 0 // Empty case serial, despite a nonzero status.
        val changed = FindMyVerification.compareGroup("A3064", "9B47", group, verification)
        verification.fill(0)
        group.fill(0)
        assertEquals(3, allSame.size)
        assertTrue(allSame.values.all { it == SerialCheck.SAME })
        assertEquals(mapOf(
            DeviceComponent.LEFT to SerialCheck.DIFFERENT,
            DeviceComponent.RIGHT to SerialCheck.SAME,
            DeviceComponent.CASE to SerialCheck.MISSING_FROM_REPORT,
        ), changed)
    }

    @Test fun rejectsIncompleteOrAmbiguousGroupsAndUnexpectedTransport() {
        val report = populated()
        fun compare(bytes: ByteArray) = FindMyVerification.compareGroup("A3064", "9B47", bytes, report)
        for (size in 0..116) if (size != 115) assertNull(compare(group().copyOf(size)))
        for ((index, byte) in listOf(
            0 to 10, 1 to 0, 2 to 2, 2 to 4, 22 to 0, 22 to 1, // wrong header, empty or duplicate serial
            29 to 3, 29 to 255, 57 to 1, 85 to 0, // invalid or duplicate IDs
            30 to 0, 58 to 1, 86 to 2, // wrong transport
        )) assertNull(compare(group().apply { this[index] = byte.toByte() }))
        assertNull(FindMyVerification.compareGroup("A3454", "9B47", group(), report))
        assertNull(FindMyVerification.compareGroup("A3064", "9A348", group(), report))
        report[2] = 2
        assertNull(compare(group()))
    }

    @Test fun pro3KeepsLeftRightAndCasePositionsEvenWhenSerialsAreMissing() {
        val roles = listOf(DeviceComponent.LEFT, DeviceComponent.RIGHT, DeviceComponent.CASE)
        val states = listOf(Part.PAIRED, Part.NOT_PAIRED, Part.UNKNOWN)
        val codes = byteArrayOf(1, 2, 0)
        for (network in 0..1) for (mask in 0..7) {
            val bytes = command()
            bytes[2] = network.toByte()
            bytes[3] = 3
            val expected = mutableMapOf<DeviceComponent, Part>()
            for (slot in roles.indices) {
                bytes[24 + 21 * slot] = codes[slot]
                if (mask and (1 shl slot) == 0) continue
                bytes[4 + 21 * slot] = (slot + 1).toByte()
                expected[roles[slot]] = states[slot]
            }
            val report = requireNotNull(FindMyVerification.decode(bytes))
            assertEquals(expected, report.componentsFor("A3064", "9B47"))
            assertEquals(mask == 7, report.countMatches)
        }
    }

    @Test fun leavesUnverifiedLayoutsAndMismatchedNetworkReportsUnlabelled() {
        val bytes = command().apply {
            this[3] = 3
            this[4] = 7
            this[24] = 1
        }
        val report = requireNotNull(FindMyVerification.decode(bytes))
        assertNull(report.componentsFor("A2084", "6F21"))
        assertNull(report.componentsFor("A3122", "9B47"))
        assertNull(report.componentsFor("A3064", "9A348"))
        assertNull(report.copy(reportedCount = 1).componentsFor("A3064", "9B47"))
        for (network in listOf(NetworkId.NOT_MATCHED, NetworkId.UNKNOWN)) {
            assertNull(report.copy(networkId = network).componentsFor("A3064", "9B47"))
        }
        val mismatch = requireNotNull(FindMyVerification.decode(command().apply { this[2] = 2 }))
        assertNull(mismatch.componentsFor("A3064", "9B47"))
        bytes[67] = 1
        val unexpected = requireNotNull(FindMyVerification.decode(bytes))
        assertEquals(Part.UNKNOWN, unexpected.parts[3])
        assertNull(unexpected.componentsFor("A3064", "9B47"))
    }

    @Test fun readsEverySlotRegardlessOfReportedCountAndDiscardsIdentifiers() {
        val bytes = command().apply {
            this[3] = 2
            this[24] = 1 // empty serial with valid nonzero status is still absent
            this[25] = 42
            this[45] = 1
            this[86] = 77 // last byte of the last serial
            this[87] = 2
        }
        val result = requireNotNull(FindMyVerification.decode(bytes))
        assertEquals(NetworkId.MATCHED, result.networkId)
        assertEquals(mapOf(1 to Part.PAIRED, 3 to Part.NOT_PAIRED), result.parts)
        assertTrue(result.countMatches)
        bytes[25] = 93
        bytes[86] = 11
        assertEquals(result, FindMyVerification.decode(bytes))
        bytes[3] = 1
        val partial = requireNotNull(FindMyVerification.decode(bytes))
        assertEquals(result.parts, partial.parts)
        assertFalse(partial.countMatches)
        bytes.fill(0)
        assertEquals(Part.NOT_PAIRED, result.parts[3])
    }

    @Test fun networkAndPartStatesAreIndependentIncludingEmptyLists() {
        val networks = listOf(NetworkId.NOT_PAIRED, NetworkId.MATCHED, NetworkId.NOT_MATCHED, NetworkId.UNKNOWN)
        val slots = listOf(null, Part.UNKNOWN, Part.PAIRED, Part.NOT_PAIRED)
        for ((code, network) in networks.withIndex()) for (pattern in 0..255) {
            val bytes = command()
            bytes[2] = code.toByte()
            val expected = mutableMapOf<Int, Part>()
            for (slot in 0..3) {
                val value = (pattern shr (slot * 2)) and 3
                val part = slots[value] ?: continue
                bytes[4 + 21 * slot] = 1
                bytes[24 + 21 * slot] = (value - 1).toByte()
                expected[slot] = part
            }
            bytes[3] = expected.size.toByte()
            assertEquals(FindMyVerification(network, expected.size, expected), FindMyVerification.decode(bytes))
        }
    }

    @Test fun rejectsUnknownStatusesEvenInEmptySlotsAndRejectsOtherFraming() {
        for (size in 0..89) if (size != 88) assertNull(FindMyVerification.decode(command().copyOf(size)))
        for ((index, firstInvalid) in listOf(2 to 4, 3 to 5, 24 to 3, 45 to 3, 66 to 3, 87 to 3)) {
            for (value in firstInvalid..255) {
                assertNull(FindMyVerification.decode(command().apply { this[index] = value.toByte() }))
            }
        }
        assertNull(FindMyVerification.decode(command().apply { this[0] = 4; this[1] = 10 }))
        assertNull(FindMyVerification.decode(command().apply { this[0] = 9 }))
        assertNull(FindMyVerification.decode(command().apply { this[1] = 3 }))
    }
}
