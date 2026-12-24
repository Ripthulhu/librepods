/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.att.types

/** The optional classifier score is independent of the recorded fault and has no physical units. */
@kotlinx.serialization.Serializable
data class SpeakerReading(val score: Int?, val speakerFault: Boolean)

data class SpeakerPair(val left: SpeakerReading, val right: SpeakerReading)

/** Compare the same physical ear on a verified Pro 3 9B47 pair across an in-case check. */
fun freshSpeakerEar(before: ULong, after: SavedEarMeasurement, score: Int?): SpeakerReading? {
    // The buds' wall clock can move backwards. Measurement status 1 can reuse old flags.
    if (after.timestamp == 0uL || after.timestamp == before) return null
    if (after.measurementStatus != 0 || after.generalStatus !in 0..1) return null
    val fault = after.componentFlags?.get("speaker") ?: return null
    return SpeakerReading(score?.takeIf { it in 0..100 }, fault)
}

fun freshSpeakerCheck(before: HearingSelfCheckBaseline, after: SavedHearingDiagnostics): SpeakerPair? {
    // Bytes 25 and 26 always follow physical left/right order, even after the primary changes.
    val left = freshSpeakerEar(before.left, after.left, after.rawAnc.getOrNull(0)) ?: return null
    val right = freshSpeakerEar(before.right, after.right, after.rawAnc.getOrNull(1)) ?: return null
    return SpeakerPair(left, right)
}

fun freshSpeakerCheck(before: SavedHearingDiagnostics, after: SavedHearingDiagnostics): SpeakerPair? =
    freshSpeakerCheck(HearingSelfCheckBaseline(before.left.timestamp, before.right.timestamp), after)
