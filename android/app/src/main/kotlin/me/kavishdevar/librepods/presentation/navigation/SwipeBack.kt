package me.kavishdevar.librepods.presentation.navigation

import androidx.compose.animation.core.tween
import androidx.compose.animation.slideInHorizontally
import androidx.compose.animation.slideOutHorizontally
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.input.pointer.positionChange
import androidx.compose.ui.input.pointer.util.VelocityTracker
import androidx.compose.ui.input.pointer.util.addPointerInputChange
import androidx.compose.ui.unit.dp
import androidx.navigation3.runtime.NavEntry
import androidx.navigation3.ui.NavDisplay
import androidx.navigationevent.NavigationEventInput
import androidx.navigationevent.NavigationEvent
import androidx.navigationevent.NavigationEventDispatcher
import androidx.navigationevent.NavigationEventTransitionState
import androidx.navigationevent.compose.LocalNavigationEventDispatcherOwner
import kotlin.math.abs

/**
 * A single Navigation3 transition owns every page, including header, system and edge-swipe back.
 * Entries are single-pane scenes: a page is never claimed by two overlapping custom scenes.
 */
@Composable
internal fun <T : Any> SwipeBackNavDisplay(
    backStack: List<T>,
    swipeEnabled: Boolean,
    onBack: () -> Unit,
    modifier: Modifier = Modifier,
    entryProvider: (T) -> NavEntry<T>,
) {
    val stack = backStack.toList()
    val dispatcher = checkNotNull(LocalNavigationEventDispatcherOwner.current).navigationEventDispatcher
    val edgeInput = remember(dispatcher) { EdgeBackInput(dispatcher) }
    DisposableEffect(edgeInput) {
        edgeInput.attach()
        onDispose { edgeInput.detach() }
    }

    Box(
        modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer).clipToBounds()
            .pointerInput(swipeEnabled, stack, edgeInput) {
                if (!swipeEnabled || stack.size <= 1) return@pointerInput
                val edgeWidth = 24.dp.toPx()
                val width = size.width.toFloat().coerceAtLeast(1f)
                awaitEachGesture {
                    val down = awaitFirstDown(requireUnconsumed = false)
                    // Child controls retain their gestures. This is only the app's left-edge gesture;
                    // Android's own predictive back reaches the same Navigation3 handler directly.
                    if (down.isConsumed || down.position.x !in 0f..edgeWidth) return@awaitEachGesture
                    val velocityTracker = VelocityTracker()
                    velocityTracker.addPointerInputChange(down)
                    var dragging = false
                    var offset = 0f
                    try {
                        while (true) {
                            val event = awaitPointerEvent()
                            val change = event.changes.firstOrNull { it.id == down.id } ?: break
                            if (event.changes.size != 1 || change.isConsumed) break
                            velocityTracker.addPointerInputChange(change)
                            if (!change.pressed) {
                                if (dragging) {
                                    change.consume()
                                    val complete = backStack.toList() == stack &&
                                        (offset > width * .35f || velocityTracker.calculateVelocity().x > 1000f)
                                    if (complete) edgeInput.complete() else edgeInput.cancel()
                                    dragging = false
                                }
                                break
                            }
                            if (!dragging) {
                                val travel = change.position - down.position
                                val slop = viewConfiguration.touchSlop
                                if (abs(travel.x) <= slop && abs(travel.y) <= slop) continue
                                if (travel.x <= slop || travel.x <= abs(travel.y) * 1.5f) break
                                if (!edgeInput.start(NavigationEvent(
                                        swipeEdge = NavigationEvent.EDGE_LEFT,
                                        touchX = down.position.x.coerceAtLeast(0f),
                                        touchY = down.position.y.coerceAtLeast(0f),
                                        frameTimeMillis = down.uptimeMillis,
                                    ))) break
                                dragging = true
                                offset = (travel.x - slop).coerceIn(0f, width)
                            } else {
                                offset = (offset + change.positionChange().x).coerceIn(0f, width)
                            }
                            change.consume()
                            edgeInput.progress(NavigationEvent(
                                swipeEdge = NavigationEvent.EDGE_LEFT,
                                progress = offset / width,
                                touchX = change.position.x.coerceAtLeast(0f),
                                touchY = change.position.y.coerceAtLeast(0f),
                                frameTimeMillis = change.uptimeMillis,
                            ))
                        }
                    } finally {
                        if (dragging) edgeInput.cancel()
                    }
                }
            }
    ) {
        NavDisplay(
            modifier = Modifier.fillMaxSize(),
            backStack = backStack,
            onBack = {
                // A second press in the same frame, or a stale gesture, cannot pop a new page.
                if (stack.size > 1 && backStack.toList() == stack) onBack()
            },
            entryProvider = { key ->
                val entry = entryProvider(key)
                NavEntry(key = key, contentKey = entry.contentKey, metadata = entry.metadata) {
                    Box(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer)) {
                        entry.Content()
                    }
                }
            },
            transitionSpec = {
                slideInHorizontally(tween(220), initialOffsetX = { width -> width }) togetherWith
                    slideOutHorizontally(tween(220), targetOffsetX = { width -> -width / 3 })
            },
            popTransitionSpec = {
                slideInHorizontally(tween(180), initialOffsetX = { width -> -width / 3 }) togetherWith
                    slideOutHorizontally(tween(180), targetOffsetX = { width -> width })
            },
            predictivePopTransitionSpec = {
                slideInHorizontally(tween(180), initialOffsetX = { width -> -width / 3 }) togetherWith
                    slideOutHorizontally(tween(180), targetOffsetX = { width -> width })
            },
        )
    }
}

/** An input adapter, not another back handler or a second animation controller. */
private class EdgeBackInput(private val ownerDispatcher: NavigationEventDispatcher) : NavigationEventInput() {
    private var attached = false
    private var started = false

    override fun onAdded(dispatcher: NavigationEventDispatcher) {
        attached = true
    }

    override fun onRemoved() {
        // The owner can dispose the dispatcher before a pointer coroutine's finally block.
        attached = false
        started = false
    }

    fun attach() {
        ownerDispatcher.addInput(this)
    }

    fun detach() {
        cancel()
        if (attached) ownerDispatcher.removeInput(this)
    }

    fun start(event: NavigationEvent): Boolean {
        if (!attached || ownerDispatcher.transitionState.value !is NavigationEventTransitionState.Idle) return false
        started = true
        dispatchOnBackStarted(event)
        return true
    }

    fun progress(event: NavigationEvent) {
        if (attached && started) dispatchOnBackProgressed(event)
    }

    fun complete() {
        if (attached && started) {
            started = false
            dispatchOnBackCompleted()
        }
    }

    fun cancel() {
        if (attached && started) {
            started = false
            dispatchOnBackCancelled()
        }
    }
}

/** Screen-bound callbacks cannot operate on a destination that replaced their own screen. */
internal fun <T> MutableList<T>.popIfCurrent(screen: T) {
    if (size > 1 && lastOrNull() == screen) removeAt(lastIndex)
}

/** Redirect a restored/finished page without an empty stack or a stale callback removing a new page. */
internal fun <T> MutableList<T>.replaceIfCurrent(screen: T, replacement: T) {
    if (lastOrNull() != screen) return
    val existing = indexOf(replacement)
    if (existing >= 0) {
        while (lastIndex > existing) removeAt(lastIndex)
    } else {
        this[lastIndex] = replacement
    }
}
