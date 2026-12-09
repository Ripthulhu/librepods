/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.Intent
import android.provider.Settings
import androidx.annotation.StringRes
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemCameraAction
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.StemGestureControlState
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.services.CameraShutterAdapters
import me.kavishdevar.librepods.services.CameraShutterCheck
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService

@Composable
fun StemControlsScreen(device: AppleDevice, navigateBack: (() -> Unit)?) {
    val settings by device.settings.collectAsState()
    val state by device.state.collectAsState()
    val connection by device.connectionState.collectAsState()
    val control by device.stemGestureControlState.collectAsState()
    val accessibility by LibrePodsAccessibilityService.instance.collectAsState()
    val foreground by LibrePodsAccessibilityService.foregroundPackage.collectAsState()
    val readyCamera by LibrePodsAccessibilityService.readyCameraPackage.collectAsState()
    val lastCameraCheck by LibrePodsAccessibilityService.lastCameraCheck.collectAsState()
    val lastShutterAccepted by LibrePodsAccessibilityService.cameraShutterRequestAccepted.collectAsState()
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var writing by remember(device, state.controlSession) { mutableStateOf(false) }
    var error by remember(device, state.controlSession) { mutableStateOf<Int?>(null) }
    fun submit(operation: () -> Boolean) {
        if (writing) return
        writing = true
        error = null
        scope.launch {
            try {
                val result = withContext(Dispatchers.IO) { runCatching(operation) }
                result.exceptionOrNull()?.let { if (it is CancellationException) throw it }
                if (!result.getOrDefault(false)) error = R.string.stem_controls_failed
            } finally { writing = false }
        }
    }
    key(device, state.controlSession) {
        StemControlsContent(settings, control,
            connected = connection == ConnectionState.CONNECTED && state.controlSession > 0,
            writing = writing, accessibilityAvailable = accessibility != null,
            foreground = foreground, readyCamera = readyCamera, lastShutterAccepted = lastShutterAccepted,
            lastCameraCheck = lastCameraCheck,
            cameraDiagnostics = { CameraDiagnosticsPanel(accessibility, settings.cameraPackage) },
            error = error, navigateBack = navigateBack,
            onAction = { side, type, action ->
                val socket = device.aacp.captureAudioSocket()
                val session = device.state.value.controlSession
                submit { device.setStemAction(side, type, action, socket, session) }
            },
            onCamera = { action, cameraPackage ->
                val socket = device.aacp.captureAudioSocket()
                val session = device.state.value.controlSession
                submit { device.setCameraControl(action, cameraPackage, socket, session) }
            },
            onAccessibility = {
                runCatching {
                    context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }.onFailure { error = R.string.stem_accessibility_failed }
            })
    }
}

private data class StemChoice(val side: String, val type: StemPressType)
private val clickTypes = listOf(StemPressType.SINGLE_PRESS, StemPressType.DOUBLE_PRESS, StemPressType.TRIPLE_PRESS)

@StringRes
private fun StemPressType.label(): Int = when (this) {
    StemPressType.SINGLE_PRESS -> R.string.stem_press_single
    StemPressType.DOUBLE_PRESS -> R.string.stem_press_double
    StemPressType.TRIPLE_PRESS -> R.string.stem_press_triple
    else -> R.string.stem_press_hold
}

@StringRes
private fun StemAction.label(): Int = when (this) {
    StemAction.NATIVE -> R.string.stem_action_native
    StemAction.DO_NOTHING -> R.string.stem_action_nothing
    StemAction.PLAY_PAUSE -> R.string.stem_action_play_pause
    StemAction.PREVIOUS_TRACK -> R.string.stem_action_previous
    StemAction.NEXT_TRACK -> R.string.stem_action_next
    StemAction.DIGITAL_ASSISTANT -> R.string.stem_action_assistant
    StemAction.CYCLE_NOISE_CONTROL_MODES -> R.string.stem_action_noise
    StemAction.CAMERA_SHUTTER -> R.string.stem_camera_title
}

@StringRes
private fun StemCameraAction.label(): Int = when (this) {
    StemCameraAction.OFF -> R.string.stem_camera_off
    StemCameraAction.SINGLE -> R.string.stem_press_single
    StemCameraAction.HOLD -> R.string.stem_press_hold
}

private fun AppleSettings.action(side: String, type: StemPressType): StemAction {
    val left = side == "left"
    return when (type) {
        StemPressType.SINGLE_PRESS -> if (left) leftSinglePressAction else rightSinglePressAction
        StemPressType.DOUBLE_PRESS -> if (left) leftDoublePressAction else rightDoublePressAction
        StemPressType.TRIPLE_PRESS -> if (left) leftTriplePressAction else rightTriplePressAction
        else -> StemAction.NATIVE
    }.takeIf { it in StemAction.clickActions } ?: StemAction.NATIVE
}

private fun canUseCameraAction(action: StemCameraAction, accessibilityAvailable: Boolean, supported: Boolean): Boolean =
    action == StemCameraAction.OFF || accessibilityAvailable && supported

@Composable
internal fun StemControlsContent(
    settings: AppleSettings, control: StemGestureControlState, connected: Boolean, writing: Boolean,
    accessibilityAvailable: Boolean, foreground: String?, readyCamera: String?, lastShutterAccepted: Boolean?,
    @StringRes error: Int?, navigateBack: (() -> Unit)?,
    onAction: (String, StemPressType, StemAction) -> Unit,
    onCamera: (StemCameraAction, String?) -> Unit, onAccessibility: () -> Unit,
    lastCameraCheck: CameraShutterCheck? = null,
    cameraDiagnostics: @Composable () -> Unit = {},
) {
    var choice by remember { mutableStateOf<StemChoice?>(null) }
    var cameraDialog by remember { mutableStateOf(false) }
    var packageDialog by remember { mutableStateOf(false) }
    val editable = connected && !writing
    val selectedPackage = settings.cameraPackage
    val supported = selectedPackage in LibrePodsAccessibilityService.supportedCameraPackages
    StyledScaffold(title = stringResource(R.string.stem_controls_title), navigateBack = navigateBack) { top, bottom ->
        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer)
            .verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)
            .padding(top = top + 8.dp, bottom = bottom + 24.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
            StemNote(R.string.stem_controls_summary)
            StemNote(when {
                !connected -> R.string.stem_controls_connect
                writing -> R.string.stem_controls_sending
                !control.eligible -> R.string.stem_controls_idle
                control.requestedMask != control.desiredMask -> R.string.stem_controls_pending
                control.desiredMask == 0 -> R.string.stem_controls_native_requested
                else -> R.string.stem_controls_requested
            })
            error?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error,
                style = MaterialTheme.typography.bodyMedium) }
            for ((side, title) in listOf("left" to R.string.left, "right" to R.string.right)) {
                StyledList(title = stringResource(title)) {
                    for (type in clickTypes) {
                        styledListItem(modifier = Modifier.testTag("stem-$side-${type.name}"),
                            contentText = stringResource(type.label()),
                            supportingContent = { Text(stringResource(settings.action(side, type).label())) },
                            enabled = editable, onClick = { choice = StemChoice(side, type) })
                    }
                }
            }
            StemNote(R.string.stem_controls_shared)
            StyledList(title = stringResource(R.string.stem_camera_title)) {
                styledListItem(modifier = Modifier.testTag("stem-camera-package"),
                    contentText = stringResource(R.string.stem_camera_package),
                    supportingContent = { Text(selectedPackage ?: stringResource(R.string.stem_camera_none)) },
                    enabled = editable, onClick = { packageDialog = true })
                styledListItem(modifier = Modifier.testTag("stem-camera-trigger"),
                    contentText = stringResource(R.string.stem_camera_trigger),
                    supportingContent = { Text(stringResource(settings.cameraAction.label())) },
                    enabled = editable, onClick = { cameraDialog = true })
                styledListItem(modifier = Modifier.testTag("stem-accessibility"),
                    contentText = stringResource(R.string.stem_accessibility_title),
                    supportingContent = { Text(stringResource(if (accessibilityAvailable)
                        R.string.stem_accessibility_connected else R.string.stem_accessibility_enable)) },
                    onClick = onAccessibility)
            }
            StemNote(R.string.stem_accessibility_note)
            StemNote(R.string.stem_camera_supported)
            if (selectedPackage != null) StemNote(when {
                !supported -> R.string.stem_camera_not_supported
                readyCamera == selectedPackage -> R.string.stem_camera_ready
                foreground == selectedPackage -> R.string.stem_camera_no_match
                else -> R.string.stem_camera_waiting
            })
            lastCameraCheck?.takeIf { it.packageName == selectedPackage }?.let {
                StemNote(if (it.available) R.string.stem_camera_last_ready else R.string.stem_camera_last_no_match)
            }
            if (control.cameraActive) StemNote(R.string.stem_camera_context_active)
            lastShutterAccepted?.let { StemNote(if (it) R.string.stem_camera_request_accepted
                else R.string.stem_camera_unavailable_feedback) }
            cameraDiagnostics()
            StemNote(R.string.stem_camera_scope)
            StemNote(R.string.stem_camera_note)
            StemNote(R.string.stem_controls_request_note)
        }
    }
    choice?.let { target ->
        val title = stringResource(R.string.stem_controls_dialog_title,
            stringResource(if (target.side == "left") R.string.left else R.string.right), stringResource(target.type.label()))
        StemChoiceDialog(title, onDismiss = { choice = null }) {
            StyledList {
                for (action in StemAction.clickActions) {
                    styledListItem(contentText = stringResource(action.label()),
                        selected = settings.action(target.side, target.type) == action,
                        enabled = editable, onClick = {
                            choice = null
                            onAction(target.side, target.type, action)
                        })
                }
            }
        }
    }
    if (cameraDialog) StemChoiceDialog(stringResource(R.string.stem_camera_trigger), { cameraDialog = false }) {
        StyledList {
            for (action in StemCameraAction.entries) {
                styledListItem(modifier = Modifier.testTag("stem-camera-${action.name}"),
                    contentText = stringResource(action.label()), selected = settings.cameraAction == action,
                    enabled = editable && canUseCameraAction(action, accessibilityAvailable, supported),
                    onClick = { cameraDialog = false; onCamera(action, selectedPackage) })
            }
        }
        if (!accessibilityAvailable) StemNote(R.string.stem_accessibility_enable)
        if (!supported) StemNote(R.string.stem_camera_none)
    }
    if (packageDialog) StemChoiceDialog(stringResource(R.string.stem_camera_package), { packageDialog = false }) {
        StyledList {
            styledListItem(contentText = stringResource(R.string.stem_camera_pixel),
                supportingContent = { Text(CameraShutterAdapters.PIXEL_CAMERA_PACKAGE) },
                selected = selectedPackage == CameraShutterAdapters.PIXEL_CAMERA_PACKAGE, enabled = editable,
                onClick = { packageDialog = false
                    onCamera(settings.cameraAction, CameraShutterAdapters.PIXEL_CAMERA_PACKAGE) })
        }
    }
}

@Composable
private fun StemNote(@StringRes text: Int) {
    Text(stringResource(text), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
private fun StemChoiceDialog(title: String, onDismiss: () -> Unit, content: @Composable () -> Unit) {
    AlertDialog(onDismissRequest = onDismiss, title = { Text(title) },
        text = { Column(Modifier.heightIn(max = 440.dp).verticalScroll(rememberScrollState()),
            verticalArrangement = Arrangement.spacedBy(12.dp)) { content() } },
        confirmButton = { TextButton(onClick = onDismiss) { Text(stringResource(R.string.stem_controls_close)) } })
}
