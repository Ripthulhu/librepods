package me.kavishdevar.librepods.presentation.activities

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Intent
import android.content.ActivityNotFoundException
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.widget.FrameLayout
import me.kavishdevar.librepods.utils.AssistantLauncher
import me.kavishdevar.librepods.utils.AssistantRequest

/** A private, transient foreground token for Activity.showAssist; never part of the app's task. */
// This non-exported entry is invoked by a user shortcut, not by app startup. It has no splash UI.
@SuppressLint("CustomSplashScreen")
open class AssistantLaunchActivity : Activity() {
    private val handler = Handler(Looper.getMainLooper())
    private var request: AssistantRequest? = null
    private var resumed = false
    private var focused = false
    private var scheduled = false
    private var attempts = 0
    private var accepted = false
    private val attempt = Runnable { scheduled = false; requestAssistant() }
    private val cleanup = Runnable {
        if (!accepted && request?.let { AssistantLauncher.stillValid(this, it) } == true)
            AssistantLauncher.unavailable(this)
        finish()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val current = AssistantLauncher.claimRequest(this, intent.getStringExtra(AssistantLauncher.REQUEST_ID))
        request = current
        if (current == null) {
            finish()
            return
        }
        // Showing a window does not unlock the device; the selected assistant keeps its own lock policy.
        setShowWhenLocked(true)
        setTurnScreenOn(true)
        setContentView(FrameLayout(this))
        handler.postDelayed(cleanup, (current.expiresAt - SystemClock.elapsedRealtime()).coerceAtLeast(1L))
    }

    override fun onResume() {
        super.onResume()
        resumed = true
        scheduleAttempt()
    }

    override fun onWindowFocusChanged(hasFocus: Boolean) {
        super.onWindowFocusChanged(hasFocus)
        val hadFocus = focused
        focused = hasFocus
        if (hasFocus) scheduleAttempt()
        else if (hadFocus) finish()
    }

    private fun scheduleAttempt() {
        if (request == null || scheduled) return
        if (!canRequestAssistant()) return
        scheduled = true
        // showAssist requires top.nowVisible in system_server, not merely an onResume callback.
        window.decorView.postOnAnimation(attempt)
    }

    private fun requestAssistant() {
        val current = request ?: return
        if (!canRequestAssistant()) return
        if (!AssistantLauncher.isCurrent(this, current)) {
            finish()
            return
        }
        if (!current.target.voiceService) {
            val intent = Intent(Intent.ACTION_ASSIST).setComponent(current.target.component)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            try {
                startActivity(intent)
                accepted = true
            } catch (expected: ActivityNotFoundException) {
                AssistantLauncher.unavailable(this)
            } catch (expected: SecurityException) {
                AssistantLauncher.unavailable(this)
            }
            finish()
            return
        }
        attempts++
        accepted = runCatching { showAssist(Bundle()) }.getOrDefault(false)
        if (!accepted) {
            if (attempts < MAX_VISIBILITY_ATTEMPTS) {
                // A just-created window can receive focus before its first draw reaches system_server.
                scheduled = true
                handler.postDelayed(attempt, VISIBILITY_RETRY_MS)
            } else {
                AssistantLauncher.unavailable(this)
                finish()
            }
        }
        // Acceptance can precede async session/data delivery. Retain the token until focus/pause
        // changes or bounded cleanup; never start a second assistant after an accepted request.
    }

    private fun canRequestAssistant(): Boolean {
        if (!resumed || !focused) return false
        return !accepted && !isFinishing
    }

    override fun onPause() {
        resumed = false
        super.onPause()
        finish()
    }

    override fun onDestroy() {
        handler.removeCallbacks(attempt)
        handler.removeCallbacks(cleanup)
        window.decorView.removeCallbacks(attempt)
        request?.let(AssistantLauncher::finishRequest)
        request = null
        super.onDestroy()
    }

    private companion object {
        const val MAX_VISIBILITY_ATTEMPTS = 3
        const val VISIBILITY_RETRY_MS = 80L
    }
}
