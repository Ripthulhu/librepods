package me.kavishdevar.librepods.utils

import android.app.Activity
import android.app.ActivityOptions
import android.content.ComponentName
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.ContextWrapper
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.util.Log
import android.widget.Toast
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.ProcessLifecycleOwner
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.presentation.activities.AssistantLaunchActivity
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService
import java.util.UUID

/** Android's assistant role accepts a voice service OR an ACTION_ASSIST activity. */
internal data class AssistantTarget(val component: ComponentName, val voiceService: Boolean)

internal class AssistantRequest(
    val id: String,
    val target: AssistantTarget,
    val expiresAt: Long,
    val stillCurrent: () -> Boolean,
) {
    var claimed = false
}

/** One short-lived user request. A successful activity start is not proof of an assistant session. */
internal object AssistantLauncher {
    internal const val REQUEST_ID = "assistant_request_id"
    internal const val REQUEST_LIFETIME_MS = 2500L
    private const val TAG = "AssistantShortcut"
    private val handler by lazy { Handler(Looper.getMainLooper()) }
    private var pending: AssistantRequest? = null
    private var launchTimeout: Runnable? = null

    internal fun configuredTarget(context: Context): AssistantTarget? = runCatching {
        // An explicitly empty assistant setting means None. Never revive a stale voice service.
        val component = Settings.Secure.getString(context.contentResolver, "assistant")
            ?.let(ComponentName::unflattenFromString) ?: return@runCatching null
        val voice = Settings.Secure.getString(context.contentResolver, "voice_interaction_service")
            ?.let(ComponentName::unflattenFromString)
        AssistantTarget(component, component == voice)
    }.getOrNull()

    fun hasConfiguredAssistant(context: Context): Boolean = configuredTarget(context) != null

    fun canLaunchInBackground(context: Context): Boolean =
        LibrePodsAccessibilityService.instance.value != null ||
            runCatching { Settings.canDrawOverlays(context) }.getOrDefault(false)

    private fun hasForegroundActivity(context: Context): Boolean {
        var current = context
        while (current is ContextWrapper) {
            if (current is Activity) return !current.isFinishing && !current.isDestroyed && current.hasWindowFocus()
            val base = current.baseContext
            if (base === current) break
            current = base
        }
        return runCatching {
            ProcessLifecycleOwner.get().lifecycle.currentState.isAtLeast(Lifecycle.State.RESUMED)
        }.getOrDefault(false)
    }

    /** Called only for an explicit stem shortcut or the foreground Test assistant button. */
    fun launch(context: Context, stillCurrent: () -> Boolean = { true }) {
        if (Looper.myLooper() != Looper.getMainLooper()) {
            handler.post { launch(context, stillCurrent) }
            return
        }
        if (!runCatching(stillCurrent).getOrDefault(false)) return
        val target = configuredTarget(context)
        if (target == null) {
            feedback(context, R.string.assistant_not_configured)
            return
        }
        if (!canLaunchInBackground(context) && !hasForegroundActivity(context)) {
            feedback(context, R.string.assistant_background_access_needed)
            return
        }
        pending?.let { previous ->
            if (isCurrent(context, previous)) return
            finishRequest(previous)
        }
        val request = AssistantRequest(UUID.randomUUID().toString(), target,
            SystemClock.elapsedRealtime() + REQUEST_LIFETIME_MS, stillCurrent)
        pending = request
        val app = context.applicationContext
        val timeout = Runnable {
            if (pending === request && !request.claimed) {
                val current = configuredTarget(app) == request.target &&
                    runCatching(request.stillCurrent).getOrDefault(false)
                finishRequest(request)
                if (current) unavailable(app)
            }
        }
        launchTimeout = timeout
        handler.postDelayed(timeout, REQUEST_LIFETIME_MS)
        val intent = Intent(context, AssistantLaunchActivity::class.java)
            .putExtra(REQUEST_ID, request.id)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_EXCLUDE_FROM_RECENTS or
                Intent.FLAG_ACTIVITY_NO_ANIMATION)
        try {
            context.startActivity(intent, ActivityOptions.makeCustomAnimation(context, 0, 0).toBundle())
        } catch (error: ActivityNotFoundException) {
            finishRequest(request)
            Log.w(TAG, "Assistant entry unavailable (${error.javaClass.simpleName})")
            unavailable(app)
        } catch (error: SecurityException) {
            finishRequest(request)
            Log.w(TAG, "Assistant entry denied (${error.javaClass.simpleName})")
            unavailable(app)
        }
    }

    internal fun claimRequest(context: Context, id: String?): AssistantRequest? {
        val request = pending?.takeIf { it.id == id && !it.claimed } ?: return null
        if (!isCurrent(context, request)) {
            finishRequest(request)
            return null
        }
        request.claimed = true
        launchTimeout?.let(handler::removeCallbacks)
        launchTimeout = null
        return request
    }

    internal fun isCurrent(context: Context, request: AssistantRequest): Boolean =
        SystemClock.elapsedRealtime() < request.expiresAt && stillValid(context, request)

    internal fun stillValid(context: Context, request: AssistantRequest): Boolean = pending === request &&
        configuredTarget(context) == request.target &&
        runCatching(request.stillCurrent).getOrDefault(false)

    internal fun finishRequest(request: AssistantRequest) {
        if (pending !== request) return
        launchTimeout?.let(handler::removeCallbacks)
        launchTimeout = null
        pending = null
    }

    internal fun unavailable(context: Context) {
        Log.w(TAG, "Android did not accept the assistant request")
        feedback(context, R.string.assistant_launch_failed)
    }

    private fun feedback(context: Context, message: Int) {
        Toast.makeText(context.applicationContext, message, Toast.LENGTH_LONG).show()
    }
}
