/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemCameraAction
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.StemGestureControlState
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.services.CameraShutterAdapters
import me.kavishdevar.librepods.services.CameraShutterCheck
import me.kavishdevar.librepods.services.CameraDiagnosticReport
import me.kavishdevar.librepods.services.CameraDiagnosticsState
import org.junit.Assert.assertEquals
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
class StemControlsScreenTest {
    @get:Rule val compose = createComposeRule()

    @Test fun sixSummaryRowsOpenAChoiceDialogAndKeepSideAndPressType() {
        val choices = mutableListOf<Triple<String, StemPressType, StemAction>>()
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                StemControlsContent(AppleSettings(), StemGestureControlState(7, 7, eligible = true),
                    connected = true, writing = false, accessibilityAvailable = false,
                    foreground = null, readyCamera = null, lastShutterAccepted = null, error = null,
                    navigateBack = {}, onAction = { side, type, action -> choices += Triple(side, type, action) },
                    onCamera = { _, _ -> }, onAccessibility = {})
            }
        }
        compose.onAllNodesWithText("AirPods default").assertCountEquals(6)
        compose.onNodeWithText("Do nothing").assertDoesNotExist()
        compose.onNodeWithText("Host control requested").assertIsDisplayed()
        compose.onNodeWithTag("stem-left-SINGLE_PRESS").performClick()
        compose.onNodeWithText("Do nothing").performClick()
        compose.runOnIdle { assertEquals(listOf(Triple("left", StemPressType.SINGLE_PRESS, StemAction.DO_NOTHING)), choices) }
        compose.onNodeWithTag("stem-right-DOUBLE_PRESS").performScrollTo().performClick()
        compose.onNodeWithText("Next track").performClick()
        compose.runOnIdle { assertEquals(Triple("right", StemPressType.DOUBLE_PRESS, StemAction.NEXT_TRACK), choices.last()) }
    }

    @Test fun cameraTriggerRequiresAccessAndExactPackageWhileOffRemainsAvailable() {
        var accessibilityClicks = 0
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                StemControlsContent(AppleSettings(cameraPackage = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE),
                    StemGestureControlState(), connected = true, writing = false, accessibilityAvailable = false,
                    foreground = null, readyCamera = null, lastShutterAccepted = null, error = null,
                    navigateBack = {}, onAction = { _, _, _ -> }, onCamera = { _, _ -> },
                    onAccessibility = { accessibilityClicks++ })
            }
        }
        compose.onNodeWithText(CameraShutterAdapters.PIXEL_CAMERA_PACKAGE).performScrollTo().assertIsDisplayed()
        compose.onNodeWithTag("stem-camera-trigger").performScrollTo().performClick()
        compose.onNodeWithTag("stem-camera-OFF").assertIsEnabled()
        compose.onNodeWithTag("stem-camera-SINGLE").assertIsNotEnabled()
        compose.onNodeWithTag("stem-camera-HOLD").assertIsNotEnabled()
        compose.onNodeWithText("Close").performClick()
        compose.onNodeWithTag("stem-accessibility").performScrollTo().performClick()
        compose.runOnIdle { assertEquals(1, accessibilityClicks) }
    }

    @Test fun disconnectedDeviceCannotChangeActionsButCanOpenAccessibilitySettings() {
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                StemControlsContent(AppleSettings(cameraAction = StemCameraAction.OFF), StemGestureControlState(),
                    connected = false, writing = false, accessibilityAvailable = false,
                    foreground = null, readyCamera = null, lastShutterAccepted = null, error = null,
                    navigateBack = {}, onAction = { _, _, _ -> error("Must stay disabled") },
                    onCamera = { _, _ -> error("Must stay disabled") }, onAccessibility = {})
            }
        }
        compose.onNodeWithTag("stem-left-SINGLE_PRESS").assertIsNotEnabled()
        compose.onNodeWithTag("stem-camera-package").performScrollTo().assertIsNotEnabled()
        compose.onNodeWithTag("stem-camera-trigger").assertIsNotEnabled()
        compose.onNodeWithTag("stem-accessibility").performScrollTo().assertIsEnabled()
    }

    @Test fun lastCameraNoMatchRemainsVisibleAfterReturningToLibrePods() {
        val camera = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                StemControlsContent(AppleSettings(cameraAction = StemCameraAction.SINGLE, cameraPackage = camera),
                    StemGestureControlState(eligible = true), connected = true, writing = false,
                    accessibilityAvailable = true, foreground = "me.kavishdevar.librepods", readyCamera = null,
                    lastShutterAccepted = null, error = null, navigateBack = {}, onAction = { _, _, _ -> },
                    onCamera = { _, _ -> }, onAccessibility = {}, lastCameraCheck = CameraShutterCheck(camera, false))
            }
        }
        compose.onNodeWithText("Open the selected camera to make its shutter available.")
            .performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Last camera check: no recognized, actionable shutter was found.")
            .performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Recognized shutter available").assertDoesNotExist()
        compose.onNodeWithText("Camera control requested for both stems").assertDoesNotExist()
    }

    @Test fun diagnosticsStartOnlyAfterExplicitCapture() {
        var captures = 0
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                CameraDiagnosticsContent(CameraDiagnosticsState(), canCapture = true, exporting = false,
                    message = null, onCapture = { captures++ }, onStop = {}, onExport = {}, onClear = {})
            }
        }
        compose.runOnIdle { assertEquals(0, captures) }
        compose.onNodeWithTag("camera-diagnostics-capture").assertIsEnabled().performClick()
        compose.runOnIdle { assertEquals(1, captures) }
        compose.onNodeWithTag("camera-diagnostics-export").assertDoesNotExist()
    }

    @Test fun completedDiagnosticReportCanBeExportedAndClearedWithoutServiceAccess() {
        var exports = 0
        var clears = 0
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                CameraDiagnosticsContent(CameraDiagnosticsState(sampleCount = 4,
                    report = CameraDiagnosticReport(123L, "completed", "{}")), canCapture = false,
                    exporting = false, message = null, onCapture = { error("No service") }, onStop = {},
                    onExport = { exports++ }, onClear = { clears++ })
            }
        }
        compose.onNodeWithTag("camera-diagnostics-capture").assertIsNotEnabled()
        compose.onNodeWithTag("camera-diagnostics-export").assertIsEnabled().performClick()
        compose.onNodeWithTag("camera-diagnostics-clear").assertIsEnabled().performClick()
        compose.runOnIdle { assertEquals(1, exports); assertEquals(1, clears) }
    }
}
