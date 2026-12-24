/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.*
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.SoundEffectOnInteraction
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import me.kavishdevar.librepods.BuildConfig
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.R as CoreR
import me.kavishdevar.librepods.core.bluetooth.aacp.EarTipFit
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.checkEarTipFit
import me.kavishdevar.librepods.core.devices.fitPrimaryGeneration
import me.kavishdevar.librepods.core.devices.hearingBackupPair
import me.kavishdevar.librepods.core.devices.wearingBothForFit
import me.kavishdevar.librepods.core.devices.readyForHearingBench
import me.kavishdevar.librepods.presentation.components.primitives.MaterialButtonStyle
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.viewmodel.AppleViewModel
import me.kavishdevar.librepods.utils.EarTipFitPlayer
import me.kavishdevar.librepods.utils.EarTipFitPlayer.Outcome
import me.kavishdevar.librepods.utils.MeshEvent
import me.kavishdevar.librepods.utils.SealHistoryStore
import me.kavishdevar.librepods.utils.TipSizes

internal sealed interface SealView {
    object Ready : SealView
    object Preparing : SealView
    object Playing : SealView
    data class Notice(val message: Int) : SealView
    data class Measured(
        val verdict: EarTipFit.Standalone,
        val scores: SealScores,
        val previous: SealScores? = null,
        val filterRows: String? = null,
        val meshEvent: MeshEvent? = null,
    ) : SealView
}

internal data class SealScores(val left: Float, val right: Float)

// Unitless response of the fitted filter. Preserve Float32 precision for comparisons.
private fun EarTipFit.Result.filterRows(): String? {
    val l = left.filterPower
    val r = right.filterPower
    if (l.size != 20 || r.size != 20) return null
    fun Float.cell() = if (isFinite() && this >= 0f) toString() else ""
    return buildString {
        append("bin,left,right")
        for (i in l.indices) append("\n$i,${l[i].cell()},${r[i].cell()}")
    }
}

internal fun sealView(
    outcome: Outcome?, result: EarTipFit.Result?, showFilter: Boolean = false, previous: SealScores? = null,
): SealView = when (outcome) {
    Outcome.COMPLETE -> when {
        result == null -> SealView.Notice(R.string.seal_no_result)
        else -> EarTipFit.standalone(result)?.let {
            SealView.Measured(it, SealScores(result.left.seal, result.right.seal), previous,
                if (showFilter) result.filterRows() else null)
        }
            ?: SealView.Notice(R.string.seal_inconclusive)
    }
    Outcome.UNAVAILABLE -> SealView.Notice(R.string.seal_missing)
    Outcome.MUTED -> SealView.Notice(R.string.seal_muted)
    Outcome.CHANGED -> SealView.Notice(R.string.seal_changed)
    Outcome.RESTORE_FAILED -> SealView.Notice(R.string.seal_restore_failed)
    Outcome.VOLUME -> SealView.Notice(R.string.seal_volume)
    Outcome.INTERRUPTED -> SealView.Notice(R.string.seal_interrupted)
    Outcome.BLOCKED, null -> SealView.Notice(R.string.seal_busy)
}

@Composable
internal fun AcousticSealScreen(viewModel: AppleViewModel, navigateBack: (() -> Unit)?) {
    val device = viewModel.hearingBackupDevice
    val state by device.state.collectAsState()
    val connection by device.connectionState.collectAsState()
    val address = device.macAddress.value
    // Keep a failed restore visible through Stop and temporary route or wear changes.
    var volumeUnconfirmed by remember(device, address) { mutableStateOf(false) }
    val session = state.controlSession
    val pair = remember(address, session, state.liveFirmwareMetadata) { state.hearingBackupPair(address) }
    val history = remember(device, pair) {
        pair?.let { SealLog(SealHistoryStore(device.context.noBackupFilesDir, it)) }
    }
    LaunchedEffect(history) { history?.load() }
    var showHistory by remember(history) { mutableStateOf(false) }
    val historyScope = rememberCoroutineScope()
    val primary = state.fitPrimaryGeneration
    val blind = if (BuildConfig.HEARING_BENCH) blindComparisons.forPair(pair) else null
    val unavailable = when {
        connection != ConnectionState.CONNECTED || state.liveFirmwareMetadata == null -> R.string.seal_connect
        state.liveFirmwareMetadata?.publicFirmware != "9B47" -> R.string.seal_firmware
        pair == null -> R.string.seal_connect
        !state.wearingBothForFit() -> R.string.seal_wear
        primary == null -> R.string.seal_wait_primary
        !state.localControlPermitted -> R.string.seal_busy
        else -> null
    }
    // Reseating a tip can interrupt wear detection. Never carry the comparison into another session.
    var previous by remember(device, pair, session, state.stemActionGeneration, state.budRoleRaw.firstOrNull()) {
        mutableStateOf<SealScores?>(null)
    }
    key(device, pair, session, state.stemActionGeneration, state.budRoleRaw.firstOrNull(), unavailable) {
        val scope = rememberCoroutineScope()
        val lifecycle = LocalLifecycleOwner.current.lifecycle
        val window = LocalWindowInfo.current
        val checks = remember(scope, window, lifecycle, viewModel) {
            SealChecks(scope) {
                window.isWindowFocused && lifecycle.currentState == Lifecycle.State.RESUMED &&
                    (!BuildConfig.HEARING_BENCH || !blindComparisons.running)
            }
        }
        var view by remember { mutableStateOf<SealView>(SealView.Ready) }
        fun stop() {
            if (checks.running == SealCheck.FIT) view = SealView.Notice(R.string.seal_interrupted)
            checks.stop()
        }
        LifecycleEventEffect(Lifecycle.Event.ON_PAUSE) { stop() }
        LaunchedEffect(window.isWindowFocused) {
            if (!window.isWindowFocused) stop()
        }
        fun startTest() {
            if (checks.busy || unavailable != null || showHistory) return
            if (pair == null || primary == null || history?.busy == true) return
            if (!viewModel.hearingEditorsIdle()) {
                view = SealView.Notice(R.string.seal_busy)
                return
            }
            val selection = history?.tips ?: TipSizes()
            checks.start(SealCheck.FIT) {
                volumeUnconfirmed = false
                view = SealView.Preparing
                try {
                    var outcome: Outcome? = null
                    val result = device.checkEarTipFit(session, pair, primary) { exchange ->
                        outcome = EarTipFitPlayer.play(device.context, address, onRestoreFailed = {
                            volumeUnconfirmed = true
                        }) { start ->
                            exchange {
                                start()
                                view = SealView.Playing
                            }
                        }
                    }
                    ensureActive()
                    val next = sealView(outcome, result, showFilter = BuildConfig.HEARING_BENCH, previous = previous)
                    if (next is SealView.Measured) previous = next.scores
                    view = next
                    if (next is SealView.Measured && result != null) {
                        val event = history?.save(result, selection)
                        ensureActive()
                        if (event != null) view = next.copy(meshEvent = event)
                    }
                } catch (cancelled: CancellationException) {
                    throw cancelled
                } catch (_: Exception) {
                    view = SealView.Notice(R.string.seal_interrupted)
                }
            }
        }
        SoundEffectOnInteraction(enabled = false) {
            if (showHistory && history != null) {
                BackHandler { showHistory = false }
                StyledScaffold(title = stringResource(R.string.seal_history_title),
                    navigateBack = { showHistory = false }) { top, bottom ->
                    SealHistoryPanel(history.entries, history.error, history.busy,
                        Modifier.fillMaxSize().padding(top = top, bottom = bottom)) {
                        historyScope.launch {
                            history.clear()
                            if (history.error == null) {
                                previous = null
                                view = SealView.Ready
                                showHistory = false
                            }
                        }
                    }
                }
                return@SoundEffectOnInteraction
            }
            StyledScaffold(title = stringResource(R.string.acoustic_seal_test),
                navigateBack = navigateBack?.let { back -> { stop(); back() } }) { top, bottom ->
                val content = Modifier.fillMaxSize().padding(top = top, bottom = bottom)
                if (BuildConfig.HEARING_BENCH && unavailable == R.string.seal_wear && pair != null) {
                    TableBenchPanel(viewModel, session, pair, state.readyForHearingBench(), checks, content)
                } else {
                    val meterRunning = checks.running == SealCheck.TIMER || checks.running == SealCheck.COMPARISON
                    AcousticSealPanel(view, unavailable, ::startTest, ::stop, content,
                        volumeUnconfirmed = volumeUnconfirmed,
                        diagnosticActive = meterRunning || (blind != null && unavailable == null),
                        historyBusy = history?.busy == true, tipControls = {
                            if (history != null) SealTipControls(history) { if (!checks.busy) showHistory = true }
                        }) {
                        if (unavailable != null && blind?.failedSession != null) {
                            Text(blind.note, style = MaterialTheme.typography.bodyMedium)
                        }
                        if (BuildConfig.HEARING_BENCH && unavailable == null && pair != null) {
                            SensorPanel(viewModel, session, pair, checks, blind)
                        }
                    }
                }
            }
        }
    }
}

@Composable
internal fun AcousticSealPanel(view: SealView, unavailable: Int?, start: () -> Unit, stop: () -> Unit,
                               modifier: Modifier = Modifier, diagnosticActive: Boolean = false,
                               volumeUnconfirmed: Boolean = false,
                               historyBusy: Boolean = false, tipControls: @Composable () -> Unit = {},
                               extra: @Composable () -> Unit = {}) {
    val active = view == SealView.Preparing || view == SealView.Playing
    val verdict = (view as? SealView.Measured)?.verdict
    val title = when (view) {
        SealView.Preparing -> R.string.seal_preparing
        SealView.Playing -> R.string.seal_testing
        is SealView.Measured -> R.string.seal_results
        else -> R.string.seal_check_title
    }
    val detail = unavailable ?: when (view) {
        SealView.Ready -> R.string.seal_intro
        SealView.Playing, SealView.Preparing -> R.string.seal_hold
        is SealView.Notice -> view.message
        is SealView.Measured -> when {
            view.verdict.leftGoodSeal && view.verdict.rightGoodSeal -> R.string.seal_both_good
            view.verdict.leftGoodSeal -> R.string.seal_adjust_right
            view.verdict.rightGoodSeal -> R.string.seal_adjust_left
            else -> R.string.seal_adjust_tips
        }
    }
    Column(modifier.verticalScroll(rememberScrollState()).padding(horizontal = 24.dp, vertical = 22.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center) {
        // Keep a single composition site for the controls while the fit UI is hidden.
        if (!diagnosticActive) {
            Row(Modifier.widthIn(max = 420.dp).fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                EarIndicator(true, verdict?.leftGoodSeal, view == SealView.Playing, Modifier.weight(1f))
                EarIndicator(false, verdict?.rightGoodSeal, view == SealView.Playing, Modifier.weight(1f))
            }
            Spacer(Modifier.height(36.dp))
            Column(Modifier.widthIn(max = 420.dp).semantics { liveRegion = LiveRegionMode.Polite },
                horizontalAlignment = Alignment.CenterHorizontally) {
                Text(stringResource(title), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold,
                    textAlign = TextAlign.Center)
                Spacer(Modifier.height(12.dp))
                Text(stringResource(detail), style = MaterialTheme.typography.bodyLarge, textAlign = TextAlign.Center,
                    color = MaterialTheme.colorScheme.onSurfaceVariant)
                if (volumeUnconfirmed && detail != R.string.seal_restore_failed) {
                    Text(stringResource(R.string.seal_restore_failed), style = MaterialTheme.typography.bodyLarge,
                        textAlign = TextAlign.Center, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            if (unavailable == null && view is SealView.Measured) {
                view.meshEvent?.let { MeshNotice(it) }
            }
            if (!active) tipControls()
            Spacer(Modifier.height(20.dp))
            StyledButton(modifier = Modifier.widthIn(max = 360.dp).fillMaxWidth().heightIn(min = 54.dp),
                onClick = if (active) stop else start,
                enabled = active || (!historyBusy && unavailable == null && view != SealView.Notice(R.string.seal_missing)),
                materialButtonStyle = if (active) MaterialButtonStyle.Tonal else MaterialButtonStyle.Filled) {
                Text(stringResource(when {
                    active -> R.string.seal_stop
                    view == SealView.Ready -> R.string.seal_start
                    else -> R.string.seal_retry
                }), fontWeight = FontWeight.SemiBold)
            }
            Spacer(Modifier.height(16.dp))
            Text(stringResource(R.string.seal_note), modifier = Modifier.widthIn(max = 340.dp),
                style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (unavailable == null && view is SealView.Measured) SealDetails(view)
            if (unavailable == null && view is SealView.Measured && view.filterRows != null) {
                var expanded by remember(view) { mutableStateOf(false) }
                StyledButton(onClick = { expanded = !expanded }, materialButtonStyle = MaterialButtonStyle.Tonal) {
                    Text(if (expanded) "Hide filter response" else "Show filter response")
                }
                if (expanded) {
                    Text("Each column shows the filter response from the last seal check. " +
                        "A value may carry over from earlier playback. These numbers have no sound level units.",
                        style = MaterialTheme.typography.bodySmall)
                    SelectionContainer { Text(view.filterRows, style = MaterialTheme.typography.bodySmall) }
                }
            }
        }
        extra()
    }
}

@Composable
private fun SealDetails(view: SealView.Measured) {
    var expanded by remember(view) { mutableStateOf(false) }
    TextButton(onClick = { expanded = !expanded }) {
        Text(stringResource(when {
            expanded -> R.string.seal_hide_details
            view.previous != null -> R.string.seal_compare
            else -> R.string.seal_details
        }))
    }
    if (!expanded) return
    Column(Modifier.widthIn(max = 360.dp).fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Text(stringResource(R.string.seal_score_help), style = MaterialTheme.typography.bodyMedium)
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Score(Modifier.weight(1f), R.string.left, view.scores.left, view.previous?.left)
            Score(Modifier.weight(1f), R.string.right, view.scores.right, view.previous?.right)
        }
        SealGap(view.scores.left - view.scores.right)
    }
}

@Composable
internal fun SealGap(gap: Float) {
    Text(when {
        gap >= 0.01f -> stringResource(R.string.seal_gap_left, gap)
        gap <= -0.01f -> stringResource(R.string.seal_gap_right, -gap)
        else -> stringResource(R.string.seal_gap_same)
    }, style = MaterialTheme.typography.titleSmall)
    Text(stringResource(R.string.seal_gap_note), style = MaterialTheme.typography.bodySmall)
}

@Composable
private fun Score(modifier: Modifier, side: Int, value: Float, previous: Float?) {
    Column(modifier.semantics(mergeDescendants = true) {}, horizontalAlignment = Alignment.CenterHorizontally) {
        Text(stringResource(side), style = MaterialTheme.typography.labelLarge)
        Text(sealNumber(value), style = MaterialTheme.typography.titleLarge)
        if (previous != null) Text(stringResource(R.string.seal_previous, sealNumber(previous)),
            style = MaterialTheme.typography.bodySmall, textAlign = TextAlign.Center)
    }
}

@Composable
private fun EarIndicator(left: Boolean, good: Boolean?, playing: Boolean, modifier: Modifier) {
    val accent = when (good) {
        true -> Color(0xFF28B76C)
        false -> Color(0xFFF39B32)
        null -> MaterialTheme.colorScheme.primary
    }
    val wave = if (playing) rememberInfiniteTransition(label = "Seal").animateFloat(0f, 1f,
        infiniteRepeatable(tween(1100, easing = LinearEasing)), label = "Listening") else null
    Column(modifier.semantics(mergeDescendants = true) {}, horizontalAlignment = Alignment.CenterHorizontally) {
        Box(Modifier.fillMaxWidth().aspectRatio(1f).drawBehind {
            val r = size.minDimension / 2
            val strength = if (playing || good != null) 0.30f else 0.12f
            drawCircle(Brush.radialGradient(listOf(accent.copy(alpha = strength), Color.Transparent), radius = r))
            if (good != null) drawCircle(accent.copy(alpha = 0.8f), r * .88f, style = Stroke(2.dp.toPx()))
            wave?.value?.let { progress ->
                drawCircle(accent.copy(alpha = (1 - progress) * .75f), r * (.63f + progress * .36f),
                    style = Stroke(2.dp.toPx()))
            }
        }, contentAlignment = Alignment.Center) {
            Image(painterResource(if (left) CoreR.drawable.img_airpods_pro_3_left
                else CoreR.drawable.img_airpods_pro_3_right), null, Modifier.fillMaxSize(.68f))
        }
        Spacer(Modifier.height(8.dp))
        Text(stringResource(if (left) R.string.left else R.string.right), fontWeight = FontWeight.SemiBold)
        if (good != null) Text(stringResource(if (good) R.string.seal_good else R.string.seal_adjust),
            style = MaterialTheme.typography.bodyMedium, textAlign = TextAlign.Center)
    }
}
