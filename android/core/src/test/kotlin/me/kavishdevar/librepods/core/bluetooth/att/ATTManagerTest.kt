package me.kavishdevar.librepods.core.bluetooth.att

import kotlinx.coroutines.cancel
import kotlinx.coroutines.cancelAndJoin
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.withTimeout
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import me.kavishdevar.librepods.core.devices.AirPodsModel
import me.kavishdevar.librepods.core.devices.AppleMetadata
import me.kavishdevar.librepods.core.devices.AppleState
import me.kavishdevar.librepods.core.devices.findMyServiceTarget
import me.kavishdevar.librepods.core.devices.submitSavedSpeakerCheck
import org.junit.Assert.*
import org.junit.Test
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.io.IOException
import java.util.concurrent.CountDownLatch
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import java.util.concurrent.atomic.AtomicBoolean
import java.util.UUID

class ATTManagerTest {
    private fun transparency(): ByteArray = ByteArray(104)

    private class Transport(override val receiveMtu: Int = 256, override val transmitMtu: Int = 256) : ATTTransport {
        @Volatile override var connected = false
        val requests = mutableListOf<ByteArray>()
        val replies = LinkedBlockingQueue<ByteArray>()
        val closed = CountDownLatch(1)
        var connectAction: (() -> Unit)? = null
        var onRead: (() -> Unit)? = null
        var reply: (ByteArray) -> ByteArray? = { null }
        override fun connect() { connectAction?.invoke(); if (closed.count == 0L) error("closed"); connected = true }
        override fun read(buffer: ByteArray): Int {
            onRead?.invoke()
            val pdu = replies.take()
            if (pdu.isEmpty()) return -1
            require(pdu.size <= buffer.size)
            pdu.copyInto(buffer)
            return pdu.size
        }
        override fun write(pdu: ByteArray) {
            check(connected)
            synchronized(requests) { requests += pdu.copyOf() }
            reply(pdu)?.let(replies::put)
        }
        override fun close() { connected = false; closed.countDown(); replies.offer(byteArrayOf()) }
    }

    private fun settingPage(handle: Int = 0x35, properties: Int = 0x0a): ByteArray =
        byteArrayOf(9, 21, 0x30, 0, properties.toByte(), handle.toByte(), (handle ushr 8).toByte()) + ATTHandle.TRANSPARENCY.uuid!!.attBytes()

    private suspend fun silentFixture(
        states: List<Int>,
        properties: Int = 0x16,
        duplicate: Boolean = false,
        mode: Boolean = true,
        discover: Boolean = true,
        test: suspend (ATTManager, Transport, AtomicReference<ATTOwner>) -> Unit,
    ) {
        val socket = Transport()
        val owner = AtomicReference(ATTOwner(Any(), 1))
        val manager = ATTManager({ owner.get() }, { socket })
        val uuid = UUID.fromString("a4120001-95c5-4d6f-9098-0f0b41457e0a").attBytes()
        val fitting = byteArrayOf(9, 21, 0x21, 1, 0x16, 0x22, 1) + ATTHandle.HEARING_AID.uuid!!.attBytes()
        val first = if (mode) byteArrayOf(0x24, 1, properties.toByte(), 0x25, 1) + uuid else byteArrayOf()
        val second = if (duplicate) byteArrayOf(0x28, 1, 0x16, 0x29, 1) + uuid else byteArrayOf()
        val replies = ArrayDeque(states)
        socket.reply = { request -> when (request[0].toInt()) {
            6 -> byteArrayOf(7, 0x20, 1, 0x40, 1)
            8 -> if (request.u16(1) <= 0x121) fitting + first + second else byteArrayOf(1, 8, 0x40, 1, 10)
            10 -> {
                assertEquals(0x125, request.u16(1))
                val value = replies.removeFirst()
                if (value == -1) null else byteArrayOf(11, value.toByte())
            }
            0x52 -> {
                assertEquals(0x125, request.u16(1))
                assertEquals(4, request.size)
                null
            }
            else -> error("Unexpected ATT operation")
        } }
        try {
            // A normal settings request opens and discovers the bearer. No fitting read is needed.
            if (discover) {
                assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
                assertNotNull(manager.sessionToken())
            }
            test(manager, socket, owner)
            assertTrue(replies.isEmpty())
            assertFalse(socket.requests.any { it[0] in byteArrayOf(10, 0x12, 0x52) && it.u16(1) == 0x122 })
        } finally { manager.disconnect() }
    }

    @Test fun findMyUsesOnlyTheExistingBearerAndDiscardsAnOldOwnersResponse() = runBlocking {
        val socket = Transport()
        val owner = AtomicReference(ATTOwner(Any(), 1))
        val manager = ATTManager({ owner.get() }, { socket })
        var replace = false
        socket.reply = { request ->
            if (request.size == 23) byteArrayOf(1, 6, 1, 0, 10)
            else {
                assertArrayEquals(byteArrayOf(6, 1, 0, -1, -1, 0, 0x28, 0x44, -3), request)
                if (replace) owner.set(ATTOwner(Any(), 2))
                byteArrayOf(1, 6, 1, 0, 10)
            }
        }
        try {
            assertEquals(FindMyService.UNAVAILABLE, manager.findMyService { true })
            assertFalse(socket.connected)
            assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertEquals(FindMyService.BUSY, manager.findMyService { false })
            assertEquals(1, socket.requests.size)
            assertEquals(FindMyService.NOT_VISIBLE, manager.findMyService { true })
            replace = true
            assertEquals(FindMyService.UNAVAILABLE, manager.findMyService { true })
            assertEquals(3, socket.requests.size)
        } finally { manager.disconnect() }
    }

    @Test fun leavingFindMyDrainsOneOutstandingReplyAndKeepsSettingsConnected() = runBlocking {
        val socket = Transport()
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        val sent = CompletableDeferred<Unit>()
        socket.reply = { request ->
            if (request.size == 23) byteArrayOf(1, 6, 1, 0, 10)
            else { sent.complete(Unit); null }
        }
        try {
            assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            val original = requireNotNull(manager.sessionToken())
            val check = launch { manager.findMyService { true }; fail("Cancelled read published a result") }
            withTimeout(2000) { sent.await() }
            check.cancel()
            socket.replies.put(byteArrayOf(7, 0x2c, 0, 0x3b, 0))
            withTimeout(2000) { check.join() }
            assertEquals(2, socket.requests.size)
            assertSame(original, manager.sessionToken())
            socket.reply = { byteArrayOf(1, 6, 1, 0, 10) }
            assertEquals(FindMyService.NOT_VISIBLE, manager.findMyService { true })
        } finally { manager.disconnect() }
    }

    @Test fun findMyDropsTheLastPageIfTheOtherEarbudTakesOverOnTheSameConnection() = runBlocking {
        val socket = Transport()
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        val state = AtomicReference(AppleState(controlSession = 1, liveFirmwareMetadata =
            AppleMetadata(model = AirPodsModel.AIRPODS_PRO_3, modelNumber = "A3064")))
        val original = requireNotNull(state.get().findMyServiceTarget)
        socket.reply = { request -> when {
            request.size == 23 -> byteArrayOf(1, 6, 1, 0, 10)
            request[0].toInt() == 6 -> byteArrayOf(7, 0x2c, 0, 0x3b, 0)
            request[0].toInt() == 8 -> {
                state.set(state.get().copy(stemPrimaryGeneration = 1))
                byteArrayOf(1, 8, 0x3b, 0, 10)
            }
            else -> error("Unexpected request")
        } }
        try {
            assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertEquals(FindMyService.UNAVAILABLE, manager.findMyService { state.get().findMyServiceTarget == original })
            assertEquals(3, socket.requests.size)
        } finally { manager.disconnect() }
    }

    // FD44 at synthetic handles. Split the declaration page after the first characteristic
    // so identification has to verify the rest before it can send a command.
    private class CasePeer(mtu: Int) {
        val socket = Transport(receiveMtu = mtu)
        val owner = AtomicReference(ATTOwner(socket, 1))
        val manager = ATTManager({ owner.get() }, { socket })
        val members = byteArrayOf(0x12, 0x42, 1, 1, 0x0b, 1)
        val confirm = byteArrayOf(0x1e)
        val ack = byteArrayOf(0x13)
        // The transport removes the framing byte. Serial and address validation runs separately.
        val group = byteArrayOf(12, 1, 3) + ByteArray(112) { it.toByte() }
        val indication = byteArrayOf(0x1d, 0x42, 1, 1) + group
        var slots = 5

        private fun entry(slot: Int): ByteArray {
            val decl = 0x41 + (slot - 1) * 3
            val uuid = UUID.fromString("4f86000$slot-943b-49ef-bed4-2f730304427a")
            return byteArrayOf(decl.toByte(), 1, 0x28, (decl + 1).toByte(), 1) + uuid.attBytes()
        }

        fun reply(request: ByteArray): ByteArray? = when {
            request.size == 23 -> byteArrayOf(1, 6, 1, 0, 10) // No settings data needed.
            request.isFindMyServiceLookup() -> byteArrayOf(7, 0x40, 1, 0x4f, 1)
            request[0].toInt() == 8 -> when (request.u16(1)) {
                0x140 -> byteArrayOf(9, 21) + entry(1)
                0x142 -> (2..slots).fold(byteArrayOf(9, 21)) { page, n -> page + entry(n) }
                else -> byteArrayOf(1, 8, 0x4f, 1, 10)
            }
            request.contentEquals(members) -> { socket.replies.put(ack); indication }
            request.contentEquals(confirm) -> null
            else -> error("Unexpected ATT operation")
        }

        fun assertExchange(vararg expected: ByteArray) {
            val actual = synchronized(socket.requests) { socket.requests.filter { it[0].toInt() !in listOf(6, 8) } }
            assertEquals(expected.map { it.toList() }, actual.map { it.toList() })
        }
    }

    private suspend fun caseFixture(mtu: Int = 128, test: suspend CasePeer.() -> Unit) {
        val peer = CasePeer(mtu)
        peer.socket.reply = peer::reply
        try {
            assertNull(peer.manager.readCaseGroup { true })
            assertFalse(peer.socket.connected)
            assertNull(peer.manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertNotNull(peer.manager.sessionToken())
            peer.test()
        } finally { peer.manager.disconnect() }
    }

    @Test fun caseGroupUsesDiscoveredHandleWithoutSubscriptionOrSettingWrites() = runBlocking {
        caseFixture {
            val token = manager.sessionToken()
            assertArrayEquals(group, manager.readCaseGroup { true })
            assertExchange(members, confirm)
            assertSame(token, manager.sessionToken())
            assertEquals(FindMyService.EXPECTED, manager.findMyService { true })
        }
    }

    @Test fun caseGroupRequiresRoomForOneFrameAndAllFiveDeclarations() = runBlocking {
        caseFixture(127) {
            assertNull(manager.readCaseGroup { true })
            assertExchange()
        }
        caseFixture {
            slots = 4
            assertNull(manager.readCaseGroup { true })
            assertExchange()
        }
    }

    @Test fun caseGroupConfirmsUnrelatedIndicationsButOnlyUsesTheRequestedFrameAfterWriteAck() = runBlocking {
        caseFixture {
            val unrelated = indication.clone().apply { this[1] = 0x45; this[7] = 88 }
            val early = indication.clone().apply { this[7] = 99 }
            socket.reply = {
                if (it.contentEquals(members)) {
                    socket.replies.put(early)
                    socket.replies.put(ack)
                    socket.replies.put(unrelated)
                    socket.replies.put(early.clone().apply { this[0] = 0x1b }) // Notification
                    indication
                } else reply(it)
            }
            val result = manager.readCaseGroup { true }
            assertArrayEquals(group, result)
            assertExchange(members, confirm, confirm, confirm)
        }
    }

    @Test fun failedGroupWriteAndMalformedIndicationsCannotPublish() = runBlocking {
        for (defect in listOf("denied", "short", "fragment", "otherOpcode", "wrongCount")) caseFixture {
            socket.reply = {
                if (!it.contentEquals(members)) reply(it)
                else if (defect == "denied") byteArrayOf(1, 0x12, 0x42, 1, 3)
                else {
                    socket.replies.put(ack)
                    when (defect) {
                        "short" -> indication.copyOf(118)
                        "fragment" -> indication.clone().apply { this[3] = 0 }
                        "otherOpcode" -> indication.clone().apply { this[4] = 0x0b }
                        else -> indication.clone().apply { this[6] = 2 }
                    }
                }
            }
            val result = manager.readCaseGroup { true }
            assertNull(defect, result)
            if (defect == "denied") assertExchange(members)
            else assertExchange(members, confirm)
        }
    }

    @Test fun leavingFindWhileRequestIsInFlightDrainsButNeverPublishes() = runBlocking {
        caseFixture {
            val sent = CompletableDeferred<Unit>()
            socket.reply = {
                if (it.contentEquals(members)) { sent.complete(Unit); null } else reply(it)
            }
            val token = manager.sessionToken()
            val check = launch { manager.readCaseGroup { true }; fail("Cancelled read published a result") }
            withTimeout(3000) { sent.await() }
            check.cancel()
            socket.replies.put(ack)
            socket.replies.put(indication)
            withTimeout(3000) { check.join() }
            assertExchange(members, confirm)
            assertSame(token, manager.sessionToken())
        }
    }

    @Test fun caseGroupRejectsStaleTargetOrReplacementDuringQuery() = runBlocking {
        for (replacement in listOf(false, true)) caseFixture {
            val current = AtomicBoolean(true)
            socket.reply = {
                if (it.contentEquals(members)) {
                    if (replacement) owner.set(ATTOwner(socket, 2)) else current.set(false)
                }
                reply(it)
            }
            assertNull(manager.readCaseGroup { current.get() })
            assertEquals(1, socket.requests.count { it.contentEquals(members) })
        }
    }

    @Test fun caseGroupTimeoutIgnoresALateIndicationAndLeavesOtherReadsUsable() = runBlocking {
        caseFixture {
            val token = manager.sessionToken()
            val confirmed = CountDownLatch(1)
            socket.reply = {
                if (it.contentEquals(confirm)) confirmed.countDown()
                if (it.contentEquals(members)) ack else reply(it)
            }
            val result = manager.readCaseGroup { true }
            assertNull(result)
            assertExchange(members)
            socket.replies.put(indication)
            assertTrue(confirmed.await(2, TimeUnit.SECONDS))
            assertSame(token, manager.sessionToken())
            assertEquals(FindMyService.EXPECTED, manager.findMyService { true })
            assertNull(manager.readCaseGroup { true })
            assertEquals(1, socket.requests.count { it.contentEquals(members) })
        }
    }

    private fun Transport.commands() = requests.filter { it.first().toInt() == 0x52 }.map { it[3].toInt() }

    @Test fun signedReadDoesNotAuthorizeChangingEitherFittingOnTheAttBearer() = runBlocking {
        val signed = ByteBuffer.allocate(104).order(ByteOrder.LITTLE_ENDIAN)
            .put(byteArrayOf(2, 2, 0x60, 0)).putFloat(4, -10f).putFloat(80, -.5f).array()
        val ordinary = byteArrayOf(2, 2, 0x60, 0) + ByteArray(100)
        val handle = ATTHandle.HEARING_AID
        val page = byteArrayOf(9, 21, 0x21, 1, 0x0a, 0x22, 1) + handle.uuid!!.attBytes()
        for ((baseline, target) in listOf(signed to ordinary, ordinary to signed)) {
            val socket = Transport()
            val owner = ATTOwner(Any(), 1)
            val manager = ATTManager({ owner }, { socket })
            socket.reply = { request -> when (request[0].toInt()) {
                6 -> byteArrayOf(7, 0x20, 1, 0x40, 1)
                8 -> if (request.u16(1) <= 0x121) page else byteArrayOf(1, 8, 0x40, 1, 10)
                10 -> byteArrayOf(11) + baseline
                else -> error("A signed profile must stay read-only")
            } }
            try {
                assertArrayEquals(baseline, manager.readCharacteristic(handle))
                val count = socket.requests.size
                val requested = target.copyOf().apply { this[2] = 0x64 }
                assertFalse(manager.writeCharacteristic(handle, requested, baseline) { true })
                assertEquals(count, socket.requests.size)
            } finally { manager.disconnect() }
        }
    }

    @Test fun diagnosticsAreOptionalReadOnlyAndNeverRequestASelfCheck() = runBlocking {
        val uuid = UUID.fromString("a4120002-95c5-4d6f-9098-0f0b41457e0a").attBytes()
        val products = mapOf("ok" to 0x2027, "lightning" to 0x2014, "usb" to 0x2024, "anc" to 0x201b)
        for (scenario in products.keys + listOf("missing", "ambiguous", "notify", "short", "wrongVersion", "lost", "busy", "error", "mtu")) {
            val socket = Transport(receiveMtu = if (scenario == "mtu") 72 else 256)
            var owner = ATTOwner(Any(), 1)
            val manager = ATTManager({ owner }, { socket })
            val props = if (scenario == "notify") 16 else 0x1e
            val first = if (scenario == "missing") byteArrayOf() else byteArrayOf(0x24, 1, props.toByte(), 0x25, 1) + uuid
            val extra = if (scenario == "ambiguous") byteArrayOf(0x28, 1, 2, 0x29, 1) + uuid else byteArrayOf()
            val page = byteArrayOf(9, 21, 0x21, 1, 2, 0x22, 1) + ATTHandle.HEARING_AID.uuid!!.attBytes()
            socket.reply = { pdu -> when (pdu[0].toInt()) {
                6 -> byteArrayOf(7, 0x20, 1, 0x40, 1)
                8 -> if (pdu.u16(1) <= 0x121) page + first + extra else byteArrayOf(1, 8, 0x40, 1, 10)
                10 -> {
                    if (scenario == "lost") owner = ATTOwner(Any(), 2)
                    if (scenario == "error") byteArrayOf(1, 10, 0x25, 1, 2)
                    else byteArrayOf(11, if (scenario == "wrongVersion") 7 else 8) +
                        ByteArray(if (scenario == "short") 69 else 70).apply {
                            this[0] = 1 // Left timestamp only. The right ear has no saved result.
                            this[17] = 2 // Bit 9 of the left result.
                            this[26] = 44
                        }
                }
                else -> error("Unexpected command")
            } }
            try {
                val value = manager.readSavedDiagnostics(products[scenario] ?: 0x2027) { scenario != "busy" }
                assertEquals(scenario, scenario in products, value != null)
                if (value != null) {
                    if (scenario == "anc") {
                        assertEquals(listOf(44, 0, 0), value.left.ancScores)
                        assertNull(value.left.componentFlags)
                    } else {
                        assertEquals(true, value.left.componentFlags?.get("speaker"))
                        assertNull(value.left.ancScores)
                    }
                    assertNull(value.right.componentFlags)
                    assertNull(value.right.ancScores)
                }
                val reads = socket.requests.filter { it.first().toInt() == 10 }
                assertTrue(socket.requests.all { it.first().toInt() in listOf(6, 8, 10) })
                assertTrue(reads.all { it.u16(1) == 0x125 })
                assertEquals(scenario, if (scenario in listOf("missing", "ambiguous", "notify", "busy", "mtu")) 0 else 1, reads.size)
                if (scenario in listOf("short", "error", "wrongVersion")) assertNotNull(manager.sessionToken())
            } finally { manager.disconnect() }
        }
    }

    private fun speakerTransport(
        savedProperties: List<Int> = listOf(2),
        checkProperties: List<Int> = listOf(8),
        mtu: Int = 256,
        respond: () -> ByteArray? = { byteArrayOf(0x13) },
    ): Transport {
        fun declarations(uuid: String, start: Int, properties: List<Int>): ByteArray {
            val id = UUID.fromString(uuid).attBytes()
            return properties.foldIndexed(byteArrayOf()) { i, page, props ->
                val handle = start + i * 2
                page + byteArrayOf((handle - 1).toByte(), 2, props.toByte(), handle.toByte(), 2) + id
            }
        }
        val saved = declarations("a4120002-95c5-4d6f-9098-0f0b41457e0a", 0x31, savedProperties)
        val check = declarations("a4120004-95c5-4d6f-9098-0f0b41457e0a", 0x3a, checkProperties)
        val page = byteArrayOf(9, 21, 0x21, 2, 2, 0x22, 2) + ATTHandle.TRANSPARENCY.uuid!!.attBytes()
        return Transport(receiveMtu = mtu).apply {
            reply = { pdu -> when (pdu[0].toInt()) {
                6 -> byteArrayOf(7, 0x20, 2, 0x40, 2)
                8 -> if (pdu.u16(1) <= 0x221) page + saved + check else byteArrayOf(1, 8, 0x40, 2, 10)
                10 -> when (pdu.u16(1)) {
                    0x222 -> byteArrayOf(11) + transparency()
                    0x231 -> byteArrayOf(11, 8) + ByteArray(70)
                    else -> error("Unexpected diagnostic read")
                }
                0x12 -> respond()
                else -> error("Unexpected diagnostic command")
            } }
        }
    }

    @Test fun speakerCheckIsExplicitAndUsesOnlyTheDiscoveredWriteRequest() = runBlocking {
        for (properties in listOf(0x08, 0x0c)) {
            val socket = speakerTransport(checkProperties = listOf(properties))
            val manager = ATTManager({ ATTOwner(socket, 1) }, { socket })
            try {
                assertFalse(manager.canRequestSpeakerCheck(Any()))
                assertEquals(SpeakerCheckOutcome.NOT_SENT, manager.requestSpeakerCheck(Any()) { true })
                assertFalse(socket.connected)
                assertArrayEquals(transparency(), manager.readCharacteristic(ATTHandle.TRANSPARENCY))
                assertNotNull(manager.readSavedDiagnostics(0x2027) { true })
                val token = requireNotNull(manager.sessionToken())
                assertTrue(manager.canRequestSpeakerCheck(token))
                assertEquals(SpeakerCheckOutcome.NOT_SENT, manager.requestSpeakerCheck(token) { false })
                assertEquals(listOf(6, 8, 8, 10, 10), socket.requests.map { it[0].toInt() })
                assertEquals(SpeakerCheckOutcome.ACCEPTED, manager.requestSpeakerCheck(token) { true })
                assertEquals(6, socket.requests.size)
                assertArrayEquals(byteArrayOf(0x12, 0x3a, 2, 0x31), socket.requests.last())
            } finally { manager.disconnect() }
        }
    }

    @Test fun speakerCheckRequiresUniqueReadableResultsAndAcknowledgedWriteSupport() = runBlocking {
        val transports = listOf(
            speakerTransport(savedProperties = emptyList()),
            speakerTransport(savedProperties = listOf(2, 2)),
            speakerTransport(savedProperties = listOf(0x10)),
            speakerTransport(checkProperties = emptyList()),
            speakerTransport(checkProperties = listOf(8, 8)),
            speakerTransport(checkProperties = listOf(4, 8)),
            speakerTransport(checkProperties = listOf(8, 4)),
            speakerTransport(checkProperties = listOf(4)),
            speakerTransport(checkProperties = listOf(2)),
            speakerTransport(mtu = 72),
        )
        for (socket in transports) {
            val manager = ATTManager({ ATTOwner(socket, 1) }, { socket })
            try {
                manager.readSavedDiagnostics(0x2027) { true }
                val token = requireNotNull(manager.sessionToken())
                assertFalse(manager.canRequestSpeakerCheck(token))
                assertEquals(SpeakerCheckOutcome.NOT_SENT, manager.requestSpeakerCheck(token) { true })
                assertTrue(socket.requests.all { it[0].toInt() in listOf(6, 8, 10) })
            } finally { manager.disconnect() }
        }
    }

    @Test fun speakerCheckRejectsAnOldAttTokenEvenOnTheSameControlLink() = runBlocking {
        val old = speakerTransport()
        val next = speakerTransport()
        val control = ATTOwner(Any(), 1)
        val starts = AtomicInteger()
        val manager = ATTManager({ control }, { if (starts.getAndIncrement() == 0) old else next })
        try {
            assertNotNull(manager.readSavedDiagnostics(0x2027) { true })
            val token = requireNotNull(manager.sessionToken())
            old.close()
            assertEquals(SpeakerCheckOutcome.NOT_SENT, manager.requestSpeakerCheck(token) { true })
            assertEquals(1, starts.get())
            assertNotNull(manager.readSavedDiagnostics(0x2027) { true })
            assertTrue(manager.canRequestSpeakerCheck(requireNotNull(manager.sessionToken())))
            assertFalse(manager.canRequestSpeakerCheck(token))
            assertEquals(SpeakerCheckOutcome.NOT_SENT, manager.requestSpeakerCheck(token) { true })
            assertEquals(2, starts.get())
            assertTrue((old.requests + next.requests).all { it[0].toInt() in listOf(6, 8, 10) })
        } finally { manager.disconnect() }
    }

    @Test fun speakerCheckRechecksAdmissionAndOwnerUnderTransmit() = runBlocking {
        for (replaceOwner in listOf(false, true)) {
            val socket = speakerTransport()
            val revision = AtomicInteger(1)
            val manager = ATTManager({ ATTOwner(socket, revision.get().toLong()) }, { socket })
            try {
                assertNotNull(manager.readSavedDiagnostics(0x2027) { true })
                val token = requireNotNull(manager.sessionToken())
                val admissions = AtomicInteger()
                assertEquals(SpeakerCheckOutcome.NOT_SENT, manager.requestSpeakerCheck(token) {
                    // Manager, bearer, pending request, then the final check under the write lock.
                    if (admissions.incrementAndGet() != 4) true else {
                        if (replaceOwner) revision.incrementAndGet()
                        replaceOwner
                    }
                })
                assertEquals(4, admissions.get())
                assertTrue(socket.requests.all { it[0].toInt() in listOf(6, 8, 10) })
            } finally { manager.disconnect() }
        }
    }

    @Test fun cancelledSpeakerCheckReleasesOnlyAnUnsentRequest() = runBlocking {
        for (stage in listOf("saved", "admission", "sent")) {
            val sent = CompletableDeferred<Unit>()
            val socket = speakerTransport { sent.complete(Unit); byteArrayOf(0x13) }
            val manager = ATTManager({ ATTOwner(socket, 1) }, { socket })
            try {
                assertNotNull(manager.readSavedDiagnostics(0x2027) { true })
                val token = requireNotNull(manager.sessionToken())
                val outcomes = mutableListOf<SpeakerCheckOutcome>()
                val admissions = AtomicInteger()
                val job = launch {
                    val caller = coroutineContext
                    if (stage == "saved") caller.cancel()
                    manager.submitSavedSpeakerCheck(token, {
                        if (stage == "admission" && admissions.incrementAndGet() == 4) caller.cancel()
                        if (stage == "sent" && sent.isCompleted) caller.cancel()
                        true
                    }) { outcomes += it }
                }
                job.join()
                assertTrue(stage, job.isCancelled)
                val dispatched = stage == "sent"
                assertEquals(stage, if (dispatched) 1 else 0, socket.requests.count { it[0] == 0x12.toByte() })
                assertEquals(stage, listOf(if (dispatched) SpeakerCheckOutcome.UNCONFIRMED
                    else SpeakerCheckOutcome.NOT_SENT), outcomes)
            } finally { manager.disconnect() }
        }
    }

    @Test fun speakerCheckRequiresTheExactAckOnTheOriginalSessionAndNeverRetries() = runBlocking {
        for (failure in listOf("denied", "otherHandle", "zeroError", "padded", "socket", "permission",
            "retired", "admission", "timeout")) {
            val allowed = AtomicBoolean(true)
            val owner = AtomicReference(ATTOwner(Any(), 1))
            val socket = speakerTransport {
                when (failure) {
                    "denied" -> byteArrayOf(1, 0x12, 0x3a, 2, 3)
                    "otherHandle" -> byteArrayOf(1, 0x12, 0x3b, 2, 3)
                    "zeroError" -> byteArrayOf(1, 0x12, 0x3a, 2, 0)
                    "padded" -> byteArrayOf(0x13, 0)
                    "socket" -> throw IOException()
                    "permission" -> throw SecurityException()
                    "retired" -> { owner.set(ATTOwner(Any(), 2)); byteArrayOf(0x13) }
                    "timeout" -> null
                    else -> { allowed.set(false); byteArrayOf(0x13) }
                }
            }
            val starts = AtomicInteger()
            val manager = ATTManager({ owner.get() }, { starts.incrementAndGet(); socket })
            try {
                assertNotNull(manager.readSavedDiagnostics(0x2027) { true })
                val token = requireNotNull(manager.sessionToken())
                val expected = if (failure == "denied") SpeakerCheckOutcome.REJECTED else SpeakerCheckOutcome.UNCONFIRMED
                assertEquals(failure, expected, manager.requestSpeakerCheck(token) { allowed.get() })
                assertEquals(1, starts.get())
                assertEquals(listOf(6, 8, 8, 10, 0x12), socket.requests.map { it[0].toInt() })
                assertArrayEquals(byteArrayOf(0x12, 0x3a, 2, 0x31), socket.requests.last())
            } finally { manager.disconnect() }
        }
    }

    @Test fun ordinaryReferenceRequiresFreshOffAndNeverWrites() = runBlocking {
        silentFixture(listOf(1, 3, 0), discover = false) { manager, socket, _ ->
            assertFalse(manager.modeIsOff { false })
            assertTrue(socket.requests.isEmpty())
            assertFalse(manager.modeIsOff { true })
            assertNotNull(manager.sessionToken())
            assertFalse(manager.modeIsOff { true })
            assertTrue(manager.modeIsOff { true })
            assertTrue(socket.commands().isEmpty())
        }
    }

    @Test fun normalSealNeedsNoAttButAnUnconfirmedStopRequiresFreshOff() = runBlocking {
        silentFixture(emptyList(), discover = false) { manager, socket, _ ->
            assertFalse(manager.sealModeReady { false })
            assertTrue(manager.sealModeReady { true })
            assertTrue(socket.requests.isEmpty())
        }
        silentFixture(listOf(0, 1, 4, 1, 3, 0)) { manager, socket, _ ->
            assertEquals(SilentModeResult.UNCONFIRMED, manager.withSilentMode({ true }) {})
            assertFalse(manager.sealModeReady { false })
            assertFalse(manager.sealModeReady { true })
            assertFalse(manager.sealModeReady { true })
            assertTrue(manager.sealModeReady { true })
            assertTrue(manager.sealModeReady { true }) // no second read after verified recovery
            assertEquals(listOf(1, 0), socket.commands())
        }
    }

    @Test fun observedTestModeAlsoBlocksFitUntilFreshOff() = runBlocking {
        silentFixture(listOf(1, 3, 0)) { manager, socket, _ ->
            assertEquals(SilentModeResult.BUSY, manager.withSilentMode({ true }) { fail() })
            assertFalse(manager.sealModeReady { true })
            assertTrue(manager.modeIsOff { true })
            assertTrue(manager.sealModeReady { true })
            assertTrue(socket.commands().isEmpty())
        }
    }

    @Test fun silentModeRequiresUniqueReadAndCommandDeclarationAndFreshZero() = runBlocking {
        val unavailable: suspend (ATTManager, Transport, AtomicReference<ATTOwner>) -> Unit = { manager, socket, _ ->
            assertEquals(SilentModeResult.UNAVAILABLE, manager.withSilentMode({ true }) { fail() })
            assertTrue(socket.commands().isEmpty())
        }
        silentFixture(emptyList(), mode = false, test = unavailable)
        silentFixture(emptyList(), duplicate = true, test = unavailable)
        silentFixture(emptyList(), properties = 0x0a, test = unavailable)
        silentFixture(emptyList(), properties = 0x04, test = unavailable)
        for (state in listOf(1, 3)) silentFixture(listOf(state)) { manager, socket, _ ->
            assertEquals(SilentModeResult.BUSY, manager.withSilentMode({ true }) { fail() })
            assertTrue(socket.commands().isEmpty())
        }
    }

    @Test fun silentModePollsThroughTransitionAndDisarmsHeartbeatBeforeCleanup() = runBlocking {
        silentFixture(listOf(0, 3, 1, 1, 3, 0)) { manager, socket, _ ->
            lateinit var stale: () -> Boolean
            val result = manager.withSilentMode({ true }) { heartbeat ->
                stale = heartbeat
                assertTrue(heartbeat())
                assertEquals(SilentModeResult.BUSY, manager.withSilentMode({ true }) { fail() })
            }
            assertEquals(SilentModeResult.RESTORED, result)
            assertFalse(stale())
            assertEquals(listOf(1, 2, 0), socket.commands())
        }
    }

    @Test fun silentModeCleanupSurvivesCancellationAndLostAdmission() = runBlocking {
        silentFixture(listOf(0, 1, 0)) { manager, socket, _ ->
            val started = CompletableDeferred<Unit>()
            var admitted = true
            val job = launch {
                manager.withSilentMode({ admitted }) {
                    started.complete(Unit)
                    awaitCancellation()
                }
            }
            withTimeout(3_000) { started.await() }
            admitted = false
            job.cancelAndJoin()
            assertEquals(listOf(1, 0), socket.commands())
            assertTrue(manager.sealModeReady { true })
        }
    }

    @Test fun silentModeNeverUsesAReplacementOrClaimsUnverifiedRestoration() = runBlocking {
        silentFixture(listOf(0, 1)) { manager, socket, owner ->
            val result = manager.withSilentMode({ true }) { heartbeat ->
                owner.set(ATTOwner(Any(), 2))
                assertFalse(heartbeat())
            }
            assertEquals(SilentModeResult.UNCONFIRMED, result)
            assertEquals(listOf(1), socket.commands())
        }
        silentFixture(listOf(0, 4, 0)) { manager, socket, _ ->
            assertEquals(SilentModeResult.ENABLE_FAILED, manager.withSilentMode({ true }) { fail() })
            assertEquals(listOf(1, 0), socket.commands())
        }
        silentFixture(listOf(0, -1)) { manager, socket, _ ->
            assertEquals(SilentModeResult.UNCONFIRMED, manager.withSilentMode({ true }) { fail() })
            assertEquals(listOf(1, 0), socket.commands())
            assertNull(manager.sessionToken())
        }
        silentFixture(listOf(0, 1, 4)) { manager, socket, _ ->
            assertEquals(SilentModeResult.UNCONFIRMED, manager.withSilentMode({ true }) {})
            assertEquals(listOf(1, 0), socket.commands())
        }
    }

    private fun script(transport: Transport, initial: ByteArray = transparency(), properties: Int = 0x0a): AtomicReference<ByteArray> {
        val value = AtomicReference(initial.copyOf())
        transport.reply = { request -> when (request[0].toInt() and 255) {
            6 -> byteArrayOf(7, 0x20, 0, 0x40, 0)
            8 -> if (request.u16(1) <= 0x30) settingPage(properties = properties) else byteArrayOf(1, 8, 0x40, 0, 0x0a)
            0x0a -> { assertEquals(0x35, request.u16(1)); byteArrayOf(0x0b) + value.get() }
            0x12 -> { assertEquals(0x35, request.u16(1)); value.set(request.copyOfRange(3, request.size)); byteArrayOf(0x13) }
            0x52 -> { value.set(request.copyOfRange(3, request.size)); null }
            else -> error("Unexpected ATT opcode")
        } }
        return value
    }

    private fun loudSoundScript(transport: Transport, initial: ByteArray = byteArrayOf(0), properties: Int = 6): AtomicReference<ByteArray> {
        val value = AtomicReference(initial.copyOf())
        transport.reply = { request -> when (request[0].toInt() and 255) {
            6 -> byteArrayOf(7, 0x20, 1, 0x40, 1)
            8 -> if (request.u16(1) <= 0x130)
                byteArrayOf(9, 21, 0x30, 1, properties.toByte(), 0x35, 1) +
                    UUID.fromString("a48fec08-3921-43db-82aa-afbce8ebb4fb").attBytes()
                else byteArrayOf(1, 8, 0x40, 1, 0x0a)
            0x0a -> { assertEquals(0x135, request.u16(1)); byteArrayOf(0x0b) + value.get() }
            0x52 -> { assertEquals(0x135, request.u16(1)); value.set(request.copyOfRange(3, request.size)); null }
            else -> error("Unexpected Loud Sound Reduction ATT opcode")
        } }
        return value
    }

    @Test fun loudSoundReductionUsesDiscoveredCommandOnlyHandleAndFreshBooleanReadback() = runBlocking {
        val socket = Transport(48, 48)
        loudSoundScript(socket)
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        try {
            assertFalse(manager.available(ATTHandle.LOUD_SOUND_REDUCTION))
            var baseline = manager.readCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION)!!
            assertArrayEquals(byteArrayOf(0), baseline)
            assertTrue(manager.available(ATTHandle.LOUD_SOUND_REDUCTION))
            assertFalse(manager.available)
            for (value in listOf(1, 0)) {
                val requested = byteArrayOf(value.toByte())
                val before = socket.requests.size
                assertTrue(manager.writeCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION, requested, baseline) { true })
                assertEquals(listOf(0x0a, 0x52, 0x0a), socket.requests.drop(before).map { it[0].toInt() and 255 })
                assertArrayEquals(requested, manager.readCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION))
                baseline = requested
            }
            assertFalse(socket.requests.any { it[0] == 0x12.toByte() || it.size >= 3 && it.u16(1) == 0x1b })
        } finally { manager.disconnect() }
    }

    @Test fun loudSoundReductionReadOnlyCharacteristicCannotBecomeWritable() = runBlocking {
        val socket = Transport(48, 48)
        loudSoundScript(socket, properties = 2)
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        try {
            val baseline = manager.readCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION)!!
            assertFalse(manager.available(ATTHandle.LOUD_SOUND_REDUCTION))
            assertFalse(manager.writeCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION, byteArrayOf(1), baseline) { true })
            assertFalse(socket.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
        } finally { manager.disconnect() }
    }

    @Test fun loudSoundReductionRejectsMalformedReadsAndWrites() = runBlocking {
        val invalidValues = listOf(byteArrayOf(), byteArrayOf(2), byteArrayOf(-1), byteArrayOf(0, 0), ByteArray(104))
        for (invalid in invalidValues) {
            val socket = Transport()
            val value = loudSoundScript(socket)
            val owner = ATTOwner(Any(), 1)
            val manager = ATTManager({ owner }, { socket })
            try {
                val baseline = manager.readCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION)!!
                val before = socket.requests.size
                assertFalse(manager.writeCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION, invalid, baseline) { true })
                assertFalse(manager.writeCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION, byteArrayOf(1), invalid) { true })
                assertEquals(before, socket.requests.size)
                value.set(invalid)
                assertNull(manager.readCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION))
                assertFalse(manager.canRetryRead())
                assertFalse(socket.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
            } finally { manager.disconnect() }
        }
    }

    @Test fun loudSoundReductionCannotConfirmAnUnchangedOrMalformedReadbackOrAChangedBaseline() = runBlocking {
        for (failure in listOf("unchanged", "malformed", "baseline")) {
            val socket = Transport()
            val value = loudSoundScript(socket)
            val owner = ATTOwner(Any(), 1)
            val manager = ATTManager({ owner }, { socket })
            try {
                val baseline = manager.readCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION)!!
                val base = socket.reply
                socket.reply = { request -> if (request[0] == 0x52.toByte()) {
                    value.set(if (failure == "malformed") byteArrayOf(2) else baseline)
                    null
                } else base(request) }
                if (failure == "baseline") value.set(byteArrayOf(1))
                assertFalse(manager.writeCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION, byteArrayOf(1), baseline) { true })
                assertEquals(if (failure == "baseline") 0 else 1, socket.requests.count { it[0] == 0x52.toByte() })
                if (failure != "baseline") {
                    assertFalse(manager.canRetryRead())
                    assertNull(manager.readCharacteristic(ATTHandle.LOUD_SOUND_REDUCTION))
                }
            } finally { manager.disconnect() }
        }
    }

    @Test fun dynamicDiscoveryRequiresFullFreshReadBeforeVerifiedWrite() = runBlocking {
        val socket = Transport()
        script(socket)
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        try {
            assertFalse(manager.available)
            assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, transparency(), transparency()) { true })
            val baseline = manager.readCharacteristic(ATTHandle.TRANSPARENCY)!!
            assertTrue(manager.available)
            val token = manager.sessionToken()
            val next = baseline.copyOf().also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putFloat(36, .25f) }
            assertTrue(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, next, baseline) { manager.ownsSession(token) })
            assertArrayEquals(next, manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertTrue(socket.requests.filter { it[0] == 0x12.toByte() }.all { it.u16(1) == 0x35 })
            assertFalse(socket.requests.any { it[0] in byteArrayOf(2, 0x16, 0x18) })
        } finally { manager.disconnect() }
    }

    @Test fun aBusyReadCannotConsumeAnAttemptBeforeAttAdmission() = runBlocking {
        val socket = Transport().also { script(it) }
        val owner = ATTOwner(Any(), 1)
        var attempts = 0
        var starts = 0
        val manager = ATTManager({ owner }, { starts++; socket })
        try {
            assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY, { false }) { attempts++ })
            assertEquals(0, attempts)
            assertEquals(0, starts)
            assertNotNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY, { true }) { attempts++ })
            assertEquals(1, attempts)
            assertEquals(1, starts)
        } finally { manager.disconnect() }
    }

    @Test fun commandOnlyPropertyStillRequiresActualReadbackAndReadOnlyPropertyNeverWrites() = runBlocking {
        for (properties in listOf(2, 6)) {
            val socket = Transport()
            script(socket, properties = properties)
            val owner = ATTOwner(Any(), 1)
            val manager = ATTManager({ owner }, { socket })
            try {
                val baseline = manager.readCharacteristic(ATTHandle.TRANSPARENCY)!!
                val next = baseline.copyOf().also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putFloat(100, .5f) }
                assertEquals(properties == 6, manager.available)
                assertEquals(properties == 6, manager.writeCharacteristic(ATTHandle.TRANSPARENCY, next, baseline) { true })
                assertEquals(properties == 6, socket.requests.any { it[0] == 0x52.toByte() })
            } finally { manager.disconnect() }
        }
    }

    @Test fun protectedReadErrorDoesNotRetryOrClaimAvailability() = runBlocking {
        val socket = Transport()
        script(socket)
        val base = socket.reply
        socket.reply = { request -> if (request[0] == 0x0a.toByte()) byteArrayOf(1, 0x0a, 0x35, 0, 0x0e) else base(request) }
        val starts = AtomicInteger()
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { starts.incrementAndGet(); socket })
        assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
        assertFalse(manager.available)
        assertTrue(socket.closed.await(1, TimeUnit.SECONDS))
        repeat(3) { assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY)) }
        assertEquals(1, starts.get())
        assertFalse(socket.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
    }

    @Test fun transportLossCanReadOnOneFreshBearerWithoutChangingTheOwner() = runBlocking {
        for (failure in listOf("connect", "eof", "timeout")) {
            val old = Transport().also { script(it) }
            val base = old.reply
            if (failure == "connect") old.connectAction = { throw IOException("Temporary transport loss") }
            else old.reply = { request -> if (request[0] == 0x0a.toByte()) {
                if (failure == "eof") byteArrayOf() else null
            } else base(request) }
            val next = Transport().also { script(it) }
            val owner = ATTOwner(Any(), 1)
            val starts = AtomicInteger()
            val manager = ATTManager({ owner }, { if (starts.getAndIncrement() == 0) old else next })
            try {
                assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
                assertTrue(old.closed.await(1, TimeUnit.SECONDS))
                assertTrue(manager.canRetryRead())
                assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY, { false }))
                assertEquals(1, starts.get())
                assertArrayEquals(transparency(), manager.readCharacteristic(ATTHandle.TRANSPARENCY))
                assertTrue(manager.available)
                assertEquals(2, starts.get())
                assertTrue(next.requests.any { it[0] == 6.toByte() })
                assertFalse(next.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
            } finally { manager.disconnect() }
        }
    }

    @Test fun repeatedTransportLossExhaustsTheSameOwnerBudget() = runBlocking {
        val owner = AtomicReference(ATTOwner(Any(), 1))
        val starts = AtomicInteger()
        val manager = ATTManager({ owner.get() }, {
            starts.incrementAndGet()
            Transport().apply { connectAction = { throw IOException("Offline") } }
        })
        repeat(5) { assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY)) }
        assertEquals(3, starts.get())
        assertFalse(manager.canRetryRead())
        owner.set(ATTOwner(Any(), 2))
        assertFalse(manager.canRetryRead())
        assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
        assertEquals(4, starts.get())
        manager.disconnect()
    }

    @Test fun completedReadSurvivesPeerCloseWithoutKeepingTheBearerWritable() = runBlocking {
        val old = Transport().also { script(it) }
        val base = old.reply
        old.reply = { request -> if (request[0] == 0x0a.toByte()) {
            old.replies.put(base(request)!!)
            old.replies.put(byteArrayOf())
            assertTrue(old.closed.await(1, TimeUnit.SECONDS))
            null
        } else base(request) }
        val next = Transport().also { script(it) }
        val owner = ATTOwner(Any(), 1)
        val starts = AtomicInteger()
        val manager = ATTManager({ owner }, { if (starts.getAndIncrement() == 0) old else next })
        try {
            assertArrayEquals(transparency(), manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertFalse(manager.available)
            assertNull(manager.sessionToken())
            assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, transparency(), transparency()) { true })
            assertTrue(manager.canRetryRead())
            assertArrayEquals(transparency(), manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertTrue(manager.available)
            assertEquals(2, starts.get())
        } finally { manager.disconnect() }
    }

    @Test fun closedReadCannotSurviveExplicitCancellationOwnerChangeOrInvalidValue() = runBlocking {
        for (failure in listOf("disconnect", "owner", "admission", "truncated", "rejected")) {
            val socket = Transport().also { script(it) }
            val base = socket.reply
            val owner = AtomicReference(ATTOwner(Any(), 1))
            var admitted = true
            lateinit var manager: ATTManager
            socket.reply = { request -> if (request[0] == 0x0a.toByte()) {
                socket.replies.put(when (failure) {
                    "truncated" -> byteArrayOf(0x0b) + ByteArray(103)
                    "rejected" -> byteArrayOf(1, 0x0a, 0x35, 0, 0x0e)
                    else -> base(request)!!
                })
                socket.replies.put(byteArrayOf())
                assertTrue(socket.closed.await(1, TimeUnit.SECONDS))
                if (failure == "disconnect") manager.disconnect()
                if (failure == "owner") owner.set(ATTOwner(Any(), 2))
                if (failure == "admission") admitted = false
                null
            } else base(request) }
            manager = ATTManager({ owner.get() }, { socket })
            try {
                assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY, { admitted }))
                assertFalse(manager.available)
                assertNull(manager.sessionToken())
                assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, transparency(), transparency()) { true })
                if (failure != "owner" && failure != "admission") assertFalse(manager.canRetryRead())
            } finally { manager.disconnect() }
        }
    }

    @Test fun completedReadSurvivesSocketLossBeforeReaderObservesEof() = runBlocking {
        val socket = Transport().also { script(it) }
        val base = socket.reply
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        val replying = AtomicBoolean()
        val nextRead = CountDownLatch(1)
        socket.onRead = { if (replying.get()) nextRead.countDown() }
        socket.reply = { request -> if (request[0] == 0x0a.toByte()) {
            replying.set(true)
            socket.replies.put(base(request)!!)
            // The reader consumed the reply, then blocked on the next read before transport loss.
            assertTrue(nextRead.await(1, TimeUnit.SECONDS))
            socket.connected = false
            null
        } else base(request) }
        try {
            assertArrayEquals(transparency(), manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertFalse(manager.available)
            assertNull(manager.sessionToken())
        } finally { manager.disconnect() }
    }

    @Test fun closeAfterPreWriteReadNeverSendsOrQuarantinesAnUnsentWrite() = runBlocking {
        val socket = Transport().also { script(it) }
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        try {
            val baseline = manager.readCharacteristic(ATTHandle.TRANSPARENCY)!!
            val next = baseline.copyOf().also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putFloat(36, .25f) }
            val base = socket.reply
            socket.reply = { request -> if (request[0] == 0x0a.toByte()) {
                socket.replies.put(base(request)!!)
                socket.replies.put(byteArrayOf())
                assertTrue(socket.closed.await(1, TimeUnit.SECONDS))
                null
            } else base(request) }
            assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, next, baseline) { true })
            assertTrue(manager.canRetryRead())
            assertFalse(manager.available)
            assertFalse(socket.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
        } finally { manager.disconnect() }
    }

    @Test fun completedReadbackFollowedByCloseCannotConfirmOrRetryAWrite() = runBlocking {
        val socket = Transport().also { script(it) }
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        try {
            val baseline = manager.readCharacteristic(ATTHandle.TRANSPARENCY)!!
            val next = baseline.copyOf().also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putFloat(36, .25f) }
            val base = socket.reply
            var written = false
            socket.reply = { request ->
                if (request[0] == 0x12.toByte()) written = true
                if (request[0] == 0x0a.toByte() && written) {
                    socket.replies.put(base(request)!!)
                    socket.replies.put(byteArrayOf())
                    assertTrue(socket.closed.await(1, TimeUnit.SECONDS))
                    null
                } else base(request)
            }
            assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, next, baseline) { true })
            assertFalse(manager.canRetryRead())
            assertFalse(manager.available)
            assertEquals(1, socket.requests.count { it[0] == 0x12.toByte() })
        } finally { manager.disconnect() }
    }

    @Test fun malformedAndSecurityResponsesCannotOpenAReplacementBearer() = runBlocking {
        val replies = listOf(
            byteArrayOf(1, 0x0a, 0x35, 0, 5), byteArrayOf(1, 0x0a, 0x35, 0, 8),
            byteArrayOf(1, 0x0a, 0x35, 0, 0x0f), byteArrayOf(0x0b) + ByteArray(103), byteArrayOf(0x13)
        )
        for (response in replies) {
            val socket = Transport().also { script(it) }
            val base = socket.reply
            socket.reply = { if (it[0] == 0x0a.toByte()) response else base(it) }
            val owner = ATTOwner(Any(), 1)
            val starts = AtomicInteger()
            val manager = ATTManager({ owner }, { starts.incrementAndGet(); socket })
            assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertFalse(manager.canRetryRead())
            repeat(3) { assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY)) }
            assertEquals(1, starts.get())
            assertTrue(socket.closed.await(1, TimeUnit.SECONDS))
        }
    }

    @Test fun uncertainWriteNeverRetriesOrEnablesReadRecovery() = runBlocking {
        val socket = Transport().also { script(it) }
        val owner = ATTOwner(Any(), 1)
        val starts = AtomicInteger()
        val manager = ATTManager({ owner }, { starts.incrementAndGet(); socket })
        val baseline = manager.readCharacteristic(ATTHandle.TRANSPARENCY)!!
        val next = baseline.copyOf().also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putFloat(36, .25f) }
        val base = socket.reply
        socket.reply = { if (it[0] == 0x12.toByte()) null else base(it) }
        assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, next, baseline) { true })
        assertFalse(manager.canRetryRead())
        assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
        assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, next, baseline) { true })
        assertEquals(1, starts.get())
        assertEquals(1, socket.requests.count { it[0] == 0x12.toByte() })
        assertTrue(socket.closed.await(1, TimeUnit.SECONDS))
    }

    @Test fun cancelledReadDoesNotReopenUntilAnAdmittedReadAndCannotPublishItsLateReply() = runBlocking {
        val old = Transport().also { script(it) }
        val entered = CountDownLatch(1)
        val base = old.reply
        old.reply = { if (it[0] == 0x0a.toByte()) { entered.countDown(); null } else base(it) }
        val expected = transparency().also { ByteBuffer.wrap(it).order(ByteOrder.LITTLE_ENDIAN).putFloat(36, .25f) }
        val next = Transport().also { script(it, initial = expected) }
        val owner = ATTOwner(Any(), 1)
        val starts = AtomicInteger()
        val manager = ATTManager({ owner }, { if (starts.getAndIncrement() == 0) old else next })
        val read = launch { manager.readCharacteristic(ATTHandle.TRANSPARENCY) }
        while (entered.count != 0L) kotlinx.coroutines.yield()
        read.cancelAndJoin()
        try {
            assertTrue(old.closed.await(1, TimeUnit.SECONDS))
            assertTrue(manager.canRetryRead())
            assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY, { false }))
            assertEquals(1, starts.get())
            old.replies.offer(byteArrayOf(0x0b) + transparency())
            assertArrayEquals(expected, manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            assertEquals(2, starts.get())
            assertTrue(manager.available)
        } finally { manager.disconnect() }
    }

    @Test fun negotiatedMtuNeverSplitsAWriteOrPadsATruncatedRead() = runBlocking {
        for ((rx, tx) in listOf(47 to 256, 256 to 47, 48 to 256, 256 to 106)) {
            val socket = Transport(rx, tx)
            script(socket, initial = if (minOf(rx, tx) == 48) ByteArray(47) else transparency())
            val owner = ATTOwner(Any(), 1)
            val manager = ATTManager({ owner }, { socket })
            try {
                val baseline = manager.readCharacteristic(ATTHandle.TRANSPARENCY)
                if (minOf(rx, tx) < 105) assertNull(baseline)
                assertFalse(manager.available)
                assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, transparency(), transparency()) { true })
                assertFalse(socket.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
                assertTrue(socket.requests.all { it.size <= minOf(rx, tx) })
            } finally { manager.disconnect() }
        }
    }

    @Test fun cancellationClosesOnlyPendingAttSocketAndRetiredOwnerCannotPublishOrWrite() = runBlocking {
        val old = Transport()
        val entered = CountDownLatch(1)
        old.connectAction = { entered.countDown(); old.closed.await(2, TimeUnit.SECONDS) }
        val owner = AtomicReference(ATTOwner(Any(), 1))
        val next = Transport().also { script(it) }
        val starts = AtomicInteger()
        val manager = ATTManager({ owner.get() }, { if (starts.getAndIncrement() == 0) old else next })
        val read = launch { assertNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY)) }
        while (entered.count != 0L) kotlinx.coroutines.yield()
        read.cancelAndJoin()
        assertTrue(old.closed.await(1, TimeUnit.SECONDS))
        assertFalse(manager.available)
        owner.set(ATTOwner(Any(), 2))
        try {
            assertNotNull(manager.readCharacteristic(ATTHandle.TRANSPARENCY))
            val token = manager.sessionToken()
            owner.set(ATTOwner(Any(), 3))
            assertFalse(manager.ownsSession(token))
            assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, transparency(), transparency()) { true })
            assertFalse(next.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
        } finally { manager.disconnect() }
    }

    @Test fun admissionChangingDuringFreshReadPreventsWrite() = runBlocking {
        val socket = Transport()
        script(socket)
        val owner = ATTOwner(Any(), 1)
        val manager = ATTManager({ owner }, { socket })
        var admitted = true
        try {
            val baseline = manager.readCharacteristic(ATTHandle.TRANSPARENCY)!!
            val base = socket.reply
            socket.reply = { request -> base(request).also { if (request[0] == 0x0a.toByte()) admitted = false } }
            assertFalse(manager.writeCharacteristic(ATTHandle.TRANSPARENCY, baseline, baseline) { admitted })
            assertFalse(socket.requests.any { it[0] in byteArrayOf(0x12, 0x52) })
        } finally { manager.disconnect() }
    }
}
