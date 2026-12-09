package me.kavishdevar.librepods.presentation.navigation

import android.app.Application
import android.graphics.Bitmap
import androidx.activity.OnBackPressedDispatcher
import androidx.activity.compose.LocalOnBackPressedDispatcherOwner
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Text
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.snapshots.Snapshot
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asAndroidBitmap
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.captureToImage
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.performScrollToIndex
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.unit.dp
import androidx.navigation3.runtime.NavBackStack
import androidx.navigation3.runtime.NavEntry
import androidx.navigationevent.NavigationEventDispatcher
import androidx.navigationevent.NavigationEventTransitionState
import androidx.navigationevent.compose.LocalNavigationEventDispatcherOwner
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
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
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w400dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
class SwipeBackRenderingTest {
    @get:Rule val compose = createComposeRule()

    private data class Profile(val design: DesignSystem, val dark: Boolean)

    private val profile = mutableStateOf(Profile(DesignSystem.Apple, true))
    private val lists = mutableMapOf<Screen, LazyListState>()
    private lateinit var dispatcher: OnBackPressedDispatcher
    private lateinit var navigationDispatcher: NavigationEventDispatcher

    @Test fun everyPushAndPopFrameContainsDestinationContentAcrossThemes() {
        val stack = NavBackStack<Screen>(Screen.DeviceList)
        showNavigation(stack)
        for (design in DesignSystem.entries) {
            for (dark in listOf(false, true)) {
                val current = Profile(design, dark)
                val preview = if (design == DesignSystem.Apple) "apple-${if (dark) "dark" else "light"}" else null
                compose.runOnIdle { profile.value = current }
                compose.waitForIdle()
                assertContentCoverage("$current at rest", setOf(Screen.DeviceList))
                compose.mainClock.autoAdvance = false
                mutate { stack.add(Screen.AppSettings) }
                assertContentCoverage("$current first push frame", setOf(Screen.DeviceList, Screen.AppSettings),
                    preview?.let { "$it-push-first" })
                repeat(18) {
                    advance(16)
                    assertContentCoverage("$current push frame $it", setOf(Screen.DeviceList, Screen.AppSettings),
                        preview?.takeIf { _ -> it == 4 }?.let { "$it-push-middle" })
                }
                assertContentCoverage("$current settled push", setOf(Screen.AppSettings),
                    preview?.let { "$it-push-settled" })
                compose.runOnIdle { stack.popIfCurrent(Screen.AppSettings) }
                repeat(16) {
                    advance(16)
                    assertContentCoverage("$current pop frame $it", setOf(Screen.DeviceList, Screen.AppSettings),
                        preview?.takeIf { _ -> it == 0 || it == 4 }?.let { prefix ->
                            "$prefix-pop-${if (it == 0) "first" else "middle"}"
                        })
                }
                compose.runOnIdle { assertEquals(listOf(Screen.DeviceList), stack.toList()) }
                assertContentCoverage("$current settled pop", setOf(Screen.DeviceList),
                    preview?.let { "$it-pop-settled" })
                compose.mainClock.autoAdvance = true
            }
        }
    }

    @Test fun coveredPagesLeaveCompositionAndTheirScrollRestoresOnBackOrCancellation() {
        val stack = NavBackStack<Screen>(Screen.DeviceList)
        showNavigation(stack)
        compose.onNodeWithTag(listTag(Screen.DeviceList)).performScrollToIndex(18)
        compose.runOnIdle { assertEquals(18, lists.getValue(Screen.DeviceList).firstVisibleItemIndex) }
        mutate { stack.add(Screen.AppSettings) }
        compose.waitForIdle()
        compose.onNodeWithTag(listTag(Screen.DeviceList)).assertDoesNotExist()
        assertContentCoverage("only current page remains", setOf(Screen.AppSettings))

        compose.mainClock.autoAdvance = false
        val host = compose.onNodeWithTag("render-host")
        host.performTouchInput { down(Offset(8f, height * .75f)); moveBy(Offset(160f, 0f)) }
        compose.runOnIdle {
            assertTrue("The edge drag must start a NavigationEvent gesture",
                navigationDispatcher.transitionState.value is NavigationEventTransitionState.InProgress)
        }
        advance(64)
        assertTrue("Edge progress moves the same Navigation3 transition",
            compose.onNodeWithTag(pageTag(Screen.AppSettings)).fetchSemanticsNode().positionInRoot.x > 0f)
        assertContentCoverage("both pages during edge drag", setOf(Screen.DeviceList, Screen.AppSettings))
        compose.runOnIdle { assertEquals(18, lists.getValue(Screen.DeviceList).firstVisibleItemIndex) }
        host.performTouchInput { cancel() }
        advance(300)
        compose.runOnIdle { assertEquals(listOf(Screen.DeviceList, Screen.AppSettings), stack.toList()) }
        compose.onNodeWithTag(listTag(Screen.DeviceList)).assertDoesNotExist()
        assertContentCoverage("after cancelling", setOf(Screen.AppSettings))

        compose.runOnIdle { dispatcher.onBackPressed() }
        advance(300)
        compose.onNodeWithTag(listTag(Screen.DeviceList)).assertIsDisplayed()
        compose.runOnIdle { assertEquals(18, lists.getValue(Screen.DeviceList).firstVisibleItemIndex) }
        assertContentCoverage("restored scrolled page", setOf(Screen.DeviceList))
    }

    @Test fun interruptedAndRapidBackNeverLeaveAnEmptyHostAndNavigationStillWorks() {
        val stack = NavBackStack<Screen>(Screen.DeviceList)
        showNavigation(stack)
        compose.mainClock.autoAdvance = false
        repeat(4) { cycle ->
            mutate { stack.add(Screen.AppSettings) }
            advance(32)
            compose.runOnIdle { dispatcher.onBackPressed(); dispatcher.onBackPressed() }
            repeat(18) {
                advance(16)
                assertContentCoverage("cycle $cycle interrupted back $it", setOf(Screen.DeviceList, Screen.AppSettings))
            }
            compose.runOnIdle { assertEquals(listOf(Screen.DeviceList), stack.toList()) }
            assertContentCoverage("cycle $cycle recovered root", setOf(Screen.DeviceList))
        }
        mutate { stack.add(Screen.AppSettings) }
        advance(300)
        mutate { stack.add(Screen.BLESettings) }
        advance(32)
        compose.runOnIdle {
            stack.popIfCurrent(Screen.BLESettings)
            stack.popIfCurrent(Screen.BLESettings)
            dispatcher.onBackPressed()
        }
        advance(400)
        assertContentCoverage("mixed back recovered parent", setOf(Screen.AppSettings))
        compose.runOnIdle { dispatcher.onBackPressed() }
        advance(400)
        assertContentCoverage("subsequent back still works", setOf(Screen.DeviceList))
    }

    private fun showNavigation(stack: NavBackStack<Screen>) {
        compose.setContent {
            val current = profile.value
            LibrePodsTheme(darkTheme = current.dark, designSystem = current.design) {
                val backDispatcher = checkNotNull(LocalOnBackPressedDispatcherOwner.current).onBackPressedDispatcher
                val navigationOwner = checkNotNull(LocalNavigationEventDispatcherOwner.current)
                SideEffect { dispatcher = backDispatcher; navigationDispatcher = navigationOwner.navigationEventDispatcher }
                SwipeBackNavDisplay(
                    modifier = Modifier.testTag("render-host"),
                    backStack = stack,
                    swipeEnabled = true,
                    onBack = { if (stack.size > 1) stack.removeAt(stack.lastIndex) },
                    entryProvider = { screen ->
                        NavEntry(screen) {
                            val listState = rememberLazyListState()
                            SideEffect { lists[screen] = listState }
                            Box(Modifier.fillMaxSize().testTag(pageTag(screen))) {
                                StyledScaffold(title = "Page $screen",
                                    navigateBack = if (screen == stack.first()) null else {
                                        { stack.popIfCurrent(screen) }
                                    }) { top, bottom ->
                                    LazyColumn(
                                        state = listState,
                                        modifier = Modifier.fillMaxSize().background(contentColor(screen))
                                            .padding(top = top, bottom = bottom).testTag(listTag(screen)),
                                    ) {
                                        items(50, key = { it }) { index ->
                                            Text("Setting $index", color = Color.White,
                                                modifier = Modifier.fillMaxWidth().height(44.dp).padding(start = 32.dp))
                                        }
                                    }
                                }
                            }
                        }
                    },
                )
            }
        }
        compose.waitForIdle()
    }

    private fun assertContentCoverage(label: String, screens: Set<Screen>, preview: String? = null) {
        val bitmap = compose.onNodeWithTag("render-host").captureToImage().asAndroidBitmap()
        if (preview != null) {
            val file = File("build/overlay-previews/navigation/$preview.png")
            file.parentFile?.mkdirs()
            file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
        }
        val colors = screens.map { contentColor(it).toArgb() }.toSet()
        // Sample actual destination bodies, not the host/scene background. A fully opaque but
        // empty black/grey page fails this test just as a transparent gap does. Small allowances
        // cover text and sub-pixel rounding at the seam between the moving pages.
        for (y in listOf(bitmap.height / 2, bitmap.height * 3 / 4)) {
            val actualContent = (0 until bitmap.width).count { bitmap.getPixel(it, y) in colors }
            if (actualContent <= bitmap.width * .72f) {
                val name = label.lowercase().replace(Regex("[^a-z0-9]+"), "-").take(100)
                val file = File("build/overlay-previews/navigation/failure-$name.png")
                file.parentFile?.mkdirs()
                file.outputStream().use { bitmap.compress(Bitmap.CompressFormat.PNG, 100, it) }
                val dominant = (0 until bitmap.width).groupingBy { bitmap.getPixel(it, y) }
                    .eachCount().entries.sortedByDescending { it.value }.take(8)
                    .joinToString { "#%08x=%d".format(it.key, it.value) }
                val expected = screens.joinToString { "$it=#%08x".format(contentColor(it).toArgb()) }
                println("Navigation frame failure: $label; y=$y; expected=$expected; dominant=$dominant; image=${file.path}")
            }
            assertTrue("$label: only $actualContent/${bitmap.width} body pixels were rendered at y=$y",
                actualContent > bitmap.width * .72f)
        }
    }

    private fun contentColor(screen: Screen) = when (screen) {
        Screen.DeviceList -> Color(0xFF156040)
        Screen.AppSettings -> Color(0xFF244B9B)
        else -> Color(0xFF8A3418)
    }

    private fun pageTag(screen: Screen) = "render-page-$screen"
    private fun listTag(screen: Screen) = "render-list-$screen"

    private fun mutate(change: () -> Unit) {
        compose.runOnIdle { change(); Snapshot.sendApplyNotifications() }
        compose.mainClock.advanceTimeByFrame()
        compose.waitForIdle()
    }

    private fun advance(milliseconds: Long) {
        // Flush UI-thread snapshot writes before starting the clock. Navigation3 also needs
        // Android's layout/draw work between frames when a new page enters AnimatedContent.
        compose.runOnIdle { Snapshot.sendApplyNotifications() }
        val end = compose.mainClock.currentTime + milliseconds
        while (compose.mainClock.currentTime < end) {
            compose.mainClock.advanceTimeByFrame()
            compose.waitForIdle()
        }
    }
}
