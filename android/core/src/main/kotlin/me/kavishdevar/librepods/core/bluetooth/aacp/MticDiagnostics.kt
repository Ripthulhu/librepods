/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.aacp

import java.nio.ByteBuffer
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.asStateFlow

/** Limits apply to diagnostic copies only. The existing one-MiB UARP transfer limit is unchanged. */
object MticDiagnosticLimits {
    const val MAX_METADATA_BYTES = 4 * 1024
    const val MAX_PAYLOAD_BYTES = 64 * 1024
    const val MAX_ASSET_BYTES = 128 * 1024
    const val MAX_ROWS = 64
    const val MAX_ARCHIVE_BYTES = 1024 * 1024
    const val MAX_ASSETS = 16
    const val MAX_EXPORT_BYTES = 4 * 1024 * 1024
}

enum class MticOmission { METADATA_LIMIT, PAYLOAD_LIMIT, ASSET_LIMIT }

/** Bytes are owned by the collector, never exposed as mutable arrays outside the core module. */
@ConsistentCopyVisibility
data class MticDiagnosticRow internal constructor(
    val index: Int,
    val tag: Int,
    val metadataOffset: Int,
    val metadataLength: Int,
    val payloadOffset: Int,
    val payloadLength: Int,
    internal val descriptorBytes: ByteArray,
    internal val metadataBytes: ByteArray?,
    internal val payloadBytes: ByteArray?,
    val omissions: Set<MticOmission>,
) {
    val identity: MticNativeIdentity? get() = metadataBytes?.let { MticNativeIdentity.parse(it) }
    val retainedBytes: Int get() = descriptorBytes.size + (metadataBytes?.size ?: 0) + (payloadBytes?.size ?: 0)
}

data class MticNativeIdentity(val model: String, val event: Int) {
    val metric: Int get() = event ushr 16
    val version: Int get() = event and 0xffff

    companion object {
        private const val MODEL_TAG = 0x20158200
        private const val EVENT_TAG = 0x20158201

        /** The reviewed metadata has exactly a five-byte model and a four-byte native type/version. */
        fun parse(bytes: ByteArray): MticNativeIdentity? {
            if (bytes.size != 25) return null
            val data = ByteBuffer.wrap(bytes)
            val first = field(data) ?: return null
            val second = field(data) ?: return null
            if (first.first == second.first || data.hasRemaining()) return null
            val model = if (first.first == MODEL_TAG) first.second else second.second
            if (model[0] != 'A'.code.toByte() || model.drop(1).any { it.toInt() !in 48..57 }) return null
            val event = if (first.first == EVENT_TAG) first.second else second.second
            return MticNativeIdentity(model.toString(Charsets.US_ASCII), ByteBuffer.wrap(event).int)
        }

        private fun field(data: ByteBuffer): Pair<Int, ByteArray>? {
            if (data.remaining() < 8) return null
            val type = data.int
            val expected = when (type) { MODEL_TAG -> 5; EVENT_TAG -> 4; else -> return null }
            if (data.int != expected || data.remaining() < expected) return null
            return type to ByteArray(expected).also(data::get)
        }
    }
}

/** Run-length bins, not packet-loss percentages, scalar loss counts, or an interval duration. */
data class MticAudioQuality(val plc: List<Int>, val gap: List<Int>)

object MticAudioQualityParser {
    const val EVENT = 0x00110001
    const val PAYLOAD_SIZE = 451

    /** 9B47 proof: docs/airpods-pro3-9b47/audio-transport.md, “A concrete decoder target”. */
    fun parse(row: MticDiagnosticRow, peerModel: String?, activeFirmware: String?,
        assetVersion: List<Long>): MticAudioQuality? {
        if (row.tag != CaseMtic.TAG || !reviewedFirmware(peerModel, activeFirmware, assetVersion)) return null
        val identity = row.identity ?: return null
        if (identity.model != "A3064" || identity.event != EVENT || row.payloadLength != PAYLOAD_SIZE) return null
        val payload = row.payloadBytes?.takeIf { it.size == PAYLOAD_SIZE } ?: return null
        fun bin(offset: Int) = (payload[offset].toInt() and 255) or ((payload[offset + 1].toInt() and 255) shl 8)
        // The fifth slots at 0x5d/0x67 and scalar counters have no established meaning here.
        return MticAudioQuality(List(4) { bin(0x55 + it * 2) }, List(4) { bin(0x5f + it * 2) })
    }

    private fun reviewedFirmware(peerModel: String?, activeFirmware: String?, assetVersion: List<Long>): Boolean =
        peerModel in firmwareBudModels && activeFirmware == "9B47" && assetVersion == listOf(9L, 1L, 47L, 0L)
}

/** A fully validated asset; rows omitted by a diagnostic cap do not change transfer success. */
@ConsistentCopyVisibility
data class MticDiagnosticAsset internal constructor(
    val captureToken: Long,
    val sessionId: String,
    val sequence: Long,
    val routeGeneration: Long,
    val endpointId: Int,
    val peerModel: String?,
    val activeFirmware: String?,
    val protocolVersion: Int,
    val assetId: Int,
    val assetSize: Int,
    val assetVersion: List<Long>,
    val offeredAtMillis: Long,
    val completedAtMillis: Long,
    val descriptorCount: Int,
    val rows: List<MticDiagnosticRow>,
    val omittedRows: Int,
    val globalMetadataOmitted: Boolean,
    internal val announcementBytes: ByteArray,
    internal val headerBytes: ByteArray,
    internal val globalMetadataBytes: ByteArray?,
) {
    val retainedBytes: Int get() = announcementBytes.size + headerBytes.size +
        (globalMetadataBytes?.size ?: 0) + rows.sumOf { it.retainedBytes }
    fun audioQuality(row: MticDiagnosticRow): MticAudioQuality? =
        MticAudioQualityParser.parse(row, peerModel, activeFirmware, assetVersion)
    val audioRecordCount: Int get() = rows.count { audioQuality(it) != null }
}

data class ArchivedMticAsset(val connectionGeneration: Long, val asset: MticDiagnosticAsset, val retired: Boolean = false)

data class MticDiagnosticsState(
    val enabled: Boolean = false,
    val assets: List<ArchivedMticAsset> = emptyList(),
    val retainedBytes: Int = 0,
    val evictedAssets: Long = 0,
) {
    val audioRecordCount: Int get() = assets.sumOf { it.asset.audioRecordCount }
    val rowCount: Int get() = assets.sumOf { it.asset.rows.size }
}

/** Explicit opt-in, memory-only ring. Manual export is the only persistence path. */
class MticDiagnosticsArchive {
    private val mutableState = MutableStateFlow(MticDiagnosticsState())
    val state = mutableState.asStateFlow()
    private var token = 0L
    private var retiredThrough = 0L

    val isEnabled: Boolean get() = mutableState.value.enabled
    val captureToken: Long? @Synchronized get() = token.takeIf { isEnabled }

    @Synchronized fun setEnabled(enabled: Boolean) {
        if (enabled == isEnabled) return
        token++
        mutableState.value = MticDiagnosticsState(enabled = enabled)
    }

    @Synchronized fun clear() {
        token++
        mutableState.value = MticDiagnosticsState(enabled = isEnabled)
    }

    /** Call within the current-socket publication guard, using that accepted control session. */
    @Synchronized fun retain(connectionGeneration: Long, asset: MticDiagnosticAsset): Boolean {
        val prior = mutableState.value
        if (!prior.enabled || asset.captureToken != token || connectionGeneration <= retiredThrough) return false
        if (asset.retainedBytes > MticDiagnosticLimits.MAX_ASSET_BYTES || asset.rows.size > MticDiagnosticLimits.MAX_ROWS) return false
        if (prior.assets.any { it.asset.sessionId == asset.sessionId && it.asset.sequence == asset.sequence }) return false
        val kept = prior.assets.toMutableList()
        var bytes = prior.retainedBytes
        var evicted = prior.evictedAssets
        while (kept.isNotEmpty() && (kept.size >= MticDiagnosticLimits.MAX_ASSETS ||
                bytes + asset.retainedBytes > MticDiagnosticLimits.MAX_ARCHIVE_BYTES)) {
            bytes -= kept.removeAt(0).asset.retainedBytes
            evicted++
        }
        kept += ArchivedMticAsset(connectionGeneration, asset)
        mutableState.value = prior.copy(assets = kept.toList(), retainedBytes = bytes + asset.retainedBytes, evictedAssets = evicted)
        return true
    }

    /** Keep completed history for review; reject delayed publication from retired generations. */
    @Synchronized fun retireSession(connectionGeneration: Long) {
        if (connectionGeneration <= 0) return
        retiredThrough = maxOf(retiredThrough, connectionGeneration)
        val prior = mutableState.value
        mutableState.value = prior.copy(assets = prior.assets.map {
            if (it.connectionGeneration <= retiredThrough) it.copy(retired = true) else it
        })
    }

    fun exportJson(): String = MticDiagnosticsExport.encode(state.value)
}
