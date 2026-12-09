package me.kavishdevar.librepods.core.bluetooth.aacp

import org.junit.Assert.*
import org.junit.Test
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

class ServiceDisconnectTest {
    @Test fun deliberateShutdownClearsOnlyGestureDelegationWithTheFullZeroWord() {
        val first = stemGestureReleasePacket()
        assertArrayEquals(byteArrayOf(4, 0, 4, 0, 9, 0, 0x39, 0, 0, 0, 0), first)
        first[7] = 15
        assertEquals("A previous caller cannot turn a later release into a takeover", 0, stemGestureReleasePacket()[7].toInt())
    }

    @Test fun onlyCompleteServiceFourRequestsCloseAndTheTrailingWordRemainsOpaque() {
        val request = byteArrayOf(2, 0, 4, 0, 0x85.toByte(), 0xff.toByte())
        assertTrue(settingsDisconnectRequest(request))
        for (size in (0..5) + 7) assertFalse(settingsDisconnectRequest(request.copyOf(size)))
        for (offset in 0..3) assertFalse(settingsDisconnectRequest(request.copyOf().also { it[offset] = 9 }))
        assertFalse(settingsDisconnectRequest(byteArrayOf(3, 0, 4, 0, 0, 0)))
        assertFalse(settingsDisconnectRequest(byteArrayOf(4, 0, 4, 0, 0, 0)))
        assertArrayEquals(byteArrayOf(3, 0, 4, 0, 0, 0), settingsDisconnectResponse())
    }

    @Test fun responseFailureStillClosesExactlyOnce() {
        val closed = AtomicInteger()
        assertThrows(IOException::class.java) {
            finishLogicalServiceClose({ throw IOException("write failed") }, { closed.incrementAndGet(); Unit })
        }
        assertEquals(1, closed.get())
    }

    @Test fun aBlockedResponseIsAbortedByIndependentClose() {
        val closed = CountDownLatch(1)
        val attempts = AtomicInteger()
        finishLogicalServiceClose(writeResponse = {
            attempts.incrementAndGet()
            assertTrue("Close must unblock the response", closed.await(2, TimeUnit.SECONDS))
        }, close = { closed.countDown() }, timeoutMillis = 25)
        assertEquals(1, attempts.get())
    }

    @Test fun normalResponseIsWrittenBeforeClosing() {
        val order = mutableListOf<String>()
        finishLogicalServiceClose({ order += "response" }, { order += "close" })
        assertEquals(listOf("response", "close"), order)
    }
}
