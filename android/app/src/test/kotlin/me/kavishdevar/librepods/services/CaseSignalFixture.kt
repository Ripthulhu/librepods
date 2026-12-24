/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import me.kavishdevar.librepods.core.bluetooth.findmy.CaseSignalMatch
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata

internal object CaseSignalFixture {
    val info = AppleMetadata(name = "My Pro 3", model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3064",
        version1 = "9B47", leftSerialNumber = "LEFT1", rightSerialNumber = "RIGHT2", serialNumber = "CASE3")
    const val address = "02:10:20:30:40:42"

    fun match(metadata: AppleMetadata = info, lastByte: Byte = 66): CaseSignalMatch {
        val data = ByteArray(115)
        byteArrayOf(12, 1, 3).copyInto(data)
        listOf("LEFT1", "RIGHT2", metadata.serialNumber).forEachIndexed { id, serial ->
            val row = 3 + id * 28
            serial.encodeToByteArray().copyInto(data, row)
            byteArrayOf(2, 16, 32, 48, 64, if (id == 2) lastByte else (64 + id).toByte(), id.toByte(), if (id == 2) 1 else 0)
                .copyInto(data, row + 20)
        }
        return requireNotNull(CaseSignalMatch.fromGroup(data, metadata))
    }
}
