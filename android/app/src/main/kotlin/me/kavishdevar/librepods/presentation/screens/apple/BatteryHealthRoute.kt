/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import kotlinx.coroutines.delay
import me.kavishdevar.librepods.core.bluetooth.aacp.types.ControlCommandIdentifier
import me.kavishdevar.librepods.core.devices.ChargeToFullOutcome
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.chargeToFullAvailability
import me.kavishdevar.librepods.core.devices.effectiveControl
import me.kavishdevar.librepods.core.devices.supportsChargeToFull
import me.kavishdevar.librepods.presentation.viewmodel.AppleViewModel

@Composable
internal fun BatteryHealthRoute(viewModel: AppleViewModel, navigateBack: (() -> Unit)?) {
    val uiState by viewModel.uiState.collectAsState()
    val connection by viewModel.connectionState.collectAsState()
    val requesting by viewModel.requestingFullCharge.collectAsState()
    val failure by viewModel.fullChargeFailure.collectAsState()
    val request by viewModel.fullChargeRequest.collectAsState()
    var nowSeconds by remember { mutableLongStateOf(System.currentTimeMillis() / 1000) }
    val expiresAt = request?.expiresAtSeconds
    LaunchedEffect(expiresAt) {
        nowSeconds = System.currentTimeMillis() / 1000
        while (expiresAt != null && nowSeconds < expiresAt) {
            delay(((expiresAt - nowSeconds) * 1000).coerceIn(1, 60_000))
            nowSeconds = System.currentTimeMillis() / 1000
        }
    }
    val state = uiState.state
    val settings = uiState.settings
    LaunchedEffect(viewModel, connection, state.controlSession, state.liveFirmwareMetadata) {
        if (connection == ConnectionState.CONNECTED) viewModel.refreshChargingReport()
    }
    val chargeLimit = ControlCommandIdentifier.DYNAMIC_END_OF_CHARGE
    val chargeAction = if ((state.liveFirmwareMetadata ?: uiState.metadata).supportsChargeToFull) {
        ChargeToFullUiState(
            unavailableReason = if (connection != ConnectionState.CONNECTED) ChargeToFullOutcome.NOT_READY
                else chargeToFullAvailability(state),
            requesting = requesting,
            requestedUntilSeconds = expiresAt?.takeIf { it > nowSeconds },
            failure = failure,
        )
    } else null
    BatteryHealthScreen(health = state.batteryHealth, battery = state.battery, onBack = navigateBack) {
        ChargingSettings(
            optimizedCharge = state.effectiveControl(chargeLimit, settings)?.firstOrNull() == 1.toByte(),
            optimizedChargeEnabled = connection == ConnectionState.CONNECTED && !requesting,
            onOptimizedChargeChanged = { viewModel.setControlCommand(chargeLimit, it) },
            cacheDisconnectedBattery = settings.cacheDisconnectedComponentBattery,
            onCacheDisconnectedBatteryChanged = { enabled ->
                viewModel.updateSettings { it.copy(cacheDisconnectedComponentBattery = enabled) }
            },
            chargeToFull = chargeAction,
            onChargeToFull = viewModel::requestChargeToFull,
        )
    }
}
