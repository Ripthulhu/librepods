/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.aacp

import java.nio.ByteBuffer

internal data class MticCaptureContext(
    val token: Long, val sessionId: String, val sequence: Long, val routeGeneration: Long, val offeredAtMillis: Long,
)

internal data class MticSourcePeer(
    val endpointId: Int, val model: String?, val activeFirmware: String?, val protocolVersion: Int,
)

/** Observes CaseMtic's validated traversal. It does not choose ranges or change protocol validation. */
internal class MticDiagnosticCollector(private val context: MticCaptureContext) {
    private val header = ByteArray(44)
    private var globalMetadata: ByteArray? = null
    private var globalMetadataOmitted = false
    private var retainedBytes = 44 + 30 // Header and announcement are always included.
    private val rows = mutableListOf<MticDiagnosticRow>()
    private var descriptor: ByteArray? = null
    private var metadata: ByteArray? = null
    private var payload: ByteArray? = null
    private val omissions = mutableSetOf<MticOmission>()
    private var rowIndex = 0

    fun select(section: CaseMtic.Section, part: Int, structure: ByteArray, length: Int) {
        when (section) {
            CaseMtic.Section.GLOBAL_METADATA -> {
                globalMetadata = reserve(length, MticDiagnosticLimits.MAX_METADATA_BYTES)
                globalMetadataOmitted = globalMetadata == null
            }
            CaseMtic.Section.METADATA -> {
                rowIndex = part
                omissions.clear()
                descriptor = null
                metadata = null
                payload = null
                if (part >= MticDiagnosticLimits.MAX_ROWS ||
                    retainedBytes + 40 > MticDiagnosticLimits.MAX_ASSET_BYTES) return
                descriptor = structure.copyOf(40)
                retainedBytes += 40
                metadata = reserve(length, MticDiagnosticLimits.MAX_METADATA_BYTES)
                if (metadata == null) omissions += if (length > MticDiagnosticLimits.MAX_METADATA_BYTES)
                    MticOmission.METADATA_LIMIT else MticOmission.ASSET_LIMIT
            }
            CaseMtic.Section.PAYLOAD -> if (descriptor != null) {
                payload = reserve(length, MticDiagnosticLimits.MAX_PAYLOAD_BYTES)
                if (payload == null) omissions += if (length > MticDiagnosticLimits.MAX_PAYLOAD_BYTES)
                    MticOmission.PAYLOAD_LIMIT else MticOmission.ASSET_LIMIT
            }
            else -> Unit
        }
    }

    private fun reserve(length: Int, maximum: Int): ByteArray? {
        if (length !in 0..maximum || retainedBytes + length > MticDiagnosticLimits.MAX_ASSET_BYTES) return null
        retainedBytes += length
        return ByteArray(length)
    }

    fun collect(section: CaseMtic.Section, data: ByteBuffer, offset: Int) {
        val target = when (section) {
            CaseMtic.Section.HEADER -> header
            CaseMtic.Section.GLOBAL_METADATA -> globalMetadata
            CaseMtic.Section.METADATA -> metadata
            CaseMtic.Section.PAYLOAD -> payload
            CaseMtic.Section.DESCRIPTOR -> null
        } ?: return
        data.duplicate().get(target, offset, data.remaining())
    }

    fun finishRow() {
        val bytes = descriptor ?: return
        val fields = ByteBuffer.wrap(bytes)
        rows += MticDiagnosticRow(rowIndex, fields.getInt(4), fields.getInt(24), fields.getInt(28),
            fields.getInt(32), fields.getInt(36), bytes, metadata, payload, omissions.toSet())
        descriptor = null
        metadata = null
        payload = null
    }

    fun finish(announcement: ByteArray, source: MticSourcePeer, completedAtMillis: Long): MticDiagnosticAsset {
        val offer = ByteBuffer.wrap(announcement)
        val id = offer.getShort(6).toInt() and 0xffff
        val size = offer.getInt(24)
        val parts = offer.getShort(28).toInt() and 0xffff
        return MticDiagnosticAsset(
            context.token, context.sessionId, context.sequence, context.routeGeneration,
            source.endpointId, source.model, source.activeFirmware, source.protocolVersion, id, size,
            List(4) { offer.getInt(8 + it * 4).toLong() and 0xffff_ffffL },
            context.offeredAtMillis, completedAtMillis, parts, rows.toList(), parts - rows.size,
            globalMetadataOmitted, announcement.copyOf(), header, globalMetadata,
        )
    }
}
