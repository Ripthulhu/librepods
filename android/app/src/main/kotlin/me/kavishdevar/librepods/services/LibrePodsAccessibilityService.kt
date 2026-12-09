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
import android.annotation.SuppressLint
import android.content.Intent
import android.os.Looper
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
        val instance = MutableStateFlow(null as LibrePodsAccessibilityService?)
        private val _foregroundPackage = MutableStateFlow<String?>(null)
        val foregroundPackage: StateFlow<String?> = _foregroundPackage.asStateFlow()
        private val _readyCameraPackage = MutableStateFlow<String?>(null)
        /** Null when the exact adapter cannot currently find one actionable shutter. */
        val readyCameraPackage: StateFlow<String?> = _readyCameraPackage.asStateFlow()
        private val _lastCameraCheck = MutableStateFlow<CameraShutterCheck?>(null)
        /** Retained when returning to LibrePods; this does not indicate current readiness. */
        internal val lastCameraCheck: StateFlow<CameraShutterCheck?> = _lastCameraCheck.asStateFlow()
        private val _isCameraOpen = MutableStateFlow(false)
        val isCameraOpen: StateFlow<Boolean> = _isCameraOpen.asStateFlow()
        val supportedCameraPackages: Set<String> = CameraShutterAdapters.packages
        private val _cameraShutterRequestAccepted = MutableStateFlow<Boolean?>(null)
        /** Last request result only; true does not confirm that an image was captured or saved. */
        val cameraShutterRequestAccepted: StateFlow<Boolean?> = _cameraShutterRequestAccepted.asStateFlow()
    }

    private val shutterAdapter = CameraShutterAdapter(
        foregroundPackage = { foregroundPackage.value },
        activeWindow = { rootInActiveWindow?.let(::AndroidCameraWindow) },
    )

    override fun onServiceConnected() {
        super.onServiceConnected()
        instance.value = this
        clearForeground(clearLastCheck = true)
        runCatching { refreshForeground() }.onFailure {
            clearForeground()
            Log.w("OptionalAccessibility", "Cannot inspect active window (${it.javaClass.simpleName})")
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val observed = event ?: return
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
    }

    private fun rememberCameraCheck(check: CameraShutterCheck) {
        if (_lastCameraCheck.value == check) return
        _lastCameraCheck.value = check
        Log.i("CameraShutter", "package=${check.packageName} available=${check.available}")
    }

    private fun clearForeground(clearLastCheck: Boolean = false) {
        if (instance.value !== this) return
        _foregroundPackage.value = null
        _readyCameraPackage.value = null
        _isCameraOpen.value = false
        _cameraShutterRequestAccepted.value = null
        if (clearLastCheck) _lastCameraCheck.value = null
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

    override fun onInterrupt() { clearForeground(clearLastCheck = true) }

    override fun onUnbind(intent: Intent?): Boolean {
        clearForeground(clearLastCheck = true)
        if (instance.value === this) instance.value = null
        return super.onUnbind(intent)
    }

    override fun onDestroy() {
        clearForeground(clearLastCheck = true)
        if (instance.value === this) instance.value = null
        super.onDestroy()
    }
}

@Suppress("DEPRECATION")
private fun recycleNode(node: AccessibilityNodeInfo?) { node?.recycle() }

private class AndroidCameraWindow(private val root: AccessibilityNodeInfo) : CameraAccessibilityWindow {
    override val packageName: String? get() = root.packageName?.toString()
    override val windowId: Int get() = root.windowId
    override fun findByResourceId(id: String): List<CameraShutterNode> =
        root.findAccessibilityNodeInfosByViewId(id).map(::AndroidCameraShutter)
    override fun close() { recycleNode(root) }
}

private class AndroidCameraShutter(private val node: AccessibilityNodeInfo) : CameraShutterNode {
    override val packageName: String? get() = node.packageName?.toString()
    override val resourceId: String? get() = node.viewIdResourceName
    override val windowId: Int get() = node.windowId
    override val visible: Boolean get() = node.isVisibleToUser
    override val enabled: Boolean get() = node.isEnabled
    override val supportsClick: Boolean
        get() = node.actionList.any { it.id == AccessibilityNodeInfo.ACTION_CLICK }
    override fun refresh(): Boolean = node.refresh()
    override fun click(): Boolean = node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
    override fun close() { recycleNode(node) }
}
