/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import java.io.File
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.att.types.HearingSelfCheckBaseline
import me.kavishdevar.librepods.core.bluetooth.att.types.SpeakerReading
import me.kavishdevar.librepods.presentation.components.apple.HearingHealthSettings
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.utils.SpeakerChecks
import me.kavishdevar.librepods.utils.SpeakerPass
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w360dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class SpeakerCheckPanelTest {
    @get:Rule val compose = createComposeRule()

    @Test fun apple() = exercise(DesignSystem.Apple)
    @Test fun material() = exercise(DesignSystem.Material)

    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Test fun appleResultsAndSavedChecks() = preview(DesignSystem.Apple, 1f)

    @Config(qualifiers = "w320dp-h720dp-mdpi")
    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Test fun compactMaterialWithEnlargedText() = preview(DesignSystem.Material, 1.3f)

    private fun preview(design: DesignSystem, scale: Float) {
        val open = mutableStateOf(false)
        val dates = HearingSelfCheckBaseline(12uL, 15uL)
        val first = SpeakerPass(dates, SpeakerReading(0, false), SpeakerReading(4, false))
        val data = mutableStateOf(SpeakerChecks(first))
        val context = RuntimeEnvironment.getApplication()
        fun label(id: Int) = compose.onNodeWithText(context.getString(id))
        fun capture(stage: String) {
            val bitmap = compose.onRoot().captureToImage().asAndroidBitmap()
            val path = File("build/overlay-previews/diagnostics-$design-$stage.png")
            path.parentFile?.mkdirs()
            path.outputStream().use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        }
        compose.setContent {
            LibrePodsTheme(designSystem = design, darkTheme = design == DesignSystem.Apple) {
                CompositionLocalProvider(LocalDensity provides Density(LocalDensity.current.density, scale)) {
                    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.surfaceContainer) {
                        Column(Modifier.verticalScroll(rememberScrollState()).padding(16.dp),
                            horizontalAlignment = Alignment.CenterHorizontally,
                            verticalArrangement = Arrangement.spacedBy(16.dp)) {
                            if (!open.value) {
                                HearingHealthSettings(true, true, {}, {}, {}, { open.value = true }, true)
                            } else {
                                SpeakerCheckPanel(data.value, false, null) { error("Unexpected action") }
                                HearingDiagnosticsPanel(DiagnosticView.Idle) { error("Unexpected read") }
                            }
                        }
                    }
                }
            }
        }
        capture("menu")
        label(R.string.vent_title).performClick()
        label(R.string.speaker_second).assertIsDisplayed()
        capture("first")
        data.value = SpeakerChecks(first, SpeakerPass(dates, SpeakerReading(92, true), SpeakerReading(null, false)))
        label(R.string.speaker_second).assertDoesNotExist()
        capture("compare")
        label(R.string.vent_read).performScrollTo().assertIsDisplayed()
        label(R.string.speaker_clear).performScrollTo().performClick()
        label(R.string.cancel).performClick()
    }

    @Test fun expiredRequestsCannotReadOrRequeue() {
        val request = SpeakerChecks().begin(HearingSelfCheckBaseline(1uL, 2uL), System.currentTimeMillis() - 600_010)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                SpeakerCheckPanel(request, false, R.string.speaker_worn) { error("Unexpected action") }
            }
        }
        val context = RuntimeEnvironment.getApplication()
        fun label(id: Int) = compose.onNodeWithText(context.getString(id))
        label(R.string.speaker_expired).assertIsDisplayed()
        label(R.string.speaker_clear).assertIsDisplayed()
        label(R.string.speaker_read).assertDoesNotExist()
        label(R.string.speaker_first).assertDoesNotExist()
    }

    @Test fun aBlockedCheckCanReopenOnTheSameScreenWithoutSendingByItself() {
        val busy = mutableStateOf(false)
        val hint = mutableStateOf<Int?>(null)
        val actions = mutableListOf<SpeakerAction>()
        val context = RuntimeEnvironment.getApplication()
        fun label(id: Int) = compose.onNodeWithText(context.getString(id), substring = true)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                SpeakerCheckPanel(SpeakerChecks(), busy.value, hint.value) { actions.add(it) }
            }
        }
        label(R.string.speaker_first).performClick()
        label(R.string.speaker_send).performClick()
        busy.value = true
        label(R.string.speaker_first).assertDoesNotExist()
        hint.value = R.string.speaker_worn
        busy.value = false
        label(R.string.speaker_worn).assertIsDisplayed()
        label(R.string.speaker_first).assertDoesNotExist()
        hint.value = R.string.speaker_unavailable
        label(R.string.speaker_first).performClick()
        label(R.string.speaker_send).assertIsDisplayed()
        label(R.string.cancel).performClick()
        assertEquals(listOf(SpeakerAction.START), actions)
    }

    private fun exercise(design: DesignSystem) {
        val ui = mutableStateOf(SpeakerChecks())
        val actions = mutableListOf<SpeakerAction>()
        val context = RuntimeEnvironment.getApplication()
        fun label(id: Int) = compose.onNodeWithText(context.getString(id), substring = true)
        compose.setContent {
            LibrePodsTheme(designSystem = design) {
                SpeakerCheckPanel(ui.value, false, null) { actions.add(it) }
            }
        }
        label(R.string.speaker_first).performClick()
        label(R.string.cancel).performClick()
        assertEquals(0, actions.size)
        label(R.string.speaker_first).performClick()
        label(R.string.speaker_send).performClick()
        assertEquals(listOf(SpeakerAction.START), actions)
        val dates = HearingSelfCheckBaseline(12uL, 15uL)
        val pending = SpeakerChecks().begin(dates, System.currentTimeMillis())
        ui.value = pending
        label(R.string.speaker_uncertain).assertIsDisplayed()
        label(R.string.speaker_first).assertDoesNotExist()
        label(R.string.speaker_read).performClick()
        assertEquals(listOf(SpeakerAction.START, SpeakerAction.READ), actions)
        val one = SpeakerPass(dates, SpeakerReading(87, false), null)
        ui.value = pending.copy(pending = pending.pending!!.copy(partial = one))
        label(R.string.speaker_missing).assertIsDisplayed()
        label(R.string.speaker_keep).performClick()
        assertEquals(SpeakerAction.KEEP, actions.last())
        ui.value = SpeakerChecks(one, SpeakerPass(dates, SpeakerReading(12, true), SpeakerReading(null, false)))
        label(R.string.speaker_second).assertDoesNotExist()
        compose.onNodeWithText("First · No flag · Score 87/100\nSecond · Speaker flagged · Score 12/100", substring = true).assertIsDisplayed()
        compose.onNodeWithText("First · No fresh result\nSecond · No flag · No score", substring = true).assertIsDisplayed()
        label(R.string.speaker_clear).performClick()
        label(R.string.cancel).performClick()
        assertEquals(3, actions.size)
    }
}
