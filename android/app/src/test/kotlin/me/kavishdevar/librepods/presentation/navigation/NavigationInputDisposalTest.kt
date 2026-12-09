package me.kavishdevar.librepods.presentation.navigation

import android.app.Application
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.Text
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithTag
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipe
import androidx.navigation3.runtime.NavBackStack
import androidx.navigation3.runtime.NavEntry
import androidx.navigationevent.NavigationEventDispatcher
import androidx.navigationevent.NavigationEventDispatcherOwner
import androidx.navigationevent.NavigationEventTransitionState
import androidx.navigationevent.compose.LocalNavigationEventDispatcherOwner
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class, qualifiers = "w400dp-h800dp-mdpi")
@LooperMode(LooperMode.Mode.PAUSED)
class NavigationInputDisposalTest {
    @get:Rule val compose = createComposeRule()

    @Test fun anOwnerDisposedDuringAnEdgeGestureDoesNotReceiveLatePointerOrCompositionCleanupCalls() {
        // A separate owner reproduces teardown ordering without disposing the test Activity's owner.
        fun newOwner() = object : NavigationEventDispatcherOwner {
            override val navigationEventDispatcher = NavigationEventDispatcher()
        }
        val owner = mutableStateOf<NavigationEventDispatcherOwner>(newOwner())
        val visible = mutableStateOf(true)
        val stack = NavBackStack<Screen>(Screen.DeviceList, Screen.AppSettings)
        compose.setContent {
            LibrePodsTheme {
                Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
                    if (visible.value) {
                        CompositionLocalProvider(LocalNavigationEventDispatcherOwner provides owner.value) {
                            SwipeBackNavDisplay(
                                backStack = stack,
                                swipeEnabled = true,
                                onBack = { stack.popIfCurrent(Screen.AppSettings) },
                                modifier = Modifier.testTag("disposable-navigation"),
                                entryProvider = { screen ->
                                    NavEntry(screen) {
                                        Box(Modifier.fillMaxSize()) { Text("Destination $screen") }
                                    }
                                },
                            )
                        }
                    } else Text("Host removed")
                }
            }
        }
        compose.mainClock.autoAdvance = false
        val host = compose.onNodeWithTag("disposable-navigation")
        host.performTouchInput { down(Offset(8f, height * .75f)); moveBy(Offset(160f, 0f)) }
        compose.mainClock.advanceTimeBy(32)
        compose.runOnIdle {
            assertTrue("The disposed input must actually own an active gesture",
                owner.value.navigationEventDispatcher.transitionState.value is NavigationEventTransitionState.InProgress)
            owner.value.navigationEventDispatcher.dispose()
        }
        // The pointer coroutine can outlive its dispatcher, as can DisposableEffect cleanup.
        host.performTouchInput { moveBy(Offset(24f, 0f)); cancel() }
        // Only the active gesture needed a frozen clock. Teardown must apply its pending
        // recomposition/layout before checking the replacement UI and creating a fresh owner.
        compose.mainClock.autoAdvance = true
        compose.runOnIdle { visible.value = false }
        compose.waitForIdle()
        compose.onNodeWithText("Host removed").assertIsDisplayed()
        compose.runOnIdle {
            assertEquals(listOf(Screen.DeviceList, Screen.AppSettings), stack.toList())
            owner.value = newOwner()
            visible.value = true
        }
        compose.mainClock.autoAdvance = true
        compose.waitForIdle()
        compose.onNodeWithTag("disposable-navigation").performTouchInput {
            swipe(Offset(8f, height * .75f), Offset(300f, height * .75f), 300)
        }
        compose.waitForIdle()
        compose.runOnIdle { assertEquals(listOf(Screen.DeviceList), stack.toList()) }
        compose.onNodeWithText("Destination ${Screen.DeviceList}").assertIsDisplayed()
        compose.runOnIdle { visible.value = false }
        compose.waitForIdle()
        compose.runOnIdle { owner.value.navigationEventDispatcher.dispose() }
    }
}
