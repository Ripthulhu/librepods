/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.app.Application
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import org.junit.After
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.util.ReflectionHelpers

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
@Suppress("DEPRECATION")
class AndroidCameraWindowTest {
    private val camera = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE
    private val composeId = CameraShutterAdapters.PIXEL_COMPOSE_SHUTTER_ID
    private val ids = requireNotNull(CameraShutterAdapters.ids(camera))
    private val fixtureNodes = mutableListOf<AccessibilityNodeInfo>()
    private val fixtureWindows = mutableListOf<AccessibilityWindowInfo>()
    private val dispatchedActions = mutableListOf<Int>()

    @After fun closeFixtures() {
        fixtureNodes.forEach { it.recycle() }
        fixtureWindows.forEach { it.recycle() }
    }

    @Test fun androidChildTraversalFindsRawComposeTagWhenResourceLookupReturnsNothing() {
        val shutter = node(composeId)
        val composeContainer = node(children = listOf(shutter))
        val root = node(children = listOf(composeContainer))
        // These are Android AccessibilityNodeInfo objects, not a fake CameraAccessibilityWindow.
        // A raw Compose tag is not a real package:id/name resource for this platform lookup.
        assertTrue(root.findAccessibilityNodeInfosByViewId(composeId).isEmpty())
        assertTrue(root.findAccessibilityNodeInfosByViewId("$camera:id/shutter_button").isEmpty())
        val adapter = adapter(root)

        assertTrue(adapter.isAvailable(camera))
        assertTrue(dispatchedActions.isEmpty())
        assertTrue(adapter.perform(camera) { true })
        assertEquals(listOf(AccessibilityNodeInfo.ACTION_CLICK), dispatchedActions)
    }

    @Test fun androidTraversalPreservesEachTraditionalShutterResource() {
        for (resourceId in ids - composeId) {
            val adapter = adapter(node(children = listOf(node(resourceId))))
            assertTrue(resourceId, adapter.isAvailable(camera))
        }
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun androidNodesStillRequireTheSelectedPackageWindowVisibilityEnabledStateAndClickAction() {
        val rejected = listOf(
            node(composeId, enabled = false),
            node(composeId, visible = false),
            node(composeId, supportsClick = false),
            node(composeId, packageName = "other.app"),
            node(composeId, windowId = 8),
            node("$camera:id/ComposeShutter"),
        )
        for (shutter in rejected) {
            val adapter = adapter(node(children = listOf(shutter)))
            assertFalse(adapter.isAvailable(camera))
            assertFalse(adapter.perform(camera) { true })
        }
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun twoAndroidCandidatesAcrossComposeAndLegacyResourcesRemainAmbiguous() {
        val root = node(children = listOf(node(composeId), node("$camera:id/shutter_button")))
        val adapter = adapter(root)
        assertFalse(adapter.isAvailable(camera))
        assertFalse(adapter.perform(camera) { true })
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun staleAndroidRootOrShutterCannotProduceReadinessOrClick() {
        val staleRoot = node(children = listOf(node(composeId)))
        shadowOf(staleRoot).setRefreshReturnValue(false)
        val staleShutter = node(composeId)
        shadowOf(staleShutter).setRefreshReturnValue(false)
        for (root in listOf(staleRoot, node(children = listOf(staleShutter)))) {
            val adapter = adapter(root)
            assertFalse(adapter.isAvailable(camera))
            assertFalse(adapter.perform(camera) { true })
        }
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun anotherCandidateBeyondTheNodeBudgetCannotBeMistakenForAUniqueShutter() {
        val root = node(children = listOf(node(composeId), node("$camera:id/shutter_button")))
        val adapter = adapter(root, CameraTreeSearchLimits(maxNodes = 2))
        assertFalse(adapter.isAvailable(camera))
        assertFalse(adapter.perform(camera) { true })
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun exactNodeBudgetSucceedsOnlyWhenThereAreNoUninspectedChildren() {
        val root = node(children = listOf(node(composeId)))
        assertTrue(adapter(root, CameraTreeSearchLimits(maxNodes = 2)).isAvailable(camera))
    }

    @Test fun depthLimitAfterFindingAShutterStillInvalidatesTheSearch() {
        val root = node(children = listOf(node(composeId, children = listOf(node()))))
        assertFalse(adapter(root, CameraTreeSearchLimits(maxDepth = 1)).isAvailable(camera))
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun timeBudgetExpiringAfterACandidateWasFoundReturnsNoPartialMatches() {
        val root = node(children = listOf(node(composeId)))
        var clock = 0L
        AndroidCameraWindow(AccessibilityNodeInfo.obtain(root), CameraTreeSearchLimits(maxMillis = 4),
            nowMillis = { clock++ }).use { window ->
            assertNull(window.findByResourceIds(ids))
        }
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun aMissingAndroidChildMakesAnOtherwiseMatchingTreeIncomplete() {
        val root = node(children = listOf(node(composeId)))
        // Model a disappearing child between the snapshot's child count and getChild().
        ReflectionHelpers.setField(shadowOf(root), "children", listOf(node(composeId), null))
        assertFalse(adapter(root).isAvailable(camera))
        assertTrue(dispatchedActions.isEmpty())
    }

    @Test fun returnedRootCandidateHasIndependentOwnershipFromTheWindow() {
        val root = node(composeId)
        val window = AndroidCameraWindow(AccessibilityNodeInfo.obtain(root), nowMillis = { 0 })
        val candidate = requireNotNull(window.findByResourceIds(ids)).single()
        window.close()
        window.close()
        assertTrue(candidate.refresh())
        assertTrue(candidate.supportsClick)
        candidate.close()
        candidate.close()
        assertFalse(candidate.refresh())
        assertFalse(candidate.click())
        assertNull(window.findByResourceIds(ids))
        assertTrue(dispatchedActions.isEmpty())
    }

    private fun adapter(root: AccessibilityNodeInfo, limits: CameraTreeSearchLimits = CameraTreeSearchLimits()) =
        CameraShutterAdapter({ camera }, {
            AndroidCameraWindow(AccessibilityNodeInfo.obtain(root), limits, nowMillis = { 0 })
        })

    private fun node(
        resourceId: String? = null,
        packageName: String = camera,
        windowId: Int = 7,
        visible: Boolean = true,
        enabled: Boolean = true,
        supportsClick: Boolean = true,
        children: List<AccessibilityNodeInfo> = emptyList(),
    ): AccessibilityNodeInfo {
        val info = AccessibilityNodeInfo.obtain().also(fixtureNodes::add)
        info.packageName = packageName
        info.viewIdResourceName = resourceId
        info.className = if (resourceId == composeId) "android.widget.Button" else "android.view.View"
        info.isVisibleToUser = visible
        info.isEnabled = enabled
        info.isClickable = supportsClick
        if (supportsClick) info.addAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_CLICK)
        val window = AccessibilityWindowInfo.obtain().also(fixtureWindows::add)
        shadowOf(window).setId(windowId)
        shadowOf(info).setAccessibilityWindowInfo(window)
        shadowOf(info).setOnPerformActionListener { action, _ -> dispatchedActions += action; true }
        children.forEach { shadowOf(info).addChild(it) }
        ReflectionHelpers.setField(info, "mSealed", true)
        return info
    }
}
