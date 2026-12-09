/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.settings

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.presentation.components.primitives.StyledBottomSheet
import me.kavishdevar.librepods.presentation.overlays.QuickSetting
import me.kavishdevar.librepods.presentation.overlays.QuickSettingsChoices
import me.kavishdevar.librepods.presentation.overlays.quickSettingsOrder

@Composable
internal fun QuickSettingsConfigurationSheet(
    visible: Boolean,
    hiddenSettings: Set<QuickSetting>,
    onVisibilityChanged: (QuickSetting, Boolean) -> Unit,
    onDismiss: () -> Unit,
) {
    StyledBottomSheet(visible = visible, onDismiss = onDismiss) {
        val containerSize = LocalWindowInfo.current.containerSize
        val windowHeight = with(LocalDensity.current) { containerSize.height.toDp() }
        val maximumHeight = (windowHeight - 80.dp).coerceAtLeast(160.dp)
        Column(
            Modifier.fillMaxWidth()
                .heightIn(max = maximumHeight)
                .background(MaterialTheme.colorScheme.surfaceContainer)
                .testTag("quick-settings-configuration"),
        ) {
            Row(
                Modifier.fillMaxWidth().padding(start = 20.dp, end = 12.dp, bottom = 8.dp)
                    .testTag("quick-settings-configuration-header"),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Text(
                    stringResource(R.string.quick_settings_title),
                    Modifier.weight(1f),
                    style = MaterialTheme.typography.titleLarge,
                    color = MaterialTheme.colorScheme.onSurface,
                )
                TextButton(onClick = onDismiss, modifier = Modifier.heightIn(min = 48.dp)) {
                    Text(stringResource(R.string.quick_settings_done))
                }
            }
            Column(
                Modifier.fillMaxWidth().weight(1f, fill = false)
                    .verticalScroll(rememberScrollState())
                    .testTag("quick-settings-configuration-scroll")
                    .padding(start = 16.dp, end = 16.dp, bottom = 24.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                Text(
                    stringResource(R.string.quick_settings_visibility_description),
                    Modifier.padding(horizontal = 4.dp),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
                QuickSettingsChoices(quickSettingsOrder, hiddenSettings, onVisibilityChanged)
            }
        }
    }
}
