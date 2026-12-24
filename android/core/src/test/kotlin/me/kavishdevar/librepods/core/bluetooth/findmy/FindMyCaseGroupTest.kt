/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.bluetooth.MacAddress
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata
import org.junit.Assert.*
import org.junit.Test

class FindMyCaseGroupTest {
    private val info = AppleMetadata(
        model = AirPodsModel.AIRPODS_PRO_3, version1 = "9B47",
        leftSerialNumber = "LEFT123", rightSerialNumber = "RIGHT456", serialNumber = "CASE789",
    )

    // Synthetic, locally administered addresses in display order. Never use a saved user capture.
    private fun group(order: List<Int> = listOf(0, 1, 2)) = ByteArray(115).apply {
        this[0] = 0x0c
        this[1] = 1
        this[2] = 3
        for ((slot, id) in order.withIndex()) {
            val start = 3 + slot * 28
            listOf("LEFT123", "RIGHT456", "CASE789")[id].encodeToByteArray().copyInto(this, start)
            byteArrayOf(2, 0x10, 0x20, 0x30, 0x40, (0xaa + id).toByte()).copyInto(this, start + 20)
            this[start + 26] = id.toByte()
            this[start + 27] = if (id == 2) 1 else 0
        }
    }

    @Test fun caseMatchesAllThreeSerialsAndUsesExplicitRoleAndDisplayOrder() {
        val expected = MacAddress("02:10:20:30:40:AC")
        val data = group(listOf(2, 0, 1))
        val address = FindMyCaseGroup.caseAddress(data, info)
        data.fill(0)
        assertEquals(expected, address)
        assertEquals(expected, FindMyCaseGroup.caseAddress(group(), info.copy(version1 = "", version3 = "9B47")))
        for (index in listOf(3, 31, 59)) {
            // Neither a shared prefix nor a match up to the first zero is sufficient.
            for (offset in 0 until 20) {
                assertNull(FindMyCaseGroup.caseAddress(group().apply { this[index + offset] = 90 }, info))
            }
        }
    }

    @Test fun caseFingerprintSurvivesRenamingButIsBoundToAllThreeComponents() {
        val match = requireNotNull(CaseSignalMatch.fromGroup(group(), info))
        assertTrue(match.matches("02:10:20:30:40:ac"))
        assertFalse(match.matches("02:10:20:30:40:AB"))
        assertTrue(match.belongsTo(info.copy(name = "Renamed pair")))
        for (replacement in listOf(info.copy(leftSerialNumber = "LEFT1"), info.copy(rightSerialNumber = "OTHER"),
            info.copy(serialNumber = "CASE2"), info.copy(version1 = "9B48"))) {
            assertFalse(match.belongsTo(replacement))
            assertNull(CaseSignalMatch.fromGroup(group(), replacement))
        }
    }

    @Test fun rejectsWrongFirmwareOrUnusableLiveInformation() {
        for (invalid in listOf(
            info.copy(model = AirPodsModel.AIRPODS_PRO_1), info.copy(version1 = "9A348"),
            info.copy(version1 = ""), info.copy(leftSerialNumber = ""), info.copy(rightSerialNumber = ""),
            info.copy(serialNumber = ""), info.copy(serialNumber = "0"), info.copy(serialNumber = " "),
            info.copy(serialNumber = "CÁSE"), info.copy(serialNumber = "A".repeat(21)),
            info.copy(serialNumber = info.leftSerialNumber), info.copy(leftSerialNumber = info.rightSerialNumber),
        )) {
            assertFalse(FindMyCaseGroup.supports(invalid))
            assertNull(FindMyCaseGroup.caseAddress(group(), invalid))
        }
        assertNull(FindMyCaseGroup.caseAddress(group(), info.copy(
            leftSerialNumber = info.rightSerialNumber, rightSerialNumber = info.leftSerialNumber,
        )))
    }

    @Test fun rejectsFramingRoleTransportCountOrHiddenFourthMember() {
        for (length in 0..116) {
            if (length != 115) assertNull(FindMyCaseGroup.caseAddress(group().copyOf(length), info))
        }
        for ((index, value) in listOf(
            0 to 11, 1 to 0, 2 to 2, 2 to 4, 29 to 2, 57 to 0, 85 to 255,
            30 to 1, 58 to 1, 86 to 0, 87 to 1, 114 to 1,
        )) {
            assertNull(FindMyCaseGroup.caseAddress(group().apply { this[index] = value.toByte() }, info))
        }
    }

    @Test fun rejectsEmptyRedactedMulticastAndSharedAddresses() {
        for (address in listOf(23, 51, 79)) {
            for (first in listOf(0, 2, 3, 255)) {
                val data = group()
                if (first == 0 || first == 2) data.fill(0, address, address + 6)
                data[address] = first.toByte()
                assertNull(FindMyCaseGroup.caseAddress(data, info))
            }
            val duplicate = group()
            val other = if (address == 79) 23 else address + 28
            duplicate.copyInto(duplicate, address, other, other + 6)
            assertNull(FindMyCaseGroup.caseAddress(duplicate, info))
        }
    }
}
