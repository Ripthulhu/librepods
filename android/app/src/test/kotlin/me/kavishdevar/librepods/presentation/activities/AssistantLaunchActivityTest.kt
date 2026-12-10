package me.kavishdevar.librepods.presentation.activities

import android.app.Application
import android.content.ComponentName
import android.content.Intent
import android.os.Bundle
import android.os.Looper
import android.provider.Settings
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService
import me.kavishdevar.librepods.utils.AssistantLauncher
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.android.controller.ActivityController
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowSettings
import org.robolectric.shadows.ShadowToast
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [37], application = Application::class)
@LooperMode(LooperMode.Mode.PAUSED)
class AssistantLaunchActivityTest {
    private val app get() = RuntimeEnvironment.getApplication()
    private val service = "example.assistant/.VoiceService"
    private val controllers = mutableListOf<ActivityController<RecordingAssistantActivity>>()

    @Before fun setup() {
        Settings.Secure.putString(app.contentResolver, "assistant", service)
        Settings.Secure.putString(app.contentResolver, "voice_interaction_service", service)
        LibrePodsAccessibilityService.instance.value = null
        ShadowSettings.setCanDrawOverlays(true)
        ShadowToast.reset()
    }

    @After fun cleanup() {
        controllers.forEach { it.pause().stop().destroy() }
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(3000))
    }

    private fun begin(stillCurrent: () -> Boolean = { true }): ActivityController<RecordingAssistantActivity> {
        AssistantLauncher.launch(app, stillCurrent)
        val intent = checkNotNull(shadowOf(app).nextStartedActivity)
        return Robolectric.buildActivity(RecordingAssistantActivity::class.java, intent)
            .also { controllers += it }.create().start().resume()
    }

    private fun focus(controller: ActivityController<RecordingAssistantActivity>) {
        controller.visible()
        controller.get().onWindowFocusChanged(true)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(40))
    }

    @Test fun voiceSessionWaitsForVisibleFocusAndAnAcceptedRequestIsNeverRepeated() {
        val controller = begin()
        val activity = controller.get()
        assertEquals(0, activity.assistRequests)
        focus(controller)
        assertEquals(1, activity.assistRequests)
        assertFalse(activity.isFinishing)
        activity.onWindowFocusChanged(true)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(300))
        assertEquals(1, activity.assistRequests)
        assertNull(shadowOf(app).nextStartedActivity)
        activity.onWindowFocusChanged(false)
        assertTrue(activity.isFinishing)
    }

    @Test fun earlyVisibilityRejectionCanSettleButDoesNotOpenAnUnrelatedVoiceCommandActivity() {
        val controller = begin()
        val activity = controller.get()
        activity.failuresBeforeAccepting = 2
        focus(controller)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(250))
        assertEquals(3, activity.assistRequests)
        assertFalse(activity.isFinishing)
        assertNull(shadowOf(app).nextStartedActivity)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(2600))
        assertTrue(activity.isFinishing)
        assertEquals(3, activity.assistRequests)
        assertNull(ShadowToast.getTextOfLatestToast())
    }

    @Test fun rejectedVoiceSessionHasBoundedAttemptsAndActionableFeedback() {
        val controller = begin()
        val activity = controller.get()
        activity.failuresBeforeAccepting = Int.MAX_VALUE
        focus(controller)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(250))
        assertEquals(3, activity.assistRequests)
        assertTrue(activity.isFinishing)
        assertNull(shadowOf(app).nextStartedActivity)
        assertEquals(app.getString(R.string.assistant_launch_failed), ShadowToast.getTextOfLatestToast())
    }

    @Test fun activityAssistantUsesItsExactAssistComponentEvenWithAnOldVoiceServiceConfigured() {
        val component = ComponentName("example.other", "example.other.AssistActivity")
        Settings.Secure.putString(app.contentResolver, "assistant", component.flattenToString())
        val controller = begin()
        focus(controller)
        val intent = checkNotNull(shadowOf(app).nextStartedActivity)
        assertEquals(Intent.ACTION_ASSIST, intent.action)
        assertEquals(component, intent.component)
        assertEquals(0, controller.get().assistRequests)
        assertTrue(controller.get().isFinishing)
        assertNull(shadowOf(app).nextStartedActivity)
    }

    @Test fun retiredSessionOrChangedDefaultBeforeFocusCannotInvokeAnything() {
        var current = true
        val controller = begin { current }
        current = false
        focus(controller)
        assertEquals(0, controller.get().assistRequests)
        assertTrue(controller.get().isFinishing)
        assertNull(shadowOf(app).nextStartedActivity)
    }

    @Test fun changingTheDefaultAfterClaimDoesNotStartTheFormerAssistant() {
        val controller = begin()
        Settings.Secure.putString(app.contentResolver, "assistant", "")
        focus(controller)
        assertEquals(0, controller.get().assistRequests)
        assertTrue(controller.get().isFinishing)
        assertNull(shadowOf(app).nextStartedActivity)
        assertNull(ShadowToast.getTextOfLatestToast())
    }

    @Test fun losingFocusBeforeTheScheduledFrameCancelsTheRequest() {
        val controller = begin().visible()
        val activity = controller.get()
        activity.onWindowFocusChanged(true)
        activity.onWindowFocusChanged(false)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(300))
        assertEquals(0, activity.assistRequests)
        assertTrue(activity.isFinishing)
    }

    @Test fun aBridgeThatNeverGainsFocusClosesWithFeedbackInsteadOfBlockingTheScreen() {
        val controller = begin()
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(2600))
        assertEquals(0, controller.get().assistRequests)
        assertTrue(controller.get().isFinishing)
        assertEquals(app.getString(R.string.assistant_launch_failed), ShadowToast.getTextOfLatestToast())
    }

    @Test fun expiredOrRestoredBridgeIntentsCannotReplayAssistantCommands() {
        AssistantLauncher.launch(app)
        val intent = checkNotNull(shadowOf(app).nextStartedActivity)
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(2600))
        val controller = Robolectric.buildActivity(RecordingAssistantActivity::class.java, intent)
            .also { controllers += it }.create().start().resume()
        focus(controller)
        assertEquals(0, controller.get().assistRequests)
        assertTrue(controller.get().isFinishing)
        assertNull(shadowOf(app).nextStartedActivity)
    }

    class RecordingAssistantActivity : AssistantLaunchActivity() {
        var assistRequests = 0
        var failuresBeforeAccepting = 0

        override fun onCreate(savedInstanceState: Bundle?) {
            setTheme(R.style.Theme_LibrePods_AssistantLaunch)
            super.onCreate(savedInstanceState)
        }

        override fun showAssist(args: Bundle?): Boolean {
            assistRequests++
            return assistRequests > failuresBeforeAccepting
        }
    }
}
