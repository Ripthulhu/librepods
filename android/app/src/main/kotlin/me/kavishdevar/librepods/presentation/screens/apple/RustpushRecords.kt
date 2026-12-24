/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.annotation.Keep
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import me.kavishdevar.librepods.BuildConfig
import me.kavishdevar.librepods.core.bluetooth.findmy.FindMyRegistration
import me.kavishdevar.librepods.core.devices.AppleMetadata

/** Only an existing in-process owner session can offer a read. No credentials cross this boundary. */
internal interface FindMyOwner {
    val changes: StateFlow<Long>
    fun generation(): Long
    fun metadata(generation: Long, serials: ByteArray): ByteArray?
}

private val serialPattern = Regex("[A-Za-z0-9]{1,20}")
private fun AppleMetadata.serials() = listOf(leftSerialNumber, rightSerialNumber, serialNumber)
internal fun AppleMetadata.hasOwnerSerials() = serials().let { values ->
    values.all(serialPattern::matches) && values.toSet().size == 3
}

/** Null means a completed read found no exact group. Unavailable or stale data is an error. */
internal fun FindMyOwner.compareCurrent(expected: Long, info: AppleMetadata): FindMyRegistration.Result? {
    require(expected > 0 && info.hasOwnerSerials() && generation() == expected)
    val serials = info.serials().joinToString("\n").encodeToByteArray()
    val report = try {
        requireNotNull(metadata(expected, serials))
    } finally {
        serials.fill(0)
    }
    return try {
        val result = if (report.isEmpty()) null else readFindMyRegistration(report.inputStream(), info)
        check(generation() == expected)
        result
    } finally {
        report.fill(0)
    }
}

/** Private build only. A complete decoded owner view never includes an account or service token. */
@Keep
internal object RustpushRecords : FindMyOwner {
    private external fun project(input: ByteArray): ByteArray?
    private external fun ownerGeneration(): Long
    private external fun projectOwner(generation: Long, serials: ByteArray): ByteArray?

    private val invalidation = MutableStateFlow(0L)
    override val changes = invalidation.asStateFlow()

    /** The owner provider calls this on attach, replacement or sign-out. */
    @JvmStatic fun ownerChanged() = invalidation.update { it + 1 }

    override fun generation(): Long {
        if (!BuildConfig.FIND_MY_RUST) return 0L
        return runCatching {
            System.loadLibrary("lp_findmy")
            ownerGeneration()
        }.getOrElse { cause ->
            if (cause !is LinkageError && cause !is Exception) throw cause
            0L
        }
    }

    override fun metadata(generation: Long, serials: ByteArray): ByteArray? {
        check(BuildConfig.FIND_MY_RUST && generation > 0)
        return projectOwner(generation, serials)
    }

    fun compare(snapshot: ByteArray, info: AppleMetadata) = try {
        check(BuildConfig.FIND_MY_RUST)
        System.loadLibrary("lp_findmy")
        val report = requireNotNull(project(snapshot))
        try {
            readFindMyRegistration(report.inputStream(), info)
        } finally {
            report.fill(0)
        }
    } finally {
        snapshot.fill(0)
    }
}
