/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import android.content.Intent
import android.net.Uri
import android.os.Looper
import androidx.activity.compose.LocalActivityResultRegistryOwner
import androidx.activity.result.ActivityResultRegistry
import androidx.activity.result.ActivityResultRegistryOwner
import androidx.activity.result.contract.ActivityResultContract
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Column
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.assertIsEnabled
import androidx.compose.ui.test.assertIsNotEnabled
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.core.app.ActivityOptionsCompat
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleOwner
import androidx.lifecycle.LifecycleRegistry
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.flow.MutableStateFlow
import me.kavishdevar.librepods.BuildConfig
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.findMyServiceTarget
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], application = Application::class, qualifiers = "en-w360dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class FindMyRegistrationCheckTest {
    @get:Rule val compose = createComposeRule()

    private val picker = object : ActivityResultRegistry(), ActivityResultRegistryOwner {
        override val activityResultRegistry get() = this
        var code = -1
        override fun <I, O> onLaunch(requestCode: Int, contract: ActivityResultContract<I, O>, input: I,
            options: ActivityOptionsCompat?) {
            check(contract is ActivityResultContracts.OpenDocument)
            val formats = (input as Array<*>).toList()
            val expected = if (BuildConfig.FIND_MY_RUST) listOf("application/json", "application/x-protobuf")
                else listOf("application/json")
            assertEquals(expected, formats)
            code = requestCode
        }
    }

    private val info = AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3064",
        version1 = "9B47", leftSerialNumber = "TESTLEFT1", rightSerialNumber = "TESTRIGHT1", serialNumber = "TESTCASE1")
    private val state = mutableStateOf(AppleState(controlSession = 1, liveFirmwareMetadata = info))
    private val connected = mutableStateOf(true)
    private val uri = Uri.parse("content://reports/PRIVATE")
    private val reads = AtomicInteger()
    private val button get() = compose.onNodeWithText("Compare saved report")
    private val browser get() = compose.onNodeWithText("Find AirPods on iCloud.com")
    private val live get() = compose.onNodeWithText("Compare with Find My")
    private val owner = object : LifecycleOwner {
        override val lifecycle = LifecycleRegistry.createUnsafe(this).apply { currentState = Lifecycle.State.RESUMED }
    }

    private class Session : FindMyOwner {
        override val changes = MutableStateFlow(1L)
        override fun generation() = changes.value
        val requests = AtomicInteger()
        var response: () -> ByteArray? = { requireNotNull(javaClass.getResourceAsStream("/findmy/owner.json")).use { it.readBytes() } }

        override fun metadata(generation: Long, serials: ByteArray): ByteArray? {
            assertEquals(changes.value, generation)
            assertEquals("TESTLEFT1\nTESTRIGHT1\nTESTCASE1", serials.decodeToString())
            requests.incrementAndGet()
            return response()
        }
    }

    private fun open(full: Boolean = false, session: FindMyOwner = RustpushRecords) {
        val resolver = ApplicationProvider.getApplicationContext<Application>().contentResolver
        shadowOf(resolver).registerInputStreamSupplier(uri) {
            reads.incrementAndGet()
            check(Looper.myLooper() != Looper.getMainLooper())
            if (full) requireNotNull(javaClass.getResourceAsStream("/findmy/owner.json"))
            else """{"format":"librepods.findmy.v1",
                "group":{"recordName":"a9e85d57-fbcb-42f0-b524-2f2c678324f5","beaconMap":[
                    {"partId":0,"serial":"TESTLEFT1","state":"paired","member":"7f6bfd25-0602-49e7-9cdb-bb32a6bf2be1"}]},
                "members":[{"recordName":"7f6bfd25-0602-49e7-9cdb-bb32a6bf2be1",
                    "groupIdentifier":"a9e85d57-fbcb-42f0-b524-2f2c678324f5"}]}""".byteInputStream()
        }
        compose.setContent {
            CompositionLocalProvider(LocalActivityResultRegistryOwner provides picker, LocalLifecycleOwner provides owner) {
                LibrePodsTheme(designSystem = DesignSystem.Apple) {
                    Column { FindMyRegistrationCheck(requireNotNull(state.value.findMyServiceTarget), connected.value, session) }
                }
            }
        }
    }

    private fun waitFor(text: String) {
        compose.waitUntil(5_000) {
            compose.onAllNodesWithText(text, substring = true).fetchSemanticsNodes().isNotEmpty()
        }
    }

    @Test fun onlyExplicitComparisonReadsTheReportAndResultsRetireOnDisconnect() {
        open()
        live.assertDoesNotExist()
        compose.runOnIdle { assertEquals(-1, picker.code) }
        button.performClick().assertIsNotEnabled()
        compose.runOnIdle { picker.dispatchResult(picker.code, uri) }
        waitFor("Left · Match")
        compose.onNodeWithText("Right · Missing information").assertIsDisplayed()
        compose.onNodeWithText("Case · Missing information").assertIsDisplayed()
        compose.onNodeWithText("prove Apple Account ownership", substring = true).assertIsDisplayed()
        for (privateText in listOf("TESTLEFT1", "PRIVATE", "7f6bfd25", "All three records match")) {
            compose.onNodeWithText(privateText, substring = true).assertDoesNotExist()
        }
        compose.runOnIdle { connected.value = false }
        compose.onNodeWithText("Left · Match").assertDoesNotExist()
        compose.runOnIdle { connected.value = true }
        button.assertIsEnabled()
        compose.onNodeWithText("Left · Match").assertDoesNotExist()
        assertEquals(1, reads.get())
    }

    @Test fun liveReadUsesTheCurrentPairWithoutAFileAndRetiresOnSessionChange() {
        val session = Session()
        val response = session.response
        session.response = {
            check(Looper.myLooper() != Looper.getMainLooper())
            response()
        }
        open(session = session)
        waitFor("Compare with Find My")
        assertEquals(0, session.requests.get())
        live.performClick()
        waitFor("All three records match")
        assertEquals(1, session.requests.get())
        assertEquals(-1, picker.code)
        assertEquals(0, reads.get())
        compose.onNodeWithText("TESTLEFT1", substring = true).assertDoesNotExist()
        compose.runOnIdle { session.changes.value = 0L }
        compose.waitUntil(5_000) {
            compose.onAllNodesWithText("Compare with Find My").fetchSemanticsNodes().isEmpty()
        }
        compose.onNodeWithText("Left · Match").assertDoesNotExist()
        button.assertIsEnabled()
    }

    @Test fun noGroupAndUnavailableAreSeparateAndNeverReuseAnEarlierReport() {
        val session = Session()
        open(full = true, session = session)
        waitFor("Compare with Find My")
        button.performClick()
        compose.runOnIdle { picker.dispatchResult(picker.code, uri) }
        waitFor("All three records match")
        session.response = { byteArrayOf() }
        live.performClick()
        waitFor("Couldn’t verify one Find My group")
        compose.onNodeWithText("Left · Match").assertDoesNotExist()
        session.response = { null }
        live.performClick()
        waitFor("Couldn’t complete the Find My check")
        assertEquals(2, session.requests.get())
        assertEquals(1, reads.get())
    }

    @Test fun aLockedCaseIsAWarnedPartAndNeverACompleteRegistration() {
        val session = Session()
        session.response = {
            """{"format":"librepods.findmy.v1",
                "group":{"recordName":"a9e85d57-fbcb-42f0-b524-2f2c678324f5","beaconMap":[
                {"serial":"TESTCASE1","state":"locked"},
                {"serial":"TESTLEFT1","state":"unpaired","partId":0},
                {"serial":"TESTRIGHT1","state":"unknown"}]},
                "members":[]}""".encodeToByteArray()
        }
        open(session = session)
        waitFor("Compare with Find My")
        live.performClick()
        waitFor("Case · Locked")
        compose.onNodeWithText("All three records match", substring = true).assertDoesNotExist()
        compose.onNodeWithText("Your AirPods may still be registered", substring = true).assertDoesNotExist()
    }

    @Test fun cancelRetiresAnInFlightOwnerRead() {
        val session = Session()
        val release = CountDownLatch(1)
        val response = session.response
        val returned = CountDownLatch(1)
        session.response = {
            check(release.await(5, TimeUnit.SECONDS))
            response().also { returned.countDown() }
        }
        open(session = session)
        waitFor("Compare with Find My")
        try {
            live.performClick()
            compose.waitUntil(5_000) { session.requests.get() == 1 }
            button.assertIsNotEnabled()
            compose.onNodeWithText("Cancel comparison").performClick()
            button.assertIsEnabled()
        } finally {
            release.countDown()
        }
        compose.waitUntil(5_000) { returned.count == 0L }
        compose.onNodeWithText("Left · Match").assertDoesNotExist()
    }

    @Test fun staleGenerationAndIncompleteSerialsNeverEscapeTheOwnerBoundary() {
        val session = Session()
        for (pair in listOf(info.copy(serialNumber = ""), info.copy(leftSerialNumber = "LEFT\nOTHER"),
            info.copy(rightSerialNumber = info.leftSerialNumber))) {
            assertThrows(IllegalArgumentException::class.java) { session.compareCurrent(1L, pair) }
        }
        assertThrows(IllegalArgumentException::class.java) { session.compareCurrent(2L, info) }
        assertEquals(0, session.requests.get())
        val bytes = requireNotNull(session.response())
        session.response = { session.changes.value = 2L; bytes }
        assertThrows(IllegalStateException::class.java) { session.compareCurrent(1L, info) }
        assertTrue(bytes.all { it == 0.toByte() })
    }

    @Test fun matchingRecordsAndNetworkSettingAreIndependentAndRetireOnReplacement() {
        open(full = true)
        button.performClick()
        compose.runOnIdle { picker.dispatchResult(picker.code, uri) }
        waitFor("All three records match")
        for (role in listOf("Left", "Right", "Case")) {
            compose.onNodeWithText("$role · Match").assertIsDisplayed()
        }
        compose.onNodeWithText("Find My network in report · Off").assertIsDisplayed()
        compose.onNodeWithText("TESTCASE1", substring = true).assertDoesNotExist()
        compose.runOnIdle {
            state.value = state.value.copy(liveFirmwareMetadata = info.copy(rightSerialNumber = "REPLACEMENT"))
        }
        compose.onNodeWithText("All three records match", substring = true).assertDoesNotExist()
        button.performClick()
        compose.runOnIdle { picker.dispatchResult(picker.code, uri) }
        waitFor("Right · Mismatch")
        compose.onNodeWithText("All three records match", substring = true).assertDoesNotExist()
    }

    @Test fun stalePickerCannotLoadAgainstAnotherPrimaryOrControlSession() {
        open()
        for (next in listOf(state.value.copy(stemPrimaryGeneration = 1), state.value.copy(controlSession = 2))) {
            button.performClick()
            val oldCode = compose.runOnIdle {
                state.value = next
                picker.code
            }
            button.assertIsEnabled()
            compose.runOnIdle { picker.dispatchResult(oldCode, uri) }
            button.assertIsEnabled()
        }
        compose.runOnIdle { state.value = AppleState(controlSession = 3, liveFirmwareMetadata =
            AppleMetadata(model = AirPodsModel.AIRPODS_PRO_1, modelNumber = "A2083")) }
        button.assertDoesNotExist()
        assertEquals(0, reads.get())
    }

    @Test fun cancellationAndUntrustedUriAllowRetryWithoutLeakingTheFileName() {
        open()
        button.performClick()
        compose.runOnIdle { picker.dispatchResult<Uri?>(picker.code, null) }
        button.assertIsEnabled().performClick()
        compose.runOnIdle { picker.dispatchResult(picker.code, Uri.parse("file:///PRIVATE")) }
        waitFor("Couldn’t read this file")
        compose.onNodeWithText("PRIVATE", substring = true).assertDoesNotExist()
        button.assertIsEnabled()
        assertEquals(0, reads.get())
    }

    @Test fun browserSignInIsSeparateFromSavedReportsAndNeverReceivesSerials() {
        open(full = true)
        val app = shadowOf(ApplicationProvider.getApplicationContext<Application>())
        compose.onNodeWithText("doesn’t share Find My registrations", substring = true).assertIsDisplayed()
        assertNull(app.nextStartedActivity)
        browser.performClick()
        val intent = requireNotNull(app.nextStartedActivity)
        assertEquals(Intent.ACTION_VIEW, intent.action)
        assertTrue(intent.hasCategory(Intent.CATEGORY_BROWSABLE))
        assertEquals("https://www.icloud.com/find", intent.dataString)
        assertNull(intent.extras)
        assertNull(intent.clipData)
        returnFromBrowser()
        assertEquals(-1, picker.code)
        assertEquals(0, reads.get())
        button.assertIsEnabled()
        compose.onNodeWithText("All three records match", substring = true).assertDoesNotExist()
    }

    @Test fun openingFindDevicesRetiresPreviousMatchesAndReturningNeverReopensTheFile() {
        open(full = true)
        button.performClick()
        browser.assertIsNotEnabled()
        compose.runOnIdle { picker.dispatchResult(picker.code, uri) }
        waitFor("All three records match")
        browser.performClick()
        returnFromBrowser()
        compose.onNodeWithText("All three records match", substring = true).assertDoesNotExist()
        compose.onNodeWithText("Left · Match").assertDoesNotExist()
        assertEquals(1, reads.get())
        button.assertIsEnabled()
    }

    private fun returnFromBrowser() {
        compose.runOnIdle { owner.lifecycle.currentState = Lifecycle.State.CREATED }
        compose.runOnIdle { owner.lifecycle.currentState = Lifecycle.State.RESUMED }
    }
}
