/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import java.nio.ByteBuffer
import java.nio.ByteOrder
import kotlinx.serialization.cbor.Cbor
import kotlinx.serialization.decodeFromByteArray
import kotlinx.serialization.encodeToByteArray
import me.kavishdevar.librepods.core.bluetooth.att.SpeakerCheckOutcome
import me.kavishdevar.librepods.core.bluetooth.att.types.HearingSelfCheckBaseline
import me.kavishdevar.librepods.core.bluetooth.att.types.SpeakerReading
import me.kavishdevar.librepods.core.bluetooth.att.types.parseSavedHearingDiagnostics
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder

class SpeakerCheckStoreTest {
    @get:Rule val folder = TemporaryFolder()
    private val now = 1_800_000_000_000L
    private val pair = "a".repeat(64)
    private val baseline = HearingSelfCheckBaseline(10uL, 11uL)
    private val empty = SpeakerChecks()

    private fun store(key: String = pair) = SpeakerCheckStore(folder.root, key)

    private fun saved(left: Long, right: Long, leftScore: Int = 0, rightScore: Int = 87) =
        requireNotNull(parseSavedHearingDiagnostics(
            ByteBuffer.allocate(71).order(ByteOrder.LITTLE_ENDIAN).put(8)
                .putLong(left).putLong(right).putInt(0).putInt((1 shl 9) or 1)
                .put(leftScore.toByte()).put(rightScore.toByte()).array(), 0x2027))

    private fun SpeakerChecks.accepted() = copy(pending = requireNotNull(pending).copy(accepted = true))

    private fun persist(before: SpeakerChecks, next: SpeakerChecks): SpeakerChecks {
        assertTrue(store().change(before, next))
        return store().read().also { assertEquals(next, it) }
    }

    @Test fun reconnectKeepsRequestAndZeroScoreAndRequiresExplicitSecondRun() {
        val requested = persist(empty, empty.begin(baseline, now))
        assertEquals(SpeakerRequest(baseline, now), requested.pending)
        assertTrue(store().resolve(requested, SpeakerCheckOutcome.ACCEPTED))
        val accepted = store().read()
        assertEquals(requested.accepted(), accepted)
        assertThrows(IllegalStateException::class.java) { accepted.begin(baseline, now) }
        val first = persist(accepted, accepted.observe(saved(20, 21, rightScore = 255), now + 30_000))
        val expected = SpeakerPass(HearingSelfCheckBaseline(20uL, 21uL),
            SpeakerReading(0, false), SpeakerReading(null, true))
        assertEquals(SpeakerChecks(first = expected, firstBaseline = baseline), first)

        val later = saved(30, 31, 100, 0)
        assertEquals(first, first.observe(later, now + 40_000))
        val repeat = persist(first, first.begin(expected.dates, now + 50_000).accepted())
        val result = persist(repeat, repeat.observe(later, now + 80_000))
        assertEquals(expected, result.first)
        assertEquals(SpeakerPass(HearingSelfCheckBaseline(30uL, 31uL),
            SpeakerReading(100, false), SpeakerReading(0, true)), result.second)
        assertNull(result.pending)
        assertThrows(IllegalStateException::class.java) { result.begin(baseline, now + 90_000) }
    }

    @Test fun definiteRefusalReleasesOnlyTheCurrentRequestAndPreservesTheFirstReading() {
        val first = empty.begin(baseline, now).accepted().observe(saved(20, 21), now + 10_000)
        for (prior in listOf(empty, first)) {
            if (prior != empty) persist(empty, prior)
            for (outcome in listOf(SpeakerCheckOutcome.NOT_SENT, SpeakerCheckOutcome.REJECTED)) {
                val request = persist(prior, prior.begin(prior.first?.dates ?: baseline, now + 20_000))
                assertTrue(store().resolve(request, outcome))
                assertEquals(prior, store().read())
            }
        }
    }

    @Test fun lateResolutionCannotReplaceANewerAttemptOrItsResults() {
        val old = persist(empty, empty.begin(baseline, now))
        persist(old, empty)
        val replacement = persist(empty, empty.begin(baseline, now + 1))
        for (outcome in SpeakerCheckOutcome.entries) assertFalse(store().resolve(old, outcome))
        val partial = persist(replacement, replacement.observe(saved(20, 11), now + 10_000))
        for (outcome in SpeakerCheckOutcome.entries) assertFalse(store().resolve(replacement, outcome))
        assertEquals(partial, store().read())
    }

    @Test fun staleReconnectCannotReplaceOrClearANewerRequest() {
        val stale = store()
        val snapshot = persist(empty, empty.begin(baseline, now).accepted())
        assertEquals(snapshot, stale.read())
        val latest = persist(snapshot, snapshot.observe(saved(20, 11), now + 15_000))
        assertFalse(stale.change(snapshot, empty))
        assertFalse(stale.change(snapshot, snapshot.observe(saved(30, 31), now + 20_000)))
        assertEquals(latest, store().read())
    }

    @Test fun clearOnlyAffectsTheSelectedPair() {
        val other = "b".repeat(64)
        val request = persist(empty, empty.begin(baseline, now).accepted())
        assertEquals(empty, store(other).read())
        val otherState = empty.begin(baseline, now + 1).accepted().observe(saved(40, 41), now + 100)
        assertTrue(store(other).change(empty, otherState))
        assertEquals(request, store().read())
        persist(request, empty)
        assertEquals(otherState, store(other).read())
        assertThrows(IllegalArgumentException::class.java) { store("../other") }
    }

    @Test fun unreadableComparisonCanBeClearedButCannotDeleteANewerOne() {
        val request = persist(empty, empty.begin(baseline, now))
        val file = folder.root.listFiles()!!.single()
        val valid = file.readBytes()
        file.writeText("bad")
        val error = assertThrows(SpeakerCheckStore.Unreadable::class.java) { store().read() }
        file.writeBytes(valid)
        assertFalse(store().clearUnreadable(error))
        assertEquals(request, store().read())
        file.writeText("bad")
        assertTrue(store().clearUnreadable(error))
        assertEquals(empty, store().read())
    }

    @Test fun renamedFileCannotSupplyOrOverwriteAnotherPairsChecks() {
        val other = "b".repeat(64)
        val pending = persist(empty, empty.begin(baseline, now))
        val original = folder.root.listFiles()!!.single()
        val swapped = original.copyTo(folder.root.resolve(original.name.replace(pair, other)))
        assertThrows(IllegalStateException::class.java) { store(other).read() }
        assertThrows(IllegalStateException::class.java) { store(other).change(pending, empty) }
        assertArrayEquals(original.readBytes(), swapped.readBytes())
        assertEquals(pending, store().read())
    }

    @Test fun freshDatesCannotStandInForAMissingRequestAcknowledgement() {
        val unconfirmed = persist(empty, empty.begin(baseline, now))
        assertTrue(store().resolve(unconfirmed, SpeakerCheckOutcome.UNCONFIRMED))
        assertEquals(unconfirmed, store().read())
        assertThrows(IllegalStateException::class.java) { store().read().begin(baseline, now + 1) }
        val partial = persist(unconfirmed, unconfirmed.observe(saved(20, 11), now + 10_000))
        assertEquals(false, partial.pending?.partial?.requestConfirmed)
        val complete = persist(partial, partial.observe(saved(20, 21), now + 20_000))
        assertEquals(false, complete.first?.requestConfirmed)
        assertNull(complete.pending)
        assertFalse(store().change(unconfirmed, unconfirmed.accepted()))
        assertEquals(complete, store().read())
    }

    @Test fun expiryUsesTheOriginalRequestTimeAcrossReopensAndPartialReads() {
        val active = persist(empty, empty.begin(baseline, now).accepted())
        val complete = saved(20, 21)
        assertEquals(active, active.observe(complete, now - 1))
        val partial = persist(active, active.observe(saved(20, 11), now + 599_999))
        assertNotNull(partial.observe(complete, now + 600_000).first)
        assertEquals(partial, partial.observe(complete, now + 600_001))
    }

    @Test fun disjointReadsNeverProduceACompletePair() {
        val active = persist(empty, empty.begin(baseline, now).accepted())
        val left = persist(active, active.observe(saved(20, 11), now + 10_000))
        assertEquals(SpeakerReading(0, false), left.pending?.partial?.left)
        assertNull(left.pending?.partial?.right)
        val right = persist(left, left.observe(saved(10, 21), now + 20_000))
        assertNull(right.first)
        assertNull(right.pending?.partial?.left)
        assertEquals(SpeakerReading(87, true), right.pending?.partial?.right)
        val kept = persist(right, right.keepPartial())
        assertEquals(right.pending?.partial, kept.first)
        assertNull(kept.pending)
        assertEquals(kept, kept.observe(saved(20, 21), now + 30_000))
        val repeat = persist(kept, kept.begin(requireNotNull(kept.first).dates, now + 40_000).accepted())
        val replay = persist(repeat, repeat.observe(saved(20, 31), now + 50_000))
        assertNull(replay.second)
        assertNull(replay.pending?.partial?.left)
        assertEquals(SpeakerReading(87, true), replay.pending?.partial?.right)
        assertNotNull(replay.observe(saved(30, 31), now + 60_000).second)
    }

    @Test fun firstCheckCanCompleteAfterAPartialButItsEarlierDatesCannotCountOnTheSecondCheck() {
        val active = empty.begin(baseline, now).accepted()
        val partial = persist(empty, active.observe(saved(10, 21), now + 10_000))
        val first = persist(partial, partial.observe(saved(20, 22), now + 20_000))
        val repeat = persist(first, first.begin(requireNotNull(first.first).dates, now + 30_000).accepted())
        val replay = repeat.observe(saved(30, 21), now + 40_000)
        assertNull(replay.second)
        assertNull(replay.pending?.partial?.right)
        assertEquals(SpeakerReading(0, false), replay.pending?.partial?.left)
        // A known date on the opposite physical ear does not invalidate a reading.
        assertNotNull(replay.observe(saved(21, 20), now + 50_000).second)
    }

    @Test fun originalCborWithoutInitialDatesCanStillCompleteAComparison() {
        val first = SpeakerPass(baseline, SpeakerReading(0, false), SpeakerReading(87, true))
        // The original CBOR map omitted both null fields after the first check.
        val legacy = Cbor.encodeToByteArray(mapOf("first" to first))
        val restored = Cbor.decodeFromByteArray<SpeakerChecks>(legacy)
        assertEquals(SpeakerChecks(first), restored)
        val repeat = persist(empty, restored.begin(baseline, now).accepted())
        assertNotNull(persist(repeat, repeat.observe(saved(20, 21), now + 10_000)).second)
    }

    @Test fun secondCheckRejectsDatesFromBeforeTheFirstRunAfterReconnect() {
        val active = persist(empty, empty.begin(baseline, now).accepted())
        val first = persist(active, active.observe(saved(20, 21), now + 10_000))
        val repeat = persist(first, first.begin(requireNotNull(first.first).dates, now + 20_000).accepted())
        assertEquals(repeat, repeat.observe(saved(10, 11, 100, 0), now + 30_000))
        val right = repeat.observe(saved(10, 31), now + 40_000)
        assertNull(right.pending?.partial?.left)
        assertNotNull(right.pending?.partial?.right)
        val left = repeat.observe(saved(30, 11), now + 50_000)
        assertNotNull(left.pending?.partial?.left)
        assertNull(left.pending?.partial?.right)
        // A date can move backwards without repeating a previously seen date.
        assertNotNull(repeat.observe(saved(8, 9), now + 60_000).second)
    }

    @Test fun secondCheckRejectsReplayedDatesEvenIfItsOwnBaselineDiffers() {
        val first = empty.begin(baseline, now).accepted().observe(saved(20, 21), now + 10_000)
        val repeat = first.begin(HearingSelfCheckBaseline(24uL, 25uL), now + 20_000).accepted()
        assertEquals(repeat, repeat.observe(saved(20, 21, 100, 0), now + 30_000))
        val partial = repeat.observe(saved(20, 31), now + 40_000)
        assertNull(partial.second)
        assertNull(partial.pending?.partial?.left)
        assertNotNull(partial.pending?.partial?.right)
        val opposite = partial.observe(saved(30, 21), now + 50_000)
        assertNull(opposite.second)
        assertNotNull(opposite.pending?.partial?.left)
        assertNull(opposite.pending?.partial?.right)
        val complete = opposite.observe(saved(30, 31, 32, 33), now + 60_000)
        assertEquals(first.first, complete.first)
        assertEquals(SpeakerReading(32, false), complete.second?.left)
        assertEquals(SpeakerReading(33, true), complete.second?.right)
    }
}
