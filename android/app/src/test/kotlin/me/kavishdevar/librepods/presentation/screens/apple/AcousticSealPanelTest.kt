/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.v2.createComposeRule
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.aacp.EarTipFit
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.presentation.components.apple.HearingHealthSettings
import me.kavishdevar.librepods.presentation.components.apple.supportsEarTipFit
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.utils.EarTipFitPlayer.Outcome
import me.kavishdevar.librepods.utils.MediaController
import kotlinx.coroutines.runBlocking
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w360dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class AcousticSealPanelTest {
    @get:Rule val compose = createComposeRule()
    private val ear = EarTipFit.Ear(-3f, 0f, 0f)
    private val mixed = EarTipFit.Result(ear, ear.copy(seal = -0.5f))

    @Test fun standardBuildOffersFitOnTheVerifiedModelWithRouteChecks() {
        for (model in AirPodsModel.entries) {
            assertFalse(supportsEarTipFit(model, 35))
            for (sdk in 36..37) assertEquals(model == AirPodsModel.AIRPODS_PRO_3, supportsEarTipFit(model, sdk))
        }
    }

    @Test fun appleFitEntryIsIndependentOfHearingAid() = menu(DesignSystem.Apple)
    @Test fun materialFitEntryIsIndependentOfHearingAid() = menu(DesignSystem.Material)

    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Test fun fitMenuAndComparisonRemainReadableOnANarrowScreen() {
        val showResult = mutableStateOf(false)
        val testResult = sealView(Outcome.COMPLETE, mixed.copy(left = ear.copy(seal = 2.64f)),
            previous = SealScores(2.28f, -2.72f))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple, darkTheme = true) {
                Surface(Modifier.fillMaxSize()) {
                    if (showResult.value) {
                        AcousticSealPanel(testResult, null, {}, {}, Modifier.fillMaxSize())
                    } else {
                        Column { HearingHealthSettings(true, true, {}, {}, navigateToSeal = { showResult.value = true }) }
                    }
                }
            }
        }
        fun capture(page: String) {
            val bitmap = compose.onRoot().captureToImage().asAndroidBitmap()
            val path = File("build/overlay-previews/ear-tip-$page.png")
            path.parentFile?.mkdirs()
            path.outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        }
        compose.onNodeWithText("Check the acoustic seal in each ear").assertIsDisplayed()
        capture("menu")
        compose.onNodeWithText("Ear Tip Fit Test").performClick()
        compose.onNodeWithText("Compare with previous fit").performScrollTo().performClick()
        compose.onNodeWithText("Previous -2.72").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Test again").assertIsDisplayed()
        capture("example")
    }

    private fun menu(design: DesignSystem) {
        var taps = 0
        val hasHearing = mutableStateOf(false)
        compose.setContent {
            LibrePodsTheme(designSystem = design) {
                HearingHealthSettings(hasHearing.value, hasHearing.value, {}, {}, navigateToSeal = { taps++ })
            }
        }
        val entry = compose.onNodeWithText("Ear Tip Fit Test")
        entry.assertIsDisplayed().performClick()
        hasHearing.value = true
        entry.assertIsDisplayed().performClick()
        assertEquals(2, taps)
        compose.onNodeWithText("Hearing sensor checks").assertDoesNotExist()
    }

    @Test fun onlySuccessfulConfidentMeasurementsProduceVerdicts() {
        assertEquals(SealView.Measured(EarTipFit.Standalone(true, false), SealScores(0f, -0.5f)),
            sealView(Outcome.COMPLETE, mixed))
        assertEquals(SealView.Notice(R.string.seal_inconclusive),
            sealView(Outcome.COMPLETE, mixed.copy(right = ear.copy(confidence = -3.1f))))
        for (outcome in Outcome.entries.filterNot { it == Outcome.COMPLETE })
            assertTrue(sealView(outcome, mixed) is SealView.Notice)
        assertTrue(sealView(Outcome.COMPLETE, null) is SealView.Notice)
    }

    @Test fun previousFitIsOptionalAndNeverShownDuringANewMeasurementOrAnUncertainResult() {
        val first = sealView(Outcome.COMPLETE, mixed) as SealView.Measured
        val state = mutableStateOf<SealView>(first)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                AcousticSealPanel(state.value, null, {}, {})
            }
        }
        compose.onNodeWithText("Adjust your right AirPod", substring = true).assertExists()
        compose.onNodeWithText("Show seal scores").performScrollTo().performClick()
        compose.onNodeWithText("-0.50").assertExists()
        compose.onNodeWithText("Previous", substring = true).assertDoesNotExist()
        state.value = SealView.Playing
        compose.onNodeWithText("-0.50").assertDoesNotExist()
        state.value = sealView(Outcome.COMPLETE, mixed.copy(right = ear.copy(seal = 1.25f)), previous = first.scores)
        compose.onNodeWithText("Compare with previous fit").performScrollTo().performClick()
        compose.onNodeWithText("Previous -0.50").assertExists()
        compose.onNodeWithText("+1.25").assertExists()
        state.value = sealView(Outcome.COMPLETE, mixed.copy(left = ear.copy(confidence = -4f)), previous = first.scores)
        compose.onNodeWithText("Previous -0.50").assertDoesNotExist()
        compose.onNodeWithText("Good seal").assertDoesNotExist()
    }

    @Test fun onlyCompletedConfidentPrivateChecksExposeBothResponses() {
        val result = EarTipFit.Result(
            ear.copy(filterPower = List(20) { if (it == 0) Float.NaN else it.toFloat() }),
            ear.copy(filterPower = List(20) { if (it == 19) -1f else it + 20f }),
        )
        fun rows(outcome: Outcome, data: EarTipFit.Result, show: Boolean) =
            (sealView(outcome, data, show) as? SealView.Measured)?.filterRows
        assertNull(rows(Outcome.COMPLETE, result, false))
        assertNull(rows(Outcome.COMPLETE, mixed, true))
        assertNull(rows(Outcome.COMPLETE, result.copy(left = result.left.copy(confidence = -4f)), true))
        for (outcome in Outcome.entries.filterNot { it == Outcome.COMPLETE }) {
            assertNull(rows(outcome, result, true))
        }
        val values = requireNotNull(rows(Outcome.COMPLETE, result, true)).lines()
        assertEquals(21, values.size)
        assertEquals("bin,left,right", values.first())
        assertEquals("0,,20.0", values[1])
        assertEquals("2,2.0,22.0", values[3])
        assertEquals("19,19.0,", values.last())
    }

    @Test fun filterDetailsAreOptInAndCollapseOnRetry() {
        val full = ear.copy(filterPower = List(20) { it.toFloat() })
        val result = EarTipFit.Result(full, full)
        val state = mutableStateOf(sealView(Outcome.COMPLETE, result))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                AcousticSealPanel(state.value, null, {}, {})
            }
        }
        fun details() = compose.onNodeWithText("bin,left,right", substring = true)
        fun toggle() = compose.onNodeWithText("Show filter response")
        toggle().assertDoesNotExist()
        state.value = sealView(Outcome.COMPLETE, result, showFilter = true)
        details().assertDoesNotExist()
        toggle().performScrollTo().performClick()
        details().assertExists()
        state.value = SealView.Preparing
        details().assertDoesNotExist()
        state.value = sealView(Outcome.COMPLETE, result, showFilter = true)
        toggle().assertExists()
        details().assertDoesNotExist()
    }

    @Test fun apple() = exercise(DesignSystem.Apple)
    @Test fun material() = exercise(DesignSystem.Material)

    @Test fun volumeRepairCannotOverlapTheCheck() = runBlocking {
        assertTrue(MediaController.withIdleMediaVolume {})
        assertEquals(42, MediaController.withFitVolume {
            assertFalse(MediaController.withIdleMediaVolume { fail("unexpected repair") })
            assertNull(MediaController.withFitVolume { 0 })
            42
        })
        assertTrue(MediaController.withIdleMediaVolume {})
    }

    @Test fun errorsGiveSpecificVolumeAdvice() {
        assertEquals(SealView.Notice(R.string.seal_muted), sealView(Outcome.MUTED, null))
        assertEquals(SealView.Notice(R.string.seal_changed), sealView(Outcome.CHANGED, null))
        assertEquals(SealView.Notice(R.string.seal_restore_failed), sealView(Outcome.RESTORE_FAILED, mixed))
    }

    @Test fun stopAndRouteLossKeepOneVolumeWarningUntilRetry() {
        val state = mutableStateOf<SealView>(SealView.Playing)
        val unavailable = mutableStateOf<Int?>(null)
        val warning = mutableStateOf(false)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                AcousticSealPanel(state.value, unavailable.value, start = {
                    warning.value = false
                    state.value = SealView.Preparing
                }, stop = {
                    state.value = SealView.Notice(R.string.seal_interrupted)
                }, volumeUnconfirmed = warning.value)
            }
        }
        fun label(id: Int) = compose.onNodeWithText(RuntimeEnvironment.getApplication().getString(id))
        label(R.string.seal_stop).performClick()
        label(R.string.seal_restore_failed).assertDoesNotExist()
        warning.value = true
        label(R.string.seal_restore_failed).assertExists()
        unavailable.value = R.string.seal_connect
        label(R.string.seal_connect).assertExists()
        label(R.string.seal_restore_failed).assertExists()
        unavailable.value = null
        state.value = sealView(Outcome.RESTORE_FAILED, null)
        label(R.string.seal_restore_failed).assertExists()
        label(R.string.seal_retry).performScrollTo().performClick()
        label(R.string.seal_restore_failed).assertDoesNotExist()
    }

    private fun exercise(design: DesignSystem) {
        val state = mutableStateOf<SealView>(SealView.Ready)
        val blocked = mutableStateOf<Int?>(R.string.seal_wear)
        val diagnostic = mutableStateOf(false)
        var plays = 0
        var stops = 0
        var panelMounts = 0
        fun label(id: Int) = compose.onNodeWithText(RuntimeEnvironment.getApplication().getString(id))
        compose.setContent {
            LibrePodsTheme(designSystem = design) {
                AcousticSealPanel(state.value, blocked.value, { plays++ }, { stops++ },
                    diagnosticActive = diagnostic.value) {
                    DisposableEffect(Unit) {
                        panelMounts++
                        onDispose {}
                    }
                    if (diagnostic.value) androidx.compose.material3.Text("Measuring levels")
                }
            }
        }
        label(R.string.seal_start).assertIsNotEnabled()
        diagnostic.value = true
        label(R.string.seal_start).assertDoesNotExist()
        label(R.string.seal_wear).assertDoesNotExist()
        compose.onNodeWithText("Measuring levels").assertIsDisplayed()
        diagnostic.value = false
        blocked.value = null
        label(R.string.seal_start).assertIsEnabled()
        assertEquals("Sensor controls must survive the change of layout", 1, panelMounts)
        assertEquals(0, plays)
        label(R.string.seal_start).performClick()
        state.value = SealView.Preparing
        label(R.string.seal_start).assertDoesNotExist()
        label(R.string.seal_stop).performClick()
        state.value = SealView.Playing
        label(R.string.seal_stop).assertIsDisplayed()
        state.value = sealView(Outcome.COMPLETE, mixed)
        label(R.string.seal_good).assertIsDisplayed()
        label(R.string.seal_adjust).assertIsDisplayed()
        label(R.string.seal_retry).assertIsDisplayed()
        state.value = SealView.Notice(R.string.seal_inconclusive)
        label(R.string.seal_good).assertDoesNotExist()
        label(R.string.seal_adjust).assertDoesNotExist()
        assertEquals(1, plays)
        assertEquals(1, stops)
    }
}
