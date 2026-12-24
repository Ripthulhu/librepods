/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.ContentResolver
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.BuildConfig
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Status
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.DeviceComponent
import me.kavishdevar.librepods.core.devices.FindMyServiceTarget
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton

private enum class ReportImport { IDLE, PICKING, READING, FAILED }

private sealed interface OwnerRead {
    class Request : OwnerRead
    class Complete(val report: FindMyRegistration.Result?) : OwnerRead
    data object Failed : OwnerRead
}

// Provider, parser and ABI failures may contain private report data. Publish only the failure state.
private inline fun <T> readRegistrationOr(failed: T, read: () -> T): T =
    runCatching(read).getOrElse { cause ->
        when (cause) {
            is CancellationException -> throw cause
            is LinkageError, is Exception -> failed
            else -> throw cause
        }
    }

@Composable
internal fun FindMyRegistrationCheck(
    target: FindMyServiceTarget,
    connected: Boolean,
    owner: FindMyOwner = RustpushRecords,
) {
    if (!connected || target.info.model != AirPodsModel.AIRPODS_PRO_3) return
    // Neither requests nor results survive a new connection, a bud switch or a metadata change.
    key(target, owner) {
        var state by remember { mutableStateOf(ReportImport.IDLE) }
        var result by remember { mutableStateOf<FindMyRegistration.Result?>(null) }
        val scope = rememberCoroutineScope()
        val context = LocalContext.current
        val resolver = context.contentResolver
        // The picker leaves the foreground. Invalidate live reads independently of picker state.
        val lifecycle by LocalLifecycleOwner.current.lifecycle.currentStateFlow.collectAsState()
        val revision by owner.changes.collectAsState()
        var generation by remember(lifecycle, revision) { mutableLongStateOf(0L) }
        LaunchedEffect(lifecycle, revision) {
            if (lifecycle == Lifecycle.State.RESUMED && target.info.hasOwnerSerials()) {
                generation = withContext(Dispatchers.IO) { owner.generation() }
            }
        }
        var live by remember(lifecycle, revision, generation) { mutableStateOf<OwnerRead?>(null) }
        val request = live
        if (request is OwnerRead.Request) {
            val expected = generation
            LaunchedEffect(request) {
                val response = withContext(Dispatchers.IO) {
                    readRegistrationOr<OwnerRead>(OwnerRead.Failed) {
                        OwnerRead.Complete(owner.compareCurrent(expected, target.info))
                    }
                }
                // A cancel tap can arrive before Compose disposes this effect.
                if (live === request && owner.changes.value == revision) live = response
            }
        }
        val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            if (state != ReportImport.PICKING) return@rememberLauncherForActivityResult
            if (uri == null) {
                state = ReportImport.IDLE
                return@rememberLauncherForActivityResult
            }
            state = ReportImport.READING
            scope.launch {
                state = readRegistrationOr(ReportImport.FAILED) {
                    result = withContext(Dispatchers.IO) {
                        require(uri.scheme == ContentResolver.SCHEME_CONTENT)
                        val binary = BuildConfig.FIND_MY_RUST && resolver.getType(uri) == "application/x-protobuf"
                        requireNotNull(resolver.openInputStream(uri)).use {
                            if (binary) RustpushRecords.compare(it.readNBytes(8193), target.info)
                            else readFindMyRegistration(it, target.info)
                        }
                    }
                    ReportImport.IDLE
                }
            }
        }
        val reading = live is OwnerRead.Request
        val idle = !reading && (state == ReportImport.IDLE || state == ReportImport.FAILED)
        if (generation > 0) {
            StyledButton(enabled = idle || reading, onClick = {
                result = null
                state = ReportImport.IDLE
                live = if (reading) null else OwnerRead.Request()
            }) {
                Text(stringResource(if (reading) R.string.find_my_owner_cancel else R.string.find_my_owner_check))
            }
        }
        StyledButton(enabled = idle, onClick = {
            // Browser sign-in has no result callback. Retire the last file comparison before leaving.
            live = null
            result = null
            state = ReportImport.IDLE
            context.openFindDevices()
        }) {
            Text(stringResource(R.string.find_airpods_icloud))
        }
        Text(stringResource(R.string.find_my_registration_browser), style = MaterialTheme.typography.bodyMedium)
        StyledButton(enabled = idle, onClick = {
            live = null
            result = null
            state = ReportImport.PICKING
            runCatching {
                picker.launch(if (BuildConfig.FIND_MY_RUST) arrayOf("application/json", "application/x-protobuf")
                    else arrayOf("application/json"))
            }.onFailure { cause ->
                if (cause !is RuntimeException) throw cause
                state = ReportImport.FAILED
            }
        }) {
            Text(stringResource(if (state == ReportImport.READING) R.string.find_my_registration_reading
                else R.string.find_my_registration_compare))
        }
        val report = (live as? OwnerRead.Complete)?.report ?: result
        if (report == null) {
            val hint = when {
                reading -> R.string.find_my_owner_reading
                live is OwnerRead.Failed -> R.string.find_my_owner_failed
                live is OwnerRead.Complete -> R.string.find_my_owner_missing
                state == ReportImport.FAILED && BuildConfig.FIND_MY_RUST -> R.string.find_my_registration_native_failed
                state == ReportImport.FAILED -> R.string.find_my_registration_failed
                BuildConfig.FIND_MY_RUST -> R.string.find_my_registration_native_help
                else -> R.string.find_my_registration_help
            }
            Text(stringResource(hint), style = MaterialTheme.typography.bodyMedium)
        } else {
            Text(stringResource(if (report.consistent) R.string.find_my_registration_consistent
                else R.string.find_my_registration_unconfirmed), style = MaterialTheme.typography.titleSmall)
            PartStatus(R.string.reports_left, report.parts[DeviceComponent.LEFT])
            PartStatus(R.string.reports_right, report.parts[DeviceComponent.RIGHT])
            PartStatus(R.string.reports_case, report.parts[DeviceComponent.CASE])
            Text(stringResource(when (report.networkEnabled) {
                true -> R.string.find_my_registration_network_on
                false -> R.string.find_my_registration_network_off
                null -> R.string.find_my_registration_network_unknown
            }), style = MaterialTheme.typography.bodyMedium)
            Text(stringResource(R.string.find_my_registration_limits), style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun PartStatus(part: Int, status: Status?) {
    val label = when (status) {
        Status.MATCH -> R.string.find_my_registration_match
        Status.MISSING, null -> R.string.find_my_registration_missing
        Status.UNPAIRED -> R.string.reports_find_my_unpaired
        Status.LOCKED -> R.string.find_my_registration_locked
        Status.UNKNOWN -> R.string.reports_find_my_unknown
        Status.CONFLICT -> R.string.find_my_registration_conflict
    }
    Text(stringResource(R.string.find_my_registration_part, stringResource(part), stringResource(label)),
        style = MaterialTheme.typography.bodyMedium)
}
