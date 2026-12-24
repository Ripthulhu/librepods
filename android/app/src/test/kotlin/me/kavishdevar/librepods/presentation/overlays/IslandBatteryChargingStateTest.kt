/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.overlays

import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.Battery
import me.kavishdevar.librepods.core.devices.BatteryComponent
import me.kavishdevar.librepods.core.devices.BatteryStatus
import me.kavishdevar.librepods.presentation.utils.chargingStateLabel
import org.junit.Assert.*
import org.junit.Test

class IslandBatteryChargingStateTest {
    @Test fun liveManagedStatesKeepDistinctAccessibleLabelsAndBooleanReportsRemainOrdinaryCharging() {
        val now = 200_000L
        val ordinary = Battery(BatteryComponent.CASE, 61, BatteryStatus.CHARGING, now - 1_000)
        val cells = islandBatteryCells(AirPodsModel.AIRPODS_PRO_3, setOf(
            Battery(BatteryComponent.LEFT, 84, BatteryStatus.OPTIMIZED_CHARGING, now - 1_000, rawAacpStatus = 5),
            Battery(BatteryComponent.RIGHT, 79, BatteryStatus.OPTIMIZED_BATTERY_CHARGING, now - 1_000, rawAacpStatus = 6),
            ordinary,
        ), now, connected = true)
        assertTrue(cells.all { it.live && it.charging })
        assertEquals(R.string.battery_charging_dynamic_active, cells[0].chargingStatus?.chargingStateLabel())
        assertEquals(R.string.battery_charging_optimized_active, cells[1].chargingStatus?.chargingStateLabel())
        assertEquals(R.string.battery_health_charge_charging, cells[2].chargingStatus?.chargingStateLabel())
        assertNull(ordinary.rawAacpStatus)
    }

    @Test fun staleUnknownOrAbsentReportsCannotAdvertiseManagedCharging() {
        val now = 200_000L
        val cells = islandBatteryCells(AirPodsModel.AIRPODS_PRO_3, setOf(
            Battery(BatteryComponent.LEFT, 84, BatteryStatus.OPTIMIZED_CHARGING, now - 90_000, rawAacpStatus = 5),
            Battery(BatteryComponent.RIGHT, 100, BatteryStatus.UNKNOWN, now - 1_000, rawAacpStatus = 0),
            Battery(BatteryComponent.CASE, 79, BatteryStatus.OPTIMIZED_BATTERY_CHARGING, now - 1_000,
                present = false, rawAacpStatus = 6),
        ), now)
        assertTrue(cells.none { it.charging })
        assertTrue(cells.all { it.chargingStatus == null })
        assertEquals(84, cells[0].level)
        assertFalse(cells[0].live)
        assertNull(cells[1].level)
        assertEquals(79, cells[2].level)
        assertNull(BatteryStatus.UNKNOWN.chargingStateLabel())
        assertNull(BatteryStatus.DISCONNECTED.chargingStateLabel())
        assertNull(BatteryStatus.NOT_CHARGING.chargingStateLabel())
    }
}
