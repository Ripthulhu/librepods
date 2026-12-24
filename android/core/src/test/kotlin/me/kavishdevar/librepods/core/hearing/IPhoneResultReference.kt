/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.hearing

import me.kavishdevar.librepods.core.hearing.IPhoneInterferenceReference.coordinate

/**
 * Offline 24A446 result handling. The estimator's sorted grid, selected coordinates and
 * the final thresholds are separate inputs. No microphone codes or fitting writes here.
 */
internal object IPhoneResultReference {
    val frequencies = listOf(250, 500, 1000, 2000, 3000, 4000, 6000, 8000)

    // 0x2809db09c and 0x2809db544. Match the exact model coordinate, interpolate the
    // indicator in that coordinate system, and compare with exactly one.
    fun project(grid: List<Double>, selected: Collection<Double>): Map<Int, Boolean> {
        require(grid.size in 2..4096 && selected.size <= 4096)
        require(grid.all { it.isFinite() } && selected.all { it.isFinite() })
        require(grid.zipWithNext().all { (a, b) -> a <= b })
        val mask = grid.map { u -> if (selected.any { it == u }) 1.0 else 0.0 }
        return frequencies.associateWith { hz ->
            val u = coordinate(hz.toDouble())
            val i = grid.indexOfFirst { it >= u }.let { if (it < 0) grid.lastIndex else it }
            if (i == 0 || grid[i] == u) mask[i] == 1.0
            else {
                val span = grid[i] - grid[i - 1]
                require(span > 0)
                mask[i - 1] + (u - grid[i - 1]) * (mask[i] - mask[i - 1]) / span == 1.0
            }
        }
    }

    enum class End { COMPLETED, LIMIT, INVALID_INPUTS, STRICT_INPUTS, NO_INPUTS }
    enum class Route { UNRESOLVED, AMBIGUOUS, INVALID_INPUTS, NO_INPUTS, ORDINARY }

    // 0x2809d74e0. An absent mask differs from a verified empty selection.
    class Ear(
        values: Map<Int, Double>, flags: Map<Int, Boolean>?, val end: End,
        minimum: Double = -10.0, maximum: Double = 85.0,
    ) {
        init {
            require(minimum.isFinite() && maximum.isFinite() && minimum < maximum)
            require(values.keys == frequencies.toSet() && values.values.all { it.isFinite() })
            require(flags == null || flags.keys == values.keys)
        }
        val lower = flags?.let {
            values.filter { (hz, level) -> level == minimum || it.getValue(hz) }
        }
        val upper = values.filterValues { it == maximum }
    }

    // Mirrors the result screen path only. Even an ordinary result may contain bounds.
    fun route(left: Ear, right: Ear): Route {
        val ears = listOf(left, right)
        return when {
            ears.any { it.lower == null } -> Route.UNRESOLVED
            ears.any { ear -> ear.lower!!.values.any { it > 20.0 } } -> Route.AMBIGUOUS
            ears.any { it.end == End.INVALID_INPUTS } -> Route.INVALID_INPUTS
            ears.any { it.end == End.NO_INPUTS } -> Route.NO_INPUTS
            else -> Route.ORDINARY
        }
    }
}
