/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyCaseGroup.SERIAL_BYTES
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyCaseGroup.roles as PRO3_ROLES
import me.kavishdevar.librepods.core.devices.DeviceComponent

/**
 * Offline decoding of a complete VerifyFindMyNetworkIdResponseV2 command from iOS 24A446.
 * The caller supplies one reassembled command, without Bluetooth framing. No request is sent.
 * The returned slot numbers are wire indices. Their meaning depends on the firmware producer.
 */
internal data class FindMyVerification(
    val networkId: NetworkId,
    val reportedCount: Int,
    val parts: Map<Int, Part>,
) {
    enum class NetworkId { NOT_PAIRED, MATCHED, NOT_MATCHED, UNKNOWN }
    enum class Part { UNKNOWN, PAIRED, NOT_PAIRED }
    enum class SerialCheck { SAME, DIFFERENT, MISSING_FROM_REPORT }

    // Keep an empty or inconsistent report distinguishable from a list of paired parts.
    // Even a full set of paired entries cannot identify the account or confirm a cloud save.
    val countMatches: Boolean get() = reportedCount == parts.size

    /**
     * The A3064 9B47 image builds three positions even when a serial is missing.
     * An absent component has no reading. A null result means the layout is unverified.
     * Paired can include a disabled case. Never infer ownership or live availability here.
     */
    fun componentsFor(firmwareProduct: String, build: String): Map<DeviceComponent, Part>? {
        if (firmwareProduct != "A3064" || build != "9B47") return null
        if (networkId != NetworkId.NOT_PAIRED && networkId != NetworkId.MATCHED) return null
        if (reportedCount != PRO3_ROLES.size || parts.keys.any { it !in PRO3_ROLES.indices }) return null
        return parts.mapKeys { (index, _) -> PRO3_ROLES[index] }
    }

    companion object {
        private const val SLOTS = 4
        private const val SLOT_SIZE = SERIAL_BYTES + 1
        private const val HEADER = 4

        /**
         * Compare two complete, offline responses from the same setup attempt. Group rows use
         * explicit IDs, while the verification response uses fixed slots. Compare the full
         * fields in place. A difference is a byte mismatch, never a claim about the owner.
         * Reject ambiguous groups instead of guessing from a row number or a shared address.
         */
        fun compareGroup(
            firmwareProduct: String,
            build: String,
            group: ByteArray,
            verification: ByteArray,
        ): Map<DeviceComponent, SerialCheck>? {
            val components = decode(verification)?.componentsFor(firmwareProduct, build) ?: return null
            val starts = FindMyCaseGroup.rows(group) ?: return null

            val result = mutableMapOf<DeviceComponent, SerialCheck>()
            for ((partId, start) in starts.withIndex()) {
                val role = PRO3_ROLES[partId]
                val slot = HEADER + partId * SLOT_SIZE
                result[role] = when {
                    role !in components -> SerialCheck.MISSING_FROM_REPORT
                    (0 until SERIAL_BYTES).all { group[start + it] == verification[slot + it] } -> SerialCheck.SAME
                    else -> SerialCheck.DIFFERENT
                }
            }
            return result
        }

        fun decode(command: ByteArray): FindMyVerification? {
            if (command.size != HEADER + SLOTS * SLOT_SIZE ||
                command[0].toInt() != 0x0a || command[1].toInt() != 0x04) return null
            val status = when (command[2].toInt()) {
                0 -> NetworkId.NOT_PAIRED
                1 -> NetworkId.MATCHED
                2 -> NetworkId.NOT_MATCHED
                3 -> NetworkId.UNKNOWN
                else -> return null
            }
            val count = command[3].toInt()
            if (count !in 0..SLOTS) return null
            val parts = buildMap {
                // The count does not bound the scan. Empty positions can precede populated ones.
                for (slot in 0 until SLOTS) {
                    val start = HEADER + slot * SLOT_SIZE
                    val part = when (command[start + SERIAL_BYTES].toInt()) {
                        0 -> Part.UNKNOWN
                        1 -> Part.PAIRED
                        2 -> Part.NOT_PAIRED
                        else -> return null
                    }
                    // Inspect only presence. Never copy or retain the serial or input buffer.
                    if ((start until start + SERIAL_BYTES).any { command[it].toInt() != 0 }) put(slot, part)
                }
            }
            return FindMyVerification(status, count, parts)
        }
    }
}
