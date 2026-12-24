/*
    LibrePods - AirPods liberated from Apple’s ecosystem
    Copyright (C) 2025 LibrePods contributors

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program.  If not, see <https://www.gnu.org/licenses/>.
*/

package me.kavishdevar.librepods.presentation.components.apple

import android.os.Build
import androidx.compose.runtime.Composable
import androidx.compose.ui.res.stringResource
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledListItemOrientation
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem

// Only this model's scoring has been verified. Android 16 provides the full list of routed outputs.
internal fun supportsEarTipFit(model: AirPodsModel, sdk: Int = Build.VERSION.SDK_INT) =
    model == AirPodsModel.AIRPODS_PRO_3 && sdk >= 36

@Composable
fun HearingHealthSettings(
    hasPPECapability: Boolean,
    hasHearingAidCapability: Boolean,
    navigateToHearingProtection: () -> Unit,
    navigateToHearingAid: () -> Unit,
    navigateToSeal: (() -> Unit)? = null,
    navigateToDiagnostics: (() -> Unit)? = null,
    hasSpeakerCheck: Boolean = false,
) {
    val rows = listOf(hasPPECapability, hasHearingAidCapability, navigateToSeal != null, navigateToDiagnostics != null)
    if (rows.any { it }) {
        StyledList(title = stringResource(R.string.hearing_health), key = rows) {
            if (navigateToSeal != null) styledListItem(
                contentText = stringResource(R.string.acoustic_seal_test),
                supportingText = stringResource(R.string.seal_menu_detail),
                orientation = StyledListItemOrientation.Vertical,
                onClick = navigateToSeal
            )
            if (navigateToDiagnostics != null) styledListItem(
                contentText = stringResource(R.string.vent_title),
                supportingText = stringResource(if (hasSpeakerCheck) R.string.diagnostics_menu_detail
                    else R.string.diagnostics_menu_saved),
                orientation = StyledListItemOrientation.Vertical,
                onClick = navigateToDiagnostics
            )
            if (hasPPECapability) styledListItem(
                contentText = stringResource(R.string.hearing_protection),
                onClick = navigateToHearingProtection
            )

            if (hasHearingAidCapability) styledListItem(
                contentText = stringResource(R.string.hearing_aid),
                onClick = navigateToHearingAid
            )
        }
    }
}
