/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.devices.DeviceComponent

/**
 * Offline comparison of a Pro 3 group save with a later owner-store read.
 * The caller supplies provenance. This cannot authenticate an account or establish ownership.
 * Use a new attempt on account, pairing or accessory changes. Within one attempt, assign the
 * same opaque reference to equal identifiers. Never put serials or account data in the result.
 */
internal object FindMyReadback {
    class Attempt
    class Ref

    enum class Source { SAVE_REPLY, OWNER_FETCH, CACHE, SHARED }
    enum class State { PAIRED, UNPAIRED, LOCKED, UNKNOWN }
    enum class Result { UNCONFIRMED, INCOMPLETE, CONFLICT, CONSISTENT }

    // Both endpoints use the same local, monotonic event order within one attempt.
    // A cached result delivered after the save, or an earlier request finishing late, is stale.
    data class Observation(val attempt: Attempt, val source: Source, val started: Long, val finished: Long)
    data class Entry(val role: DeviceComponent, val part: Ref, val state: State, val member: Ref?)
    data class Group(val observed: Observation, val id: Ref, val entries: List<Entry>)
    data class Member(val observed: Observation, val id: Ref, val group: Ref?, val role: DeviceComponent?)

    private fun Observation.validFor(request: Attempt, origin: Source) =
        attempt === request && source == origin && started < finished

    private fun Observation.freshAfter(save: Observation) =
        validFor(save.attempt, Source.OWNER_FETCH) && started > save.finished

    private fun Group.fullyPaired() = entries.size == FindMyRegistration.roles.size &&
        entries.all { it.state == State.PAIRED && it.member != null }

    /** Compare one complete read. Never merge partial groups or infer a member from a name. */
    fun compare(
        attempt: Attempt,
        expected: Map<DeviceComponent, Ref>,
        saved: Group?,
        fetched: Group?,
        members: List<Member>,
    ): Result {
        if (saved == null || fetched == null) return Result.UNCONFIRMED
        if (!saved.observed.validFor(attempt, Source.SAVE_REPLY)) return Result.UNCONFIRMED
        if (!fetched.observed.freshAfter(saved.observed) ||
            members.any { !it.observed.freshAfter(saved.observed) }) return Result.UNCONFIRMED
        if (saved.id !== fetched.id) return Result.CONFLICT
        val roles = FindMyRegistration.roles
        if (expected.keys != roles || expected.values.toSet().size != roles.size) return Result.INCOMPLETE

        if (!saved.fullyPaired() || !fetched.fullyPaired()) return Result.INCOMPLETE
        if (saved.entries.toSet() != fetched.entries.toSet()) return Result.CONFLICT
        return compareMembers(expected, fetched, members)
    }

    private fun compareMembers(expected: Map<DeviceComponent, Ref>, fetched: Group, members: List<Member>): Result {
        if (members.size != FindMyRegistration.roles.size) return Result.INCOMPLETE
        val links = FindMyRegistration.compareLinks(
            expected, fetched.id,
            fetched.entries.map {
                FindMyRegistration.Row(it.role, it.part, it.member, FindMyRegistration.State.PAIRED)
            },
            members.map { it.id to it.group },
        )
        if (FindMyRegistration.Status.CONFLICT in links.parts.values) return Result.CONFLICT
        if (!links.consistent) return Result.INCOMPLETE

        // This stricter post-save check also requires independently observed roles.
        for (entry in fetched.entries) {
            val member = members.singleOrNull { it.id === entry.member } ?: return Result.CONFLICT
            if (member.role == null) return Result.INCOMPLETE
            if (member.role != entry.role) return Result.CONFLICT
        }
        return Result.CONSISTENT
    }
}
