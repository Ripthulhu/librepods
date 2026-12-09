/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.annotation.StringRes
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.data.StemSwipeAction
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.supportsStemSwipeScrolling
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService

@StringRes
internal fun StemSwipeAction.stemSwipeLabel(): Int = when (this) {
    StemSwipeAction.VOLUME -> R.string.stem_swipe_volume
    StemSwipeAction.SCROLL_SCREEN -> R.string.stem_swipe_scroll
}

@Composable
fun StemSwipeActionScreen(device: AppleDevice, navigateBack: (() -> Unit)?, packageName: String? = null) {
    val settings by device.settings.collectAsState()
    val state by device.state.collectAsState()
    val connection by device.connectionState.collectAsState()
    val metadata by device.metadata.collectAsState()
    val service by LibrePodsAccessibilityService.instance.collectAsState()
    val appName by rememberStemAppName(packageName)
    val session = state.controlSession
    val connected = connection == ConnectionState.CONNECTED && session > 0
    key(device, session, packageName) {
        val scope = rememberCoroutineScope()
        var writing by remember { mutableStateOf(false) }
        var error by remember { mutableStateOf<Int?>(null) }
        val setup = rememberStemAccessibilitySetup { error = R.string.stem_accessibility_failed }
        StemSwipeActionContent(settings, connected, writing, supportsStemSwipeScrolling(metadata), service != null,
            error, navigateBack, onAccessibility = setup, packageName = packageName, appName = appName,
            onAction = { action ->
                val currentSession = device.state.value.controlSession == session &&
                    device.connectionState.value == ConnectionState.CONNECTED
                if (!writing && connected && currentSession) {
                    val socket = device.aacp.captureAudioSocket()
                    writing = true
                    error = null
                    scope.launch {
                        try {
                            val result = withContext(Dispatchers.IO) {
                                runCatching {
                                    if (packageName != null) device.setStemAppSwipeAction(packageName, action, socket, session)
                                    else action != null && device.setStemSwipeAction(action, socket, session)
                                }
                            }
                            result.exceptionOrNull()?.let { if (it is CancellationException) throw it }
                            if (!result.getOrDefault(false)) error = R.string.stem_controls_failed
                        } finally { writing = false }
                    }
                }
            })
    }
}

@Composable
internal fun StemSwipeActionContent(
    settings: AppleSettings, connected: Boolean, writing: Boolean, supportsScrolling: Boolean,
    accessibilityAvailable: Boolean, @StringRes error: Int?, navigateBack: (() -> Unit)?,
    onAction: (StemSwipeAction?) -> Unit, onAccessibility: () -> Unit,
    packageName: String? = null, appName: String? = null,
) {
    val saved = if (packageName == null) settings.stemSwipeAction else settings.stemAppRules[packageName]?.swipeAction
    val editable = connected && !writing
    StemRulesPage(stringResource(R.string.stem_swipe_action_title), navigateBack) {
        if (appName != null) Text(stringResource(R.string.stem_app_rule_scope, appName),
            style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        StemRulesStatus(connected, writing, error)
        StyledList(description = stringResource(R.string.stem_swipe_scope),
            key = listOf(packageName, saved, settings.stemSwipeAction, editable, supportsScrolling, accessibilityAvailable)) {
            if (packageName != null) styledListItem(modifier = Modifier.testTag("stem-swipe-INHERIT"),
                contentText = stringResource(R.string.stem_app_rule_default),
                supportingText = stringResource(settings.stemSwipeAction.stemSwipeLabel()),
                selected = saved == null, enabled = editable, onClick = { onAction(null) })
            styledListItem(modifier = Modifier.testTag("stem-swipe-VOLUME"),
                contentText = stringResource(R.string.stem_swipe_volume), selected = saved == StemSwipeAction.VOLUME,
                enabled = editable, onClick = { onAction(StemSwipeAction.VOLUME) })
            if (supportsScrolling || saved == StemSwipeAction.SCROLL_SCREEN) styledListItem(
                modifier = Modifier.testTag("stem-swipe-SCROLL_SCREEN"),
                contentText = stringResource(R.string.stem_swipe_scroll),
                supportingText = stringResource(R.string.stem_swipe_experimental),
                selected = saved == StemSwipeAction.SCROLL_SCREEN,
                enabled = editable && supportsScrolling && accessibilityAvailable,
                onClick = { onAction(StemSwipeAction.SCROLL_SCREEN) })
        }
        if (supportsScrolling) {
            if (!accessibilityAvailable) StemAppAccessSetup(onAccessibility)
            StemControlNote(R.string.stem_swipe_experimental_note)
        } else StemControlNote(R.string.stem_swipe_unavailable)
    }
}
