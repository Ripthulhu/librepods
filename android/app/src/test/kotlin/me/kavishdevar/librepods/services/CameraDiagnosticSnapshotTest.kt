/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.app.Application
import android.view.accessibility.AccessibilityNodeInfo
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.mockito.ArgumentMatchers.anyInt
import org.mockito.ArgumentMatchers.anyString
import org.mockito.Mockito.*
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
class CameraDiagnosticSnapshotTest {
    private val camera = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE
    private fun node(id: String? = null, clickable: Boolean = false, packageName: String = camera): AccessibilityNodeInfo =
        mock(AccessibilityNodeInfo::class.java).also {
            `when`(it.packageName).thenReturn(packageName)
            `when`(it.windowId).thenReturn(7)
            `when`(it.className).thenReturn("android.view.View")
            `when`(it.viewIdResourceName).thenReturn(id)
            `when`(it.isEnabled).thenReturn(true)
            `when`(it.isVisibleToUser).thenReturn(true)
            `when`(it.isClickable).thenReturn(clickable)
            `when`(it.actionList).thenReturn(if (clickable) listOf(AccessibilityNodeInfo.AccessibilityAction.ACTION_CLICK) else emptyList())
            `when`(it.findAccessibilityNodeInfosByViewId(anyString())).thenReturn(emptyList())
            `when`(it.refresh()).thenReturn(true)
        }
    private fun children(root: AccessibilityNodeInfo, vararg children: AccessibilityNodeInfo) {
        `when`(root.childCount).thenReturn(children.size)
        children.forEachIndexed { index, child -> `when`(root.getChild(index)).thenReturn(child) }
    }

    @Test fun rawComposeTagIsVisibleInTraversalEvenWhenViewIdLookupReturnsNothing() {
        val root = node()
        val shutter = node(CameraShutterAdapters.PIXEL_COMPOSE_SHUTTER_ID, clickable = true)
        `when`(shutter.contentDescription).thenReturn("Take photo")
        children(root, shutter)
        val result = CameraDiagnosticSnapshot.capture(root, camera, camera, adapterReady = false)
        val lookups = result.getJSONArray("knownIdLookups")
        for (index in 0 until lookups.length()) assertEquals(0, lookups.getJSONObject(index).getInt("count"))
        val row = result.getJSONObject("tree").getJSONArray("nodes").getJSONObject(1)
        assertEquals("ComposeShutter", row.getString("resourceId"))
        assertEquals("Take photo", row.getString("contentDescription"))
        assertEquals(0, row.getJSONObject("shutterAssessment").getJSONArray("rejections").length())
        verify(shutter, never()).performAction(anyInt())
    }

    @Test fun diagnosticsOmitTextAndDescriptionsFromPasswordsSensitiveNodesAndPreview() {
        val root = node()
        val password = node(clickable = true)
        val sensitive = node(clickable = true)
        val preview = node()
        val control = node(clickable = true)
        `when`(password.isPassword).thenReturn(true)
        `when`(sensitive.isAccessibilityDataSensitive).thenReturn(true)
        for (item in listOf(password, sensitive, preview, control)) {
            `when`(item.contentDescription).thenReturn("private-description".repeat(20))
            `when`(item.text).thenReturn("never-export-this-text")
        }
        children(root, password, sensitive, preview, control)
        val result = CameraDiagnosticSnapshot.capture(root, camera, camera, adapterReady = false)
        val rows = result.getJSONObject("tree").getJSONArray("nodes")
        for (index in 1..3) assertFalse(rows.getJSONObject(index).has("contentDescription"))
        assertEquals(CameraDiagnosticSnapshot.MAX_DESCRIPTION_CHARS, rows.getJSONObject(4).getString("contentDescription").length)
        assertFalse(result.toString().contains("never-export-this-text"))
        for (item in listOf(password, sensitive, preview, control)) verify(item, never()).getText()
    }

    @Test fun foreignRootsAndEmbeddedForeignNodesAreNeverTraversed() {
        val foreign = node(packageName = "unrelated.app")
        val result = CameraDiagnosticSnapshot.capture(foreign, camera, camera, adapterReady = false)
        assertEquals("root_package_mismatch", result.getString("reason"))
        assertFalse(result.has("tree"))
        verify(foreign, never()).getChild(anyInt())
        verify(foreign, never()).getContentDescription()
        val root = node()
        val embedded = node(packageName = "unrelated.app")
        children(root, embedded)
        val tree = CameraDiagnosticSnapshot.capture(root, camera, camera, adapterReady = false).getJSONObject("tree")
        assertEquals(1, tree.getInt("foreignNodesSkipped"))
        assertEquals(1, tree.getJSONArray("nodes").length())
        verify(embedded, never()).getChild(anyInt())
        verify(embedded, never()).getContentDescription()
    }

    @Test fun anOversizedTreeReportsTruncationEvenWhenAllQueuedNodesWereConsumed() {
        val root = node()
        val child = node()
        `when`(root.childCount).thenReturn(300)
        `when`(root.getChild(anyInt())).thenReturn(child)
        val tree = CameraDiagnosticSnapshot.capture(root, camera, camera, adapterReady = false).getJSONObject("tree")
        assertEquals(CameraDiagnosticSnapshot.MAX_NODES, tree.getInt("inspectedCount"))
        assertTrue(tree.getBoolean("truncated"))
        assertTrue(tree.getBoolean("nodeLimitReached"))
        assertEquals(45, tree.getInt("droppedChildren"))
    }
}
