/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

/** An explicit adapter list, not a heuristic for every app with "camera" in its name. */
internal object CameraShutterAdapters {
    const val PIXEL_CAMERA_PACKAGE = "com.google.android.GoogleCamera"
    const val PIXEL_COMPOSE_SHUTTER_ID = "ComposeShutter"

    // Pixel Camera 10.4.117.936816638.14 exposes this raw Compose tag on Pixel 8 Pro:
    // https://github.com/po4yka/Lenswake/blob/0d612baf7056531a0c5bc116a50c5bfe5b4d2ced/docs/research/pixel-8-pro-night-sight-time-lapse-2026-09-07.md
    // This is a version-pinned observation, not a guarantee about every device or camera state.
    // Other Pixel configurations use the traditional resource namespace:
    // https://github.com/leancodepl/patrol/blob/7e0d175f2373801b9546c4b309539da5b9d30050/packages/patrol/android/src/main/kotlin/pl/leancode/patrol/AutomatorConstants.kt
    // Retain the historical GoogleCameraHelperImpl IDs for older camera layouts.
    // https://android.googlesource.com/platform/platform_testing/+/366c27f32fad711a687c46a0154abac163e933cd/
    private val shutterIds = mapOf(PIXEL_CAMERA_PACKAGE to setOf(
        PIXEL_COMPOSE_SHUTTER_ID,
        "$PIXEL_CAMERA_PACKAGE:id/shutter_button",
        "com.android.camera2:id/shutter_button",
        "com.android.camera2:id/photo_video_button",
    ))
    val packages: Set<String> = shutterIds.keys.toSet()
    fun ids(packageName: String): Set<String>? = shutterIds[packageName]
}

internal interface CameraShutterNode : AutoCloseable {
    val packageName: String?
    val resourceId: String?
    val windowId: Int
    val visible: Boolean
    val enabled: Boolean
    val supportsClick: Boolean
    fun refresh(): Boolean
    fun click(): Boolean
    override fun close() {}
}

internal interface CameraAccessibilityWindow : AutoCloseable {
    val packageName: String?
    val windowId: Int
    /** One complete tree search. Null means incomplete; only returned nodes belong to the caller. */
    fun findByResourceIds(ids: Set<String>): List<CameraShutterNode>?
    override fun close() {}
}

/** A true result means one accessibility click was accepted, not that a photo was saved. */
internal class CameraShutterAdapter(
    private val foregroundPackage: () -> String?,
    private val activeWindow: () -> CameraAccessibilityWindow?,
) {
    fun isAvailable(expectedPackage: String): Boolean =
        inspect(expectedPackage) { window, node ->
            refreshedMatch(node, expectedPackage, window.windowId)
        } ?: false

    fun perform(expectedPackage: String, stillCurrent: () -> Boolean): Boolean {
        if (!stillCurrent()) return false
        val firstWindow = inspect(expectedPackage) { window, _ -> window.windowId } ?: return false
        if (!stillCurrent()) return false
        // Reacquire the active tree, including its unique candidate, just before the click.
        return inspect(expectedPackage) { window, node ->
            if (window.windowId != firstWindow || !refreshedMatch(node, expectedPackage, window.windowId) ||
                !stillCurrent()) false
            else node.click() // Exactly one attempt. A false result must never trigger a fallback.
        } ?: false
    }

    private fun refreshedMatch(node: CameraShutterNode, expectedPackage: String, windowId: Int): Boolean =
        node.refresh() && matches(node, expectedPackage, windowId) && foregroundPackage() == expectedPackage

    private fun matches(node: CameraShutterNode, expectedPackage: String, windowId: Int): Boolean =
        matchesIdentity(node, expectedPackage, windowId) && isActionable(node)

    private fun matchesIdentity(node: CameraShutterNode, expectedPackage: String, windowId: Int): Boolean =
        node.packageName == expectedPackage && node.windowId == windowId &&
            node.resourceId in (CameraShutterAdapters.ids(expectedPackage) ?: emptySet())

    private fun isActionable(node: CameraShutterNode): Boolean = node.visible && node.enabled && node.supportsClick

    private fun <T> inspect(expectedPackage: String,
                            action: (CameraAccessibilityWindow, CameraShutterNode) -> T): T? {
        val ids = CameraShutterAdapters.ids(expectedPackage) ?: return null
        if (foregroundPackage() != expectedPackage) return null
        return activeWindow()?.use { window ->
            if (window.packageName != expectedPackage || window.windowId < 0) return@use null
            val nodes = window.findByResourceIds(ids) ?: return@use null
            try {
                if (window.packageName != expectedPackage || window.windowId < 0) return@use null
                val node = nodes.filter { matches(it, expectedPackage, window.windowId) }.singleOrNull()
                    ?: return@use null
                action(window, node)
            } finally {
                nodes.forEach { it.close() }
            }
        }
    }
}
