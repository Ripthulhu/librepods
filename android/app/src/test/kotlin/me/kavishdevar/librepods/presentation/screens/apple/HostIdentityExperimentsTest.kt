package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import kotlinx.serialization.cbor.Cbor
import kotlinx.serialization.ExperimentalSerializationApi
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.SourceIdentity
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.presentation.viewmodel.AppleUiState
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], application = Application::class, qualifiers = "w448dp-h998dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
@OptIn(ExperimentalSerializationApi::class)
class HostIdentityExperimentsTest {
    @get:Rule val compose = createComposeRule()

    @Test fun sourceChoiceAndHearingSupportRoundTripIndependently() {
        val original = Cbor.decodeFromByteArray(AppleSettings.serializer(), byteArrayOf(0xa0.toByte()))
        assertFalse(original.experimentalHearingCapability)
        assertEquals(SourceIdentity.IPHONE, original.sourceIdentity)
        for (choice in SourceIdentity.entries) {
            val changed = original.copy(experimentalHearingCapability = true, sourceIdentity = choice)
            val bytes = Cbor.encodeToByteArray(AppleSettings.serializer(), changed)
            assertEquals(changed, Cbor.decodeFromByteArray(AppleSettings.serializer(), bytes))
        }
    }

    @Test fun choicesRemainIndependentAndDoNotSendPacketsOnTheCurrentConnection() {
        var settings by mutableStateOf(AppleSettings())
        var packets = 0
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                DebugScreen(AppleUiState(settings = settings), null, { packets++; true }, { settings = it(settings) })
            }
        }
        fun choose(current: String, next: String) {
            compose.onNodeWithText(current).assertExists()
            compose.onNodeWithText("Source device").performClick()
            compose.onNode(hasText(current) and isSelected()).assertExists()
            compose.onNodeWithText(next).performScrollTo().performClick()
            compose.onNodeWithText(next).assertExists()
        }
        fun checkSettings(source: SourceIdentity, hearing: Boolean) = compose.runOnIdle {
            assertEquals(source, settings.sourceIdentity)
            assertEquals(hearing, settings.experimentalHearingCapability)
            assertEquals(0, packets)
        }
        checkSettings(SourceIdentity.IPHONE, false)
        choose("iPhone", "Mac")
        checkSettings(SourceIdentity.MAC, false)
        compose.onNodeWithText("Advertise hearing support").performClick()
        checkSettings(SourceIdentity.MAC, true)
        choose("Mac", "Off")
        checkSettings(SourceIdentity.OFF, true)
        compose.onNodeWithText("Advertise hearing support").performClick()
        checkSettings(SourceIdentity.OFF, false)
        choose("Off", "iPhone")
        checkSettings(SourceIdentity.IPHONE, false)
    }
}
