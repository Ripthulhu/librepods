/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.graphics.Rect
import android.os.SystemClock
import android.view.accessibility.AccessibilityNodeInfo

/** Nodes are inspected only during a stem action; no screen content is retained. */
internal class AndroidScrollWindow(private val root: AccessibilityNodeInfo) : ScreenScrollWindow {
    override val packageName: String? get() = root.packageName?.toString()
    override val windowId: Int get() = root.windowId
    override val bounds: ScreenScrollBounds get() = root.scrollBounds()
    override val displayId: Int? get() = scrollDisplayId(root)

    override fun scrollTargets(direction: ScreenScrollDirection): List<ScreenScrollNode>? {
        val search = ScrollTreeSearch(direction, packageName, windowId, bounds)
        var complete = false
        try {
            complete = root.refresh() && search.visit(root, 0)
            return if (complete) search.targets else null
        } finally {
            if (!complete) search.targets.forEach { it.close() }
        }
    }

    override fun close() { recycleScrollNode(root) }
}

private class ScrollTreeSearch(private val direction: ScreenScrollDirection, private val packageName: String?,
                               private val windowId: Int, private val bounds: ScreenScrollBounds) {
    val targets = mutableListOf<ScreenScrollNode>()
    private val started = SystemClock.uptimeMillis()
    private var visited = 0

    fun visit(node: AccessibilityNodeInfo, depth: Int): Boolean {
        if (!canVisit(depth)) return false
        visited++
        if (node.scrollAction(direction) != null) {
            targets += AndroidScrollNode.copyOf(node)
            // Target top-level scroll viewports, retaining sibling panes. Their item trees may be arbitrarily large.
            if (ownsViewport(node)) return true
        }
        for (index in 0 until node.childCount) {
            if (!canVisit(depth + 1)) return false
            val child = node.getChild(index) ?: return false
            try { if (!visit(child, depth + 1)) return false } finally { recycleScrollNode(child) }
        }
        return SystemClock.uptimeMillis() - started < 150
    }

    private fun canVisit(depth: Int): Boolean = visited < 512 && depth <= 32 && SystemClock.uptimeMillis() - started < 150

    private fun ownsViewport(node: AccessibilityNodeInfo): Boolean = node.isVisibleToUser && node.isEnabled &&
        node.packageName?.toString() == packageName && node.windowId == windowId &&
        node.scrollBounds().let { it.area > 0 && bounds.contains(it) }
}

private class AndroidScrollNode(private val node: AccessibilityNodeInfo) : ScreenScrollNode {
    override val packageName: String? get() = node.packageName?.toString()
    override val windowId: Int get() = node.windowId
    override val visible: Boolean get() = node.isVisibleToUser
    override val enabled: Boolean get() = node.isEnabled
    override val focused: Boolean get() = node.isAccessibilityFocused || node.isFocused
    override val bounds: ScreenScrollBounds get() = node.scrollBounds()
    override fun supports(direction: ScreenScrollDirection): Boolean = node.scrollAction(direction) != null
    override fun refresh(): Boolean = node.refresh()
    override fun scroll(direction: ScreenScrollDirection): Boolean =
        node.scrollAction(direction)?.let(node::performAction) == true
    override fun close() { recycleScrollNode(node) }

    companion object {
        @Suppress("DEPRECATION")
        fun copyOf(node: AccessibilityNodeInfo): ScreenScrollNode = AndroidScrollNode(AccessibilityNodeInfo.obtain(node))
    }
}

private fun AccessibilityNodeInfo.scrollBounds(): ScreenScrollBounds = Rect().let {
    getBoundsInScreen(it)
    ScreenScrollBounds(it.left, it.top, it.right, it.bottom)
}

@Suppress("DEPRECATION")
private fun scrollDisplayId(node: AccessibilityNodeInfo): Int? = node.window?.let { window ->
    try { window.displayId.takeIf { it >= 0 } } finally { window.recycle() }
}

/** Prefer explicit vertical semantics. Generic forward/backward may also mean a horizontal carousel.
 * https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo.AccessibilityAction */
internal fun AccessibilityNodeInfo.scrollAction(direction: ScreenScrollDirection): Int? {
    val up = direction == ScreenScrollDirection.UP
    val ids = actionList.map { it.id }.toSet()
    val directional = if (up) AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_UP.id
        else AccessibilityNodeInfo.AccessibilityAction.ACTION_SCROLL_DOWN.id
    if (directional in ids) return directional
    val page = if (up) AccessibilityNodeInfo.AccessibilityAction.ACTION_PAGE_UP.id
        else AccessibilityNodeInfo.AccessibilityAction.ACTION_PAGE_DOWN.id
    if (page in ids) return page
    val collection = collectionInfo
    val vertical = className?.toString() in setOf("android.widget.ScrollView", "android.widget.ListView",
        "android.widget.ExpandableListView", "android.webkit.WebView", "androidx.core.widget.NestedScrollView") ||
        (collection != null && collection.rowCount > 1 && collection.columnCount == 1)
    val generic = if (up) AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD else AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
    return generic.takeIf { vertical && it in ids }
}

@Suppress("DEPRECATION")
private fun recycleScrollNode(node: AccessibilityNodeInfo) { node.recycle() }
