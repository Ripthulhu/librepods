/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import android.content.pm.PackageManager
import androidx.compose.material3.Text
import androidx.compose.runtime.mutableStateOf
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasScrollToIndexAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performScrollToNode
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.flow.MutableStateFlow
import me.kavishdevar.librepods.core.bluetooth.aacp.MticDiagnosticsArchive
import me.kavishdevar.librepods.core.bluetooth.att.FindMyService
import me.kavishdevar.librepods.core.bluetooth.aacp.MticHistoryEntry
import me.kavishdevar.librepods.core.bluetooth.aacp.MticReport
import me.kavishdevar.librepods.core.bluetooth.aacp.MticValues
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.findMyServiceTarget
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LibrePodsTheme
import org.junit.Assert.assertFalse
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode
import org.robolectric.annotation.LooperMode

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], application = Application::class, qualifiers = "en-w360dp-h800dp-mdpi")
@GraphicsMode(GraphicsMode.Mode.LEGACY)
@LooperMode(LooperMode.Mode.PAUSED)
class FindMyReportTest {
    @get:Rule val compose = createComposeRule()

    @Test fun phoneHardwareDoesNotImplyAPairedOrRangingCase() = checkPhoneUwb(true)

    @Test fun reportsRemainAccessibleOnPhonesWithoutUwb() = checkPhoneUwb(false)

    @Test fun serviceCheckIsManualAndDoesNotCarryEvidenceAcrossSessions() {
        val state = mutableStateOf(AppleState(controlSession = 1L, liveFirmwareMetadata =
            AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3064")))
        val calls = mutableListOf<Long>()
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                FindMyServiceCheck(requireNotNull(state.value.findMyServiceTarget), true) {
                    calls += it.session
                    FindMyService.EXPECTED
                }
            }
        }
        compose.runOnIdle { check(calls.isEmpty()) }
        compose.onNodeWithText("Check Find My service").performClick()
        compose.onNodeWithText("All five expected", substring = true).assertIsDisplayed()
        compose.runOnIdle { state.value = state.value.copy(stemPrimaryGeneration = 1) }
        compose.onNodeWithText("All five expected", substring = true).assertDoesNotExist()
        compose.onNodeWithText("Check Find My service").performClick()
        compose.onNodeWithText("All five expected", substring = true).assertIsDisplayed()
        compose.runOnIdle { state.value = state.value.copy(controlSession = 2L) }
        compose.onNodeWithText("All five expected", substring = true).assertDoesNotExist()
        compose.runOnIdle { check(calls == listOf(1L, 1L)) }
    }

    @Test fun pro3SeparatesLiveEarbudsFromCaseAndHistory() {
        val archive = MticDiagnosticsArchive()
        val info = AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3064",
            version1 = "9B47", serialNumber = "PRIVATE")
        val state = MutableStateFlow(AppleState(controlSession = 1, liveFirmwareMetadata = info))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                AudioDiagnosticsScreen(archive, state) { Text("Service check") }
            }
        }
        compose.onNodeWithText("A3064 · Firmware 9B47").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("The case connects separately", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Service check").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("4A400", substring = true).assertDoesNotExist()
        compose.onNodeWithText("PRIVATE", substring = true).assertDoesNotExist()
        assertFalse(archive.isEnabled)
        compose.runOnIdle { state.value = state.value.copy(stemPrimarySwitching = true) }
        compose.onNodeWithText("Service check").assertDoesNotExist()
        compose.runOnIdle {
            state.value = state.value.copy(stemPrimarySwitching = false, stemPrimaryGeneration = 1)
            archive.setEnabled(true)
        }
        openFindMyFilter()
        compose.onNodeWithText("Service check").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("No Find My reports received yet", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("no separate location", substring = true).assertDoesNotExist()
    }

    @Test fun pro3ServiceOnlyCanBeCheckedAgainWithoutWaitingForAReconnect() {
        val target = requireNotNull(AppleState(controlSession = 1, liveFirmwareMetadata =
            AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3063",
                version1 = "9A348")).findMyServiceTarget)
        var calls = 0
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                FindMyServiceCheck(target, true) {
                    if (++calls == 1) FindMyService.SERVICE_ONLY else FindMyService.PAIRING_VISIBLE
                }
            }
        }
        compose.onNodeWithText("Check Find My service").performClick()
        compose.onNodeWithText("without any entries", substring = true).assertIsDisplayed()
        compose.runOnIdle { check(calls == 1) }
        compose.onNodeWithText("Check Find My service").performClick()
        compose.onNodeWithText("The pairing entry matches", substring = true).assertIsDisplayed()
        compose.onNodeWithText("6F21", substring = true).assertDoesNotExist()
        compose.runOnIdle { check(calls == 2) }
    }

    @Test fun pro1CheckNeedsFreshConsistentInformationAndNeverEnablesHistory() {
        val archive = MticDiagnosticsArchive()
        val info = AppleMetadata(model = AirPodsModel.AIRPODS_PRO_1, modelNumber = "A2083",
            serialNumber = "PRIVATE", version3 = "6619472")
        val state = MutableStateFlow(AppleState(controlSession = 0, liveFirmwareMetadata = info))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                AudioDiagnosticsScreen(archive, state) { Text("Service check") }
            }
        }
        compose.onNodeWithText("Service check").assertDoesNotExist()
        compose.runOnIdle { state.value = AppleState(controlSession = 1, liveFirmwareMetadata = info) }
        compose.onNodeWithText("A2083 · Firmware 6F21").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Service check").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("PRIVATE", substring = true).assertDoesNotExist()
        compose.onNodeWithText("Setup complete", substring = true).assertDoesNotExist()
        for (missing in listOf(null, info.copy(modelNumber = "A3064"), info.copy(model = AirPodsModel.UNKNOWN))) {
            compose.runOnIdle { state.value = AppleState(controlSession = 2, liveFirmwareMetadata = missing) }
            compose.onNodeWithText("Service check").assertDoesNotExist()
        }
        assertFalse(archive.isEnabled)
    }

    @Test fun pro1FilterExplainsFirmwareAndCaseLimitsEvenOnAUwbPhone() {
        val context = ApplicationProvider.getApplicationContext<Application>()
        shadowOf(context.packageManager).setSystemFeature(PackageManager.FEATURE_UWB, true)
        val archive = MticDiagnosticsArchive().apply { setEnabled(true) }
        val info = AppleMetadata(model = AirPodsModel.AIRPODS_PRO_1, modelNumber = "A2084")
        val state = MutableStateFlow(AppleState(controlSession = 1, liveFirmwareMetadata = info))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) { AudioDiagnosticsScreen(archive, state) }
        }
        openFindMyFilter()
        compose.onNodeWithText("A2084 · Firmware Unknown").performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Check for firmware 4A400", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("no separate location", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("No Find My reports received yet", substring = true).assertDoesNotExist()
        compose.onNodeWithText("case ranging", substring = true).assertDoesNotExist()
        compose.runOnIdle { state.value = state.value.copy(liveFirmwareMetadata = info.copy(version1 = "3E751")) }
        compose.onNodeWithText("need firmware 4A400", substring = true).performScrollTo().assertIsDisplayed()
        compose.runOnIdle { state.value = state.value.copy(liveFirmwareMetadata = info.copy(version1 = "4A400")) }
        compose.onNodeWithText("supports the Find My network", substring = true).performScrollTo().assertIsDisplayed()
        compose.runOnIdle { state.value = AppleState() }
        compose.onNodeWithText("Find My on AirPods Pro 1").assertDoesNotExist()
        compose.onNodeWithText("case ranging", substring = true).performScrollTo().assertIsDisplayed()
    }

    private fun openFindMyFilter() {
        val scroll = hasScrollToIndexAction()
        compose.onNode(scroll and hasAnyAncestor(scroll)).performScrollToNode(hasText("Find My"))
        compose.onNodeWithText("Find My").performClick()
    }

    private fun checkPhoneUwb(supported: Boolean) {
        val context = ApplicationProvider.getApplicationContext<Application>()
        shadowOf(context.packageManager).setSystemFeature(PackageManager.FEATURE_UWB, supported)
        val archive = MticDiagnosticsArchive().apply { setEnabled(true) }
        val state = MutableStateFlow(AppleState())
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) { AudioDiagnosticsScreen(archive, state) }
        }
        openFindMyFilter()
        val hardware = if (supported) "Compatibility with case ranging is unverified" else "does not report ultra-wideband"
        compose.onNodeWithText(hardware, substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("No Find My reports received yet", substring = true).performScrollTo().assertIsDisplayed()
        compose.onNodeWithText("Paired", substring = true).assertDoesNotExist()
    }

    @Test fun caseAttemptsCanIncludeAnOlderReasonAndDoNotConfirmGroupSetup() {
        val report = MticReport("A3122", 1, null, null, MticValues.FindMyCasePairingDaily(1, 2, 5, 1))
        val entry = MticHistoryEntry(1, 2, "test", 0, 0, 1000, report, null)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) { MticReportCard(entry) }
        }
        compose.onNodeWithText("Find My case pairing · Daily report").assertIsDisplayed()
        compose.onNodeWithText("Successful case pairings · 1\nReported failures · 2").assertIsDisplayed()
        compose.onNodeWithText("Saved unpair reason · 0x05", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Case · Unpaired", substring = true).assertDoesNotExist()
        compose.onNodeWithText("Case · Paired", substring = true).assertDoesNotExist()
    }

    @Test fun zeroCaseCountersDoNotImplyNoAttempts() {
        val report = MticReport("A3122", 1, null, null, MticValues.FindMyCasePairingDaily(0, 0, 0, 0))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                MticReportCard(MticHistoryEntry(1, 2, "test", 0, 0, 1000, report, null))
            }
        }
        compose.onNodeWithText("No unpair reason recorded · 0x00").assertIsDisplayed()
        compose.onNodeWithText("Interruptions can go uncounted", substring = true).assertIsDisplayed()
    }

    @Test fun allPartsPairedDoesNotConfirmFindMySetup() {
        val report = MticReport("A3064", 0x160000, 2, 1, MticValues.FindMyPairing(1, 1, 0x21, 1, 1, 1, 1))
        val entry = MticHistoryEntry(1, 2, "test", 0, 0, 1000, report, null)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) { MticReportCard(entry) }
        }
        compose.onNodeWithText("Left · Paired · 0x01").assertIsDisplayed()
        compose.onNodeWithText("Right · Paired · 0x01").assertIsDisplayed()
        compose.onNodeWithText("Case · Paired · 0x21").assertIsDisplayed()
        compose.onNodeWithText("Source check · Local match (1)", substring = true).assertIsDisplayed()
        compose.onNodeWithText("unpair command", substring = true).assertDoesNotExist()
        compose.onNodeWithText("cannot confirm Find My setup", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Setup complete", substring = true, ignoreCase = true).assertDoesNotExist()
    }

    @Test fun savedCaseReasonsOnlyDescribeUnpairedCases() {
        val code = mutableStateOf(0x42)
        compose.setContent {
            val report = MticReport("A3064", 0x1a0000, null, null,
                MticValues.FindMyLidOpen(caseRaw = code.value, otherBudRaw = 0x52, reportingBudRaw = 0x42))
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                MticReportCard(MticHistoryEntry(1, 2, "test", 0, 0, 1000, report, null))
            }
        }
        compose.onNodeWithText("Reporting bud · Unknown · 0x42").assertIsDisplayed()
        compose.onNodeWithText("Other bud · Unknown · 0x52").assertIsDisplayed()
        compose.onNodeWithText("Case · Unpaired (pairing record missing) · 0x42").assertIsDisplayed()
        compose.runOnIdle { code.value = 0x52 }
        compose.onNodeWithText("Case · Unpaired (newer pairing on an earbud) · 0x52").assertIsDisplayed()
        compose.runOnIdle { code.value = 0x51 }
        compose.onNodeWithText("Case · Paired · 0x51").assertIsDisplayed()
        compose.runOnIdle { code.value = 0x59 }
        compose.onNodeWithText("Case · Paired, Find My disabled · 0x59").assertIsDisplayed()
        compose.runOnIdle { code.value = 0xF2 }
        compose.onNodeWithText("Case · Unpaired · 0xF2").assertIsDisplayed()
    }

    @Test fun lidReportsUseTheReportingSideEvenIfTheRoleStaysTheSame() {
        val report = MticReport("A3064", 0x1a0000, 1, 1, MticValues.FindMyLidOpen(0x52, 0x12, 1))
        val side = mutableStateOf(1)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                MticReportCard(MticHistoryEntry(1, 2, "test", 0, 0, 1000, report.copy(side = side.value), null))
            }
        }
        compose.onNodeWithText("Reported by the right AirPod", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Left · Unpaired (factory reset) · 0x12").assertIsDisplayed()
        compose.onNodeWithText("Right · Paired · 0x01").assertIsDisplayed()
        compose.runOnIdle { side.value = 2 }
        compose.onNodeWithText("Reported by the left AirPod", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Right · Unpaired (factory reset) · 0x12").assertIsDisplayed()
        compose.onNodeWithText("Left · Paired · 0x01").assertIsDisplayed()
        compose.onNodeWithText("Update from case", substring = true).assertDoesNotExist()
    }

    @Test fun updateFlagsDoNotOverridePairingOrClaimOwnership() {
        val row = MticValues.FindMyPairing(0x22, 1, 0x42, 1, 0, 2, 1)
        val report = MticReport("A3064", 0x160000, 1, 2, row)
        val values = mutableStateOf(row)
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) {
                MticReportCard(MticHistoryEntry(1, 2, "test", 0, 0, 1000, report.copy(values = values.value), null))
            }
        }
        compose.onNodeWithText("Left · Unpaired (reason 2) · 0x22").assertIsDisplayed()
        compose.onNodeWithText("Right · Paired · 0x01").assertIsDisplayed()
        compose.onNodeWithText("Update from other AirPod · Yes\nUpdate from case · No\nSource check · Match unconfirmed (2)\nUTP connected · Yes").assertIsDisplayed()
        compose.runOnIdle { values.value = row.copy(sourceRoleRaw = 0) }
        compose.onNodeWithText("Source check · Unknown (0)", substring = true).assertIsDisplayed()
        compose.runOnIdle { values.value = row.copy(rightRaw = 2, sourceRoleRaw = 1) }
        compose.onNodeWithText("Source check · Unknown (1)", substring = true).assertIsDisplayed()
        compose.runOnIdle {
            values.value = row.copy(otherBudSyncRaw = 65535, caseSyncRaw = 4, sourceRoleRaw = 255, utpRaw = 2)
        }
        compose.onNodeWithText("Update from other AirPod · Unknown (65535)\nUpdate from case · Unknown (4)\nSource check · Unknown (255)\nUTP connected · Unknown (2)").assertIsDisplayed()
    }

    @Test fun physicalAndRelativeLabelsStayDistinctAndCaseActivityHasNoBudRole() {
        val pairing = MticReport("A3064", 0x160000, 2, 1, MticValues.FindMyPairing(1, 34, 255, 0, 1, 1, 1))
        val entry = mutableStateOf(MticHistoryEntry(1, 2, "test", 0, 0, 1000, pairing, null))
        compose.setContent {
            LibrePodsTheme(designSystem = DesignSystem.Apple) { MticReportCard(entry.value) }
        }
        compose.onNodeWithText("Left · Paired · 0x01").assertIsDisplayed()
        compose.onNodeWithText("Right · Unpaired (reason 2) · 0x22").assertIsDisplayed()
        compose.onNodeWithText("Case · Unknown · 0xFF").assertIsDisplayed()
        compose.runOnIdle {
            entry.value = entry.value.copy(retired = true, report = pairing.copy(event = 0x1a0000,
                values = MticValues.FindMyLidOpen(0x22, 0x12, 0x22)))
        }
        compose.onNodeWithText("Left · Unpaired (reason 2) · 0x22").assertIsDisplayed()
        compose.onNodeWithText("Right · Unpaired (factory reset) · 0x12").assertIsDisplayed()
        compose.onNodeWithText("Case · Unpaired (unpair command) · 0x22").assertIsDisplayed()
        compose.onNodeWithText("From a previous connection").assertIsDisplayed()
        compose.runOnIdle {
            entry.value = entry.value.copy(report = pairing.copy(values =
                MticValues.FindMyPairing(0, 0x32, 0x29, 0, 0, 0, 0)))
        }
        compose.onNodeWithText("Left · Unknown · 0x00").assertIsDisplayed()
        compose.onNodeWithText("Right · Unknown · 0x32").assertIsDisplayed()
        compose.onNodeWithText("Case · Paired, Find My disabled · 0x29").assertIsDisplayed()
        compose.runOnIdle {
            entry.value = entry.value.copy(report = MticReport("A3122", 0x10001, null, null,
                MticValues.FindMyCaseDaily(0, 0, 0, 0, 0, 0, 0, 15, 60, 2, 3, 4, 5, 6, 0)))
        }
        compose.onNodeWithText("Bluetooth searches · 2 · 15 s\nRanging sessions · 3 · 60 s").assertIsDisplayed()
        compose.onNodeWithText("Bluetooth 4 · Ranging 5 · Owner 6", substring = true).assertIsDisplayed()
        compose.onNodeWithText("Reported side", substring = true).assertDoesNotExist()
    }
}
