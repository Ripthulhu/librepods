/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.app.Application
import java.io.ByteArrayInputStream
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration.Status
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.DeviceComponent.CASE
import me.kavishdevar.librepods.core.devices.DeviceComponent.LEFT
import me.kavishdevar.librepods.core.devices.DeviceComponent.RIGHT
import org.junit.Assert.*
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [33], application = Application::class)
class FindMyRegistrationReportTest {
    private val info = AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3063",
        leftSerialNumber = "TESTLEFT1", rightSerialNumber = "TESTRIGHT1", serialNumber = "TESTCASE1")
    private val sample = requireNotNull(javaClass.getResourceAsStream("/findmy/owner.json"))
        .bufferedReader().use { it.readText() }
    private val group = "a9e85d57-fbcb-42f0-b524-2f2c678324f5"

    private fun read(text: String) = readFindMyRegistration(text.byteInputStream(), info)

    @Test fun rustProjectionMatchesEvenWithTheNetworkDisabled() {
        val result = read("\uFEFF" + sample)
        assertTrue(result.consistent)
        assertEquals(false, result.networkEnabled)
        assertEquals(3, result.parts.size)
        assertTrue(result.parts.values.all { it == Status.MATCH })
        assertNull(read(sample.replace("\"isFMNEnabled\": false,", "")).networkEnabled)
        assertFalse(read(sample.replace("TESTCASE1", "TESTCASE2")).consistent)
        assertFalse(read(sample.replace("TESTLEFT1", "testleft1")).consistent)
        val missing = read(sample.replaceFirst(Regex(",\\s*\"groupIdentifier\": \"$group\""), ""))
        assertEquals(Status.MISSING, missing.parts[LEFT])
        assertFalse(missing.consistent)
    }

    @Test fun aShortStateMayExplainAnUnconfirmedRowButNeverProvesPairing() {
        val result = read("""{"members":[], "group":{"beaconMap":[
            {"serial":"TESTCASE1","state":"locked"},
            {"serial":"TESTLEFT1","state":"unpaired","partId":0},
            {"serial":"TESTRIGHT1","state":"unknown"}],
            "recordName":"$group","isFMNEnabled":true},"format":"librepods.findmy.v1"}""")
        assertFalse(result.consistent)
        assertEquals(true, result.networkEnabled)
        assertEquals(mapOf(LEFT to Status.UNPAIRED, RIGHT to Status.UNKNOWN, CASE to Status.LOCKED), result.parts)
    }

    @Test fun malformedAndOverbroadImportsAreRejectedWithoutReadingTheRest() {
        for (bad in listOf(
            sample.replace("librepods.findmy.v1", "librepods.findmy.v2"),
            sample.replaceFirst("{", """{"account":"unrelated","""),
            sample.replaceFirst("\"group\":", """"group":{},"group":"""),
            sample.replaceFirst("\"serial\":", """"serial":"OTHER","serial":"""),
            sample.replaceFirst("\"recordName\":", """"recordName":"$group","recordName":"""),
            sample.replaceFirst("\"partId\": 0", "\"partId\": 3"),
            sample.replaceFirst("\"partId\": 0", "\"partId\": \"0\""),
            sample.replaceFirst("\"partId\": 0,", ""),
            sample.replaceFirst("\"state\": \"paired\"", "\"state\": \"locked\""),
            sample.replaceFirst("\"isFMNEnabled\": false", "\"isFMNEnabled\": 0"),
            sample.replaceFirst("\"members\": [", """"members":[{"recordName":"$group"},"""),
            sample.replaceFirst("\"groupIdentifier\":", """"private_key":"unexpected","groupIdentifier":"""),
            sample + "{}", sample.dropLast(5), "{}", "[]",
        )) {
            assertNotEquals(sample, bad)
            assertThrows(Exception::class.java) { read(bad) }
        }
        val oversized = ByteArrayInputStream((sample + " ".repeat(20_000)).toByteArray())
        assertThrows(IllegalArgumentException::class.java) { readFindMyRegistration(oversized, info) }
        assertEquals(sample.length + 20_000 - 8193, oversized.available())
        val broken = sample.toByteArray().also { it[sample.indexOf("TESTLEFT1")] = 0xff.toByte() }
        assertThrows(Exception::class.java) { readFindMyRegistration(broken.inputStream(), info) }
    }
}
