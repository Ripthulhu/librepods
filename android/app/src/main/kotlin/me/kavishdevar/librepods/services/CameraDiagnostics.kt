/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.os.Handler
import android.os.Looper
import androidx.annotation.MainThread
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import org.json.JSONArray
import org.json.JSONObject

internal data class CameraDiagnosticReport(val capturedAtMillis: Long, val finishReason: String, val json: String)

internal data class CameraDiagnosticsState(
    val capturing: Boolean = false,
    val sampleCount: Int = 0,
    val report: CameraDiagnosticReport? = null,
)

internal interface CameraDiagnosticSource {
    fun metadata(expectedPackage: String): JSONObject
    fun snapshot(expectedPackage: String): JSONObject
}

/** An explicit, bounded capture. All access and callbacks remain on the service's main thread. */
internal class CameraDiagnostics(
    private val source: CameraDiagnosticSource,
    private val isCurrent: () -> Boolean,
    private val onState: (CameraDiagnosticsState) -> Unit = {},
    private val handler: Handler = Handler(Looper.getMainLooper()),
) {
    companion object {
        const val MAX_REPORT_BYTES = 256 * 1024
        private const val MAX_METADATA_BYTES = 16 * 1024
        private const val CAPTURE_TIMEOUT_MS = 30_000L
        private val SAMPLE_DELAYS_MS = listOf(1_000L, 3_000L, 5_000L, 7_000L)
    }

    private class Recording(val packageName: String, val startedAtMillis: Long, val metadata: JSONObject) {
        val samples = mutableListOf<JSONObject>()
        var scheduled = false
        var droppedSamples = 0
    }

    private val _state = MutableStateFlow(CameraDiagnosticsState())
    val state: StateFlow<CameraDiagnosticsState> = _state.asStateFlow()
    private val callbacks = mutableListOf<Runnable>()
    private var generation = 0L
    private var foregroundPackage: String? = null
    private var recording: Recording? = null

    @MainThread
    fun start(expectedPackage: String): Boolean {
        if (!onMainThread() || !isCurrent() || expectedPackage !in CameraShutterAdapters.packages) return false
        cancelCallbacks()
        val token = ++generation
        recording = null
        publish(CameraDiagnosticsState(capturing = true))
        val metadata = runCatching { source.metadata(expectedPackage) }.getOrElse {
            JSONObject().put("metadataError", it.javaClass.simpleName)
        }
        if (generation != token || !isCurrent()) return false
        val boundedMetadata = if (metadata.toString().toByteArray(Charsets.UTF_8).size <= MAX_METADATA_BYTES) metadata
            else JSONObject().put("metadataError", "metadata_limit_exceeded")
        recording = Recording(expectedPackage, System.currentTimeMillis(), boundedMetadata)
        post(token, CAPTURE_TIMEOUT_MS) { finish("timeout") }
        onForeground(foregroundPackage)
        return true
    }

    @MainThread
    fun onForeground(packageName: String?) {
        if (!onMainThread()) return
        foregroundPackage = packageName
        val capture = recording ?: return
        if (capture.scheduled || packageName != capture.packageName || !isCurrent()) return
        capture.scheduled = true
        val token = generation
        SAMPLE_DELAYS_MS.forEachIndexed { index, delay ->
            post(token, delay) {
                sample(capture, token)
                if (index == SAMPLE_DELAYS_MS.lastIndex && recording === capture) finish("completed")
            }
        }
    }

    @MainThread
    fun stop(reason: String = "stopped") {
        if (!onMainThread()) return
        if (recording != null) finish(reason)
        else { generation++; cancelCallbacks() }
    }

    @MainThread
    fun clear() {
        if (!onMainThread()) return
        generation++
        cancelCallbacks()
        recording = null
        publish(CameraDiagnosticsState())
    }

    private fun sample(capture: Recording, token: Long) {
        if (foregroundPackage != capture.packageName) return
        val snapshot = runCatching { source.snapshot(capture.packageName) }.getOrElse {
            JSONObject().put("reason", "snapshot_error").put("error", it.javaClass.simpleName)
        }
        // A service replacement or an explicit clear must never publish an old capture.
        if (generation != token || recording !== capture || !isCurrent()) return
        capture.samples += snapshot
        if (reportJson(capture, "completed").toByteArray(Charsets.UTF_8).size > MAX_REPORT_BYTES) {
            capture.samples.removeAt(capture.samples.lastIndex)
            capture.droppedSamples++
            finish("report_limit_reached")
        } else publish(CameraDiagnosticsState(capturing = true, sampleCount = capture.samples.size))
    }

    private fun finish(reason: String) {
        val capture = recording ?: return
        generation++
        cancelCallbacks()
        recording = null
        val boundedReason = reason.take(64)
        var json = reportJson(capture, boundedReason)
        while (json.toByteArray(Charsets.UTF_8).size > MAX_REPORT_BYTES && capture.samples.isNotEmpty()) {
            capture.samples.removeAt(capture.samples.lastIndex)
            capture.droppedSamples++
            json = reportJson(capture, boundedReason)
        }
        check(json.toByteArray(Charsets.UTF_8).size <= MAX_REPORT_BYTES)
        publish(CameraDiagnosticsState(sampleCount = capture.samples.size,
            report = CameraDiagnosticReport(System.currentTimeMillis(), boundedReason, json)))
    }

    private fun reportJson(capture: Recording, reason: String): String = JSONObject()
        .put("schemaVersion", 1).put("type", "librepods-camera-diagnostics")
        .put("startedAtMillis", capture.startedAtMillis).put("cameraPackage", capture.packageName)
        .put("finishReason", reason).put("metadata", capture.metadata)
        .put("samplesDroppedForSize", capture.droppedSamples)
        .put("limits", JSONObject().put("timeoutMs", CAPTURE_TIMEOUT_MS).put("maxSamples", SAMPLE_DELAYS_MS.size)
            .put("maxReportBytes", MAX_REPORT_BYTES))
        .put("samples", JSONArray(capture.samples)).toString()

    private fun post(token: Long, delay: Long, operation: () -> Unit) {
        lateinit var callback: Runnable
        callback = Runnable {
            callbacks.remove(callback)
            if (generation == token && isCurrent()) operation()
        }
        callbacks += callback
        handler.postDelayed(callback, delay)
    }

    private fun cancelCallbacks() { callbacks.forEach(handler::removeCallbacks); callbacks.clear() }
    private fun publish(next: CameraDiagnosticsState) { _state.value = next; onState(next) }
    private fun onMainThread(): Boolean = Looper.myLooper() == Looper.getMainLooper()
}
