package me.kavishdevar.librepods.presentation.components.primitives

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.requiredSize
import androidx.compose.material3.Icon
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.unit.Density
import androidx.compose.ui.unit.dp
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.presentation.icons.LocalIcons
import org.junit.Assert.assertTrue
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w448dp-h998dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class ScaffoldGlassRenderingTest {
    @get:Rule val compose = createComposeRule()

    private data class Profile(val dark: Boolean, val width: Int, val fontScale: Float)

    @Test fun longTitlesKeepClearOfGlassActionsAcrossThemesAndTextSizes() {
        val profiles = listOf(Profile(false, 400, 1f), Profile(true, 400, 1f),
            Profile(false, 320, 1.3f), Profile(true, 320, 1.3f))
        val profile = mutableStateOf(profiles.first())
        val alternateBody = mutableStateOf(false)
        val title = "AirPods accessibility and listening settings"
        compose.setContent {
            val current = profile.value
            CompositionLocalProvider(LocalDensity provides Density(1f, current.fontScale)) {
                LibrePodsTheme(darkTheme = current.dark, designSystem = DesignSystem.Apple) {
                    Box(Modifier.requiredSize(current.width.dp, 400.dp).testTag("glass-scaffold")) {
                        StyledScaffold(title = title, navigateBack = {}, actionButtons = listOf(
                            { backdrop ->
                                StyledIconButton(Modifier.testTag("glass-action-one"), onClick = {}, backdrop = backdrop) {
                                    Icon(LocalIcons.current.Settings, contentDescription = "Glass settings")
                                }
                            },
                            { backdrop ->
                                StyledIconButton(Modifier.testTag("glass-action-two"), onClick = {}, backdrop = backdrop) {
                                    Icon(LocalIcons.current.Settings, contentDescription = "Other settings")
                                }
                            }
                        )) { _, _ ->
                            // Contrasting scrolling content must never bleed through the fixed header.
                            Column(Modifier.fillMaxSize().background(Color(0xFF727C89))) {
                                repeat(8) { row ->
                                    Box(Modifier.fillMaxWidth().height(50.dp).background(
                                        if ((row % 2 == 0) != alternateBody.value) Color(0xFF526CA8) else Color(0xFFB68C72)))
                                }
                            }
                        }
                    }
                }
            }
        }
        for (current in profiles) {
            compose.runOnIdle { profile.value = current }
            compose.mainClock.advanceTimeBy(1500)
            compose.waitForIdle()
            val titleBounds = compose.onNodeWithText(title).assertIsDisplayed().fetchSemanticsNode().boundsInRoot
            val back = compose.onNodeWithContentDescription("Back").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
            val first = compose.onNodeWithTag("glass-action-one").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
            val second = compose.onNodeWithTag("glass-action-two").assertIsDisplayed().fetchSemanticsNode().boundsInRoot
            assertTrue("Title clears the back control", titleBounds.left >= back.right)
            assertTrue("Title clears both actions", titleBounds.right <= first.left)
            assertEquals("Title and controls share the header center", first.center.y, titleBounds.center.y, 0.5f)
            assertTrue("Separate touch targets", second.left - first.right >= 7.5f)
            assertTrue("Actions keep 48dp touch targets", first.width >= 48f && first.height >= 48f)
            val host = compose.onNodeWithTag("glass-scaffold")
            val hostBounds = host.fetchSemanticsNode().boundsInRoot
            val beforeBodyChange = host.captureToImage().asAndroidBitmap()
            compose.runOnIdle { alternateBody.value = !alternateBody.value }
            compose.waitForIdle()
            val afterBodyChange = host.captureToImage().asAndroidBitmap()
            val headerBottom = ((first.bottom - hostBounds.top + 4f) * beforeBodyChange.height / hostBounds.height)
                .toInt().coerceIn(0, beforeBodyChange.height)
            val radius = 52f * beforeBodyChange.width / current.width
            var checkedHeaderPixels = 0
            var changedHeaderPixels = 0
            var changedEdgePixels = 0
            for (y in 0 until headerBottom) for (x in 0 until beforeBodyChange.width) {
                // The scaffold clips its complete contents to a 52dp round rect. Its antialiased
                // edge is only partly covered, so compare fully covered pixels, not that blend.
                val dx = maxOf(radius - (x + 0.5f), x + 0.5f - (beforeBodyChange.width - radius), 0f)
                val dy = (radius - (y + 0.5f)).coerceAtLeast(0f)
                val solid = dx * dx + dy * dy <= (radius - 2f) * (radius - 2f)
                val changed = beforeBodyChange.getPixel(x, y) != afterBodyChange.getPixel(x, y)
                if (solid) {
                    checkedHeaderPixels++
                    if (changed) changedHeaderPixels++
                } else if (changed) changedEdgePixels++
            }
            val file = File("build/overlay-previews/header/scaffold-${current.dark}-${current.width}.png")
            file.parentFile.mkdirs()
            file.outputStream().use { stream ->
                assertTrue(afterBodyChange.compress(Bitmap.CompressFormat.PNG, 100, stream))
            }
            File(file.parentFile, "scaffold-${current.dark}-${current.width}-before.png").outputStream().use { stream ->
                assertTrue(beforeBodyChange.compress(Bitmap.CompressFormat.PNG, 100, stream))
            }
            File(file.parentFile, "scaffold-${current.dark}-${current.width}-metrics.txt").writeText(
                "checkedHeaderPixels=$checkedHeaderPixels\nchangedHeaderPixels=$changedHeaderPixels\n" +
                    "changedEdgePixels=$changedEdgePixels\nheaderBottom=$headerBottom\ncornerRadius=$radius\n")
            assertTrue("The opacity check must cover the header interior", checkedHeaderPixels >
                beforeBodyChange.width * headerBottom / 2)
            assertEquals("The fixed header interior must not sample the changing scrolling body", 0, changedHeaderPixels)
            val bodyX = beforeBodyChange.width / 2
            val bodyY = beforeBodyChange.height * 3 / 4
            assertTrue("The content beneath the header must actually change", beforeBodyChange.getPixel(bodyX, bodyY) !=
                afterBodyChange.getPixel(bodyX, bodyY))
        }
    }
}
