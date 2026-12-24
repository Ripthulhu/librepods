/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.hearing

import kotlin.math.asinh

/**
 * Offline model of the intermediate rows emitted by HearingTest 24A446 at 0x2809e647c.
 * The caller supplies one ear's crossings in matrix order and explicit interference flags.
 * SPL0 alone cannot supply those flags. Mapping these rows to final bounds is a separate step.
 */
internal object IPhoneInterferenceReference {
    fun coordinate(hz: Double): Double {
        require(hz.isFinite() && hz > 0)
        return 6 * asinh(hz / 600)
    }

    data class Point(val u: Double, val level: Double) {
        init {
            require(u.isFinite() && u > 0 && level.isFinite())
        }
    }

    data class Trial(val point: Point, val heard: Boolean, val interference: Boolean)

    fun select(
        crossings: List<Point>,
        trials: List<Trial>,
        minimum: Double = -10.0,
        maximum: Double = 85.0,
    ): List<Point> = buildList {
        require(minimum.isFinite() && maximum.isFinite() && minimum < maximum)
        var carry = false
        for ((u, crossing) in crossings) {
            val level = crossing.coerceIn(minimum, maximum)
            // Separate Float64 multiply and add. The adaptive planner uses different widths.
            val width = -0.07256762 * u + 2.530248
            require(width > 0)
            val nearby = trials.filter {
                it.point.u in (u - width)..(u + width) &&
                    it.point.level in (level - 12.5)..(level + 12.5)
            }
            when {
                nearby.any { it.interference } -> {
                    add(Point(u, level))
                    carry = true
                }
                nearby.isEmpty() -> if (carry) add(Point(u, level))
                nearby.size >= 4 && nearby.any { it.heard } && nearby.any { !it.heard } -> carry = false
            }
        }
    }
}
