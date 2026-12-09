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
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.supportsStemSwipeScrolling
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService

@Composable
fun StemAppRuleScreen(
    device: AppleDevice, packageName: String, navigateBack: (() -> Unit)?,
    navigateToPressAction: (String, StemPressType) -> Unit, navigateToSwipeAction: () -> Unit,
) {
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
        StemAppRuleContent(settings, packageName, appName ?: stringResource(R.string.stem_app_rules_unavailable_app),
            connected, writing, supportsStemSwipeScrolling(metadata), service != null, error, navigateBack,
            navigateToPressAction, navigateToSwipeAction, setup,
            onRemove = {
                val currentSession = device.state.value.controlSession == session &&
                    device.connectionState.value == ConnectionState.CONNECTED
                if (!writing && connected && currentSession) {
                    val socket = device.aacp.captureAudioSocket()
                    writing = true
                    error = null
                    scope.launch {
                        try {
                            val result = withContext(Dispatchers.IO) {
                                runCatching { device.removeStemAppRule(packageName, socket, session) }
                            }
                            result.exceptionOrNull()?.let { if (it is CancellationException) throw it }
                            if (result.getOrDefault(false)) navigateBack?.invoke() else error = R.string.stem_controls_failed
                        } finally { writing = false }
                    }
                }
            })
    }
}

@Composable
internal fun StemAppRuleContent(
    settings: AppleSettings, packageName: String, appName: String, connected: Boolean, writing: Boolean,
    supportsSwipeActions: Boolean, accessibilityAvailable: Boolean, @StringRes error: Int?,
    navigateBack: (() -> Unit)?, onPress: (String, StemPressType) -> Unit, onSwipe: () -> Unit,
    onAccessibility: () -> Unit, onRemove: () -> Unit,
) {
    val rule = settings.stemAppRules[packageName]
    StemRulesPage(appName, navigateBack) {
        StemRulesStatus(connected, writing, error)
        for ((side, title) in listOf("left" to R.string.left, "right" to R.string.right)) {
            StyledList(title = stringResource(title), key = Triple(settings, side, writing)) {
                for (type in stemClickTypes) {
                    val overrideAction = rule.stemRuleAction(side, type)
                    val action = overrideAction ?: settings.stemClickAction(side, type)
                    val label = stringResource(displayedStemAction(action, type).stemActionLabel())
                    styledListItem(modifier = Modifier.testTag("stem-app-$side-${type.name}"),
                        contentText = stringResource(type.stemPressLabel()),
                        supportingText = if (overrideAction == null) stringResource(R.string.stem_app_rule_inherited, label) else label,
                        enabled = !writing, onClick = { onPress(side, type) })
                }
            }
        }
        if (supportsSwipeActions || rule?.swipeAction != null) StyledList(
            key = Triple(rule?.swipeAction, settings.stemSwipeAction, writing)) {
            val label = stringResource((rule?.swipeAction ?: settings.stemSwipeAction).stemSwipeLabel())
            styledListItem(modifier = Modifier.testTag("stem-app-swipe"),
                contentText = stringResource(R.string.stem_swipe_action_title),
                supportingText = if (rule?.swipeAction == null) stringResource(R.string.stem_app_rule_inherited, label) else label,
                enabled = !writing, onClick = onSwipe)
        }
        if (!accessibilityAvailable) StemAppAccessSetup(onAccessibility)
        Text(stringResource(R.string.stem_app_rule_scope, appName), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (rule != null) StyledList(key = connected && !writing) {
            styledListItem(modifier = Modifier.testTag("stem-app-remove"),
                contentText = stringResource(R.string.stem_app_rule_remove), enabled = connected && !writing, onClick = onRemove)
        }
    }
}
