/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import org.junit.Assert.*
import org.junit.Test

class CameraShutterAdapterTest {
    private val camera = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE
    private val shutterId = "$camera:id/shutter_button"

    private inner class Node(
        override var packageName: String? = camera,
        override var resourceId: String? = shutterId,
        override var windowId: Int = 7,
        override var visible: Boolean = true,
        override var enabled: Boolean = true,
        override var supportsClick: Boolean = true,
        var accepted: Boolean = true,
    ) : CameraShutterNode {
        var clicks = 0
        var closed = 0
        var refreshAction: () -> Boolean = { true }
        override fun refresh(): Boolean = refreshAction()
        override fun click(): Boolean { clicks++; return accepted }
        override fun close() { closed++ }
    }

    private inner class Window(val nodes: List<Node>, override val packageName: String? = camera,
                               override val windowId: Int = 7) : CameraAccessibilityWindow {
        override fun findByResourceIds(ids: Set<String>): List<CameraShutterNode> = nodes.filter { it.resourceId in ids }
    }

    @Test fun pixelCameraNamespaceShutterGetsOneClickAndTrueOnlyMeansAccepted() {
        val node = Node()
        val adapter = CameraShutterAdapter({ camera }, { Window(listOf(node)) })
        assertTrue(adapter.isAvailable(camera))
        assertEquals(0, node.clicks)
        assertTrue(adapter.perform(camera) { true })
        assertEquals(1, node.clicks)
        assertEquals(3, node.closed) // Availability tree, first action tree, final action tree.
    }

    @Test fun historicalCamera2NamespaceShuttersRemainSupported() {
        for (resourceId in listOf("com.android.camera2:id/shutter_button", "com.android.camera2:id/photo_video_button")) {
            val node = Node(resourceId = resourceId)
            val adapter = CameraShutterAdapter({ camera }, { Window(listOf(node)) })
            assertTrue(adapter.isAvailable(camera))
            assertTrue(adapter.perform(camera) { true })
            assertEquals(1, node.clicks)
        }
    }

    @Test fun rawComposeShutterTagGetsOneSemanticClick() {
        val node = Node(resourceId = CameraShutterAdapters.PIXEL_COMPOSE_SHUTTER_ID)
        val adapter = CameraShutterAdapter({ camera }, { Window(listOf(node)) })
        assertTrue(adapter.isAvailable(camera))
        assertTrue(adapter.perform(camera) { true })
        assertEquals(1, node.clicks)
    }

    @Test fun composeAndLegacyShuttersInTheSameTreeAreAmbiguous() {
        val compose = Node(resourceId = CameraShutterAdapters.PIXEL_COMPOSE_SHUTTER_ID)
        val legacy = Node()
        val adapter = CameraShutterAdapter({ camera }, { Window(listOf(compose, legacy)) })
        assertFalse(adapter.isAvailable(camera))
        assertFalse(adapter.perform(camera) { true })
        assertEquals(0, compose.clicks + legacy.clicks)
    }

    @Test fun incompleteSearchCannotArmOrClick() {
        var closed = 0
        val adapter = CameraShutterAdapter({ camera }, {
            object : CameraAccessibilityWindow {
                override val packageName = camera
                override val windowId = 7
                override fun findByResourceIds(ids: Set<String>): List<CameraShutterNode>? = null
                override fun close() { closed++ }
            }
        })
        assertFalse(adapter.isAvailable(camera))
        assertFalse(adapter.perform(camera) { true })
        assertEquals(2, closed)
    }

    @Test fun aRejectedClickHasNoSecondAttemptOrFallback() {
        val node = Node(accepted = false)
        val adapter = CameraShutterAdapter({ camera }, { Window(listOf(node)) })
        assertFalse(adapter.perform(camera) { true })
        assertEquals(1, node.clicks)
    }

    @Test fun unsupportedPackagesCannotMatchByNameSubstringOrBorrowedShutterId() {
        for (packageName in listOf("com.example.camera", "com.sec.android.app.camera", "$camera.extra")) {
            val node = Node(packageName = packageName)
            val adapter = CameraShutterAdapter({ packageName }, { Window(listOf(node), packageName) })
            assertFalse(adapter.isAvailable(packageName))
            assertFalse(adapter.perform(packageName) { true })
            assertEquals(0, node.clicks)
        }
    }

    @Test fun foregroundAndActiveRootMustBothMatchTheSelectedPackage() {
        val node = Node()
        val otherForeground = CameraShutterAdapter({ "other.app" }, { Window(listOf(node)) })
        val otherRoot = CameraShutterAdapter({ camera }, { Window(listOf(node), "other.app") })
        val absentRoot = CameraShutterAdapter({ camera }, { null })
        for (adapter in listOf(otherForeground, otherRoot, absentRoot)) {
            assertFalse(adapter.isAvailable(camera))
            assertFalse(adapter.perform(camera) { true })
        }
        assertEquals(0, node.clicks)
    }

    @Test fun hiddenDisabledNonclickableForeignOrUnrecognizedNodesAreUnavailable() {
        for (node in listOf(Node(visible = false), Node(enabled = false), Node(supportsClick = false),
            Node(packageName = "other.app"), Node(windowId = 8), Node(resourceId = "other:id/shutter_button"),
            Node(resourceId = "$camera:id/photo_video_paginator"))) {
            val adapter = CameraShutterAdapter({ camera }, { Window(listOf(node)) })
            assertFalse(adapter.isAvailable(camera))
            assertFalse(adapter.perform(camera) { true })
            assertEquals(0, node.clicks)
        }
    }

    @Test fun multipleVisibleActionableShuttersFailClosedAcrossBothKnownIds() {
        val first = Node()
        val second = Node(resourceId = "com.android.camera2:id/photo_video_button")
        val adapter = CameraShutterAdapter({ camera }, { Window(listOf(first, second)) })
        assertFalse(adapter.isAvailable(camera))
        assertFalse(adapter.perform(camera) { true })
        assertEquals(0, first.clicks + second.clicks)
    }

    @Test fun sessionInvalidationImmediatelyBeforeClickPreventsTheAction() {
        val node = Node()
        var checks = 0
        val adapter = CameraShutterAdapter({ camera }, { Window(listOf(node)) })
        assertFalse(adapter.perform(camera) { ++checks < 3 })
        assertEquals(3, checks)
        assertEquals(0, node.clicks)
    }

    @Test fun foregroundOrWindowChangesDuringReacquisitionPreventTheAction() {
        val node = Node()
        var foreground = camera
        var roots = 0
        val changedForeground = CameraShutterAdapter({ foreground }, {
            if (++roots == 2) foreground = "other.app"
            Window(listOf(node))
        })
        assertFalse(changedForeground.perform(camera) { true })
        roots = 0
        val changedWindow = CameraShutterAdapter({ camera }, {
            val id = if (++roots == 1) 7 else 8
            node.windowId = id
            Window(listOf(node), windowId = id)
        })
        assertFalse(changedWindow.perform(camera) { true })
        assertEquals(0, node.clicks)
    }

    @Test fun refreshMustSucceedAndTheRefreshedNodeMustRemainActionable() {
        for (invalidate in listOf<(Node) -> Boolean>({ false }, { it.enabled = false; true },
            { it.visible = false; true }, { it.packageName = "other.app"; true })) {
            val node = Node()
            node.refreshAction = { invalidate(node) }
            val adapter = CameraShutterAdapter({ camera }, { Window(listOf(node)) })
            assertFalse(adapter.perform(camera) { true })
            assertEquals(0, node.clicks)
        }
    }

    @Test fun aNewAmbiguousTreeBeforeClickDoesNotReuseAnOldUniqueCandidate() {
        val first = Node()
        val second = Node()
        var roots = 0
        val adapter = CameraShutterAdapter({ camera }, {
            Window(if (++roots == 1) listOf(first) else listOf(first, second))
        })
        assertFalse(adapter.perform(camera) { true })
        assertEquals(0, first.clicks + second.clicks)
    }
}
