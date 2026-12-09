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
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Card
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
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
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.aacp.ArchivedMticAsset
import me.kavishdevar.librepods.core.bluetooth.aacp.MticAudioQuality
import me.kavishdevar.librepods.core.bluetooth.aacp.MticDiagnosticsArchive
import me.kavishdevar.librepods.core.bluetooth.aacp.MticDiagnosticsExport
import me.kavishdevar.librepods.core.bluetooth.aacp.MticDiagnosticsState
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.styledToggle

/** Observes the existing UARP session; opening this screen never sends a request. */
@Composable
fun AudioDiagnosticsScreen(archive: MticDiagnosticsArchive, navigateBack: (() -> Unit)? = null) {
    val state by archive.state.collectAsState()
    val context = LocalContext.current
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
                    StyledList(description = stringResource(R.string.audio_diagnostics_opt_in_description)) {
                        styledToggle(label = stringResource(R.string.audio_diagnostics_capture), checked = state.enabled,
                            onCheckedChange = archive::setEnabled)
                    }
                }
                item {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(stringResource(R.string.audio_diagnostics_summary, state.assets.size, state.rowCount,
                            state.retainedBytes / 1024), style = MaterialTheme.typography.titleMedium)
                        Text(stringResource(if (state.audioRecordCount == 0) R.string.audio_diagnostics_no_audio
                            else R.string.audio_diagnostics_audio_count, state.audioRecordCount),
                            style = MaterialTheme.typography.bodyMedium)
                        Text(stringResource(R.string.audio_diagnostics_interpretation), style = MaterialTheme.typography.bodySmall)
                        if (state.evictedAssets > 0) Text(stringResource(R.string.audio_diagnostics_evicted, state.evictedAssets),
                            style = MaterialTheme.typography.bodySmall)
                    }
                }
                item {
                    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        StyledButton(modifier = Modifier.weight(1f), enabled = state.assets.isNotEmpty() && !exporting,
                            onClick = {
                                pendingExport = state
                                exporting = true
                                exportResult = null
                                export.launch("librepods-mtic-${System.currentTimeMillis()}.json")
                            }) { Text(stringResource(R.string.audio_diagnostics_export)) }
                        StyledButton(modifier = Modifier.weight(1f), enabled = state.assets.isNotEmpty() && !exporting,
                            onClick = archive::clear) { Text(stringResource(R.string.audio_diagnostics_clear)) }
                    }
                }
                exportResult?.let { success -> item {
                    Text(stringResource(if (success) R.string.audio_diagnostics_exported else R.string.audio_diagnostics_export_failed),
                        style = MaterialTheme.typography.bodySmall)
                } }
                items(state.assets.asReversed(), key = { "${it.asset.sessionId}:${it.asset.sequence}" }) {
                    DiagnosticAssetCard(it)
                }
            }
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
                val audio = asset.audioQuality(row)
                if (audio != null) Histogram(audio)
                else Text(stringResource(R.string.audio_diagnostics_raw_only), style = MaterialTheme.typography.bodySmall)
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

@Composable
private fun Histogram(quality: MticAudioQuality) {
    val columns = listOf("1", "2–3", "4–7", "8+")
    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
        Text(stringResource(R.string.audio_diagnostics_run_length), Modifier.weight(1.3f), style = MaterialTheme.typography.labelSmall)
        columns.forEach { Text(it, Modifier.weight(1f), style = MaterialTheme.typography.labelSmall) }
    }
    listOf(R.string.audio_diagnostics_plc to quality.plc, R.string.audio_diagnostics_gap to quality.gap).forEach { (label, bins) ->
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(stringResource(label), Modifier.weight(1.3f), style = MaterialTheme.typography.bodySmall)
            bins.forEach { Text(it.toString(), Modifier.weight(1f), style = MaterialTheme.typography.bodySmall) }
        }
    }
    Text(stringResource(R.string.audio_diagnostics_plc_last_bin), style = MaterialTheme.typography.labelSmall)
}
