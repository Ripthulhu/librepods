/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import org.junit.Assert.*
import org.junit.Test

class ScreenScrollAdapterTest {
    private val app = "com.example.reader"
    private val screen = ScreenScrollBounds(0, 0, 1080, 2400)
    private var foreground: String? = app
    private val swipes = mutableListOf<ScreenScrollDirection>()

    private inner class Node(
        override var bounds: ScreenScrollBounds = screen,
        override var focused: Boolean = false,
    ) : ScreenScrollNode {
        override var packageName: String? = app
        override var windowId = 7
        override var visible = true
        override var enabled = true
        var refreshed = true
        var accepted = true
        var available = true
        var refreshAction: () -> Unit = {}
        val scrolls = mutableListOf<ScreenScrollDirection>()
        var closed = 0
        override fun supports(direction: ScreenScrollDirection) = available
        override fun refresh(): Boolean { refreshAction(); return refreshed }
        override fun scroll(direction: ScreenScrollDirection): Boolean { scrolls += direction; return accepted }
        override fun close() { closed++ }
    }

    private inner class Window(
        val nodes: List<Node>? = emptyList(),
        override val packageName: String? = app,
        override val windowId: Int = 7,
        override val bounds: ScreenScrollBounds = screen,
        override val displayId: Int? = 0,
    ) : ScreenScrollWindow {
        override fun scrollTargets(direction: ScreenScrollDirection): List<ScreenScrollNode>? = nodes
    }

    private fun adapter(window: () -> ScreenScrollWindow?) = ScreenScrollAdapter({ foreground }, window,
        { direction, bounds, displayId, current ->
            assertEquals(screen, bounds)
            assertEquals(0, displayId)
            if (current()) { swipes += direction; true } else false
        })

    @Test fun upAndDownUseOneSemanticActionOnTheForegroundContent() {
        val node = Node()
        val control = adapter { Window(listOf(node)) }
        assertTrue(control.perform(app, ScreenScrollDirection.UP) { true })
        assertTrue(control.perform(app, ScreenScrollDirection.DOWN) { true })
        assertEquals(listOf(ScreenScrollDirection.UP, ScreenScrollDirection.DOWN), node.scrolls)
        assertTrue(swipes.isEmpty())
        assertEquals(2, node.closed)
    }

    @Test fun focusedRegionWinsOtherwiseTheLargestVisibleRegionWins() {
        val large = Node()
        val small = Node(ScreenScrollBounds(0, 0, 300, 600), focused = true)
        val control = adapter { Window(listOf(large, small)) }
        assertTrue(control.perform(app, ScreenScrollDirection.DOWN) { true })
        assertEquals(1, small.scrolls.size)
        assertTrue(large.scrolls.isEmpty())
        small.focused = false
        assertTrue(control.perform(app, ScreenScrollDirection.UP) { true })
        assertEquals(listOf(ScreenScrollDirection.UP), large.scrolls)
    }

    @Test fun customContentCanUseOneBoundedSwipeButARejectedSemanticActionCannot() {
        assertTrue(adapter { Window() }.perform(app, ScreenScrollDirection.DOWN) { true })
        assertEquals(listOf(ScreenScrollDirection.DOWN), swipes)
        swipes.clear()
        val node = Node().apply { accepted = false }
        assertFalse(adapter { Window(listOf(node)) }.perform(app, ScreenScrollDirection.DOWN) { true })
        assertEquals(1, node.scrolls.size)
        assertTrue(swipes.isEmpty())
    }

    @Test fun incompleteOrAmbiguousTreesCannotScrollOrFallBackToTouch() {
        val first = Node()
        val second = Node()
        assertFalse(adapter { Window(null) }.perform(app, ScreenScrollDirection.UP) { true })
        assertFalse(adapter { Window(listOf(first, second)) }.perform(app, ScreenScrollDirection.UP) { true })
        assertTrue(first.scrolls.isEmpty() && second.scrolls.isEmpty() && swipes.isEmpty())
        assertEquals(1, first.closed)
        assertEquals(1, second.closed)
    }

    @Test fun anUnavailableSemanticControlDoesNotBecomeAGuessedTouchGesture() {
        for (invalidate in listOf<(Node) -> Unit>({ it.enabled = false }, { it.visible = false },
            { it.packageName = "other.app" }, { it.bounds = ScreenScrollBounds(-1, -1, 2000, 3000) })) {
            val node = Node().apply(invalidate)
            assertFalse(adapter { Window(listOf(node)) }.perform(app, ScreenScrollDirection.DOWN) { true })
            assertTrue(node.scrolls.isEmpty() && swipes.isEmpty())
        }
    }

    @Test fun fallbackUsesTheVerifiedDisplayAndRejectsAnUnknownOrChangedDisplay() {
        val displays = mutableListOf<Int>()
        val external = ScreenScrollAdapter({ app }, { Window(displayId = 4) },
            { _, _, display, current -> if (current()) { displays += display; true } else false })
        assertTrue(external.perform(app, ScreenScrollDirection.DOWN) { true })
        assertEquals(listOf(4), displays)
        assertFalse(adapter { Window(displayId = null) }.perform(app, ScreenScrollDirection.DOWN) { true })
        var roots = 0
        assertFalse(adapter { Window(displayId = if (++roots == 1) 0 else 4) }
            .perform(app, ScreenScrollDirection.DOWN) { true })
        assertTrue(swipes.isEmpty())
    }

    @Test fun appWindowAndEligibilityChangesCancelAnAlreadySelectedScroll() {
        val node = Node()
        var roots = 0
        val changedWindow = adapter { Window(listOf(node), windowId = if (++roots == 1) 7 else 8) }
        assertFalse(changedWindow.perform(app, ScreenScrollDirection.DOWN) { true })
        node.refreshAction = { foreground = "other.app" }
        assertFalse(adapter { Window(listOf(node)) }.perform(app, ScreenScrollDirection.DOWN) { true })
        foreground = app
        node.refreshAction = {}
        var checks = 0
        assertFalse(adapter { Window(listOf(node)) }.perform(app, ScreenScrollDirection.DOWN) { ++checks == 1 })
        assertTrue(node.scrolls.isEmpty() && swipes.isEmpty())
    }

    @Test fun refreshMustKeepTheSelectedTargetValidWithoutUsingATouchFallback() {
        for (invalidate in listOf<(Node) -> Unit>({ it.refreshed = false }, { it.visible = false },
            { it.enabled = false }, { it.packageName = "other.app" }, { it.available = false })) {
            val node = Node()
            node.refreshAction = { invalidate(node) }
            assertFalse(adapter { Window(listOf(node)) }.perform(app, ScreenScrollDirection.UP) { true })
            assertTrue(node.scrolls.isEmpty() && swipes.isEmpty())
        }
    }

    @Test fun aMismatchedForegroundOrActiveRootCannotBeControlled() {
        val node = Node()
        foreground = "other.app"
        assertFalse(adapter { Window(listOf(node)) }.perform(app, ScreenScrollDirection.UP) { true })
        foreground = app
        assertFalse(adapter { Window(listOf(node), packageName = "other.app") }
            .perform(app, ScreenScrollDirection.UP) { true })
        assertFalse(adapter { null }.perform(app, ScreenScrollDirection.UP) { true })
        assertTrue(node.scrolls.isEmpty() && swipes.isEmpty())
    }
}
