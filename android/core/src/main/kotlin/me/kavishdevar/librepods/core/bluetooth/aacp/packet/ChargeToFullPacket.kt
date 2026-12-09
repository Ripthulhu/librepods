/* Copyright (C) 2026 LibrePods contributors; GPL-3.0-or-later. */
package me.kavishdevar.librepods.core.bluetooth.aacp.packet

import me.kavishdevar.librepods.core.bluetooth.aacp.types.MessageOpcode
import me.kavishdevar.librepods.core.devices.CHARGE_TO_FULL_WINDOW_HOURS
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.time.Instant

internal data class ChargeToFullPlan(val packets: List<AACPPacket>, val expiresAtSeconds: Long)

/** The OBC zero token and DEOC window are independent of normal preference control 0x3B. */
internal fun chargeToFullPlan(now: Instant): ChargeToFullPlan? {
    val start = now.epochSecond
    val duration = CHARGE_TO_FULL_WINDOW_HOURS * 3600L
    // The record is u64, but its firmware comparison clock is nonzero u32 Unix seconds.
    if (start !in 1..(0xffff_ffffL - duration)) return null
    val end = start + duration
    val clock = hostClockPacket(now) ?: return null
    val obc = AACPPacket.createUnknownPacket(MessageOpcode.BUDDY_COMMAND,
        ByteBuffer.allocate(15).order(ByteOrder.LITTLE_ENDIAN)
            .putInt(0x00020000).putShort(9).put(1).putLong(0).array())
    val window = AACPPacket.createUnknownPacket(MessageOpcode.DYNAMIC_END_OF_CHARGE,
        ByteBuffer.allocate(19).order(ByteOrder.LITTLE_ENDIAN)
            .putShort(17).put(1).putLong(start).putLong(end).array())
    return ChargeToFullPlan(listOf(clock, obc, window), end)
}
