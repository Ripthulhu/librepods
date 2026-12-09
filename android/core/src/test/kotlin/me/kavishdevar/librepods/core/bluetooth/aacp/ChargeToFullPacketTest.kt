package me.kavishdevar.librepods.core.bluetooth.aacp

import me.kavishdevar.librepods.core.bluetooth.aacp.packet.chargeToFullPlan
import me.kavishdevar.librepods.core.bluetooth.aacp.types.MessageOpcode
import org.junit.Assert.*
import org.junit.Test
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.time.Instant
import java.time.OffsetDateTime
import java.util.TimeZone

class ChargeToFullPacketTest {
    @Test fun capturedClockAndSupportedObcBodyPrecedeWholeHourUnixWindowWithoutPreferenceWrite() {
        val now = OffsetDateTime.parse("2026-12-05T10:41:31.461338+01:00").toInstant()
        val plan = requireNotNull(chargeToFullPlan(now))
        assertEquals(listOf(MessageOpcode.TIMESTAMP, MessageOpcode.BUDDY_COMMAND, MessageOpcode.DYNAMIC_END_OF_CHARGE),
            plan.packets.map { it.opcode })
        val packets = plan.packets.map { it.rawPacket }
        assertEquals(listOf(41, 21, 25), packets.map { it.size })
        assertArrayEquals(byteArrayOf(0x4b, 0xdc.toByte(), 0x13, 0x6b, 0x1a, 0x0a, 0x07, 0), packets[0].copyOfRange(6, 14))
        assertEquals("2026-12-05T09:41:31+00:00", packets[0].copyOfRange(16, 41).toString(Charsets.UTF_8))
        assertArrayEquals(byteArrayOf(4, 0, 4, 0, 0x17, 0, 0, 0, 2, 0, 9, 0, 1) + ByteArray(8), packets[1])
        assertArrayEquals(byteArrayOf(4, 0, 4, 0, 0x59, 0, 17, 0, 1), packets[2].copyOfRange(0, 9))
        val window = ByteBuffer.wrap(packets[2]).order(ByteOrder.LITTLE_ENDIAN)
        assertEquals(1_796_463_691L, window.getLong(9))
        assertEquals(1_796_478_091L, window.getLong(17))
        assertEquals(window.getLong(17), plan.expiresAtSeconds)
        assertTrue(plan.packets.none { it.opcode == MessageOpcode.CONTROL_COMMAND })
    }

    @Test fun boundsExcludeUnsetClockAndWrapIncludingAtTheEndOfTheRequestedWindow() {
        for (now in listOf(Instant.MIN, Instant.ofEpochSecond(-1), Instant.EPOCH,
            Instant.ofEpochSecond(0xffff_ffffL - 14_400 + 1), Instant.MAX))
            assertNull("$now must not generate a policy write", chargeToFullPlan(now))
        assertEquals(14_401L, requireNotNull(chargeToFullPlan(Instant.ofEpochSecond(1))).expiresAtSeconds)
        assertEquals(0xffff_ffffL,
            requireNotNull(chargeToFullPlan(Instant.ofEpochSecond(0xffff_ffffL - 14_400))).expiresAtSeconds)
    }

    @Test fun localTimezonesAndDstNeverChangeTheFourHourUtcWindow() {
        val original = TimeZone.getDefault()
        val instant = Instant.parse("2026-10-25T00:30:00Z")
        val baseline = requireNotNull(chargeToFullPlan(instant))
        try {
            for (zone in listOf("Europe/Amsterdam", "America/Los_Angeles", "Pacific/Kiritimati")) {
                TimeZone.setDefault(TimeZone.getTimeZone(zone))
                val plan = requireNotNull(chargeToFullPlan(instant))
                assertEquals(instant.epochSecond + 14_400, plan.expiresAtSeconds)
                baseline.packets.zip(plan.packets).forEach { (expected, actual) ->
                    assertArrayEquals(expected.rawPacket, actual.rawPacket)
                }
            }
        } finally { TimeZone.setDefault(original) }
    }
}
