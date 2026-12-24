/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.bluetooth.att.types.HearingDiagnosticHistory
import me.kavishdevar.librepods.core.bluetooth.att.types.parseSavedHearingDiagnostics
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.time.Instant

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w360dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class HearingDiagnosticsPanelTest {
    @get:Rule val compose = createComposeRule()

    @Test fun apple() = exercise(DesignSystem.Apple)
    @Test fun material() = exercise(DesignSystem.Material)

    @Test fun savedResultsShowOnlyTheReportedLayoutWithoutCalibrationEstimates() {
        val state = mutableStateOf<DiagnosticView>(DiagnosticView.Idle)
        val data = ByteArray(71).apply {
            this[0] = 8
            this[1] = 1
            this[18] = 2
            this[27] = 44
        }
        fun saved(product: Int) = requireNotNull(parseSavedHearingDiagnostics(data, product)).let {
            DiagnosticView.Result(it)
        }
        val context = RuntimeEnvironment.getApplication()
        fun label(id: Int) = compose.onNodeWithText(context.getString(id), substring = true)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                HearingDiagnosticsPanel(state.value, savedOnly = true) { state.value = saved(0x2024) }
            }
        }
        label(R.string.vent_detail).assertDoesNotExist()
        label(R.string.vent_read).performClick()
        label(R.string.saved_diagnostics_speaker).assertIsDisplayed()
        compose.onNodeWithText("UTC", substring = true).assertDoesNotExist()
        label(R.string.saved_diagnostics_incomplete).assertIsDisplayed()
        state.value = saved(0x201b)
        label(R.string.saved_diagnostics_speaker).assertDoesNotExist()
        compose.onNodeWithText(context.getString(R.string.saved_diagnostics_anc, "44 · 0 · 0")).assertIsDisplayed()
        label(R.string.vent_normal).assertDoesNotExist()
    }

    private fun pro3(leftFlags: Int, rightFlags: Int): DiagnosticView.Result {
        val left = Instant.parse("2026-09-10T23:59:59Z")
        val right = left.plusSeconds(1)
        val bytes = ByteBuffer.allocate(71).order(ByteOrder.LITTLE_ENDIAN).put(8)
            .putLong(left.epochSecond).putLong(right.epochSecond).putInt(leftFlags).putInt(rightFlags).array()
        val record = requireNotNull(parseSavedHearingDiagnostics(bytes, 0x2027))
        return DiagnosticView.Result(record, requireNotNull(HearingDiagnosticHistory.observe(null, record, right)))
    }

    @Test fun savedComponentFlagsRemainVisibleWhenCalibrationIsInconclusive() {
        val view = pro3((1 shl 8) or (1 shl 14), 1 shl 9)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                HearingDiagnosticsPanel(view) { error("Unexpected read") }
            }
        }
        val context = RuntimeEnvironment.getApplication()
        fun flags(vararg ids: Int) = context.getString(R.string.saved_diagnostics_flags,
            ids.joinToString(", ") { context.getString(it) })
        compose.onNodeWithText(flags(R.string.saved_diagnostics_frequency, R.string.saved_diagnostics_inner_mic))
            .assertIsDisplayed()
        compose.onNodeWithText(flags(R.string.saved_diagnostics_speaker)).assertIsDisplayed()
        compose.onNodeWithText(context.getString(R.string.vent_incomplete)).assertIsDisplayed()
    }

    private fun exercise(design: DesignSystem) {
        val state = mutableStateOf<DiagnosticView>(DiagnosticView.Idle)
        var requests = 0
        fun label(id: Int) = compose.onNodeWithText(RuntimeEnvironment.getApplication().getString(id), substring = true)
        compose.setContent {
            LibrePodsTheme(designSystem = design) {
                HearingDiagnosticsPanel(state.value) {
                    requests++
                    state.value = DiagnosticView.Busy
                }
            }
        }
        label(R.string.vent_read).assertIsDisplayed()
        assertEquals(0, requests)
        label(R.string.vent_read).performClick()
        label(R.string.vent_busy).assertIsDisplayed()
        label(R.string.vent_read).assertDoesNotExist()
        state.value = pro3(0, 1 shl 10)
        val context = RuntimeEnvironment.getApplication()
        fun dated(side: Int, date: String) = compose.onNodeWithText(
            context.getString(R.string.saved_diagnostics_ear_date, context.getString(side), date))
        dated(R.string.left, "2026-09-10").assertIsDisplayed()
        dated(R.string.right, "2026-09-11").assertIsDisplayed()
        label(R.string.saved_diagnostics_no_flags).assertIsDisplayed()
        val savedRearVent = context.getString(R.string.saved_diagnostics_flags,
            context.getString(R.string.saved_diagnostics_rear_vent))
        compose.onNodeWithText(savedRearVent).assertIsDisplayed()
        label(R.string.vent_right).assertIsDisplayed()
        label(R.string.vent_retest).assertIsDisplayed()
        state.value = DiagnosticView.Invalid(0, 1)
        label(R.string.vent_invalid).assertIsDisplayed()
        label(R.string.vent_right).assertDoesNotExist()
        label(R.string.saved_diagnostics_no_flags).assertDoesNotExist()
        compose.onNodeWithText(savedRearVent).assertDoesNotExist()
        dated(R.string.right, "2026-09-11").assertDoesNotExist()
        assertEquals(1, requests)
    }
}
