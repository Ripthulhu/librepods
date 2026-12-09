# Stem controls

The Android device page groups supported AirPods' stem preferences under **Stem controls**.
The same themed list components are used in both the Apple and Material designs. Existing
native hold/call controls remain available for dongles and models without host stem control.

## Everyday assignments

Choose **Left** or **Right**, then **Single press**, **Double press**, or **Triple press**.
The picker offers the normal media actions, assistant, listening-mode cycling,
**Toggle Conversation Awareness**, and **Do nothing**. Conversation Awareness appears only
on supported models. Its toggle starts from the current valid device report, or a more recent
pending request, so repeated presses alternate correctly. It does not infer a state from
cached or missing information.

Native and explicitly assigned equivalent media actions share one visible choice. Existing
stored preferences are preserved until the user chooses an action. Press and hold continues
to use the existing assistant/listening-mode settings; call controls retain their existing
native settings. **Press & swipe settings** contains native timing and volume swipe settings.

Custom actions apply while these AirPods own the phone's media route and there is no call.
They do not require music to be playing.

## App rules

Open **App rules → Add app**, search for an app, and choose its overrides. The picker queries
launcher activities in the current Android profile using the manifest's `MAIN`/`LAUNCHER`
visibility declaration. It does not request `QUERY_ALL_PACKAGES`.

Each app can override the six left/right click assignments and the swipe behavior.

| Choice | Behavior |
| --- | --- |
| Use default | Follow the corresponding global preference, including later changes to it. |
| A media action marked AirPods default | Explicitly use the ordinary AirPods media action even if the global preference is custom. |
| Another action | Use it only while this app is in the foreground. |

Selecting an app or opening its detail page does not create a rule. The first explicit
override creates one; resetting every override to **Use default** removes it. An existing
rule can also be removed from its detail page. Missing apps remain removable.

LibrePods accessibility access supplies the actual foreground package. Rules match that
package exactly. When the service is unavailable, the global assignments apply. A foreground
change invalidates the previous execution snapshot before a replacement mapping can run.
The service also rechecks the captured package, action, device, socket, control session,
audio route and call state immediately before execution.

## Swipe scrolling

Choose **Swipe action → Scroll screen** globally, or set it in an app rule while keeping
global swipes set to **Volume**. The current supported model is **AirPods Pro 3**. Scrolling
requires LibrePods accessibility access and an interactive, unlocked screen. The UI marks
the new end-to-end integration experimental until it has been tested on the phone.

Swipe **up** to scroll toward the top of the content; swipe **down** to move farther down.
Either stem works. An app-specific **Volume** override restores ordinary volume swipes even
when the global preference is scrolling.

### Accessory control

This uses the already captured `0x0019` classified directions (`03` up, `04` down; `01` left
bud, `02` right bud) and the documented Button Send route. See
[the firmware and capture findings](airpods-pro3-9b47/evidence/implementation-opportunities/gestures/FINDINGS.md)
and [capture findings](airpods-pro3-9b47/capture-findings.md).

One session owner coordinates both control words:

- Enter scrolling by clearing the selective `0x39` mask, then requesting Button Send
  `0x05 = 1`. The resulting host policy contains both swipe directions and every press/hold
  action on both buds, including native media/listening-mode fallbacks.
- Leave by requesting `0x05 = 0` before restoring the current composed `0x39` policy.
  Button Send uses zero/nonzero; value `2` would enable it, not turn it off.
- Establish a Pro 3 baseline of `0x05 = 0` on a fresh accepted connection to clear a possible
  request left by an interrupted process. Do not assume firmware resets the value on reconnect.
- Retain successful wire fields across a partial failure, publish no partial execution plan,
  and retry the latest context with the original socket/session. Accepted-service disconnect
  attempts native restoration before closing; peer-initiated service closure preserves the
  existing close-response-only behavior.

These are completed transport requests, not accessory readback acknowledgements. Existing
capture evidence proves directional delivery and the traced native-dispatch bypass; unresolved
firmware mode branches still prevent a universal claim about every possible context.

### Android control

The active app and window must still match when the scroll executes. LibrePods searches a
bounded set of top-level scroll viewports, preserving sibling panes. This avoids traversing
every off-screen item in a long list or web page. It prefers a focused viewport, then the
largest visible viewport; equal competing regions are left alone.

Directional scroll/page semantics are preferred. Generic forward/backward semantics are used
only for known vertical content. When a complete search finds no semantic scroll action, a
single vertical touch gesture stays inside the same foreground window. Disabled, hidden,
foreign, ambiguous, or stale targets do not trigger this fallback. A rejected semantic action
does not cause a second scroll attempt. Screen content is not retained.

Android references:
[scroll actions](https://developer.android.com/reference/android/view/accessibility/AccessibilityNodeInfo.AccessibilityAction)
and [gesture dispatch](https://developer.android.com/reference/android/accessibilityservice/AccessibilityService#dispatchGesture(android.accessibilityservice.GestureDescription,android.accessibilityservice.AccessibilityService.GestureResultCallback,android.os.Handler)).

## Camera and diagnostics

**Camera shutter** exposes Pixel Camera, trigger selection, and accessibility setup when
needed. A ready camera shutter temporarily takes priority over the matching app-specific
press. Other assignments remain in effect. The user-confirmed Pixel Camera Compose shutter
implementation is retained; see [Pixel Camera evidence](pixel-camera-accessibility.md).

Camera status and explicit capture/export tools live under **Debug → Camera diagnostics**.
Audio diagnostics are also under Debug. Enable debug mode in app settings to access them.
Opening the ordinary stem menus neither captures diagnostics nor changes settings.
