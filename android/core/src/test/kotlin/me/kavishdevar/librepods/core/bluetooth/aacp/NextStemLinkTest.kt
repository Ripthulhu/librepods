/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.bluetooth.aacp

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class NextStemLinkTest {
    @Test fun automaticNeedsAnObservedDropAndNeverCarriesAnAttemptToTheNextControlSocket() {
        var time = 0L
        val link = NextStemLink { time }
        assertNull(link.take(automatic = true))
        link.disconnected(classic = false, automatic = true)
        assertNull(link.take(automatic = true))
        link.disconnected(classic = true, automatic = true)
        time += 86_400_000L
        val first = requireNotNull(link.take(automatic = true))
        assertEquals(time + 12_000L, first.until)
        assertTrue(link.claim(first, true))
        assertFalse(link.claim(first, true))
        assertNull(link.take(automatic = true))
        link.disconnected(classic = true, automatic = true)
        assertNull(link.take(automatic = false))
        assertNull(link.take(automatic = true))
        link.disconnected(classic = true, automatic = true)
        link.cancel()
        assertNull(link.take(automatic = true))
        link.disconnected(classic = true, automatic = true)
        assertEquals(time + 12_000L, link.take(automatic = true)?.until)
    }

    @Test fun onlyOneFullReconnectWithinTheConsentWindowCanUseTheRequest() {
        var time = 20L
        val link = NextStemLink { time }
        link.disconnected(true)
        assertNull(link.take())
        link.arm()
        link.disconnected(false)
        assertNull(link.take())
        link.disconnected(true)
        assertNull(link.take())
        link.arm()
        link.disconnected(true)
        link.cancel()
        assertNull(link.take())
        link.arm()
        link.disconnected(true)
        time += 120_000L
        assertNull(link.take())
        link.arm()
        link.disconnected(true)
        link.disconnected(false)
        assertEquals(time + 120_000L, link.take()?.until)
        assertNull(link.take())
    }

    @Test fun delayedHandshakeCannotOutliveTheLinkConsentOrDeadline() {
        var time = 30L
        val link = NextStemLink { time }
        fun fresh(): NextStemLink.Attempt {
            link.disconnected(classic = true, automatic = true)
            return requireNotNull(link.take(automatic = true))
        }
        val expired = fresh()
        time = expired.until
        assertFalse(link.claim(expired, true))
        val revoked = fresh()
        link.cancel()
        assertFalse(link.claim(revoked, true))
        val changed = fresh()
        assertFalse(link.claim(changed, false))
        assertFalse(link.claim(changed, true))
        val stale = fresh()
        val replacement = fresh()
        assertFalse(link.claim(stale, true))
        assertTrue(link.claim(replacement, true))
        link.arm()
        time += 119_900
        link.disconnected(true)
        val manual = requireNotNull(link.take())
        time += 101
        assertFalse(link.claim(manual, false))
    }
}
