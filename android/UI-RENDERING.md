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

These are functional and rendering checks. They do not measure physical Pixel
GPU time, dropped frames or sustained scrolling performance. The source changes
remove identified repeated work and navigation ownership conflicts; physical
smoothness must be assessed using the signed release on the device. Run
`./gradlew :app:verifyPixel` for the project's Android validation gate.

No AACP wire format, firmware policy, stem assignment, charging command or native
audio configuration changes in this correction. The related host-side invariant
is recorded in [the protocol contracts](PROTOCOL.md#automatic-settings-and-live-edits).
