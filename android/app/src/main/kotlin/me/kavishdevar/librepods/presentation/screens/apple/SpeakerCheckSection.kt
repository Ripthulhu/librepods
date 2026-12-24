/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.SoundEffectOnInteraction
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import java.io.IOException
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.att.SpeakerCheckOutcome
import me.kavishdevar.librepods.core.bluetooth.att.types.SpeakerReading
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.ComponentStatus
import me.kavishdevar.librepods.core.devices.SavedDiagnosticsTarget
import me.kavishdevar.librepods.core.devices.readSpeakerCheck
import me.kavishdevar.librepods.core.devices.requestSpeakerCheck
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledListItemOrientation
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.presentation.viewmodel.AppleViewModel
import me.kavishdevar.librepods.utils.SpeakerCheckStore
import me.kavishdevar.librepods.utils.SpeakerChecks

internal enum class SpeakerAction { START, READ, KEEP, RESET, LOAD }

@Composable
internal fun SpeakerCheckSection(
    viewModel: AppleViewModel, device: AppleDevice, target: SavedDiagnosticsTarget, state: AppleState,
) {
    val scope = rememberCoroutineScope()
    val store = remember(target.pair) { SpeakerCheckStore(device.context.noBackupFilesDir, target.pair) }
    var checks by remember { mutableStateOf<SpeakerChecks?>(null) }
    var unreadable by remember { mutableStateOf<SpeakerCheckStore.Unreadable?>(null) }
    var busy by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<Int?>(null) }
    fun reloadRequired() {
        checks = null
        message = R.string.speaker_reload
    }
    fun perform(action: SpeakerAction) {
        if (busy) return
        val expected = checks
        val damaged = unreadable
        if ((action == SpeakerAction.START || action == SpeakerAction.READ) && !viewModel.hearingEditorsIdle()) {
            message = R.string.speaker_unavailable
            return
        }
        busy = true
        message = null
        scope.launch {
            try {
                val (live, notice) = withContext(Dispatchers.IO) {
                    val result = if (expected != null && action != SpeakerAction.LOAD) {
                        device.performSpeakerAction(target, store, expected, action)
                    } else if (action == SpeakerAction.RESET && damaged != null && !store.clearUnreadable(damaged)) {
                        R.string.speaker_refresh
                    } else null
                    store.read() to result
                }
                unreadable = null
                checks = live
                message = notice
            } catch (cancelled: CancellationException) {
                throw cancelled
            } catch (invalid: SpeakerCheckStore.Unreadable) {
                checks = null
                unreadable = invalid
                message = R.string.speaker_damaged
            } catch (expected: IOException) {
                reloadRequired()
            } catch (expected: SecurityException) {
                reloadRequired()
            } catch (expected: IllegalArgumentException) {
                reloadRequired()
            } catch (expected: IllegalStateException) {
                reloadRequired()
            } finally {
                busy = false
            }
        }
    }
    LaunchedEffect(store) { perform(SpeakerAction.LOAD) }
    val worn = state.liveWearReport && state.componentState.any { it.status == ComponentStatus.IN_EAR }
    val needsCheck = checks != null && checks?.second == null
    val hint = if (needsCheck && worn && !busy) R.string.speaker_worn else message
    SpeakerCheckPanel(checks, busy, hint, ::perform)
}

private suspend fun AppleDevice.performSpeakerAction(
    target: SavedDiagnosticsTarget, store: SpeakerCheckStore, checks: SpeakerChecks, action: SpeakerAction,
): Int? {
    if (store.read() != checks) return R.string.speaker_refresh
    when (action) {
        SpeakerAction.START -> return startSpeakerCheck(target, store, checks)
        SpeakerAction.READ -> {
            val request = checks.pending ?: return R.string.speaker_refresh
            if (!request.current(System.currentTimeMillis())) return R.string.speaker_expired
            val record = readSpeakerCheck(target) ?: return R.string.speaker_unavailable
            val next = checks.observe(record, System.currentTimeMillis())
            if (checks == next) return R.string.speaker_unchanged
            if (!store.change(checks, next)) return R.string.speaker_refresh
        }
        SpeakerAction.KEEP -> if (!store.change(checks, checks.keepPartial())) return R.string.speaker_refresh
        SpeakerAction.RESET -> if (!store.change(checks, SpeakerChecks())) return R.string.speaker_refresh
        SpeakerAction.LOAD -> Unit
    }
    return null
}

private suspend fun AppleDevice.startSpeakerCheck(
    target: SavedDiagnosticsTarget, store: SpeakerCheckStore, checks: SpeakerChecks,
): Int? {
    var pending: SpeakerChecks? = null
    var resolved = false
    val outcome = requestSpeakerCheck(target, resolve = {
        resolved = store.resolve(requireNotNull(pending), it)
    }) { dates ->
        val next = checks.begin(dates, System.currentTimeMillis())
        store.change(checks, next).also { if (it) pending = next }
    }
    if (pending == null) return R.string.speaker_unavailable
    if (!resolved) return R.string.speaker_refresh
    return when (outcome) {
        SpeakerCheckOutcome.NOT_SENT -> R.string.speaker_unavailable
        SpeakerCheckOutcome.REJECTED -> R.string.speaker_rejected
        SpeakerCheckOutcome.UNCONFIRMED, SpeakerCheckOutcome.ACCEPTED -> null
    }
}

@Composable
internal fun SpeakerCheckPanel(
    checks: SpeakerChecks?, busy: Boolean, notice: Int?, onAction: (SpeakerAction) -> Unit,
) {
    var confirm by remember { mutableStateOf<SpeakerAction?>(null) }
    LifecycleEventEffect(Lifecycle.Event.ON_PAUSE) { confirm = null }
    val request = checks?.pending
    val current = checks?.second ?: request?.partial
    val worn = notice == R.string.speaker_worn
    var expired by remember(request) { mutableStateOf(request?.current(System.currentTimeMillis()) == false) }
    LaunchedEffect(request) {
        if (request != null) {
            delay(request.remainingMillis(System.currentTimeMillis()))
            expired = true
        }
    }
    LaunchedEffect(worn) { if (worn && confirm == SpeakerAction.START) confirm = null }
    val prompt = when {
        busy -> R.string.speaker_working
        checks == null -> null
        expired -> R.string.speaker_expired
        request?.partial != null -> R.string.speaker_partial
        request?.accepted == true -> R.string.speaker_wait
        request != null -> R.string.speaker_uncertain
        checks.second != null -> R.string.speaker_complete
        checks.first != null -> R.string.speaker_again
        else -> R.string.speaker_intro
    }
    SoundEffectOnInteraction(enabled = false) {
        StyledList(title = stringResource(R.string.speaker_title),
            description = if (checks?.first != null || current != null) stringResource(R.string.speaker_detail) else null,
            key = Triple(checks, busy, notice to expired)) {
            val first = checks?.first
            if (first != null || current != null) {
                for (left in listOf(true, false)) {
                    val one = if (left) first?.left else first?.right
                    val two = if (left) current?.left else current?.right
                    val reading = when {
                        first == null -> speakerReading(two)
                        current == null -> speakerReading(one)
                        else -> stringResource(R.string.speaker_compare, speakerReading(one), speakerReading(two))
                    }
                    styledListItem(contentText = stringResource(if (left) R.string.left else R.string.right),
                        supportingText = reading, orientation = StyledListItemOrientation.Vertical)
                }
                if (first?.requestConfirmed == false || current?.requestConfirmed == false) {
                    styledListItem(contentText = stringResource(R.string.speaker_unconfirmed_result))
                }
            }
            val status = if (expired) R.string.speaker_expired else notice ?: prompt
            if (status != null) {
                styledListItem(modifier = Modifier.semantics { liveRegion = LiveRegionMode.Polite },
                    contentText = stringResource(status),
                    supportingText = if (request != null && status != prompt && !expired)
                        prompt?.let { stringResource(it) } else null,
                    orientation = StyledListItemOrientation.Vertical)
            }
            if (!busy) {
                when {
                    checks == null -> styledListItem(contentText = stringResource(R.string.speaker_load),
                        onClick = { onAction(SpeakerAction.LOAD) })
                    request != null -> {
                        if (!expired && !worn) styledListItem(contentText = stringResource(R.string.speaker_read),
                            onClick = { onAction(SpeakerAction.READ) })
                        if (request.partial != null) styledListItem(contentText = stringResource(R.string.speaker_keep),
                            onClick = { onAction(SpeakerAction.KEEP) })
                    }
                    checks.second == null && !worn -> styledListItem(contentText = stringResource(
                        if (first == null) R.string.speaker_first else R.string.speaker_second),
                        onClick = { confirm = SpeakerAction.START })
                }
                if (first != null || request != null || notice == R.string.speaker_damaged) {
                    styledListItem(contentText = stringResource(R.string.speaker_clear),
                        onClick = { confirm = SpeakerAction.RESET })
                }
            }
        }
        confirm?.takeUnless { it == SpeakerAction.START && worn }?.let { action ->
            val start = action == SpeakerAction.START
            val title = stringResource(if (start) R.string.speaker_confirm else R.string.speaker_clear)
            val button = stringResource(if (start) R.string.speaker_send else R.string.speaker_clear)
            AlertDialog(onDismissRequest = { confirm = null },
                title = { Text(title) },
                text = { Text(stringResource(if (start) R.string.speaker_instructions else R.string.speaker_clear_detail)) },
                confirmButton = { TextButton(onClick = { confirm = null; onAction(action) }) { Text(button) } },
                dismissButton = { TextButton(onClick = { confirm = null }) { Text(stringResource(R.string.cancel)) } })
        }
    }
}

@Composable
private fun speakerReading(value: SpeakerReading?): String {
    if (value == null) return stringResource(R.string.speaker_missing)
    val flag = stringResource(if (value.speakerFault) R.string.speaker_fault else R.string.speaker_pass)
    val score = value.score?.let { stringResource(R.string.speaker_score, it) } ?: stringResource(R.string.speaker_no_score)
    return stringResource(R.string.speaker_rating, flag, score)
}
