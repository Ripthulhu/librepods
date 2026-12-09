/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.assertIsNotSelected
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import me.kavishdevar.librepods.core.data.StemCameraAction
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.services.CameraDiagnosticReport
import me.kavishdevar.librepods.services.CameraDiagnosticsState
import me.kavishdevar.librepods.services.CameraShutterAdapters
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "en-rUS-w448dp-h998dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class CameraControlScreenTest {
    @get:Rule val compose = createComposeRule()
    private val camera = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE

    @Test fun missingAccessOffersSetupAndOffWithoutChangingTheSavedTriggerOnEntry() {
        val changes = mutableListOf<StemCameraAction>()
        var setup = 0
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            CameraControlContent(AppleSettings(cameraPackage = camera, cameraAction = StemCameraAction.SINGLE),
                connected = true, writing = false, accessibilityAvailable = false, error = null,
                navigateBack = {}, onCameraAction = { changes += it }, onAccessibility = { setup++ })
        } }
        compose.runOnIdle { assertTrue(changes.isEmpty()) }
        compose.onNodeWithTag("camera-trigger-SINGLE").assertIsSelected().assertIsNotEnabled()
        compose.onNodeWithTag("camera-trigger-HOLD").assertIsNotEnabled()
        compose.onNodeWithTag("camera-trigger-OFF").assertIsEnabled().performClick()
        compose.onNodeWithTag("camera-accessibility-setup").performScrollTo().performClick()
        compose.runOnIdle { assertEquals(listOf(StemCameraAction.OFF), changes); assertEquals(1, setup) }
        compose.onNodeWithText(camera).assertDoesNotExist()
        compose.onNodeWithTag("camera-diagnostics-capture").assertDoesNotExist()
    }

    @Test fun disconnectDisablesTheOpenPickerWithoutRewritingItsSelection() {
        val connected = mutableStateOf(true)
        val changes = mutableListOf<StemCameraAction>()
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Material) {
            CameraControlContent(AppleSettings(cameraPackage = camera, cameraAction = StemCameraAction.HOLD),
                connected = connected.value, writing = false, accessibilityAvailable = true, error = null,
                navigateBack = {}, onCameraAction = { changes += it }, onAccessibility = {})
        } }
        compose.onNodeWithTag("camera-trigger-HOLD").assertIsSelected().assertIsEnabled()
        compose.runOnIdle { connected.value = false }
        for (action in StemCameraAction.entries) compose.onNodeWithTag("camera-trigger-${action.name}").assertIsNotEnabled()
        compose.onNodeWithTag("camera-trigger-HOLD").assertIsSelected()
        compose.onNodeWithTag("camera-accessibility-setup").assertDoesNotExist()
        compose.runOnIdle { assertTrue(changes.isEmpty()) }
    }

    @Test fun unsupportedSavedCameraIsNotSilentlyRepresentedAsAnEnabledPixelTrigger() {
        val changes = mutableListOf<StemCameraAction>()
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            CameraControlContent(AppleSettings(cameraPackage = "other.camera", cameraAction = StemCameraAction.SINGLE),
                connected = true, writing = false, accessibilityAvailable = true, error = null,
                navigateBack = {}, onCameraAction = { changes += it }, onAccessibility = {})
        } }
        compose.onNodeWithTag("camera-trigger-SINGLE").assertIsNotSelected()
        compose.runOnIdle { assertTrue(changes.isEmpty()) }
        compose.onNodeWithTag("camera-trigger-HOLD").performClick()
        compose.runOnIdle { assertEquals(listOf(StemCameraAction.HOLD), changes) }
    }

    @Test fun diagnosticsStartOnlyAfterExplicitCapture() {
        var captures = 0
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            CameraDiagnosticsContent(CameraDiagnosticsState(), canCapture = true, exporting = false,
                message = null, onCapture = { captures++ }, onStop = {}, onExport = {}, onClear = {})
        } }
        compose.runOnIdle { assertEquals(0, captures) }
        compose.onNodeWithTag("camera-diagnostics-capture").assertIsEnabled().performClick()
        compose.runOnIdle { assertEquals(1, captures) }
        compose.onNodeWithTag("camera-diagnostics-export").assertDoesNotExist()
    }

    @Test fun completedDiagnosticReportCanBeExportedAndClearedWithoutServiceAccess() {
        var exports = 0
        var clears = 0
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            CameraDiagnosticsContent(CameraDiagnosticsState(sampleCount = 4,
                report = CameraDiagnosticReport(123L, "completed", "{}")), canCapture = false,
                exporting = false, message = null, onCapture = { error("No service") }, onStop = {},
                onExport = { exports++ }, onClear = { clears++ })
        } }
        compose.onNodeWithTag("camera-diagnostics-capture").assertIsNotEnabled()
        compose.onNodeWithTag("camera-diagnostics-export").assertIsEnabled().performClick()
        compose.onNodeWithTag("camera-diagnostics-clear").assertIsEnabled().performClick()
        compose.runOnIdle { assertEquals(1, exports); assertEquals(1, clears) }
    }
}
