/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.utils

import androidx.annotation.StringRes
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.devices.BatteryStatus

/** Preserve the distinction between the device's DEOC (5) and OBC (6) reports. */
@StringRes
internal fun BatteryStatus.chargingStateLabel(): Int? = when (this) {
    BatteryStatus.CHARGING -> R.string.battery_health_charge_charging
    BatteryStatus.OPTIMIZED_CHARGING -> R.string.battery_charging_dynamic_active
    BatteryStatus.OPTIMIZED_BATTERY_CHARGING -> R.string.battery_charging_optimized_active
    BatteryStatus.UNKNOWN, BatteryStatus.NOT_CHARGING, BatteryStatus.DISCONNECTED -> null
}
