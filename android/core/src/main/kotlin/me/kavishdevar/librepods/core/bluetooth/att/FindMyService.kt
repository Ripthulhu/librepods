/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.att

import java.util.UUID

/** Observations on this Classic ATT connection only. No account or ownership status is inferred. */
enum class FindMyService { EXPECTED, PAIRING_VISIBLE, SERVICE_ONLY, DIFFERENT, NOT_VISIBLE, UNAVAILABLE, BUSY }

private val service = byteArrayOf(0x44, 0xfd.toByte())
private val lookup = byteArrayOf(6, 1, 0, -1, -1, 0, 0x28) + service
internal fun ByteArray.isFindMyServiceLookup(): Boolean = contentEquals(lookup)

// A2084 6F21 and A3064 9B47 declare the same five characteristics with Write and Indicate.
// The service check compares declarations only. Only the known layout can supply a group query handle.
private val declarations = (1..5).map {
    UUID.fromString("4f86000$it-943b-49ef-bed4-2f730304427a").attBytes()
}

internal fun discoverFindMyService(exchange: (ByteArray, Int) -> ByteArray): FindMyService =
    inspectFindMyService(exchange) {}

private fun inspectFindMyService(
    exchange: (ByteArray, Int) -> ByteArray,
    onPairingValue: (Int) -> Unit,
): FindMyService {
    val remaining = declarations.toMutableList()
    var pairingEntries = 0
    var pairingMatches = false
    var different = false
    var pairingValue = 0
    val present = discoverATTDeclarations(service, exchange) { uuid, properties, value ->
        // The iOS Classic provider looks up the first UUID specifically. Keep this
        // evidence even if the rest of the service differs from the 6F21 image.
        if (uuid.contentEquals(declarations.first())) {
            pairingEntries++
            pairingMatches = properties == 0x28
            pairingValue = value
        }
        val index = remaining.indexOfFirst { it.contentEquals(uuid) }
        if (index < 0 || properties != 0x28) different = true
        else remaining.removeAt(index)
    }
    return when {
        !present -> FindMyService.NOT_VISIBLE
        !different && remaining.size == declarations.size -> FindMyService.SERVICE_ONLY
        !different && remaining.isEmpty() -> {
            onPairingValue(pairingValue)
            FindMyService.EXPECTED
        }
        pairingEntries == 1 && pairingMatches -> FindMyService.PAIRING_VISIBLE
        else -> FindMyService.DIFFERENT
    }
}

internal fun discoverCaseChannel(exchange: (ByteArray, Int) -> ByteArray): Int? {
    var value: Int? = null
    inspectFindMyService(exchange) { value = it }
    return value
}
