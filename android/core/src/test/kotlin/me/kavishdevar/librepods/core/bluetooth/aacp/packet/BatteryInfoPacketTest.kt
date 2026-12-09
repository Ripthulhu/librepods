/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.aacp.packet

import me.kavishdevar.librepods.core.devices.Battery
import me.kavishdevar.librepods.core.devices.BatteryComponent
import me.kavishdevar.librepods.core.devices.BatteryStatus
import me.kavishdevar.librepods.core.devices.mergeBatteryReports
import org.junit.Assert.*
import org.junit.Test

class BatteryInfoPacketTest {
    private fun row(component: Int, level: Int, status: Int) =
        byteArrayOf(component.toByte(), 1, level.toByte(), status.toByte(), 1)

    private fun packet(vararg rows: ByteArray) =
        byteArrayOf(4, 0, 4, 0, 4, 0, rows.size.toByte()) +
            rows.fold(byteArrayOf()) { bytes, next -> bytes + next }

    @Test fun deocAndObcAreDistinctLiveStatesAndKeepTheirWireCodes() {
        val parsed = BatteryInfoPacket.parse(packet(row(4, 84, 5), row(2, 79, 6), row(8, 52, 1)))
            .batteries.associateBy { it.component }
        val left = requireNotNull(parsed[BatteryComponent.LEFT])
        val right = requireNotNull(parsed[BatteryComponent.RIGHT])
        val case = requireNotNull(parsed[BatteryComponent.CASE])
        assertEquals(BatteryStatus.OPTIMIZED_CHARGING, left.status)
        assertEquals(BatteryStatus.OPTIMIZED_BATTERY_CHARGING, right.status)
        assertEquals(BatteryStatus.CHARGING, case.status)
        assertEquals(5, left.rawAacpStatus)
        assertEquals(6, right.rawAacpStatus)
        assertEquals(1, case.rawAacpStatus)
        assertEquals(84, left.level)
        assertEquals(79, right.level)
        for (battery in parsed.values) {
            assertTrue(battery.present)
            assertNotNull(battery.observedAt)
            assertTrue(battery.isLive(requireNotNull(battery.observedAt)))
            assertTrue(battery.status.isChargingOrManaged)
        }
        assertEquals(BatteryStatus.OPTIMIZED_CHARGING, BatteryStatus.fromAirPodsByte(5))
        assertEquals(BatteryStatus.OPTIMIZED_BATTERY_CHARGING, BatteryStatus.fromAirPodsByte(6))
    }

    @Test fun obcReplacesThePreviousObservationWithoutBecomingUnavailable() {
        val old = Battery(BatteryComponent.CASE, 61, BatteryStatus.CHARGING, 1_000, rawAacpStatus = 1)
        val omitted = Battery(BatteryComponent.LEFT, 75, BatteryStatus.NOT_CHARGING, 900)
        val obc = BatteryInfoPacket.parse(packet(row(8, 82, 6))).batteries.single().copy(observedAt = 2_000)
        val merged = mergeBatteryReports(setOf(old, omitted), setOf(obc)).associateBy { it.component }
        assertEquals(obc, merged[BatteryComponent.CASE])
        assertEquals(omitted, merged[BatteryComponent.LEFT])
        assertTrue(obc.present)
        assertTrue(obc.isLive(2_001))
        assertFalse(obc.isLive(92_000))
        assertEquals(6, obc.rawAacpStatus)
    }

    @Test fun unknownAndCrashStatusZeroKeepTheirExistingFallbackAndUnsignedRawCode() {
        val old = Battery(BatteryComponent.CASE, 61, BatteryStatus.CHARGING, 1_000, rawAacpStatus = 1)
        for (code in listOf(0, 3, 7, 128, 255)) {
            val unknown = BatteryInfoPacket.parse(packet(row(8, 100, code))).batteries.single()
            assertEquals(BatteryStatus.UNKNOWN, unknown.status)
            assertEquals(code, unknown.rawAacpStatus)
            assertEquals(old.copy(status = BatteryStatus.DISCONNECTED, present = false),
                mergeBatteryReports(setOf(old), setOf(unknown)).single())
            assertEquals(setOf(unknown), mergeBatteryReports(emptySet(), setOf(unknown)))
            assertEquals(setOf(unknown), mergeBatteryReports(setOf(old), setOf(unknown), retainUnavailable = false))
        }
        assertEquals(BatteryStatus.UNKNOWN, BatteryStatus.fromAirPodsByte(0))
    }

    @Test fun unavailableSentinelsOverrideManagedStateAndDoNotRefreshTheLastKnownReading() {
        val old = Battery(BatteryComponent.CASE, 61, BatteryStatus.CHARGING, 1_000, rawAacpStatus = 1)
        for ((level, code) in listOf(255 to 5, 255 to 6, 82 to 4)) {
            val unavailable = BatteryInfoPacket.parse(packet(row(8, level, code))).batteries.single()
            assertEquals(BatteryStatus.DISCONNECTED, unavailable.status)
            assertFalse(unavailable.present)
            assertNull(unavailable.observedAt)
            assertEquals(code, unavailable.rawAacpStatus)
            val retained = mergeBatteryReports(setOf(old), setOf(unavailable)).single()
            assertEquals(old.copy(status = BatteryStatus.DISCONNECTED, present = false), retained)
            assertEquals(1_000L, retained.observedAt)
            assertFalse(retained.isLive(1_001))
        }
        for (code in listOf(5, 6)) {
            val empty = BatteryInfoPacket.parse(packet(row(8, 0, code))).batteries.single()
            assertEquals(0, empty.level)
            assertTrue(empty.present)
            assertTrue(empty.status.isChargingOrManaged)
        }
    }

    @Test fun managedStatesDoNotRelaxPacketCountLengthPercentageOrDuplicateValidation() {
        val valid = packet(row(4, 84, 5), row(2, 79, 6), row(8, 52, 1))
        for (length in 0 until valid.size) {
            assertThrows(IllegalArgumentException::class.java) { BatteryInfoPacket.parse(valid.copyOf(length)) }
        }
        for (invalid in listOf(valid + byteArrayOf(0), valid.copyOf().also { it[6] = 4 },
            valid.copyOf().also { it[0] = 5 }, packet(), packet(row(4, 101, 6)),
            packet(row(4, 254, 5)), packet(row(4, 80, 5), row(4, 82, 6)))) {
            assertThrows(IllegalArgumentException::class.java) { BatteryInfoPacket.parse(invalid) }
        }
        val withUnknownComponent = BatteryInfoPacket.parse(packet(row(99, 50, 6), row(8, 82, 6)))
        assertEquals(BatteryComponent.CASE, withUnknownComponent.batteries.single().component)
    }
}
