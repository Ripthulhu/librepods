/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.Intent
import android.provider.MediaStore
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.annotation.StringRes
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Card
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
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton
import me.kavishdevar.librepods.services.CameraDiagnosticReport
import me.kavishdevar.librepods.services.CameraDiagnosticsState
import me.kavishdevar.librepods.services.CameraShutterAdapters
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService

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
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(stringResource(R.string.camera_diagnostics_title), style = MaterialTheme.typography.titleMedium)
            Text(stringResource(R.string.camera_diagnostics_description), style = MaterialTheme.typography.bodySmall)
            Text(stringResource(R.string.camera_diagnostics_contents), style = MaterialTheme.typography.bodySmall)
            when {
                state.capturing -> Text(stringResource(R.string.camera_diagnostics_recording, state.sampleCount))
                state.report != null -> Text(if (state.sampleCount == 0)
                    stringResource(R.string.camera_diagnostics_empty)
                    else stringResource(R.string.camera_diagnostics_ready, state.sampleCount))
                !canCapture -> Text(stringResource(R.string.camera_diagnostics_setup))
            }
            message?.let { Text(stringResource(it), style = MaterialTheme.typography.bodySmall) }
            if (state.capturing) {
                DiagnosticButton("camera-diagnostics-stop", R.string.camera_diagnostics_stop,
                    enabled = !exporting, onClick = onStop)
            } else {
                DiagnosticButton("camera-diagnostics-capture", R.string.camera_diagnostics_capture,
                    enabled = canCapture && !exporting, onClick = onCapture)
            }
            if (state.report != null) {
                DiagnosticButton("camera-diagnostics-export", R.string.camera_diagnostics_export,
                    enabled = !exporting && !state.capturing, onClick = onExport)
                DiagnosticButton("camera-diagnostics-clear", R.string.camera_diagnostics_clear,
                    enabled = !exporting && !state.capturing, onClick = onClear)
            }
        }
    }
}

@Composable
private fun DiagnosticButton(tag: String, @StringRes label: Int, enabled: Boolean, onClick: () -> Unit) {
    StyledButton(modifier = Modifier.fillMaxWidth().testTag(tag), enabled = enabled, onClick = onClick) {
        Text(stringResource(label))
    }
}
