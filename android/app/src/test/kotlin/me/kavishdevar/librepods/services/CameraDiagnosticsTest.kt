/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.services

import android.app.Application
import android.os.Looper
import java.time.Duration
import org.json.JSONObject
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [35], application = Application::class)
@LooperMode(LooperMode.Mode.PAUSED)
class CameraDiagnosticsTest {
    private val camera = CameraShutterAdapters.PIXEL_CAMERA_PACKAGE
    private class Source : CameraDiagnosticSource {
        var calls = 0
        var payload = ""
        var duringSnapshot: () -> Unit = {}
        override fun metadata(expectedPackage: String): JSONObject = JSONObject().put("camera", expectedPackage)
        override fun snapshot(expectedPackage: String): JSONObject {
            calls++
            duringSnapshot()
            return JSONObject().put("payload", payload)
        }
    }
    private fun advance(millis: Long) { shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(millis)) }

    @Test fun explicitCaptureWaitsForCameraAndCollectsOnlyFourSpacedSamples() {
        val source = Source()
        val capture = CameraDiagnostics(source, { true })
        assertTrue(capture.start(camera))
        capture.onForeground("unrelated.app")
        advance(4_000)
        assertEquals(0, source.calls)
        capture.onForeground(camera)
        advance(999)
        assertEquals(0, source.calls)
        advance(1)
        assertEquals(1, source.calls)
        advance(6_000)
        assertEquals(4, source.calls)
        assertFalse(capture.state.value.capturing)
        assertEquals(4, capture.state.value.sampleCount)
        val report = capture.state.value.report!!
        capture.onForeground("me.kavishdevar.librepods")
        advance(30_000)
        assertSame(report, capture.state.value.report)
        assertEquals(4, source.calls)
    }

    @Test fun cameraNeverOpeningTimesOutWithoutInspectingOtherApps() {
        val source = Source()
        val capture = CameraDiagnostics(source, { true })
        capture.start(camera)
        capture.onForeground("unrelated.app")
        advance(30_000)
        assertEquals(0, source.calls)
        assertEquals("timeout", capture.state.value.report?.finishReason)
        assertEquals(0, JSONObject(capture.state.value.report!!.json).getJSONArray("samples").length())
    }

    @Test fun leavingCameraSkipsFurtherSnapshotsAndExplicitStopRetainsTheCompletedSample() {
        val source = Source()
        val capture = CameraDiagnostics(source, { true })
        capture.start(camera)
        capture.onForeground(camera)
        advance(1_000)
        capture.onForeground("unrelated.app")
        advance(2_000)
        assertEquals(1, source.calls)
        capture.stop("service_disconnected")
        advance(30_000)
        assertEquals(1, source.calls)
        assertEquals(1, capture.state.value.sampleCount)
        assertEquals("service_disconnected", capture.state.value.report?.finishReason)
    }

    @Test fun clearCancelsOldCallbacksAndAnOldSnapshotCannotRepublish() {
        val source = Source()
        val capture = CameraDiagnostics(source, { true })
        capture.start(camera)
        capture.onForeground(camera)
        source.duringSnapshot = capture::clear
        advance(30_000)
        assertEquals(1, source.calls)
        assertEquals(CameraDiagnosticsState(), capture.state.value)
    }

    @Test fun serviceReplacementCannotPublishQueuedSamples() {
        val source = Source()
        var current = true
        val capture = CameraDiagnostics(source, { current })
        capture.start(camera)
        capture.onForeground(camera)
        current = false
        advance(30_000)
        assertEquals(0, source.calls)
        assertNull(capture.state.value.report)
        capture.clear()
    }

    @Test fun reportSizeIsBoundedEvenWhenStoppingAddsALongerReasonAtTheExactLimit() {
        val source = Source()
        val capture = CameraDiagnostics(source, { true })
        capture.start(camera)
        capture.onForeground(camera)
        advance(1_000)
        capture.stop("completed")
        val emptySize = capture.state.value.report!!.json.toByteArray(Charsets.UTF_8).size
        source.payload = "x".repeat(CameraDiagnostics.MAX_REPORT_BYTES - emptySize)
        capture.start(camera)
        advance(1_000)
        assertEquals(1, capture.state.value.sampleCount)
        capture.stop("service_disconnected")
        val report = capture.state.value.report!!
        assertTrue(report.json.toByteArray(Charsets.UTF_8).size <= CameraDiagnostics.MAX_REPORT_BYTES)
        assertEquals("service_disconnected", report.finishReason)
        assertEquals(0, capture.state.value.sampleCount)
        assertEquals(1, JSONObject(report.json).getInt("samplesDroppedForSize"))
    }

    @Test fun unsupportedCameraCannotArmACapture() {
        val source = Source()
        val capture = CameraDiagnostics(source, { true })
        assertFalse(capture.start("unsupported.camera"))
        assertEquals(CameraDiagnosticsState(), capture.state.value)
        assertEquals(0, source.calls)
    }
}
