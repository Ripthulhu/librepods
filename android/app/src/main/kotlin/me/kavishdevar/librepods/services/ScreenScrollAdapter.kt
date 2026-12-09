/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

internal enum class ScreenScrollDirection { UP, DOWN }

internal data class ScreenScrollBounds(val left: Int, val top: Int, val right: Int, val bottom: Int) {
    val width: Int get() = right - left
    val height: Int get() = bottom - top
    val area: Long get() = width.toLong().coerceAtLeast(0) * height.toLong().coerceAtLeast(0)
    fun contains(other: ScreenScrollBounds): Boolean = other.left >= left && other.top >= top &&
        other.right <= right && other.bottom <= bottom
}

internal interface ScreenScrollNode : AutoCloseable {
    val packageName: String?
    val windowId: Int
    val visible: Boolean
    val enabled: Boolean
    val focused: Boolean
    val bounds: ScreenScrollBounds
    fun supports(direction: ScreenScrollDirection): Boolean
    fun refresh(): Boolean
    fun scroll(direction: ScreenScrollDirection): Boolean
    override fun close() {}
}

internal interface ScreenScrollWindow : AutoCloseable {
    val packageName: String?
    val windowId: Int
    val bounds: ScreenScrollBounds
    val displayId: Int?
    /** A bounded, complete search. Null means the tree became unavailable or exceeded its budget. */
    fun scrollTargets(direction: ScreenScrollDirection): List<ScreenScrollNode>?
    override fun close() {}
}

/** One user-requested scroll, confined to the foreground window that supplied its target. */
internal class ScreenScrollAdapter(
    private val foregroundPackage: () -> String?,
    private val activeWindow: () -> ScreenScrollWindow?,
    private val swipe: (ScreenScrollDirection, ScreenScrollBounds, Int, () -> Boolean) -> Boolean,
) {
    fun perform(expectedPackage: String, direction: ScreenScrollDirection, stillCurrent: () -> Boolean): Boolean {
        if (expectedPackage.isBlank() || foregroundPackage() != expectedPackage || !stillCurrent()) return false
        return activeWindow()?.use { performInWindow(it, expectedPackage, direction, stillCurrent) } ?: false
    }

    private fun performInWindow(window: ScreenScrollWindow, expectedPackage: String,
                                direction: ScreenScrollDirection, stillCurrent: () -> Boolean): Boolean {
        if (window.packageName != expectedPackage || window.windowId < 0) return false
        val initialBounds = window.bounds
        val displayId = window.displayId
        val targets = window.scrollTargets(direction) ?: return false
        try {
            val candidates = targets.filter { matches(it, window, expectedPackage, direction) }
                .sortedWith(compareByDescending<ScreenScrollNode> { it.focused }.thenByDescending { it.bounds.area })
            if (ambiguous(candidates)) return false
            fun current() = foregroundPackage() == expectedPackage && stillCurrent() &&
                sameWindow(expectedPackage, window.windowId, initialBounds, displayId)
            val node = candidates.firstOrNull()
            return if (node != null) {
                scrollNode(node, window, expectedPackage, direction, ::current)
            } else {
                // Custom canvas/video feeds may expose no semantic scroll action.
                targets.isEmpty() && swipeWindow(direction, initialBounds, displayId, ::current)
            }
        } finally { targets.forEach { it.close() } }
    }

    private fun sameWindow(expectedPackage: String, windowId: Int, bounds: ScreenScrollBounds, displayId: Int?): Boolean =
        activeWindow()?.use {
            it.packageName == expectedPackage && it.windowId == windowId && it.bounds == bounds && it.displayId == displayId
        } == true

    private fun scrollNode(node: ScreenScrollNode, window: ScreenScrollWindow, expectedPackage: String,
                           direction: ScreenScrollDirection, current: () -> Boolean): Boolean =
        node.refresh() && matches(node, window, expectedPackage, direction) && current() &&
            node.scroll(direction) // A rejected action must not become a second scroll.

    private fun swipeWindow(direction: ScreenScrollDirection, bounds: ScreenScrollBounds, displayId: Int?,
                            current: () -> Boolean): Boolean =
        displayId != null && displayId >= 0 && bounds.width >= 48 && bounds.height >= 96 && current() &&
            swipe(direction, bounds, displayId, current)

    /** Equal competing panes do not identify which region the user intends to scroll. */
    private fun ambiguous(candidates: List<ScreenScrollNode>): Boolean {
        val first = candidates.firstOrNull() ?: return false
        return candidates.drop(1).any { it.focused == first.focused && it.bounds.area == first.bounds.area }
    }

    private fun matches(node: ScreenScrollNode, window: ScreenScrollWindow, expectedPackage: String,
                        direction: ScreenScrollDirection): Boolean =
        node.packageName == expectedPackage && node.windowId == window.windowId && node.visible && node.enabled &&
            node.bounds.area > 0 && window.bounds.contains(node.bounds) && node.supports(direction)
}
