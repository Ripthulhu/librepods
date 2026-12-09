/*
    LibrePods - AirPods liberated from Apple’s ecosystem
    Copyright (C) 2025 LibrePods contributors

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program.  If not, see <https://www.gnu.org/licenses/>.
*/

package me.kavishdevar.librepods.services

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.AccessibilityServiceInfo
import android.accessibilityservice.GestureDescription
import android.annotation.SuppressLint
import android.app.KeyguardManager
import android.content.Intent
import android.graphics.Path
import android.os.Looper
import android.os.PowerManager
import android.os.SystemClock
import android.util.Log
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.widget.Toast
import androidx.annotation.MainThread
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import me.kavishdevar.librepods.R

/** Last inspection of a supported camera, independent of the current foreground app. */
internal data class CameraShutterCheck(val packageName: String, val available: Boolean)

@SuppressLint("AccessibilityPolicy")
class LibrePodsAccessibilityService: AccessibilityService() {
    companion object {
        private const val CAMERA_SHUTTER_TAG = "CameraShutter"
        val instance = MutableStateFlow(null as LibrePodsAccessibilityService?)
        private val _foregroundPackage = MutableStateFlow<String?>(null)
        val foregroundPackage: StateFlow<String?> = _foregroundPackage.asStateFlow()
        private val _readyCameraPackage = MutableStateFlow<String?>(null)
        /** Null when the exact adapter cannot currently find one actionable shutter. */
        val readyCameraPackage: StateFlow<String?> = _readyCameraPackage.asStateFlow()
        private val _lastCameraCheck = MutableStateFlow<CameraShutterCheck?>(null)
        /** Retained when returning to LibrePods; this does not indicate current readiness. */
        internal val lastCameraCheck: StateFlow<CameraShutterCheck?> = _lastCameraCheck.asStateFlow()
        private val _cameraDiagnostics = MutableStateFlow(CameraDiagnosticsState())
        internal val cameraDiagnostics: StateFlow<CameraDiagnosticsState> = _cameraDiagnostics.asStateFlow()

        @MainThread
        internal fun clearCameraDiagnosticReport() {
            if (Looper.myLooper() != Looper.getMainLooper()) return
            val service = instance.value
            if (service != null) service.clearCameraDiagnostics()
            else _cameraDiagnostics.value = CameraDiagnosticsState()
        }
        private val _isCameraOpen = MutableStateFlow(false)
        val isCameraOpen: StateFlow<Boolean> = _isCameraOpen.asStateFlow()
        val supportedCameraPackages: Set<String> = CameraShutterAdapters.packages
        private val _cameraShutterRequestAccepted = MutableStateFlow<Boolean?>(null)
        /** Last request result only; true does not confirm that an image was captured or saved. */
        val cameraShutterRequestAccepted: StateFlow<Boolean?> = _cameraShutterRequestAccepted.asStateFlow()
    }

    private val shutterAdapter = CameraShutterAdapter(
        foregroundPackage = { foregroundPackage.value },
        activeWindow = { rootInActiveWindow?.let { AndroidCameraWindow(it) } },
    )
    private val scrollAdapter = ScreenScrollAdapter(
        foregroundPackage = { foregroundPackage.value },
        activeWindow = { rootInActiveWindow?.let { AndroidScrollWindow(it) } },
        swipe = ::performScreenSwipe,
    )
    private var screenSwipeInProgress = false
    private var screenSwipeGeneration = 0L
    private var lastDiagnosticEvent: CameraDiagnosticEvent? = null
    private val diagnosticCapture by lazy {
        CameraDiagnostics(AndroidCameraDiagnosticSource(this, { foregroundPackage.value },
            { readyCameraPackage.value }, { lastDiagnosticEvent }), { instance.value === this },
            { if (instance.value === this) _cameraDiagnostics.value = it })
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance.value = this
        retireScreenSwipe()
        diagnosticCapture.clear()
        clearForeground(clearLastCheck = true)
        runCatching { refreshForeground() }.onFailure {
            clearForeground()
            Log.w("OptionalAccessibility", "Cannot inspect active window (${it.javaClass.simpleName})")
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val observed = event ?: return
        lastDiagnosticEvent = CameraDiagnosticEvent(observed.eventType, observed.windowId,
            observed.packageName?.toString()?.take(256), SystemClock.elapsedRealtime())
        runCatching {
            when (observed.eventType) {
                AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED -> refreshForeground(observed.packageName?.toString())
                AccessibilityEvent.TYPE_WINDOWS_CHANGED -> refreshForeground()
                AccessibilityEvent.TYPE_WINDOW_CONTENT_CHANGED -> refreshForeground()
                else -> Unit
            }
        }.onFailure {
            clearForeground()
            Log.w("OptionalAccessibility", "Cannot inspect active window (${it.javaClass.simpleName})")
        }
    }

    private fun refreshForeground(eventPackage: String? = null) {
        if (instance.value !== this) return
        val root = rootInActiveWindow
        val rootPackage = try { root?.packageName?.toString() } finally { recycleNode(root) }
        val current = rootPackage?.takeIf { eventPackage == null || eventPackage == it }
        _foregroundPackage.value = current
        val camera = current?.takeIf { it in supportedCameraPackages }
        _isCameraOpen.value = camera != null
        val available = camera?.let(shutterAdapter::isAvailable) == true
        _readyCameraPackage.value = camera?.takeIf { available }
        camera?.let { rememberCameraCheck(CameraShutterCheck(it, available)) }
        diagnosticCapture.onForeground(current)
    }

    private fun rememberCameraCheck(check: CameraShutterCheck) {
        if (_lastCameraCheck.value == check) return
        _lastCameraCheck.value = check
        if (Log.isLoggable(CAMERA_SHUTTER_TAG, Log.DEBUG))
            Log.d(CAMERA_SHUTTER_TAG, "package=${check.packageName} available=${check.available}")
    }

    private fun clearForeground(clearLastCheck: Boolean = false) {
        if (instance.value !== this) return
        _foregroundPackage.value = null
        _readyCameraPackage.value = null
        _isCameraOpen.value = false
        _cameraShutterRequestAccepted.value = null
        if (clearLastCheck) _lastCameraCheck.value = null
        diagnosticCapture.onForeground(null)
    }

    @MainThread
    internal fun startCameraDiagnostics(expectedPackage: String): Boolean {
        if (Looper.myLooper() != Looper.getMainLooper() || instance.value !== this) return false
        val started = diagnosticCapture.start(expectedPackage)
        if (started) diagnosticCapture.onForeground(foregroundPackage.value)
        return started
    }

    @MainThread
    internal fun stopCameraDiagnostics() { diagnosticCapture.stop() }

    @MainThread
    internal fun clearCameraDiagnostics() { diagnosticCapture.clear() }

    internal fun canControlScreen(): Boolean = instance.value === this && foregroundPackage.value != null &&
        getSystemService(PowerManager::class.java).isInteractive &&
        !getSystemService(KeyguardManager::class.java).isDeviceLocked

    @MainThread
    internal fun performScreenScroll(expectedPackage: String, direction: ScreenScrollDirection,
                                     stillCurrent: () -> Boolean): Boolean {
        if (Looper.myLooper() != Looper.getMainLooper() || !canControlScreen()) return false
        return runCatching {
            scrollAdapter.perform(expectedPackage, direction) { canControlScreen() && stillCurrent() }
        }.getOrElse {
            Log.w("StemScroll", "Screen scroll unavailable (${it.javaClass.simpleName})")
            false
        }
    }

    private fun performScreenSwipe(direction: ScreenScrollDirection, bounds: ScreenScrollBounds,
                                   displayId: Int, stillCurrent: () -> Boolean): Boolean {
        if (screenSwipeInProgress || !canControlScreen() || !stillCurrent()) return false
        if (serviceInfo.capabilities and AccessibilityServiceInfo.CAPABILITY_CAN_PERFORM_GESTURES == 0) return false
        val x = bounds.left + bounds.width * 0.5f
        val upper = bounds.top + bounds.height * 0.3f
        val lower = bounds.top + bounds.height * 0.75f
        val path = Path().apply {
            if (direction == ScreenScrollDirection.UP) { moveTo(x, upper); lineTo(x, lower) }
            else { moveTo(x, lower); lineTo(x, upper) }
        }
        val gesture = GestureDescription.Builder()
            .setDisplayId(displayId)
            .addStroke(GestureDescription.StrokeDescription(path, 0, 320)).build()
        if (!stillCurrent()) return false
        val generation = ++screenSwipeGeneration
        screenSwipeInProgress = true
        var accepted = false
        try {
            accepted = dispatchGesture(gesture, object : GestureResultCallback() {
                override fun onCompleted(gestureDescription: GestureDescription?) { finishScreenSwipe(generation) }
                override fun onCancelled(gestureDescription: GestureDescription?) { finishScreenSwipe(generation) }
            }, null)
            return accepted
        } finally { if (!accepted) finishScreenSwipe(generation) }
    }

    private fun finishScreenSwipe(generation: Long) {
        if (screenSwipeGeneration == generation) screenSwipeInProgress = false
    }

    private fun retireScreenSwipe() {
        screenSwipeGeneration++
        screenSwipeInProgress = false
    }

    /** Request a supported foreground shutter click. This cannot confirm a captured/saved photo. */
    @MainThread
    fun performCameraShutter(expectedPackage: String, stillCurrent: () -> Boolean): Boolean {
        if (Looper.myLooper() != Looper.getMainLooper() || instance.value !== this) return false
        val accepted = runCatching {
            shutterAdapter.perform(expectedPackage) { instance.value === this && stillCurrent() }
        }.getOrElse {
            _readyCameraPackage.value = null
            Log.w("OptionalAccessibility", "Camera shutter unavailable (${it.javaClass.simpleName})")
            false
        }
        _cameraShutterRequestAccepted.value = accepted
        if (!accepted) {
            _readyCameraPackage.value = null
            Toast.makeText(this, R.string.stem_camera_unavailable_feedback, Toast.LENGTH_SHORT).show()
        }
        return accepted
    }

    override fun onInterrupt() {
        retireScreenSwipe()
        diagnosticCapture.stop("service_interrupted")
        clearForeground(clearLastCheck = true)
    }

    override fun onUnbind(intent: Intent?): Boolean {
        retireScreenSwipe()
        diagnosticCapture.stop("service_disconnected")
        clearForeground(clearLastCheck = true)
        if (instance.value === this) instance.value = null
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        retireScreenSwipe()
        diagnosticCapture.stop("service_destroyed")
        clearForeground(clearLastCheck = true)
        if (instance.value === this) instance.value = null
        super.onDestroy()
    }
}

@Suppress("DEPRECATION")
private fun recycleNode(node: AccessibilityNodeInfo?) { node?.recycle() }
