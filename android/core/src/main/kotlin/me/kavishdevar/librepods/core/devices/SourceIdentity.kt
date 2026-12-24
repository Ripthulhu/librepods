package me.kavishdevar.librepods.core.devices

import kotlinx.serialization.KSerializer
import kotlinx.serialization.Serializable
import kotlinx.serialization.descriptors.PrimitiveKind
import kotlinx.serialization.descriptors.PrimitiveSerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder

/** Source class in the AACP Device Info message. Independent of Android's Bluetooth identity. */
@Serializable(with = SourceIdentity.Serializer::class)
enum class SourceIdentity(internal val code: Byte?) {
    IPHONE(0x01), IPAD(0x02), IPOD(0x03), MAC(0x10), APPLE_WATCH(0x20), OFF(null);

    // Keep saved choices stable across renames. An unknown class must never reach the buds.
    object Serializer : KSerializer<SourceIdentity> {
        override val descriptor = PrimitiveSerialDescriptor("SourceIdentity", PrimitiveKind.INT)
        override fun serialize(encoder: Encoder, value: SourceIdentity) =
            encoder.encodeInt(value.code?.toInt() ?: 0)

        override fun deserialize(decoder: Decoder): SourceIdentity {
            val saved = decoder.decodeInt()
            return entries.firstOrNull { it.code?.toInt() == saved } ?: OFF
        }
    }
}
