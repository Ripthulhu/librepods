/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

/** Accessory Find My protocol version, independent of the public firmware build. */
internal data class FindMyVersion(val major: Int, val minor: Int, val revision: Int) {
    companion object {
        /** One reassembled AccessoryFindMyVersionResponse, without Bluetooth framing. */
        fun decode(command: ByteArray): FindMyVersion? {
            if (command.size != 6 || command[0].toInt() != 0x0d || command[1].toInt() != 0x08) return null
            // VersionNumber stores revision first and a little-endian 16-bit major last.
            val major = (command[4].toInt() and 255) or ((command[5].toInt() and 255) shl 8)
            return FindMyVersion(major, command[3].toInt() and 255, command[2].toInt() and 255)
        }
    }
}
