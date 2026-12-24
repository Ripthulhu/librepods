package me.kavishdevar.librepods.core.bluetooth.att

import me.kavishdevar.librepods.core.bluetooth.att.types.HearingDiagnosticUuids
import java.util.UUID
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.locks.ReentrantLock
import kotlin.concurrent.withLock

internal class ATTFailure(
    override val message: String, val retryable: Boolean = false, val notSent: Boolean = false,
) : Exception(message)

internal fun UUID.attBytes(): ByteArray = ByteArray(16) { index ->
    if (index < 8) (leastSignificantBits ushr (index * 8)).toByte()
    else (mostSignificantBits ushr ((index - 8) * 8)).toByte()
}

internal data class ATTCharacteristic(val handle: Int, val writeOpcode: Int?)

private val SILENT_MODE_UUID = UUID.fromString("a4120001-95c5-4d6f-9098-0f0b41457e0a").attBytes()
private val SAVED_DIAGNOSTICS_UUID = HearingDiagnosticUuids.savedResults.attBytes()
private val SELF_CHECK_UUID = HearingDiagnosticUuids.selfCheck.attBytes()

private fun ByteArray.hasDiscoveryData(request: ByteArray, operation: String): Boolean {
    if (noATTAttribute(this, request)) return false
    if (size == 5 && this[0] == 1.toByte()) {
        throw ATTFailure("ATT $operation rejected: 0x${(this[4].toInt() and 255).toString(16)}")
    }
    return true
}

private fun ByteArray.serviceRange(): IntRange {
    if (size != 5 || this[0] != 7.toByte()) throw ATTFailure("Invalid ATT service response")
    val start = u16(1)
    val end = u16(3)
    if (start == 0 || start >= end) throw ATTFailure("Invalid ATT service range")
    return start..end
}

private fun ByteArray.characteristicSize(): Int {
    if (size < 2 || this[0] != 9.toByte() || this[1].toInt() !in listOf(7, 21))
        throw ATTFailure("Invalid ATT characteristic response")
    val each = this[1].toInt()
    if (size == 2 || (size - 2) % each != 0) throw ATTFailure("Truncated ATT characteristics")
    return each
}

/** Reads only the primary service range and characteristic declarations. False means Attribute Not Found. */
internal fun discoverATTDeclarations(
    service: ByteArray,
    exchange: (ByteArray, Int) -> ByteArray,
    visit: (ByteArray, Int, Int) -> Unit,
): Boolean {
    val request = byteArrayOf(6, 1, 0, -1, -1, 0, 0x28) + service
    val response = exchange(request, 7)
    if (!response.hasDiscoveryData(request, "service")) return false
    val range = response.serviceRange()
    var start = range.first
    val end = range.last
    // The primary service already occupies the first handle.
    var previousValue = start
    repeat(16) {
        val pageRequest = byteArrayOf(8, start.toByte(), (start ushr 8).toByte(), end.toByte(), (end ushr 8).toByte(), 3, 0x28)
        val page = exchange(pageRequest, 9)
        if (!page.hasDiscoveryData(pageRequest, "discovery")) return true
        val each = page.characteristicSize()
        for (offset in 2 until page.size step each) {
            val declaration = page.u16(offset)
            val value = page.u16(offset + 3)
            // Each declaration must follow the previous value, including across page boundaries.
            if (declaration <= previousValue || value <= declaration || value > end)
                throw ATTFailure("Invalid ATT characteristic range")
            val uuid = page.copyOfRange(offset + 5, offset + each)
            val properties = page[offset + 2].toInt() and 255
            visit(uuid, properties, value)
            start = declaration + 1
            previousValue = value
        }
        if (previousValue == end) return true
    }
    throw ATTFailure("ATT discovery exceeded service limit")
}

/** Settings service discovery is bounded and never falls back to a firmware-specific handle. */
internal fun discoverATTSettings(
    onSilentMode: (Int) -> Unit = {},
    onSavedDiagnostics: (Int) -> Unit = {},
    onSpeakerCheck: (Int) -> Unit = {},
    exchange: (ByteArray, Int) -> ByteArray,
): Map<ATTHandle, ATTCharacteristic> {
    val service = UUID.fromString("7798082b-b7b7-45a6-9933-563492efe04e").attBytes()
    val found = mutableMapOf<ATTHandle, ATTCharacteristic>()
    var modeSeen = false
    var mode: Int? = null
    var diagnosticsSeen = false
    var diagnostics: Int? = null
    var checkSeen = false
    var check: Int? = null
    discoverATTDeclarations(service, exchange) { uuid, properties, value ->
        if (uuid.contentEquals(SILENT_MODE_UUID)) {
            // Duplicate or unsupported declarations disable this optional operation only.
            mode = value.takeIf { !modeSeen && properties and 6 == 6 }
            modeSeen = true
        }
        if (uuid.contentEquals(SAVED_DIAGNOSTICS_UUID)) {
            diagnostics = value.takeIf { !diagnosticsSeen && properties and 2 != 0 }
            diagnosticsSeen = true
        }
        if (uuid.contentEquals(SELF_CHECK_UUID)) {
            // Write Without Response alone cannot acknowledge a diagnostic request.
            check = value.takeIf { !checkSeen && properties and 0x08 != 0 }
            checkSeen = true
        }
        val handle = ATTHandle.entries.firstOrNull { candidate ->
            candidate.uuid?.attBytes()?.contentEquals(uuid) == true
        }
        if (handle != null) {
            if (handle in found || properties and 2 == 0) throw ATTFailure("ATT setting is not uniquely readable")
            found[handle] = ATTCharacteristic(value, when {
                properties and 8 != 0 -> 0x12
                properties and 4 != 0 -> 0x52
                else -> null
            })
        }
    }
    mode?.let(onSilentMode)
    diagnostics?.let(onSavedDiagnostics)
    check?.let(onSpeakerCheck)
    return found
}

internal fun noATTAttribute(response: ByteArray, request: ByteArray): Boolean =
    request.size >= 5 && response.size == 5 && response[0] == 1.toByte() && response[1] == request[0] &&
        response[4] == 0x0a.toByte() && request[0] in byteArrayOf(6, 8) && request.u16(1) != 0 &&
        response.u16(2) in request.u16(1)..request.u16(3)

internal fun ByteArray.u16(offset: Int): Int = (this[offset].toInt() and 255) or ((this[offset + 1].toInt() and 255) shl 8)

/** ATT read/write replies omit the handle. A timeout retires the entire bearer before another request. */
internal class ATTBearer(
    private val mtu: Int,
    private val send: (ByteArray) -> Unit,
    private val close: (Boolean, Boolean) -> Unit,
    private val current: () -> Boolean
) {
    private class Pending(val request: ByteArray, val opcode: Int) {
        val done = CountDownLatch(1)
        var response: ByteArray? = null
    }
    private val lock = ReentrantLock()
    private val writeLock = Any()
    private val retired = AtomicBoolean()
    private var pending: Pending? = null
    private class GroupReply(val handle: Int) {
        val done = CountDownLatch(1)
        var accepted = false
        var value: ByteArray? = null
    }
    private var groupReply: GroupReply? = null
    // The indication has no transaction ID. A late reply must not complete a later query.
    @Volatile private var groupTimedOut = false
    val canReadGroup get() = !groupTimedOut && mtu >= 128 && isCurrent
    val isCurrent: Boolean get() = !retired.get() && current()

    // Only checks before entering the socket write can prove a one-shot request never went out.
    private fun requireAdmission(canSend: () -> Boolean) {
        if (!isCurrent || !canSend()) throw ATTFailure("ATT request retired", retryable = true, notSent = true)
    }

    private fun transmit(pdu: ByteArray, canSend: () -> Boolean = { true }) = synchronized(writeLock) {
        requireAdmission(canSend)
        send(pdu.copyOf())
    }

    fun command(pdu: ByteArray, canSend: () -> Boolean): Boolean = lock.withLock {
        if (!isCurrent || pdu.size < 3 || pdu[0] != 0x52.toByte() || pdu.u16(1) == 0 || pdu.size > mtu || !canSend()) return false
        try { transmit(pdu, canSend); isCurrent && canSend() }
        catch (error: Exception) { retire(error is java.io.IOException); false }
    }

    fun request(pdu: ByteArray, opcode: Int, timeoutMillis: Long = 2000,
                beforeTimeoutClose: () -> Unit = {}, canSend: () -> Boolean = { true }): ByteArray = lock.withLock {
        val validRequest = when (pdu.firstOrNull()?.toInt()) {
            6 -> opcode == 7 && (pdu.size == 23 || pdu.isFindMyServiceLookup())
            8 -> pdu.size == 7 && opcode == 9
            0x0a -> pdu.size == 3 && pdu.u16(1) != 0 && opcode == 0x0b
            0x12 -> pdu.size >= 3 && pdu.u16(1) != 0 && opcode == 0x13
            else -> false
        }
        if (!validRequest || pdu.size > mtu || timeoutMillis !in 1..2000) throw ATTFailure("Invalid ATT request", notSent = true)
        requireAdmission(canSend)
        val waiting = Pending(pdu.copyOf(), opcode)
        synchronized(this) { pending = waiting }
        try {
            requireAdmission(canSend)
            transmit(pdu, canSend)
            if (!waiting.done.await(timeoutMillis, TimeUnit.MILLISECONDS)) {
                // An in-flight test can still send one command without a response before retirement.
                try { beforeTimeoutClose() } finally { retire(retryable = true) }
                throw ATTFailure("ATT response timed out", retryable = true)
            }
            synchronized(this) {
                // ATTManager still checks the owner and admission before publishing a completed read.
                val completedRead = waiting.opcode == 0x0b && waiting.response != null
                if ((!isCurrent && !completedRead) || !canSend()) throw ATTFailure("ATT request retired", retryable = true)
                waiting.response?.copyOf() ?: throw ATTFailure("ATT response unavailable", retryable = true)
            }
        } catch (interrupted: InterruptedException) {
            Thread.currentThread().interrupt()
            retire(retryable = true)
            throw ATTFailure("ATT request cancelled", retryable = true)
        } finally {
            synchronized(this) { if (pending === waiting) pending = null }
        }
    }

    /** Serialize the write and indication without taking the request lock on the reader. */
    fun requestCaseGroup(handle: Int, canSend: () -> Boolean): ByteArray? = lock.withLock {
        if (!canReadGroup || handle !in 1..65535) return null
        val reply = GroupReply(handle)
        synchronized(this) { groupReply = reply }
        try {
            val write = byteArrayOf(0x12, handle.toByte(), (handle ushr 8).toByte(), 1, 0x0b, 1)
            if (request(write, 0x13, canSend = canSend)[0].toInt() != 0x13) return null
            reply.done.await(1500, TimeUnit.MILLISECONDS)
            synchronized(this) { reply.value?.takeIf { isCurrent && canSend() } }
        } finally {
            synchronized(this) {
                if (reply.accepted && reply.value == null) groupTimedOut = true
                groupReply = null
            }
        }
    }

    fun receive(pdu: ByteArray) {
        if (!isCurrent) return
        if (pdu.isEmpty() || pdu.size > mtu) { retire(); return }
        if (pdu[0] == 0x1d.toByte()) {
            if (pdu.size < 3) { retire(); return }
            // ATT confirms receipt even for an unknown/invalid handle; no value becomes a settings report.
            try { transmit(byteArrayOf(0x1e)) }
            catch (error: Exception) { retire(error is java.io.IOException); return }
            synchronized(this) {
                val reply = groupReply ?: return
                if (!reply.accepted || !isCurrent || reply.done.count == 0L) return
                if (pdu.u16(1) != reply.handle) return
                val completeFrame = pdu.size == 119 && pdu[3].toInt() == 1
                if (completeFrame && pdu.u16(4) == 0x010c && pdu[6].toInt() == 3)
                    reply.value = pdu.copyOfRange(4, pdu.size)
                // A fragment or unexpected value on this handle fails the one-frame check.
                reply.done.countDown()
            }
            return
        }
        synchronized(this) {
            if (!isCurrent) return
            // Unsolicited notifications cannot satisfy a request.
            if (pdu[0] == 0x1b.toByte() && pdu.size >= 3) return
            val waiting = pending ?: run { retire(); return }
            if (waiting.done.count == 0L) return
            val expected = (pdu[0].toInt() and 255) == waiting.opcode && (waiting.opcode != 0x13 || pdu.size == 1)
            val error = pdu.size == 5 && pdu[0] == 1.toByte() && pdu[1] == waiting.request[0] &&
                if (waiting.request[0] in byteArrayOf(6, 8)) pdu.u16(2) in waiting.request.u16(1)..waiting.request.u16(3)
                else waiting.request.size >= 3 && pdu.u16(2) == waiting.request.u16(1)
            if (!expected && !error) { retire(); return }
            // Arm here, before waking the writer. Both packets can arrive in one reader turn.
            if (expected && waiting.opcode == 0x13 && groupReply?.handle == waiting.request.u16(1))
                groupReply?.accepted = true
            waiting.response = pdu.copyOf()
            waiting.done.countDown()
        }
    }

    fun retire(retryable: Boolean = false, preserveCompletedRead: Boolean = false) {
        synchronized(this) {
            if (!preserveCompletedRead) pending?.response = null
            if (!retired.compareAndSet(false, true)) return
            pending?.done?.countDown()
            groupReply?.done?.countDown()
        }
        close(retryable, preserveCompletedRead)
    }
}
