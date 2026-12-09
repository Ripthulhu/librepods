/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.assertIsNotSelected
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.data.StemSwipeAction
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.StemAppRule
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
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
class StemAppRulesScreenTest {
    @get:Rule val compose = createComposeRule()
    private val app = "example.reader"

    @Test fun chooserSearchesAppNamesAndReturnsExactPackageOnlyAfterSelection() {
        val selected = mutableListOf<String>()
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            StemAppPickerContent(listOf(StemRuleApp("example.browser", "Browser"), StemRuleApp(app, "Reader")),
                emptySet(), {}, onApp = { selected += it })
        } }
        compose.onNodeWithText("Reader").assertIsDisplayed()
        compose.onNodeWithText(app).assertDoesNotExist()
        compose.runOnIdle { assertTrue(selected.isEmpty()) }
        compose.onNodeWithTag("stem-app-search").performTextInput("read")
        compose.onNodeWithText("Browser").assertDoesNotExist()
        compose.onNodeWithTag("stem-app-choice-$app").performClick()
        compose.runOnIdle { assertEquals(listOf(app), selected) }
    }

    @Test fun newAppDetailShowsInheritedActionsWithoutCreatingAnEmptyRule() {
        val presses = mutableListOf<Pair<String, StemPressType>>()
        var swipes = 0
        var removals = 0
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            StemAppRuleContent(AppleSettings(leftTriplePressAction = StemAction.TOGGLE_CONVERSATION_AWARENESS),
                app, "Reader", connected = true, writing = false, supportsSwipeActions = true,
                accessibilityAvailable = true, error = null, navigateBack = {},
                onPress = { side, type -> presses += side to type }, onSwipe = { swipes++ },
                onAccessibility = {}, onRemove = { removals++ })
        } }
        compose.onNodeWithText("Default · Toggle Conversation Awareness").assertIsDisplayed()
        compose.onNodeWithTag("stem-app-left-TRIPLE_PRESS").performClick()
        compose.onNodeWithTag("stem-app-right-DOUBLE_PRESS").performScrollTo().performClick()
        compose.onNodeWithTag("stem-app-swipe").performScrollTo().performClick()
        compose.onNodeWithTag("stem-app-remove").assertDoesNotExist()
        compose.runOnIdle {
            assertEquals(listOf("left" to StemPressType.TRIPLE_PRESS, "right" to StemPressType.DOUBLE_PRESS), presses)
            assertEquals(1, swipes)
            assertEquals(0, removals)
        }
    }

    @Test fun appInheritanceAndAirPodsDefaultAreDistinctAndNeitherIsWrittenOnEntry() {
        var settings by mutableStateOf(AppleSettings(rightTriplePressAction = StemAction.TOGGLE_CONVERSATION_AWARENESS))
        val changes = mutableListOf<StemAction?>()
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            StemPressActionContent(settings, "right", "TRIPLE_PRESS", connected = true, writing = false,
                error = null, navigateBack = {}, onAction = {
                    changes += it
                    settings = settings.copy(stemAppRules = mapOf(app to StemAppRule(rightTriplePressAction = it)))
                }, supportsConversationAwareness = true, packageName = app, appName = "Reader",
                onUseDefault = { changes += null; settings = settings.copy(stemAppRules = emptyMap()) })
        } }
        compose.onNodeWithTag("stem-action-INHERIT").assertIsSelected()
        compose.onNodeWithTag("stem-action-NATIVE").assertIsNotSelected()
        compose.runOnIdle { assertTrue(changes.isEmpty()) }
        compose.onNodeWithTag("stem-action-NATIVE").performClick()
        compose.onNodeWithTag("stem-action-NATIVE").assertIsSelected()
        compose.onNodeWithTag("stem-action-INHERIT").assertIsNotSelected().performClick()
        compose.onNodeWithTag("stem-action-INHERIT").assertIsSelected()
        compose.runOnIdle {
            assertEquals(listOf(StemAction.NATIVE, null), changes)
            assertEquals(StemAction.TOGGLE_CONVERSATION_AWARENESS, settings.rightTriplePressAction)
        }
    }

    @Test fun appSwipeCanOverrideGlobalScrollingWithVolumeAndReturnToInheritance() {
        var settings by mutableStateOf(AppleSettings(stemSwipeAction = StemSwipeAction.SCROLL_SCREEN))
        val changes = mutableListOf<StemSwipeAction?>()
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Material) {
            StemSwipeActionContent(settings, connected = true, writing = false, supportsScrolling = true,
                accessibilityAvailable = true, error = null, navigateBack = {},
                onAction = {
                    changes += it
                    settings = settings.copy(stemAppRules = if (it == null) emptyMap() else mapOf(app to StemAppRule(swipeAction = it)))
                }, onAccessibility = {}, packageName = app, appName = "Reader")
        } }
        compose.onNodeWithTag("stem-swipe-INHERIT").assertIsSelected()
        compose.onNodeWithTag("stem-swipe-SCROLL_SCREEN").assertIsNotSelected()
        compose.runOnIdle { assertTrue(changes.isEmpty()) }
        compose.onNodeWithTag("stem-swipe-VOLUME").performClick()
        compose.onNodeWithTag("stem-swipe-VOLUME").assertIsSelected()
        compose.onNodeWithTag("stem-swipe-INHERIT").performClick().assertIsSelected()
        compose.runOnIdle {
            assertEquals(listOf(StemSwipeAction.VOLUME, null), changes)
            assertEquals(StemSwipeAction.SCROLL_SCREEN, settings.stemSwipeAction)
        }
    }

    @Test fun scrollingRequiresSupportedHardwareAndAccessButVolumeResetRemainsAvailable() {
        var settings by mutableStateOf(AppleSettings())
        var supports by mutableStateOf(false)
        var access by mutableStateOf(false)
        var connected by mutableStateOf(true)
        val changes = mutableListOf<StemSwipeAction?>()
        var setup = 0
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            StemSwipeActionContent(settings,
                connected, writing = false, supportsScrolling = supports, accessibilityAvailable = access,
                error = null, navigateBack = {}, onAction = { changes += it }, onAccessibility = { setup++ })
        } }
        compose.onNodeWithTag("stem-swipe-SCROLL_SCREEN").assertDoesNotExist()
        compose.runOnIdle { settings = settings.copy(stemSwipeAction = StemSwipeAction.SCROLL_SCREEN) }
        compose.onNodeWithTag("stem-swipe-SCROLL_SCREEN").assertIsSelected().assertIsNotEnabled()
        compose.onNodeWithTag("stem-swipe-VOLUME").assertIsEnabled()
        compose.runOnIdle { supports = true }
        compose.onNodeWithTag("stem-swipe-SCROLL_SCREEN").assertIsNotEnabled()
        compose.onNodeWithTag("stem-app-accessibility").performScrollTo().performClick()
        compose.runOnIdle { access = true }
        compose.onNodeWithTag("stem-swipe-SCROLL_SCREEN").performScrollTo().assertIsEnabled().performClick()
        compose.runOnIdle { connected = false }
        compose.onNodeWithTag("stem-swipe-SCROLL_SCREEN").assertIsNotEnabled()
        compose.onNodeWithTag("stem-swipe-VOLUME").assertIsNotEnabled()
        compose.runOnIdle { assertEquals(1, setup); assertEquals(listOf(StemSwipeAction.SCROLL_SCREEN), changes) }
    }

    @Test fun existingRuleRemovalRequiresExplicitConnectedAction() {
        var connected by mutableStateOf(false)
        var removals = 0
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            StemAppRuleContent(AppleSettings(stemAppRules = mapOf(app to StemAppRule(leftSinglePressAction = StemAction.DO_NOTHING))),
                app, "Reader", connected, writing = false, supportsSwipeActions = false,
                accessibilityAvailable = true, error = null, navigateBack = {}, onPress = { _, _ -> },
                onSwipe = {}, onAccessibility = {}, onRemove = { removals++ })
        } }
        compose.onNodeWithTag("stem-app-remove").performScrollTo().assertIsNotEnabled()
        compose.runOnIdle { assertEquals(0, removals); connected = true }
        compose.onNodeWithTag("stem-app-remove").assertIsEnabled().performClick()
        compose.runOnIdle { assertEquals(1, removals) }
    }

    @Test fun unsupportedSavedScrollingRemainsReachableFromHubForReset() {
        var opens = 0
        compose.setContent { LibrePodsTheme(designSystem = DesignSystem.Apple) {
            StemControlsContent(AppleSettings(stemSwipeAction = StemSwipeAction.SCROLL_SCREEN),
                connected = true, supportsCallControls = false, endCallSinglePress = null, navigateBack = {},
                navigateToPressAction = { _, _ -> }, navigateToLongPress = {}, navigateToCameraControl = {},
                navigateToCallControl = {}, navigateToGestureSettings = {},
                navigateToSwipeAction = { opens++ }, supportsSwipeActions = false)
        } }
        compose.onNodeWithTag("stem-swipe-action").performScrollTo().assertIsEnabled().performClick()
        compose.onNodeWithText("Scroll screen · Unavailable").assertIsDisplayed()
        compose.runOnIdle { assertEquals(1, opens) }
    }
}
