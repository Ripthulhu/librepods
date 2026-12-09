/* Copyright (C) 2026 LibrePods contributors; GPL-3.0-or-later. */
package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.bluetooth.aacp.types.ControlCommandIdentifier

const val CHARGE_TO_FULL_WINDOW_HOURS = 4

/** This command generation is traced for this exact model/build, not all DEOC-capable devices. */
val AppleMetadata.supportsChargeToFull: Boolean
    get() = model == AirPodsModel.AIRPODS_PRO_3 && publicFirmware == "9B47"

enum class ChargeToFullOutcome {
    SENT, ALREADY_REQUESTED, BUSY, NOT_READY, UNSUPPORTED, CHARGE_LIMIT_NOT_ENABLED, INVALID_CLOCK, WRITE_FAILED
}

/** SENT records transport completion, not accessory acceptance or observed charging. */
data class ChargeToFullResult(
    val outcome: ChargeToFullOutcome,
    val expiresAtSeconds: Long? = null,
    /** Completed transport writes; WRITE_FAILED can have partial effects even when this is zero. */
    val packetsWritten: Int = 0,
)

/** A null result allows a request; the manager also checks the accepted socket/session at each write. */
fun chargeToFullAvailability(state: AppleState): ChargeToFullOutcome? {
    val metadata = state.liveFirmwareMetadata
    if (state.controlSession <= 0 || metadata == null) return ChargeToFullOutcome.NOT_READY
    if (!metadata.supportsChargeToFull) return ChargeToFullOutcome.UNSUPPORTED
    val control = ControlCommandIdentifier.DYNAMIC_END_OF_CHARGE
    if (control !in state.liveControlReports || control in state.requestedControls) return ChargeToFullOutcome.NOT_READY
    return when (state.controlStates[control]?.singleOrNull()) {
        1.toByte() -> null
        2.toByte() -> ChargeToFullOutcome.CHARGE_LIMIT_NOT_ENABLED
        else -> ChargeToFullOutcome.NOT_READY
    }
}
