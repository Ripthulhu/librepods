package me.kavishdevar.librepods.core.devices

import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType

/** Serialized by its caller. T is an identity token, not an equals-based device identifier. */
internal class StemGestureSession<T : Any> {
    private var transport: T? = null
    private var session = 0L
    private var ready = false
    private var generation = 0L
    private var context = StemGestureContext()
    private var desired = StemGesturePlan()
    private var requestedMask: Int? = null
    private var active: StemGesturePlan? = null

    val state: StemGestureControlState get() = StemGestureControlState(
        desiredMask = desired.mask,
        requestedMask = requestedMask,
        eligible = context.eligible,
        cameraActive = active?.cameraActive == true,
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
        context = next
        desired = settings.stemGesturePlan(context)
        return if (ready) apply(settings, write) else true
    }

    fun updateSettings(token: T, epoch: Long, settings: AppleSettings, write: (Int) -> Boolean): Boolean =
        matches(token, epoch) && ready && apply(settings, write)

    fun action(token: T, epoch: Long, type: StemPressType, bud: StemPressBud): StemAction? {
        if (!matches(token, epoch) || !ready || !context.eligible) return null
        return active?.action(type, bud)
    }

    /** No transport writes. Retirement of an old socket cannot retire its replacement. */
    fun retire(expected: T? = null): Boolean {
        if (expected != null && transport !== expected) return false
        transport = null
        session = 0
        ready = false
        generation++
        context = StemGestureContext()
        desired = StemGesturePlan()
        requestedMask = null
        active = null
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
            active = next
            return true
        }
        // A failed change cannot keep executing the old host policy.
        active = null
        requestedMask = null
        val request = ++generation
        val completed = write(next.mask)
        if (!completed || generation != request || !ready) return false
        requestedMask = next.mask
        active = next
        return true
    }
}
