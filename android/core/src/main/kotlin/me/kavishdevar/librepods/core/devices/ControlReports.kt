package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.bluetooth.aacp.types.ControlCommandIdentifier

private fun percentage(raw: ByteArray?): Int? {
    if (raw == null || raw.size !in 1..4 || raw.drop(1).any { it != 0.toByte() }) return null
    return (raw[0].toInt() and 255).takeIf { it in 0..100 }
}

// Neither the optimistic overlay nor the previous report after a timeout is a usable answer.
val AppleState.confirmedGainSwipe: Boolean?
    get() {
        val id = ControlCommandIdentifier.HPS_GAIN_SWIPE
        if (controlSession <= 0 || gainSwipeUnconfirmed) return null
        if (id in requestedControls || id !in liveControlReports) return null
        return id.decodeBoolean(controlStates[id])
    }

internal fun normalizedControl(value: ByteArray): ByteArray =
    value.dropLastWhile { it == 0.toByte() }.toByteArray().takeIf { it.isNotEmpty() } ?: byteArrayOf(0)

internal fun AppleState.withControlReport(id: ControlCommandIdentifier, rawValue: ByteArray): AppleState {
    val value = normalizedControl(rawValue)
    // Adaptive strength can apply silently and later report a rounded value.
    val confirmsRequest = when (id) {
        ControlCommandIdentifier.HPS_GAIN_SWIPE, ControlCommandIdentifier.ALLOW_OFF_OPTION -> {
            if (id.decodeBoolean(rawValue) == null) return this
            true
        }
        ControlCommandIdentifier.AUTO_ANC_STRENGTH -> {
            if (percentage(rawValue) == null) return this
            true
        }
        // Some firmware applies Conversation Awareness silently; any fresh boolean report wins.
        ControlCommandIdentifier.CONVERSATION_DETECT_CONFIG, ControlCommandIdentifier.EAR_DETECTION_CONFIG,
        ControlCommandIdentifier.ADAPTIVE_VOLUME_CONFIG, ControlCommandIdentifier.PPE_TOGGLE_CONFIG -> {
            if (id.decodeBoolean(rawValue) == null) return this
            id == ControlCommandIdentifier.CONVERSATION_DETECT_CONFIG || requestedControls[id]?.contentEquals(value) == true
        }
        else -> requestedControls[id]?.contentEquals(value) == true
    }
    return copy(gainSwipeUnconfirmed = gainSwipeUnconfirmed && id != ControlCommandIdentifier.HPS_GAIN_SWIPE,
        controlStates = controlStates + (id to value), liveControlReports = liveControlReports + id, requestedControls =
        if (confirmsRequest) requestedControls - id else requestedControls)
}

internal fun AppleState.withControlRequest(id: ControlCommandIdentifier, value: ByteArray,
    previousReport: ByteArray?): AppleState {
    // Reports received while a write was in progress remain authoritative.
    if (controlStates[id] !== previousReport) return this
    val requested = normalizedControl(value)
    // The optimistic switch expires after ten seconds. That timeout cannot make the
    // previously reported value suitable for comparing or restoring a hearing backup.
    return copy(gainSwipeUnconfirmed = gainSwipeUnconfirmed || id == ControlCommandIdentifier.HPS_GAIN_SWIPE,
        requestedControls = if (id != ControlCommandIdentifier.CONVERSATION_DETECT_CONFIG &&
            controlStates[id]?.contentEquals(requested) == true)
        requestedControls - id else requestedControls + (id to requested))
}
