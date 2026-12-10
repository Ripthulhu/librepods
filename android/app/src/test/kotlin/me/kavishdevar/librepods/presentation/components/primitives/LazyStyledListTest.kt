/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.components.primitives

import android.app.Application
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.Text
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollToNode
import androidx.compose.ui.unit.dp
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class LazyStyledListTest {
    @get:Rule val compose = createComposeRule()

    @Test fun aLongGroupComposesOnlyRowsNearTheViewportAndCanReachItsLastControl() {
        val active = mutableSetOf<Int>()
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                val section = styledListSection(key = "long-group", title = "Controls") {
                    repeat(40) { control ->
                        item(key = "control-$control", contentType = "test-control") { _, _ ->
                            DisposableEffect(control) {
                                active += control
                                onDispose { active -= control }
                            }
                            Text("Control $control", Modifier.height(80.dp))
                        }
                    }
                }
                LazyColumn(Modifier.requiredSize(320.dp, 240.dp).testTag("controls")) {
                    styledListSection(section)
                }
            }
        }
        compose.runOnIdle {
            assertTrue("Only visible/prefetched rows should be composed: $active", active.size in 1..8)
            assertFalse("The last control must not compose with the first", 39 in active)
        }
        compose.onNodeWithTag("controls").performScrollToNode(hasText("Control 39"))
        compose.onNodeWithText("Control 39").assertIsDisplayed()
        compose.runOnIdle {
            assertTrue(39 in active)
            assertTrue("Scrolling must not retain the entire group: $active", active.size <= 8)
        }
    }

    @Test fun conditionalControlsDoNotMoveRememberedStateToAnotherRow() {
        val extra = mutableStateOf(false)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                val section = styledListSection(key = "conditional", title = "Controls") {
                    val controls = if (extra.value) listOf("adaptive-buffer", "target", "volume")
                        else listOf("target", "volume")
                    controls.forEach { control ->
                        item(key = control, contentType = "test-control") { _, _ ->
                            var edits by remember { mutableIntStateOf(0) }
                            Text("$control:$edits", Modifier.height(64.dp).clickable { edits++ })
                        }
                    }
                }
                LazyColumn(Modifier.requiredSize(320.dp, 320.dp)) { styledListSection(section) }
            }
        }
        compose.onNodeWithText("target:0").performClick()
        compose.onNodeWithText("target:1").assertIsDisplayed()
        compose.runOnIdle { extra.value = true }
        compose.onNodeWithText("target:1").assertIsDisplayed()
        compose.onNodeWithText("adaptive-buffer:0").assertIsDisplayed()
        compose.onNodeWithText("volume:0").assertIsDisplayed()
        compose.runOnIdle { extra.value = false }
        compose.onNodeWithText("target:1").assertIsDisplayed()
        compose.onNodeWithText("volume:0").assertIsDisplayed()
    }
}
