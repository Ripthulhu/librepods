/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.text.format.DateFormat
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.pluralStringResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import java.util.Date
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.devices.CHARGE_TO_FULL_WINDOW_HOURS
import me.kavishdevar.librepods.core.devices.ChargeToFullOutcome
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton

internal data class ChargeToFullUiState(
    val unavailableReason: ChargeToFullOutcome? = null,
    val requesting: Boolean = false,
    val requestedUntilSeconds: Long? = null,
    val failure: ChargeToFullOutcome? = null,
) {
    val enabled: Boolean get() = !requesting && unavailableReason == null
}

@Composable
internal fun ChargeToFullControl(state: ChargeToFullUiState, onRequest: () -> Unit) {
    Column(
        Modifier.fillMaxWidth().padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text(
            pluralStringResource(R.plurals.charge_to_full_description,
                CHARGE_TO_FULL_WINDOW_HOURS, CHARGE_TO_FULL_WINDOW_HOURS),
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant,
        )
        StyledButton(
            modifier = Modifier.fillMaxWidth().testTag("charge-to-full"),
            enabled = state.enabled,
            onClick = onRequest,
        ) {
            if (state.requesting) {
                CircularProgressIndicator(modifier = Modifier.size(18.dp), strokeWidth = 2.dp)
            }
            Text(stringResource(if (state.requesting) R.string.charge_to_full_sending else R.string.charge_to_full))
        }
        ChargeToFullStatus(state)
    }
}

@Composable
private fun ChargeToFullStatus(state: ChargeToFullUiState) {
    val message = when {
        state.requesting -> null
        state.failure != null -> stringResource(chargeToFullProblemText(state.failure))
        state.requestedUntilSeconds != null -> {
            val context = LocalContext.current
            val end = Date(state.requestedUntilSeconds * 1000)
            stringResource(R.string.charge_to_full_requested,
                DateFormat.getDateFormat(context).format(end), DateFormat.getTimeFormat(context).format(end))
        }
        state.unavailableReason != null -> stringResource(chargeToFullProblemText(state.unavailableReason))
        else -> null
    }
    if (message != null) {
        Text(
            message,
            modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
            style = MaterialTheme.typography.bodyMedium,
            color = if (state.failure != null) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant,
        )
    }
}

private fun chargeToFullProblemText(outcome: ChargeToFullOutcome): Int = when (outcome) {
    ChargeToFullOutcome.CHARGE_LIMIT_NOT_ENABLED -> R.string.charge_to_full_enable_limit
    ChargeToFullOutcome.INVALID_CLOCK -> R.string.charge_to_full_invalid_clock
    ChargeToFullOutcome.UNSUPPORTED -> R.string.charge_to_full_unsupported
    ChargeToFullOutcome.WRITE_FAILED -> R.string.charge_to_full_interrupted
    ChargeToFullOutcome.BUSY -> R.string.charge_to_full_busy
    else -> R.string.charge_to_full_not_ready
}
