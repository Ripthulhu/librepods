/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import android.graphics.Bitmap
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Surface
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.v2.createComposeRule
import kotlinx.coroutines.runBlocking
import me.kavishdevar.librepods.core.bluetooth.aacp.EarTipFit
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import me.kavishdevar.librepods.utils.*
import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import java.io.File
import kotlin.math.pow
import kotlin.math.sin

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w360dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class SealHistoryPanelTest {
    @get:Rule val compose = createComposeRule()
    @get:Rule val folder = TemporaryFolder()
    private fun store() = SealHistoryStore(folder.root, "a".repeat(64))

    private fun measurement(score: Float, bias: Float) = EarTipFit.Ear(0f, .8f, score,
        List(20) { bin ->
            val relative = if (bin in 2..4) score else sin(bin.toFloat() * .65f) * bias
            10f.pow(relative / 10f)
        })
    private fun sample(day: Int, size: TipSize, score: Float) = SealEntry.from(
        EarTipFit.Result(measurement(score, day.toFloat()), measurement(2f + day / 10f, day / 4f)),
        TipSizes(size, TipSize.S), 1_798_500_000_000L + day * 86_400_000L,
    )!!

    @Test fun repeatedLooseAdviceAppliesOnlyToTheLatestPairOfTips() {
        val entries = listOf(sample(1, TipSize.S, 1f), sample(2, TipSize.M, -2f), sample(3, TipSize.M, -1f))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                SealHistoryPanel(entries, null, false, Modifier.fillMaxSize()) {}
            }
        }
        val message = compose.onNodeWithText("Only the left seal was loose", substring = true)
        compose.onNodeWithText("S").performClick()
        message.assertDoesNotExist()
        compose.onNodeWithText("Both").performClick()
        message.assertIsDisplayed()
    }

    @Test fun reloadsEachSizeAndClearRequiresConfirmation() {
        val log = SealLog(store())
        val left = measurement(-.001f, 1f)
        val right = measurement(2f, 1f)
        runBlocking {
            log.load()
            log.save(EarTipFit.Result(left, right), TipSizes(TipSize.S, TipSize.L))
        }
        val fresh = SealLog(store())
        runBlocking { fresh.load() }
        assertEquals(TipSizes(TipSize.S, TipSize.L), fresh.tips)
        var clears = 0
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                SealHistoryPanel(fresh.entries, fresh.error, fresh.busy, Modifier.fillMaxSize()) { clears++ }
            }
        }
        val list = compose.onNode(hasScrollToIndexAction())
        list.performScrollToNode(hasText("S · <0"))
        list.performScrollToNode(hasText("Clear fit history"))
        compose.onNodeWithText("Clear fit history").performClick()
        compose.onNodeWithText("Cancel").performClick()
        assertEquals(0, clears)
        compose.onNodeWithText("Clear fit history").performClick()
        compose.onNodeWithText("Delete results").performClick()
        assertEquals(1, clears)
        runBlocking { fresh.clear() }
        assertTrue(store().read().isEmpty())
        assertEquals(TipSizes(), fresh.tips)
    }

    @Test fun brokenFileDoesNotGetReplacedAndCanBeCleared() = runBlocking {
        val store = store()
        store.append(sample(1, TipSize.S, 1f))
        val file = folder.root.listFiles()!!.single()
        file.writeText("bad")
        val log = SealLog(store)
        log.load()
        assertNotNull(log.error)
        assertFalse(log.busy)
        val ear = measurement(1f, 1f)
        log.save(EarTipFit.Result(ear, ear), TipSizes())
        assertNotNull(log.error)
        assertEquals("bad", file.readText())
        log.clear()
        assertNull(log.error)
        assertTrue(store.read().isEmpty())
    }

    @Test fun tipChoicesAreIndependentAndHiddenWhilePlaying() {
        val log = SealLog(store())
        runBlocking { log.load() }
        val view = mutableStateOf<SealView>(SealView.Ready)
        var opened = 0
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Material) {
                AcousticSealPanel(view.value, null, {}, {}, Modifier.fillMaxSize(),
                    tipControls = { SealTipControls(log) { opened++ } })
            }
        }
        compose.onNodeWithText("Left · Unset").performScrollTo().performClick()
        compose.onNodeWithText("XXS").performClick()
        compose.onNodeWithText("Right · Unset").performClick()
        compose.onNodeWithText("M").performClick()
        assertEquals(TipSizes(TipSize.XXS, TipSize.M), log.tips)
        compose.onNodeWithText("Fit history").performClick()
        assertEquals(1, opened)
        view.value = SealView.Playing
        compose.onNodeWithText("Stop test").assertIsDisplayed()
        compose.onNodeWithText("Fit history").assertDoesNotExist()
        compose.onNodeWithText("Right · M").assertDoesNotExist()
    }

    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Test fun independentlyComparesSizesAndEarsOnNarrowScreens() {
        val data = listOf(sample(1, TipSize.S, -.82f), sample(2, TipSize.M, 2.64f),
            sample(5, TipSize.M, 1.66f), sample(10, TipSize.M, .38f))
        val log = SealLog(store())
        runBlocking { log.load() }
        log.tips = TipSizes(TipSize.M, TipSize.S)
        val history = mutableStateOf(false)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple, darkTheme = true) {
                Surface(Modifier.fillMaxSize()) {
                    if (history.value) SealHistoryPanel(data, null, false, Modifier.fillMaxSize()) {}
                    else AcousticSealPanel(SealView.Ready, null, {}, {}, Modifier.fillMaxSize(),
                        tipControls = { SealTipControls(log) { history.value = true } })
                }
            }
        }
        compose.onNodeWithText("Play test sound").assertIsDisplayed()
        capture("sizes")
        compose.onNodeWithText("Fit history").performClick()
        compose.onNodeWithText("3 of 3").assertIsDisplayed()
        compose.onNodeWithText("The score fell", substring = true).assertIsDisplayed()
        capture("history")
        val list = compose.onNode(hasScrollToIndexAction())
        list.performScrollToNode(hasText("The response can reflect", substring = true))
        capture("response")
        list.performScrollToIndex(0)
        compose.onNodeWithText("S").performClick()
        compose.onNodeWithText("Fit over time · S").assertIsDisplayed()
        compose.onNode(hasText("Right") and hasClickAction()).performClick()
        compose.onNodeWithText("4 of 4").assertIsDisplayed()
        compose.onNodeWithText("The score fell", substring = true).assertDoesNotExist()
        compose.onNodeWithText("Both").performClick()
        compose.onNodeWithText("Left and right over time").assertIsDisplayed()
        compose.onNodeWithText("Right scored 2.62 higher").assertIsDisplayed()
        compose.onNode(hasContentDescription("relative to the right", substring = true))
            .performTouchInput { click(center) }
        compose.onNodeWithText("near 625.0 Hz", substring = true).assertIsDisplayed()
        compose.onNodeWithContentDescription("Higher frequency").performScrollTo().performClick()
        compose.onNodeWithText("near 687.5 Hz", substring = true).assertIsDisplayed()
        compose.onNodeWithContentDescription("Lower frequency").performClick()
        compose.onNodeWithText("near 625.0 Hz", substring = true).assertIsDisplayed()
        capture("balance")
    }

    @GraphicsMode(GraphicsMode.Mode.NATIVE)
    @Test fun meshNoticeBelongsToTheCurrentSuccessfulResultAndIsRetainedInHistory() {
        val log = SealLog(store())
        val powers = List(20) { 1f }
        fun result(n: Int, covered: Boolean = false): EarTipFit.Result {
            val clear = powers.toMutableList().apply { set(1, n.toFloat()) }
            val right = EarTipFit.Ear(0f, .8f, 0f, clear)
            val left = right.copy(filterPower = clear.mapIndexed { i, p -> if (covered && i >= 12) 10f else p })
            return EarTipFit.Result(left, right)
        }
        val tips = TipSizes(TipSize.M, TipSize.M)
        val event = runBlocking {
            log.load()
            log.tips = tips
            assertNull(log.save(result(1), tips))
            assertNull(log.save(result(2), tips))
            log.save(result(3, true), tips)
        }
        assertEquals(MeshEvent.CHECK_LEFT, event)
        val view = mutableStateOf<SealView>(
            SealView.Measured(EarTipFit.Standalone(true, true), SealScores(0f, 0f), meshEvent = event))
        val history = mutableStateOf(false)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple, darkTheme = true) {
                Surface(Modifier.fillMaxSize()) {
                    if (history.value) SealHistoryPanel(log.entries, null, false, Modifier.fillMaxSize()) {}
                    else AcousticSealPanel(view.value, null, {}, {}, Modifier.fillMaxSize(),
                        tipControls = { SealTipControls(log) { history.value = true } })
                }
            }
        }
        val checkLeft = compose.onNodeWithText("Check the left speaker mesh")
        checkLeft.assertIsDisplayed()
        compose.onNodeWithText("Both ear tips have a good seal.").assertIsDisplayed()
        compose.onNodeWithText("Test again").performScrollTo().assertIsDisplayed()
        capture("mesh")
        view.value = SealView.Playing
        checkLeft.assertDoesNotExist()
        compose.onNodeWithText("Stop test").assertIsDisplayed()
        val returned = runBlocking { log.save(result(4), tips) }
        assertEquals(MeshEvent.RETURNED_LEFT, returned)
        history.value = true
        compose.onNodeWithText("Both").performClick()
        val list = compose.onNode(hasScrollToIndexAction())
        list.performScrollToNode(hasText("Unusual left filter response"))
        compose.onNodeWithText("Unusual left filter response").assertIsDisplayed()
        compose.onAllNodesWithText("Left filter back near baseline").onLast().assertIsDisplayed()
        checkLeft.assertDoesNotExist()
        capture("mesh-log")
    }

    private fun capture(part: String) {
        val bitmap = compose.onRoot().captureToImage().asAndroidBitmap()
        val path = File("build/overlay-previews/ear-tip-$part.png")
        path.parentFile?.mkdirs()
        path.outputStream().use { assertTrue(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
    }
}
