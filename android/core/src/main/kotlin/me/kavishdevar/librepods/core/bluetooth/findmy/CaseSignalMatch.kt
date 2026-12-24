/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import java.security.MessageDigest
import kotlinx.serialization.Serializable
import me.kavishdevar.librepods.core.devices.AppleMetadata

/** Local proximity match for Find and its brief LE connections. No ownership, pairing or audio authority. */
@Serializable
class CaseSignalMatch private constructor(private val parts: String, private val radio: String) {
    fun belongsTo(info: AppleMetadata) = FindMyCaseGroup.supports(info) &&
        radio.length == 64 && parts == components(info)

    fun matches(address: String) = radio == digest(parts + "/" + address.uppercase())

    companion object {
        private fun digest(value: String) =
            MessageDigest.getInstance("SHA-256").digest(value.encodeToByteArray()).toHexString()

        private fun components(info: AppleMetadata) =
            digest(listOf(info.leftSerialNumber, info.rightSerialNumber, info.serialNumber).joinToString("/"))

        fun fromGroup(group: ByteArray, info: AppleMetadata): CaseSignalMatch? {
            val address = FindMyCaseGroup.caseAddress(group, info) ?: return null
            val parts = components(info)
            return CaseSignalMatch(parts, digest(parts + "/" + address.value))
        }
    }
}
