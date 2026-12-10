/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.provider.Settings
import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledListItemOrientation
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService
import me.kavishdevar.librepods.utils.AssistantLauncher

@Composable
internal fun AssistantShortcutSetup() {
    val context = LocalContext.current
    val accessibility by LibrePodsAccessibilityService.instance.collectAsState()
    var configured by remember(context) { mutableStateOf(AssistantLauncher.hasConfiguredAssistant(context)) }
    var backgroundAvailable by remember(context) { mutableStateOf(AssistantLauncher.canLaunchInBackground(context)) }
    var error by remember(context) { mutableStateOf<Int?>(null) }
    fun refresh() {
        configured = AssistantLauncher.hasConfiguredAssistant(context)
        backgroundAvailable = AssistantLauncher.canLaunchInBackground(context)
        error = null
    }
    LifecycleEventEffect(Lifecycle.Event.ON_RESUME) { refresh() }
    LaunchedEffect(accessibility) { refresh() }
    val openAccessibility = rememberStemAccessibilitySetup { error = R.string.stem_accessibility_failed }
    AssistantShortcutSetupContent(
        configured = configured, backgroundAvailable = backgroundAvailable, error = error,
        onSettings = {
            error = null
            if (!openAssistantSettings(context)) error = R.string.stem_assistant_settings_failed
        },
        onTest = { error = null; AssistantLauncher.launch(context) },
        onAccessibility = { error = null; openAccessibility() },
    )
}

private fun openAssistantSettings(context: Context): Boolean = runCatching {
    try {
        context.startActivity(Intent(Settings.ACTION_VOICE_INPUT_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    } catch (expected: ActivityNotFoundException) {
        context.startActivity(Intent(Settings.ACTION_MANAGE_DEFAULT_APPS_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}.isSuccess

@Composable
internal fun AssistantShortcutSetupContent(
    configured: Boolean,
    backgroundAvailable: Boolean,
    @StringRes error: Int?,
    onSettings: () -> Unit,
    onTest: () -> Unit,
    onAccessibility: () -> Unit,
) {
    Column(Modifier.testTag("stem-assistant-setup"), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        StyledList(
            title = stringResource(R.string.stem_assistant_setup_title),
            description = stringResource(R.string.stem_assistant_setup_description),
            key = configured to backgroundAvailable,
        ) {
            styledListItem(
                modifier = Modifier.testTag("stem-assistant-settings"),
                contentText = stringResource(R.string.stem_assistant_default),
                supportingText = stringResource(if (configured) R.string.stem_assistant_default_configured
                    else R.string.stem_assistant_default_missing),
                orientation = StyledListItemOrientation.Vertical,
                onClick = onSettings,
            )
            styledListItem(
                modifier = Modifier.testTag("stem-assistant-test"),
                contentText = stringResource(R.string.stem_assistant_test),
                enabled = configured,
                onClick = onTest,
            )
            if (!backgroundAvailable) styledListItem(
                modifier = Modifier.testTag("stem-assistant-accessibility"),
                contentText = stringResource(R.string.stem_accessibility_enable),
                supportingText = stringResource(R.string.stem_assistant_background_access),
                orientation = StyledListItemOrientation.Vertical,
                onClick = onAccessibility,
            )
        }
        error?.let {
            Text(stringResource(it), modifier = Modifier.padding(horizontal = 16.dp),
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error)
        }
    }
}
