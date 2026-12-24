/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.text.format.DateFormat
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Card
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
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
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import java.util.Date
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.aacp.ArchivedMticAsset
import me.kavishdevar.librepods.core.bluetooth.aacp.MticHistoryEntry
import me.kavishdevar.librepods.core.bluetooth.aacp.MticValues
import me.kavishdevar.librepods.core.bluetooth.aacp.MticDiagnosticsArchive
import me.kavishdevar.librepods.core.bluetooth.aacp.MticDiagnosticsExport
import me.kavishdevar.librepods.core.bluetooth.aacp.MticDiagnosticsState
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.FirmwareCatalog
import me.kavishdevar.librepods.core.devices.FindMyServiceTarget
import me.kavishdevar.librepods.core.devices.findMyServiceTarget
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold

/** Opening this screen observes the current connection without requesting any new data. */
@Composable
fun AudioDiagnosticsScreen(device: AppleDevice, navigateBack: (() -> Unit)? = null) {
    key(device) {
        AudioDiagnosticsScreen(device.audioDiagnostics, device.state, navigateBack) { target ->
            val connection by device.connectionState.collectAsState()
            FindMyServiceCheck(target, connection == ConnectionState.CONNECTED, device::checkFindMyService)
            FindMyRegistrationCheck(target, connection == ConnectionState.CONNECTED)
        }
    }
}

@Composable
internal fun AudioDiagnosticsScreen(
    archive: MticDiagnosticsArchive,
    deviceState: StateFlow<AppleState>,
    navigateBack: (() -> Unit)? = null,
    serviceCheck: @Composable (FindMyServiceTarget) -> Unit = {},
) {
    // Only the current control connection can identify a pair for a live check.
    val target = remember(deviceState) {
        deviceState.map { it.findMyServiceTarget }.distinctUntilChanged()
    }.collectAsState(null).value
    val originalPro = target?.info?.model == AirPodsModel.AIRPODS_PRO_1
    val state by archive.state.collectAsState()
    var filter by remember(archive, state.enabled) { mutableStateOf(ReportFilter.ALL) }
    val context = LocalContext.current
    var showMarks by remember(archive, state.enabled) { mutableStateOf(false) }
    val hasRecords = state.assets.isNotEmpty() || state.marks.isNotEmpty()
    val scope = rememberCoroutineScope()
    var pendingExport by remember { mutableStateOf<MticDiagnosticsState?>(null) }
    var exporting by remember { mutableStateOf(false) }
    var exportResult by remember { mutableStateOf<Boolean?>(null) }
    val export = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        val snapshot = pendingExport
        pendingExport = null
        if (uri == null || snapshot == null) {
            exporting = false
        } else scope.launch {
            try {
                exportResult = withContext(Dispatchers.IO) {
                    runCatching {
                        val bytes = MticDiagnosticsExport.encode(snapshot).toByteArray(Charsets.UTF_8)
                        requireNotNull(context.contentResolver.openOutputStream(uri, "wt")).use { it.write(bytes) }
                    }.isSuccess
                }
            } finally { exporting = false }
        }
    }
    StyledScaffold(title = stringResource(R.string.audio_diagnostics_title), navigateBack = navigateBack) { top, bottom ->
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
            LazyColumn(
                modifier = Modifier.widthIn(max = 544.dp).fillMaxSize(),
                contentPadding = PaddingValues(start = 16.dp, end = 16.dp, top = top + 8.dp, bottom = bottom + 24.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp),
            ) {
                item {
                    RecordingToggle(state.enabled, archive::setEnabled)
                }
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(stringResource(R.string.audio_diagnostics_summary, state.assets.size, state.rowCount,
                            state.retainedBytes / 1024), style = MaterialTheme.typography.titleMedium)
                        if (!originalPro || state.audioRecordCount > 0) Text(
                            stringResource(if (state.audioRecordCount == 0) R.string.audio_diagnostics_no_audio
                            else R.string.audio_diagnostics_audio_count, state.audioRecordCount),
                            style = MaterialTheme.typography.bodyMedium)
                        Text(stringResource(R.string.audio_diagnostics_interpretation), style = MaterialTheme.typography.bodySmall)
                        if (state.evictedAssets > 0) Text(stringResource(R.string.audio_diagnostics_evicted, state.evictedAssets),
                            style = MaterialTheme.typography.bodySmall)
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        StyledButton(modifier = Modifier.weight(1f), enabled = hasRecords && !exporting,
                            onClick = {
                                pendingExport = state
                                exporting = true
                                exportResult = null
                                export.launch("librepods-mtic-${System.currentTimeMillis()}.json")
                            }) { Text(stringResource(R.string.audio_diagnostics_export)) }
                        StyledButton(modifier = Modifier.weight(1f), enabled = hasRecords && !exporting,
                            onClick = { archive.clear(); filter = ReportFilter.ALL; exportResult = null }) { Text(stringResource(R.string.audio_diagnostics_clear)) }
                    }
                }
                exportResult?.let { success -> item {
                    Text(stringResource(if (success) R.string.audio_diagnostics_exported else R.string.audio_diagnostics_export_failed),
                        style = MaterialTheme.typography.bodySmall)
                } }
                if (state.marks.isNotEmpty()) {
                    item {
                        FilterChip(selected = showMarks, onClick = { showMarks = !showMarks },
                            label = { Text(stringResource(R.string.watch_marks, state.marks.size)) })
                    }
                    if (showMarks) items(state.marks.asReversed()) { ListeningMarkRow(it) }
                }
                if (state.enabled) {
                    item {
                        LazyRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            items(ReportFilter.entries) { tab ->
                                FilterChip(selected = filter == tab, onClick = { filter = tab },
                                    label = { Text(stringResource(tab.label)) })
                            }
                        }
                    }
                }
                if (target != null && (!state.enabled || filter == ReportFilter.FIND_MY)) {
                    item(key = "find-my:${target.session}") {
                        FindMyEarbudsCard(target.info) { serviceCheck(target) }
                    }
                }
                if (state.enabled) {
                    if (filter == ReportFilter.FIND_MY && !originalPro) item {
                        // Android 13 devices can report the feature before the API 34 constant exists.
                        val hasUwb = remember(context) { context.packageManager.hasSystemFeature("android.hardware.uwb") }
                        Text(stringResource(if (hasUwb) R.string.reports_find_my_uwb
                            else R.string.reports_find_my_no_uwb), style = MaterialTheme.typography.bodyMedium)
                    }
                    if (filter == ReportFilter.RAW) {
                        items(state.assets.asReversed(), key = { "${it.asset.sessionId}:${it.asset.sequence}" }) {
                            DiagnosticAssetCard(it)
                        }
                    } else {
                        val reports = state.reports.asReversed().filter {
                            filter == ReportFilter.ALL || it.report.values.category() == filter
                        }
                        if (reports.isEmpty() && (filter != ReportFilter.FIND_MY || !originalPro)) item {
                            Text(stringResource(if (filter == ReportFilter.FIND_MY) R.string.reports_find_my_empty
                                else R.string.reports_unavailable), style = MaterialTheme.typography.bodyMedium)
                        }
                        items(reports, key = { "${it.sessionId}:${it.sequence}:${it.row}" }) { MticReportCard(it) }
                    }
                }
            }
        }
    }
}

@Composable
private fun FindMyEarbudsCard(info: AppleMetadata, serviceCheck: @Composable () -> Unit) {
    val firmware = info.publicFirmware
    val originalPro = info.model == AirPodsModel.AIRPODS_PRO_1
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(if (originalPro) R.string.reports_find_my_pro1_title
                else R.string.reports_find_my_pro3_title), style = MaterialTheme.typography.titleMedium)
            Text(stringResource(R.string.reports_find_my_model, info.modelNumber,
                firmware ?: stringResource(R.string.audio_diagnostics_unknown)), style = MaterialTheme.typography.labelLarge)
            if (originalPro) {
                val comparison = firmware?.let { FirmwareCatalog.compareBuilds(info.modelNumber, it, "4A400") }
                Text(stringResource(when {
                    comparison == null -> R.string.reports_find_my_pro1_version_unknown
                    comparison < 0 -> R.string.reports_find_my_pro1_older
                    else -> R.string.reports_find_my_pro1_supported
                }))
                Text(stringResource(R.string.reports_find_my_pro1_case), style = MaterialTheme.typography.bodyMedium)
                Text(stringResource(R.string.reports_find_my_pro1_reports), style = MaterialTheme.typography.bodySmall)
            } else {
                Text(stringResource(R.string.reports_find_my_pro3_case), style = MaterialTheme.typography.bodyMedium)
            }
            serviceCheck()
        }
    }
}

@Composable
private fun DiagnosticAssetCard(archived: ArchivedMticAsset) {
    val asset = archived.asset
    val context = LocalContext.current
    val received = remember(asset.completedAtMillis) {
        val date = Date(asset.completedAtMillis)
        "${DateFormat.getDateFormat(context).format(date)} ${DateFormat.getTimeFormat(context).format(date)}"
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(received, style = MaterialTheme.typography.titleSmall)
            Text(stringResource(R.string.audio_diagnostics_asset, asset.assetId, asset.endpointId,
                asset.peerModel ?: stringResource(R.string.audio_diagnostics_unknown),
                asset.activeFirmware ?: stringResource(R.string.audio_diagnostics_unknown)),
                style = MaterialTheme.typography.bodySmall)
            if (archived.retired) Text(stringResource(R.string.audio_diagnostics_previous_session),
                style = MaterialTheme.typography.bodySmall)
            val preview = asset.rows.sortedByDescending { asset.audioQuality(it) != null }.take(4)
            preview.forEach { row ->
                HorizontalDivider()
                val type = row.identity?.event?.let { "0x${it.toUInt().toString(16).padStart(8, '0')}" }
                    ?: stringResource(R.string.audio_diagnostics_unknown)
                Text(stringResource(R.string.audio_diagnostics_row, row.index + 1, type, row.payloadLength),
                    style = MaterialTheme.typography.labelMedium)
                if (asset.report(row) == null) Text(stringResource(R.string.audio_diagnostics_raw_only), style = MaterialTheme.typography.bodySmall)
                if (row.omissions.isNotEmpty()) Text(stringResource(R.string.audio_diagnostics_row_capped),
                    style = MaterialTheme.typography.bodySmall)
            }
            if (asset.rows.size > preview.size) Text(stringResource(R.string.audio_diagnostics_more_rows,
                asset.rows.size - preview.size), style = MaterialTheme.typography.bodySmall)
            if (asset.omittedRows > 0 || asset.globalMetadataOmitted) Text(
                stringResource(R.string.audio_diagnostics_asset_capped, asset.omittedRows), style = MaterialTheme.typography.bodySmall)
        }
    }
}

private enum class ReportFilter(val label: Int) {
    ALL(R.string.reports_all), AUDIO(R.string.reports_audio), CHARGE(R.string.reports_charge),
    CONNECTION(R.string.reports_connection), FIND_MY(R.string.reports_find_my), CONVERSATION(R.string.reports_conversation),
    SOUND(R.string.reports_sound), GESTURE(R.string.reports_gesture), RAW(R.string.reports_raw),
}

private fun MticValues.category() = when (this) {
    is MticValues.Audio -> ReportFilter.AUDIO
    is MticValues.Charge, is MticValues.DynamicCharge -> ReportFilter.CHARGE
    is MticValues.Connection -> ReportFilter.CONNECTION
    is MticValues.FindMyPairing, is MticValues.FindMyLidOpen,
    is MticValues.FindMyCasePairingDaily, is MticValues.FindMyCaseDaily -> ReportFilter.FIND_MY
    is MticValues.Conversation, is MticValues.ConversationDaily -> ReportFilter.CONVERSATION
    is MticValues.Volume, is MticValues.Dsp, is MticValues.InCaseCalibration -> ReportFilter.SOUND
    is MticValues.Stem, is MticValues.Swipe -> ReportFilter.GESTURE
}

@Composable
internal fun MticReportCard(entry: MticHistoryEntry) {
    val r = entry.report
    val value = r.values
    val title = when (value) {
        is MticValues.Audio -> R.string.reports_audio_title
        is MticValues.Charge -> R.string.reports_charge
        is MticValues.DynamicCharge -> R.string.reports_dynamic_title
        is MticValues.Connection -> R.string.reports_connection
        is MticValues.FindMyPairing -> R.string.reports_find_my_pairing
        is MticValues.FindMyLidOpen -> R.string.reports_find_my_lid
        is MticValues.FindMyCasePairingDaily -> R.string.reports_find_my_case_pairing
        is MticValues.FindMyCaseDaily -> R.string.reports_find_my_case
        is MticValues.Conversation -> R.string.reports_conversation
        is MticValues.ConversationDaily -> R.string.reports_daily_title
        is MticValues.Volume -> R.string.reports_volume_title
        is MticValues.Dsp -> R.string.reports_dsp_title
        is MticValues.InCaseCalibration -> R.string.reports_in_case_title
        is MticValues.Stem -> R.string.reports_stem_title
        is MticValues.Swipe -> R.string.reports_swipe_title
    }
    Card(Modifier.fillMaxWidth()) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(stringResource(title), style = MaterialTheme.typography.titleMedium)
            Text(stringResource(R.string.reports_received, DateFormat.format("MMM d · HH:mm:ss", entry.offeredAtMillis),
                entry.connectionGeneration), style = MaterialTheme.typography.labelMedium)
            val side = r.side
            val role = r.role
            if (value is MticValues.FindMyPairing || value is MticValues.FindMyLidOpen) {
                val source = when (side) {
                    1 -> R.string.reports_find_my_right_source
                    2 -> R.string.reports_find_my_left_source
                    else -> R.string.reports_find_my_unknown_source
                }
                Text(stringResource(source), style = MaterialTheme.typography.bodySmall)
            } else if (side != null && role != null) {
                Text(stringResource(R.string.reports_role, side, role), style = MaterialTheme.typography.bodySmall)
            }
            if (entry.retired || entry.previousRoute) {
                val status = if (entry.retired) R.string.audio_diagnostics_previous_session else R.string.watch_previous_route
                Text(stringResource(status), style = MaterialTheme.typography.bodySmall)
            }
            HorizontalDivider()
            when (value) {
                is MticValues.Audio -> AudioReport(value, entry)
                is MticValues.Charge -> {
                    Text(stringResource(R.string.reports_charge_time, value.minutes, value.source))
                    listOf(R.string.reports_case to value.case, R.string.reports_left to value.left,
                        R.string.reports_right to value.right).forEach { (label, levels) ->
                        if (levels != null) Text(stringResource(R.string.reports_charge_pair,
                            stringResource(label), levels.start, levels.end))
                    }
                }
                is MticValues.DynamicCharge -> Text(stringResource(R.string.reports_dynamic,
                    value.requests, value.sessions, value.sessionsWithoutUtc))
                is MticValues.Connection -> Text(stringResource(R.string.reports_connection_details, value.devices,
                    value.connectionsSinceBoot, value.timeouts, value.event, value.status, value.trigger,
                    value.state, value.audioState, value.sinceSwapRaw))
                is MticValues.InCaseCalibration -> {
                    Text(stringResource(R.string.reports_in_case_codes, value.stateRaw, value.toneCodeRaw))
                    Text(stringResource(R.string.reports_in_case_note), style = MaterialTheme.typography.bodySmall)
                    SelfCheckRow(stringResource(R.string.reports_in_case_hz),
                        stringResource(R.string.reports_in_case_ratio), stringResource(R.string.reports_in_case_distortion))
                    value.tones.forEach { tone ->
                        SelfCheckRow(tone.hz.toString(), tone.frequencyRatioRaw.toString(), tone.distortionRaw.toString())
                    }
                }
                is MticValues.FindMyPairing -> {
                    FindMyBud(R.string.reports_left, value.leftRaw)
                    FindMyBud(R.string.reports_right, value.rightRaw)
                    FindMyCase(value.caseRaw)
                    val local = when (side) {
                        1 -> value.rightRaw
                        2 -> value.leftRaw
                        else -> null
                    }
                    val sourceCheck = when {
                        value.sourceRoleRaw == 0 && local in listOf(2, 0x12, 0x22) -> R.string.reports_find_my_source_unpaired
                        value.sourceRoleRaw == 1 && local == 1 -> R.string.reports_find_my_source_matched
                        value.sourceRoleRaw == 2 && local == 1 -> R.string.reports_find_my_source_unconfirmed
                        else -> R.string.reports_find_my_unknown
                    }
                    Text(stringResource(R.string.reports_find_my_updates,
                        findMyFlag(value.otherBudSyncRaw), findMyFlag(value.caseSyncRaw),
                        stringResource(sourceCheck), value.sourceRoleRaw, findMyFlag(value.utpRaw)),
                        style = MaterialTheme.typography.bodySmall)
                }
                is MticValues.FindMyLidOpen -> {
                    // This row is relative to the sender. PairingV2 above already uses physical order.
                    when (side) {
                        1 -> {
                            FindMyBud(R.string.reports_left, value.otherBudRaw)
                            FindMyBud(R.string.reports_right, value.reportingBudRaw)
                        }
                        2 -> {
                            FindMyBud(R.string.reports_left, value.reportingBudRaw)
                            FindMyBud(R.string.reports_right, value.otherBudRaw)
                        }
                        else -> {
                            FindMyBud(R.string.reports_find_my_reporting, value.reportingBudRaw)
                            FindMyBud(R.string.reports_find_my_other, value.otherBudRaw)
                        }
                    }
                    FindMyCase(value.caseRaw)
                }
                is MticValues.FindMyCasePairingDaily -> {
                    Text(stringResource(R.string.reports_find_my_case_counts, value.successCount, value.failureCount))
                    val reason = if (value.savedUnpairReasonRaw == 0) stringResource(R.string.reports_find_my_no_reason)
                        else stringResource(R.string.reports_find_my_saved_reason, value.savedUnpairReasonRaw)
                    Text(reason, style = MaterialTheme.typography.bodySmall)
                    Text(stringResource(R.string.reports_find_my_case_note), style = MaterialTheme.typography.bodySmall)
                }
                is MticValues.FindMyCaseDaily -> {
                    Text(stringResource(R.string.reports_find_my_activity, value.findingCount, value.findingSeconds,
                        value.rangingCount, value.rangingSeconds))
                    Text(stringResource(R.string.reports_find_my_sounds, value.findingSoundCount,
                        value.rangingSoundCount, value.ownerSoundCount), style = MaterialTheme.typography.bodySmall)
                }
                is MticValues.Conversation -> Text(stringResource(R.string.reports_conversation_details, value.seconds,
                    value.falseTransitions, value.modeChangeMs, value.quiesceMs, value.endReason))
                is MticValues.ConversationDaily -> Text(stringResource(R.string.reports_daily, value.triggers,
                    value.sessionSeconds, value.pauses, value.pauseSeconds, value.callPauses, value.sourcePauses,
                    value.falseStarts, value.falseTransitions))
                is MticValues.Volume -> Text(stringResource(R.string.reports_volume, value.manual, value.automatic,
                    value.more, value.less, value.undo))
                is MticValues.Dsp -> Text(stringResource(R.string.reports_dsp, value.worn, value.adaptations,
                    value.freezes, value.hostCode, value.ancCode, value.noiseRaw, value.attenuationRaw, value.windRaw))
                is MticValues.Stem -> Text(stringResource(R.string.reports_stem,
                    value.event, value.action, value.error, value.durationRaw, value.peakRaw))
                is MticValues.Swipe -> Text(stringResource(R.string.reports_swipe,
                    value.event, value.action, value.error, value.consecutive, value.predictionRaw,
                    value.startRaw, value.endRaw, value.peakRaw))
            }
            if (value.category() == ReportFilter.FIND_MY) {
                Text(stringResource(R.string.reports_find_my_history), style = MaterialTheme.typography.bodySmall)
            }
        }
    }
}

@Composable
private fun SelfCheckRow(tone: String, ratio: String, distortion: String) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Text(tone, Modifier.weight(0.8f), style = MaterialTheme.typography.bodySmall)
        Text(ratio, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
        Text(distortion, Modifier.weight(1f), style = MaterialTheme.typography.bodySmall)
    }
}

@Composable
private fun findMyFlag(raw: Int) = when (raw) {
    0 -> stringResource(R.string.reports_find_my_no)
    1 -> stringResource(R.string.reports_find_my_yes)
    else -> stringResource(R.string.reports_find_my_unknown_flag, raw)
}

@Composable
private fun FindMyBud(label: Int, code: Int) {
    val state = when (code) {
        0x01 -> R.string.reports_find_my_paired
        0x02 -> R.string.reports_find_my_unpaired
        0x12 -> R.string.reports_find_my_reset
        0x22 -> R.string.reports_find_my_reason_two
        else -> R.string.reports_find_my_unknown
    }
    Text(stringResource(R.string.reports_find_my_component, stringResource(label), stringResource(state), code))
}

@Composable
private fun FindMyCase(code: Int) {
    // The case has its own saved reason table. A reason can outlive a change of state.
    val state = when (code and 0x0f) {
        1 -> R.string.reports_find_my_paired
        9 -> R.string.reports_find_my_disabled
        2 -> when (code) {
            0x22 -> R.string.reports_find_my_unpair_command
            0x32 -> R.string.reports_find_my_reset
            0x42 -> R.string.reports_find_my_no_record
            0x52 -> R.string.reports_find_my_newer_bud
            else -> R.string.reports_find_my_unpaired
        }
        else -> R.string.reports_find_my_unknown
    }
    Text(stringResource(R.string.reports_find_my_component, stringResource(R.string.reports_case),
        stringResource(state), code))
}

@Composable
private fun AudioReport(audio: MticValues.Audio, entry: MticHistoryEntry) {
    val nearby = entry.nearbyPlayback
    nearby?.listeningId?.let { Text(stringResource(R.string.watch_nearby, it), style = MaterialTheme.typography.labelLarge) }
    Text(if (nearby == null) stringResource(R.string.reports_unassigned)
        else stringResource(R.string.reports_nearby, entry.offeredAtMillis - nearby.stoppedAtMillis,
            nearby.stoppedAtMillis - nearby.startedAtMillis, nearby.primary),
        style = MaterialTheme.typography.bodyMedium)
    if (audio.timingLayout) {
        Text(stringResource(R.string.reports_timing), style = MaterialTheme.typography.titleSmall)
        val ranges = listOf("10–100", "110–200", "210–400", "410–800", "810+")
        audio.raw73.forEachIndexed { index, count ->
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                Text(stringResource(R.string.reports_ms, ranges[index]), style = MaterialTheme.typography.bodyMedium)
                Text(count.toString(), style = MaterialTheme.typography.labelLarge)
            }
        }
        Text(stringResource(R.string.reports_caution), style = MaterialTheme.typography.bodySmall)
    } else Text(stringResource(R.string.reports_raw_timing), style = MaterialTheme.typography.bodySmall)
    Text(stringResource(R.string.reports_audio_details, audio.stream, audio.codec, audio.durationRaw,
        audio.silentPackets, audio.loudPackets, audio.swapRequests, audio.swapsCompleted),
        style = MaterialTheme.typography.bodySmall)
}
