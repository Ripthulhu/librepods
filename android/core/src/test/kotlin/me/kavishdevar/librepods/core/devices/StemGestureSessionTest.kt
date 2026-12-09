package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemCameraAction
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType
import org.junit.Assert.*
import org.junit.Test

class StemGestureSessionTest {
    private val socket = Any()
    private val local = StemGestureContext(localAudioRoute = true)
    private val choice = AppleSettings(leftSinglePressAction = StemAction.DO_NOTHING,
        leftLongPressAction = StemAction.DIGITAL_ASSISTANT)
    private val writes = mutableListOf<Int>()
    private val write: (Int) -> Boolean = { writes += it; true }

    @Test fun initializationCanClearDelegationBeforeEligibilityArrives() {
        val owner = StemGestureSession<Any>()
        assertTrue(owner.configure(socket, 1, choice, write))
        assertEquals(listOf(0), writes)
        assertNull(owner.action(socket, 1, StemPressType.LONG_PRESS, StemPressBud.LEFT))
        assertTrue(owner.updateContext(socket, 1, local, choice, write))
        assertEquals(listOf(0, 15), writes)
        assertEquals(15, owner.state.requestedMask)
        assertEquals(StemAction.DIGITAL_ASSISTANT, owner.action(socket, 1, StemPressType.LONG_PRESS, StemPressBud.LEFT))
    }

    @Test fun preInitializationContextCannotSendOrResolveAnAction() {
        val owner = StemGestureSession<Any>()
        assertTrue(owner.updateContext(socket, 1, local, choice, write))
        assertTrue(writes.isEmpty())
        assertNull(owner.state.requestedMask)
        assertNull(owner.action(socket, 1, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertTrue(owner.configure(socket, 1, choice, write))
        assertEquals(listOf(15), writes)
    }

    @Test fun cameraOverrideUsesLatestSettingsWhenItEndsAndRetainsOtherOwners() {
        val owner = StemGestureSession<Any>()
        val camera = local.copy(foregroundCameraPackage = "example.camera")
        val original = AppleSettings(leftLongPressAction = StemAction.DIGITAL_ASSISTANT,
            cameraAction = StemCameraAction.SINGLE, cameraPackage = "example.camera")
        owner.updateContext(socket, 1, camera, original, write)
        owner.configure(socket, 1, original, write)
        val changed = original.copy(leftSinglePressAction = StemAction.DO_NOTHING,
            rightDoublePressAction = StemAction.PREVIOUS_TRACK)
        assertTrue(owner.updateSettings(socket, 1, changed, write))
        assertEquals(listOf(15), writes)
        assertEquals(StemAction.CAMERA_SHUTTER, owner.action(socket, 1, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertEquals(StemAction.PREVIOUS_TRACK, owner.action(socket, 1, StemPressType.DOUBLE_PRESS, StemPressBud.RIGHT))
        assertTrue(owner.updateContext(socket, 1, local, changed, write))
        assertEquals(listOf(15), writes)
        assertFalse(owner.state.cameraActive)
        assertEquals(StemAction.DO_NOTHING, owner.action(socket, 1, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertEquals(StemAction.DIGITAL_ASSISTANT, owner.action(socket, 1, StemPressType.LONG_PRESS, StemPressBud.LEFT))
    }

    @Test fun suspensionWritesZeroAndFailureCannotKeepExecutingTheOldHostPolicy() {
        val owner = StemGestureSession<Any>()
        owner.updateContext(socket, 1, local, choice, write)
        owner.configure(socket, 1, choice, write)
        assertFalse(owner.updateContext(socket, 1, local.copy(callActive = true), choice) { false })
        assertNull(owner.state.requestedMask)
        assertEquals(0, owner.state.desiredMask)
        assertNull(owner.action(socket, 1, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertTrue(owner.updateContext(socket, 1, local.copy(callActive = true), choice, write))
        assertEquals(listOf(15, 0), writes)
        assertTrue(owner.updateContext(socket, 1, local, choice, write))
        assertEquals(listOf(15, 0, 15), writes)
        assertTrue(owner.updateContext(socket, 1, local.copy(localAudioRoute = false), choice, write))
        assertEquals(listOf(15, 0, 15, 0), writes)
        assertNull(owner.action(socket, 1, StemPressType.LONG_PRESS, StemPressBud.LEFT))
    }

    @Test fun reconnectAndSameSocketNewSessionRetireEveryOldEventAndRequireFreshContext() {
        val owner = StemGestureSession<Any>()
        owner.updateContext(socket, 1, local, choice, write)
        owner.configure(socket, 1, choice, write)
        assertTrue(owner.configure(socket, 2, choice, write))
        assertEquals(listOf(15, 0), writes)
        assertNull(owner.action(socket, 1, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertNull(owner.action(socket, 2, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        owner.updateContext(socket, 2, local, choice, write)
        assertEquals(StemAction.DO_NOTHING, owner.action(socket, 2, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        val replacement = Any()
        owner.updateContext(replacement, 3, local, choice, write)
        owner.configure(replacement, 3, choice, write)
        assertFalse(owner.retire(socket))
        assertNull(owner.action(socket, 2, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertEquals(StemAction.DO_NOTHING, owner.action(replacement, 3, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertTrue(owner.retire(replacement))
        assertNull(owner.state.requestedMask)
        assertNull(owner.action(replacement, 3, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
    }

    @Test fun retirementInsideAWriteCannotPublishItsCompletionOrReviveActions() {
        val owner = StemGestureSession<Any>()
        owner.updateContext(socket, 1, local, choice, write)
        assertFalse(owner.configure(socket, 1, choice) { owner.retire(socket); true })
        assertNull(owner.state.requestedMask)
        assertNull(owner.action(socket, 1, StemPressType.LONG_PRESS, StemPressBud.LEFT))
        assertFalse(owner.updateSettings(socket, 1, choice, write))
    }

    @Test fun retiredWriteCompletionCannotReplaceTheNextSessionsExecutionPolicy() {
        val owner = StemGestureSession<Any>()
        owner.updateContext(socket, 1, local, choice, write)
        owner.configure(socket, 1, choice, write)
        val replacement = Any()
        val nextChoice = choice.copy(leftSinglePressAction = StemAction.DIGITAL_ASSISTANT)
        assertFalse(owner.updateContext(socket, 1, local.copy(callActive = true), choice) { mask ->
            assertEquals(0, mask)
            assertNull(owner.action(socket, 1, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
            owner.retire(socket)
            owner.updateContext(replacement, 2, local, nextChoice, write)
            assertTrue(owner.configure(replacement, 2, nextChoice, write))
            true
        })
        assertNull(owner.action(socket, 1, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertEquals(15, owner.state.requestedMask)
        assertEquals(StemAction.DIGITAL_ASSISTANT,
            owner.action(replacement, 2, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
        assertTrue(owner.retire(replacement))
        assertNull(owner.action(replacement, 2, StemPressType.SINGLE_PRESS, StemPressBud.LEFT))
    }
}
