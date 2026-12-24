package me.kavishdevar.librepods.services

import android.annotation.SuppressLint
import android.bluetooth.BluetoothDevice
import android.os.SystemClock
import android.util.Log
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.channels.BufferOverflow
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.flow
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import me.kavishdevar.librepods.core.bluetooth.MacAddress
import me.kavishdevar.librepods.core.bluetooth.aacp.types.MagicKeyType
import me.kavishdevar.librepods.core.bluetooth.ble.CaseBatteryReport
import me.kavishdevar.librepods.core.bluetooth.ble.ProximityReport
import me.kavishdevar.librepods.core.bluetooth.ble.RecentProximityReports
import me.kavishdevar.librepods.core.bluetooth.findmy.CaseSignalMatch
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.Device
import me.kavishdevar.librepods.presentation.overlays.IslandWindow
import java.util.concurrent.ConcurrentHashMap
import java.util.WeakHashMap

private const val NEARBY_SCAN_TAG = "NearbyScan"
internal const val FIND_TAG = "FindSignal"

internal enum class SignalKind { PAIR, CASE, IDENTIFIED_CASE, SETUP_CASE, MULTIPLE_CASES }
internal data class NearbySignal(val kind: SignalKind, val rssi: Int, val observedNanos: Long)

/**
 * Battery from BLE advertisements for paired pairs: the owned proximity reports (bud and case levels), the
 * encrypted AirPods Pro 3 case report, and replay of a recent report once a pair's keys or control socket arrive.
 */
@SuppressLint("MissingPermission")
internal class PairedBatteryTracker(
    private val destroying: () -> Boolean,
    /** Microphone capture currently blocks BLE work. */
    private val captureBlocked: () -> Boolean,
    private val devices: StateFlow<Map<MacAddress, Device<*, *, *>>>,
    private val islandWindow: () -> IslandWindow,
) {
    private val recentProximityReports = RecentProximityReports()
    private data class CaseBatteryObservation(val key: ByteArray, val block: ByteArray, val observedNanos: Long)
    private val caseBatteryObservations = ConcurrentHashMap<MacAddress, CaseBatteryObservation>()
    private val pairedObservations = mutableMapOf<MacAddress, Long>()
    private class Observation(val owner: AppleDevice?, val signal: NearbySignal?, val setup: BluetoothDevice? = null,
                              val connectable: Boolean = false)
    private val signals = MutableSharedFlow<Observation>(
        replay = 0, extraBufferCapacity = 8, onBufferOverflow = BufferOverflow.DROP_OLDEST)
    // A replacement case must never inherit an old case's cooldown or a late GATT completion.
    private val windows = WeakHashMap<CaseSignalMatch, CaseSearchWindow>()
    @Synchronized private fun window(match: CaseSignalMatch) = windows.getOrPut(match) { CaseSearchWindow() }

    // Owned by the service's main dispatcher, just like scan delivery. No second registration
    // or stream of battery/meter events when only the background timer is active.
    private val searches = mutableMapOf<AppleDevice, BackgroundSearch>()
    val wantsSetupSignals get() = signals.subscriptionCount.value > 0 ||
        searches.values.any { it.listening(SystemClock.elapsedRealtimeNanos()) }

    fun observeSetupCase(source: BluetoothDevice, rssi: Int, observed: Long, connectable: Boolean = false) {
        if (rssi !in -127..126 || destroying() || captureBlocked()) return
        if (connectable) searches.values.forEach { search ->
            if (search.listening(observed)) search.observe(source, rssi, observed)
        }
        if (signals.subscriptionCount.value > 0)
            signals.tryEmit(Observation(null, NearbySignal(SignalKind.SETUP_CASE, rssi, observed), source, connectable))
    }

    fun nearbySignals(device: AppleDevice, idle: () -> Boolean = { true },
                      extend: suspend (BluetoothDevice) -> Boolean): Flow<NearbySignal?> = flow {
        coroutineScope { collectReadings(device, idle, extend) { emit(it) } }
    }

    /** Service-owned, so dismissing the meter does not stop an opted-in search. */
    suspend fun monitorCase(device: AppleDevice, idle: () -> Boolean,
                            extend: suspend (BluetoothDevice, () -> Boolean) -> Boolean) {
        val preference = device.settings.map { it.caseSearchEnabled }.distinctUntilChanged()
        val identity = device.state.map { it.caseSignal }.distinctUntilChanged()
        var owner: CaseSignalMatch? = null
        combine(preference, identity) { enabled, match -> enabled to match }.collectLatest { (enabled, match) ->
            if (!enabled) {
                owner = null
                return@collectLatest
            }
            val replaced = owner != null && owner !== match
            if (match == null || replaced || !match.belongsTo(device.metadata.value)) {
                device.updateSettings { it.withoutCaseSearch() }
                return@collectLatest
            }
            owner = match
            coroutineScope {
                val search = BackgroundSearch(device, match, this, idle, extend)
                searches[device] = search
                try { awaitCancellation() } finally { searches.remove(device, search) }
            }
        }
    }

    private inner class BackgroundSearch(
        val device: AppleDevice, val match: CaseSignalMatch, val scope: CoroutineScope,
        val idle: () -> Boolean, val extend: suspend (BluetoothDevice, () -> Boolean) -> Boolean,
    ) {
        private val timer = CaseSearchTimer(caseSearchBoot(device.context))
        private val extension = window(match)
        private var armedAt = SystemClock.elapsedRealtimeNanos()

        init { device.updateSettings(timer::restore) }

        fun lid(open: Boolean, observed: Long) {
            val saved = device.settings.value
            if (saved.caseSearchLidOpen == open || device.state.value.caseSignal !== match ||
                !match.belongsTo(device.metadata.value)) return
            device.updateSettings { timer.lid(it, open, observed) }
            // Android can deliver the opening and the next setup signal in the same scan batch.
            if (saved.caseSearchUntilMs != 0L && device.settings.value.caseSearchUntilMs == 0L)
                armedAt = observed
        }

        fun listening(observed: Long): Boolean {
            val saved = device.settings.value
            return saved.caseSearchEnabled && device.state.value.caseSignal === match && observed >= armedAt &&
                (saved.caseSearchUntilMs == 0L || (!extension.waiting(observed) && timer.remainingMs(saved) > 0))
        }

        private fun eligibleToStart(source: BluetoothDevice) = try {
            source.bondState == BluetoothDevice.BOND_NONE &&
                device.bluetoothDevice.bondState == BluetoothDevice.BOND_BONDED
        } catch (expected: SecurityException) { false }

        private fun current(end: Long): Boolean {
            val saved = device.settings.value
            return saved.caseSearchEnabled && saved.caseSearchElapsedUntilMs == end &&
                timer.remainingMs(saved) > 0 && canObserve(device) && device.state.value.caseSignal === match
        }

        fun observe(source: BluetoothDevice, rssi: Int, observed: Long) {
            val signal = NearbySignal(SignalKind.IDENTIFIED_CASE, rssi, observed)
            val now = SystemClock.elapsedRealtimeNanos()
            if (!signal.freshForCaseLink(now) || !canObserve(device)) return
            if (!match.matches(source.address) || !match.belongsTo(device.metadata.value) ||
                devices.value.containsKey(MacAddress(source.address))) return
            if (device.settings.value.caseSearchUntilMs == 0L) {
                if (!eligibleToStart(source)) return
                device.updateSettings(timer::start)
            }
            val end = device.settings.value.caseSearchElapsedUntilMs
            if (!current(end)) return
            if (Log.isLoggable(FIND_TAG, Log.DEBUG)) Log.d(FIND_TAG, "background_case")
            if (extension.due(signal, true, now, idle)) {
                scope.launch(start = CoroutineStart.UNDISPATCHED) {
                    if (extend(source) { current(end) } && current(end)) extension.connected(now)
                }
            }
        }
    }

    // One foreground subscription. Battery and setup frames share the case meter,
    // but independently batched bud readings never advance its watermark.
    private class Meters(val resumed: Long = SystemClock.elapsedRealtimeNanos()) {
        val setup = CaseSetupWindow(resumed)
        private var lastCase = resumed - 1
        private var lastPair = resumed - 1

        fun accept(reading: NearbySignal): Boolean {
            val time = reading.observedNanos
            when (reading.kind) {
                SignalKind.CASE, SignalKind.IDENTIFIED_CASE -> {
                    if (time <= lastCase) return false
                    lastCase = time
                }
                SignalKind.PAIR -> {
                    if (time <= lastPair) return false
                    lastPair = time
                }
                else -> Unit // The setup window tracks ambiguity across nearby advertisers.
            }
            if (Log.isLoggable(FIND_TAG, Log.DEBUG)) Log.d(FIND_TAG, when (reading.kind) {
                SignalKind.CASE -> "case"
                SignalKind.PAIR -> "pair"
                else -> reading.kind.name
            })
            return true
        }
    }

    private suspend fun CoroutineScope.collectReadings(
        device: AppleDevice, idle: () -> Boolean,
        extend: suspend (BluetoothDevice) -> Boolean, emit: suspend (NearbySignal?) -> Unit,
    ) {
        var meters = Meters()
        signals.collect { event ->
            if (event.owner != null && event.owner !== device) return@collect
            val signal = event.signal
            val source = event.setup
            if (signal == null || !canObserve(device)) {
                meters = Meters()
                emit(null)
            } else if (source == null) {
                if (meters.accept(signal)) emit(signal)
            } else if (device.metadata.value.model == AirPodsModel.AIRPODS_PRO_3) {
                val match = device.state.value.caseSignal
                if (match != null && !match.matches(source.address)) return@collect
                val reading = meters.setup.observe(source, signal, SystemClock.elapsedRealtimeNanos(), match != null)
                if (reading != null && meters.accept(reading)) emit(reading)
                // Use the unthrottled setup packet, even when the displayed battery is newer.
                if (match != null && signal.observedNanos >= meters.resumed)
                    extendVisible(device, match, event, idle, extend)
            }
        }
    }

    private fun CoroutineScope.extendVisible(
        device: AppleDevice, match: CaseSignalMatch, event: Observation,
        idle: () -> Boolean, extend: suspend (BluetoothDevice) -> Boolean,
    ) {
        if (!event.connectable || !canObserve(device) || device.state.value.caseSignal !== match) return
        val source = event.setup ?: return
        val signal = event.signal ?: return
        val extension = window(match)
        if (extension.waiting(signal.observedNanos)) return
        val now = SystemClock.elapsedRealtimeNanos()
        if (extension.due(signal.copy(kind = SignalKind.IDENTIFIED_CASE), true, now, idle)) {
            launch(start = CoroutineStart.UNDISPATCHED) {
                if (extend(source) && device.state.value.caseSignal === match) extension.connected(now)
            }
        }
    }

    fun clearNearbySignals(device: AppleDevice? = null) {
        signals.tryEmit(Observation(device, null))
    }

    private fun canObserve(device: AppleDevice) =
        !destroying() && !captureBlocked() && devices.value[device.macAddress] === device

    private fun publishSignal(device: AppleDevice, model: AirPodsModel, caseOnly: Boolean, rssi: Int, observed: Long) {
        if (signals.subscriptionCount.value == 0 || rssi !in -127..126) return
        if (!canObserve(device) || device.metadata.value.model != model) return
        val kind = if (caseOnly) SignalKind.CASE else SignalKind.PAIR
        signals.tryEmit(Observation(device, NearbySignal(kind, rssi, observed)))
    }

    /** Keeps a raw proximity frame so a pair whose keys arrive later can still use it. */
    fun observeProximity(address: String, manufacturer: ByteArray, observed: Long, observedAt: Long, nowNanos: Long) {
        recentProximityReports.observe(address, manufacturer, observed, observedAt, nowNanos)
    }

    fun expireProximity(nowNanos: Long) {
        recentProximityReports.expire(nowNanos)
    }

    fun clearProximity() {
        recentProximityReports.clear()
    }

    /**
     * Decodes [device]'s own proximity frame when it is newer than the last one accepted for it, and records it.
     * [onLongGap] runs when 30 s or more passed since that last frame.
     */
    fun acceptOwnedReport(device: AppleDevice, address: String, manufacturer: ByteArray, observed: Long,
                          observedAt: Long, rssi: Int, onLongGap: () -> Unit): ProximityReport? {
        val previousObservation = pairedObservations[device.macAddress]
        if (previousObservation != null && observed <= previousObservation) return null
        if (previousObservation != null && observed - previousObservation >= 30_000_000_000L) onLongGap()
        val keys = device.state.value.magicKeys
        val irk = keys[MagicKeyType.IRK] ?: return null
        val encryption = keys[MagicKeyType.ENC_KEY] ?: return null
        val report = ProximityReport.decode(address, manufacturer, irk, encryption, observedAt)
        if (Log.isLoggable(NEARBY_SCAN_TAG, Log.DEBUG)) Log.d(NEARBY_SCAN_TAG, "Owned proximity: decoded=${report != null}")
        if (report == null) return null
        if (device.state.value.magicKeys[MagicKeyType.IRK]?.contentEquals(irk) != true ||
            device.state.value.magicKeys[MagicKeyType.ENC_KEY]?.contentEquals(encryption) != true ||
            device.bluetoothDevice.bondState != BluetoothDevice.BOND_BONDED) return null
        pairedObservations[device.macAddress] = observed
        if (report.model == AirPodsModel.AIRPODS_PRO_3)
            report.lidOpen?.let { searches[device]?.lid(it, observed) }
        publishSignal(device, report.model, caseOnly = false, rssi, observed)
        return report
    }

    fun handleCaseBattery(manufacturer: ByteArray, observed: Long, observedAt: Long, rssi: Int) {
        if (destroying() || captureBlocked()) return
        val block = CaseBatteryReport.encryptedBlock(manufacturer) ?: return
        val matches = devices.value.values.filterIsInstance<AppleDevice>().mapNotNull { device ->
            retireCaseBatteryObservation(device)
            if (device.bluetoothDevice.bondState != BluetoothDevice.BOND_BONDED) return@mapNotNull null
            val key = device.state.value.magicKeys[MagicKeyType.ENC_KEY]?.copyOf() ?: return@mapNotNull null
            val report = CaseBatteryReport.decode(manufacturer, key, device.metadata.value.model, observedAt)
                ?: return@mapNotNull null
            Triple(device, key, report)
        }
        if (signals.subscriptionCount.value > 0 && Log.isLoggable(FIND_TAG, Log.DEBUG)) {
            Log.d(FIND_TAG, "case candidate matches=${matches.size}, usableSignal=${rssi in -127..126}")
        }
        // A case has no IRK-resolved identity. Ambiguous key/layout matches cannot select a pair.
        val (device, key, report) = matches.singleOrNull() ?: return
        synchronized(device.aacp) {
            if (!canObserve(device) || device.bluetoothDevice.bondState != BluetoothDevice.BOND_BONDED) return
            if (device.metadata.value.model != AirPodsModel.AIRPODS_PRO_3 ||
                device.state.value.magicKeys[MagicKeyType.ENC_KEY]?.contentEquals(key) != true) return
            val previous = caseBatteryObservations[device.macAddress]
            val sameKey = previous?.takeIf { it.key.contentEquals(key) }
            if (sameKey != null && observed <= sameKey.observedNanos) return
            // RSSI belongs to this radio reception. An unchanged payload is not a new
            // battery reading, but still carries a new signal measurement for Find.
            publishSignal(device, AirPodsModel.AIRPODS_PRO_3, caseOnly = true, rssi, observed)
            if (sameKey != null && sameKey.block.contentEquals(block)) {
                // Advance only the scan ordering watermark, never the displayed battery age.
                caseBatteryObservations[device.macAddress] = sameKey.copy(observedNanos = observed)
                return
            }
            caseBatteryObservations[device.macAddress] = CaseBatteryObservation(key, block, observed)
            device.receiveCaseBattery(report.batteries, observedAt)
            islandWindow().updatePairedBattery(device)
        }
    }

    fun retireCaseBatteryObservation(device: AppleDevice) {
        val previous = caseBatteryObservations[device.macAddress] ?: return
        if (devices.value[device.macAddress] !== device || device.bluetoothDevice.bondState != BluetoothDevice.BOND_BONDED ||
            device.metadata.value.model != AirPodsModel.AIRPODS_PRO_3 ||
            device.state.value.magicKeys[MagicKeyType.ENC_KEY]?.contentEquals(previous.key) != true)
            caseBatteryObservations.remove(device.macAddress, previous)
    }

    fun replayRecentBattery(device: AppleDevice, socket: android.bluetooth.BluetoothSocket?,
                                    irk: ByteArray, encryption: ByteArray) {
        synchronized(device.aacp) {
            if (destroying() || captureBlocked() || devices.value[device.macAddress] !== device ||
                device.bluetoothDevice.bondState != BluetoothDevice.BOND_BONDED ||
                device.aacp.captureAudioSocket() !== socket ||
                device.state.value.magicKeys[MagicKeyType.IRK]?.contentEquals(irk) != true ||
                device.state.value.magicKeys[MagicKeyType.ENC_KEY]?.contentEquals(encryption) != true) return
            val observation = recentProximityReports.matching(irk, encryption, SystemClock.elapsedRealtimeNanos()).lastOrNull() ?: return
            if (observation.observedNanos <= (pairedObservations[device.macAddress] ?: -1L)) return
            device.receiveNearbyBattery(observation.report.batteries, observation.observedAt)
            pairedObservations[device.macAddress] = observation.observedNanos
            islandWindow().updatePairedBattery(device, observation.report.model)
        }
    }

    fun forget(address: MacAddress) {
        pairedObservations.remove(address)
        caseBatteryObservations.remove(address)
        recentProximityReports.clear()
    }

    fun clear() {
        recentProximityReports.clear()
        caseBatteryObservations.clear()
    }
}
