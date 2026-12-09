/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.Intent
import android.provider.Settings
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.data.StemCameraAction
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledListItemOrientation
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.services.CameraShutterAdapters
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService

@Composable
fun CameraControlScreen(device: AppleDevice, navigateBack: (() -> Unit)?) {
    val settings by device.settings.collectAsState()
    val state by device.state.collectAsState()
    val connection by device.connectionState.collectAsState()
    val accessibility by LibrePodsAccessibilityService.instance.collectAsState()
    val context = LocalContext.current
    val session = state.controlSession
    val connected = connection == ConnectionState.CONNECTED && session > 0
    key(device, session) {
        val scope = rememberCoroutineScope()
        var writing by remember { mutableStateOf(false) }
        var error by remember { mutableStateOf<Int?>(null) }
        CameraControlContent(settings, connected,
            writing, accessibility != null, error, navigateBack,
            onCameraAction = { action ->
                val currentConnection = device.state.value.controlSession == session &&
                    device.connectionState.value == ConnectionState.CONNECTED
                if (!writing && connected && currentConnection) {
                    val socket = device.aacp.captureAudioSocket()
                    writing = true
                    error = null
                    scope.launch {
                        try {
                            val result = withContext(Dispatchers.IO) {
                                runCatching { device.setCameraControl(action, CameraShutterAdapters.PIXEL_CAMERA_PACKAGE,
                                    socket, session) }
                            }
                            result.exceptionOrNull()?.let { if (it is CancellationException) throw it }
                            if (!result.getOrDefault(false)) error = R.string.stem_controls_failed
                        } finally { writing = false }
                    }
                }
            },
            onAccessibility = {
                runCatching {
                    context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS)
                        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }.onFailure { error = R.string.stem_accessibility_failed }
            })
    }
}

@Composable
internal fun CameraControlContent(
    settings: AppleSettings, connected: Boolean, writing: Boolean, accessibilityAvailable: Boolean,
    @StringRes error: Int?, navigateBack: (() -> Unit)?,
    onCameraAction: (StemCameraAction) -> Unit, onAccessibility: () -> Unit,
) {
    val editable = connected && !writing
    val supported = settings.cameraPackage == CameraShutterAdapters.PIXEL_CAMERA_PACKAGE
    StyledScaffold(title = stringResource(R.string.stem_camera_title), navigateBack = navigateBack) { top, bottom ->
        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer)
            .verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)
            .padding(top = top + 8.dp, bottom = bottom + 24.dp), verticalArrangement = Arrangement.spacedBy(24.dp)) {
            StyledList(description = stringResource(R.string.stem_camera_usage)) {
                styledListItem(contentText = stringResource(R.string.stem_camera_package),
                    supportingText = stringResource(R.string.stem_camera_pixel), onClick = null)
            }
            StyledList(title = stringResource(R.string.stem_camera_trigger), key = settings.cameraAction to supported) {
                for ((action, label) in listOf(StemCameraAction.OFF to R.string.stem_camera_off,
                    StemCameraAction.SINGLE to R.string.stem_press_single, StemCameraAction.HOLD to R.string.stem_press_hold)) {
                    styledListItem(modifier = Modifier.testTag("camera-trigger-${action.name}"),
                        contentText = stringResource(label),
                        selected = settings.cameraAction == action && (action == StemCameraAction.OFF || supported),
                        enabled = editable && (action == StemCameraAction.OFF || accessibilityAvailable),
                        onClick = { onCameraAction(action) })
                }
            }
            if (!accessibilityAvailable) {
                StyledList(description = stringResource(R.string.stem_camera_access_description)) {
                    styledListItem(modifier = Modifier.testTag("camera-accessibility-setup"),
                        contentText = stringResource(R.string.stem_camera_access_title),
                        supportingText = stringResource(R.string.stem_accessibility_enable),
                        orientation = StyledListItemOrientation.Vertical, onClick = onAccessibility)
                }
            }
            if (!supported && settings.cameraAction != StemCameraAction.OFF) {
                Text(stringResource(R.string.stem_camera_select_trigger), style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (!connected || writing) {
                Text(stringResource(if (writing) R.string.stem_controls_sending else R.string.stem_controls_connect),
                    style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            error?.let { Text(stringResource(it), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.error) }
        }
    }
}
