/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.os.SystemClock
import android.view.accessibility.AccessibilityNodeInfo

internal data class CameraTreeSearchLimits(
    val maxNodes: Int = 512,
    val maxDepth: Int = 32,
    val maxMillis: Long = 150,
)

/** Owns the root supplied by rootInActiveWindow, until close(). */
internal class AndroidCameraWindow(
    private val root: AccessibilityNodeInfo,
    private val limits: CameraTreeSearchLimits = CameraTreeSearchLimits(),
    private val nowMillis: () -> Long = SystemClock::uptimeMillis,
) : CameraAccessibilityWindow {
    private var closed = false
    override val packageName: String? get() = root.packageName?.toString()
    override val windowId: Int get() = root.windowId

    override fun findByResourceIds(ids: Set<String>): List<CameraShutterNode>? {
        if (closed) return null
        val originalPackage = packageName
        val originalWindow = windowId
        val search = CameraTreeSearch(ids, limits, nowMillis)
        var complete = false
        try {
            if (!root.refresh() || packageName != originalPackage || windowId != originalWindow) return null
            complete = search.visit(root, 0) && packageName == originalPackage && windowId == originalWindow
            return if (complete) search.matches else null
        } catch (expectedFailure: IllegalStateException) {
            // The accessibility connection or node can become invalid during a window transition.
            return null
        } catch (expectedFailure: SecurityException) {
            // Losing access mid-traversal cannot establish uniqueness either.
            return null
        } finally {
            // Partial results cannot establish a unique shutter. Never expose them to the adapter.
            if (!complete) search.matches.forEach { it.close() }
        }
    }

    override fun close() {
        if (!closed) {
            closed = true
            recycleCameraNode(root)
        }
    }
}

private class CameraTreeSearch(
    private val ids: Set<String>,
    private val limits: CameraTreeSearchLimits,
    private val nowMillis: () -> Long,
) {
    val matches = mutableListOf<CameraShutterNode>()
    private val startedAt = nowMillis()
    private var visited = 0

    fun visit(node: AccessibilityNodeInfo, depth: Int): Boolean {
        if (visited >= limits.maxNodes || depth > limits.maxDepth || !withinTimeBudget()) return false
        visited++
        // Compose maps a test tag directly into viewIdResourceName. The platform's
        // findAccessibilityNodeInfosByViewId expects an actual qualified resource ID.
        // https://developer.android.com/develop/ui/compose/testing/interoperability
        if (node.viewIdResourceName in ids) matches += AndroidCameraShutter.copyOf(node)
        val children = node.childCount
        for (index in 0 until children) {
            if (visited >= limits.maxNodes || depth >= limits.maxDepth || !withinTimeBudget()) return false
            // A missing child leaves the rest of the tree unproved, including uniqueness.
            val child = node.getChild(index) ?: return false
            try {
                if (!visit(child, depth + 1)) return false
            } finally {
                recycleCameraNode(child)
            }
        }
        return withinTimeBudget()
    }

    // A platform IPC already in progress cannot be interrupted; stop before another one.
    private fun withinTimeBudget() = nowMillis() - startedAt < limits.maxMillis
}

private class AndroidCameraShutter private constructor(private val node: AccessibilityNodeInfo) : CameraShutterNode {
    private var closed = false
    override val packageName: String? get() = node.packageName?.toString()
    override val resourceId: String? get() = node.viewIdResourceName
    override val windowId: Int get() = node.windowId
    override val visible: Boolean get() = node.isVisibleToUser
    override val enabled: Boolean get() = node.isEnabled
    override val supportsClick: Boolean
        get() = node.actionList.any { it.id == AccessibilityNodeInfo.ACTION_CLICK }
    override fun refresh(): Boolean = !closed && node.refresh()
    override fun click(): Boolean = !closed && node.performAction(AccessibilityNodeInfo.ACTION_CLICK)
    override fun close() {
        if (!closed) {
            closed = true
            recycleCameraNode(node)
        }
    }

    companion object {
        @Suppress("DEPRECATION")
        fun copyOf(node: AccessibilityNodeInfo): CameraShutterNode =
            AndroidCameraShutter(AccessibilityNodeInfo.obtain(node))
    }
}

@Suppress("DEPRECATION")
private fun recycleCameraNode(node: AccessibilityNodeInfo) { node.recycle() }
