package me.kavishdevar.librepods.utils

import android.app.Activity
import android.app.Application
import android.content.ActivityNotFoundException
import android.content.ComponentName
import android.content.ContextWrapper
import android.content.Intent
import android.os.Bundle
import android.os.Looper
import android.provider.Settings
import android.view.ContextThemeWrapper
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.presentation.activities.AssistantLaunchActivity
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode
import org.robolectric.shadows.ShadowSettings
import org.robolectric.shadows.ShadowToast
import java.time.Duration

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [37], application = Application::class)
@LooperMode(LooperMode.Mode.PAUSED)
class AssistantLauncherTest {
    private val context get() = RuntimeEnvironment.getApplication()
    private val service = "example.assistant/.VoiceService"

    @Before fun setup() {
        LibrePodsAccessibilityService.instance.value = null
        Settings.Secure.putString(context.contentResolver, "assistant", service)
        Settings.Secure.putString(context.contentResolver, "voice_interaction_service", service)
        ShadowSettings.setCanDrawOverlays(true)
        ShadowToast.reset()
    }

    @After fun cleanup() {
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(3000))
        LibrePodsAccessibilityService.instance.value = null
    }

    @Test fun voiceServiceAndActivityAssistantsRetainTheirExactConfiguredComponent() {
        assertEquals(AssistantTarget(checkNotNull(ComponentName.unflattenFromString(service)), true),
            AssistantLauncher.configuredTarget(context))
        val activity = "example.assistant/.AssistActivity"
        Settings.Secure.putString(context.contentResolver, "assistant", activity)
        assertEquals(AssistantTarget(checkNotNull(ComponentName.unflattenFromString(activity)), false),
            AssistantLauncher.configuredTarget(context))
    }

    @Test fun noneDoesNotReviveTheOldVoiceServiceOrOpenAChooser() {
        for (setting in listOf(null, "", "invalid")) {
            Settings.Secure.putString(context.contentResolver, "assistant", setting)
            assertFalse(AssistantLauncher.hasConfiguredAssistant(context))
            AssistantLauncher.launch(context)
            assertNull(shadowOf(context).nextStartedActivity)
            assertEquals(context.getString(R.string.assistant_not_configured), ShadowToast.getTextOfLatestToast())
        }
    }

    @Test fun backgroundWithoutAnExemptionExplainsTheNeededAccess() {
        ShadowSettings.setCanDrawOverlays(false)
        AssistantLauncher.launch(context)
        assertNull(shadowOf(context).nextStartedActivity)
        assertEquals(context.getString(R.string.assistant_background_access_needed), ShadowToast.getTextOfLatestToast())
    }

    @Test fun aFocusedActivityWrappedInAThemeCanTestAssistantWithoutBackgroundAccess() {
        ShadowSettings.setCanDrawOverlays(false)
        val controller = Robolectric.buildActivity(Activity::class.java)
            .create().start().resume().visible().windowFocusChanged(true)
        var request: AssistantRequest? = null
        try {
            val activity = controller.get()
            assertTrue(activity.hasWindowFocus())
            assertNull(LibrePodsAccessibilityService.instance.value)
            assertFalse(AssistantLauncher.canLaunchInBackground(activity))
            val themedContext = ContextThemeWrapper(activity, R.style.Theme_LibrePods)
            AssistantLauncher.launch(themedContext)
            val intent = checkNotNull(shadowOf(context).nextStartedActivity)
            assertEquals(ComponentName(context, AssistantLaunchActivity::class.java), intent.component)
            request = checkNotNull(AssistantLauncher.claimRequest(context,
                intent.getStringExtra(AssistantLauncher.REQUEST_ID)))
            assertTrue(AssistantLauncher.isCurrent(context, checkNotNull(request)))
            assertNull(ShadowToast.getTextOfLatestToast())
        } finally {
            request?.let(AssistantLauncher::finishRequest)
            controller.pause().stop().destroy()
        }
    }

    @Test fun connectedAccessibilityOrExistingOverlayAccessCanStartThePrivateBridge() {
        ShadowSettings.setCanDrawOverlays(false)
        assertFalse(AssistantLauncher.canLaunchInBackground(context))
        LibrePodsAccessibilityService.instance.value = Robolectric.buildService(LibrePodsAccessibilityService::class.java).get()
        assertTrue(AssistantLauncher.canLaunchInBackground(context))
        AssistantLauncher.launch(context)
        val intent = shadowOf(context).nextStartedActivity
        assertEquals(ComponentName(context, AssistantLaunchActivity::class.java), intent.component)
        assertNull(intent.action)
        assertTrue(intent.flags and Intent.FLAG_ACTIVITY_NEW_TASK != 0)
        assertTrue(intent.flags and Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS != 0)
        LibrePodsAccessibilityService.instance.value = null
        ShadowSettings.setCanDrawOverlays(true)
        assertTrue(AssistantLauncher.canLaunchInBackground(context))
    }

    @Test fun retiredRequestNeverStartsOrClaimsAnAssistant() {
        var current = false
        AssistantLauncher.launch(context) { current }
        assertNull(shadowOf(context).nextStartedActivity)
        current = true
        AssistantLauncher.launch(context) { current }
        val intent = shadowOf(context).nextStartedActivity
        current = false
        assertNull(AssistantLauncher.claimRequest(context, intent.getStringExtra(AssistantLauncher.REQUEST_ID)))
        assertNull(ShadowToast.getTextOfLatestToast())
    }

    @Test fun changingTheDefaultBeforeTheBridgeStartsRetiresTheOldRequest() {
        AssistantLauncher.launch(context)
        val intent = shadowOf(context).nextStartedActivity
        Settings.Secure.putString(context.contentResolver, "assistant", "example.other/.AssistActivity")
        assertNull(AssistantLauncher.claimRequest(context, intent.getStringExtra(AssistantLauncher.REQUEST_ID)))
        AssistantLauncher.launch(context)
        val next = shadowOf(context).nextStartedActivity
        val request = checkNotNull(AssistantLauncher.claimRequest(context, next.getStringExtra(AssistantLauncher.REQUEST_ID)))
        assertEquals("example.other", request.target.component.packageName)
        AssistantLauncher.finishRequest(request)
    }

    @Test fun duplicatePressesCoalesceAndARequestCanOnlyBeClaimedOnce() {
        AssistantLauncher.launch(context)
        AssistantLauncher.launch(context)
        val intent = shadowOf(context).nextStartedActivity
        assertNull(shadowOf(context).nextStartedActivity)
        val id = intent.getStringExtra(AssistantLauncher.REQUEST_ID)
        val request = checkNotNull(AssistantLauncher.claimRequest(context, id))
        assertNull(AssistantLauncher.claimRequest(context, id))
        AssistantLauncher.finishRequest(request)
    }

    @Test fun silentlyBlockedActivityStartExpiresWithFeedbackAndCannotRunAfterUnlock() {
        AssistantLauncher.launch(context)
        val old = shadowOf(context).nextStartedActivity
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(2600))
        assertEquals(context.getString(R.string.assistant_launch_failed), ShadowToast.getTextOfLatestToast())
        assertNull(AssistantLauncher.claimRequest(context, old.getStringExtra(AssistantLauncher.REQUEST_ID)))
        AssistantLauncher.launch(context)
        assertNotNull(shadowOf(context).nextStartedActivity)
    }

    @Test fun rejectedActivityStartReportsFailureAndDoesNotPoisonTheNextRequest() {
        val unavailable = object : ContextWrapper(context) {
            override fun startActivity(intent: Intent, options: Bundle?) { throw ActivityNotFoundException() }
        }
        AssistantLauncher.launch(unavailable)
        assertEquals(context.getString(R.string.assistant_launch_failed), ShadowToast.getTextOfLatestToast())
        AssistantLauncher.launch(context)
        assertNotNull(shadowOf(context).nextStartedActivity)
    }
}
