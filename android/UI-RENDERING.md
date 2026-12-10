# UI navigation and rendering

## Pixel226 correction

Pixel225 changed the navigation background and reduced several settings observers,
but physical testing still found black frames, severe scrolling lag and back
navigation that could remain stuck until the app was force-closed. Both Android
Back and LibrePods' own back arrow were affected across menus. Matching the
background colour was insufficient: a frame can have the correct background and
still have lost its page content.

### One transition owner

The former `SwipeBackSceneStrategy` placed both the current and previous
`NavEntry` inside every custom scene, animated those pages independently and gave
each scene a receiver for the same back-request channel. Navigation3 also manages
scene transitions and gives each entry a single rendering location. Overlapping
custom scenes could therefore retain a page shell after its content moved to
another scene. The anonymous scene objects also lacked the value equality that
Navigation3 requires for stable scene transitions.

`SwipeBackNavDisplay` now uses Navigation3's ordinary single-pane scenes and its
forward, pop and predictive-pop transition specifications. The app's left-edge
drag supplies navigation events to the same dispatcher used by system Back; it
does not install a competing back handler or move page layers itself. Header
buttons change the stack through callbacks bound to their own current screen.
An outgoing screen cannot pop or open another destination after it has left the
top of the stack. Disconnect handling changes the stack directly rather than
waiting for an animation receiver to acknowledge each pop.

Each destination paints its own themed surface while its content is animated.
Navigation3's saveable-state entry decorator retains page state, including lazy
list position, when a screen is revisited. Screen-owned previews, such as the
motion preview, retain their existing acquire/release lifecycle; disposing a
covered destination releases its preview owner. A restored device destination whose
device has not yet reappeared renders a connection message and a working back
action. The route remains available for a transient service rebind; the app does
not remove it solely because the initial device map is empty.

The relevant library contracts are documented in Android's
[scene ownership and equality guide](https://developer.android.com/guide/navigation/navigation-3/scenes)
and [destination animation guide](https://developer.android.com/guide/navigation/navigation-3/animate-destinations).
The implementation was checked against the project's pinned Navigation3 source,
not an assumed newer API.

### Work removed from scrolling

Ordinary `StyledScaffold` pages previously captured the scrolling body into both
a Kyant backdrop and a Haze source, then sampled those layers for fixed header
chrome. The shared scaffold now draws an opaque themed header and lightweight
rounded controls without those full-screen captures or the full-screen light
theme shadow. Explicit overlay backdrops remain available to controls that need
them.

Idle sliders and the ordinary noise-control selection also avoid their backdrop
capture and refraction path. Their gesture handling and active feedback remain
available. Resting controls no longer require their glass effects to follow
every scrolling frame. The resting white slider thumb retains a subtle static
outline so it stays visible against light settings cards.

The overview keeps its dedicated display-state flow. `NativeSpatialAudioRow`
previously collected the complete `AppleViewModel.uiState` merely to read
`controlSession`, activating diagnostic/history and remote-preference work through
an otherwise filtered page. It now collects a distinct session flow while
retaining connection, owner and stale-session checks.

## Pixel227 performance follow-up

The remaining connected-settings lag prompted a second pass over the work done
when rows enter the viewport and when controls animate. The changes below remove
specific eager work and per-frame recomposition. Their effect on physical Pixel
frame timing has not yet been measured.

### Individual lazy rows

The audio, connection and conversation-playback groups previously placed many
controls inside one lazy item. Once any part of a group became visible, its whole
body had to be composed and measured. `StyledListSection` now describes the group
without rendering its rows, and `LazyListScope.styledListSection` emits the title
and each control as separate lazy items. Only rows near the viewport, including
the lazy layout's prefetch allowance, need their row bodies composed.

Each row has a semantic key scoped to its section, such as
`connection/ear-detection`, and a `contentType` for structurally similar controls.
Conditional controls therefore keep their identity when neighbouring controls
appear or disappear, while Compose can reuse compatible row compositions. The
section builder rejects missing or duplicate row keys. Each row still receives
its position and group count so dividers and the Apple and Material card shapes
follow the same group boundaries.

Collection is inline with its caller, including the keyed builder wrapper. A
conditional state change therefore rebuilds the scope and descriptor snapshot
together; restarting only a mutable collection lambda could leave an old
snapshot attached to newly positioned row content despite stable row keys.

This follows Android's warning that
[putting many elements in one lazy item defeats independent composition](https://developer.android.com/develop/ui/compose/lists#tips-on-using-lazy-layouts).
The change defers row bodies; it does not claim that building the small section
descriptions or reading the overview's state has become lazy.

### Resolve one icon and animate in the appropriate phase

`IconSet.fromName` previously rebuilt a map containing all 56 named vectors for
every lookup. That evaluated every vector getter even when the caller needed
only a checkmark or chevron. A shared table of property accessors now resolves
only the requested icon from the current icon set. The all-icons preview can
still explicitly request the full map.

Apple `StyledListItem` indicators now draw an `Icon` directly instead of formatting
and parsing rich text for a standalone glyph. Their former inline dimensions,
font scaling and line height are retained. The selection fade reads its animated
alpha inside `graphicsLayer`, so intermediate alpha frames update the layer
without recomposing the row. The pressed-background animation reads its colour
inside `onDrawBehind`; `drawWithCache` retains the outline until the relevant
size, shape or drawing inputs change. This also covers the colour fade after a
press is cancelled by a scrolling gesture.

The pressed and selected state changes still update composition when their
targets change. The work removed is the repeated composition and associated
layout caused solely by the intermediate animation values. Android documents
this distinction in its
[phase-aware animation guidance](https://developer.android.com/develop/ui/compose/animation/quick-guide#optimize-animation-performance),
[deferred state-read examples](https://developer.android.com/develop/ui/compose/performance/bestpractices#defer-reads)
and [graphics-modifier contracts](https://developer.android.com/develop/ui/compose/graphics/draw/modifiers).
Moving an animation into a layer is not proof that its GPU cost is negligible;
alpha and render effects can still require offscreen compositing.

### Reuse the spatial controller's connection

A spatial-audio row whose controller already reports support now uses that
controller's state without constructing an additional `ShizukuAudioClient` when
the row enters composition. The controller owns its root connection and its
reconnection loop. Before support is known, the row retains a temporary client
for permission recovery, connects it on resume and closes it when that branch
or the row leaves composition.

The controller's supported-capability flag is distinct from live spatial
availability. Existing availability, busy, connection and captured-owner checks
continue to govern changes. This removes redundant client construction for a
ready row; it does not introduce a new permission or change the native audio
policy.

## Verification

Navigation regression checks use actual page content as well as themed surfaces.
They cover forward and back transitions, system and header Back, repeated input,
cancelled and interrupted gestures, stale callbacks, root back behaviour, saved
list state and missing-device recovery. The existing controls and navigation
tests continue to exercise slider, switch and child back-handler ownership.
Manual-clock checks advance one frame at a time and drain Android layout work
between frames. A single large Compose-clock jump is not used as evidence that
the Android host has processed and drawn the resulting transition.

Native Robolectric render tests exercise Apple and Material themes and save
reviewable images under `app/build/overlay-previews/`, which Android CI uploads.
The fixed-header comparison requires exact equality in its fully covered
interior and records changes at the antialiased rounded boundary separately.
The spatial-row integration test uses a real ViewModel to check that unrelated
device reports do not activate the full UI preference subscriptions and that
session replacement still updates ownership.

Pixel227 adds coverage for composing a bounded number of rows in a long group,
reaching the final control, preserving row state across conditional insertions,
and resolving only the requested icon getter. Rendering checks exercise pressed
colour and selection-alpha changes while checking that intermediate frames do
not recompose the rows, and compare indicator geometry at larger font sizes. A
spatial-row test removes and recreates a ready row several times, checks that no
extra root client is constructed, and verifies that the toggle still delegates
to the existing controller. That test models composition entry and exit rather
than measuring a physical scroll or root-service timing.

These are functional and rendering checks. They do not measure physical Pixel
GPU time, dropped frames or sustained scrolling performance. The source changes
remove identified repeated work and navigation ownership conflicts; physical
smoothness must be assessed using the signed release on the device. Run
`./gradlew :app:verifyPixel` for the project's Android validation gate.

### Physical-device follow-up

Android's built-in
[System Tracing](https://developer.android.com/topic/performance/tracing/on-device)
can record and share a Perfetto trace on the phone without an ADB connection:

1. In Android **Developer options → System Tracing**, enable its Quick Settings
   tile.
2. Open the signed release with the AirPods connected, start **Record trace**,
   and scroll the connected-settings page down and back up. Open and leave a few
   menus using both the header arrow and Android Back.
3. Stop recording from the tile or notification and share the saved trace. Keep
   the reproduction short and record the app version, theme and refresh-rate
   preference so a later build can repeat the same journey.

In [Perfetto's FrameTimeline](https://perfetto.dev/docs/data-sources/frametimeline),
compare the app's expected and actual frame intervals, then inspect the matching
main-thread, RenderThread and SurfaceFlinger work. A missed deadline establishes
jank but does not by itself identify recomposition as the cause. The actual
timeline includes GPU completion; SurfaceFlinger-caused delays can be identified
separately. Use the deadline of each frame rather than assuming a fixed 16 ms
budget on a variable-refresh display. Named composable sections require the
appropriate [composition-tracing setup](https://developer.android.com/develop/ui/compose/tooling/tracing)
and are not promised by an ordinary release trace.

Pixel227 adds no diagnostics menu, Macrobenchmark module or profileable build
configuration. Local and CI rendering checks therefore establish correctness and
the specific work reductions above, not a physical frame-time improvement.
For a future repeatable timing comparison, Android recommends a release-derived,
non-debuggable, [profileable target](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-overview) with
[Macrobenchmark frame metrics](https://developer.android.com/topic/performance/benchmarking/macrobenchmark-metrics#frametimingmetric)
on a [physical device](https://developer.android.com/topic/performance/benchmarking/benchmarking-in-ci).
Keep scrolling and menu transitions as separate measured journeys, retaining
per-iteration traces and the frame-duration and deadline-overrun distributions.

No AACP wire format, firmware policy, stem assignment, charging command or native
audio configuration changes in this correction. The related host-side invariant
is recorded in [the protocol contracts](PROTOCOL.md#automatic-settings-and-live-edits).
