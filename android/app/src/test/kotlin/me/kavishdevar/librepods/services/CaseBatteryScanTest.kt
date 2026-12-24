package me.kavishdevar.librepods.services

import android.Manifest
import android.app.Application
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.bluetooth.BluetoothSocket
import android.bluetooth.le.ScanRecord
import android.bluetooth.le.ScanResult
import android.content.BroadcastReceiver
import android.content.Intent
import android.os.Looper
import android.os.SystemClock
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.cancel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import me.kavishdevar.librepods.LibrePodsApplication
import me.kavishdevar.librepods.bluetooth.NearbyPairingController
import me.kavishdevar.librepods.core.bluetooth.MacAddress
import me.kavishdevar.librepods.core.bluetooth.aacp.AACPManager
import me.kavishdevar.librepods.core.bluetooth.aacp.types.MagicKeyType
import me.kavishdevar.librepods.core.bluetooth.ble.CaseBatteryReport
import me.kavishdevar.librepods.core.devices.*
import me.kavishdevar.librepods.core.data.apple.AppleCache
import me.kavishdevar.librepods.database.Converters
import me.kavishdevar.librepods.database.app.AppSettingsEntity
import me.kavishdevar.librepods.presentation.overlays.IslandWindow
import me.kavishdevar.librepods.repository.AppDataRepository
import org.junit.After
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.mockito.Mockito.*
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode
import org.robolectric.shadow.api.Shadow
import org.robolectric.shadows.ShadowSystemClock
import org.robolectric.util.ReflectionHelpers
import java.time.Duration
import javax.crypto.Cipher
import javax.crypto.spec.SecretKeySpec

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [37], application = Application::class)
@LooperMode(LooperMode.Mode.PAUSED)
class CaseBatteryScanTest {
    private val context = RuntimeEnvironment.getApplication()
    private val key = ByteArray(16) { it.toByte() }
    private val irk = byteArrayOf(0x79, 4, 0x65, 0x1e, 0xe2.toByte(), 0xcc.toByte(), 0xd9.toByte(),
        0x26, 0xf2.toByte(), 0x6e, 0x20, 0xee.toByte(), 0x3e, 0xcc.toByte(), 0xde.toByte(), 0x79)
    private val budAddress = "5A:16:2B:91:D1:CD"
    private val proximity = byteArrayOf(7, 25, 1, 0x27, 0x20, 0x20, 0, 0, 0, 0, 0) +
        encrypt(ByteArray(16).apply { this[1] = 90; this[2] = 85; this[3] = 80 }, key)
    private val plain = byteArrayOf(0x29, 0x20, 0x0a, 0x3d, 0xde.toByte(), 0xdd.toByte(),
        0x51, 0x0b, 0, 0, 0, 0, 0xf7.toByte(), 0x82.toByte(), 0x16, 0)
    private val service = Robolectric.buildService(LibrePodsService::class.java).get()
    private val window = IslandWindow(context, AppSettingsEntity())
    private val pairing = mock(NearbyPairingController::class.java)
    private val sockets = mutableListOf<BluetoothSocket>()

    init {
        shadowOf(context).grantPermissions(Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.BLUETOOTH_SCAN)
        field("islandWindow\$delegate").set(service, lazyOf(window))
        field("nearbyPairing").set(service, pairing)
        advance(2_000)
    }

    @After fun close() {
        installed.values.filterIsInstance<AppleDevice>().forEach { it.aacp.disconnect() }
        sockets.forEach { it.close() }
        window.close()
        (field("serviceScope").get(service) as CoroutineScope).cancel()
    }

    private fun collectSignals(device: AppleDevice): List<NearbySignal?> {
        val received = mutableListOf<NearbySignal?>()
        (field("serviceScope").get(service) as CoroutineScope).launch(Dispatchers.Unconfined) {
            service.nearbySignals(device).collect { received += it }
        }
        return received
    }

    @Test fun finderOnlyUsesNewUnambiguousCaseReportsForTheSelectedInstance() {
        val selected = device()
        val other = device("00:11:22:33:44:66")
        install(selected, other)
        val readings = collectSignals(selected)
        scan() // Both keys match.
        install(other)
        scan()
        install(selected)
        shadowOf(selected.bluetoothDevice).setBondState(BluetoothDevice.BOND_NONE)
        scan()
        shadowOf(selected.bluetoothDevice).setBondState(BluetoothDevice.BOND_BONDED)
        assertTrue(readings.isEmpty())
        advance(1)
        val now = SystemClock.elapsedRealtimeNanos()
        scan(observed = now, rssi = -78)
        val initialBattery = selected.state.value.battery
        val reopened = collectSignals(selected)
        assertTrue(reopened.isEmpty())
        advance(1)
        scan(source = "D1:02:03:04:05:06") // Identical encrypted block.
        val repeat = NearbySignal(SignalKind.CASE, -45, SystemClock.elapsedRealtimeNanos())
        assertEquals(listOf(NearbySignal(SignalKind.CASE, -78, now), repeat), readings)
        assertEquals(repeat, reopened.single())
        assertEquals(initialBattery, selected.state.value.battery)
        val replacement = device()
        install(replacement)
        val current = collectSignals(replacement)
        advance(1)
        scan(value = plain.copyOf().apply { this[12] = 0 })
        assertEquals(-45, current.single()?.rssi)
        assertEquals(repeat, reopened.single())
        assertFalse((field("bleScan").get(service) as BleScanController).requested)
    }

    private val setupAd = byteArrayOf(24, 0x16, 0x44, 0xfd.toByte(), 0x4c, 0, 0, 0, 0x29, 0x20) + ByteArray(15)

    private fun parseAd(bytes: ByteArray) = ScanRecord::class.java.getDeclaredMethod(
        "parseFromBytes", ByteArray::class.java).invoke(null, bytes) as ScanRecord

    @Test fun onlyAcceptsCompletePro3ServiceData() {
        assertTrue(Pro3SetupAdvertisement.matches(parseAd(setupAd)))
        for (i in 1..9) {
            val modified = setupAd.clone().apply { this[i] = (this[i] + 1).toByte() }
            assertFalse(Pro3SetupAdvertisement.matches(parseAd(modified)))
        }
        for (size in listOf(24, 26)) {
            val modified = setupAd.copyOf(size).apply { this[0] = (size - 1).toByte() }
            assertFalse(Pro3SetupAdvertisement.matches(parseAd(modified)))
        }
    }

    @Test fun cachedCaseSurvivesDisconnectionAndIgnoresStrongerForeignCases() {
        val selected = device()
        val saved = Converters.appleCacheToBytes(AppleCache(caseSignal = CaseSignalFixture.match()))
        assertFalse(saved.decodeToString().contains(CaseSignalFixture.address))
        val state = AppleState(caseSignal = Converters.bytesToAppleCache(saved).caseSignal)
        val info = CaseSignalFixture.info
        selected.loadInitialState(state, AppleSettings(), info)
        install(selected)
        val tracker = field("batteryTracker").get(service) as PairedBatteryTracker
        val adapter = service.getSystemService(BluetoothManager::class.java).adapter
        val readings = collectSignals(selected)
        fun scanSetup(address: String, level: Int) {
            advance(300)
            tracker.observeSetupCase(adapter.getRemoteDevice(address), level, SystemClock.elapsedRealtimeNanos())
        }
        scanSetup("02:10:20:30:40:43", -30)
        assertTrue(readings.isEmpty())
        scanSetup(CaseSignalFixture.address, -79)
        scanSetup("02:10:20:30:40:43", -22)
        assertEquals(SignalKind.IDENTIFIED_CASE, readings.single()?.kind)
        assertEquals(-79, readings.single()?.rssi)
        assertTrue(selected.state.value.battery.isEmpty())
        verifyNoInteractions(pairing)
        selected.loadInitialState(state, AppleSettings(), info.copy(serialNumber = "NEWCASE"))
        assertNull(selected.state.value.caseSignal)
        assertNull(Converters.bytesToAppleCache(byteArrayOf(0xa0.toByte())).caseSignal)
    }

    private inner class CaseSearch {
        val selected = device().apply {
            loadInitialState(AppleState(caseSignal = CaseSignalFixture.match(),
                magicKeys = mapOf(MagicKeyType.ENC_KEY to key, MagicKeyType.IRK to irk)), AppleSettings(), CaseSignalFixture.info)
        }
        val tracker = field("batteryTracker").get(service) as PairedBatteryTracker
        val source = selected.bluetoothAdapter.getRemoteDevice(CaseSignalFixture.address)
        val attempts = mutableListOf<BluetoothDevice>()
        val readings = mutableListOf<NearbySignal?>()
        var idle = true
        var linkSucceeds = true
        private val flow = tracker.nearbySignals(selected, idle = { idle }) {
            attempts += it
            linkSucceeds
        }

        init { install(selected) }

        fun collect(onReading: (NearbySignal?) -> Unit = {}) =
            (field("serviceScope").get(service) as CoroutineScope).launch(Dispatchers.Unconfined) {
                flow.collect { readings += it; onReading(it) }
            }

        fun report(connectable: Boolean = true, ageMs: Long = 0, advertiser: BluetoothDevice = source) =
            tracker.observeSetupCase(advertiser, -79, SystemClock.elapsedRealtimeNanos() - ageMs * 1_000_000, connectable)

        fun monitor(onLink: suspend (() -> Boolean) -> Boolean = { current -> current() && linkSucceeds }) =
            (field("serviceScope").get(service) as CoroutineScope).launch {
                tracker.monitorCase(selected, idle = { idle }) { advertiser, current ->
                    attempts += advertiser
                    onLink(current)
                }
            }.also { shadowOf(Looper.getMainLooper()).idle() }

        fun background(enabled: Boolean) {
            selected.updateSettings { it.copy(caseSearchEnabled = enabled, caseSearchUntilMs = 0L) }
            shadowOf(Looper.getMainLooper()).idle()
        }

        fun deliver(afterMs: Long, connectable: Boolean = true, ageMs: Long = 0, advertiser: BluetoothDevice = source) {
            advance(afterMs)
            report(connectable, ageMs, advertiser)
            shadowOf(Looper.getMainLooper()).idle()
        }
    }

    @Test fun backgroundSearchStartsItsDayOnlyOnAFreshConnectableMatchWithoutFindOpen() {
        val search = CaseSearch()
        search.monitor()
        search.deliver(300) // Disabled.
        assertTrue(search.attempts.isEmpty())
        assertEquals(0L, search.selected.settings.value.caseSearchUntilMs)
        search.background(true)
        search.deliver(300, ageMs = 400) // Captured before enabling.
        search.deliver(4_000, ageMs = 3_000)
        search.deliver(300, advertiser = search.selected.bluetoothAdapter.getRemoteDevice("02:10:20:30:40:43"))
        search.deliver(300, connectable = false)
        assertTrue(search.attempts.isEmpty())
        assertEquals(0L, search.selected.settings.value.caseSearchUntilMs)

        val earliest = System.currentTimeMillis() + 86_400_000L
        search.deliver(300)
        val until = search.selected.settings.value.caseSearchUntilMs
        assertTrue(until in earliest..(System.currentTimeMillis() + 86_400_000L))
        assertSame(search.source, search.attempts.single())
        search.deliver(480_000)
        assertEquals(2, search.attempts.size)
        assertEquals(until, search.selected.settings.value.caseSearchUntilMs)
        verifyNoInteractions(pairing)
    }

    @Test fun findAndBackgroundSearchShareRenewalDeadlinesAcrossSheetDismissal() {
        val search = CaseSearch()
        search.monitor()
        search.background(true)
        search.deliver(300)
        assertSame(search.source, search.attempts.single())
        val sheet = search.collect()
        search.deliver(60_000)
        assertEquals(SignalKind.IDENTIFIED_CASE, search.readings.single()?.kind)
        assertEquals(1, search.attempts.size)
        search.deliver(420_000) // Both collectors see the same due advertisement.
        assertEquals(2, search.attempts.size)
        sheet.cancel()
        search.deliver(479_700)
        assertEquals(2, search.attempts.size)
        search.deliver(300)
        assertEquals(3, search.attempts.size)
        assertEquals(2, search.readings.size)
    }

    @Test fun activeDaySurvivesSettingsRoundTripAndExpiresWhileTheCaseStillAdvertises() {
        val search = CaseSearch()
        val device = search.selected
        val old = Converters.bytesToAppleSettings(byteArrayOf(0xa0.toByte()))
        assertFalse(old.caseSearchEnabled)
        assertEquals(0L, old.caseSearchUntilMs)
        val saved = old.copy(caseSearchEnabled = true, caseSearchUntilMs = System.currentTimeMillis() + 2_000)
        device.updateSettings { Converters.bytesToAppleSettings(Converters.appleSettingsToBytes(saved)) }
        search.monitor()
        search.deliver(300)
        assertEquals(saved.caseSearchUntilMs, device.settings.value.caseSearchUntilMs)
        assertSame(search.source, search.attempts.single())
        val end = device.settings.value.caseSearchElapsedUntilMs
        val clock = CaseSearchTimer(caseSearchBoot(context))
        fun lid(open: Boolean, atMs: Long) = device.updateSettings { clock.lid(it, open, atMs * 1_000_000L) }
        lid(false, end - 2)
        lid(true, end - 1)
        assertEquals(saved.caseSearchUntilMs, device.settings.value.caseSearchUntilMs)
        search.deliver(481_000)
        assertEquals(1, search.attempts.size)
        lid(false, end - 1)
        lid(true, end - 1) // Delayed report from the previous day.
        assertEquals(saved.caseSearchUntilMs, device.settings.value.caseSearchUntilMs)
        assertFalse(search.tracker.wantsSetupSignals)
        search.deliver(481_000)
        assertEquals(1, search.attempts.size)
        lid(false, end)
        lid(true, end + 1)
        shadowOf(Looper.getMainLooper()).idle()
        assertEquals(0L, device.settings.value.caseSearchUntilMs)
        search.deliver(400)
        assertEquals(2, search.attempts.size)
        assertTrue(device.settings.value.caseSearchUntilMs > saved.caseSearchUntilMs)
    }

    @Test fun bondedSetupAdvertiserOrAnUnpairedOwnerCannotStartADay() {
        val search = CaseSearch()
        search.monitor()
        search.background(true)
        shadowOf(search.source).setBondState(BluetoothDevice.BOND_BONDED)
        search.deliver(300)
        shadowOf(search.source).setBondState(BluetoothDevice.BOND_NONE)
        shadowOf(search.selected.bluetoothDevice).setBondState(BluetoothDevice.BOND_NONE)
        search.deliver(300)
        assertEquals(0L, search.selected.settings.value.caseSearchUntilMs)
        assertTrue(search.attempts.isEmpty())
    }

    @Test fun gapInLidReportsDoesNotStartANewDayUntilCaseClosesAndOpens() {
        val search = CaseSearch()
        val device = search.selected
        val end = System.currentTimeMillis() + 2_000
        device.updateSettings { it.copy(caseSearchEnabled = true, caseSearchUntilMs = end, showIslandPopup = false) }
        search.monitor()
        val opened = proximity.copyOf().apply { this[5] = 0x24 }
        val closed = opened.copyOf().apply { this[8] = 8 }
        fun lid(record: ByteArray, time: Long) {
            advance(100)
            assertNotNull(search.tracker.acceptOwnedReport(device, budAddress, record,
                SystemClock.elapsedRealtimeNanos(), time, -52) {})
            shadowOf(Looper.getMainLooper()).idle()
        }
        lid(opened, end - 1_000)
        advance(31_000)
        lid(opened, end + 30_000)
        assertEquals(end, device.settings.value.caseSearchUntilMs)
        assertFalse(search.tracker.wantsSetupSignals)
        lid(closed, end + 31_000)
        assertEquals(end, device.settings.value.caseSearchUntilMs)
        lid(opened, end + 32_000)
        assertEquals(0L, device.settings.value.caseSearchUntilMs)
        assertTrue(search.attempts.isEmpty())
        search.deliver(300)
        assertSame(search.source, search.attempts.single())
    }

    @Test fun expiredLidSurvivesServiceRecreationAndOnlyANewOpeningArmsSearch() {
        val first = CaseSearch()
        val monitor = first.monitor()
        first.background(true)
        first.deliver(100)
        val opened = proximity.copyOf().apply { this[5] = 0x24 }
        val closed = opened.copyOf().apply { this[8] = 8 }
        fun report(search: CaseSearch, record: ByteArray) {
            advance(100)
            assertNotNull(search.tracker.acceptOwnedReport(search.selected, budAddress, record,
                SystemClock.elapsedRealtimeNanos(), System.currentTimeMillis(), -52) {})
        }
        report(first, opened)
        val persisted = Converters.appleSettingsToBytes(first.selected.settings.value)
        monitor.cancel()
        shadowOf(Looper.getMainLooper()).idle()
        advance(CASE_SEARCH_DAY_MS)
        val next = CaseSearch()
        next.selected.updateSettings { Converters.bytesToAppleSettings(persisted) }
        next.monitor()
        report(next, opened)
        next.deliver(100)
        assertFalse(next.tracker.wantsSetupSignals)
        assertTrue(next.attempts.isEmpty())
        report(next, closed)
        report(next, opened)
        assertTrue(next.tracker.wantsSetupSignals)
        next.report(ageMs = 1) // Just before the opening, delivered later.
        assertTrue(next.attempts.isEmpty())
        next.deliver(50)
        assertSame(next.source, next.attempts.single())
    }

    @Suppress("DEPRECATION")
    @Test fun openingAndSetupInOneReorderedBatchStartTheNextDayWithoutAnotherBeacon() {
        val search = CaseSearch()
        search.selected.updateSettings { it.copy(caseSearchEnabled = true, caseSearchLidOpen = false,
            caseSearchUntilMs = System.currentTimeMillis() - 10_000, showIslandPopup = false) }
        search.monitor()
        assertFalse(search.tracker.wantsSetupSignals)
        val repo = mock(AppDataRepository::class.java)
        `when`(repo.settings).thenReturn(MutableStateFlow(AppSettingsEntity()))
        field("appDataRepository\$delegate").set(service, lazyOf(repo))
        val adapter = service.getSystemService(BluetoothManager::class.java).adapter
        shadowOf(adapter).setState(BluetoothAdapter.STATE_ON)
        val controller = field("bleScan").get(service) as BleScanController
        controller.ready = true
        controller.start()
        try {
            val callback = ReflectionHelpers.getField<android.bluetooth.le.ScanCallback>(controller, "activeCallback")
            val opened = proximity.copyOf().apply { this[5] = 0x24 }
            val bytes = byteArrayOf((opened.size + 3).toByte(), -1, 0x4c, 0) + opened
            advance(200)
            val now = SystemClock.elapsedRealtimeNanos()
            val lid = ScanResult(adapter.getRemoteDevice(budAddress), parseAd(bytes), -41, now - 50_000_000L)
            val setup = ScanResult(search.source, parseAd(setupAd), -42, now - 1_000_000L)
            assertTrue(setup.isConnectable)
            callback.onBatchScanResults(mutableListOf(setup, lid))
            shadowOf(Looper.getMainLooper()).idle()
            assertSame(search.source, search.attempts.single())
            assertFalse(search.tracker.wantsSetupSignals) // Suppressed during the entire cooldown.
            advance(480_000)
            assertTrue(search.tracker.wantsSetupSignals)
        } finally { controller.stop() }
    }

    @Test fun busyAndExpiredTimerNeverReconnectsEvenWithThePhoneAsleep() {
        val search = CaseSearch()
        search.monitor()
        search.idle = false
        search.background(true)
        search.deliver(300)
        assertTrue(search.attempts.isEmpty())
        assertTrue(search.selected.settings.value.caseSearchUntilMs > 0L)
        search.idle = true
        search.deliver(CASE_SEARCH_DAY_MS + 1_000)
        assertTrue(search.attempts.isEmpty())
        val sheet = search.collect()
        search.deliver(400)
        assertSame(search.source, search.attempts.single())
        sheet.cancel()
        search.deliver(481_000)
        assertEquals(1, search.attempts.size)
    }

    @Test fun disablingDuringALinkStopsBackgroundRenewalsButLeavesFindAvailable() {
        val search = CaseSearch()
        val release = CompletableDeferred<Unit>()
        var accepted = false
        search.monitor { current ->
            release.await()
            accepted = current()
            accepted
        }
        search.background(true)
        search.deliver(300)
        assertSame(search.source, search.attempts.single())
        search.background(false)
        release.complete(Unit)
        search.deliver(481_000)
        assertFalse(accepted)
        assertEquals(1, search.attempts.size)
        assertEquals(0L, search.selected.settings.value.caseSearchUntilMs)
        search.collect()
        search.deliver(300)
        assertEquals(SignalKind.IDENTIFIED_CASE, search.readings.single()?.kind)
        assertEquals(2, search.attempts.size)
        assertFalse(search.selected.settings.value.caseSearchEnabled)
        assertEquals(0L, search.selected.settings.value.caseSearchUntilMs)
    }

    @Test fun cancellingTheBackgroundMonitorReleasesAPendingLinkAndIgnoresLaterMatches() {
        val search = CaseSearch()
        var released = false
        val monitor = search.monitor {
            try {
                awaitCancellation()
            } finally {
                released = true
            }
        }
        search.background(true)
        search.deliver(300)
        assertSame(search.source, search.attempts.single())
        assertFalse(released)
        monitor.cancel()
        shadowOf(Looper.getMainLooper()).idle()
        assertTrue(released)
        search.deliver(481_000)
        assertEquals(1, search.attempts.size)
    }

    @Test fun replacingTheCaseStopsBackgroundRenewalsForTheOldAdvertiser() {
        val search = CaseSearch()
        search.monitor()
        search.background(true)
        search.deliver(300)
        assertSame(search.source, search.attempts.single())
        val device = search.selected
        device.loadInitialState(device.state.value, device.settings.value, CaseSignalFixture.info.copy(serialNumber = "NEWCASE"))
        shadowOf(Looper.getMainLooper()).idle()
        assertNull(device.state.value.caseSignal)
        search.deliver(481_000)
        assertEquals(1, search.attempts.size)
    }

    @Test fun aReplacementCaseGetsItsOwnDeadlineOnTheSameForegroundFlow() {
        val search = CaseSearch()
        search.collect()
        search.report()
        val next = CaseSignalFixture.info.copy(serialNumber = "CASE4")
        val device = search.selected
        device.loadInitialState(device.state.value.copy(caseSignal = CaseSignalFixture.match(next, 67)),
            device.settings.value, next)
        val newCase = device.bluetoothAdapter.getRemoteDevice("02:10:20:30:40:43")
        search.deliver(60_000, advertiser = newCase)
        assertEquals(listOf(search.source, newCase), search.attempts)
    }

    @Test fun foregroundRenewalUsesTheRawConnectableReportEvenIfTheMeterIsThrottled() {
        val search = CaseSearch()
        search.collect()
        search.report(connectable = false)
        search.deliver(100)
        assertEquals(1, search.readings.size)
        assertSame(search.source, search.attempts.single())
    }

    @Test fun aNewerCaseBatteryReadingDoesNotBlockAFreshLink() {
        val search = CaseSearch()
        search.collect()
        advance(200)
        scan(source = CaseSignalFixture.address)
        search.report(ageMs = 100)
        assertEquals(SignalKind.CASE, search.readings.single()?.kind)
        assertSame(search.source, search.attempts.single())
    }

    @Test fun matchedCaseConnectsImmediatelyAndRenewsEveryEightMinutesFromTheLastAttempt() {
        val search = CaseSearch()
        search.collect()
        search.report()
        assertSame(search.source, search.attempts.single())
        advance(479_700)
        search.report()
        assertEquals(1, search.attempts.size)
        advance(300)
        search.report()
        assertEquals(2, search.attempts.size)
        advance(485_000) // The next setup report arrives five seconds late.
        assertEquals(2, search.attempts.size)
        search.report()
        assertEquals(3, search.attempts.size)
        advance(475_000)
        search.report()
        assertEquals(3, search.attempts.size)
        advance(5_000)
        search.report()
        assertEquals(4, search.attempts.size)
        assertTrue(search.attempts.all { it === search.source })
        assertTrue(search.readings.all { it?.kind == SignalKind.IDENTIFIED_CASE })
        verifyNoInteractions(pairing)
    }

    @Test fun busyAudioDefersInitialAndRecurringAttemptsUntilANewReadingAfterTwoSeconds() {
        val search = CaseSearch()
        search.idle = false
        search.collect()
        search.report()
        assertTrue(search.attempts.isEmpty())
        search.idle = true
        advance(1_000)
        search.report()
        assertTrue(search.attempts.isEmpty())
        advance(1_000)
        search.report()
        assertSame(search.source, search.attempts.single())
        search.idle = false
        advance(480_000)
        search.report()
        assertEquals(1, search.attempts.size)
        search.idle = true
        advance(2_000)
        search.report(connectable = false)
        assertEquals(1, search.attempts.size)
        advance(300)
        search.report()
        assertEquals(2, search.attempts.size)
        advance(3_000)
        search.report()
        assertEquals(2, search.attempts.size)
    }

    @Test fun failedLinkBacksOffAndItsSuccessfulRetryStartsANewEightMinuteInterval() {
        val search = CaseSearch()
        search.linkSucceeds = false
        search.collect()
        search.report()
        assertSame(search.source, search.attempts.single())
        search.linkSucceeds = true
        advance(1_000)
        search.report()
        assertEquals(1, search.attempts.size)
        advance(478_000) // The next fresh report is before a successful link would be due.
        search.report()
        assertEquals(2, search.attempts.size)
        advance(1_000)
        search.report()
        assertEquals(2, search.attempts.size)
        advance(479_000)
        search.report()
        assertEquals(3, search.attempts.size)
    }

    @Test fun fourSecondInterruptionKeepsTheOriginalDeadlineButDoesNotReplayReadings() {
        val search = CaseSearch()
        val collector = search.collect()
        val started = SystemClock.elapsedRealtimeNanos()
        search.report()
        assertSame(search.source, search.attempts.single())
        repeat(39) { advance(10_000); search.report() } // The sheet loses focus at 6:30.
        collector.cancel()
        search.readings.clear()
        advance(4_000)
        search.collect()
        search.report(ageMs = 1_000) // Observed while the sheet was in the background.
        assertTrue(search.readings.isEmpty())
        search.report()
        assertEquals(SystemClock.elapsedRealtimeNanos(), search.readings.single()?.observedNanos)
        repeat(8) { advance(10_000); search.report() }
        advance(5_700)
        search.report()
        assertEquals(1, search.attempts.size)
        advance(300)
        search.report()
        assertEquals(started + 480_000_000_000L, search.readings.last()?.observedNanos)
        assertEquals(2, search.attempts.size)
        advance(1_000)
        search.report()
        assertEquals(2, search.attempts.size)
    }

    @Test fun expiredMeterAcrossCollectorsKeepsTheDeadlineAndNeverConnectsInTheBackground() {
        val search = CaseSearch()
        val collector = search.collect()
        search.report()
        assertSame(search.source, search.attempts.single())
        collector.cancel()
        search.readings.clear()
        advance(60_000)
        val resumed = search.collect()
        search.report(ageMs = 1_000)
        assertTrue(search.readings.isEmpty())
        search.report()
        assertEquals(1, search.attempts.size)
        advance(420_000)
        search.report()
        assertEquals(2, search.attempts.size)
        resumed.cancel()
        search.readings.clear()
        advance(481_000)
        search.report()
        advance(1_000)
        search.collect()
        search.report(ageMs = 1_000)
        assertTrue(search.readings.isEmpty())
        assertEquals(2, search.attempts.size)
        search.report()
        assertEquals(3, search.attempts.size)
    }

    @Test fun onlyAFreshConnectableSetupReadingFromTheMatchedCaseCanExtendFind() {
        val search = CaseSearch()
        val foreign = search.selected.bluetoothAdapter.getRemoteDevice("02:10:20:30:40:43")
        search.collect()
        search.report(connectable = false)
        assertTrue(search.attempts.isEmpty())
        advance(1_000)
        search.tracker.observeSetupCase(foreign, -22, SystemClock.elapsedRealtimeNanos(), connectable = true)
        scan(source = CaseSignalFixture.address)
        scan(raw = proximity, source = budAddress)
        assertEquals(listOf(SignalKind.CASE, SignalKind.PAIR), search.readings.takeLast(2).map { it?.kind })
        advance(4_000)
        search.report(ageMs = 3_000) // Still usable by the meter, too old to connect.
        assertEquals(SignalKind.IDENTIFIED_CASE, search.readings.last()?.kind)
        search.report(connectable = false)
        assertTrue(search.attempts.isEmpty())
        advance(300)
        search.report()
        assertSame(search.source, search.attempts.single())
        verifyNoInteractions(pairing)
    }

    @Test fun clearingReadingsKeepsTheDeadlineAndAChangedCaseCancelsTheDueAttempt() {
        val search = CaseSearch()
        var replaceCase = false
        search.collect {
            if (replaceCase) search.selected.loadInitialState(search.selected.state.value, AppleSettings(),
                CaseSignalFixture.info.copy(serialNumber = "NEWCASE"))
        }
        search.report()
        assertSame(search.source, search.attempts.single())
        advance(479_000)
        search.tracker.clearNearbySignals(search.selected)
        assertNull(search.readings.last())
        advance(500)
        search.report()
        assertEquals(1, search.attempts.size)
        advance(500)
        search.report()
        assertEquals(2, search.attempts.size)
        advance(480_000)
        replaceCase = true // The owner changed while the due reading was being delivered.
        search.report()
        assertEquals(SignalKind.IDENTIFIED_CASE, search.readings.last()?.kind)
        assertNull(search.selected.state.value.caseSignal)
        assertEquals(2, search.attempts.size)
    }

    @Test fun unbondedCaseLinkNeverStartsServiceDiscoveryEvenWithoutTransport() {
        val receiver = field("bluetoothReceiver").get(service) as BroadcastReceiver
        val source = mock(BluetoothDevice::class.java)
        `when`(source.address).thenReturn(CaseSignalFixture.address)
        `when`(source.bondState).thenReturn(BluetoothDevice.BOND_NONE)
        val connected = Intent(BluetoothDevice.ACTION_ACL_CONNECTED).putExtra(BluetoothDevice.EXTRA_DEVICE, source)
        receiver.onReceive(service, connected)
        receiver.onReceive(service, connected.putExtra(BluetoothDevice.EXTRA_TRANSPORT, BluetoothDevice.TRANSPORT_LE))
        verify(source, never()).fetchUuidsWithSdp()
        verifyNoInteractions(pairing)
        // The case exemption must not suppress Classic discovery during pairing.
        receiver.onReceive(service, connected.putExtra(BluetoothDevice.EXTRA_TRANSPORT, BluetoothDevice.TRANSPORT_BREDR))
        verify(source).fetchUuidsWithSdp()
    }

    @Test fun setupIsTransientAndNeverUpdatesPairOrBattery() {
        val selected = device()
        selected.loadInitialState(AppleState(), AppleSettings(), AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3))
        val other = device("00:11:22:33:44:66")
        other.loadInitialState(AppleState(), AppleSettings(), AppleMetadata(model = AirPodsModel.AIRPODS_PRO_1))
        install(selected, other)
        val initial = selected.state.value
        val tracker = field("batteryTracker").get(service) as PairedBatteryTracker
        val adapter = service.getSystemService(BluetoothManager::class.java).adapter
        val first = adapter.getRemoteDevice("C1:02:03:04:05:06")
        val second = adapter.getRemoteDevice("C2:02:03:04:05:06")
        val start = SystemClock.elapsedRealtimeNanos()
        fun report(source: BluetoothDevice, rssi: Int = -60, time: Long = SystemClock.elapsedRealtimeNanos()) =
            tracker.observeSetupCase(source, rssi, time)
        report(first)
        advance(1)
        val readings = collectSignals(selected)
        val others = collectSignals(other)
        report(first, time = start)
        report(first, time = start + 2_000_000L)
        report(first, rssi = 127)
        assertTrue(readings.isEmpty())
        report(first)
        advance(50)
        report(first)
        assertEquals(SignalKind.SETUP_CASE, readings.single()?.kind)
        report(second, time = start + 2_000_000L) // Late batch from a different case.
        assertEquals(SignalKind.MULTIPLE_CASES, readings.last()?.kind)
        assertEquals(2, readings.size)
        advance(15_000)
        report(second, time = start + 2_000_000L)
        assertEquals(2, readings.size)
        report(first, rssi = -42)
        assertEquals(SignalKind.SETUP_CASE, readings.last()?.kind)
        assertEquals(-42, readings.last()?.rssi)
        assertTrue(others.isEmpty())
        tracker.clearNearbySignals(selected)
        assertNull(readings.last())
        report(second)
        assertEquals(SignalKind.SETUP_CASE, readings.last()?.kind)
        assertEquals(initial, selected.state.value)
        verifyNoInteractions(pairing)
    }

    @Suppress("DEPRECATION")
    @Test fun registeredScanDeliversIndependentCaseAndBudSignalsAtTheSameTime() {
        val device = device()
        device.loadInitialState(AppleState(magicKeys = mapOf(MagicKeyType.ENC_KEY to key, MagicKeyType.IRK to irk)),
            AppleSettings(), AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3))
        install(device)
        val readings = collectSignals(device)
        val repository = mock(AppDataRepository::class.java)
        `when`(repository.settings).thenReturn(MutableStateFlow(AppSettingsEntity()))
        field("appDataRepository\$delegate").set(service, lazyOf(repository))
        val adapter = service.getSystemService(BluetoothManager::class.java).adapter
        shadowOf(adapter).setState(BluetoothAdapter.STATE_ON)
        val scanner = shadowOf(requireNotNull(adapter.bluetoothLeScanner))
        val now = SystemClock.elapsedRealtimeNanos()
        fun result(address: String, data: ByteArray, rssi: Int): ScanResult {
            // AD length includes the manufacturer type and little-endian Apple company ID.
            val bytes = byteArrayOf((data.size + 3).toByte(), -1, 0x4c, 0) + data
            return ScanResult(adapter.getRemoteDevice(address), parseAd(bytes), rssi, now)
        }
        // Robolectric matches queued results against the actual filters at registration, in any order.
        scanner.addScanResult(result(budAddress, proximity, -52))
        scanner.addScanResult(result("C1:02:03:04:05:06", advertisement(), -79))
        scanner.addScanResult(ScanResult(adapter.getRemoteDevice("C2:02:03:04:05:06"), parseAd(setupAd), -67, now))
        val controller = field("bleScan").get(service) as BleScanController
        controller.ready = true
        try {
            controller.start()
            shadowOf(Looper.getMainLooper()).idle()
            assertEquals(3, readings.size)
            assertEquals(setOf(NearbySignal(SignalKind.PAIR, -52, now), NearbySignal(SignalKind.CASE, -79, now),
                NearbySignal(SignalKind.SETUP_CASE, -67, now)), readings.toSet())
            verifyNoInteractions(pairing)
        } finally {
            controller.stop()
        }
    }

    @Test fun finderOrdersCaseAndPairSeparatelyAndIgnoresBatteryReplayWrongModelAndInvalidStrength() {
        val device = device()
        install(device)
        val readings = collectSignals(device)
        scan(raw = proximity, source = budAddress)
        device.loadInitialState(AppleState(magicKeys = mapOf(MagicKeyType.ENC_KEY to key, MagicKeyType.IRK to irk)),
            AppleSettings(), AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3))
        (field("batteryTracker").get(service) as PairedBatteryTracker).replayRecentBattery(device, null, irk, key)
        assertEquals(3, device.state.value.battery.size)
        advance(1)
        scan(raw = proximity.copyOf().apply { this[3] = 0x24 }, source = budAddress)
        for (invalid in listOf(127, -128)) {
            advance(1)
            scan(raw = proximity, source = budAddress, rssi = invalid)
        }
        assertTrue(readings.isEmpty())
        advance(5)
        val now = SystemClock.elapsedRealtimeNanos()
        scan(raw = proximity, source = budAddress, observed = now, rssi = -93)
        scan(observed = now - 1)
        scan(observed = now - 2, rssi = -99)
        assertEquals(listOf(NearbySignal(SignalKind.PAIR, -93, now), NearbySignal(SignalKind.CASE, -45, now - 1)), readings)
        advance(1)
        val fresh = SystemClock.elapsedRealtimeNanos()
        scan(value = plain.copyOf().apply { this[12] = 0 }, observed = fresh)
        assertEquals(NearbySignal(SignalKind.CASE, -45, fresh), readings[2])
        verifyNoInteractions(pairing)
    }

    @Test fun identicalCaseBroadcastCanSupplyTheFirstValidSignalWithoutRefreshingBattery() {
        val device = device()
        install(device)
        scan(rssi = 127)
        val initial = device.state.value.battery
        advance(1_000)
        val readings = collectSignals(device)
        scan(rssi = 127)
        assertTrue(readings.isEmpty())
        advance(1_000)
        val now = SystemClock.elapsedRealtimeNanos()
        scan(rssi = -67)
        scan(value = plain.copyOf().apply { this[3] = 50 }, observed = now - 1, rssi = -53)
        assertEquals(listOf(NearbySignal(SignalKind.CASE, -67, now)), readings)
        assertEquals(initial, device.state.value.battery)
        verifyNoInteractions(pairing)
    }

    @Test fun finderDropsOlderBatchesAndClearsOnCaptureBluetoothOffUnpairAndShutdown() {
        ReflectionHelpers.setField(service, "mApplication", LibrePodsApplication())
        val device = device()
        install(device)
        val before = SystemClock.elapsedRealtimeNanos()
        advance(1)
        val readings = collectSignals(device)
        scan(observed = before)
        assertTrue(readings.isEmpty())
        advance(1)
        scan(value = plain.copyOf().apply { this[12] = 0 })
        assertTrue(readings.single()?.kind == SignalKind.CASE)
        advance(1)
        val beforeBlock = SystemClock.elapsedRealtimeNanos()
        advance(1)
        service.setExperimentalAudioBlocked(true)
        advance(1)
        scan()
        assertEquals(2, readings.size)
        assertNull(readings.last())
        service.setExperimentalAudioBlocked(false)
        scan(value = plain.copyOf().apply { this[12] = 1 }, observed = beforeBlock)
        assertEquals(2, readings.size)
        scan()
        assertTrue(readings.last()?.kind == SignalKind.CASE)
        val receiver = field("bluetoothReceiver").get(service) as BroadcastReceiver
        receiver.onReceive(service, Intent(BluetoothAdapter.ACTION_STATE_CHANGED)
            .putExtra(BluetoothAdapter.EXTRA_STATE, BluetoothAdapter.STATE_OFF))
        assertEquals(NearbyScanStatus.BLUETOOTH_OFF, service.nearbyScanStatus.value)
        assertNull(readings.last())
        shadowOf(device.bluetoothDevice).setBondState(BluetoothDevice.BOND_NONE)
        receiver.onReceive(service, Intent(BluetoothDevice.ACTION_BOND_STATE_CHANGED)
            .putExtra(BluetoothDevice.EXTRA_DEVICE, device.bluetoothDevice))
        assertTrue(installed.isEmpty())
        assertEquals(5, readings.size)
        service.onDestroy()
        assertEquals(listOf(null, null, null), readings.takeLast(3))
    }

    @Test fun actualScannerAssociatesSavedDisconnectedPairWithoutIRKOrPromotingBudIdentity() {
        val device = device()
        install(device)
        scan()
        val battery = device.state.value.battery.associateBy { it.component }
        assertEquals(61, battery[BatteryComponent.CASE]?.level)
        assertEquals(94, battery[BatteryComponent.LEFT]?.level)
        assertEquals(93, battery[BatteryComponent.RIGHT]?.level)
        assertEquals(ConnectionState.AVAILABLE, device.connectionState.value)
        assertEquals(0, device.connectionNumber.value)
        assertNull(device.aacp.captureAudioSocket())
        assertTrue(device.state.value.componentState.isEmpty())
        assertTrue("Cases cannot enter pairedObservations", (PairedBatteryTracker::class.java.getDeclaredField("pairedObservations")
            .apply { isAccessible = true }.get(field("batteryTracker").get(service)) as Map<*, *>).isEmpty())
        val deferral = field("nearbyDeferral").get(service)
        for (name in listOf("pairedLids", "nearbyCases", "nearbyMedia"))
            assertTrue("Cases cannot enter $name", (NearbyConnectDeferral::class.java.getDeclaredField(name)
                .apply { isAccessible = true }.get(deferral) as Map<*, *>).isEmpty())
        verifyNoInteractions(pairing)
    }

    @Test fun requiresOneCurrentBondedPro3PairWithItsOwnAdvertisingKey() {
        val first = device(model = AirPodsModel.UNKNOWN)
        install(first)
        scan(); assertTrue(first.state.value.battery.isEmpty())
        first.loadInitialState(AppleState(), AppleSettings(), AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3))
        scan(); assertTrue(first.state.value.battery.isEmpty())
        first.loadInitialState(AppleState(magicKeys = mapOf(MagicKeyType.ENC_KEY to ByteArray(16))),
            AppleSettings(), AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3))
        scan(); assertTrue(first.state.value.battery.isEmpty())
        reset(first)
        val second = device("00:11:22:33:44:66")
        install(first, second)
        scan(); assertTrue(first.state.value.battery.isEmpty()); assertTrue(second.state.value.battery.isEmpty())
        install(first)
        shadowOf(first.bluetoothDevice).setBondState(BluetoothDevice.BOND_NONE)
        scan(); assertTrue(first.state.value.battery.isEmpty())
        shadowOf(first.bluetoothDevice).setBondState(BluetoothDevice.BOND_BONDED)
        scan(encryption = ByteArray(16) { 42 }); assertTrue(first.state.value.battery.isEmpty())
        scan(); assertEquals(3, first.state.value.battery.size)
    }

    @Test fun repeatedPayloadAcrossRotatingAddressesNeverRenewsAgeEvenAfterExpiryOrScanRestart() {
        val device = device()
        install(device)
        scan()
        val initial = device.state.value.battery
        advance(1_000)
        scan(source = "D1:02:03:04:05:06")
        assertEquals(initial, device.state.value.battery)
        LibrePodsService::class.java.getDeclaredMethod("stopBleScanner").apply { isAccessible = true }.invoke(service)
        device.expireNearbyBattery(initial.first().observedAt!! + 90_000)
        val expired = device.state.value.battery
        assertTrue(expired.all { !it.present && it.status == BatteryStatus.DISCONNECTED })
        assertEquals(ConnectionState.DISCONNECTED, device.connectionState.value)
        advance(91_000)
        scan(source = "E1:02:03:04:05:06")
        assertEquals(expired, device.state.value.battery)
        assertEquals(ConnectionState.DISCONNECTED, device.connectionState.value)
        advance(1)
        scan(value = plain.copyOf().apply { this[12] = 0 })
        assertTrue("A changed opaque counter, including a reset, is a new observation", device.state.value.battery.all { it.present })
    }

    @Test fun rejectsExpiredFutureAndOutOfOrderScanDeliveriesAndBlockedOrRetiredService() {
        val device = device()
        install(device)
        val now = SystemClock.elapsedRealtimeNanos()
        scan(observed = now - 16_000_000_000L); scan(observed = now + 1)
        assertTrue(device.state.value.battery.isEmpty())
        field("destroying").setBoolean(service, true); scan(); assertTrue(device.state.value.battery.isEmpty())
        field("destroying").setBoolean(service, false)
        field("bleCaptureBlocked").setBoolean(service, true); scan(); assertTrue(device.state.value.battery.isEmpty())
        field("bleCaptureBlocked").setBoolean(service, false)
        scan()
        val initial = device.state.value.battery
        advance(1000)
        scan(value = plain.copyOf().apply { this[3] = 12 }, observed = now - 1)
        assertEquals(initial, device.state.value.battery)
        scan(value = plain.copyOf().apply { this[3] = 12 })
        assertEquals(12, device.state.value.battery.first { it.component == BatteryComponent.CASE }.level)
    }

    @Test fun expiryRemovesNearbyLevelsWhenCachingIsDisabled() {
        val device = device()
        install(device)
        device.updateSettings { it.copy(cacheDisconnectedComponentBattery = false) }
        scan()
        val observed = device.state.value.battery.first().observedAt!!
        device.expireNearbyBattery(observed + 90_000)
        assertTrue(device.state.value.battery.isEmpty())
    }

    @Test fun absenceRetainsOnlyOriginalPercentageAndAgeAndChargingExpiresPerComponent() {
        val device = device()
        install(device)
        scan()
        val initial = device.state.value.battery.associateBy { it.component }
        advance(1_000)
        scan(value = plain.copyOf().apply { this[3] = -1; this[4] = 0x80.toByte(); this[5] = -1 })
        val current = device.state.value.battery.associateBy { it.component }
        for (component in listOf(BatteryComponent.CASE, BatteryComponent.RIGHT)) {
            assertEquals(initial.getValue(component).copy(status = BatteryStatus.DISCONNECTED, present = false), current[component])
        }
        val left = current.getValue(BatteryComponent.LEFT)
        assertEquals(0, left.level); assertEquals(BatteryStatus.CHARGING, left.status)
        device.expireNearbyBattery(left.observedAt!! + 90_000)
        assertEquals(left.copy(status = BatteryStatus.DISCONNECTED, present = false),
            device.state.value.battery.first { it.component == BatteryComponent.LEFT })
    }

    @Test fun identicalCaseValuesRefreshFreshnessWithoutAVisualChangeAndExpireFromTheLatestObservation() {
        val device = device()
        install(device)
        // Packet reception time makes the first reading older without relying on wall-clock sleeps.
        scan(observed = SystemClock.elapsedRealtimeNanos() - 1_000_000_000L)
        val first = device.state.value.battery
        advance(1_000)
        scan(value = plain.copyOf().apply { this[12] = (this[12] + 1).toByte() })
        val fresh = device.state.value.battery
        assertTrue(first.hasSameDisplayValues(fresh))
        assertNotEquals(first, fresh)
        device.expireNearbyBattery(first.first().observedAt!! + 90_000)
        assertEquals(fresh, device.state.value.battery)
        device.expireNearbyBattery(fresh.first().observedAt!! + 90_000)
        assertFalse(fresh.hasSameDisplayValues(device.state.value.battery))
        assertTrue(device.state.value.battery.all { !it.present })
    }

    @Test fun connectedAACPReadingsWinAndLaterControlReportsReplaceCaseFallback() {
        val device = device(connected = true)
        install(device)
        val socket = bind(device)
        device.aacp.processPacket(byteArrayOf(4, 0, 4, 0, 4, 0, 2, 4, 1, 99, 2, 1, 8, 1, 80, 1, 1), socket)
        val control = device.state.value.battery.associateBy { it.component }
        scan()
        val filled = device.state.value.battery.associateBy { it.component }
        assertEquals(control[BatteryComponent.LEFT], filled[BatteryComponent.LEFT])
        assertEquals(control[BatteryComponent.CASE], filled[BatteryComponent.CASE])
        assertEquals(93, filled[BatteryComponent.RIGHT]?.level)
        advance(1)
        scan(value = plain.copyOf().apply { this[5] = 91.toByte() })
        val updated = device.state.value.battery.associateBy { it.component }
        assertEquals(control[BatteryComponent.CASE], updated[BatteryComponent.CASE])
        assertEquals(91, updated[BatteryComponent.RIGHT]?.level)
        advance(1)
        scan(value = plain.copyOf().apply { this[5] = -1 })
        assertEquals(updated.getValue(BatteryComponent.RIGHT).copy(status = BatteryStatus.DISCONNECTED, present = false),
            device.state.value.battery.first { it.component == BatteryComponent.RIGHT })
        device.aacp.processPacket(byteArrayOf(4, 0, 4, 0, 4, 0, 1, 2, 1, 95, 2, 1), socket)
        val right = device.state.value.battery.first { it.component == BatteryComponent.RIGHT }
        device.expireNearbyBattery(right.observedAt!! + 90_000)
        assertEquals("Expiry of the older case fallback must not expire its AACP replacement", right,
            device.state.value.battery.first { it.component == BatteryComponent.RIGHT })
        assertEquals(ConnectionState.CONNECTED, device.connectionState.value)
    }

    @Test fun caseFallbackChargingExpiresEvenWhileBudControlSocketStaysConnected() {
        val device = device(connected = true)
        install(device); bind(device)
        scan()
        val initial = device.state.value.battery
        // A counter-only update can have the same wall-clock timestamp and equal battery values.
        device.receiveCaseBattery(initial.map { it.copy() }.toSet(), initial.first().observedAt!!)
        device.expireNearbyBattery(initial.first().observedAt!! + 90_000)
        assertTrue(device.state.value.battery.all { !it.present && it.status == BatteryStatus.DISCONNECTED })
        assertEquals(ConnectionState.CONNECTED, device.connectionState.value)
        assertNotNull(device.aacp.captureAudioSocket())
    }

    @Test fun delayedProximitySnapshotCannotEraseNewerCaseReadingsButCanFillAMissingBud() {
        val device = device()
        val now = System.currentTimeMillis()
        val latest = setOf(Battery(BatteryComponent.LEFT, 30, BatteryStatus.CHARGING, now),
            Battery(BatteryComponent.CASE, 80, BatteryStatus.NOT_CHARGING, now))
        device.receiveCaseBattery(latest, now)
        val right = Battery(BatteryComponent.RIGHT, 68, BatteryStatus.CHARGING, now - 1000)
        device.receiveNearbyBattery(setOf(right,
            Battery(BatteryComponent.LEFT, 0, BatteryStatus.DISCONNECTED),
            Battery(BatteryComponent.CASE, 10, BatteryStatus.CHARGING, now - 1000)), now - 1000)
        assertEquals(latest + right, device.state.value.battery)
    }

    @Test fun delayedCaseSnapshotCannotReplaceNewerComponentOrMarkItAbsent() {
        val device = device()
        install(device)
        val now = System.currentTimeMillis()
        val recent = setOf(Battery(BatteryComponent.LEFT, 80, BatteryStatus.NOT_CHARGING, now),
            Battery(BatteryComponent.CASE, 70, BatteryStatus.NOT_CHARGING, now))
        device.receiveNearbyBattery(recent)
        // Test snapshot ordering directly; scanner mock/class loading can take longer than its apparent packet age.
        val report = requireNotNull(CaseBatteryReport.decode(
            advertisement(plain.copyOf().apply { this[3] = 1; this[4] = -1 }), key, AirPodsModel.AIRPODS_PRO_3, now - 1000))
        device.receiveCaseBattery(report.batteries, now - 1000)
        assertTrue(device.state.value.battery.containsAll(recent))
        assertEquals(93, device.state.value.battery.first { it.component == BatteryComponent.RIGHT }.level)
        assertTrue(device.state.value.battery.first { it.component == BatteryComponent.RIGHT }.observedAt!! < now)
    }

    @Test fun currentAdvertisingKeyDefinesDuplicateScopeAndInvalidFramesCannotConsumeIt() {
        val device = device()
        install(device)
        scan(raw = advertisement().apply { this[2] = 1 })
        scan(value = plain.copyOf().apply { this[4] = 0x7f })
        assertTrue(device.state.value.battery.isEmpty())
        scan()
        val replacement = ByteArray(16) { (it + 1).toByte() }
        reset(device, encryption = replacement)
        advance(1)
        scan(); assertTrue(device.state.value.battery.isEmpty())
        scan(encryption = replacement)
        assertEquals(3, device.state.value.battery.size)
        verifyNoInteractions(pairing)
    }

    private var installed: Map<MacAddress, Device<*, *, *>>
        @Suppress("UNCHECKED_CAST") get() = (field("_devices").get(service) as MutableStateFlow<Map<MacAddress, Device<*, *, *>>>).value
        @Suppress("UNCHECKED_CAST") set(value) { (field("_devices").get(service) as MutableStateFlow<Map<MacAddress, Device<*, *, *>>>).value = value }
    private fun install(vararg devices: AppleDevice) { installed = devices.associateBy { it.macAddress } }
    private fun device(address: String = "00:11:22:33:44:55", model: AirPodsModel = AirPodsModel.AIRPODS_PRO_3,
                       connected: Boolean = false): AppleDevice {
        val adapter = context.getSystemService(BluetoothManager::class.java).adapter
        val bluetooth = adapter.getRemoteDevice(address)
        shadowOf(bluetooth).setBondState(BluetoothDevice.BOND_BONDED)
        return AppleDevice(context, adapter, bluetooth, if (connected) ConnectionState.CONNECTED else ConnectionState.DISCONNECTED)
            .also { reset(it, model = model) }
    }
    private fun reset(device: AppleDevice, model: AirPodsModel = AirPodsModel.AIRPODS_PRO_3, encryption: ByteArray = key) =
        device.loadInitialState(AppleState(magicKeys = mapOf(MagicKeyType.ENC_KEY to encryption)), AppleSettings(), AppleMetadata(model = model))
    private fun bind(device: AppleDevice): BluetoothSocket = Shadow.newInstanceOf(BluetoothSocket::class.java).apply {
        connect(); sockets += this
        AACPManager::class.java.getDeclaredField("socket").apply { isAccessible = true }.set(device.aacp, this)
    }
    private fun advertisement(value: ByteArray = plain, encryption: ByteArray = key) = byteArrayOf(7, 17, 6) + encrypt(value, encryption)
    private fun encrypt(value: ByteArray, encryption: ByteArray) =
        Cipher.getInstance("AES/ECB/NoPadding").run { init(Cipher.ENCRYPT_MODE, SecretKeySpec(encryption, "AES")); doFinal(value) }
    private fun scan(value: ByteArray = plain, encryption: ByteArray = key, raw: ByteArray = advertisement(value, encryption),
                     source: String = "C1:02:03:04:05:06", observed: Long = SystemClock.elapsedRealtimeNanos(), rssi: Int = -45) {
        val advertised = mock(BluetoothDevice::class.java)
        `when`(advertised.address).thenReturn(source)
        val record = mock(ScanRecord::class.java)
        `when`(record.getManufacturerSpecificData(0x004c)).thenReturn(raw)
        val result = mock(ScanResult::class.java)
        `when`(result.device).thenReturn(advertised); `when`(result.scanRecord).thenReturn(record)
        `when`(result.rssi).thenReturn(rssi); `when`(result.timestampNanos).thenReturn(observed)
        LibrePodsService::class.java.getDeclaredMethod("handleScanResult", ScanResult::class.java)
            .apply { isAccessible = true }.invoke(service, result)
    }
    private fun advance(millis: Long) = ShadowSystemClock.advanceBy(Duration.ofMillis(millis))
    private fun field(name: String) = LibrePodsService::class.java.getDeclaredField(name).apply { isAccessible = true }

    @Test fun connectedProximityRefreshesOnlyANewerNearbyBudAndKeepsTheDirectBud() {
        val device = device(connected = true)
        install(device)
        val socket = bind(device)
        device.aacp.processPacket(byteArrayOf(4, 0, 4, 0, 4, 0, 1, 4, 1, 99, 2, 1), socket)
        val direct = device.state.value.battery.single()
        val now = System.currentTimeMillis()
        val initial = Battery(BatteryComponent.RIGHT, 82, BatteryStatus.CHARGING, now - 60_000)
        device.receiveNearbyBattery(setOf(initial))
        val fresh = initial.copy(observedAt = now)
        device.receiveNearbyBattery(setOf(fresh, Battery(BatteryComponent.LEFT, 30, BatteryStatus.CHARGING, now)))
        device.receiveNearbyBattery(setOf(fresh.copy(level = 1)))
        assertEquals(setOf(direct, fresh), device.state.value.battery)
        device.expireNearbyBattery(now + 30_000)
        assertEquals(setOf(direct, fresh), device.state.value.battery)
        device.expireNearbyBattery(now + 90_000)
        assertEquals(setOf(direct, fresh.copy(status = BatteryStatus.DISCONNECTED, present = false)),
            device.state.value.battery)
        assertTrue(direct.currentForDisplay(true, now + 180_000))
        assertFalse(direct.currentForDisplay(false, now))
        assertTrue(device.aacp.disconnect(socket, notifyDevice = true))
        val cached = device.state.value.battery.single { it.component == BatteryComponent.LEFT }
        assertEquals(direct.copy(status = BatteryStatus.DISCONNECTED, present = false), cached)
        assertFalse(cached.currentForDisplay(true, now))
    }
}
