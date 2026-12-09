/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.settings

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.unit.Density
import kotlinx.coroutines.flow.MutableStateFlow
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.presentation.overlays.QuickSetting
import me.kavishdevar.librepods.presentation.viewmodel.AppSettingsViewModel
import me.kavishdevar.librepods.presentation.viewmodel.AppUiState
import me.kavishdevar.librepods.utils.QuickSettingsPreferences
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.mockito.Mockito.*
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], application = Application::class, qualifiers = "w448dp-h998dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class QuickSettingsConfigurationTest {
    @get:Rule val compose = createComposeRule()

    @Test fun appSettingsPersistVisibilityAcrossSheetReopeningWithoutChangingDeviceSettings() {
        val context = RuntimeEnvironment.getApplication()
        val viewModel = mock(AppSettingsViewModel::class.java)
        `when`(viewModel.uiState).thenReturn(MutableStateFlow(AppUiState()))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple, darkTheme = false) {
                AppSettingsScreen(viewModel, navigateBack = null, navigateToOpenSourceLicenses = {},
                    navigateToReleaseNotesScreen = {}, navigateToBleSettingsScreen = {}, navigateToAppAppearanceScreen = {},
                    navigateToAppAccessibilityScreen = {}, navigateToIslandSettingsScreen = {})
            }
        }
        compose.onNodeWithText("Quick Settings").performScrollTo().performClick()
        expandSheetIfNeeded()
        val doneBounds = compose.onNodeWithText("Done").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
        val ear = compose.onNodeWithTag("quick-setting-choice-EAR_DETECTION")
        ear.performScrollTo().assertIsOn().performClick().assertIsOff()
        compose.onNodeWithTag("quick-setting-choice-GAME_MODE").performScrollTo().performClick().assertIsOff()
        compose.onNodeWithTag("quick-setting-choice-SPATIAL_AUDIO").performScrollTo().assertIsOn().performClick().assertIsOff()
        compose.onNodeWithTag("quick-setting-choice-HEAD_TRACKING").performScrollTo().assertIsOn().performClick().assertIsOff()
        assertEquals(setOf("EAR_DETECTION", "GAME_MODE", "SPATIAL_AUDIO", "HEAD_TRACKING"), QuickSettingsPreferences.hidden(context))
        assertEquals("Done stays visible while the choices scroll", doneBounds,
            compose.onNodeWithText("Done").assertIsDisplayed().fetchSemanticsNode().boundsInRoot)
        compose.onNodeWithText("Done").performClick()
        compose.onNodeWithTag("quick-setting-choice-EAR_DETECTION").assertDoesNotExist()
        compose.onNodeWithText("Quick Settings").performScrollTo().performClick()
        expandSheetIfNeeded()
        ear.performScrollTo().assertIsOff()
        compose.onNodeWithTag("quick-setting-choice-SPATIAL_AUDIO").performScrollTo().assertIsOff()
        compose.onNodeWithTag("quick-setting-choice-HEAD_TRACKING").performScrollTo().assertIsOff()
        compose.runOnIdle { QuickSettingsPreferences.setHidden(context, "EAR_DETECTION", false) }
        ear.performScrollTo().assertIsOn()
        assertTrue("Visibility configuration must not call a device or identity writer",
            mockingDetails(viewModel).invocations.all { it.method.name == "getUiState" })
    }

    @Test @Config(sdk = [35]) @GraphicsMode(GraphicsMode.Mode.NATIVE)
    fun opaqueEditorHasLightAndDarkFixturesInBothDesignSystems() {
        val dark = mutableStateOf(false)
        val design = mutableStateOf(DesignSystem.Apple)
        val underlay = mutableStateOf(Color.Red)
        var changes = 0
        compose.setContent {
            LibrePodsTheme(designSystem = design.value, darkTheme = dark.value) {
                Box(Modifier.fillMaxSize().background(underlay.value)) {
                    QuickSettingsConfigurationSheet(visible = true,
                        hiddenSettings = setOf(QuickSetting.EAR_DETECTION, QuickSetting.GAME_MODE),
                        onVisibilityChanged = { _, _ -> changes++ }, onDismiss = {})
                }
            }
        }
        for (system in DesignSystem.entries) {
            for ((name, isDark) in listOf("light" to false, "dark" to true)) {
                compose.runOnIdle { design.value = system; dark.value = isDark; underlay.value = Color.Red }
                expandSheetIfNeeded()
                val frame = compose.onNodeWithTag("quick-settings-configuration").fetchSemanticsNode().boundsInRoot
                for (setting in QuickSetting.entries) {
                    val control = compose.onNodeWithTag("quick-setting-choice-${setting.name}")
                        .performScrollTo().assertIsDisplayed().fetchSemanticsNode().boundsInRoot
                    assertTrue("$setting must fit and keep a full touch target", control.height >= 48f &&
                        control.left >= frame.left && control.right <= frame.right && control.bottom <= frame.bottom)
                }
                val sheet = compose.onNodeWithTag("quick-settings-configuration")
                val bitmap = sheet.captureToImage().asAndroidBitmap()
                val output = File("build/overlay-previews/quick-settings-${system.name.lowercase()}-$name.png")
                output.parentFile?.mkdirs()
                output.outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
                compose.runOnIdle { underlay.value = Color.Green }
                compose.mainClock.advanceTimeBy(1500)
                compose.waitForIdle()
                assertTrue("Underlying page colors must not bleed through the $system $name editor",
                    bitmap.sameAs(sheet.captureToImage().asAndroidBitmap()))
            }
        }
        assertEquals("Rendering visibility choices must not change a preference", 0, changes)
    }

    @Test @Config(qualifiers = "w640dp-h360dp-mdpi")
    fun shortLandscapeWithLargeTextKeepsEveryChoiceAndDoneReachable() {
        val hidden = mutableStateOf(emptySet<QuickSetting>())
        var dismissed = false
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material, darkTheme = true) {
                CompositionLocalProvider(LocalDensity provides Density(LocalDensity.current.density, fontScale = 1.5f)) {
                    QuickSettingsConfigurationSheet(visible = true, hiddenSettings = hidden.value,
                        onVisibilityChanged = { setting, visible ->
                            hidden.value = if (visible) hidden.value - setting else hidden.value + setting
                        }, onDismiss = { dismissed = true })
                }
            }
        }
        expandSheetIfNeeded()
        val doneBounds = compose.onNodeWithText("Done").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
        for (setting in QuickSetting.entries) {
            compose.onNodeWithTag("quick-setting-choice-${setting.name}")
                .performScrollTo().assertIsDisplayed().assertIsOn().performClick().assertIsOff()
            assertEquals(doneBounds, compose.onNodeWithText("Done").assertIsDisplayed().fetchSemanticsNode().boundsInRoot)
        }
        assertEquals(QuickSetting.entries.toSet(), hidden.value)
        compose.onNodeWithText("Done").performClick()
        assertTrue(dismissed)
    }

    private fun expandSheetIfNeeded() {
        compose.mainClock.advanceTimeBy(1500)
        compose.waitForIdle()
        val expandable = compose.onAllNodes(SemanticsMatcher.keyIsDefined(SemanticsActions.Expand))
        if (expandable.fetchSemanticsNodes().isNotEmpty()) {
            expandable[0].performSemanticsAction(SemanticsActions.Expand) { it() }
            compose.mainClock.advanceTimeBy(1500)
            compose.waitForIdle()
        }
    }
}
