/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.annotation.StringRes
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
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
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.devices.AirPodsSpecs
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.BaseCapability
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.presentation.viewmodel.AppleViewModel

@Composable
fun StemPressActionScreen(
    device: AppleDevice,
    viewModel: AppleViewModel,
    bud: String,
    press: String,
    navigateBack: (() -> Unit)?,
    packageName: String? = null,
) {
    val state by device.state.collectAsState()
    key(device, state.controlSession, bud, press, packageName) {
        StemPressActionSession(device, viewModel, bud, press, state.controlSession, navigateBack, packageName)
    }
}

@Composable
private fun StemPressActionSession(
    device: AppleDevice,
    viewModel: AppleViewModel,
    bud: String,
    press: String,
    session: Long,
    navigateBack: (() -> Unit)?,
    packageName: String?,
) {
    val settings by device.settings.collectAsState()
    val metadata by device.metadata.collectAsState()
    val connection by device.connectionState.collectAsState()
    val connected = connection == ConnectionState.CONNECTED && session > 0
    val side = resolveStemSide(bud)
    val type = resolveStemPressType(press)
    val scope = rememberCoroutineScope()
    var writing by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf<Int?>(null) }
    val appName by rememberStemAppName(packageName)
    val submit: (StemAction?) -> Unit = submit@ { action ->
        if (side == null || type == null) return@submit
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
                            if (packageName != null) device.setStemAppAction(packageName, side, type, action, socket, session)
                            else action != null && device.setStemAction(side, type, action, socket, session)
                        }
                    }
                    result.exceptionOrNull()?.let { if (it is CancellationException) throw it }
                    if (!result.getOrDefault(false)) error = R.string.stem_controls_failed
                } finally {
                    writing = false
                }
            }
        }
    }
    StemPressActionContent(
        settings = settings, bud = bud, press = press, connected = connected, writing = writing,
        error = error, navigateBack = navigateBack, onAction = { submit(it) },
        noiseModeCycle = { StemPressNoiseModeCycle(viewModel, connected && !writing) },
        supportsConversationAwareness = BaseCapability.CONVERSATION_AWARENESS in
            AirPodsSpecs.getSpec(metadata.model).baseCapabilities,
        packageName = packageName, appName = appName, onUseDefault = { submit(null) },
    )
}

internal fun resolveStemSide(route: String): String? = route.takeIf { it == "left" || it == "right" }

internal fun resolveStemPressType(route: String): StemPressType? = stemClickTypes.firstOrNull { it.name == route }

/** Native and an explicitly saved equivalent share one visible action; only a user choice changes storage. */
internal fun stemActionChoices(type: StemPressType): List<StemAction> =
    StemAction.clickActions.filter { it != StemAction.defaultActions[type] && it != StemAction.DO_NOTHING } +
        StemAction.DO_NOTHING

@Composable
internal fun StemPressActionContent(
    settings: AppleSettings,
    bud: String,
    press: String,
    connected: Boolean,
    writing: Boolean,
    @StringRes error: Int?,
    navigateBack: (() -> Unit)?,
    onAction: (StemAction) -> Unit,
    noiseModeCycle: @Composable () -> Unit = {},
    supportsConversationAwareness: Boolean = false,
    packageName: String? = null,
    appName: String? = null,
    onUseDefault: () -> Unit = {},
) {
    val side = resolveStemSide(bud)
    val type = resolveStemPressType(press)
    val title = if (side != null && type != null) stringResource(
        R.string.stem_controls_dialog_title,
        stringResource(if (side == "left") R.string.left else R.string.right),
        stringResource(type.stemPressLabel()),
    ) else stringResource(R.string.stem_controls_title)
    StyledScaffold(title = title, navigateBack = navigateBack) { top, bottom ->
        Column(
            Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer)
                .verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)
                .padding(top = top + 8.dp, bottom = bottom + 24.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp),
        ) {
            if (packageName != null && appName != null) Text(stringResource(R.string.stem_app_rule_scope, appName),
                modifier = Modifier.padding(horizontal = 16.dp), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (!connected) StemControlNote(R.string.stem_controls_connect)
            if (writing) StemControlNote(R.string.stem_ui_saving)
            error?.let {
                Text(stringResource(it), modifier = Modifier.padding(horizontal = 16.dp),
                    color = MaterialTheme.colorScheme.error, style = MaterialTheme.typography.bodyMedium)
            }
            if (side == null || type == null) {
                StemControlNote(R.string.stem_ui_invalid_gesture)
            } else {
                val global = settings.stemClickAction(side, type)
                val saved = if (packageName == null) global else settings.stemAppRules[packageName].stemRuleAction(side, type)
                val selected = saved?.let { displayedStemAction(it, type) }
                // This list's composable builder must rebuild when a choice appears or changes selection.
                StyledList(key = listOf(side, type, packageName, global, saved,
                    supportsConversationAwareness, connected, writing)) {
                    if (packageName != null) styledListItem(modifier = Modifier.testTag("stem-action-INHERIT"),
                        contentText = stringResource(R.string.stem_app_rule_default),
                        supportingText = stringResource(displayedStemAction(global, type).stemActionLabel()),
                        selected = saved == null, enabled = connected && !writing, onClick = onUseDefault)
                    for (choice in stemActionChoices(type)) {
                        val unavailable = choice == StemAction.TOGGLE_CONVERSATION_AWARENESS && !supportsConversationAwareness
                        if (!unavailable || saved == choice) {
                            val label = displayedStemAction(choice, type)
                            styledListItem(
                                modifier = Modifier.testTag("stem-action-${choice.name}"),
                                contentText = stringResource(label.stemActionLabel()),
                                supportingText = when {
                                    unavailable -> stringResource(R.string.stem_ui_action_unavailable)
                                    choice == StemAction.NATIVE -> stringResource(if (packageName == null)
                                        R.string.stem_ui_default else R.string.stem_action_native)
                                    else -> null
                                },
                                selected = selected == label,
                                enabled = connected && !writing && !unavailable,
                                onClick = { onAction(choice) },
                            )
                        }
                    }
                }
                if ((saved ?: global) == StemAction.CYCLE_NOISE_CONTROL_MODES) noiseModeCycle()
                if ((saved ?: global) == StemAction.DIGITAL_ASSISTANT) AssistantShortcutSetup()
            }
        }
    }
}

@Composable
private fun StemPressNoiseModeCycle(viewModel: AppleViewModel, enabled: Boolean) {
    val uiState by viewModel.uiState.collectAsState()
    val writing by viewModel.writingNoiseModeCycle.collectAsState()
    val cycle by viewModel.liveNoiseCycleEditor().state.collectAsState()
    NoiseModeCycleSettings(
        state = uiState.state, settings = uiState.settings, metadata = uiState.metadata,
        enabled = enabled, writing = writing, liveCycle = cycle,
        onCancel = { viewModel.cancelListeningModeCycle(cycle.revision) },
        onApply = { viewModel.setListeningModeCycle(it, uiState.metadata, cycle.revision) },
    )
}
