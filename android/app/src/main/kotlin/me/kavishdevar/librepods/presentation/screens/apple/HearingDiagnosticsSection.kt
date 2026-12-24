/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.SoundEffectOnInteraction
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.att.types.HearingDiagnosticHistory
import me.kavishdevar.librepods.core.bluetooth.att.types.SavedEarMeasurement
import me.kavishdevar.librepods.core.bluetooth.att.types.SavedHearingDiagnostics
import me.kavishdevar.librepods.core.bluetooth.att.types.VentSelection
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.SavedDiagnosticsTarget
import me.kavishdevar.librepods.core.devices.readSavedHearingDiagnostics
import me.kavishdevar.librepods.core.devices.savedDiagnosticsTarget
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.StyledListItemOrientation
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.presentation.viewmodel.AppleViewModel
import me.kavishdevar.librepods.utils.HearingDiagnosticStore
import java.time.Instant
import java.time.ZoneOffset

internal sealed interface DiagnosticView {
    object Idle : DiagnosticView
    object Busy : DiagnosticView
    object Unavailable : DiagnosticView
    object StorageError : DiagnosticView
    data class Invalid(val left: Int, val right: Int) : DiagnosticView
    data class Result(val record: SavedHearingDiagnostics, val history: HearingDiagnosticHistory? = null) : DiagnosticView
}

private suspend fun AppleDevice.loadDiagnostics(target: SavedDiagnosticsTarget): DiagnosticView =
    withContext(Dispatchers.IO) {
        val record = try {
            readSavedHearingDiagnostics(target)
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            null
        } ?: return@withContext DiagnosticView.Unavailable
        if (!target.supportsVentEstimate) return@withContext DiagnosticView.Result(record)
        val history = try {
            HearingDiagnosticStore(context.noBackupFilesDir).observe(target.pair, record, Instant.now())
        } catch (e: CancellationException) {
            throw e
        } catch (_: Exception) {
            return@withContext DiagnosticView.StorageError
        }
        if (history != null) DiagnosticView.Result(record, history)
        else DiagnosticView.Invalid(record.left.measurementStatus, record.right.measurementStatus)
    }

@Composable
internal fun AirPodsDiagnosticsScreen(viewModel: AppleViewModel, navigateBack: (() -> Unit)?) {
    val ui by viewModel.uiState.collectAsState()
    val connection by viewModel.connectionState.collectAsState()
    val device = viewModel.hearingBackupDevice
    val state = ui.state
    val address = device.macAddress.value
    val target = remember(address, state.liveFirmwareMetadata, state.controlSession,
        state.stemActionGeneration, state.stemPrimarySwitching, state.budRoleRaw.firstOrNull()) {
        state.savedDiagnosticsTarget(address)
    }
    StyledScaffold(title = stringResource(R.string.vent_title), navigateBack = navigateBack) { top, bottom ->
        Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer),
            contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = 572.dp).fillMaxWidth().verticalScroll(rememberScrollState())
                .padding(start = 16.dp, end = 16.dp, top = top + 8.dp, bottom = bottom + 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)) {
                val connected = connection == ConnectionState.CONNECTED &&
                    ui.metadata.model == state.liveFirmwareMetadata?.model
                if (!connected || target == null || state.hearingRestoreUnconfirmed) {
                    Text(stringResource(if (state.hearingRestoreUnconfirmed) R.string.diagnostics_restore
                        else R.string.diagnostics_connect), Modifier.padding(16.dp),
                        style = MaterialTheme.typography.bodyMedium)
                } else key(device, target) {
                    if (target.supportsSpeakerCheck) SpeakerCheckSection(viewModel, device, target, state)
                    SavedDiagnostics(viewModel, device, target)
                }
            }
        }
    }
}

@Composable
private fun SavedDiagnostics(viewModel: AppleViewModel, device: AppleDevice, target: SavedDiagnosticsTarget) {
    val scope = rememberCoroutineScope()
    var view by remember { mutableStateOf<DiagnosticView>(DiagnosticView.Idle) }
    HearingDiagnosticsPanel(view, savedOnly = !target.supportsVentEstimate) {
        if (view != DiagnosticView.Busy) {
            if (viewModel.hearingEditorsIdle()) {
                view = DiagnosticView.Busy
                scope.launch { view = device.loadDiagnostics(target) }
            } else view = DiagnosticView.Unavailable
        }
    }
}

@Composable
internal fun HearingDiagnosticsPanel(view: DiagnosticView, savedOnly: Boolean = false, onRead: () -> Unit) {
    val message = when (view) {
        DiagnosticView.Idle -> null
        DiagnosticView.Busy -> R.string.vent_busy
        DiagnosticView.Unavailable -> if (savedOnly) R.string.saved_diagnostics_unavailable else R.string.vent_unavailable
        DiagnosticView.StorageError -> R.string.vent_storage
        is DiagnosticView.Invalid -> R.string.vent_invalid
        is DiagnosticView.Result -> when (view.history?.estimate) {
            null -> null
            VentSelection.NORMAL -> R.string.vent_normal
            VentSelection.LEFT -> R.string.vent_left
            VentSelection.RIGHT -> R.string.vent_right
            VentSelection.BOTH -> R.string.vent_both
            VentSelection.INSUFFICIENT -> R.string.vent_incomplete
            VentSelection.BLOCKED -> R.string.vent_blocked
        }
    }
    val details = when (view) {
        is DiagnosticView.Invalid -> stringResource(R.string.vent_flags, view.left, view.right)
        is DiagnosticView.Result -> view.history?.run {
            val counts = stringResource(R.string.vent_counts, updates, left.rearVent, right.rearVent)
            if (needsRetest) counts + "\n" + stringResource(R.string.vent_retest) else counts
        }
        else -> null
    }
    SoundEffectOnInteraction(enabled = false) {
        StyledList(title = stringResource(R.string.diagnostics_saved),
            description = stringResource(if (savedOnly) R.string.saved_diagnostics_detail else R.string.vent_detail),
            key = view) {
            if (view is DiagnosticView.Result) {
                for ((side, ear) in listOf(R.string.left to view.record.left, R.string.right to view.record.right)) {
                    // Only the Pro 3 history reader validates timestamps as epoch seconds.
                    val label = if (view.history == null) stringResource(side) else {
                        val date = Instant.ofEpochSecond(ear.timestamp.toLong()).atOffset(ZoneOffset.UTC).toLocalDate()
                        stringResource(R.string.saved_diagnostics_ear_date, stringResource(side), date.toString())
                    }
                    styledListItem(contentText = label, supportingText = savedEarSummary(ear),
                        orientation = StyledListItemOrientation.Vertical)
                }
            }
            if (message != null) styledListItem(
                modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                contentText = stringResource(message),
                supportingText = details,
                orientation = StyledListItemOrientation.Vertical,
            )
            if (view != DiagnosticView.Busy)
                styledListItem(contentText = stringResource(R.string.vent_read), onClick = onRead)
        }
    }
}

@Composable
private fun savedEarSummary(ear: SavedEarMeasurement): String {
    if (!ear.completed || ear.generalStatus !in 0..1) return stringResource(R.string.saved_diagnostics_incomplete)
    ear.ancScores?.let { return stringResource(R.string.saved_diagnostics_anc, it.joinToString(" · ")) }
    val flags = ear.componentFlags ?: return stringResource(R.string.saved_diagnostics_incomplete)
    val labels = mutableListOf<String>()
    for ((component, raised) in flags) {
        if (!raised) continue
        val label = when (component) {
            "thd" -> R.string.saved_diagnostics_distortion
            "frequency" -> R.string.saved_diagnostics_frequency
            "speaker" -> R.string.saved_diagnostics_speaker
            "rearVent" -> R.string.saved_diagnostics_rear_vent
            "frontVent" -> R.string.saved_diagnostics_front_vent
            "bottomMic" -> R.string.saved_diagnostics_bottom_mic
            "topMic" -> R.string.saved_diagnostics_top_mic
            "innerMic" -> R.string.saved_diagnostics_inner_mic
            else -> return stringResource(R.string.saved_diagnostics_incomplete)
        }
        labels.add(stringResource(label))
    }
    return if (labels.isEmpty()) stringResource(R.string.saved_diagnostics_no_flags)
    else stringResource(R.string.saved_diagnostics_flags, labels.joinToString(", "))
}
