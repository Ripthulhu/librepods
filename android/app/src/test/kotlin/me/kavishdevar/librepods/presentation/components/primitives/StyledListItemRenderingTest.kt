package me.kavishdevar.librepods.presentation.components.primitives

import android.app.Application
import android.graphics.Bitmap
import android.graphics.Rect
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Recomposer
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.snapshots.Snapshot
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsSelected
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.unit.Density
import java.io.File
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.presentation.icons.richText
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
@Config(sdk = [33], application = Application::class, qualifiers = "w320dp-h900dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class StyledListItemRenderingTest {
    @get:Rule val compose = createComposeRule()

    @Test fun appleValueKeepsShortRowsInlineAndWrapsLongRowsUnderTheLabel() {
        val version = "2.0.0-alpha.1-pixel204-debug"
        compose.setContent {
            CompositionLocalProvider(LocalDensity provides Density(LocalDensity.current.density, fontScale = 1.6f)) {
                LibrePodsTheme(designSystem = DesignSystem.Apple) {
                    StyledList {
                        styledListItem(contentText = "Model", supportingText = "A3064")
                        styledListItem(
                            modifier = Modifier.testTag("version-row"),
                            contentText = "Firmware version",
                            supportingText = version,
                        )
                    }
                }
            }
        }

        fun textBounds(text: String) = compose.onNodeWithText(text).assertIsDisplayed().fetchSemanticsNode().boundsInRoot

        val model = textBounds("Model")
        val modelNumber = textBounds("A3064")
        assertEquals(model.top, modelNumber.top, 0.5f)
        assertTrue(model.right < modelNumber.left)

        val label = textBounds("Firmware version")
        val value = textBounds(version)
        val row = compose.onNodeWithTag("version-row").fetchSemanticsNode().boundsInRoot
        assertEquals(label.left, value.left, 0.5f)
        assertTrue(label.bottom < value.top)
        assertTrue(row.top < label.top && value.bottom < row.bottom)
    }

    @Test fun applePressCancellationAndSelectionAnimateWithoutRecomposingTheRows() {
        val selected = mutableStateOf(false)
        var clicks = 0
        compose.mainClock.autoAdvance = false
        compose.setContent {
            LibrePodsTheme(darkTheme = false, designSystem = DesignSystem.Apple) {
                Column {
                    StyledListItemContent(
                        modifier = Modifier.fillMaxWidth().testTag("press-row"),
                        onClick = { clicks++ },
                        content = { Text("Camera remote") },
                        index = 0,
                        count = 1,
                    )
                    StyledListItemContent(
                        modifier = Modifier.fillMaxWidth().testTag("selection-row"),
                        onClick = { clicks++ },
                        content = { Text("Conversation Awareness") },
                        selected = selected.value,
                        index = 0,
                        count = 1,
                    )
                }
            }
        }
        compose.waitForIdle()
        val recomposers = Recomposer.runningRecomposers.value.toList()
        assertTrue("The test must observe the row's running composition", recomposers.isNotEmpty())
        fun changeCount() = recomposers.sumOf { it.changeCount }
        fun capture(tag: String) = compose.onNodeWithTag(tag).captureToImage().asAndroidBitmap()
        fun backgroundPixel(bitmap: Bitmap) = bitmap.getPixel(bitmap.width / 2, 8)

        val pressRow = compose.onNodeWithTag("press-row")
        val resting = capture("press-row")
        pressRow.performTouchInput { down(center) }
        // Let the pressed target and any deferred press interaction settle before counting frames.
        compose.mainClock.advanceTimeBy(160)
        val earlyPress = capture("press-row")
        val pressChanges = changeCount()
        compose.mainClock.advanceTimeBy(160)
        val laterPress = capture("press-row")
        assertEquals("The active color fade must not apply composition changes", pressChanges, changeCount())
        assertTrue("The press color must visibly animate", backgroundPixel(earlyPress) != backgroundPixel(laterPress))

        compose.mainClock.advanceTimeBy(600)
        pressRow.performTouchInput { cancel() }
        compose.mainClock.advanceTimeBy(80)
        val earlyCancel = capture("press-row")
        val cancelChanges = changeCount()
        compose.mainClock.advanceTimeBy(160)
        val laterCancel = capture("press-row")
        assertEquals("Cancelling a scroll touch must not recompose every fade frame", cancelChanges, changeCount())
        assertTrue("Cancellation must retain the visible return animation", backgroundPixel(earlyCancel) != backgroundPixel(laterCancel))
        compose.mainClock.advanceTimeBy(600)
        assertEquals("Cancellation returns to the original surface", backgroundPixel(resting), backgroundPixel(capture("press-row")))
        assertEquals("A cancelled press cannot activate the setting", 0, clicks)

        val unselected = capture("selection-row")
        compose.runOnIdle {
            selected.value = true
            // With a paused test clock, publish this external write before stepping frames.
            // Otherwise a later UI synchronization can deliver the snapshot notification and
            // put the legitimate target recomposition inside the animation-only interval.
            Snapshot.sendApplyNotifications()
        }
        compose.mainClock.advanceTimeByFrame()
        compose.onNodeWithTag("selection-row").assertIsSelected()
        compose.mainClock.advanceTimeBy(64)
        val earlySelection = capture("selection-row")
        val selectionChanges = changeCount()
        compose.mainClock.advanceTimeBy(128)
        val laterSelection = capture("selection-row")
        assertEquals("Checkmark alpha must animate without rebuilding row or text content", selectionChanges, changeCount())
        var changedIconPixels = 0
        for (y in laterSelection.height / 4 until laterSelection.height * 3 / 4) {
            for (x in laterSelection.width - 48 until laterSelection.width - 12) {
                if (earlySelection.getPixel(x, y) != laterSelection.getPixel(x, y)) changedIconPixels++
            }
        }
        assertTrue("The selected checkmark must visibly fade in", changedIconPixels > 5)
        assertEquals("Selection retains the row height", unselected.height, laterSelection.height)
        compose.onNodeWithTag("selection-row").assertIsSelected()
    }

    @Test fun appleIndicatorsKeepTheFormerInlineGeometryAtLargerFontSizes() {
        data class Profile(val fontScale: Float, val selected: Boolean?)
        val profiles = listOf(1f, 1.6f).flatMap { listOf(Profile(it, null), Profile(it, true)) }
        val profile = mutableStateOf(profiles.first())
        compose.setContent {
            val current = profile.value
            CompositionLocalProvider(LocalDensity provides Density(1f, current.fontScale)) {
                LibrePodsTheme(darkTheme = false, designSystem = DesignSystem.Apple) {
                    Column(Modifier.testTag("indicators")) {
                        StyledListItemContent(
                            modifier = Modifier.fillMaxWidth().testTag("direct-row"),
                            onClick = {},
                            content = { Text("Controls", style = MaterialTheme.typography.bodyMedium) },
                            selected = current.selected,
                            index = 0,
                            count = 1,
                        )
                        StyledListItemContent(
                            modifier = Modifier.fillMaxWidth().testTag("inline-reference-row"),
                            onClick = {},
                            content = { Text("Controls", style = MaterialTheme.typography.bodyMedium) },
                            trailingContent = {
                                // The prior rendering is a reference for its font-scaled placeholder.
                                val name = if (current.selected == true) "Check" else "ChevronRight"
                                val color = if (current.selected == true) MaterialTheme.colorScheme.primary
                                    else MaterialTheme.colorScheme.onSurface.copy(alpha = 0.7f)
                                val reference = richText("\\icon{$name,${String.format("#%08X", color.toArgb())}}")
                                Text(reference.text, inlineContent = reference.inlineContent, style = MaterialTheme.typography.bodySmall)
                            },
                            index = 0,
                            count = 1,
                        )
                    }
                }
            }
        }
        for (current in profiles) {
            compose.runOnIdle { profile.value = current }
            compose.mainClock.advanceTimeBy(600)
            val actual = compose.onNodeWithTag("direct-row").captureToImage().asAndroidBitmap()
            val reference = compose.onNodeWithTag("inline-reference-row").captureToImage().asAndroidBitmap()
            assertEquals("Direct indicators retain the row height at $current", reference.height, actual.height)
            val actualIcon = indicatorBounds(actual)
            val referenceIcon = indicatorBounds(reference)
            assertEquals("The trailing icon keeps its horizontal alignment at $current", referenceIcon.exactCenterX(), actualIcon.exactCenterX(), 1.5f)
            assertEquals("The trailing icon keeps its vertical alignment at $current", referenceIcon.exactCenterY(), actualIcon.exactCenterY(), 1.5f)
            assertEquals("The icon keeps its font-scaled width at $current", referenceIcon.width().toFloat(), actualIcon.width().toFloat(), 1.5f)
            assertEquals("The icon keeps its font-scaled height at $current", referenceIcon.height().toFloat(), actualIcon.height().toFloat(), 1.5f)
            val output = File("build/overlay-previews/shared-controls/list-indicators-${current.fontScale}-${current.selected}.png")
            output.parentFile.mkdirs()
            output.outputStream().use {
                assertTrue(compose.onNodeWithTag("indicators").captureToImage().asAndroidBitmap().compress(Bitmap.CompressFormat.PNG, 100, it))
            }
        }
    }

    private fun indicatorBounds(bitmap: Bitmap): Rect {
        val background = bitmap.getPixel(bitmap.width / 2, bitmap.height / 2)
        val bounds = Rect(bitmap.width, bitmap.height, 0, 0)
        for (y in 12 until bitmap.height - 12) for (x in bitmap.width - 64 until bitmap.width - 12) {
            val color = bitmap.getPixel(x, y)
            val difference = maxOf(
                kotlin.math.abs(android.graphics.Color.red(color) - android.graphics.Color.red(background)),
                kotlin.math.abs(android.graphics.Color.green(color) - android.graphics.Color.green(background)),
                kotlin.math.abs(android.graphics.Color.blue(color) - android.graphics.Color.blue(background)),
            )
            if (difference > 30) {
                bounds.left = minOf(bounds.left, x)
                bounds.top = minOf(bounds.top, y)
                bounds.right = maxOf(bounds.right, x + 1)
                bounds.bottom = maxOf(bounds.bottom, y + 1)
            }
        }
        assertTrue("The indicator must actually render", !bounds.isEmpty)
        return bounds
    }
}
