/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.overlays

import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.Battery
import me.kavishdevar.librepods.core.devices.BatteryComponent
import me.kavishdevar.librepods.core.devices.BatteryStatus
import me.kavishdevar.librepods.core.devices.currentForDisplay

internal data class IslandBatteryCell(val component: BatteryComponent, val level: Int?, val live: Boolean,
    val charging: Boolean, val ageSeconds: Long?, val chargingStatus: BatteryStatus? = null) {
    val displayLevel: Int? get() = level?.takeIf { live }
}

internal fun islandBatteryCells(model: AirPodsModel, batteries: Set<Battery>, now: Long,
    connected: Boolean = false): List<IslandBatteryCell> {
    val components = if (model in setOf(AirPodsModel.AIRPODS_MAX_LIGHTNING, AirPodsModel.AIRPODS_MAX_USBC, AirPodsModel.AIRPODS_MAX_2))
        listOf(BatteryComponent.HEADSET) else listOf(BatteryComponent.LEFT, BatteryComponent.RIGHT, BatteryComponent.CASE)
    return components.map { component ->
        val battery = batteries.singleOrNull { it.component == component }?.takeIf {
            it.status != BatteryStatus.UNKNOWN && it.level in 0..100 && it.observedAt?.let { time -> time in 0..now } == true
        }
        val current = battery?.currentForDisplay(connected, now) == true
        // A recently silent case keeps its percentage, never the charging bolt or an old session.
        val caseGrace = component == BatteryComponent.CASE && battery?.rawAacpStatus == null &&
            battery?.copy(present = true)?.isLive(now) == true
        val charging = battery?.takeIf { current && it.isLive(now) }?.status?.takeIf { it.isChargingOrManaged }
        IslandBatteryCell(component, battery?.level, current || caseGrace, charging != null,
            battery?.observedAt?.let { (now - it) / 1000 }, charging)
    }
}
