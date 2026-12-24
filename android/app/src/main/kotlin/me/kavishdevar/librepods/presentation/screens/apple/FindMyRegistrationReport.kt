/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.util.JsonReader
import android.util.JsonToken
import java.io.InputStream
import java.io.StringReader
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Entry
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Member
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.State
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.DeviceComponent

// One metadata projection, never a rustpush state file or a CloudKit archive.
// No identifiers or provider errors should escape to the UI or the diagnostics archive.
private const val REPORT_LIMIT = 8192

internal fun readFindMyRegistration(input: InputStream, info: AppleMetadata): FindMyRegistration.Result {
    val bytes = input.readNBytes(REPORT_LIMIT + 1)
    try {
        require(bytes.size <= REPORT_LIMIT)
        val text = bytes.decodeToString(throwOnInvalidSequence = true).removePrefix("\uFEFF")
        return JsonReader(StringReader(text)).use { reader ->
            var version = false
            var groupId: String? = null
            var networkEnabled: Boolean? = null
            var entries: List<Entry>? = null
            var members: List<Member>? = null
            reader.fields { key ->
                when (key) {
                    "format" -> {
                        require(reader.string() == "librepods.findmy.v1")
                        version = true
                    }
                    "group" -> reader.fields { groupKey ->
                        when (groupKey) {
                            "recordName" -> groupId = reader.string()
                            "isFMNEnabled" -> {
                                require(reader.peek() == JsonToken.BOOLEAN)
                                networkEnabled = reader.nextBoolean()
                            }
                            "beaconMap" -> entries = reader.rows { entry() }
                            else -> invalid()
                        }
                    }
                    "members" -> members = reader.rows { member() }
                    else -> invalid()
                }
            }
            require(version && reader.peek() == JsonToken.END_DOCUMENT)
            FindMyRegistration.compare(info, requireNotNull(groupId), requireNotNull(entries),
                requireNotNull(members), networkEnabled)
        }
    } finally {
        bytes.fill(0)
    }
}

private fun invalid(): Nothing = throw IllegalArgumentException("Invalid registration report")

private inline fun JsonReader.fields(read: (String) -> Unit) {
    val seen = mutableSetOf<String>()
    beginObject()
    while (hasNext()) {
        val key = nextName()
        require(seen.add(key))
        read(key)
    }
    endObject()
}

private inline fun <T> JsonReader.rows(read: JsonReader.() -> T): List<T> {
    val result = mutableListOf<T>()
    beginArray()
    while (hasNext()) {
        require(result.size < 3)
        result.add(read())
    }
    endArray()
    return result
}

private fun JsonReader.string(): String {
    require(peek() == JsonToken.STRING)
    return nextString()
}

private fun JsonReader.entry(): Entry {
    var role: DeviceComponent? = null
    var serial: String? = null
    var state: State? = null
    var id: String? = null
    fields { key ->
        when (key) {
            "partId" -> {
                require(peek() == JsonToken.NUMBER)
                role = when (nextString()) {
                    "0" -> DeviceComponent.LEFT
                    "1" -> DeviceComponent.RIGHT
                    "2" -> DeviceComponent.CASE
                    else -> invalid()
                }
            }
            "serial" -> serial = string()
            "state" -> state = when (string()) {
                "paired" -> State.PAIRED
                "unpaired" -> State.UNPAIRED
                "locked" -> State.LOCKED
                "unknown" -> State.UNKNOWN
                else -> invalid()
            }
            "member" -> id = string()
            else -> invalid()
        }
    }
    require(id == null || state == State.PAIRED)
    require(role != null || state != State.PAIRED)
    return Entry(role, requireNotNull(serial), requireNotNull(state), id)
}

private fun JsonReader.member(): Member {
    var id: String? = null
    var group: String? = null
    fields { key ->
        when (key) {
            "recordName" -> id = string()
            "groupIdentifier" -> group = string()
            else -> invalid()
        }
    }
    return Member(requireNotNull(id), group)
}
