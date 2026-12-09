/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotSelected
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.unit.Density
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemCameraAction
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.data.StemSwipeAction
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.StemAppRule
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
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
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "en-rUS-w448dp-h998dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class StemControlsRenderingTest {
    @get:Rule val compose = createComposeRule()
    private val rulePackage = "example.reader"
    private val ruleAppName = "Pocket Reader"
    private val settings = AppleSettings(leftTriplePressAction = StemAction.TOGGLE_CONVERSATION_AWARENESS,
        cameraAction = StemCameraAction.SINGLE, cameraPackage = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE,
        stemAppRules = mapOf(rulePackage to StemAppRule(swipeAction = StemSwipeAction.SCROLL_SCREEN)))
    private enum class Page { HUB, PRESS, CAMERA, APP_RULE, SWIPE }

    @Test fun appleHubKeepsEverydayControlsReachableWithoutDiagnosticReadouts() {
        var navigation = 0
        compose.setContent {
            Preview(DesignSystem.Apple) {
                Hub { navigation++ }
            }
        }
        compose.onNodeWithTag("stem-left-SINGLE_PRESS").assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithText("Toggle Conversation Awareness").assertIsDisplayed()
        compose.onNodeWithTag("stem-right-LONG_PRESS").performScrollTo().assertIsDisplayed()
        compose.onNodeWithTag("stem-camera-control").performScrollTo().assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithText("Hang Up").performScrollTo().assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithTag("stem-gesture-settings").performScrollTo().assertIsDisplayed().assertIsEnabled()
        assertNoDiagnostics()
        compose.runOnIdle { assertEquals(0, navigation) }
        capture("apple-controls")
        compose.onNodeWithTag("stem-gesture-settings").performClick()
        compose.runOnIdle { assertEquals(1, navigation) }
    }

    @Config(qualifiers = "en-rUS-w320dp-h998dp-mdpi")
    @Test fun materialNarrowHubPickerAndCameraRemainReachableWithLargeText() {
        val page = mutableStateOf(Page.HUB)
        val writes = mutableListOf<String>()
        compose.setContent {
            Preview(DesignSystem.Material, fontScale = 1.3f) {
                key(page.value) {
                    when (page.value) {
                        Page.HUB -> Hub { page.value = it }
                        Page.PRESS -> StemPressActionContent(settings, "left", StemPressType.TRIPLE_PRESS.name,
                            connected = true, writing = false, error = null, navigateBack = { page.value = Page.HUB },
                            onAction = { writes += it.name }, supportsConversationAwareness = true)
                        Page.CAMERA -> CameraControlContent(settings, connected = true, writing = false,
                            accessibilityAvailable = true, error = null, navigateBack = { page.value = Page.HUB },
                            onCameraAction = { writes += it.name }, onAccessibility = {})
                        Page.APP_RULE -> StemAppRuleContent(settings, rulePackage, ruleAppName,
                            connected = true, writing = false, supportsSwipeActions = true,
                            accessibilityAvailable = true, error = null, navigateBack = { page.value = Page.HUB },
                            onPress = { _, _ -> page.value = Page.PRESS }, onSwipe = { page.value = Page.SWIPE },
                            onAccessibility = {}, onRemove = { writes += "remove-rule" })
                        Page.SWIPE -> StemSwipeActionContent(settings, connected = true, writing = false,
                            supportsScrolling = true, accessibilityAvailable = true, error = null,
                            navigateBack = { page.value = Page.APP_RULE },
                            onAction = { writes += it?.name ?: "inherit" }, onAccessibility = {},
                            packageName = rulePackage, appName = ruleAppName)
                    }
                }
            }
        }
        compose.onNodeWithTag("stem-left-SINGLE_PRESS").assertIsDisplayed()
        compose.onNodeWithTag("stem-gesture-settings").performScrollTo().assertIsDisplayed()
        assertNoDiagnostics()
        // Bring the group into view first: a direct upward scroll can put the target beneath the toolbar.
        compose.onNodeWithTag("stem-left-SINGLE_PRESS").performScrollTo()
        val triplePress = compose.onNodeWithTag("stem-left-TRIPLE_PRESS").assertIsDisplayed().assertIsEnabled()
        val toolbarTextBottom = compose.onNodeWithText("Stem controls").fetchSemanticsNode().boundsInRoot.bottom
        assertTrue("The physical press target clears the toolbar", triplePress.fetchSemanticsNode().boundsInRoot.top > toolbarTextBottom)
        triplePress.performClick()
        compose.runOnIdle { assertEquals(Page.PRESS, page.value) }
        val choice = compose.onNodeWithTag("stem-action-TOGGLE_CONVERSATION_AWARENESS")
            .performScrollTo().assertIsDisplayed().assertIsEnabled().assertIsSelected()
        val bounds = choice.fetchSemanticsNode().boundsInRoot
        assertTrue("The custom action stays within the narrow screen", bounds.left >= 0f && bounds.right <= 320f)
        assertTrue("The action keeps a full touch target at large text", bounds.height >= 48f)
        capture("material-triple-press-large")
        compose.runOnIdle { page.value = Page.HUB }
        compose.onNodeWithTag("stem-camera-control").performScrollTo().performClick()
        compose.onNodeWithText("Pixel Camera").assertIsDisplayed()
        compose.onNodeWithTag("camera-trigger-SINGLE").performScrollTo().assertIsDisplayed().assertIsSelected()
        compose.onNodeWithTag("camera-trigger-HOLD").performScrollTo().assertIsDisplayed().assertIsEnabled()
        assertNoDiagnostics()
        compose.runOnIdle { page.value = Page.HUB }
        compose.onNodeWithTag("stem-app-rules").performScrollTo().performClick()
        compose.onNodeWithText(ruleAppName).assertIsDisplayed()
        compose.onNodeWithTag("stem-app-left-SINGLE_PRESS").assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithText("Default · Toggle Conversation Awareness").performScrollTo().assertIsDisplayed()
        capture("material-app-rule-large")
        compose.onNodeWithTag("stem-app-right-TRIPLE_PRESS").performScrollTo().assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithTag("stem-app-remove").performScrollTo().assertIsDisplayed().assertIsEnabled()
        compose.onNodeWithTag("stem-app-swipe").performScrollTo().performClick()
        compose.onNodeWithTag("stem-swipe-INHERIT").assertIsDisplayed().assertIsNotSelected()
        compose.onNodeWithTag("stem-swipe-VOLUME").assertIsDisplayed().assertIsEnabled()
        val scrollChoice = compose.onNodeWithTag("stem-swipe-SCROLL_SCREEN")
            .performScrollTo().assertIsDisplayed().assertIsEnabled().assertIsSelected()
        val scrollBounds = scrollChoice.fetchSemanticsNode().boundsInRoot
        assertTrue("The swipe choice stays within the narrow screen", scrollBounds.left >= 0f && scrollBounds.right <= 320f)
        assertTrue("The swipe choice keeps a full touch target at large text", scrollBounds.height >= 48f)
        assertNoDiagnostics()
        capture("material-app-swipe-large")
        compose.runOnIdle { assertTrue("Opening each page must not change a saved choice", writes.isEmpty()) }
        scrollChoice.performClick()
        compose.runOnIdle { assertEquals(listOf(StemSwipeAction.SCROLL_SCREEN.name), writes) }
    }

    @Composable
    private fun Hub(navigate: (Page) -> Unit) {
        StemControlsContent(settings, connected = true, supportsCallControls = true, endCallSinglePress = false,
            navigateBack = {}, navigateToPressAction = { _, _ -> navigate(Page.PRESS) },
            navigateToLongPress = {}, navigateToCameraControl = { navigate(Page.CAMERA) },
            navigateToCallControl = {}, navigateToGestureSettings = { navigate(Page.HUB) },
            supportsConversationAwareness = true, navigateToAppRules = { navigate(Page.APP_RULE) },
            navigateToSwipeAction = { navigate(Page.SWIPE) }, supportsSwipeActions = true)
    }

    @Composable
    private fun Preview(theme: DesignSystem, fontScale: Float = 1f, content: @Composable () -> Unit) {
        CompositionLocalProvider(LocalDensity provides Density(1f, fontScale)) {
            LibrePodsTheme(darkTheme = false, designSystem = theme) {
                Box(Modifier.fillMaxSize().testTag("stem-preview")) { content() }
            }
        }
    }

    private fun assertNoDiagnostics() {
        compose.onNodeWithTag("camera-diagnostics-capture").assertDoesNotExist()
        compose.onNodeWithTag("camera-diagnostics-export").assertDoesNotExist()
        compose.onNodeWithText(CameraShutterAdapters.PIXEL_CAMERA_PACKAGE).assertDoesNotExist()
        compose.onNodeWithText("Host control requested").assertDoesNotExist()
    }

    private fun capture(name: String) {
        compose.mainClock.advanceTimeBy(1_200)
        compose.waitForIdle()
        val output = File("build/overlay-previews/stem-$name.png")
        checkNotNull(output.parentFile).mkdirs()
        output.outputStream().use {
            assertTrue(compose.onNodeWithTag("stem-preview").captureToImage().asAndroidBitmap()
                .compress(Bitmap.CompressFormat.PNG, 100, it))
        }
    }
}
