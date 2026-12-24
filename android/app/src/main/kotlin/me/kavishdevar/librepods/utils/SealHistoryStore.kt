/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import java.io.DataInputStream
import java.io.File
import java.nio.ByteBuffer
import java.nio.file.Files
import java.nio.file.StandardCopyOption
import java.util.zip.CRC32

/** One private file per verified pair. Entries stay in test order even if the clock changes. */
internal class SealHistoryStore(directory: File, private val pair: String) {
    init {
        require(pair.matches(Regex("[0-9a-f]{64}")))
    }

    private val file = File(directory, "seal-history-$pair.bin").toPath()

    fun read(): List<SealEntry> = synchronized(lock) {
        if (Files.notExists(file)) return@synchronized emptyList()
        val size = Files.size(file)
        val payload = size - 1 - Int.SIZE_BYTES
        val count = payload / ENTRY_SIZE
        check(count in 1L..LIMIT.toLong() && payload % ENTRY_SIZE == 0L)
        val bytes = ByteArray(size.toInt())
        DataInputStream(Files.newInputStream(file)).use {
            it.readFully(bytes)
            check(it.read() == -1)
        }
        val data = ByteBuffer.wrap(bytes)
        check(data.get().toInt() == VERSION && data.getInt(bytes.size - Int.SIZE_BYTES) == checksum(bytes))
        fun ear(): SealReading {
            val tip = checkNotNull(sizes.getOrNull(data.get().toInt()))
            return SealReading(tip, data.float, List(BINS) { data.float })
        }
        List(count.toInt()) { SealEntry(data.long, ear(), ear()) }
    }

    fun append(entry: SealEntry): List<SealEntry> = synchronized(lock) {
        val updated = read().takeLast(LIMIT - 1) + entry
        val data = ByteBuffer.allocate(1 + updated.size * ENTRY_SIZE + Int.SIZE_BYTES)
        data.put(VERSION.toByte())
        for (sample in updated) {
            data.putLong(sample.timeMillis)
            for (ear in listOf(sample.left, sample.right)) {
                val code = sizes.indexOf(ear.tip)
                check(code >= 0 && ear.powers.size == BINS)
                data.put(code.toByte())
                data.putFloat(ear.score)
                ear.powers.forEach { data.putFloat(it) }
            }
        }
        data.putInt(checksum(data.array()))
        val temp = Files.createTempFile(file.parent, "seal-", ".pending")
        try {
            Files.write(temp, data.array())
            Files.move(temp, file, StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING)
        } finally {
            Files.deleteIfExists(temp)
        }
        updated
    }

    fun clear() {
        synchronized(lock) { Files.deleteIfExists(file) }
    }

    private fun checksum(bytes: ByteArray) = CRC32().apply {
        update(pair.toByteArray())
        update(bytes, 0, bytes.size - Int.SIZE_BYTES)
    }.value.toInt()

    private companion object {
        const val VERSION = 1
        const val LIMIT = 64
        const val BINS = 20
        const val ENTRY_SIZE = Long.SIZE_BYTES + 2 * (1 + Float.SIZE_BYTES * (1 + BINS))
        // Stable on-disk codes independent of the order in the size picker.
        val sizes = listOf(TipSize.UNKNOWN, TipSize.XXS, TipSize.XS, TipSize.S, TipSize.M, TipSize.L)
        val lock = Any()
    }
}
