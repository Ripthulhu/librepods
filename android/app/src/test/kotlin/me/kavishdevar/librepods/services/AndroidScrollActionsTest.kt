/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.app.Application
import android.graphics.Rect
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityNodeInfo.AccessibilityAction
import android.view.accessibility.AccessibilityWindowInfo
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadows.ShadowAccessibilityNodeInfo
import org.robolectric.util.ReflectionHelpers

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class,
    shadows = [AndroidScrollActionsTest.OwnedWindowNodeShadow::class])
class AndroidScrollActionsTest {
    @Suppress("DEPRECATION")
    @Test fun aLongPageScrollsItsViewportWithoutWalkingAllOffscreenItems() {
        val app = "com.example.reader"
        val root = AccessibilityNodeInfo.obtain()
        val item = AccessibilityNodeInfo.obtain()
        val window = AccessibilityWindowInfo.obtain()
        val actions = mutableListOf<Int>()
        try {
            root.packageName = app
            root.className = "android.webkit.WebView"
            root.isVisibleToUser = true
            root.isEnabled = true
            root.setBoundsInScreen(Rect(0, 0, 1080, 2400))
            root.addAction(AccessibilityAction.ACTION_SCROLL_DOWN)
            shadowOf(window).setId(7)
            shadowOf(window).setDisplayId(4)
            shadowOf(root).setAccessibilityWindowInfo(window)
            shadowOf(root).setOnPerformActionListener { action, _ -> actions += action; true }
            ReflectionHelpers.setField(shadowOf(root), "children", List(600) { item })
            ReflectionHelpers.setField(root, "mSealed", true)
            AndroidScrollWindow(AccessibilityNodeInfo.obtain(root)).use { target ->
                repeat(2) {
                    assertEquals(4, target.displayId)
                    assertEquals(7, target.windowId)
                    assertEquals(ScreenScrollBounds(0, 0, 1080, 2400), target.bounds)
                }
            }
            val adapter = ScreenScrollAdapter({ app }, { AndroidScrollWindow(AccessibilityNodeInfo.obtain(root)) },
                { _, _, _, _ -> error("A semantic viewport must not dispatch a touch fallback") })
            assertTrue(adapter.perform(app, ScreenScrollDirection.DOWN) { true })
            assertEquals(listOf(AccessibilityAction.ACTION_SCROLL_DOWN.id), actions)
        } finally { root.recycle(); item.recycle(); window.recycle() }
    }

    @Suppress("DEPRECATION")
    @Test fun directionalAndPageSemanticsTakePrecedenceOverGenericScroll() {
        val node = AccessibilityNodeInfo.obtain()
        node.className = "android.webkit.WebView"
        node.addAction(AccessibilityAction.ACTION_SCROLL_FORWARD)
        node.addAction(AccessibilityAction.ACTION_PAGE_DOWN)
        assertEquals(AccessibilityAction.ACTION_PAGE_DOWN.id, node.scrollAction(ScreenScrollDirection.DOWN))
        node.addAction(AccessibilityAction.ACTION_SCROLL_DOWN)
        assertEquals(AccessibilityAction.ACTION_SCROLL_DOWN.id, node.scrollAction(ScreenScrollDirection.DOWN))
        assertNull(node.scrollAction(ScreenScrollDirection.UP))
        node.recycle()
    }

    @Suppress("DEPRECATION")
    @Test fun genericForwardBackwardApplyToVerticalContentButNotAnUnknownCarousel() {
        val node = AccessibilityNodeInfo.obtain()
        node.addAction(AccessibilityAction.ACTION_SCROLL_FORWARD)
        node.addAction(AccessibilityAction.ACTION_SCROLL_BACKWARD)
        node.className = "android.widget.HorizontalScrollView"
        assertNull(node.scrollAction(ScreenScrollDirection.UP))
        assertNull(node.scrollAction(ScreenScrollDirection.DOWN))
        node.className = "android.widget.ScrollView"
        assertEquals(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD, node.scrollAction(ScreenScrollDirection.DOWN))
        assertEquals(AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD, node.scrollAction(ScreenScrollDirection.UP))
        node.recycle()
    }

    /** Android returns an owned window snapshot; Robolectric 4.17 returns its attached fixture directly. */
    @Implements(AccessibilityNodeInfo::class)
    class OwnedWindowNodeShadow : ShadowAccessibilityNodeInfo() {
        @Implementation
        @Suppress("DEPRECATION")
        protected override fun getWindow(): AccessibilityWindowInfo? =
            super.getWindow()?.let { AccessibilityWindowInfo.obtain(it) }
    }
}
