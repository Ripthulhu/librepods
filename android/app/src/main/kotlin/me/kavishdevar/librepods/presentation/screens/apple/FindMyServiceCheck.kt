/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.res.stringResource
import kotlinx.coroutines.launch
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.att.FindMyService
import me.kavishdevar.librepods.core.devices.FindMyServiceTarget
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton

@Composable
internal fun FindMyServiceCheck(
    target: FindMyServiceTarget,
    connected: Boolean,
    check: suspend (FindMyServiceTarget) -> FindMyService,
) {
    // When the route goes away, discard the observation and cancel any in-flight request.
    key(target, connected) {
        val scope = rememberCoroutineScope()
        var reading by remember { mutableStateOf(false) }
        var result by remember { mutableStateOf<FindMyService?>(null) }
        StyledButton(enabled = connected && !reading, onClick = {
            if (!reading) {
                reading = true
                result = null
                scope.launch {
                    try { result = check(target) } finally { reading = false }
                }
            }
        }) {
            Text(stringResource(if (reading) R.string.find_my_service_running else R.string.find_my_service_check))
        }
        val message = when (result) {
            FindMyService.EXPECTED -> R.string.find_my_service_present
            FindMyService.PAIRING_VISIBLE -> R.string.find_my_service_pairing
            FindMyService.SERVICE_ONLY -> R.string.find_my_service_only
            FindMyService.DIFFERENT -> R.string.find_my_service_different
            FindMyService.NOT_VISIBLE -> R.string.find_my_service_hidden
            FindMyService.UNAVAILABLE -> R.string.find_my_service_unavailable
            FindMyService.BUSY -> R.string.find_my_service_busy
            null -> R.string.find_my_service_explainer
        }
        Text(stringResource(message), style = MaterialTheme.typography.bodyMedium)
    }
}
