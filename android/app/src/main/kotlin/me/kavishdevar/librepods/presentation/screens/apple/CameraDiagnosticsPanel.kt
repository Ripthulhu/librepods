/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.Intent
import android.provider.MediaStore
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.services.CameraDiagnosticReport
import me.kavishdevar.librepods.services.CameraDiagnosticsState
import me.kavishdevar.librepods.services.CameraShutterAdapters
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService

@Composable
fun CameraDiagnosticsScreen(device: AppleDevice, navigateBack: (() -> Unit)?) {
    val service by LibrePodsAccessibilityService.instance.collectAsState()
    val ready by LibrePodsAccessibilityService.readyCameraPackage.collectAsState()
    val lastCheck by LibrePodsAccessibilityService.lastCameraCheck.collectAsState()
    val lastAccepted by LibrePodsAccessibilityService.cameraShutterRequestAccepted.collectAsState()
    val control by device.stemGestureControlState.collectAsState()
    val camera = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE
    StyledScaffold(title = stringResource(R.string.camera_diagnostics_title), navigateBack = navigateBack) { top, bottom ->
        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer)
            .verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)
            .padding(top = top + 8.dp, bottom = bottom + 24.dp), verticalArrangement = Arrangement.spacedBy(24.dp)) {
            CameraDiagnosticsPanel(service, camera)
            StyledList(title = stringResource(R.string.camera_diagnostics_status),
                description = stringResource(R.string.camera_diagnostics_scope)) {
                styledListItem(contentText = stringResource(R.string.camera_diagnostics_live),
                    supportingText = stringResource(if (ready == camera) R.string.camera_diagnostics_available
                        else R.string.camera_diagnostics_unavailable), onClick = null)
                val previous = lastCheck?.takeIf { it.packageName == camera }?.available
                styledListItem(contentText = stringResource(R.string.camera_diagnostics_previous),
                    supportingText = stringResource(when (previous) {
                        true -> R.string.camera_diagnostics_available
                        false -> R.string.camera_diagnostics_unavailable
                        null -> R.string.camera_diagnostics_unknown
                    }), onClick = null)
                styledListItem(contentText = stringResource(R.string.camera_diagnostics_action),
                    supportingText = stringResource(when (lastAccepted) {
                        true -> R.string.camera_diagnostics_accepted
                        false -> R.string.camera_diagnostics_rejected
                        null -> R.string.camera_diagnostics_unknown
                    }), onClick = null)
                styledListItem(contentText = stringResource(R.string.camera_diagnostics_stem_status),
                    supportingText = stringResource(R.string.camera_diagnostics_masks, control.desiredMask,
                        control.requestedMask?.toString() ?: stringResource(R.string.camera_diagnostics_unknown)),
                    onClick = null)
            }
        }
    }
}

/** Camera-only diagnostics are explicitly started here and remain available after returning from Camera. */
@Composable
internal fun CameraDiagnosticsPanel(service: LibrePodsAccessibilityService?, selectedPackage: String?) {
    val state by LibrePodsAccessibilityService.cameraDiagnostics.collectAsState()
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var pendingExport by remember { mutableStateOf<CameraDiagnosticReport?>(null) }
    var exporting by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<Int?>(null) }
    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        val report = pendingExport
        pendingExport = null
        if (uri == null || report == null) {
            exporting = false
        } else scope.launch {
            try {
                val result = withContext(Dispatchers.IO) {
                    runCatching {
                        requireNotNull(context.contentResolver.openOutputStream(uri, "wt")).use {
                            it.write(report.json.toByteArray(Charsets.UTF_8))
                        }
                    }
                }
                result.exceptionOrNull()?.let { if (it is CancellationException) throw it }
                message = if (result.isSuccess) R.string.camera_diagnostics_exported
                    else R.string.camera_diagnostics_export_failed
            } finally { exporting = false }
        }
    }
    CameraDiagnosticsContent(state = state,
        canCapture = service != null && selectedPackage in CameraShutterAdapters.packages,
        exporting = exporting, message = message,
        onCapture = {
            message = null
            val cameraPackage = selectedPackage
            if (cameraPackage == null || service?.startCameraDiagnostics(cameraPackage) != true) {
                message = R.string.camera_diagnostics_start_failed
            } else {
                runCatching {
                    context.startActivity(Intent(MediaStore.INTENT_ACTION_STILL_IMAGE_CAMERA)
                        .setPackage(cameraPackage).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                }.onFailure { message = R.string.camera_diagnostics_open_failed }
            }
        },
        onStop = { service?.stopCameraDiagnostics() },
        onExport = {
            state.report?.let { report ->
                pendingExport = report
                exporting = true
                message = null
                runCatching { export.launch("librepods-camera-${report.capturedAtMillis}.json") }
                    .onFailure {
                        pendingExport = null
                        exporting = false
                        message = R.string.camera_diagnostics_export_failed
                    }
            }
        },
        onClear = { LibrePodsAccessibilityService.clearCameraDiagnosticReport(); message = null },
    )
}

@Composable
internal fun CameraDiagnosticsContent(
    state: CameraDiagnosticsState, canCapture: Boolean, exporting: Boolean, @StringRes message: Int?,
    onCapture: () -> Unit, onStop: () -> Unit, onExport: () -> Unit, onClear: () -> Unit,
) {
    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        StyledList(description = stringResource(R.string.camera_diagnostics_description)) {
            if (state.capturing) {
                styledListItem(modifier = Modifier.testTag("camera-diagnostics-stop"),
                    contentText = stringResource(R.string.camera_diagnostics_stop), enabled = !exporting, onClick = onStop)
            } else {
                styledListItem(modifier = Modifier.testTag("camera-diagnostics-capture"),
                    contentText = stringResource(R.string.camera_diagnostics_capture),
                    enabled = canCapture && !exporting, onClick = onCapture)
            }
            if (state.report != null) {
                styledListItem(modifier = Modifier.testTag("camera-diagnostics-export"),
                    contentText = stringResource(R.string.camera_diagnostics_export),
                    enabled = !exporting && !state.capturing, onClick = onExport)
                styledListItem(modifier = Modifier.testTag("camera-diagnostics-clear"),
                    contentText = stringResource(R.string.camera_diagnostics_clear),
                    enabled = !exporting && !state.capturing, onClick = onClear)
            }
        }
        when {
            state.capturing -> Text(stringResource(R.string.camera_diagnostics_recording, state.sampleCount))
            state.report != null -> Text(if (state.sampleCount == 0) stringResource(R.string.camera_diagnostics_empty)
                else stringResource(R.string.camera_diagnostics_ready, state.sampleCount))
            !canCapture -> Text(stringResource(R.string.camera_diagnostics_setup))
        }
        message?.let { Text(stringResource(it), style = MaterialTheme.typography.bodySmall) }
        Text(stringResource(R.string.camera_diagnostics_contents), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
