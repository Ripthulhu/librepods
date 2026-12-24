/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import me.kavishdevar.librepods.core.bluetooth.aacp.EarTipFit
import java.time.Instant
import java.time.ZoneId
import kotlin.math.log10

internal enum class TipSize { UNKNOWN, XXS, XS, S, M, L }
internal data class TipSizes(val left: TipSize = TipSize.UNKNOWN, val right: TipSize = TipSize.UNKNOWN)

internal data class SealReading(val tip: TipSize, val score: Float, val powers: List<Float>) {
    init {
        require(score.isFinite() && powers.size == 20)
        require(powers.all { it.isFinite() && it >= 0f } && (2..4).all { powers[it] > 0f })
    }

    // Bin 0 is DC. Missing powers leave holes rather than artificial dips in the plot.
    fun changesFrom(reference: SealReading): List<Float?> {
        require(tip != TipSize.UNKNOWN && reference.tip == tip)
        return (1..19).map { bin ->
            val old = reference.powers[bin]
            val now = powers[bin]
            if (old == 0f || now == 0f) null
            else (10 * (log10(now.toDouble()) - log10(old.toDouble()))).toFloat()
        }
    }
}

internal data class SealEntry(val timeMillis: Long, val left: SealReading, val right: SealReading) {
    init { require(timeMillis > 0) }

    fun reading(isLeft: Boolean) = if (isLeft) left else right

    companion object {
        fun from(result: EarTipFit.Result, tips: TipSizes, timeMillis: Long): SealEntry? {
            if (!result.confident || timeMillis <= 0) return null
            fun EarTipFit.Ear.reading(tip: TipSize): SealReading? {
                if (filterPower.size != 20) return null
                val powers = filterPower.map { if (it.isFinite() && it > 0f) it else 0f }
                if ((2..4).any { powers[it] == 0f }) return null
                return SealReading(tip, seal, powers)
            }
            return SealEntry(timeMillis, result.left.reading(tips.left) ?: return null,
                result.right.reading(tips.right) ?: return null)
        }
    }
}

internal data class SealComparison(
    val size: TipSize,
    val count: Int,
    val good: Int,
    val median: Float,
    val dailyScores: List<Float>,
    val latestTime: Long,
    val referenceTime: Long?,
    val changes: List<Float?>,
) {
    // A follow-up prompt only. A single reseat or a set of retries cannot establish a trend.
    val falling get() = dailyScores.size >= 3 && dailyScores.takeLast(3).zipWithNext().all { (a, b) -> a - b >= .01f }
}

private fun List<Float>.median(): Float {
    val sorted = sorted()
    return ((sorted[(size - 1) / 2].toDouble() + sorted[size / 2]) / 2).toFloat()
}

internal enum class LooseSide { LEFT, RIGHT }

/** Remember even unlabelled filters, so changing a label cannot make an old response new. */
internal fun List<SealEntry>.distinctSizedFits(): List<IndexedValue<SealEntry>> {
    val leftSeen = mutableSetOf<List<Float>>()
    val rightSeen = mutableSetOf<List<Float>>()
    return withIndex().filter { (_, test) ->
        val freshLeft = leftSeen.add(test.left.powers)
        val freshRight = rightSeen.add(test.right.powers)
        val labelled = test.left.tip != TipSize.UNKNOWN && test.right.tip != TipSize.UNKNOWN
        freshLeft && freshRight && labelled
    }
}

internal val SealEntry.sizes get() = TipSizes(left.tip, right.tip)

/** Only compare the latest result if both sides have new filters and known sizes. */
private fun List<SealEntry>.sameSetup(): List<SealEntry> {
    val tests = distinctSizedFits()
    if (tests.lastOrNull()?.index != lastIndex) return emptyList()
    val sizes = last().sizes
    return tests.map { it.value }.filter { it.sizes == sizes }
}

internal fun List<SealEntry>.repeatedLooseSide(): LooseSide? {
    val recent = sameSetup().takeLast(2)
    if (recent.size < 2) return null
    return when {
        recent.all { it.left.score < 0 && it.right.score >= 0 } -> LooseSide.LEFT
        recent.all { it.right.score < 0 && it.left.score >= 0 } -> LooseSide.RIGHT
        else -> null
    }
}

/** Subtract the original L/R difference. This cancels common shifts in filter power. */
internal data class SealBalance(val referenceTime: Long, val changes: List<Float?>)

internal fun List<SealEntry>.balanceChange(): SealBalance? {
    val tests = sameSetup()
    val reference = tests.dropLast(1).firstOrNull { it.left.score >= 0f && it.right.score >= 0f } ?: return null
    val left = tests.last().left.changesFrom(reference.left)
    val right = tests.last().right.changesFrom(reference.right)
    return SealBalance(reference.timeMillis, left.zip(right) { l, r ->
        if (l == null || r == null) null else l - r
    })
}

// A bud may return an earlier filter even after a tip change. Keep those tests in the
// log, but never count the same response twice, even if the second size label differs.
internal fun List<SealEntry>.compareFits(left: Boolean, zone: ZoneId = ZoneId.systemDefault()): List<SealComparison> =
    distinctBy { it.reading(left).powers }
        .filter { it.reading(left).tip != TipSize.UNKNOWN }
        .groupBy { it.reading(left).tip }.map { (size, tests) ->
            fun scores(entries: List<SealEntry>) = entries.map { it.reading(left).score }
            val values = scores(tests)
            val latest = tests.last()
            val reference = tests.dropLast(1).firstOrNull { it.reading(left).score >= 0f }
            val days = tests.groupBy { Instant.ofEpochMilli(it.timeMillis).atZone(zone).toLocalDate() }
            SealComparison(
                size, tests.size, values.count { it >= 0f }, values.median(),
                days.values.map { scores(it).median() }, latest.timeMillis, reference?.timeMillis,
                if (reference == null) emptyList() else latest.reading(left).changesFrom(reference.reading(left)),
            )
        }.sortedBy { it.size }
