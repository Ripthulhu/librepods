# Source excerpts: existing MTIC receive path

Pinned repository commit: `bc556f1111cf98b838dd7d57e4605353ce15517e`.
Static source audit only; no app execution, packet transmission, or configuration changes.

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/AACPManager.kt

Lines 130–164:

```kotlin
    @Volatile var microphonePacketCallback: ((BluetoothSocket, ByteArray) -> Unit)? = null
    @Volatile var shortMotionPublished: (() -> Boolean)? = null
    @Volatile private var firmwareProbe: Pair<BluetoothSocket, FirmwareOfferProbe>? = null
    val firmwareHistory by lazy { FirmwareUpdateHistory(device.context, device.macAddress.value) }
    private val updateController = lazy {
        FirmwareUpdateController(firmwareHistory, ::sendAudioPacket, resumeDevice = device.bluetoothDevice,
            onBatteryHealth = { expected, reading ->
                connectionScope?.launch {
                    publishForTransport(this@AACPManager, expected, ::captureSettingsSocket) {
                        device.onBatteryHealthReported(reading)
                    }
                }
            })
    }
    val firmwareOperation get() = updateController.value.operation
    val firmwareProgress get() = updateController.value.progress

    @android.annotation.SuppressLint("MissingPermission")
    private fun firmwareSettingsSocket(): BluetoothSocket? = captureSettingsSocket()?.takeIf {
        firmwareProbe == null && device.metadata.value.model == AirPodsModel.AIRPODS_PRO_3 &&
            device.bluetoothDevice.bondState == BluetoothDevice.BOND_BONDED
    }

    @Synchronized fun beginFirmwareSession(asset: FirmwareAsset? = null, caseOnly: Boolean = false,
        explicitCaseRetry: Boolean = false): Boolean {
        val scope = connectionScope ?: return false
        val expected = firmwareSettingsSocket() ?: return false
        return updateController.value.begin(expected, asset, scope, caseOnly, explicitCaseRetry = explicitCaseRetry)
    }

    @Synchronized fun readFirmwareVersions(): Boolean {
        val scope = connectionScope ?: return false
        val expected = firmwareSettingsSocket() ?: return false
        return updateController.value.refreshVersions(expected, scope)
    }
```

Lines 180–205:

```kotlin
    suspend fun probeFirmwareOffer(offer: FirmwareOffer, expected: BluetoothSocket): FirmwareOfferResult = withContext(Dispatchers.IO) {
        val probe = synchronized(this@AACPManager) {
            if (captureSettingsSocket() !== expected || device.bluetoothDevice.bondState != BluetoothDevice.BOND_BONDED)
                return@withContext FirmwareOfferResult(FirmwareOfferOutcome.UNAVAILABLE)
            if (device.metadata.value.model != AirPodsModel.AIRPODS_PRO_3)
                return@withContext FirmwareOfferResult(FirmwareOfferOutcome.INCOMPATIBLE)
            val lastChange = firmwareRouteChangedAt
            if (firmwareProbe != null || SystemClock.elapsedRealtime() - lastChange < 5_000 ||
                !updateController.value.releaseReadOnly())
                return@withContext FirmwareOfferResult(FirmwareOfferOutcome.BUSY)
            val session = FirmwareOfferProbe(nextFirmwareAsset, { Log.i("LibrePodsFirmware", it) }) { packet ->
                sendAudioPacket(expected, packet) {
                    check(firmwareRouteChangedAt == lastChange && captureSettingsSocket() === expected)
                }
            }
            nextFirmwareAsset = nextFirmwareAsset % 65534 + 1
            firmwareProbe = expected to session
            session
        }
        try { probe.run(offer) } finally {
            synchronized(this@AACPManager) {
                if (firmwareProbe?.second === probe) firmwareProbe = null
                probe.close()
                if (ownsAudioSocket(expected)) beginFirmwareSession()
            }
        }
```

Lines 213–254:

```kotlin
    fun captureAudioSocket(): BluetoothSocket? = socket?.takeIf { pendingConnect?.socket !== it && it.isConnected }
    fun ownsAudioSocket(expected: BluetoothSocket): Boolean =
        socket === expected && pendingConnect?.socket !== expected && expected.isConnected

    internal fun captureSettingsSocket(): BluetoothSocket? = settingsStartup?.takeIf {
        it.sent && it.received && ownsAudioSocket(it.socket) && device.state.value.controlSession == it.session
    }?.socket

    private fun settingsStartup(expected: BluetoothSocket): SettingsStartup? = synchronized(this) {
        val session = device.state.value.controlSession
        if (!ownsAudioSocket(expected) || session <= 0) return@synchronized null
        settingsStartup?.takeIf { it.socket === expected && it.session == session }
            ?: SettingsStartup(expected, session).also { settingsStartup = it }
    }

    private fun settingsReady(expected: BluetoothSocket) = synchronized(this) {
        val startup = settingsStartup(expected) ?: return@synchronized
        startup.received = true
        if (startup.waitFinished) startInitialSettingsRead(startup)
    }

    private fun startInitialSettingsRead(startup: SettingsStartup) = synchronized(this) {
        val scope = startup.scope ?: return@synchronized
        if (settingsStartup !== startup || captureSettingsSocket() !== startup.socket ||
            startup.readStarted || !scope.isActive) return@synchronized
        startup.readStarted = true
        scope.launch { device.readInitialATTCharacteristics(startup.socket) }
        beginFirmwareSession()
    }

    /** Captured-transport writes never enter packet history or raw logs. */
    fun sendAudioPacket(expected: BluetoothSocket, packet: ByteArray, beforeWrite: (() -> Unit)? = null): Boolean = synchronized(expected) {
        if (!ownsAudioSocket(expected)) return@synchronized false
        try {
            beforeWrite?.invoke()
            expected.outputStream.write(packet)
            expected.outputStream.flush()
            ownsAudioSocket(expected)
        } catch (error: Exception) {
            Log.w(TAG, "Audio transport write failed: ${error.javaClass.simpleName}")
            false
        }
```

Lines 341–375:

```kotlin

    private suspend fun initializeConnection(expected: BluetoothSocket, scope: CoroutineScope) {
        val settings = device.settings.value
        var initialAttStarted = false
        repeat(2) { pass ->
            if (pass != 0 && captureSettingsSocket() === expected) return
            val initialized = sendDelayedInitPackets(expected, settings)
            currentCoroutineContext().ensureActive()
            if (!ownsAudioSocket(expected)) return
            if (initialized && !initialAttStarted) {
                initialAttStarted = true
                val startup = settingsStartup(expected) ?: return
                synchronized(this) {
                    startup.scope = scope
                    startup.sent = true
                }
                // Successful host writes do not prove the peer has accepted service 4 yet.
                scope.launch {
                    fun current() = ownsAudioSocket(expected) && device.state.value.controlSession == startup.session
                    withTimeoutOrNull(12.seconds) {
                        while (current() && !startup.received) delay(50.milliseconds)
                    }
                    synchronized(this@AACPManager) {
                        startup.waitFinished = true
                        if (!current()) return@synchronized
                        // A later accepted reply resumes loading once, without another polling job.
                        if (captureSettingsSocket() === expected) startInitialSettingsRead(startup)
                        else device.updateState { it.copy(
                            hearingAidReadStatus = if (it.hearingAidReadStatus == SettingsReadStatus.WAITING) SettingsReadStatus.UNAVAILABLE else it.hearingAidReadStatus,
                            transparencyReadStatus = if (it.transparencyReadStatus == SettingsReadStatus.WAITING) SettingsReadStatus.UNAVAILABLE else it.transparencyReadStatus,
                            loudSoundReductionReadStatus = if (it.loudSoundReductionReadStatus == SettingsReadStatus.WAITING) SettingsReadStatus.UNAVAILABLE else it.loudSoundReductionReadStatus) }
                    }
                }
            }
            if (pass == 0) delay(3.seconds)
```

Lines 601–622:

```kotlin
            scope.launch {
                Log.i(TAG, "starting to read data...")
                val buffer = ByteArray(65_535)
                try {
                while (this@AACPManager.socket === socket && socket.isConnected) {
                    try {
                        val readStartedAtNanos = SystemClock.elapsedRealtimeNanos()
                        val bytesRead = socket.inputStream.read(buffer)
                        val readAtNanos = SystemClock.elapsedRealtimeNanos()
                        var data: ByteArray
                        if (bytesRead > 0) {
                            if (ownsAudioSocket(socket)) sourceTiming.readReturned(readAtNanos, bytesRead, readStartedAtNanos)
                            data = buffer.copyOfRange(0, bytesRead)
                            try {
                                processPacket(data, socket, readAtNanos)
                            } catch (e: Exception) {
                                Log.e(TAG, "Error processing received packet: ${e.javaClass.simpleName}")
                            } finally {
                                sourceTiming.readProcessed(readAtNanos, SystemClock.elapsedRealtimeNanos())
                            }

                        } else if (bytesRead == -1) {
```

Lines 639–648:

```kotlin
    fun sendRawPacket(data: ByteArray): Boolean {
        if (!validRawAacpPacket(data) || data[4] == 0x53.toByte()) return false
        val packet = AACPPacket.createUnknownPacket(
            opcode = MessageOpcode.fromByte(data[4]),
            payload = data.copyOfRange(6, data.size),
            type = AACPPacketType.fromByte(data[0]),
            service = data[2]
        )
        return sendPacket(packet)
    }
```

Lines 680–705:

```kotlin
        // A protobuf record can span reads; feed continuation bytes before the AACP header guard.
        val sensors = synchronized(this) {
            if (ownsAudioSocket(sourceSocket)) rtBuddyManager else null
        }
        sensors?.feed(packet, readAtNanos)
        if (successfulSettingsConnectResponse(packet)) {
            settingsReady(sourceSocket)
            return
        }
        if (!validAacpMessage(packet)) {
            Log.w(TAG, "Ignoring malformed AACP message (${packet.size} bytes)")
            return
        }
        val opcode = packet[4]
        if (opcode.toInt() in 0x47..0x4a) publishForTransport(this, sourceSocket, ::captureAudioSocket) {
            firmwareRouteChanged()
            if (opcode.toInt() in 0x47..0x48) {
                if (updateController.isInitialized()) updateController.value.primaryChanged(sourceSocket)
            } else if (device.metadata.value.model == AirPodsModel.AIRPODS_PRO_3) beginFirmwareSession()
        }
        when (MessageOpcode.fromByte(opcode)) {
            MessageOpcode.UARP_DATA -> {
                val probe = firmwareProbe
                if (probe?.first === sourceSocket) probe.second.feed(packet)
                else if (updateController.isInitialized()) updateController.value.feed(sourceSocket, packet)
            }
```

Lines 945–953:

```kotlin
                val informationPacket = InformationPacket.parse(packet)
                var clockPacket: AACPPacket? = null
                var clockEpoch: Long? = null

                publishForTransport(this, sourceSocket, ::captureAudioSocket) {
                    device.updateState { it.copy(liveFirmwareMetadata = informationPacket.metadata) }
                    device.updateMetadata { informationPacket.metadata }
                    if (informationPacket.metadata.model == AirPodsModel.AIRPODS_PRO_3) beginFirmwareSession()
                    val model = informationPacket.metadata.model
```

Lines 1006–1026:

```kotlin
            MessageOpcode.MAC_ADDRESS -> Unit

            else -> {
                val packet = AACPPacket.createUnknownPacket(
                    opcode = MessageOpcode.fromByte(opcode),
                    payload = packet.copyOfRange(6, packet.size)
                )
                publishForTransport(this, sourceSocket, ::captureAudioSocket) {
                    device.updateState {
                        it.copy(
                            aacpPackets = it.aacpPackets + packet
                        )
                    }
                }
                if (Log.isLoggable(TAG, Log.DEBUG))
                    Log.d(TAG, "Unhandled messageOpcode received: ${opcode.toHexString()}")
            }
        }
    }

    fun sendControlCommand(identifier: Byte, value: ByteArray, quietListeningMode: Boolean = false,
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/FirmwareUpdateController.kt

Lines 36–50:

```kotlin
/** Owned by the Bluetooth connection. Leaving Settings or closing the lid does not retire it. */
class FirmwareUpdateController(
    private val history: FirmwareUpdateHistory,
    private val write: (BluetoothSocket, ByteArray, () -> Unit) -> Boolean,
    private val onEndpoint: (FirmwareEndpointUpdate) -> Unit = {},
    private val onFailure: (FirmwareFailure) -> Unit = {},
    private val onIdentity: (FirmwareEndpointIdentity) -> Unit = {},
    private val onRootReset: () -> Unit = {},
    private val resumeDevice: BluetoothDevice? = null,
    private val download: (suspend (FirmwareAsset, (FirmwareFailure) -> Unit) -> VerifiedFirmwareImage?)? = null,
    private val preflightSigning: suspend ((FirmwareSigningRetry) -> Unit) -> FirmwareFailure? =
        AirPodsPro3OfferPackage::checkCaseSigning,
    private val onSigningRetry: (FirmwareSigningRetry) -> Unit = {},
    private val onBatteryHealth: ((BluetoothSocket, BatteryHealthReading) -> Unit)? = null,
) {
```

Lines 79–105:

```kotlin
    @Synchronized fun begin(socket: BluetoothSocket, asset: FirmwareAsset?, scope: CoroutineScope,
        caseOnly: Boolean = false, completedModels: Set<String> = emptySet(), explicitCaseRetry: Boolean = false): Boolean {
        if (!scope.isActive) return false
        val previous = current
        if (previous?.canStartInstall(socket, asset) == false) return false
        expireIfDue()
        val waiting = resume
        if (asset == null && waiting?.canAttach(socket, resumeDevice) == false) return false
        val run = previous ?: Run(socket)
        val request = if (asset == null) waiting?.request else
            authorizeInstall(asset, caseOnly, completedModels, explicitCaseRetry) ?: return false
        if (request != null) {
            if (asset == null && waiting != null) {
                run.transferUntil = waiting.transferUntil
                run.image = waiting.image
            }
            startRequest(run, request, resuming = asset == null)
        } else if (attempt.value == null) {
            state.value = FirmwareOperation.IDLE
        }
        if (previous == null) {
            current = run
            run.job = scope.launch(start = CoroutineStart.LAZY) { serve(run) }
            run.job.start()
        }
        return true
    }
```

Lines 133–156:

```kotlin

    private suspend fun serve(run: Run) = coroutineScope {
        var result = FirmwareOperation.UNAVAILABLE
        try {
            if (SystemClock.elapsedRealtime() >= run.transferUntil) {
                result = FirmwareOperation.INTERRUPTED
                return@coroutineScope
            }
            if (run.image != null) run.targetBuild = run.request?.asset?.build
            val session = openSession(run, this)
            run.session = session
            if (!session.start()) return@coroutineScope
            // Keep the read-only session receiving reachability reports while we fetch the signed image.
            if (!prepareTransfer(run, run.install.await(), session)) return@coroutineScope
            synchronized(this@FirmwareUpdateController) { if (current === run) state.value = FirmwareOperation.SERVING }
            result = awaitTransfer(run, session)
        } catch (error: IOException) {
            Log.w("LibrePodsFirmware", "Firmware I/O failed: ${error.javaClass.simpleName}")
        } catch (error: SecurityException) {
            Log.w("LibrePodsFirmware", "Bluetooth access changed: ${error.javaClass.simpleName}")
        } finally {
            finish(run, result)
        }
    }
```

Lines 215–250:

```kotlin
    private fun openSession(run: Run, scope: CoroutineScope) =
        FirmwareUpdateSession(run.image?.offer, { offset, length -> run.image?.read(offset, length) },
            caseOnly = run.request?.caseOnly == true, completedModels = run.request?.completedModels.orEmpty(),
            onEndpoint = { update ->
                synchronized(this) {
                    if (current === run) {
                        history.observe(update, run.targetBuild)
                        recordProgress(run, update)
                        onEndpoint(update)
                    }
                }
            },
            write = { packet -> current === run && write(run.socket, packet) { check(current === run) } },
            personalize = { challenge, assetId, reply ->
                scope.launch {
                    fun isCurrent() = current === run && run.session?.isAwaitingSigning(assetId) == true
                    val ticket = run.image?.personalizeCase(challenge, assetId, isCurrent = ::isCurrent,
                        onRetry = { retry -> if (isCurrent()) onSigningRetry(retry) },
                        onFailure = { failure -> if (isCurrent()) signingFailed(run, failure) })
                    if (isCurrent()) reply(ticket)
                }
            },
            onIdentity = { identity -> if (current === run) onIdentity(identity) },
            onBatteryHealth = onBatteryHealth?.let { publish ->
                { reading -> if (current === run) publish(run.socket, reading) }
            },
            shouldExpirePassiveMtic = { current === run && !run.install.isCompleted },
            onCaseRouteEnded = {
                synchronized(this) { if (current === run) history.caseRouteEnded() }
            },
            scheduleReadRetry = { retry -> scope.launch { delay(5_000); retry() } },
            onRootReset = {
                synchronized(this) {
                    if (current === run) {
                        history.disconnected()
                        onRootReset()
```

Lines 296–344:

```kotlin
        run.session?.feed(packet)
    }

    fun primaryChanged(socket: BluetoothSocket) {
        current?.takeIf { it.socket === socket }?.session?.primaryChanged()
    }

    @Synchronized fun refreshVersions(socket: BluetoothSocket, scope: CoroutineScope): Boolean {
        expireIfDue()
        val run = current
        if (!scope.isActive || resume != null || run?.install?.isCompleted == true) return false
        if (run != null && run.socket !== socket) return false
        history.disconnected()
        if (run == null) return begin(socket, null, scope)
        val session = run.session ?: return true // Initial discovery is already queued.
        if (session.transportFailed) {
            releaseReadOnly()
            return begin(socket, null, scope)
        }
        scope.launch {
            session.refreshVersions { synchronized(this@FirmwareUpdateController) { current === run && !run.install.isCompleted } }
        }
        return true
    }

    /** A probe can temporarily own the channel while no real transfer is running. */
    @Synchronized fun releaseReadOnly(): Boolean {
        expireIfDue()
        if (resume != null || current?.install?.isCompleted == true) return false
        val previous = current
        current = null
        previous?.job?.cancel()
        if (previous != null) history.versionSessionEnded()
        return true
    }

    @Synchronized fun disconnected(temporary: Boolean = false) {
        val previous = current
        if (previous != null) recordTransferBytes(previous, previous.session)
        current = null
        previous?.job?.cancel()
        if (previous?.request != null) {
            val allReplied = previous.request?.pending == false &&
                attempt.value?.endpoints?.values?.none { it.phase == FirmwareUpdatePhase.APPLYING } == true
            state.value = if (allReplied) FirmwareOperation.IDLE else FirmwareOperation.INTERRUPTED
            if (temporary) rememberResume(previous)
        }
        if (!temporary) clearResume()
        history.disconnected()
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/FirmwareUpdateSession.kt

Lines 33–49:

```kotlin
internal data class FirmwareProtocolReply(val status: Int, val version: Int, val extension: Int?) {
    val supportsUpdate: Boolean get() = status == 0 && when (version) {
        5 -> extension == null
        6 -> extension == null || extension == 0
        else -> false
    }

    companion object {
        // Standard discovery has two words. Tahoe's v6 response appends a zero word.
        fun parse(body: ByteBuffer): FirmwareProtocolReply? {
            if (body.remaining() != 4 && body.remaining() != 6) return null
            fun word() = body.short.toInt() and 0xffff
            return FirmwareProtocolReply(word(), word(), if (body.hasRemaining()) word() else null)
        }
    }
}
```

Lines 51–75:

```kotlin
class FirmwareUpdateSession(
    private var asset: FirmwareOffer?,
    private val readRange: (Long, Int) -> ByteArray?,
    private val onEndpoint: (FirmwareEndpointUpdate) -> Unit,
    private val write: (ByteArray) -> Boolean,
    private val personalize: (ByteArray, Int, (ByteArray?) -> Unit) -> Unit = { _, _, done -> done(null) },
    private val onIdentity: (FirmwareEndpointIdentity) -> Unit = {},
    private val onRootReset: () -> Unit = {},
    private var caseOnly: Boolean = false,
    completedModels: Set<String> = emptySet(),
    private val onCaseRouteEnded: () -> Unit = {},
    private val scheduleReadRetry: (() -> Unit) -> Unit = {},
    private val onBatteryHealth: ((BatteryHealthReading) -> Unit)? = null,
    private val shouldExpirePassiveMtic: () -> Boolean = { true },
) {
    private val peers = mutableMapOf<Int, FirmwareUpdatePeer>()
    private val finishedModels = completedModels.toMutableSet()
    // Keep only route numbers when promoting this same socket from discovery to an explicit install.
    private val routesToProbe = mutableSetOf<Int>()
    private var priorRootModel: String? = null
    private var started = false
    private var caseRouteRecoveries = 0
    private var closed = false
    private val discovering get() = started && !closed && asset == null
```

Lines 92–99:

```kotlin
    @Synchronized fun start(): Boolean {
        if (closed || started) return false
        started = true
        startPeer(0)
        return !closed
    }

    @Synchronized fun prepareTransfer(offer: FirmwareOffer, caseOnly: Boolean = false,
```

Lines 128–169:

```kotlin
    @Synchronized fun primaryChanged() {
        if (!started || closed) return
        val root = peers.getValue(0)
        if (root.syncReceived || peers.size > 1 || routesToProbe.isNotEmpty()) resetRoot()
    }

    private fun resetRoot() {
        for (old in peers.values.toList()) retire(old)
        peers.clear()
        routesToProbe.clear()
        priorRootModel = null
        lastActivitySerial++
        onRootReset()
        startPeer(0)
    }

    private fun startPeer(id: Int) {
        if (closed) return
        val peer = FirmwareUpdatePeer(id)
        peers[id] = peer
        armReadRetry(peer)
        sendSync(peer)
        // Tahoe also asks the new primary for its case record. This optional read does not gate UARP.
        if (id == 0 && !closed) write(byteArrayOf(4, 0, 4, 0, MessageOpcode.CASE_INFO_REQUEST.value, 0))
    }

    private fun retire(peer: FirmwareUpdatePeer) {
        if (peer.phase in transferring) publish(peer, FirmwareUpdatePhase.INTERRUPTED, finished = false)
    }

    private fun retireDownstream(peer: FirmwareUpdatePeer) {
        retire(peer)
        if (peer.model == CASE) onCaseRouteEnded()
    }

    @Synchronized fun close() {
        if (closed) return
        closed = true
        peers.values.forEach(::retire)
        peers.clear()
    }
```

Lines 214–227:

```kotlin
    @Synchronized fun feed(packet: ByteArray) {
        if (closed || !started) return
        if (packet.size < 14 || !validAacpMessage(packet) || packet[4].toInt() != 0x4f) return
        val size = (packet[6].toInt() and 255) or ((packet[7].toInt() and 255) shl 8)
        if (size != packet.size - 8) return
        val data = ByteBuffer.wrap(packet, 8, size)
        val type = header(data) ?: return
        val root = peers.getValue(0)
        when (type) {
            0x17, 0x19 -> reachability(root, type, data)
            0x1b -> downstream(root, data)
            else -> handle(root, type, data)
        }
    }
```

Lines 282–312:

```kotlin
    private fun downstream(root: FirmwareUpdatePeer, data: ByteBuffer) {
        if (data.remaining() < 8) return
        val id = data.u16()
        val type = header(data) ?: return
        val peer = peers[id]?.takeIf { id != 0 }
        // The parent link governs relay acknowledgements. From v5 the inner message suffices.
        if (root.protocolVersion < 5) send(root, 0x1c, words(if (peer == null) 0x0c else 0, id))
        if (peer != null && !closed) handle(peer, type, data)
    }

    private fun handle(peer: FirmwareUpdatePeer, type: Int, data: ByteBuffer) {
        when (type) {
            0, 2 -> negotiate(peer, type, data)
            0xffff -> readModel(peer, data)
            4 -> readVersion(peer, data)
            5 -> incomingAsset(peer, data)
            6 -> serveRange(peer, data)
            7 -> if (!receiveMticRange(peer, data)) receiveChallengeRange(peer, data)
            0x0d -> acknowledgeFirmwareOffer(peer, data)
            8 -> transferNotice(peer, data)
            9 -> processed(peer, data)
            0x0b -> applyResult(peer, data)
            0x0c -> if (data.remaining() == 2 && peer.mtic?.id == data.u16()) {
                val mtic = requireNotNull(peer.mtic)
                peer.mtic = null
                if (mtic.acknowledged) send(peer, 0x10, words(mtic.id))
            }
            0x0f -> finishMtic(peer, data)
        }
    }
```

Lines 320–367:

```kotlin
    private fun negotiate(peer: FirmwareUpdatePeer, type: Int, data: ByteBuffer) {
        if (type == 0) {
            if (data.hasRemaining()) return
            if (peer.syncReceived && (peer.outstandingSyncs == 0 || peer.protocolVersion != 0)) {
                if (peer.id == 0) {
                    resetRoot()
                } else {
                    retireDownstream(peer)
                    startPeer(peer.id)
                }
            } else {
                if (peer.outstandingSyncs > 0) peer.outstandingSyncs--
                peer.syncReceived = true
                send(peer, 1, words(CONTROLLER_VERSION))
            }
            return
        }
        if (!peer.syncReceived || peer.protocolVersion != 0 || peer.phase != null) return
        val reply = FirmwareProtocolReply.parse(data) ?: return
        if (reply.status != 0 || reply.version == 0) {
            peer.phase = FirmwareUpdatePhase.DECLINED
            return
        }
        peer.protocolVersion = minOf(reply.version, CONTROLLER_VERSION)
        peer.transferProtocol = reply.supportsUpdate
        send(peer, 0xffff, modelRequest)
    }

    private fun readModel(peer: FirmwareUpdatePeer, data: ByteBuffer) {
        if (peer.protocolVersion == 0 || peer.model != null || peer.phase != null) return
        val model = modelFromReply(data) ?: return
        if (mticRootChanged(peer, model)) {
            resetRoot()
            return
        }
        val supportedModel = model in firmwareBudModels || (peer.id != 0 && model == CASE)
        peer.model = model
        if (!canReadMticFrom(peer)) peer.mtic = null
        onIdentity(FirmwareEndpointIdentity(peer.id, model, peer.protocolVersion, supportedModel && peer.transferProtocol))
        if (!supportedModel) {
            peer.phase = FirmwareUpdatePhase.DECLINED
            // These two standard reads also identify the installed versions in a diagnostic trace.
            if (asset != null) return
        }
        noteProgress(peer)
        if (peer.id == 0) rootIdentified() else startMtic(peer)
        requestMissingVersions(peer)
    }
```

Lines 552–668:

```kotlin
    private fun incomingAsset(peer: FirmwareUpdatePeer, data: ByteBuffer) {
        if (data.remaining() != 30) return
        val body = data.rest()
        if (ByteBuffer.wrap(body).int == CaseMtic.TAG) {
            incomingMtic(peer, body)
            return
        }
        if (peer.model != CASE || peer.phase !in serving) return
        val incoming = challengeHeader(body) ?: return
        val (id, size) = incoming
        if (peer.mtic?.id == id) return
        if (peer.challenge?.let { it.id != id || it.bytes.size != size } == true) return
        send(peer, 0x0d, body)
        if (closed || peer.challenge != null) return
        if (peer.ticketId != 0) {
            // Pro 3's verified package has one personalized ROSE payload.
            send(peer, 9, words(id, 2))
            fail(peer)
            return
        }
        val challenge = FirmwareSigningChallenge(id, size)
        peer.challenge = challenge
        publish(peer, FirmwareUpdatePhase.PERSONALIZING)
        requestRange(peer, challenge)
    }

    private fun incomingMtic(peer: FirmwareUpdatePeer, body: ByteArray) {
        if (!peer.transferProtocol || (peer.id == 0 && onBatteryHealth == null)) return
        if (peer.model != null && !canReadMticFrom(peer)) return
        val mtic = peer.mtic
        if (mtic == null) {
            val incoming = CaseMtic.from(body, readBatteryHealth = onBatteryHealth != null) ?: return
            if (peer.challenge?.id == incoming.id) return
            peer.mtic = incoming
        } else if (!mtic.announcement.contentEquals(body)) return
        startMtic(peer, repeatOffer = true)
    }

    private fun canReadMticFrom(peer: FirmwareUpdatePeer): Boolean =
        (peer.id != 0 && peer.model == CASE) || (onBatteryHealth != null && peer.model in firmwareBudModels)

    private fun finishMtic(peer: FirmwareUpdatePeer, data: ByteBuffer) {
        val mtic = peer.mtic ?: return
        if (data.remaining() != 4 || mtic.result == 0) return
        if (data.u16() != mtic.id || data.u16() != mtic.result) return
        peer.mtic = null
        noteProgress(peer)
        // Some cases leave version reads unanswered while sending MTIC.
        if (mtic.result == 1) requestMissingVersions(peer)
    }

    private fun startMtic(peer: FirmwareUpdatePeer, repeatOffer: Boolean = false) {
        val mtic = peer.mtic ?: return
        val root = peers[0] ?: return
        if (!canReadMticFrom(peer) || (asset == null && onBatteryHealth == null)) return
        if (root.model !in firmwareBudModels || !root.transferProtocol) return
        val firstAcknowledgement = !mtic.acknowledged
        if (!mtic.acknowledged || repeatOffer) {
            mtic.acknowledged = true
            send(peer, 0x0d, mtic.announcement)
            if (mtic.result != 0) send(peer, 9, words(mtic.id, mtic.result))
        }
        requestMticRange(peer, mtic)
        if (!closed && firstAcknowledgement && asset == null) watchPassiveMtic(peer, mtic)
    }

    private fun watchPassiveMtic(peer: FirmwareUpdatePeer, mtic: CaseMtic) {
        val before = peer.mticProgress
        scheduleReadRetry {
            synchronized(this) {
                if (closed || asset != null || peers[peer.id] !== peer || peer.mtic !== mtic ||
                    !shouldExpirePassiveMtic()) return@synchronized
                if (peer.mticProgress != before) {
                    watchPassiveMtic(peer, mtic)
                } else {
                    peer.mtic = null
                    if (mtic.result == 0) send(peer, 9, words(mtic.id, 2))
                }
            }
        }
    }

    private fun requestMticRange(peer: FirmwareUpdatePeer, mtic: CaseMtic) {
        if (closed || peer.paused) return
        if (!mtic.acknowledged || mtic.result != 0 || mtic.awaiting) return
        mtic.awaiting = true
        send(peer, 6, ByteBuffer.allocate(8).putShort(mtic.id.toShort()).putInt(mtic.offset)
            .putShort(mtic.requested.toShort()).array())
    }

    private fun receiveMticRange(peer: FirmwareUpdatePeer, data: ByteBuffer): Boolean {
        val mtic = peer.mtic ?: return false
        if (data.remaining() < 12 || (data.getShort(data.position() + 2).toInt() and 0xffff) != mtic.id) return false
        val status = data.u16()
        data.short // Asset ID already matched.
        val offset = data.uint32()
        val requested = data.u16()
        val count = data.u16()
        if (!mtic.awaiting || offset != mtic.offset.toLong() || requested != mtic.requested) return true
        mtic.awaiting = false
        if (status != 0 || count != data.remaining() || count !in 1..requested) mtic.reject() else mtic.consume(data)
        noteProgress(peer)
        peer.mticProgress++
        if (mtic.result == 0) {
            requestMticRange(peer, mtic)
        } else {
            send(peer, 9, words(mtic.id, mtic.result))
            if (!closed && mtic.result == 1) {
                for (reading in mtic.batteryHealth) {
                    val matchingModel = reading.model == peer.model ||
                        (reading.model in firmwareBudModels && peer.model in firmwareBudModels)
                    if (matchingModel) onBatteryHealth?.invoke(reading)
                }
            }
        }
        return true
    }
```

Lines 725–734:

```kotlin
    private fun send(peer: FirmwareUpdatePeer, type: Int, body: ByteArray = byteArrayOf()) {
        if (closed) return
        var message = peer.message(type, body)
        if (peer.id != 0) message = peers.getValue(0).message(0x1b, words(peer.id) + message)
        val frame = byteArrayOf(4, 0, 4, 0, 0x4f, 0, message.size.toByte(), (message.size ushr 8).toByte()) + message
        if (!write(frame)) {
            transportFailed = true
            close()
        }
    }
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/CaseMtic.kt

Lines 8–58:

```kotlin
/** Tahoe reads each MTIC descriptor, its metadata and its payload before moving to the next part. */
internal class CaseMtic private constructor(
    val announcement: ByteArray, val id: Int, private val size: Int, private val parts: Int,
    private val readBatteryHealth: Boolean,
) {
    private enum class Section { HEADER, GLOBAL_METADATA, DESCRIPTOR, METADATA, PAYLOAD }
    private var section = Section.HEADER
    private val structure = ByteArray(44)
    private var readHealthMetadata = false
    private var healthLayout: MticBatteryHealth? = null
    private val healthFields = LongArray(MticBatteryHealth.FIELD_COUNT)
    private val readings = mutableMapOf<Int?, BatteryHealthReading>()
    private var start = 0
    private var end = 44
    private var part = 0
    private var payloadOffset = 0
    private var payloadLength = 0
    private val tableEnd = 44 + 40 * parts
    private val dataSections = BitSet()

    var offset = 0
        private set
    val requested get() = minOf(end - offset, 0xffff)
    var acknowledged = false
    var awaiting = false
    var result = 0
        private set

    val batteryHealth: List<BatteryHealthReading>
        get() = if (result == 1) readings.values.toList() else emptyList()

    fun reject() {
        result = 2
        readings.clear()
        healthFields.fill(0)
    }

    fun consume(data: ByteBuffer) {
        val count = data.remaining()
        if (result != 0 || count !in 1..requested) {
            reject()
            return
        }
        if (section == Section.HEADER || section == Section.DESCRIPTOR ||
            section == Section.METADATA && readHealthMetadata) {
            data.get(structure, offset - start, count)
        }
        if (section == Section.PAYLOAD) healthLayout?.collect(data, offset - start, healthFields)
        offset += count
        while (offset == end && result == 0) advance()
    }
```

Lines 60–115:

```kotlin
    private fun advance() {
        val fields = ByteBuffer.wrap(structure)
        when (section) {
            Section.HEADER -> {
                val offer = ByteBuffer.wrap(announcement)
                val validHeader = fields.getInt(0) == 2 && fields.getInt(4) == 44 && fields.getInt(8) == size
                val sameVersion = fields.getLong(12) == offer.getLong(8) && fields.getLong(20) == offer.getLong(16)
                val validTable = fields.getInt(36) == 44 && fields.getInt(40) == parts * 40
                if (!validHeader || !sameVersion || !validTable) {
                    reject()
                    return
                }
                dataSection(Section.GLOBAL_METADATA, fields.getInt(28), fields.getInt(32))
            }
            Section.GLOBAL_METADATA -> descriptor()
            Section.DESCRIPTOR -> {
                if (fields.getInt(0) != 40) {
                    reject()
                    return
                }
                payloadOffset = fields.getInt(32)
                payloadLength = fields.getInt(36)
                val metadataLength = fields.getInt(28)
                readHealthMetadata = readBatteryHealth && fields.getInt(4) == TAG &&
                    metadataLength == MticBatteryHealth.METADATA_SIZE &&
                    MticBatteryHealth.entries.any { it.size == payloadLength }
                dataSection(Section.METADATA, fields.getInt(24), metadataLength)
            }
            Section.METADATA -> {
                healthLayout = if (readHealthMetadata) {
                    MticBatteryHealth.layout(ByteBuffer.wrap(structure, 0, MticBatteryHealth.METADATA_SIZE), payloadLength)
                } else null
                healthFields.fill(0)
                dataSection(Section.PAYLOAD, payloadOffset, payloadLength)
            }
            Section.PAYLOAD -> {
                healthLayout?.reading(healthFields)?.let { reading ->
                    val prior = readings[reading.budSide]
                    readings[reading.budSide] = reading.copy(
                        cycleCount = reading.cycleCount ?: prior?.cycleCount,
                        capacityDeciMah = reading.capacityDeciMah ?: prior?.capacityDeciMah,
                        totalChargingSeconds = reading.totalChargingSeconds ?: prior?.totalChargingSeconds,
                        wirelessChargingSeconds = reading.wirelessChargingSeconds ?: prior?.wirelessChargingSeconds,
                        wirelessChargingFraction = if (reading.totalChargingSeconds != null || reading.wirelessChargingSeconds != null)
                            reading.wirelessChargingFraction else prior?.wirelessChargingFraction,
                        temperature = reading.temperature ?: prior?.temperature,
                    )
                }
                healthFields.fill(0)
                healthLayout = null
                part++
                if (part == parts) result = 1 else descriptor()
            }
        }
    }
```

Lines 119–153:

```kotlin
        val firstOffset = if (length == 0) 0 else tableEnd
        if (length !in 0..size || pos !in firstOffset..size - length) {
            reject()
            return
        }
        val nextUsed = dataSections.nextSetBit(pos)
        if (nextUsed in pos until pos + length) {
            reject()
            return
        }
        dataSections.set(pos, pos + length)
        select(next, pos, length)
    }

    private fun select(next: Section, pos: Int, length: Int) {
        section = next
        start = pos
        offset = pos
        end = pos + length
    }

    companion object {
        const val TAG = 0x4d544943
        fun from(body: ByteArray, readBatteryHealth: Boolean = false): CaseMtic? {
            if (body.size != 30) return null
            val fields = ByteBuffer.wrap(body)
            val id = fields.getShort(6).toInt() and 0xffff
            val size = fields.getInt(24)
            val parts = fields.getShort(28).toInt() and 0xffff
            if (fields.int != TAG || fields.short.toInt() != 10 || id !in 1..65534) return null
            if (parts == 0 || size !in (44 + 40 * parts)..(1024 * 1024)) return null
            return CaseMtic(body, id, size, parts, readBatteryHealth)
        }
    }
}
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/MticBatteryHealth.kt

Lines 18–32:

```kotlin
) {
    CASE("A3122", 962, -1, 0x5d, 0x69, 0x49, 0x51, 0x5f),
    BUD("A3064", 1015, 0x35, 0x85, 0x91, 0x71, 0x79, 0x87),
    BUD_CAPACITY("A3064", 213, 0x35, -1, 0x8d, -1, -1, -1);

    fun collect(bytes: ByteBuffer, rowOffset: Int, metrics: LongArray) {
        collectField(bytes, rowOffset, metrics, 0, sideOffset, 1)
        collectField(bytes, rowOffset, metrics, 1, cyclesOffset, 2)
        collectField(bytes, rowOffset, metrics, 2, capacityOffset, 2)
        collectField(bytes, rowOffset, metrics, 3, chargingOffset, 4)
        collectField(bytes, rowOffset, metrics, 4, wirelessOffset, 4)
        if (temperatureOffset >= 0) {
            collectField(bytes, rowOffset, metrics, 5, temperatureOffset, 2)
            collectField(bytes, rowOffset, metrics, 6, temperatureOffset + 2, 2)
            collectField(bytes, rowOffset, metrics, 7, temperatureOffset + 4, 2)
```

Lines 47–61:

```kotlin
    fun reading(metrics: LongArray): BatteryHealthReading? {
        val side = metrics[0].toInt().takeIf { sideOffset >= 0 }
        if (side != null && side !in 1..2) return null
        val capacity = metrics[2].toInt().takeIf { it in 1 until 0xffff }
        if (this == BUD_CAPACITY && capacity == null) return null
        return BatteryHealthReading(
            model = model,
            budSide = side,
            cycleCount = metrics[1].toInt().takeIf { cyclesOffset >= 0 && it != 0xffff },
            capacityDeciMah = capacity?.let { if (this == BUD_CAPACITY) it else it * 10 },
            totalChargingSeconds = metrics[3].takeIf { chargingOffset >= 0 && it != 0xffff_ffffL },
            wirelessChargingSeconds = metrics[4].takeIf { wirelessOffset >= 0 && it != 0xffff_ffffL },
            temperature = temperature(metrics),
        )
    }
```

Lines 73–110:

```kotlin
    companion object {
        const val FIELD_COUNT = 8
        const val METADATA_SIZE = 25
        private const val MODEL = 0x20158200
        private const val EVENT = 0x20158201

        fun layout(metadata: ByteBuffer, payloadSize: Int): MticBatteryHealth? {
            var model: String? = null
            var event: Int? = null
            repeat(2) {
                if (metadata.remaining() < 8) return null
                val type = metadata.int
                val size = metadata.int
                if (size !in 0..metadata.remaining()) return null
                when (type) {
                    MODEL -> {
                        if (size != 5 || model != null) return null
                        val bytes = ByteArray(size).also(metadata::get)
                        model = bytes.toString(Charsets.US_ASCII)
                    }
                    EVENT -> {
                        if (size != 4 || event != null) return null
                        event = metadata.int
                    }
                    else -> return null
                }
            }
            if (metadata.hasRemaining()) return null
            return when {
                model == CASE.model && event == 0x00080001 && payloadSize == CASE.size -> CASE
                model == BUD.model && event == 0x00090000 && payloadSize == BUD.size -> BUD
                model == BUD_CAPACITY.model && event in setOf(0x00080000, 0x00080001) &&
                    payloadSize == BUD_CAPACITY.size -> BUD_CAPACITY
                else -> null
            }
        }
    }
}
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/FirmwareUpdatePeer.kt

Lines 8–39:

```kotlin
internal val firmwareBudModels = setOf("A3063", "A3064")

internal class FirmwareUpdatePeer(val id: Int) {
    private var sequence = 0
    var syncReceived = false
    var outstandingSyncs = 0
    var protocolVersion = 0
    var transferProtocol = false
    var paused = false
    var model: String? = null
    var active: List<Long>? = null
    var staged: List<Long>? = null
    var activeReported = false
    var readGeneration = 0
    var caseRouteCheckPending = false
    var progressSerial = 0L
    val hasBudVersions get() = model in firmwareBudModels && active != null && staged != null
    var phase: FirmwareUpdatePhase? = null
    var firmwareId = 0
    var firmwareOfferAcknowledged = false
    var firmwareRangeSent = false
    var firmwareDataSent = false
    var firmwareProcessed = false
    var mtic: CaseMtic? = null
    var mticProgress = 0L
    var challenge: FirmwareSigningChallenge? = null
    var ticketId = 0
    var ticket: ByteArray? = null

    fun message(type: Int, body: ByteArray): ByteArray {
        sequence = sequence % 65535 + 1
        return FirmwareUpdateWire.words(type, body.size, sequence) + body
```

Lines 109–140:

```kotlin
        return "${major}${'A' + branch.toInt()}$revision"
    }

    fun header(data: ByteBuffer): Int? {
        val type = data.u16()
        val size = data.u16()
        data.short // Sender's sequence is independent of our outgoing sequence.
        return type.takeIf { data.remaining() == size }
    }
    fun ByteBuffer.u16() = short.toInt() and 0xffff
    fun ByteBuffer.rest() = ByteArray(remaining()).also { get(it) }
    fun intBytes(value: Int): ByteArray = ByteBuffer.allocate(4).putInt(value).array()
    fun words(vararg values: Int): ByteArray = ByteBuffer.allocate(values.size * 2).apply {
        for (value in values) putShort(value.toShort())
    }.array()

    fun challengeHeader(body: ByteArray): Pair<Int, Int>? {
        val fields = ByteBuffer.wrap(body)
        if (fields.int != 0x494d344d || fields.u16() != 2) return null
        val id = fields.u16()
        if (id !in 1..65534 || List(4) { fields.int }.any { it != 0 }) return null
        val size = fields.uint32()
        if (size !in 44L..65536L || fields.u16() != 1) return null
        return id to size.toInt()
    }

    fun rangeStatus(size: Long?, offset: Long, requested: Int) = when {
        size == null -> 0x11
        offset >= size -> 4
        requested == 0 -> 5
        else -> 0
    }
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/FirmwareOfferProbe.kt

Lines 22–42:

```kotlin
/** One offer to the primary earbud. This probe cannot send firmware bytes or apply a staged asset. */
internal class FirmwareOfferProbe(
    private val assetId: Int,
    private val log: (String) -> Unit,
    private val write: (ByteArray) -> Boolean,
) {
    private val incoming = Channel<Pair<Int, ByteArray>>(16)
    private var sequence = 0
    private var offered = false
    private var acknowledged = false

    fun close() { incoming.close() }

    fun feed(packet: ByteArray) {
        if (packet.size !in 14..128 || !validAacpMessage(packet) || packet[4].toInt() != 0x4f) return
        val outerLength = (packet[6].toInt() and 255) or ((packet[7].toInt() and 255) shl 8)
        val data = ByteBuffer.wrap(packet).apply { position(8) }
        val type = data.u16()
        if (outerLength != packet.size - 8 || data.u16() != packet.size - 14) return
        if (type in receivedTypes) incoming.trySend(type to packet.copyOfRange(14, packet.size))
    }
```

Lines 147–169:

```kotlin
    private suspend fun receive(): Pair<Int, ByteArray> {
        val message = incoming.receiveCatching().getOrNull() ?: throw IOException("Control connection closed")
        if (message.first == 0x17 && message.second.size == 2) send(0x18, words(0) + message.second)
        return message
    }

    private fun send(type: Int, body: ByteArray = byteArrayOf()) {
        val size = body.size + 6
        val packet = ByteBuffer.allocate(8 + size)
            .put(byteArrayOf(4, 0, 4, 0, 0x4f, 0, size.toByte(), (size shr 8).toByte()))
            .putShort(type.toShort()).putShort(body.size.toShort()).putShort((++sequence).toShort()).put(body).array()
        if (!write(packet)) throw IOException("Control write failed")
    }

    private fun timeout() = FirmwareOfferResult(if (acknowledged) FirmwareOfferOutcome.ACKNOWLEDGED else FirmwareOfferOutcome.TIMEOUT)
    private fun incompatible() = FirmwareOfferResult(FirmwareOfferOutcome.INCOMPATIBLE)

    companion object {
        private val receivedTypes = setOf(0, 2, 4, 0xffff, 0x0d, 6, 9, 0x10, 0x17)
        private val modelRequest = byteArrayOf(0xbc.toByte(), 9, 0x63, 0, 0x20, 0, 0, 0, 1)
        private val modelResponse = byteArrayOf(0xbc.toByte(), 9, 0x63, 0, 0x21, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 5)
        private fun ByteBuffer.u16() = short.toInt() and 0xffff
        private fun words(vararg values: Int): ByteArray = ByteBuffer.allocate(values.size * 2).apply {
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/AppleDevice.kt

Lines 110–116:

```kotlin
    internal fun onBatteryHealthReported(reading: BatteryHealthReading) {
        val receivedAt = System.currentTimeMillis()
        _state.update { state ->
            state.copy(batteryHealth = state.batteryHealth.withReading(reading, receivedAt))
        }
    }
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/devices/PacketHistory.kt

Lines 1–10:

```kotlin
package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.bluetooth.aacp.packet.AACPPacket

/** Debug history is bounded and excludes microphone frames, keys and identifying records. */
internal fun retainedPacketHistory(packets: List<AACPPacket>): List<AACPPacket> = packets
    .filterNot { (it.opcode.value.toInt() and 255) in PRIVATE_OPCODES }
    .takeLast(256)

private val PRIVATE_OPCODES = setOf(0x31, 0x58, 0x1d, 0x2e, 0x2f, 0x29, 0x0c, 0x0e, 0x10, 0x11, 0x1a)
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/data/apple/BatteryHealth.kt

Lines 6–53:

```kotlin
@Serializable
data class BatteryHealth(
    val left: BatteryHealthReport? = null,
    val right: BatteryHealthReport? = null,
    val case: BatteryHealthReport? = null,
) {
    internal fun withReading(reading: BatteryHealthReading, receivedAtEpochMillis: Long): BatteryHealth {
        fun BatteryHealthReport?.merge() = BatteryHealthReport(
            cycleCount = reading.cycleCount ?: this?.cycleCount,
            capacityDeciMah = reading.capacityDeciMah ?: this?.capacityDeciMah,
            totalChargingSeconds = reading.totalChargingSeconds ?: this?.totalChargingSeconds,
            wirelessChargingSeconds = reading.wirelessChargingSeconds ?: this?.wirelessChargingSeconds,
            receivedAtEpochMillis = receivedAtEpochMillis,
            temperature = reading.temperature ?: this?.temperature,
            wirelessChargingFraction = if (reading.model != "A3122") null
                else if (reading.totalChargingSeconds != null || reading.wirelessChargingSeconds != null)
                    reading.wirelessChargingFraction else this?.wirelessChargingFraction,
        )

        return when (reading.model) {
            "A3122" -> copy(case = case.merge())
            "A3064" -> when (reading.budSide) {
                // MTIC's physical side values are distinct from AACP's primary-role values.
                2 -> copy(left = left.merge())
                1 -> copy(right = right.merge())
                else -> this
            }
            else -> this
        }
    }
}

@Serializable
data class BatteryHealthReport(
    val cycleCount: Int?,
    val capacityDeciMah: Int?,
    val totalChargingSeconds: Long?,
    val wirelessChargingSeconds: Long?,
    val receivedAtEpochMillis: Long,
    val temperature: BatteryHealthTemperature? = null,
    val wirelessChargingFraction: Double? = null,
)

@Serializable
data class BatteryHealthTemperature(
    val minimumCelsius: Int,
    val averageCelsius: Int,
    val maximumCelsius: Int,
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/data/apple/BatteryHealthReading.kt

Lines 1–16:

```kotlin
/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.data.apple

/** Fields from one accessory battery-health report, before assigning it to a paired component. */
data class BatteryHealthReading(
    val model: String,
    val budSide: Int?,
    val cycleCount: Int?,
    val capacityDeciMah: Int?,
    val totalChargingSeconds: Long?,
    val wirelessChargingSeconds: Long?,
    val temperature: BatteryHealthTemperature? = null,
    val wirelessChargingFraction: Double? = totalChargingSeconds?.takeIf { it > 0 }?.let { total ->
        wirelessChargingSeconds?.takeIf { it in 0..total }?.toDouble()?.div(total)
    },
)
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/data/apple/AppleCache.kt

Lines 1–14:

```kotlin
package me.kavishdevar.librepods.core.data.apple

import kotlinx.serialization.Serializable
import me.kavishdevar.librepods.core.bluetooth.aacp.types.CapabilityEntry
import me.kavishdevar.librepods.core.bluetooth.aacp.types.ControlCommandIdentifier
import me.kavishdevar.librepods.core.bluetooth.aacp.types.MagicKeyType

@Serializable
data class AppleCache(
    val capabilities: Set<CapabilityEntry> = emptySet(),
    val magicKeys: Map<MagicKeyType, ByteArray> = emptyMap(),
    val controlStates: Map<ControlCommandIdentifier, ByteArray> = emptyMap(),
    val batteryHealth: BatteryHealth = BatteryHealth(),
)
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/services/LibrePodsService.kt

Lines 1398–1405:

```kotlin
            // Independent of battery/component updates: StateFlow can coalesce them with a mode report.
            saveChangedControlCache(previousState, state) {
                appleRepository.saveCacheFromState(device.macAddress, it)
            }
            if (state.batteryHealth != previousState.batteryHealth) {
                appleRepository.saveCacheFromState(device.macAddress, state)
            }
            val modeId = ControlCommandIdentifier.LISTENING_MODE
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/repository/AppleRepository.kt

Lines 34–56:

```kotlin
    suspend fun saveCache(macAddress: MacAddress, cache: AppleCache) {
//        Log.d(TAG, "Saving AppleCache for $macAddress: $cache")
        dao.saveCache(macAddress, cache)
//        Log.i(TAG, "Saved AppleCache for $macAddress: $cache")
    }

    suspend fun saveCacheFromState(macAddress: MacAddress, state: AppleState) {
//        Log.d(TAG, "Saving AppleCache from AppleState for ${macAddress.toRedactedString()}")
        val cache = try {
            AppleCache(
                capabilities = state.capabilities,
                magicKeys = state.magicKeys,
                controlStates = state.controlStates,
                batteryHealth = state.batteryHealth,
            )
        } catch (e: Exception) {
//            Log.e(TAG, "Failed to create AppleCache from AppleState for ${macAddress.toRedactedString()}", e)
            return
        }

        saveCache(macAddress, cache)
//        Log.i(TAG, "Saved AppleCache from AppleState for ${macAddress.toRedactedString()}: $cache")
    }
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/database/apple/AppleDao.kt

Lines 36–40:

```kotlin
    @Transaction
    suspend fun saveCache(macAddress: MacAddress, cache: AppleCache) {
        val device = get(macAddress)?: AppleEntity(macAddress = macAddress, settings = AppleSettings(), metadata = AppleMetadata(), cache = cache)
        upsert(device.copy(cache = cache))
    }
```

