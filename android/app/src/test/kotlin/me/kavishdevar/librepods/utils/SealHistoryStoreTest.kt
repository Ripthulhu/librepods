/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.utils

import org.junit.Assert.*
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.util.concurrent.Executors

class SealHistoryStoreTest {
    @get:Rule val folder = TemporaryFolder()
    private val a = "a".repeat(64)
    private val b = "b".repeat(64)
    private fun store(pair: String = a) = SealHistoryStore(folder.root, pair)
    private fun entry(n: Int) = SealEntry(
        1_800_000_000_000L + n,
        SealReading(TipSize.entries[n % 6], -0.1234567f, List(20) { it / 7f }),
        SealReading(TipSize.L, 1.25f, List(20) { (it + n) / 3f }),
    )

    @Test fun keepsTheLast64TestsInOrderAcrossReopensAndClearsOnlyThisPair() {
        val original = folder.newFile("hearing-original-$a.bin").apply { writeText("original") }
        assertTrue(store().read().isEmpty())
        val samples = (1..70).map(::entry)
        samples.forEachIndexed { index, sample ->
            assertEquals(samples.take(index + 1).takeLast(64), store().append(sample))
        }
        assertEquals(samples.takeLast(64), store().read())
        assertTrue(store(b).read().isEmpty())
        store(b).append(entry(9))
        store().clear()
        store().clear()
        assertTrue(store().read().isEmpty())
        assertEquals(listOf(entry(9)), store(b).read())
        assertEquals("original", original.readText())
        assertEquals(2, folder.root.listFiles()!!.size)
        assertThrows(IllegalArgumentException::class.java) { store("../other") }
    }

    @Test fun refusesSwappedOrDamagedRecordsUntilExplicitlyCleared() {
        store().append(entry(1))
        val file = folder.root.listFiles()!!.single()
        val bytes = file.readBytes()
        val other = folder.root.resolve(file.name.replace(a, b))
        other.writeBytes(bytes)
        assertThrows(IllegalStateException::class.java) { store(b).read() }
        val corrupt = bytes.clone().also { it[20] = (it[20].toInt() xor 1).toByte() }
        for (invalid in listOf(corrupt, bytes.copyOf(12), bytes + 0.toByte(), ByteArray(100_000))) {
            file.writeBytes(invalid)
            assertThrows(IllegalStateException::class.java) { store().read() }
            assertThrows(IllegalStateException::class.java) { store().append(entry(2)) }
            assertArrayEquals(invalid, file.readBytes())
        }
        store().clear()
        assertEquals(listOf(entry(3)), store().append(entry(3)))
        assertArrayEquals(bytes, other.readBytes())
    }

    @Test fun separateInstancesCannotLoseConcurrentAppends() {
        val pool = Executors.newFixedThreadPool(4)
        try {
            val samples = (1..16).map(::entry)
            val jobs = samples.map { sample -> pool.submit { store().append(sample) } }
            jobs.forEach { it.get() }
            assertEquals(samples, store().read().sortedBy { it.timeMillis })
            assertEquals(1, folder.root.listFiles()!!.size)
        } finally {
            pool.shutdownNow()
        }
    }
}
