package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType

/** Updates are serialized by the caller; action lookup never waits for a transport write.
 * T is an identity token, not an equals-based device identifier. */
internal class StemGestureSession<T : Any> {
    private data class ExecutionSnapshot<T : Any>(val token: T, val epoch: Long, val plan: StemGesturePlan)

    private var transport: T? = null
    private var session = 0L
    private var ready = false
    private var generation = 0L
    private var context = StemGestureContext()
    private var desired = StemGesturePlan()
    private var requestedMask: Int? = null
    @Volatile private var execution: ExecutionSnapshot<T>? = null

    val state: StemGestureControlState get() = StemGestureControlState(
        desiredMask = desired.mask,
        requestedMask = requestedMask,
        eligible = context.eligible,
        cameraActive = execution?.plan?.cameraActive == true,
    )

    fun configure(token: T, epoch: Long, settings: AppleSettings, write: (Int) -> Boolean): Boolean {
        if (epoch <= 0) return false
        bind(token, epoch)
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
        desired = settings.stemGesturePlan(context)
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
        desired = settings.stemGesturePlan(context)
        val next = desired
        if (requestedMask == next.mask) {
            publishExecution(next)
            return true
        }
        // A failed change cannot keep executing the old host policy.
        execution = null
        requestedMask = null
        val request = ++generation
        val completed = write(next.mask)
        if (!completed || generation != request || !ready) return false
        requestedMask = next.mask
        publishExecution(next)
        return true
    }

    private fun publishExecution(plan: StemGesturePlan) {
        if (!ready || !context.eligible) {
            execution = null
            return
        }
        execution = if (session > 0 && plan.mask != 0) {
            transport?.let { ExecutionSnapshot(it, session, plan) }
        } else null
    }
}
