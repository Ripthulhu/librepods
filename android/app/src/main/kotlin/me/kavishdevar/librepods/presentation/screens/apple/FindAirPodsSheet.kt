/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.Context
import android.content.Intent
import android.os.SystemClock
import android.text.format.DateFormat
import android.widget.Toast
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.core.net.toUri
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.aacp.types.MagicKeyType
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AirPodsSpecs
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.FindMyServiceTarget
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.findMyServiceTarget
import me.kavishdevar.librepods.presentation.components.primitives.StyledBottomSheet
import me.kavishdevar.librepods.presentation.components.primitives.StyledButton
import me.kavishdevar.librepods.services.NearbyScanStatus
import me.kavishdevar.librepods.services.CaseSearchTimer
import me.kavishdevar.librepods.services.caseSearchBoot
import me.kavishdevar.librepods.services.withoutCaseSearch
import me.kavishdevar.librepods.services.NearbySignal
import me.kavishdevar.librepods.services.SIGNAL_LIFETIME_NANOS
import me.kavishdevar.librepods.services.SignalKind
import java.util.Date

private enum class SignalAccess { NONE, SETUP_ONLY, CASE_ONLY, PAIR }

// A busy check can wait. Once a request has gone out, don't repeat it on a missing reply.
internal suspend fun Flow<AppleState>.whenFindIdle(initialDelayMs: Long = 0, lookup: suspend (FindMyServiceTarget) -> Boolean) {
    map { it.findMyServiceTarget }.distinctUntilChanged().collectLatest { target ->
        if (target == null) return@collectLatest
        delay(initialDelayMs)
        while (!lookup(target)) delay(2_000)
    }
}

private fun AppleState.signalAccess(model: AirPodsModel) = when {
    model == AirPodsModel.AIRPODS_PRO_3 && MagicKeyType.ENC_KEY !in magicKeys -> SignalAccess.SETUP_ONLY
    model == AirPodsModel.UNKNOWN || MagicKeyType.ENC_KEY !in magicKeys -> SignalAccess.NONE
    MagicKeyType.IRK in magicKeys -> SignalAccess.PAIR
    model == AirPodsModel.AIRPODS_PRO_3 -> SignalAccess.CASE_ONLY
    else -> SignalAccess.NONE
}

@Composable
internal fun FindAirPodsSheet(device: AppleDevice, signals: Flow<NearbySignal?>?,
                              scanStatus: NearbyScanStatus?, onDismiss: () -> Unit) {
    val metadata by device.metadata.collectAsState()
    val model = metadata.model
    val state by device.state.collectAsState()
    val access by remember(device, model) { derivedStateOf { state.signalAccess(model) } }
    val match by remember(device) { derivedStateOf { state.caseSignal } }
    val identified = remember(match, metadata) { match?.belongsTo(metadata) == true }
    StyledBottomSheet(visible = true, onDismiss = onDismiss) {
        Column(Modifier.fillMaxWidth().testTag("airpods-finder").padding(horizontal = 20.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(metadata.name, Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleLarge)
                TextButton(onClick = onDismiss) { Text(stringResource(R.string.find_airpods_done)) }
            }
            Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()).padding(vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)) {
                Text(stringResource(R.string.find_airpods_bluetooth), style = MaterialTheme.typography.titleMedium)
                val lifecycle by LocalLifecycleOwner.current.lifecycle.currentStateFlow.collectAsState()
                when {
                    model == AirPodsModel.AIRPODS_MAX_2 -> Hint(R.string.find_airpods_unsupported)
                    scanStatus == NearbyScanStatus.BLUETOOTH_OFF -> Hint(R.string.find_airpods_bluetooth_off)
                    scanStatus == NearbyScanStatus.MICROPHONE -> Hint(R.string.find_airpods_microphone)
                    scanStatus == NearbyScanStatus.RETRYING -> Hint(R.string.find_airpods_retrying)
                    scanStatus != NearbyScanStatus.ACTIVE || signals == null -> Hint(R.string.find_airpods_inactive)
                    access == SignalAccess.NONE -> Hint(R.string.find_airpods_connect)
                    lifecycle == Lifecycle.State.RESUMED -> key(device, model, signals, access, match, identified) {
                        if (match == null && model == AirPodsModel.AIRPODS_PRO_3) {
                            LaunchedEffect(device) {
                                device.state.whenFindIdle(lookup = device::learnCaseSignal)
                            }
                        }
                        NearbyReadings(model, signals, access, identified)
                    }
                }
                if (identified) CaseSearchSetting(device, lifecycle == Lifecycle.State.RESUMED, access == SignalAccess.PAIR)
                HorizontalDivider()
                FindMyOptions(device)
            }
        }
    }
}

@Composable
private fun CaseSearchSetting(device: AppleDevice, resumed: Boolean, canRearm: Boolean) {
    val settings by device.settings.collectAsState()
    val enabled = settings.caseSearchEnabled
    Column(Modifier.fillMaxWidth().toggleable(value = enabled, role = Role.Switch) { checked ->
        device.updateSettings { it.withoutCaseSearch().copy(caseSearchEnabled = checked) }
    }) {
        Row(Modifier.heightIn(min = 48.dp), horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(stringResource(R.string.find_airpods_keep_case), style = MaterialTheme.typography.titleSmall)
                if (enabled) CaseSearchStatus(settings, resumed, canRearm)
            }
            Switch(checked = enabled, onCheckedChange = null)
        }
        Text(stringResource(R.string.find_airpods_keep_detail), style = MaterialTheme.typography.bodySmall,
            color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (enabled && !canRearm) {
            Text(stringResource(R.string.find_airpods_keep_missing), style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (resumed) LaunchedEffect(device) {
                // Give the normal startup request time to finish.
                device.state.whenFindIdle(2_000, device::refreshCaseLidKeys)
            }
        }
    }
}

@Composable
private fun CaseSearchStatus(settings: AppleSettings, resumed: Boolean, canRearm: Boolean) {
    val context = LocalContext.current
    val timer = remember(context) { CaseSearchTimer(caseSearchBoot(context)) }
    val untilMs = settings.caseSearchUntilMs
    fun endTime() = timer.remainingMs(settings).takeIf { it > 0 }?.let {
        if (settings.caseSearchBoot == null) untilMs else System.currentTimeMillis() + it
    }
    var endMs by remember(untilMs, settings.caseSearchBoot, resumed) { mutableStateOf(endTime()) }
    LaunchedEffect(untilMs, settings.caseSearchBoot, resumed) {
        while (resumed && endMs != null) {
            val remaining = timer.remainingMs(settings)
            delay(minOf(remaining, 60_000L))
            endMs = if (remaining <= 60_000L) null else endTime()
        }
    }
    val end = endMs?.let { Date(it) }
    val status = if (end != null) {
        stringResource(R.string.find_airpods_keep_until,
            DateFormat.getDateFormat(context).format(end), DateFormat.getTimeFormat(context).format(end))
    } else stringResource(when {
        untilMs == 0L -> R.string.find_airpods_keep_waiting
        canRearm -> R.string.find_airpods_keep_open
        else -> R.string.find_airpods_keep_ended
    })
    Text(status, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

internal fun Context.openFindDevices() {
    val intent = Intent(Intent.ACTION_VIEW, "https://www.icloud.com/find".toUri())
        .addCategory(Intent.CATEGORY_BROWSABLE)
    if (runCatching { startActivity(intent) }.isFailure) {
        Toast.makeText(this, R.string.find_airpods_browser_failed, Toast.LENGTH_LONG).show()
    }
}

@Composable
private fun FindMyOptions(device: AppleDevice) {
    val context = LocalContext.current
    Text(stringResource(R.string.find_airpods_apple), style = MaterialTheme.typography.titleMedium)
    Hint(R.string.find_airpods_web_detail)
    StyledButton(modifier = Modifier.fillMaxWidth(), onClick = { context.openFindDevices() }) {
        Text(stringResource(R.string.find_airpods_web_open))
    }
    var setup by remember(device) { mutableStateOf(false) }
    TextButton(onClick = { setup = !setup }) {
        Text(stringResource(if (setup) R.string.find_airpods_hide_setup else R.string.find_airpods_setup))
    }
    if (setup) {
        Hint(R.string.find_airpods_setup_steps)
        Hint(R.string.find_airpods_network)
        val connected by device.connectionState.collectAsState()
        val target by remember(device) {
            device.state.map { it.findMyServiceTarget }.distinctUntilChanged()
        }.collectAsState(null)
        if (connected == ConnectionState.CONNECTED) target?.let {
            FindMyServiceCheck(it, true, device::checkFindMyService)
        }
    }
}

@Composable
private fun Hint(text: Int) {
    Text(stringResource(text), style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

// Observation time is Android's scan time. A late batch cannot extend a reading's lifetime.
internal fun NearbySignal.ageSeconds(nowNanos: Long): Int? {
    if (observedNanos < 0 || observedNanos > nowNanos || rssi !in -127..126) return null
    val age = nowNanos - observedNanos
    return if (age < SIGNAL_LIFETIME_NANOS) (age / 1_000_000_000L).toInt() else null
}

@Composable
private fun NearbyReadings(model: AirPodsModel, signals: Flow<NearbySignal?>, access: SignalAccess, identified: Boolean) {
    val spec = AirPodsSpecs.getSpec(model)
    val caseImage = spec.caseImageRes.takeIf { model == AirPodsModel.AIRPODS_PRO_3 }
    var pair by remember { mutableStateOf<NearbySignal?>(null) }
    var case by remember { mutableStateOf<NearbySignal?>(null) }
    var setup by remember { mutableStateOf<NearbySignal?>(null) }
    LaunchedEffect(signals) {
        signals.collect { sample ->
            if (sample == null) {
                pair = null
                case = null
                setup = null
                return@collect
            }
            if (sample.ageSeconds(SystemClock.elapsedRealtimeNanos()) == null) return@collect
            val knownCase = access != SignalAccess.SETUP_ONLY || sample.kind == SignalKind.IDENTIFIED_CASE
            val showUnidentified = !identified && caseImage != null && case == null
            when (sample.kind) {
                SignalKind.PAIR -> if (access == SignalAccess.PAIR && sample.observedNanos > (pair?.observedNanos ?: -1)) pair = sample
                SignalKind.CASE, SignalKind.IDENTIFIED_CASE -> if (caseImage != null && knownCase &&
                    sample.observedNanos > (case?.observedNanos ?: -1)) {
                    case = sample
                    setup = null
                }
                // Never replace a known case with a model-only reading, even after it goes quiet.
                SignalKind.SETUP_CASE, SignalKind.MULTIPLE_CASES -> if (showUnidentified &&
                    sample.observedNanos >= (setup?.observedNanos ?: -1)) setup = sample
            }
        }
    }
    val pairAge = readingAge(pair)
    val caseAge = readingAge(case)
    val setupAge = readingAge(setup)
    val searchingCase = identified && case?.kind == SignalKind.IDENTIFIED_CASE && caseAge != null
    if (searchingCase) {
        // Keep the live meter visible for the search, never past dismissal or expiry.
        val view = LocalView.current
        DisposableEffect(view) {
            val before = view.keepScreenOn
            view.keepScreenOn = true
            onDispose { view.keepScreenOn = before }
        }
    }
    if (access == SignalAccess.PAIR) SignalMeter(R.string.find_airpods_pair_signal, spec.primaryImageRes, pair, pairAge)
    if (caseImage != null && setupAge != null) {
        if (setup?.kind == SignalKind.MULTIPLE_CASES) {
            Text(stringResource(R.string.find_airpods_multiple_cases), style = MaterialTheme.typography.titleSmall)
            Hint(R.string.find_airpods_multiple_detail)
        } else {
            SignalMeter(R.string.find_airpods_setup_signal, caseImage, setup, setupAge)
            Hint(R.string.find_airpods_setup_detail)
        }
        return
    }
    if (caseImage != null) SignalMeter(if (identified) R.string.find_airpods_my_case else R.string.find_airpods_case_signal,
        caseImage, case, caseAge)
    if (access == SignalAccess.CASE_ONLY) Hint(R.string.find_airpods_case_only)
    Hint(when {
        searchingCase -> R.string.find_airpods_search_case
        access == SignalAccess.SETUP_ONLY && caseAge == null -> R.string.find_airpods_setup_waiting
        pairAge != null && caseImage != null && caseAge == null -> R.string.find_airpods_case_waiting
        pairAge != null || caseAge != null -> R.string.find_airpods_move
        else -> R.string.find_airpods_waiting
    })
}

// A stream of earbud updates must never postpone expiration of an old case reading.
@Composable
private fun readingAge(sample: NearbySignal?): Int? {
    if (sample == null) return null
    var age by remember(sample) { mutableStateOf(sample.ageSeconds(SystemClock.elapsedRealtimeNanos())) }
    LaunchedEffect(sample) {
        while (age != null) {
            val elapsed = SystemClock.elapsedRealtimeNanos() - sample.observedNanos
            delay(1_000L - (elapsed / 1_000_000L) % 1_000L)
            age = sample.ageSeconds(SystemClock.elapsedRealtimeNanos())
        }
    }
    return age
}

@Composable
private fun SignalMeter(label: Int, image: Int, sample: NearbySignal?, age: Int?) {
    Row(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {},
        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        Image(painterResource(image), contentDescription = null, modifier = Modifier.size(56.dp))
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text(stringResource(label), style = MaterialTheme.typography.titleSmall)
            // Relative display scale only. Never convert RSSI to distance or direction.
            val bars = if (age == null || sample == null) 0 else ((sample.rssi + 95) / 5).coerceIn(1, 10)
            Row(horizontalArrangement = Arrangement.spacedBy(3.dp)) {
                repeat(10) { index ->
                    Box(Modifier.weight(1f).height(8.dp).background(
                        if (index < bars) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant,
                        CircleShape))
                }
            }
            val level = when {
                age == null || sample == null -> stringResource(R.string.find_airpods_no_signal)
                age == 0 -> stringResource(R.string.find_airpods_signal_now, sample.rssi)
                else -> stringResource(R.string.find_airpods_signal_age, sample.rssi, age)
            }
            Text(level, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}
