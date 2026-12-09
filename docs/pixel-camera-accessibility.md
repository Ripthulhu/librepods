# Pixel Camera shutter discovery and diagnostics

## Reported environment

The December 2026 failure report identifies Pixel Camera **10.4.117.936816638.14**, package
`com.google.android.GoogleCamera`, on Android **17 / CP4A.261105.040.A1**. LibrePods pixel221
recognized the foreground camera but reported no recognized, actionable shutter. Its adapter
queried only traditional resource names through `findAccessibilityNodeInfosByViewId()`.

## Evidence for the Compose shutter

The Lenswake project recorded the **same Camera version**, versionCode **69481630**, on a
physical Pixel 8 Pro with Android 17 / CP2A.260805.005. Its
[live control observations](https://github.com/po4yka/Lenswake/blob/0d612baf7056531a0c5bc116a50c5bfe5b4d2ced/docs/research/pixel-8-pro-night-sight-time-lapse-2026-09-07.md)
identify the Photo, Video and Time Lapse shutters by the raw resource identifier **`ComposeShutter`**.
The control descriptions vary by mode; they are not used as selectors here.

Its [reduced Video fixture](https://github.com/po4yka/Lenswake/blob/0d612baf7056531a0c5bc116a50c5bfe5b4d2ced/app/src/test/resources/pixel-8-pro-2026-09-09/video.xml)
has an enabled, clickable button with that ID. The
[settings-open fixture](https://github.com/po4yka/Lenswake/blob/0d612baf7056531a0c5bc116a50c5bfe5b4d2ced/app/src/test/resources/pixel-8-pro-2026-09-09/video-settings.xml)
has a disabled shutter, demonstrating why visibility and enabled checks must remain.
The [capture notes](https://github.com/po4yka/Lenswake/blob/0d612baf7056531a0c5bc116a50c5bfe5b4d2ced/docs/research/pixel-8-pro-capture-corrections-2026-09-09.md)
describe fixture provenance and limits. These are external device observations, not a
LibrePods test on the reporting user's device.

Android's [Compose interoperability documentation](https://developer.android.com/develop/ui/compose/testing/interoperability)
explains that exported test tags are raw resource identifiers, and specifically warns against
prepending `package:id/`. The
[view-ID lookup API](https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo#findAccessibilityNodeInfosByViewId(java.lang.String))
documents a fully qualified resource-name argument and limitations for embedded hierarchies.
Consequently, appending `ComposeShutter` to the old lookup calls is insufficient.

## Confirmed on the reporting device

On 9 December 2026, the reporting user confirmed that camera control works with LibrePods
**2.0.0-alpha.1-pixel222** on a **Pixel 10 Pro XL**, Android **17 / CP4A.261105.040.A1**,
and Pixel Camera **10.4.117.936816638.14** (versionCode **69481630**).

Their diagnostic report contains three complete, error-free camera trees. Each exposes
**`ComposeShutter`** as a visible, enabled button with `ACTION_CLICK`; refreshing it succeeds.
Direct view-ID lookup returns **zero** matches for that raw tag. The qualified
`com.google.android.GoogleCamera:id/shutter_button` identifies a parent container without a
click action. This confirms why traversing to the Compose child fixes this camera version.
The service is operating with `isAccessibilityTool=false`.

The adapter readiness checks are **true, true, false** across the three samples. The separate
read-only tree capture still finds a valid Compose button in the final sample, so these
observations do not establish continuous readiness. The diagnostic does not click or verify
saved media; the successful operation is the user's independent confirmation. The raw report
is not included in the repository.

## Implementation

LibrePods traverses the active camera accessibility tree and compares raw `viewIdResourceName`
values against the package-specific allowlist, including `ComposeShutter` and the existing IDs.
Discovery is bounded; incomplete traversal cannot establish a unique target. It keeps exact
package/window matching, visibility, enabled state and advertised `ACTION_CLICK`, then refreshes
and revalidates the target against the current stem session before one action attempt.

This changes target discovery. It does not introduce text matching, coordinate taps, retries
after a click, a claim to be an accessibility tool, or a privileged key-injection path.
An accepted action is not evidence that the camera saved media. The stem-routing policy still
requires AirPods to own the current media route, no call, and a valid control session.

## Capturing a report

1. In **Stem controls → Camera shutter**, enable LibrePods accessibility access if needed.
2. Open **Debug → Camera diagnostics** and press **Capture camera report**. Pixel Camera opens.
3. Leave the normal shutter visible for about eight seconds, then return to LibrePods.
4. Press **Export camera report** and save the JSON file. Attach it with whether the stem
   paused music, attempted a shutter action, or captured media.

This capture works independently of AirPods route eligibility. It asks the **same accessibility
service** used for shutter actions what it can see. It records versions, actual service flags,
event/window identities, per-ID lookup results, candidate properties and a bounded camera tree.
The diagnostic never invokes a shutter action. Up to four samples are retained; capture ends
within 30 seconds. Text and camera preview content are excluded. Short control descriptions
are included only for eligible camera controls, excluding password or sensitive nodes. Reports
are held in app memory until explicitly exported or cleared.

Distinguish discovery from execution when reading a report. A raw tag found by traversal but
absent from view-ID lookup supports the Compose discovery explanation. A disabled control,
missing click action, changed window, ambiguous target or incomplete traversal requires its
own explanation. Missing nodes alone do not prove an Android accessibility restriction.
