/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.bluetooth.MacAddress
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.DeviceComponent

/** Match a local setup beacon to the case listed by the live earbuds. No account or ownership claim. */
object FindMyCaseGroup {
    internal const val SERIAL_BYTES = 20
    internal val roles = listOf(DeviceComponent.LEFT, DeviceComponent.RIGHT, DeviceComponent.CASE)
    private const val HEADER = 3
    private const val ADDRESS_BYTES = 6
    private const val ROW = SERIAL_BYTES + ADDRESS_BYTES + 2
    private const val SLOTS = 4
    private val addressFormat = HexFormat { upperCase = true; bytes.byteSeparator = ":" }

    // The primary serial in AACP Information is the case field, irrespective of the reporting bud.
    private fun serials(info: AppleMetadata) = listOf(info.leftSerialNumber, info.rightSerialNumber, info.serialNumber)

    fun supports(metadata: AppleMetadata): Boolean {
        if (metadata.model != AirPodsModel.AIRPODS_PRO_3 || metadata.publicFirmware != "9B47") return false
        val ids = serials(metadata)
        return ids.distinct().size == roles.size && ids.all { id ->
            id.length in 1..SERIAL_BYTES && id.all { it in 'A'..'Z' || it in '0'..'9' } && id.any { it != '0' }
        }
    }

    /**
     * Accept one complete 0x010C response without its transport framing byte. The caller must
     * supply fresh Information from the same control session. Only the case address escapes.
     */
    fun caseAddress(group: ByteArray, metadata: AppleMetadata): MacAddress? {
        if (!supports(metadata)) return null
        val starts = rows(group) ?: return null
        if ((HEADER + starts.size * ROW until group.size).any { group[it].toInt() != 0 }) return null
        val ids = serials(metadata)
        for ((part, start) in starts.withIndex()) {
            val id = ids[part]
            for (i in 0 until SERIAL_BYTES) {
                if (group[start + i].toInt() != (id.getOrNull(i)?.code ?: 0)) return null
            }
            val address = start + SERIAL_BYTES
            // Public addresses in display order. Reject multicast, empty, redacted and repeated values.
            if (group[address].toInt() and 1 != 0) return null
            if (group[address].toInt() in listOf(0, 2) &&
                (1 until ADDRESS_BYTES).all { group[address + it].toInt() == 0 }) return null
            for (previous in 0 until part) {
                if ((0 until ADDRESS_BYTES).all { group[starts[previous] + SERIAL_BYTES + it] == group[address + it] }) return null
            }
        }
        val case = starts[roles.indexOf(DeviceComponent.CASE)] + SERIAL_BYTES
        return MacAddress(group.toHexString(case, case + ADDRESS_BYTES, addressFormat))
    }

    /** Return byte offsets by explicit part ID. Offline serial comparison intentionally ignores addresses. */
    internal fun rows(group: ByteArray): IntArray? {
        if (group.size != HEADER + SLOTS * ROW) return null
        if (group[0].toInt() != 0x0c || group[1].toInt() != 1 || group[2].toInt() != roles.size) return null
        val starts = IntArray(roles.size)
        for (row in roles.indices) {
            val start = HEADER + row * ROW
            val part = group[start + ROW - 2].toInt()
            val role = roles.getOrNull(part) ?: return null
            val transport = group[start + ROW - 1].toInt()
            if (starts[part] != 0 || transport != (if (role == DeviceComponent.CASE) 1 else 0)) return null
            if ((0 until SERIAL_BYTES).all { group[start + it].toInt() == 0 }) return null
            for (earlier in 0 until row) {
                val previous = HEADER + earlier * ROW
                if ((0 until SERIAL_BYTES).all { group[previous + it] == group[start + it] }) return null
            }
            starts[part] = start
        }
        return starts
    }
}
