/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import kotlin.math.abs

/**
 * Experimental Pro 3 / 9B47 pattern seen with a covered speaker outlet.
 * These are conservative comparison rules, not Apple thresholds or a component diagnosis.
 * The fit filter can rise even when the wearer hears muffled sound.
 */
internal enum class MeshEvent { CHECK_LEFT, CHECK_RIGHT, RETURNED_LEFT, RETURNED_RIGHT }

private val upperBins = 12..19 // approximately 750–1187.5 Hz
private const val STABLE_DB = 3f
private const val RISE_DB = 6f
private const val MIN_RISING_BINS = 6

private fun SealEntry.usableForMesh(): Boolean {
    if (left.score < 0f || right.score < 0f) return false
    return upperBins.all { left.powers[it] > 0f && right.powers[it] > 0f }
}

private data class EarShift(val upper: List<Float>, val sealShift: Float) {
    val stableUpper get() = upper.all { abs(it) <= STABLE_DB }
    val stableSeal get() = abs(sealShift) <= STABLE_DB
}

private fun SealReading.shiftFrom(base: SealReading): EarShift {
    val changes = changesFrom(base)
    // changesFrom excludes DC. usableForMesh checked the powers on both sides.
    return EarShift(upperBins.map { checkNotNull(changes[it - 1]) }, score - base.score)
}

private fun SealEntry.agreesWith(base: SealEntry): Boolean {
    val l = left.shiftFrom(base.left)
    val r = right.shiftFrom(base.right)
    return l.stableUpper && r.stableUpper && l.stableSeal && r.stableSeal
}

private enum class Response {
    RISE, STABLE, BAND_ONLY, OTHER;

    val bandNearReference get() = this == STABLE || this == BAND_ONLY
}

/** Require the same bins to rise against both references, with no large seal change. */
private fun SealReading.response(first: SealReading, second: SealReading): Response {
    val a = shiftFrom(first)
    val b = shiftFrom(second)
    val sealStable = a.stableSeal && b.stableSeal
    if (a.stableUpper && b.stableUpper) return if (sealStable) Response.STABLE else Response.BAND_ONLY
    if (!sealStable) return Response.OTHER
    val rising = a.upper.indices.count { a.upper[it] >= RISE_DB && b.upper[it] >= RISE_DB }
    return if (rising >= MIN_RISING_BINS) Response.RISE else Response.OTHER
}

private class MeshReference(private val first: SealEntry, private val second: SealEntry) {
    // A return describes the measured band only. It cannot certify a clear outlet.
    private var pendingReturn: MeshEvent? = null

    fun compare(sample: SealEntry): MeshEvent? {
        val l = sample.left.response(first.left, second.left)
        val r = sample.right.response(first.right, second.right)
        return when {
            l == Response.RISE && r == Response.STABLE -> {
                pendingReturn = MeshEvent.RETURNED_LEFT
                MeshEvent.CHECK_LEFT
            }
            r == Response.RISE && l == Response.STABLE -> {
                pendingReturn = MeshEvent.RETURNED_RIGHT
                MeshEvent.CHECK_RIGHT
            }
            l.bandNearReference && r.bandNearReference ->
                pendingReturn.also { pendingReturn = null }
            else -> null
        }
    }
}

/** Fold the retained tests in order. Dropping an old reference can change the available hints. */
internal fun List<SealEntry>.meshEvents(): Map<Int, MeshEvent> = buildMap {
    val eligible = distinctSizedFits().filter { it.value.usableForMesh() }
    for (group in eligible.groupBy { it.value.sizes }.values) {
        val pair = group.zipWithNext().firstOrNull { (a, b) -> b.value.agreesWith(a.value) } ?: continue
        val reference = MeshReference(pair.first.value, pair.second.value)
        for ((index, sample) in group) {
            if (index <= pair.second.index) continue
            reference.compare(sample)?.let { put(index, it) }
        }
    }
}
