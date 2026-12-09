package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType

/** Updates are serialized by the caller; action lookup never waits for a transport write.
 * T is an identity token, not an equals-based device identifier. */
internal class StemGestureSession<T : Any>(
    private val writeButtonSend: ((T, Long, Boolean) -> Boolean)? = null,
    private val supportsScrolling: () -> Boolean = { true },
) {
    private data class ExecutionSnapshot<T : Any>(val token: T, val epoch: Long, val plan: StemGesturePlan,
                                                val foregroundAppPackage: String?)

    private var transport: T? = null
    private var session = 0L
    private var ready = false
    private var generation = 0L
    private var context = StemGestureContext()
    private var desired = StemGesturePlan()
    private var requestedMask: Int? = null
    private var requestedButtonSend: Boolean? = null
    private var buttonSendBaselinePending = false
    @Volatile private var buttonSendOwner: T? = null
    @Volatile private var execution: ExecutionSnapshot<T>? = null

    val state: StemGestureControlState get() = StemGestureControlState(
        desiredMask = desired.mask,
        requestedMask = requestedMask,
        eligible = context.eligible,
        cameraActive = execution?.plan?.cameraActive == true,
        desiredButtonSend = desired.buttonSend,
        requestedButtonSend = requestedButtonSend,
        scrollingActive = execution?.plan?.buttonSend == true,
    )

    fun configure(token: T, epoch: Long, settings: AppleSettings, write: (Int) -> Boolean): Boolean {
        if (epoch <= 0) return false
        bind(token, epoch)
        if (!ready) buttonSendBaselinePending = writeButtonSend != null && supportsScrolling()
        ready = true
        return apply(settings, write)
    }

    /** A pre-initialization update is local only; configure() performs the first write. */
    fun updateContext(token: T, epoch: Long, next: StemGestureContext,
                      settings: AppleSettings, write: (Int) -> Boolean): Boolean {
        if (epoch <= 0) return false
        bind(token, epoch)
        if (!next.eligible) execution = null
        context = next
        desired = plan(settings)
        return if (ready) apply(settings, write) else true
    }

    fun updateSettings(token: T, epoch: Long, settings: AppleSettings, write: (Int) -> Boolean): Boolean =
        matches(token, epoch) && ready && apply(settings, write)

    fun action(token: T, epoch: Long, type: StemPressType, bud: StemPressBud): StemAction? {
        val snapshot = execution ?: return null
        if (snapshot.token !== token || snapshot.epoch != epoch) return null
        val action = snapshot.plan.action(type, bud)
        return if (execution === snapshot) action else null
    }

    fun action(token: T, epoch: Long, type: StemPressType, bud: StemPressBud,
               expectedForegroundPackage: String?): StemAction? {
        val snapshot = execution ?: return null
        if (snapshot.foregroundAppPackage != expectedForegroundPackage) return null
        if (snapshot.token !== token || snapshot.epoch != epoch) return null
        val action = snapshot.plan.action(type, bud)
        return if (execution === snapshot) action else null
    }

    /** Read without the owner lock when disconnect must abort a blocked transport write. */
    fun needsButtonSendCleanup(token: T): Boolean = buttonSendOwner === token

    /** No transport writes. Retirement of an old socket cannot retire its replacement. */
    fun retire(expected: T? = null): Boolean {
        if (expected != null && transport !== expected) return false
        execution = null
        transport = null
        session = 0
        ready = false
        generation++
        context = StemGestureContext()
        desired = StemGesturePlan()
        requestedMask = null
        requestedButtonSend = null
        buttonSendBaselinePending = false
        buttonSendOwner = null
        return true
    }

    private fun matches(token: T, epoch: Long): Boolean = transport === token && session == epoch && epoch > 0

    private fun bind(token: T, epoch: Long) {
        if (matches(token, epoch)) return
        retire()
        transport = token
        session = epoch
    }

    private fun apply(settings: AppleSettings, write: (Int) -> Boolean): Boolean {
        desired = plan(settings)
        val next = desired
        val manageButtonSend = prepareButtonSend(settings)
        if (configurationRequested(next, manageButtonSend)) {
            publishExecution(next)
            return true
        }
        // A failed change cannot keep executing the old host policy.
        execution = null
        val request = ++generation
        // Firmware has no proven reconnect reset. Clear an earlier process's forwarding first.
        if (buttonSendBaselinePending) {
            if (!requestButtonSend(false, request)) return false
            buttonSendBaselinePending = false
        }
        // Enter through 39=0 then 05=1; leave through 05=0 before restoring 39.
        // Each successful write is retained independently, so a failed second write is retryable.
        val completed = requestPlan(next, manageButtonSend, request, write)
        if (!completed || generation != request || !ready) return false
        publishExecution(next)
        return true
    }

    private fun prepareButtonSend(settings: AppleSettings): Boolean {
        if (buttonSendOwner == null && writeButtonSend != null && supportsScrolling()) buttonSendBaselinePending = true
        val managed = buttonSendOwner != null ||
            supportsScrolling() && (settings.hasStemScrollingRules() || buttonSendBaselinePending)
        if (managed) buttonSendOwner = transport
        return managed
    }

    private fun configurationRequested(next: StemGesturePlan, manageButtonSend: Boolean): Boolean =
        !buttonSendBaselinePending && requestedMask == next.mask &&
            (!manageButtonSend || requestedButtonSend == next.buttonSend)

    private fun requestPlan(next: StemGesturePlan, manageButtonSend: Boolean, request: Long,
                            write: (Int) -> Boolean): Boolean = if (next.buttonSend) {
        requestMask(0, request, write) && requestButtonSend(true, request)
    } else {
        (!manageButtonSend || requestButtonSend(false, request)) && requestMask(next.mask, request, write)
    }

    private fun requestMask(mask: Int, request: Long, write: (Int) -> Boolean): Boolean {
        if (requestedMask == mask) return true
        requestedMask = null
        val completed = write(mask)
        if (!completed || generation != request || !ready) return false
        requestedMask = mask
        return true
    }

    private fun plan(settings: AppleSettings): StemGesturePlan = settings.stemGesturePlan(
        context.copy(scrollingAvailable = context.scrollingAvailable && supportsScrolling()))

    private fun requestButtonSend(enabled: Boolean, request: Long): Boolean {
        if (requestedButtonSend == enabled) return true
        requestedButtonSend = null
        val owner = transport ?: return false
        val completed = writeButtonSend?.invoke(owner, session, enabled) == true
        if (!completed || generation != request || !ready) return false
        requestedButtonSend = enabled
        return true
    }

    private fun publishExecution(plan: StemGesturePlan) {
        if (!ready || !context.eligible) {
            execution = null
            return
        }
        execution = if (session > 0 && (plan.mask != 0 || plan.buttonSend)) {
            transport?.let { ExecutionSnapshot(it, session, plan, context.foregroundAppPackage) }
        } else null
    }
}
