/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Attempt
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Entry
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Group
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Member
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Observation
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Ref
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Result
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.Source
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyReadback.State
import me.kavishdevar.librepods.core.devices.DeviceComponent
import org.junit.Assert.assertEquals
import org.junit.Test

class FindMyReadbackTest {
    private val attempt = Attempt()
    private val expected = listOf(DeviceComponent.LEFT, DeviceComponent.RIGHT, DeviceComponent.CASE)
        .associateWith { Ref() }
    private val entries = expected.map { (role, part) -> Entry(role, part, State.PAIRED, Ref()) }
    private val saved = Group(Observation(attempt, Source.SAVE_REPLY, 5, 10), Ref(), entries)
    private val read = Observation(attempt, Source.OWNER_FETCH, 11, 12)
    private val fetched = saved.copy(observed = read)
    private val records = entries.mapIndexed { i, part ->
        Member(read.copy(finished = 13L + i), requireNotNull(part.member), saved.id, part.role)
    }

    private fun compare(
        receipt: Group? = saved,
        group: Group? = fetched,
        members: List<Member> = records,
        parts: Map<DeviceComponent, Ref> = expected,
    ) = FindMyReadback.compare(attempt, parts, receipt, group, members)

    @Test fun orderOfGroupAndMemberDeliveryDoesNotMatterAfterSave() {
        assertEquals(Result.CONSISTENT, compare())
        val laterGroup = fetched.copy(observed = read.copy(finished = 20), entries = entries.reversed())
        assertEquals(Result.CONSISTENT, compare(group = laterGroup, members = records.reversed()))
    }

    @Test fun requiresIndependentOwnerReadsInTheCurrentAttempt() {
        assertEquals(Result.UNCONFIRMED, compare(receipt = null))
        assertEquals(Result.UNCONFIRMED, compare(group = null))
        assertEquals(Result.UNCONFIRMED, compare(receipt = fetched))
        assertEquals(Result.UNCONFIRMED, compare(receipt = saved.copy(observed = saved.observed.copy(attempt = Attempt()))))
        val stale = listOf(read.copy(started = 9), read.copy(started = 10), read.copy(attempt = Attempt()))
        val unrelated = listOf(Source.SHARED, Source.CACHE, Source.SAVE_REPLY).map { read.copy(source = it) }
        for (observation in stale + unrelated) {
            assertEquals(Result.UNCONFIRMED, compare(group = fetched.copy(observed = observation)))
            for (record in records) {
                val mixed = records - record + record.copy(observed = observation)
                assertEquals(Result.UNCONFIRMED, compare(members = mixed))
            }
        }
    }

    @Test fun delayedPreSaveReadAndInvalidIntervalsCannotConfirmASave() {
        val late = read.copy(started = 4, finished = 40)
        assertEquals(Result.UNCONFIRMED, compare(group = fetched.copy(observed = late)))
        assertEquals(Result.UNCONFIRMED, compare(members = records.map { it.copy(observed = late) }))
        val invalidSave = saved.copy(observed = saved.observed.copy(finished = 4))
        assertEquals(Result.UNCONFIRMED, compare(receipt = invalidSave))
        for (finish in listOf(8L, 11L)) {
            val invalidRead = read.copy(finished = finish)
            assertEquals(Result.UNCONFIRMED, compare(group = fetched.copy(observed = invalidRead)))
        }
    }

    @Test fun neverCombinesPartialGroupsOrTreatsALockedOrMissingCaseAsPaired() {
        for (mask in 0..6) {
            val subset = entries.filterIndexed { i, _ -> mask and (1 shl i) != 0 }
            assertEquals(Result.INCOMPLETE, compare(group = fetched.copy(entries = subset)))
            assertEquals(Result.INCOMPLETE, compare(receipt = saved.copy(entries = subset)))
            assertEquals(Result.INCOMPLETE, compare(members = records.filter { it.role in subset.map(Entry::role) }))
        }
        for (state in listOf(State.UNPAIRED, State.UNKNOWN, State.LOCKED)) {
            val partial = entries.take(2) + entries.last().copy(state = state)
            assertEquals(Result.INCOMPLETE, compare(group = fetched.copy(entries = partial)))
        }
        val noRecord = entries.take(2) + entries.last().copy(member = null)
        assertEquals(Result.INCOMPLETE, compare(group = fetched.copy(entries = noRecord)))
    }

    @Test fun detectsReplacementsAmbiguousPartsAndReassignedRecords() {
        assertEquals(Result.CONFLICT, compare(group = fetched.copy(id = Ref())))
        assertEquals(Result.CONFLICT, compare(parts = expected + (DeviceComponent.CASE to Ref())))
        assertEquals(Result.INCOMPLETE, compare(parts = expected - DeviceComponent.CASE))
        assertEquals(Result.INCOMPLETE, compare(parts = expected.mapValues { entries.first().part }))
        val case = entries.last()
        for (changed in listOf(
            case.copy(role = DeviceComponent.HEADSET), case.copy(role = DeviceComponent.LEFT),
            case.copy(member = Ref()), case.copy(member = saved.id), case.copy(member = entries.first().member),
            case.copy(part = entries.first().part), case.copy(part = Ref()),
        )) {
            val rows = entries.take(2) + changed
            assertEquals(Result.CONFLICT, compare(group = fetched.copy(entries = rows)))
            assertEquals(Result.CONFLICT, compare(receipt = saved.copy(entries = rows)))
        }
    }

    @Test fun checksEveryMemberBacklinkAndRole() {
        for (record in records) {
            val others = records - record
            for (missing in listOf(record.copy(role = null), record.copy(group = null))) {
                assertEquals(Result.INCOMPLETE, compare(members = others + missing))
            }
            for (changed in listOf(
                record.copy(group = Ref()), record.copy(id = Ref()), record.copy(role = others.first().role),
                others.first(),
            )) assertEquals(Result.CONFLICT, compare(members = others + changed))
        }
    }
}
