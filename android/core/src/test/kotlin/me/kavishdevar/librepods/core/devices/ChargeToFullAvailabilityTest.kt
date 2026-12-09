package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.bluetooth.aacp.types.ControlCommandIdentifier
import org.junit.Assert.*
import org.junit.Test

class ChargeToFullAvailabilityTest {
    private val id = ControlCommandIdentifier.DYNAMIC_END_OF_CHARGE
    private val metadata = AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3, version1 = "9B47")
    private val ready = AppleState(controlSession = 1, liveFirmwareMetadata = metadata,
        liveControlReports = setOf(id), controlStates = mapOf(id to byteArrayOf(1)))

    @Test fun onlyTheReviewedModelAndBuildSelectThisCommandGeneration() {
        assertTrue(metadata.supportsChargeToFull)
        assertTrue(metadata.copy(version1 = "", version3 = "9503472").supportsChargeToFull)
        for (other in listOf(metadata.copy(version1 = "9B46"), metadata.copy(version1 = "9C1"),
            metadata.copy(version1 = ""), metadata.copy(model = AirPodsModel.AIRPODS_PRO_2_USBC),
            metadata.copy(model = AirPodsModel.UNKNOWN)))
            assertFalse(other.supportsChargeToFull)
    }

    @Test fun cachedValuesUnknownFirmwareAndPendingPreferenceWritesNeverPermitTheRequest() {
        assertNull(chargeToFullAvailability(ready))
        for (waiting in listOf(ready.copy(controlSession = 0), ready.copy(liveFirmwareMetadata = null),
            ready.copy(liveControlReports = emptySet()), ready.copy(controlStates = emptyMap()),
            ready.copy(requestedControls = mapOf(id to byteArrayOf(1))),
            ready.copy(requestedControls = mapOf(id to byteArrayOf(2))),
            ready.copy(controlStates = mapOf(id to byteArrayOf(1, 3)))))
            assertEquals(ChargeToFullOutcome.NOT_READY, chargeToFullAvailability(waiting))
        assertEquals(ChargeToFullOutcome.UNSUPPORTED,
            chargeToFullAvailability(ready.copy(liveFirmwareMetadata = metadata.copy(version1 = "9C1"))))
        assertEquals(ChargeToFullOutcome.CHARGE_LIMIT_NOT_ENABLED,
            chargeToFullAvailability(ready.copy(controlStates = mapOf(id to byteArrayOf(2)))))
    }
}
