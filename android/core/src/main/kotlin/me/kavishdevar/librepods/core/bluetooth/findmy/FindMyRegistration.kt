/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.DeviceComponent
import me.kavishdevar.librepods.core.devices.FirmwareFamily
import java.util.Collections

/**
 * Compare one existing Pro 3 group with the current information report. This checks supplied
 * records only. It cannot authenticate an export, establish ownership or detect a nearby case.
 * Inputs deliberately have no generated toString. The result retains no identifiers.
 */
object FindMyRegistration {
    enum class State { PAIRED, UNPAIRED, LOCKED, UNKNOWN }
    enum class Status { MATCH, MISSING, UNPAIRED, LOCKED, UNKNOWN, CONFLICT }

    class Entry(val role: DeviceComponent?, val serial: String, val state: State, val memberId: String?)
    class Member(val id: String, val groupId: String?)
    class Result internal constructor(val parts: Map<DeviceComponent, Status>, val networkEnabled: Boolean? = null) {
        val consistent = parts.keys == roles && parts.values.all { it == Status.MATCH }
    }

    internal val roles = setOf(DeviceComponent.LEFT, DeviceComponent.RIGHT, DeviceComponent.CASE)
    private val serialPattern = Regex("[A-Za-z0-9]{1,20}")
    private val uuidPattern = Regex("[A-Fa-f0-9]{8}(-[A-Fa-f0-9]{4}){3}-[A-Fa-f0-9]{12}")

    private fun validId(id: String) = uuidPattern.matches(id) && id != "00000000-0000-0000-0000-000000000000"
    private fun validLinks(entries: List<Entry>, members: List<Member>): Boolean {
        if (entries.any { it.memberId != null && !validId(it.memberId) }) return false
        return members.all { validId(it.id) && (it.groupId == null || validId(it.groupId)) }
    }

    // The device trims trailing zero padding only. Case folding could match a different serial.
    private fun serial(value: String) = value.takeIf(serialPattern::matches)

    fun compare(info: AppleMetadata, groupId: String, entries: List<Entry>, members: List<Member>,
                networkEnabled: Boolean? = null): Result {
        if (FirmwareFamily.forDevice(info) != FirmwareFamily.PRO_3) return all(Status.UNKNOWN)
        if (!validId(groupId) || entries.size > roles.size || members.size > roles.size) return all(Status.CONFLICT)
        if (!validLinks(entries, members)) return all(Status.CONFLICT)

        val expected = mapOf(
            DeviceComponent.LEFT to serial(info.leftSerialNumber),
            DeviceComponent.RIGHT to serial(info.rightSerialNumber),
            // This is the pair's reported primary serial, not an independent case observation.
            DeviceComponent.CASE to serial(info.serialNumber),
        )
        val rows = entries.mapNotNull { entry ->
            if (entry.state != State.PAIRED && entry.memberId != null) return all(Status.CONFLICT)
            // A locked row has no role. A matching serial can identify a warning, but we
            // never infer the role of a confirmed pairing from a serial or row position.
            if (entry.role == null && entry.state == State.PAIRED) return all(Status.CONFLICT)
            val role = entry.role ?: expected.keys.singleOrNull { expected[it] == entry.serial }
                ?: return@mapNotNull null
            Row(role, serial(entry.serial), entry.memberId?.lowercase(), entry.state)
        }
        return compareLinks(expected, groupId.lowercase(), rows,
            members.map { it.id.lowercase() to it.groupId?.lowercase() }, networkEnabled)
    }

    private fun all(status: Status) = result { status }

    private fun result(networkEnabled: Boolean? = null, status: (DeviceComponent) -> Status): Result {
        val parts = roles.associateWith(status)
        return Result(Collections.unmodifiableMap(parts), networkEnabled)
    }

    // The post-save verifier uses opaque references and separately checks observation timing.
    // The existing-registration reader has no save receipt and gets roles from the group only.
    internal class Row<T : Any>(val role: DeviceComponent, val serial: T?, val member: T?, val state: State) {
        fun check(expected: T?, group: T, byId: Map<T, T?>, displaced: Boolean): Status {
            val backlink = member?.let { byId[it] }
            return when {
                serial == null || expected == null -> Status.MISSING
                serial != expected || backlink != null && backlink != group -> Status.CONFLICT
                state == State.UNPAIRED -> Status.UNPAIRED
                state == State.LOCKED -> Status.LOCKED
                state == State.UNKNOWN -> Status.UNKNOWN
                member == null -> Status.MISSING
                member !in byId && displaced -> Status.CONFLICT
                backlink == null -> Status.MISSING
                else -> Status.MATCH
            }
        }
    }

    internal fun <T : Any> compareLinks(
        expected: Map<DeviceComponent, T?>,
        group: T,
        rows: List<Row<T>>,
        members: List<Pair<T, T?>>,
        networkEnabled: Boolean? = null,
    ): Result {
        val byRole = rows.associateBy { it.role }
        val byId = members.toMap()
        val links = rows.mapNotNull { it.member }
        if (byRole.size != rows.size || byRole.keys.any { it !in roles }) return all(Status.CONFLICT)
        if (byId.size != members.size || group in byId || group in links) return all(Status.CONFLICT)
        if (links.hasDuplicates() || rows.mapNotNull { it.serial }.hasDuplicates() ||
            expected.values.filterNotNull().hasDuplicates()) return all(Status.CONFLICT)

        // A missing part may still have a member in a partial export. An unrelated record
        // replacing a known link in a full list is contradictory, even with three records.
        val displaced = byId.keys.count { it !in links } > roles.size - links.size
        return result(networkEnabled) { role -> byRole[role]?.check(expected[role], group, byId, displaced) ?: Status.MISSING }
    }

    private fun <T> List<T>.hasDuplicates() = toSet().size != size
}
