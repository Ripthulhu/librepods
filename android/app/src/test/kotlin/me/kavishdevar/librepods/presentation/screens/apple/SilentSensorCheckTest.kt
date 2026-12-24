/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import androidx.compose.foundation.layout.Column
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import me.kavishdevar.librepods.core.bluetooth.aacp.MeterReadiness.Status
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import org.junit.Assert.assertEquals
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
class SilentSensorCheckTest {
    @get:Rule val compose = createComposeRule()

    @Test fun neverStartsAutomaticallyAndKeepsARefusalVisibleUntilReconnect() {
        var sends = 0
        val result = mutableStateOf<Status?>(null)
        val busy = mutableStateOf(true)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                Column {
                    SilentSensorCheck("iPhone", false, busy.value, result.value,
                        if (result.value == Status.REJECTED) "status 5" else "") { sends++ }
                }
            }
        }
        val button = compose.onNodeWithText("Check sensor timer")
        compose.onNodeWithText("Saved identity · iPhone").assertExists()
        button.assertIsNotEnabled()
        compose.runOnIdle { assertEquals(0, sends); busy.value = false }
        button.performClick()
        compose.runOnIdle { assertEquals(1, sends); result.value = Status.REJECTED }
        button.assertDoesNotExist()
        compose.onNodeWithText(Status.REJECTED.message).assertExists()
        compose.onNodeWithText("status 5").assertDoesNotExist()
        compose.onNodeWithText("Show sensor details").performClick()
        compose.onNodeWithText("status 5").assertExists()
        compose.runOnIdle { result.value = null }
        button.assertExists()
        compose.runOnIdle { assertEquals(1, sends) }
    }
}
