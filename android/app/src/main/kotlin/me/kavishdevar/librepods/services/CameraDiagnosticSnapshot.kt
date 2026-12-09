/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.accessibilityservice.AccessibilityService
import android.accessibilityservice.AccessibilityServiceInfo
import android.content.pm.PackageManager
import android.graphics.Rect
import android.os.Build
import android.os.SystemClock
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import java.util.ArrayDeque
import me.kavishdevar.librepods.BuildConfig
import org.json.JSONArray
import org.json.JSONObject

internal data class CameraDiagnosticEvent(val type: Int, val windowId: Int, val packageName: String?, val elapsedMillis: Long)

/** Reads the service's own view of the camera; it never clicks or changes accessibility flags. */
internal class AndroidCameraDiagnosticSource(
    private val service: AccessibilityService,
    private val foregroundPackage: () -> String?,
    private val readyCameraPackage: () -> String?,
    private val lastEvent: () -> CameraDiagnosticEvent?,
) : CameraDiagnosticSource {
    override fun metadata(expectedPackage: String): JSONObject = JSONObject()
        .put("android", JSONObject().put("sdk", Build.VERSION.SDK_INT).put("release", Build.VERSION.RELEASE)
            .put("securityPatch", Build.VERSION.SECURITY_PATCH).put("buildId", Build.ID)
            .put("fingerprint", Build.FINGERPRINT.take(256)).put("manufacturer", Build.MANUFACTURER.take(128))
            .put("model", Build.MODEL.take(128)))
        .put("librepods", JSONObject().put("versionName", BuildConfig.VERSION_NAME).put("versionCode", BuildConfig.VERSION_CODE))
        .put("camera", cameraVersion(expectedPackage)).put("accessibilityService", serviceSettings())
        .put("locales", service.resources.configuration.locales.toLanguageTags().take(256))
        .put("scope", "Camera node IDs, classes, actions and bounded control descriptions; no node text, screenshots or images")

    override fun snapshot(expectedPackage: String): JSONObject {
        val result = CameraDiagnosticSnapshot.capture(service.rootInActiveWindow, expectedPackage,
            foregroundPackage(), readyCameraPackage() == expectedPackage)
        result.put("windows", windowMetadata())
        lastEvent()?.let {
            result.put("lastAccessibilityEvent", JSONObject().put("type", it.type).put("windowId", it.windowId)
                .bounded("packageName", it.packageName).put("elapsedMillis", it.elapsedMillis))
        }
        return result
    }

    private fun cameraVersion(expectedPackage: String): JSONObject = runCatching {
        val info = service.packageManager.getPackageInfo(expectedPackage, PackageManager.PackageInfoFlags.of(0))
        JSONObject().put("packageName", expectedPackage).bounded("versionName", info.versionName)
            .put("versionCode", info.longVersionCode).put("lastUpdateTimeMillis", info.lastUpdateTime)
    }.getOrElse { JSONObject().put("packageName", expectedPackage).put("error", it.javaClass.simpleName) }

    private fun serviceSettings(): JSONObject {
        val info = service.serviceInfo ?: return JSONObject().put("available", false)
        return JSONObject().put("available", true).put("flags", info.flags).put("eventTypes", info.eventTypes)
            .put("capabilities", info.capabilities).put("notificationTimeoutMillis", info.notificationTimeout)
            .put("isAccessibilityTool", info.isAccessibilityTool)
            .put("canRetrieveWindowContent", info.capabilities and AccessibilityServiceInfo.CAPABILITY_CAN_RETRIEVE_WINDOW_CONTENT != 0)
            .put("reportsViewIds", info.flags and AccessibilityServiceInfo.FLAG_REPORT_VIEW_IDS != 0)
            .put("retrievesInteractiveWindows", info.flags and AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS != 0)
            .put("packageNames", info.packageNames?.let { names -> JSONArray(names.take(16).map { it.take(256) }) } ?: JSONObject.NULL)
    }

    private fun windowMetadata(): JSONObject = runCatching {
        val windows = service.windows
        try {
            JSONObject().put("count", windows.size).put("truncated", windows.size > 8).put("items", JSONArray(windows.take(8).map {
                val bounds = Rect()
                it.getBoundsInScreen(bounds)
                JSONObject().put("id", it.id).put("type", it.type).put("displayId", it.displayId)
                    .put("layer", it.layer).put("active", it.isActive).put("focused", it.isFocused)
                    .put("bounds", boundsJson(bounds))
            }))
        } finally { windows.forEach(::releaseCameraWindow) }
    }.getOrElse { JSONObject().put("error", it.javaClass.simpleName) }
}

/** Independent read-only assessment, explicitly separate from the adapter's last readiness result. */
internal object CameraDiagnosticSnapshot {
    const val MAX_NODES = 256
    const val MAX_DEPTH = 20
    const val MAX_DESCRIPTION_CHARS = 96
    private const val MAX_QUERY_MATCHES = 8
    private const val MAX_ACTIONS = 16
    private const val TIME_BUDGET_MS = 350L

    private data class PendingNode(val node: AccessibilityNodeInfo, val path: String, val depth: Int, val owned: Boolean)

    private class TreeScan(root: AccessibilityNodeInfo, val expectedPackage: String, val ids: Set<String>) {
        val windowId = root.windowId
        val nodes = JSONArray()
        val pending = ArrayDeque<PendingNode>().apply { add(PendingNode(root, "0", 0, owned = false)) }
        var inspected = 0
        var nullIds = 0
        var foreignNodes = 0
        var depthLimited = false
        var droppedChildren = 0
        var missingChildren = 0
        var readErrors = 0
        val truncated: Boolean get() {
            val limited = pending.isNotEmpty() || depthLimited || droppedChildren > 0
            return limited || missingChildren > 0 || readErrors > 0
        }
    }

    fun capture(root: AccessibilityNodeInfo?, expectedPackage: String, foreground: String?, adapterReady: Boolean): JSONObject {
        val started = SystemClock.uptimeMillis()
        val result = JSONObject().put("capturedAtMillis", System.currentTimeMillis())
            .put("assessment", "independent_read_only_snapshot").bounded("foregroundPackage", foreground)
            .put("adapterReadyAtCapture", adapterReady)
            .put("limits", JSONObject().put("maxTreeNodes", MAX_NODES).put("maxDepth", MAX_DEPTH)
                .put("maxLookupMatchesPerId", MAX_QUERY_MATCHES).put("maxParentDepth", 3)
                .put("timeBudgetMillis", TIME_BUDGET_MS).put("maxDescriptionChars", MAX_DESCRIPTION_CHARS))
        try {
            val reason = rootReason(root, expectedPackage, foreground)
            result.put("reason", reason)
            if (root == null) return result
            result.put("root", JSONObject().bounded("packageName", root.packageName).put("windowId", root.windowId))
            if (reason != "camera_root_available") return result
            val ids = CameraShutterAdapters.ids(expectedPackage) ?: emptySet()
            result.put("knownIdLookups", lookupNodes(root, expectedPackage, ids, started))
            result.put("tree", scanTree(root, expectedPackage, ids, started))
            return result
        } finally {
            root?.let(::releaseCameraNode)
            result.put("elapsedMillis", SystemClock.uptimeMillis() - started)
        }
    }

    private fun rootReason(root: AccessibilityNodeInfo?, expectedPackage: String, foreground: String?): String = when {
        foreground != expectedPackage -> "foreground_mismatch"
        root == null -> "root_missing"
        root.packageName?.toString() != expectedPackage -> "root_package_mismatch"
        root.windowId < 0 -> "root_window_invalid"
        else -> "camera_root_available"
    }

    private fun lookupNodes(root: AccessibilityNodeInfo, expectedPackage: String, ids: Set<String>, started: Long): JSONArray {
        val lookups = JSONArray()
        for (id in ids) {
            if (budgetExpired(started)) {
                lookups.put(JSONObject().put("query", id).put("reason", "time_budget_exceeded"))
                continue
            }
            val row = JSONObject().put("query", id)
            runCatching {
                val matches = root.findAccessibilityNodeInfosByViewId(id)
                try {
                    row.put("count", matches.size).put("truncated", matches.size > MAX_QUERY_MATCHES)
                    val nodes = JSONArray()
                    for (node in matches.take(MAX_QUERY_MATCHES)) {
                        if (budgetExpired(started)) { row.put("truncated", true); break }
                        nodes.put(knownNode(node, expectedPackage, root.windowId, ids)
                            .put("parents", parentNodes(node, expectedPackage, started)))
                    }
                    row.put("nodes", nodes)
                } finally { matches.forEach(::releaseCameraNode) }
            }.onFailure { row.put("error", it.javaClass.simpleName) }
            lookups.put(row)
        }
        return lookups
    }

    private fun parentNodes(node: AccessibilityNodeInfo, expectedPackage: String, started: Long): JSONArray {
        val result = JSONArray()
        if (budgetExpired(started)) return result
        var parent = node.parent
        repeat(3) {
            val current = parent ?: return result
            parent = null
            try {
                if (budgetExpired(started) || current.packageName?.toString() != expectedPackage) return result
                result.put(nodeSummary(current, expectedPackage, known = false))
                if (it < 2 && !budgetExpired(started)) parent = current.parent
            } finally { releaseCameraNode(current) }
        }
        return result
    }

    private fun scanTree(root: AccessibilityNodeInfo, expectedPackage: String, ids: Set<String>, started: Long): JSONObject {
        val scan = TreeScan(root, expectedPackage, ids)
        try {
            while (scan.pending.isNotEmpty() && scan.inspected < MAX_NODES && !budgetExpired(started)) {
                val next = scan.pending.removeFirst()
                scan.inspected++
                try {
                    inspectTreeNode(next, scan, started)
                } catch (expected: RuntimeException) {
                    scan.readErrors++
                    scan.nodes.put(JSONObject().put("path", next.path).put("error", expected.javaClass.simpleName))
                } finally { if (next.owned) releaseCameraNode(next.node) }
            }
            return JSONObject().put("nodes", scan.nodes).put("inspectedCount", scan.inspected).put("nullIdCount", scan.nullIds)
                .put("foreignNodesSkipped", scan.foreignNodes).put("readErrors", scan.readErrors).put("depthLimitReached", scan.depthLimited)
                .put("nodeLimitReached", scan.droppedChildren > 0).put("droppedChildren", scan.droppedChildren)
                .put("missingChildren", scan.missingChildren).put("timeLimitReached", budgetExpired(started)).put("truncated", scan.truncated)
        } finally { scan.pending.filter { it.owned }.forEach { releaseCameraNode(it.node) } }
    }

    private fun inspectTreeNode(next: PendingNode, scan: TreeScan, started: Long) {
        val nodePackage = next.node.packageName?.toString()
        if (nodePackage != null && nodePackage != scan.expectedPackage) { scan.foreignNodes++; return }
        val known = next.node.viewIdResourceName in scan.ids
        val row = nodeSummary(next.node, scan.expectedPackage, known).put("path", next.path).put("depth", next.depth)
        if (next.node.viewIdResourceName == null) scan.nullIds++
        if (known) row.put("shutterAssessment", knownNode(next.node, scan.expectedPackage, scan.windowId, scan.ids))
        scan.nodes.put(row)
        if (next.depth >= MAX_DEPTH) scan.depthLimited = scan.depthLimited || next.node.childCount > 0
        else enqueueChildren(next, scan, started)
    }

    private fun enqueueChildren(parent: PendingNode, scan: TreeScan, started: Long) {
        val childCount = parent.node.childCount
        val count = minOf(childCount, MAX_NODES - scan.inspected - scan.pending.size)
        scan.droppedChildren += childCount - count
        for (index in 0 until count) {
            if (budgetExpired(started)) { scan.missingChildren += count - index; break }
            val child = parent.node.getChild(index)
            if (child == null) scan.missingChildren++
            else scan.pending.addLast(PendingNode(child, "${parent.path}.$index", parent.depth + 1, owned = true))
        }
    }

    private fun knownNode(node: AccessibilityNodeInfo, expectedPackage: String, windowId: Int, ids: Set<String>): JSONObject {
        val before = nodeSummary(node, expectedPackage, known = true)
        val rejected = rejectionReasons(node, expectedPackage, windowId, ids)
        before.put("rejections", JSONArray(rejected))
        if (rejected.isEmpty()) {
            val refreshed = node.refresh()
            before.put("refreshSucceeded", refreshed)
            if (refreshed) before.put("afterRefresh", nodeSummary(node, expectedPackage, known = true)
                .put("rejections", JSONArray(rejectionReasons(node, expectedPackage, windowId, ids))))
        }
        return before
    }

    private fun rejectionReasons(node: AccessibilityNodeInfo, expectedPackage: String, windowId: Int, ids: Set<String>): List<String> = buildList {
        if (node.packageName?.toString() != expectedPackage) add("node_package_mismatch")
        if (node.windowId != windowId) add("node_window_mismatch")
        if (node.viewIdResourceName !in ids) add("unrecognized_resource_id")
        if (!node.isVisibleToUser) add("not_visible")
        if (!node.isEnabled) add("disabled")
        if (!supportsClick(node)) add("no_click_action")
    }

    private fun nodeSummary(node: AccessibilityNodeInfo, expectedPackage: String, known: Boolean): JSONObject {
        val bounds = Rect()
        node.getBoundsInScreen(bounds)
        val sensitive = Build.VERSION.SDK_INT >= 34 && node.isAccessibilityDataSensitive
        val actions = node.actionList
        val result = JSONObject().bounded("packageName", node.packageName).bounded("resourceId", node.viewIdResourceName)
            .bounded("className", node.className).put("windowId", node.windowId).put("visible", node.isVisibleToUser)
            .put("enabled", node.isEnabled).put("clickable", node.isClickable).put("supportsClick", supportsClick(node))
            .put("password", node.isPassword).put("dataSensitive", sensitive).put("bounds", boundsJson(bounds))
            .put("actionIds", JSONArray(actions.take(MAX_ACTIONS).map { it.id })).put("actionsTruncated", actions.size > MAX_ACTIONS)
        val control = known || node.isClickable || supportsClick(node)
        val safeDescription = !node.isPassword && !sensitive && node.packageName?.toString() == expectedPackage
        if (control && safeDescription) {
            result.bounded("contentDescription", node.contentDescription, MAX_DESCRIPTION_CHARS)
        }
        return result
    }

    private fun supportsClick(node: AccessibilityNodeInfo): Boolean = node.actionList.any { it.id == AccessibilityNodeInfo.ACTION_CLICK }
    private fun budgetExpired(started: Long): Boolean = SystemClock.uptimeMillis() - started >= TIME_BUDGET_MS
}

private fun JSONObject.bounded(name: String, value: CharSequence?, limit: Int = 256): JSONObject =
    put(name, value?.take(limit)?.toString() ?: JSONObject.NULL)

private fun boundsJson(bounds: Rect): JSONArray = JSONArray(listOf(bounds.left, bounds.top, bounds.right, bounds.bottom))

@Suppress("DEPRECATION")
private fun releaseCameraNode(node: AccessibilityNodeInfo) { node.recycle() }

@Suppress("DEPRECATION")
private fun releaseCameraWindow(window: AccessibilityWindowInfo) { window.recycle() }
