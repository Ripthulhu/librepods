/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.findmy

import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Entry
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Member
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Result
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.State
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Status
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.DeviceComponent
import me.kavishdevar.librepods.core.devices.DeviceComponent.CASE
import me.kavishdevar.librepods.core.devices.DeviceComponent.LEFT
import me.kavishdevar.librepods.core.devices.DeviceComponent.RIGHT
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FindMyRegistrationTest {
    private val info = AppleMetadata(
        model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3063",
        leftSerialNumber = "LEFT01", rightSerialNumber = "RIGHT02", serialNumber = "CASE03",
    )
    private val group = "e77de6f1-0ef7-41e6-b53f-aa1248be0000"
    private val ids = (1..4).map { group.dropLast(1) + it }
    private val entries = listOf(
        Entry(LEFT, "LEFT01", State.PAIRED, ids[0]),
        Entry(RIGHT, "RIGHT02", State.PAIRED, ids[1]),
        Entry(CASE, "CASE03", State.PAIRED, ids[2]),
    )
    private val members = ids.take(3).map { Member(it.uppercase(), group.uppercase()) }

    private fun compare(
        live: AppleMetadata = info,
        groupId: String = group,
        rows: List<Entry> = entries,
        records: List<Member> = members,
    ) = FindMyRegistration.compare(live, groupId, rows, records)

    private fun checkCase(result: Result, status: Status) {
        assertFalse(result.consistent)
        assertEquals(mapOf(LEFT to Status.MATCH, RIGHT to Status.MATCH, CASE to status), result.parts)
    }

    private fun ambiguous(result: Result) {
        assertFalse(result.consistent)
        assertEquals(setOf(LEFT, RIGHT, CASE), result.parts.keys)
        assertEquals(setOf(Status.CONFLICT), result.parts.values.toSet())
    }

    @Test fun oneExistingOwnerSnapshotNeedsNoReceiptAndRecordOrderDoesNotAssignSides() {
        for (model in listOf("A3063", "A3064", "A3065")) {
            val result = compare(info.copy(modelNumber = model), rows = entries.reversed(),
                records = members.reversed())
            assertTrue(result.consistent)
            assertEquals(mapOf(LEFT to Status.MATCH, RIGHT to Status.MATCH, CASE to Status.MATCH), result.parts)
        }
    }

    @Test fun checksModelAndAllThreeReportedSerialFields() {
        for (unsupported in listOf(info.copy(model = AirPodsModel.UNKNOWN), info.copy(modelNumber = "A3048"))) {
            val result = compare(unsupported)
            assertFalse(result.consistent)
            assertEquals(setOf(Status.UNKNOWN), result.parts.values.toSet())
        }
        checkCase(compare(info.copy(serialNumber = "")), Status.MISSING)
        checkCase(compare(info.copy(serialNumber = "REPLACED")), Status.CONFLICT)
        for (live in listOf(info.copy(leftSerialNumber = ""), info.copy(rightSerialNumber = ""))) {
            val result = compare(live)
            assertFalse(result.consistent)
            assertEquals(1, result.parts.values.count { it == Status.MISSING })
        }
        ambiguous(compare(info.copy(serialNumber = "LEFT01")))
        checkCase(compare(info.copy(serialNumber = "case03")), Status.CONFLICT)
        val swapped = compare(info.copy(leftSerialNumber = "RIGHT02", rightSerialNumber = "LEFT01"))
        assertFalse(swapped.consistent)
        assertEquals(mapOf(LEFT to Status.CONFLICT, RIGHT to Status.CONFLICT, CASE to Status.MATCH), swapped.parts)
    }

    @Test fun emptyOrPartialInputsNeverConfirmAnExistingGroup() {
        for (rowMask in 0..7) for (recordMask in 0..7) {
            val rows = entries.filterIndexed { i, _ -> rowMask and (1 shl i) != 0 }
            val records = members.filterIndexed { i, _ -> recordMask and (1 shl i) != 0 }
            val result = compare(rows = rows, records = records)
            assertEquals(rowMask == 7 && recordMask == 7, result.consistent)
            for ((i, entry) in entries.withIndex()) {
                val expected = if (entry in rows && members[i] in records) Status.MATCH else Status.MISSING
                assertEquals(expected, result.parts[entry.role])
            }
        }
    }

    @Test fun stateAndMissingLinksRemainSeparateFromContradictions() {
        for ((state, status) in listOf(
            State.UNPAIRED to Status.UNPAIRED, State.UNKNOWN to Status.UNKNOWN,
            State.LOCKED to Status.LOCKED, State.PAIRED to Status.MISSING,
        )) {
            val rows = entries.take(2) + Entry(CASE, "CASE03", state, null)
            checkCase(compare(rows = rows, records = members.take(2)), status)
        }
        checkCase(compare(records = members.take(2) + Member(ids[2], null)), Status.MISSING)
        checkCase(compare(records = members.take(2) + Member(ids[2], ids[3])), Status.CONFLICT)
        checkCase(compare(records = members.take(2) + Member(ids[3], group)), Status.CONFLICT)
    }

    @Test fun rejectsDuplicateRolesSerialsRecordNamesAndUnrelatedExtras() {
        for (last in listOf(
            Entry(DeviceComponent.HEADSET, "CASE03", State.PAIRED, ids[2]),
            Entry(LEFT, "CASE03", State.PAIRED, ids[2]),
            Entry(CASE, "LEFT01", State.PAIRED, ids[2]),
            Entry(CASE, "CASE03", State.PAIRED, ids[0].uppercase()),
            Entry(CASE, "CASE03", State.PAIRED, group.uppercase()),
        )) ambiguous(compare(rows = entries.take(2) + last))
        ambiguous(compare(records = members.take(2) + Member(ids[0], group)))
        ambiguous(compare(records = members.take(2) + Member(group, group)))
        ambiguous(compare(records = members + Member(ids[3], group)))
        ambiguous(compare(rows = entries + entries.first()))
    }

    @Test fun rejectsMalformedIdentifiersEvenIfBothSidesRepeatTheSameValue() {
        val nil = "00000000-0000-0000-0000-000000000000"
        for (id in listOf("", "1-2-3-4-5", nil, "$group ", group.replace('a', 'g'))) {
            ambiguous(compare(groupId = id, records = members.map { Member(it.id, id) }))
            ambiguous(compare(
                rows = entries.take(2) + Entry(CASE, "CASE03", State.PAIRED, id),
                records = members.take(2) + Member(id, group),
            ))
        }
        for (serial in listOf("", " ", "CASE03 ", "CASE03\u0000", "A".repeat(21), "CAſE03")) {
            val rows = entries.take(2) + Entry(CASE, serial, State.PAIRED, ids[2])
            checkCase(compare(info.copy(serialNumber = serial), rows = rows), Status.MISSING)
        }
    }

    @Test fun diagnosticsNeverPrintIdentifiers() {
        val result = compare()
        val rendered = listOf(entries, members, result, result.parts).joinToString()
        for (identifier in ids + group + entries.map { it.serial }) {
            assertFalse(rendered.contains(identifier, ignoreCase = true))
        }
    }
}
