package me.kavishdevar.librepods.core.bluetooth.aacp

import me.kavishdevar.librepods.core.bluetooth.aacp.packet.AACPPacket
import me.kavishdevar.librepods.core.bluetooth.aacp.types.MessageOpcode
import me.kavishdevar.librepods.core.devices.SourceIdentity

internal fun sourceFeatureCapabilitiesPayload(hearing: Boolean): ByteArray =
    byteArrayOf(0xd7.toByte(), if (hearing) 2 else 0, 0, 0, 0, 0, 0, 0)

internal fun sourceAnnouncement(identity: SourceIdentity): AACPPacket? =
    identity.code?.let { code ->
        AACPPacket.createUnknownPacket(MessageOpcode.DEVICE_INFO, byteArrayOf(2, 0, 1, 0, code))
    }
