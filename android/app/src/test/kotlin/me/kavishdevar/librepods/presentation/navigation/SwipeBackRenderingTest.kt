package me.kavishdevar.librepods.presentation.navigation

import android.app.Application
import androidx.compose.animation.EnterTransition
import androidx.compose.animation.ExitTransition
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.snapshots.Snapshot
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performTouchInput
import androidx.navigation3.runtime.NavBackStack
import androidx.navigation3.runtime.NavEntry
import androidx.navigation3.ui.NavDisplay
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.channels.Channel
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w400dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class SwipeBackRenderingTest {
    @get:Rule val compose = createComposeRule()

    private data class Profile(val design: DesignSystem, val dark: Boolean)

    private val profile = mutableStateOf(Profile(DesignSystem.Apple, true))
    private val redraw = mutableIntStateOf(0)
    private val draws = mutableMapOf<Screen, Int>()
    private val remembered = mutableMapOf<Screen, Any>()
    private val requests = Channel<CompletableDeferred<Unit>>(Channel.BUFFERED)
    private var pageColor = Color.Unspecified

    @After fun closeRequests() {
        requests.close()
    }

    @Test fun firstAndIntermediatePushAndPopFramesKeepTheThemeBackground() {
        val stack = NavBackStack<Screen>(Screen.DeviceList)
        showNavigation(stack)
        val profiles = DesignSystem.entries.flatMap { design ->
            listOf(Profile(design, false), Profile(design, true))
        }
        for (current in profiles) {
            compose.runOnIdle { profile.value = current }
            compose.waitForIdle()
            assertOpaqueBackground("$current at rest")
            compose.mainClock.autoAdvance = false
            mutate { stack.add(Screen.AppSettings) }
            assertOpaqueBackground("$current first push frame")
            for (step in listOf(16L, 48L, 96L, 128L)) {
                advance(step)
                assertOpaqueBackground("$current pushing")
            }
            val completion = CompletableDeferred<Unit>()
            compose.runOnIdle { assertTrue(requests.trySend(completion).isSuccess) }
            for (step in listOf(16L, 48L, 96L, 128L)) {
                advance(step)
                assertOpaqueBackground("$current popping")
            }
            compose.runOnIdle {
                assertTrue(completion.isCompleted)
                assertEquals(listOf(Screen.DeviceList), stack.toList())
            }
            compose.mainClock.autoAdvance = true
        }
    }

    @Test fun coveredPageSkipsDrawingButKeepsItsStateForACancelledBackGesture() {
        val stack = NavBackStack<Screen>(Screen.DeviceList, Screen.AppSettings)
        showNavigation(stack)
        assertOpaqueBackground("covered page at rest")
        val original = checkNotNull(remembered[Screen.DeviceList])
        compose.runOnIdle {
            assertTrue("The foreground page was actually drawn", (draws[Screen.AppSettings] ?: 0) > 0)
            assertEquals(0, draws[Screen.DeviceList] ?: 0)
            redraw.intValue++
        }
        compose.waitForIdle()
        assertOpaqueBackground("after invalidating the covered page")
        compose.runOnIdle {
            assertEquals("Hidden content must not redraw for an invalidation", 0, draws[Screen.DeviceList] ?: 0)
        }

        compose.mainClock.autoAdvance = false
        val host = compose.onNodeWithTag("render-host")
        host.performTouchInput { down(Offset(8f, height * .75f)); moveBy(Offset(160f, 0f)) }
        advance(32)
        assertTrue("The edge drag must move the current page",
            compose.onNodeWithTag("render-page-${Screen.AppSettings}").fetchSemanticsNode().positionInRoot.x > 0f)
        // Native Robolectric rasterizes on capture; layout/clock idleness alone is not a draw.
        assertOpaqueBackground("during back drag")
        compose.runOnIdle {
            assertTrue("Dragging reveals the retained page", (draws[Screen.DeviceList] ?: 0) > 0)
            assertSame(original, remembered[Screen.DeviceList])
        }
        host.performTouchInput { cancel() }
        advance(240)
        compose.runOnIdle {
            assertEquals(listOf(Screen.DeviceList, Screen.AppSettings), stack.toList())
            assertSame(original, remembered[Screen.DeviceList])
            draws.clear()
            redraw.intValue++
        }
        advance(32)
        assertOpaqueBackground("after cancelling back")
        compose.runOnIdle { assertEquals(0, draws[Screen.DeviceList] ?: 0) }
    }

    private fun showNavigation(stack: NavBackStack<Screen>) {
        compose.setContent {
            val current = profile.value
            LibrePodsTheme(darkTheme = current.dark, designSystem = current.design) {
                val color = MaterialTheme.colorScheme.surfaceContainer
                SideEffect { pageColor = color }
                val pop = { if (stack.size > 1) stack.removeAt(stack.lastIndex); Unit }
                val strategy = remember {
                    SwipeBackSceneStrategy(stack, true, requests, pop)
                }
                // A contrasting host exposes any unpainted area in the actual scene implementation.
                Box(Modifier.fillMaxSize().background(Color.Magenta).testTag("render-host")) {
                    NavDisplay(
                        modifier = Modifier.fillMaxSize(),
                        backStack = stack,
                        sceneStrategies = listOf(strategy),
                        onBack = pop,
                        entryProvider = { screen ->
                            NavEntry(screen) {
                                val token = remember { Any() }
                                SideEffect { remembered[screen] = token }
                                // Transparent pages model the gap before a destination paints its body.
                                Box(Modifier.fillMaxSize().testTag("render-page-$screen").drawWithContent {
                                    draws[screen] = (draws[screen] ?: 0) + 1
                                    drawRect(Color.Red, Offset(size.width / 2f + redraw.intValue, size.height / 2f), Size(4f, 4f))
                                    drawContent()
                                })
                            }
                        },
                        transitionSpec = { EnterTransition.None togetherWith ExitTransition.None },
                        popTransitionSpec = { EnterTransition.None togetherWith ExitTransition.None },
                        predictivePopTransitionSpec = { EnterTransition.None togetherWith ExitTransition.None },
                    )
                }
            }
        }
        compose.waitForIdle()
    }

    private fun assertOpaqueBackground(label: String) {
        val bitmap = compose.onNodeWithTag("render-host").captureToImage().asAndroidBitmap()
        for (x in listOf(1, bitmap.width / 2, bitmap.width - 2)) {
            for (y in listOf(1, bitmap.height / 3, bitmap.height - 2)) {
                assertEquals("$label at ($x, $y)", pageColor.toArgb(), bitmap.getPixel(x, y))
            }
        }
    }

    private fun mutate(change: () -> Unit) {
        compose.runOnIdle { change(); Snapshot.sendApplyNotifications() }
        compose.mainClock.advanceTimeByFrame()
        compose.waitForIdle()
    }

    private fun advance(milliseconds: Long) {
        compose.mainClock.advanceTimeBy(milliseconds)
        compose.waitForIdle()
    }
}
