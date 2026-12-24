/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import java.io.File
import java.nio.file.Files
import java.nio.file.NoSuchFileException
import java.nio.file.StandardCopyOption
import kotlinx.serialization.Serializable
import kotlinx.serialization.cbor.Cbor
import kotlinx.serialization.decodeFromByteArray
import kotlinx.serialization.encodeToByteArray
import me.kavishdevar.librepods.core.bluetooth.att.SpeakerCheckOutcome
import me.kavishdevar.librepods.core.bluetooth.att.types.HearingSelfCheckBaseline
import me.kavishdevar.librepods.core.bluetooth.att.types.SavedHearingDiagnostics
import me.kavishdevar.librepods.core.bluetooth.att.types.SpeakerReading
import me.kavishdevar.librepods.core.bluetooth.att.types.freshSpeakerEar

@Serializable
internal data class SpeakerPass(
    val dates: HearingSelfCheckBaseline,
    val left: SpeakerReading?,
    val right: SpeakerReading?,
    val requestConfirmed: Boolean = true,
) {
    init {
        require(left != null || right != null)
        require(listOfNotNull(left?.score, right?.score).all { it in 0..100 })
    }
}

@Serializable
internal data class SpeakerRequest(
    val before: HearingSelfCheckBaseline,
    val started: Long,
    val accepted: Boolean = false,
    val partial: SpeakerPass? = null,
) {
    // Limit attribution to this comparison. The buds' own dates can use a different clock.
    fun remainingMillis(now: Long): Long {
        val age = now - started
        return if (age in 0L..600_000L) 600_001L - age else 0L
    }
    fun current(now: Long) = remainingMillis(now) > 0
}

@Serializable
internal data class SpeakerChecks(
    val first: SpeakerPass? = null,
    val second: SpeakerPass? = null,
    val pending: SpeakerRequest? = null,
    // Older files retained only the first result, not the dates it replaced.
    private val firstBaseline: HearingSelfCheckBaseline? = null,
    private val firstPartialDates: Set<HearingSelfCheckBaseline> = emptySet(),
) {
    init { require(second == null || first != null && pending == null) }

    fun begin(before: HearingSelfCheckBaseline, now: Long): SpeakerChecks {
        check(pending == null && second == null)
        return copy(pending = SpeakerRequest(before, now))
    }

    private fun finish(result: SpeakerPass) = if (first == null) {
        copy(first = result, firstBaseline = pending?.before, pending = null)
    } else SpeakerChecks(first, result)

    fun keepPartial() = finish(requireNotNull(pending?.partial))

    // A peer cache can replay any snapshot from the first check, including a discarded side.
    private fun seenInFirstCheck(matches: (HearingSelfCheckBaseline) -> Boolean) = first != null &&
        (matches(first.dates) || firstBaseline?.let(matches) == true || firstPartialDates.any(matches))

    fun observe(record: SavedHearingDiagnostics, now: Long): SpeakerChecks {
        val request = pending ?: return this
        if (!request.current(now)) return this
        val dates = HearingSelfCheckBaseline(record.left.timestamp, record.right.timestamp)
        val left = freshSpeakerEar(request.before.left, record.left, record.rawAnc.getOrNull(0))
            ?.takeUnless { seenInFirstCheck { previous -> previous.left == dates.left } }
        val right = freshSpeakerEar(request.before.right, record.right, record.rawAnc.getOrNull(1))
            ?.takeUnless { seenInFirstCheck { previous -> previous.right == dates.right } }
        if (left == null && right == null) return this
        val result = SpeakerPass(dates, left, right, request.accepted)
        // Record the dates before replacing a partial, including one saved by an older build.
        val prior = request.partial?.dates
        val updated = if (first == null && prior != null && prior != dates)
            copy(firstPartialDates = firstPartialDates + prior) else this
        if (left != null && right != null) return updated.finish(result)
        // Never stitch together disjoint snapshots to claim two fresh ears.
        return updated.copy(pending = request.copy(partial = result))
    }
}

/** Only an explicit UI action starts a request. Persist the dates before the one-shot write. */
internal class SpeakerCheckStore(directory: File, private val pair: String) {
    class Unreadable internal constructor(internal val snapshot: ByteArray, cause: Exception) :
        IllegalArgumentException("Invalid speaker comparison", cause)

    @Serializable
    private data class Saved(val owner: String, val checks: SpeakerChecks)
    init { require(pair.matches(Regex("[0-9a-f]{64}"))) }
    private val file = File(directory, "speaker-9b47-v1-$pair.cbor").toPath()

    fun read(): SpeakerChecks = synchronized(lock) {
        try {
            val bytes = Files.readAllBytes(file)
            val saved = try {
                Cbor.decodeFromByteArray<Saved>(bytes)
            } catch (error: IllegalArgumentException) {
                throw Unreadable(bytes, error)
            }
            check(saved.owner == pair)
            saved.checks
        } catch (expected: NoSuchFileException) {
            SpeakerChecks()
        }
    }

    // Reset only the unreadable file the user saw. Never discard a replacement or a failed IO read.
    fun clearUnreadable(error: Unreadable) = synchronized(lock) {
        if (error.snapshot.contentEquals(Files.readAllBytes(file))) Files.deleteIfExists(file) else false
    }

    /** A late reply cannot erase a reading or resolve a replacement request. */
    fun resolve(pendingChecks: SpeakerChecks, outcome: SpeakerCheckOutcome): Boolean {
        val request = requireNotNull(pendingChecks.pending)
        require(!request.accepted && request.partial == null)
        val next = when (outcome) {
            SpeakerCheckOutcome.NOT_SENT, SpeakerCheckOutcome.REJECTED -> pendingChecks.copy(pending = null)
            SpeakerCheckOutcome.ACCEPTED -> pendingChecks.copy(pending = request.copy(accepted = true))
            SpeakerCheckOutcome.UNCONFIRMED -> return read() == pendingChecks
        }
        return change(pendingChecks, next)
    }

    fun change(expected: SpeakerChecks, next: SpeakerChecks): Boolean = synchronized(lock) {
        if (read() != expected) return@synchronized false
        if (next == SpeakerChecks()) {
            Files.deleteIfExists(file)
        } else {
            val temp = Files.createTempFile(file.parent, "speaker-", ".tmp")
            try {
                Files.write(temp, Cbor.encodeToByteArray(Saved(pair, next)))
                Files.move(temp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
            } finally {
                Files.deleteIfExists(temp)
            }
        }
        true
    }

    private companion object { val lock = Any() }
}
