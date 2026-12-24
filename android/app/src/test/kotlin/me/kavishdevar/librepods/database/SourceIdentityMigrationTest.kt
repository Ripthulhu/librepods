package me.kavishdevar.librepods.database

import kotlinx.serialization.ExperimentalSerializationApi
import kotlinx.serialization.encodeToByteArray
import me.kavishdevar.librepods.core.devices.AppleSettings
import me.kavishdevar.librepods.core.devices.SourceIdentity
import org.junit.Assert.assertEquals
import org.junit.Test

@OptIn(ExperimentalSerializationApi::class)
class SourceIdentityMigrationTest {
    private fun saveAndReload(settings: AppleSettings) =
        Converters.bytesToAppleSettings(Converters.appleSettingsToBytes(settings))

    @Test fun missingFlagDefaultsToPhoneAndExplicitFlagsMigrateOnce() {
        assertEquals(AppleSettings(), Converters.bytesToAppleSettings(byteArrayOf(0xa0.toByte())))
        for ((flag, choice) in listOf(true to SourceIdentity.MAC, false to SourceIdentity.OFF)) {
            val bytes = Converters.cbor.encodeToByteArray(mapOf(
                "experimentalMacSourceAnnouncement" to flag, "automaticStemDiscovery" to true,
            ))
            val loaded = Converters.bytesToAppleSettings(bytes)
            assertEquals(AppleSettings(sourceIdentity = choice, automaticStemDiscovery = true), loaded)
            assertEquals(loaded, saveAndReload(loaded))
            val off = saveAndReload(loaded.copy(sourceIdentity = SourceIdentity.OFF))
            assertEquals(SourceIdentity.OFF, saveAndReload(off.copy(hostAutoPause = false)).sourceIdentity)
            assertEquals(SourceIdentity.IPHONE, saveAndReload(off.copy(sourceIdentity = SourceIdentity.IPHONE)).sourceIdentity)
        }
    }

    @Test fun unsupportedClassDoesNotAnnounceOrDiscardOtherSettings() {
        val bytes = Converters.cbor.encodeToByteArray(mapOf("sourceIdentity" to 257, "nativeGameReceiverTargetMs" to 60))
        assertEquals(AppleSettings(sourceIdentity = SourceIdentity.OFF, nativeGameReceiverTargetMs = 60),
            Converters.bytesToAppleSettings(bytes))
    }
}
