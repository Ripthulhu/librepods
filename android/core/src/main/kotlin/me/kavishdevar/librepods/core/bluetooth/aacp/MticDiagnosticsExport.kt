/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.aacp

import java.util.Base64

/** Versioned, bounded export of complete collected records. No Bluetooth address or device name is added. */
object MticDiagnosticsExport {
    fun encode(state: MticDiagnosticsState): String {
        require(state.assets.size <= MticDiagnosticLimits.MAX_ASSETS &&
            state.assets.sumOf { it.asset.retainedBytes } <= MticDiagnosticLimits.MAX_ARCHIVE_BYTES)
        return buildString {
            append("{\"format\":\"librepods-mtic-diagnostics\",\"version\":1,")
            append("\"rawEncoding\":\"base64\",\"captureEnabled\":${state.enabled},")
            append("\"completionStage\":\"locally-validated\",\"timestampSource\":\"host-wall-clock\",")
            append("\"retainedBytes\":${state.retainedBytes},\"evictedAssets\":${state.evictedAssets},")
            append("\"interpretation\":")
            quoted("Complete MTIC records only. Unknown raw fields may contain identifiers. Audio bins are saturating run-length histograms; interval, cache freshness and scalar loss counts are unknown. PLC final bin includes zero or eight-plus. GAP final bin is eight-plus. No matching record does not mean zero errors.")
            append(",\"assets\":[")
            state.assets.forEachIndexed { index, archived ->
                if (index > 0) append(',')
                asset(archived)
            }
            append("]}")
        }.also {
            check(it.toByteArray(Charsets.UTF_8).size <= MticDiagnosticLimits.MAX_EXPORT_BYTES) { "Diagnostic export exceeds limit" }
        }
    }

    private fun StringBuilder.asset(archived: ArchivedMticAsset) {
        val value = archived.asset
        append("{\"connectionGeneration\":${archived.connectionGeneration},\"retired\":${archived.retired},")
        append("\"sessionId\":"); quoted(value.sessionId)
        append(",\"sequence\":${value.sequence},\"routeGeneration\":${value.routeGeneration},")
        append("\"endpointId\":${value.endpointId},\"peerModel\":"); quoted(value.peerModel)
        append(",\"activeFirmware\":"); quoted(value.activeFirmware)
        append(",\"protocolVersion\":${value.protocolVersion},\"assetId\":${value.assetId},\"assetSize\":${value.assetSize},")
        append("\"assetVersion\":[${value.assetVersion.joinToString(",")}],")
        append("\"offeredAtMillis\":${value.offeredAtMillis},\"completedAtMillis\":${value.completedAtMillis},")
        append("\"descriptorCount\":${value.descriptorCount},\"omittedRows\":${value.omittedRows},")
        append("\"globalMetadataOmitted\":${value.globalMetadataOmitted},\"announcement\":"); binary(value.announcementBytes)
        append(",\"header\":"); binary(value.headerBytes)
        append(",\"globalMetadata\":"); binary(value.globalMetadataBytes)
        append(",\"rows\":[")
        value.rows.forEachIndexed { index, record ->
            if (index > 0) append(',')
            row(value, record)
        }
        append("]}")
    }

    private fun StringBuilder.row(asset: MticDiagnosticAsset, value: MticDiagnosticRow) {
        append("{\"index\":${value.index},\"tag\":${value.tag.toLong() and 0xffff_ffffL},")
        append("\"metadataOffset\":${value.metadataOffset},\"metadataLength\":${value.metadataLength},")
        append("\"payloadOffset\":${value.payloadOffset},\"payloadLength\":${value.payloadLength},\"descriptor\":")
        binary(value.descriptorBytes)
        append(",\"metadata\":"); binary(value.metadataBytes)
        append(",\"payload\":"); binary(value.payloadBytes)
        append(",\"omissions\":[")
        value.omissions.forEachIndexed { index, omission ->
            if (index > 0) append(',')
            quoted(omission.name)
        }
        append(']')
        value.identity?.let {
            append(",\"model\":"); quoted(it.model)
            append(",\"nativeEvent\":${it.event.toLong() and 0xffff_ffffL},\"nativeMetric\":${it.metric},\"nativeVersion\":${it.version}")
        }
        asset.audioQuality(value)?.let {
            append(",\"audioQuality9B47\":{\"plc\":[${it.plc.joinToString(",")}],\"gap\":[${it.gap.joinToString(",")}]}")
        }
        append('}')
    }

    private fun StringBuilder.binary(bytes: ByteArray?) = quoted(bytes?.let { Base64.getEncoder().encodeToString(it) })

    private fun StringBuilder.quoted(value: String?) {
        if (value == null) { append("null"); return }
        append('"')
        value.forEach { char ->
            when (char) {
                '"' -> append("\\\"")
                '\\' -> append("\\\\")
                '\n' -> append("\\n")
                '\r' -> append("\\r")
                '\t' -> append("\\t")
                else -> if (char.code < 32) append("\\u${char.code.toString(16).padStart(4, '0')}") else append(char)
            }
        }
        append('"')
    }
}
