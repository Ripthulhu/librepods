/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.content.Intent
import android.graphics.Bitmap
import android.os.SystemClock
import android.text.format.DateFormat
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.unit.Density
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.test.runTest
import kotlinx.coroutines.delay
import me.kavishdevar.librepods.core.bluetooth.aacp.types.MagicKeyType
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.presentation.screens.DeviceListScreen
import me.kavishdevar.librepods.services.NearbyScanStatus
import me.kavishdevar.librepods.services.NearbySignal
import me.kavishdevar.librepods.services.SignalKind
import me.kavishdevar.librepods.services.CaseSignalFixture
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.mockito.Mockito.mock
import org.mockito.Mockito.`when`
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowSystemClock
import java.io.File
import java.time.Duration
import java.util.Date

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "en-w390dp-h844dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class FindAirPodsSheetTest {
    @get:Rule val compose = createComposeRule()
    private val context get() = ApplicationProvider.getApplicationContext<Application>()
    private val signals = MutableSharedFlow<NearbySignal?>(extraBufferCapacity = 8)

    private fun saved(name: String, model: AirPodsModel = AirPodsModel.AIRPODS_PRO_3,
                      keys: List<MagicKeyType> = MagicKeyType.entries): AppleDevice {
        val bt = mock(BluetoothDevice::class.java)
        `when`(bt.address).thenReturn("AA:BB:CC:DD:EE:01")
        `when`(bt.name).thenReturn(name)
        return AppleDevice(context, mock(BluetoothAdapter::class.java), bt, ConnectionState.DISCONNECTED).apply {
            loadInitialState(AppleState(magicKeys = keys.associateWith { ByteArray(16) { 1 } }),
                AppleSettings(), AppleMetadata(name = name, model = model))
        }
    }

    private fun expand() {
        compose.mainClock.advanceTimeBy(900)
        val expandable = compose.onAllNodes(SemanticsMatcher.keyIsDefined(SemanticsActions.Expand))
        if (expandable.fetchSemanticsNodes().isNotEmpty()) {
            expandable[0].performSemanticsAction(SemanticsActions.Expand) { it() }
            compose.mainClock.advanceTimeBy(900)
        }
    }

    @Test fun appleFindIsIndependentOfConnectAndDoesNotFollowAReplacement() = checkFindAction(DesignSystem.Apple)
    @Test fun materialFindIsIndependentOfConnectAndDoesNotFollowAReplacement() = checkFindAction(DesignSystem.Material)

    private fun checkFindAction(design: DesignSystem) {
        val device = mutableStateOf(saved("My Pro 3"))
        compose.setContent {
            LibrePodsTheme(designSystem = design) {
                val pair = device.value
                DeviceListScreen(mapOf(pair.macAddress to pair), {}, { fail("unexpected device navigation") },
                    {}, onConnectDevice = { fail("unexpected connection") })
            }
        }
        compose.onNodeWithText("Find AirPods on iCloud.com").assertDoesNotExist()
        compose.onNodeWithText("Open Find Devices").assertDoesNotExist()
        compose.onNodeWithContentDescription("Find My Pro 3").performClick()
        expand()
        compose.onNodeWithText("How to set up Find My").performScrollTo().performClick()
        compose.onNodeWithText("Pair your AirPods with an iPhone", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Check Find My service").assertDoesNotExist()
        assertNull(shadowOf(context).nextStartedActivity)
        compose.onNodeWithText("Open Find Devices").performScrollTo().performClick()
        val intent = shadowOf(context).nextStartedActivity
        assertEquals(Intent.ACTION_VIEW, intent.action)
        assertTrue(intent.hasCategory(Intent.CATEGORY_BROWSABLE))
        assertEquals("https://www.icloud.com/find", intent.dataString)
        assertNull(intent.extras)
        assertNull(intent.clipData)
        compose.runOnIdle { device.value = saved("Replacement") }
        compose.onNodeWithText("Open Find Devices").assertDoesNotExist()
        compose.onNodeWithContentDescription("Find Replacement").assertIsDisplayed()
    }

    @Test fun foregroundReadingsStaySeparateAndAreForgottenOnClose() {
        val device = saved("AirPods Pro 3")
        val visible = mutableStateOf(true)
        val theme = mutableStateOf(DesignSystem.Material)
        compose.setContent {
            LibrePodsTheme(designSystem = theme.value, darkTheme = theme.value == DesignSystem.Apple) {
                if (visible.value) FindAirPodsSheet(device, signals, NearbyScanStatus.ACTIVE) { visible.value = false }
            }
        }
        for (design in DesignSystem.entries) {
            compose.runOnIdle { theme.value = design; visible.value = true }
            expand()
            compose.onAllNodesWithText("No recent signal").assertCountEquals(2)
            compose.runOnIdle {
                assertEquals(1, signals.subscriptionCount.value)
                val now = SystemClock.elapsedRealtimeNanos()
                assertTrue(signals.tryEmit(NearbySignal(SignalKind.PAIR, -58, now)))
                assertTrue(signals.tryEmit(NearbySignal(SignalKind.CASE, -76, now)))
            }
            compose.onNodeWithText("-58 dBm", substring = true).assertIsDisplayed()
            compose.onNodeWithText("-76 dBm", substring = true).assertIsDisplayed()
            captureSheet(design.name.lowercase())
            compose.runOnIdle { assertTrue(signals.tryEmit(null)) }
            compose.onAllNodesWithText("No recent signal").assertCountEquals(2)
            compose.runOnIdle {
                assertTrue(signals.tryEmit(NearbySignal(SignalKind.PAIR, -48, SystemClock.elapsedRealtimeNanos())))
            }
            compose.onNodeWithText("-48 dBm", substring = true).assertIsDisplayed()
            compose.onNodeWithText("Only the earbuds", substring = true).assertIsDisplayed()
            compose.onNodeWithText("Done").performClick()
            compose.runOnIdle { assertEquals(0, signals.subscriptionCount.value) }
        }
        assertNull(shadowOf(context).nextStartedActivity)
    }

    @Test fun stoppedScannerExplainsTheCauseAndResumesWithoutOldReadings() {
        val device = saved("AirPods Pro 3")
        val status = mutableStateOf(NearbyScanStatus.ACTIVE)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) { FindAirPodsSheet(device, signals, status.value) {} }
        }
        expand()
        for ((stopped, hint) in listOf(
            NearbyScanStatus.BLUETOOTH_OFF to "Turn on Bluetooth",
            NearbyScanStatus.MICROPHONE to "Nearby search is paused",
            NearbyScanStatus.RETRYING to "LibrePods will try again automatically",
            NearbyScanStatus.UNAVAILABLE to "Bluetooth readings are unavailable",
        )) {
            compose.runOnIdle {
                assertEquals(1, signals.subscriptionCount.value)
                assertTrue(signals.tryEmit(NearbySignal(SignalKind.CASE, -64, SystemClock.elapsedRealtimeNanos())))
            }
            compose.onNodeWithText("-64 dBm", substring = true).assertExists()
            compose.runOnIdle { status.value = stopped }
            compose.onNodeWithText(hint, substring = true).assertIsDisplayed()
            compose.onNodeWithText("Waiting for a fresh", substring = true).assertDoesNotExist()
            compose.onNodeWithText("dBm", substring = true).assertDoesNotExist()
            compose.onNodeWithText("Open Find Devices").assertExists()
            compose.runOnIdle {
                assertEquals(0, signals.subscriptionCount.value)
                status.value = NearbyScanStatus.ACTIVE
            }
            compose.onAllNodesWithText("No recent signal").assertCountEquals(2)
        }
    }

    private fun captureSheet(name: String) {
        val bitmap = compose.onNodeWithTag("airpods-finder").captureToImage().asAndroidBitmap()
        val output = File("build/overlay-previews/find-airpods-$name.png")
        output.parentFile?.mkdirs()
        output.outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
    }

    private fun emit(kind: SignalKind, rssi: Int) {
        compose.runOnIdle {
            assertEquals(1, signals.subscriptionCount.value)
            ShadowSystemClock.advanceBy(Duration.ofMillis(100))
            assertTrue(signals.tryEmit(NearbySignal(kind, rssi, SystemClock.elapsedRealtimeNanos())))
        }
    }

    @Test fun waitingForIdleRetriesOnlyBeforeSubmissionAndStopsWhenTheTargetChanges() = runTest {
        val state = MutableStateFlow(AppleState(controlSession = 1, liveFirmwareMetadata = CaseSignalFixture.info))
        val attempts = mutableListOf<Long>()
        backgroundScope.launch {
            state.whenFindIdle {
                attempts += it.session
                it.session == 1L && attempts.size == 2
            }
        }
        delay(5_000)
        assertEquals(listOf(1L, 1L), attempts)
        state.value = state.value.copy(controlSession = 2)
        delay(500)
        state.value = AppleState()
        delay(4_000)
        assertEquals(listOf(1L, 1L, 2L), attempts)
    }

    @Test fun appleCaseSearchFollowsTheVerifiedPair() = checkCaseSearch(DesignSystem.Apple)
    @Test fun materialCaseSearchFollowsTheVerifiedPair() = checkCaseSearch(DesignSystem.Material)

    private fun checkCaseSearch(design: DesignSystem) {
        val device = saved("My Pro 3", keys = emptyList())
        val status = mutableStateOf(NearbyScanStatus.ACTIVE)
        val initial = AppleSettings(hostAutoPause = false)
        compose.setContent {
            LibrePodsTheme(designSystem = design, darkTheme = design == DesignSystem.Apple) {
                FindAirPodsSheet(device, signals, status.value) {}
            }
        }
        expand()
        val setting = compose.onNodeWithText("Keep case discoverable")
        emit(SignalKind.SETUP_CASE, -40)
        compose.onNodeWithText("Nearby Pro 3 case").assertExists()
        setting.assertDoesNotExist()
        compose.runOnIdle {
            device.loadInitialState(AppleState(caseSignal = CaseSignalFixture.match()), initial, CaseSignalFixture.info)
        }
        emit(SignalKind.IDENTIFIED_CASE, -56)
        setting.performScrollTo().assertIsOff().assert(hasText("24 hours", substring = true)).performClick()
        setting.assertIsOn().assert(hasText("Waiting for your case’s signal"))
        setting.assert(hasText("recognize lid openings", substring = true))
        compose.onNodeWithText("-56 dBm", substring = true).assertExists()
        assertEquals(initial.copy(caseSearchEnabled = true), device.settings.value)

        val end = Date(System.currentTimeMillis() + 10_000L)
        compose.runOnIdle { device.updateSettings { it.copy(caseSearchUntilMs = end.time) } }
        val date = DateFormat.getDateFormat(context).format(end)
        val time = DateFormat.getTimeFormat(context).format(end)
        setting.assert(hasText("Until $date at $time"))
        captureSheet("case-search-${design.name.lowercase()}")
        compose.mainClock.advanceTimeBy(11_000)
        setting.assert(hasText("Search ended"))
        compose.runOnIdle {
            device.loadInitialState(device.state.value.copy(magicKeys = MagicKeyType.entries.associateWith {
                ByteArray(16) { 1 }
            }), device.settings.value, CaseSignalFixture.info)
        }
        setting.assert(hasText("Waiting for the next case opening"))
        setting.assert(!hasText("recognize lid openings", substring = true))

        for (pause in listOf(NearbyScanStatus.BLUETOOTH_OFF, NearbyScanStatus.MICROPHONE)) {
            compose.runOnIdle {
                device.updateSettings {
                    it.copy(caseSearchEnabled = true, caseSearchUntilMs = System.currentTimeMillis() + 60_000L)
                }
                status.value = pause
            }
            setting.performScrollTo().assertIsOn().assertIsEnabled().performClick()
            setting.assertIsOff()
            assertEquals(initial, device.settings.value)
            assertEquals(0, signals.subscriptionCount.value)
        }
    }

    @Test fun rememberingACaseClearsTheUnknownReadingAndNeedsNoButtons() {
        val device = saved("My Pro 3", keys = emptyList())
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple, darkTheme = true) {
                FindAirPodsSheet(device, signals, NearbyScanStatus.ACTIVE) {}
            }
        }
        expand()
        emit(SignalKind.SETUP_CASE, -40)
        compose.onNodeWithText("Nearby Pro 3 case").assertExists()
        compose.runOnIdle {
            device.loadInitialState(AppleState(caseSignal = CaseSignalFixture.match()), AppleSettings(), CaseSignalFixture.info)
        }
        compose.onNodeWithText("Your charging case").assertIsDisplayed()
        compose.onNodeWithText("Nearby Pro 3 case").assertDoesNotExist()
        compose.onNodeWithText("dBm", substring = true).assertDoesNotExist()
        emit(SignalKind.SETUP_CASE, -31)
        compose.onNodeWithText("dBm", substring = true).assertDoesNotExist()
        emit(SignalKind.IDENTIFIED_CASE, -76)
        compose.onNodeWithText("-76 dBm", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Identify case").assertDoesNotExist()
        captureSheet("identified")
    }

    @Test fun oneNearbyPro3CaseWorksWithoutKeysAndMultipleCasesHideTheNumber() {
        val device = saved("My Pro 3", keys = emptyList())
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple, darkTheme = true) {
                FindAirPodsSheet(device, signals, NearbyScanStatus.ACTIVE) {}
            }
        }
        expand()
        emit(SignalKind.SETUP_CASE, -64)
        compose.onNodeWithText("Nearby Pro 3 case").assertIsDisplayed()
        compose.onNodeWithText("-64 dBm", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Charging case").assertDoesNotExist()
        captureSheet("nearby-case")

        emit(SignalKind.MULTIPLE_CASES, -51)
        compose.onNodeWithText("Multiple Pro 3 cases", substring = true).assertIsDisplayed()
        compose.onNodeWithText("dBm", substring = true).assertDoesNotExist()
    }

    @Test fun pairedCaseOutranksEvenANewerSetupSignal() {
        val device = saved("AirPods Pro 3")
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                FindAirPodsSheet(device, signals, NearbyScanStatus.ACTIVE) {}
            }
        }
        expand()
        emit(SignalKind.SETUP_CASE, -44)
        compose.onNodeWithText("Nearby Pro 3 case").assertIsDisplayed()
        emit(SignalKind.CASE, -72)
        emit(SignalKind.SETUP_CASE, -48)
        compose.onNodeWithText("Charging case").assertIsDisplayed()
        compose.onNodeWithText("-72 dBm", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Nearby Pro 3 case").assertDoesNotExist()
        compose.onAllNodesWithText("dBm", substring = true).assertCountEquals(1)
        emit(SignalKind.MULTIPLE_CASES, -51)
        compose.onNodeWithText("-72 dBm", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Multiple Pro 3 cases", substring = true).assertDoesNotExist()
        compose.runOnIdle { ShadowSystemClock.advanceBy(Duration.ofSeconds(16)) }
        compose.mainClock.advanceTimeBy(1100)
        emit(SignalKind.SETUP_CASE, -40)
        compose.onNodeWithText("Nearby Pro 3 case").assertDoesNotExist()
        compose.onNodeWithText("dBm", substring = true).assertDoesNotExist()
        compose.runOnIdle { assertTrue(signals.tryEmit(null)) }
        emit(SignalKind.SETUP_CASE, -46)
        compose.onNodeWithText("-46 dBm", substring = true).assertIsDisplayed()
    }

    @Test fun originalProDoesNotOfferASeparateCaseMeter() {
        val device = saved("Original", AirPodsModel.AIRPODS_PRO_1)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) { FindAirPodsSheet(device, signals, NearbyScanStatus.ACTIVE) {} }
        }
        expand()
        emit(SignalKind.CASE, -38)
        emit(SignalKind.SETUP_CASE, -44)
        compose.onNodeWithText("Nearby Pro 3 case").assertDoesNotExist()
        compose.onNodeWithText("Charging case").assertDoesNotExist()
        compose.onNodeWithText("No recent signal").assertIsDisplayed()
        compose.onNodeWithText("dBm", substring = true).assertDoesNotExist()
    }

    @Test fun freshEarbudSignalDoesNotKeepOldCaseReadingAlive() {
        val device = saved("AirPods Pro 3")
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) { FindAirPodsSheet(device, signals, NearbyScanStatus.ACTIVE) {} }
        }
        expand()
        compose.runOnIdle {
            ShadowSystemClock.advanceBy(Duration.ofSeconds(20))
            val now = SystemClock.elapsedRealtimeNanos()
            assertTrue(signals.tryEmit(NearbySignal(SignalKind.CASE, -76, now - 14_000_000_000L)))
            assertTrue(signals.tryEmit(NearbySignal(SignalKind.PAIR, -58, now)))
        }
        compose.onNodeWithText("-76 dBm", substring = true).assertIsDisplayed()
        compose.runOnIdle {
            ShadowSystemClock.advanceBy(Duration.ofMillis(1200))
            assertTrue(signals.tryEmit(NearbySignal(SignalKind.PAIR, -53, SystemClock.elapsedRealtimeNanos())))
        }
        compose.mainClock.advanceTimeBy(1100)
        compose.onNodeWithText("-76 dBm", substring = true).assertDoesNotExist()
        compose.onNodeWithText("No recent signal").assertIsDisplayed()
        compose.onNodeWithText("-53 dBm", substring = true).assertIsDisplayed()
    }

    @Test @Config(qualifiers = "en-w640dp-h360dp-mdpi")
    fun caseOnlyWorksWithLargeTextAndSetupRemainsReachable() {
        val device = saved("My Pro 3", keys = listOf(MagicKeyType.ENC_KEY))
        compose.setContent {
            CompositionLocalProvider(LocalDensity provides Density(LocalDensity.current.density, fontScale = 1.5f)) {
                LibrePodsTheme(designSystem = DesignSystem.Material) { FindAirPodsSheet(device, signals, NearbyScanStatus.ACTIVE) {} }
            }
        }
        expand()
        compose.runOnIdle {
            assertTrue(signals.tryEmit(NearbySignal(SignalKind.CASE, -65, SystemClock.elapsedRealtimeNanos())))
        }
        compose.onNodeWithText("-65 dBm", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("AirPods").assertDoesNotExist()
        compose.onNodeWithText("LibrePods can recognize the case", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("How to set up Find My").performScrollTo().performClick()
        compose.onNodeWithText("In Bluetooth settings", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Hide setup steps").performScrollTo().performClick()
        compose.onNodeWithText("In Bluetooth settings", substring = true).assertDoesNotExist()
        compose.onNodeWithText("Open Find Devices").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Done").assertIsDisplayed()
    }

    @Test fun onlyValidStrengthAndTheOriginalObservationTimeCount() {
        val sample = NearbySignal(SignalKind.PAIR, -88, 10_000_000_000L)
        assertNull(sample.ageSeconds(9_999_999_999L))
        assertEquals(0, sample.ageSeconds(10_000_000_000L))
        assertEquals(14, sample.ageSeconds(24_999_999_999L))
        assertNull(sample.ageSeconds(25_000_000_000L))
        assertNull(sample.copy(rssi = 127).ageSeconds(11_000_000_000L))
        assertNull(sample.copy(rssi = -128).ageSeconds(11_000_000_000L))
    }
}
