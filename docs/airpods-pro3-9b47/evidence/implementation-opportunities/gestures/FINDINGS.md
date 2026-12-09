# Useful feature: deliberate stem delegation and custom actions

## Result

**9B47 has a real replacement path for classified stem gestures.** For a gesture selected by the effective control `0x39` mask, or when the selected peer's Button Send value is nonzero, the general gesture consumer sends AACP `0x19` and exits without calling its ordinary native action dispatcher. This is stronger evidence than observing a callback alone. It establishes suppression of that firmware dispatch path, including the downstream media and call action selection. It does **not** establish that every firmware context and every possible outgoing command is silent.

The immediately useful application feature is **custom single/double/triple actions, including a deliberate “do nothing” action, with separate left and right host mappings**. The app already implements host-side hold actions; click customization and swipe callbacks are not currently implemented. A single owner must combine all gesture requirements into one per-peer configuration. Independent features writing `0x39` would overwrite each other.

No device was contacted, no app code changed, and no new hardware behavior was observed in this pass. The evidence is from the exact supplied RKOF and public app source pinned at commit `12c7de6763dfa473e0d0afcce3ba94f385272449`.

## Exact source contract

Control framing remains:

```text
04 00 04 00 09 00 CONTROL_ID VALUE0 VALUE1 VALUE2 VALUE3
```

`0x39` and `0x05` are control identifiers inside opcode `0x09`. The four value bytes are little endian. They are not raw sensor reports. The classified event is:

```text
04 00 04 00 19 00 EVENT BUD
```

### Wire bits, internal gesture codes and callback codes

The control setter at `0x96594–0x965ca` translates six wire bits into internal gesture-bit positions. The callback table at `0x24266c` contains `05 06 08 07 03 04`, indexed by internal gesture minus one.

| Wire `0x39` bit | Internal gesture code / mask bit | AACP `0x19` event | Established classification |
|---:|---:|---:|---|
| `0x01` | 1 / `0x02` | `0x05` | Single press |
| `0x02` | 2 / `0x04` | `0x06` | Double press |
| `0x04` | 4 / `0x10` | `0x07` | Triple press |
| `0x08` | 3 / `0x08` | `0x08` | Hold |
| `0x10` | 5 / `0x20` | `0x03` | Swipe up |
| `0x20` | 6 / `0x40` | `0x04` | Swipe down |

Only these six input bits contribute to this setter's stored mask. Higher value bits are ignored by this remapping branch. The swipe bit mapping is now established in firmware; it does not by itself prove suppression of the separate swipe-family path described below.

The serializer at `0x96260` maps **internal bud value 2 to callback bud 1**, otherwise callback bud 2. Existing marked captures establish **callback `BUD=1` as left and `BUD=2` as right**; physical side is grounded in those captures, not inferred from the internal number. Their vectors are documented in the existing stem-input protocol page. Do not copy this convention into raw HID `LocationID`.

### The mask is per host peer, not per bud

The setter uses a peer lookup, a record stride of `0x98`, and stores one internal mask at peer field `+0x63`. There is **no left/right selector in this setter**. A nonzero mask sets the selected peer's field `+0x64` to 1 and clears that field on the other record; it leaves the other record's mask at `+0x63` intact. A zero mask clears the selected record's flag without reactivating the other record. The consumer uses this flag in its current-peer versus alternate-peer routing decision; calling it an exclusive permanent ownership lease would overstate the evidence.

**Application consequence:** selecting a custom action for one bud delegates that gesture family from both buds on the selected host path. The app must define and dispatch the other bud's behavior too. A UI cannot promise “only the left bud's native action changes” merely because it stores a left-side preference.

### General consumer: forwarding replaces native dispatch

The installed consumer is `0xe9514`, referenced by vtable word `0x243018`; the constructor installs that vtable at `0x180032–0x180036`. It obtains a selected peer/context through `0x8f294`, reads Button Send through `0x9463c` and the internal mask through `0xa7d84`, and applies peer-selection conditions before testing the gesture.

At `0xe95bc–0xe95c4` the decision is:

```text
if ButtonSend != 0 or (effective_internal_mask & (1 << internal_gesture)) != 0:
    serialize callback 0x19
    clear pending state and exit
else:
    consider secondary click suppression
    then consider native action selection
```

The callback is sent at `0xe95e2`. The branch exits at `0xe960c`; it does not fall through to native action mapping. The native branch starts at `0xe9656`, chooses a context at `0xe96ea`, and reaches the ordinary action dispatcher `0x94660` through `0xe959c–0xe95a2`. The serializer's return status is not tested to restore the stock action. **A failed or undelivered callback is not automatically converted back into a native media action in this path.**

The downstream dispatcher contains distinct native media operations: action 12 reaches operation `0x44` (play), 13 reaches `0x46` (pause), 14 reaches `0x4b` (forward/next), and 15 reaches `0x4c` (backward/previous). Its actions 1 and 2 reach literal commands `ATA\r` and `AT+CHUP\r`. The delegation decision occurs before this context-dependent dispatcher. Therefore it is not restricted to media playback and must not be assumed to preserve call-answer, end-call or other native call behavior.

This is a **specific bypass proof**, not an exhaustive audit of every side effect. A notification/helper call precedes event sending, the no-selected-peer path is separate, and the complete lifetime of every state/context was not established. A live AVRCP/HFP capture remains necessary before a release can advertise unconditional absence of outgoing media/call commands.

### Secondary effect: a single-click takeover also consumes undelegated multi-clicks

At `0xe9648–0xe9654`, after the selected gesture failed the forwarding test, firmware checks internal mask bit 1. If single press is delegated and the current gesture is internal 2 or 4, it exits without native dispatch. These are double and triple press.

The following table applies to the traced general consumer after its peer/context selection, with Button Send zero:

| `0x39` value | Single | Double | Triple | Hold |
|---:|---|---|---|---|
| `0x00` | Native fallback | Native fallback | Native fallback | Native fallback |
| `0x01` | Callback | Dropped | Dropped | Native fallback |
| `0x02` | Native fallback | Callback | Native fallback | Native fallback |
| `0x04` | Native fallback | Native fallback | Callback | Native fallback |
| `0x07` | Callback | Callback | Callback | Native fallback |
| `0x08` | Native fallback | Native fallback | Native fallback | Callback |
| `0x0f` | Callback | Callback | Callback | Callback |

“Native fallback” means the native context/action code remains eligible, not a guarantee of a particular audible result. “Dropped” means no classified callback and no native action dispatch on this branch.

**Design consequence:** when a feature customizes single press but wants double/triple to continue working, it should deliberately own all three click families (`0x07`) and implement their desired host behavior. Merely requesting `0x01` does not preserve native double/triple behavior. If holds are also owned, the composed request becomes `0x0f`. If the intended behavior is to silence multi-clicks, the `0x01` behavior is useful, but should be described explicitly.

### Button Send is broader and separately consulted by swipes

Control `0x05` stores the complete word at peer field `+0x10` (`0x967e8–0x967fa`). Getter `0x9463c` normalizes any nonzero word to true. Value 2 is enabled; zero is disabled.

Button Send overrides the general mask test and thus forwards recognized gestures even if their `0x39` bit is clear. It is also checked in a separate swipe-family handler for internal gestures 5/6 and event subtypes `0x0d`/`0x19`. That handler checks Button Send at `0x16bb44`, sends `0x19` at `0x16bb66`, and branches past its native action builder and dispatcher. With Button Send zero, its native branch is `0x16bd06–0x16bd36`.

**That separate swipe branch does not consult the `0x39` mask.** Consequently, the newly mapped `0x10`/`0x20` bits are not sufficient evidence for claiming that a `0x39`-only request replaces every swipe volume operation. Button Send is the already observed route for classified up/down in the prior marked Probe captures. It should remain a deliberate alternative, not be enabled merely to add click customization.

There are mode gates and a pre-gate call to `0x1687d4`. A separate mode recheck at `0x16bcca–0x16bcfa` can reach a native builder without the Button Send test if that context changes. These limits prevent a universal “all volume effects are disabled” statement. No new meaning is assigned here to those unresolved mode predicates or float-valued native actions.

## Implementation opportunity and current app conflicts

The pinned app already has:

- Strict eight-byte `0x19` packet parsing and validated left/right callback buds.
- Single, double, triple and long-press enum values.
- A `StemAction` enum containing play/pause, previous, next, assistant and noise-mode cycling.
- Current-socket, current-device and local audio-route guards around host hold actions.
- A functioning host hold implementation using mask `0x08` when either side requests the assistant, with host noise-mode fallback for the other side.

The missing work is concrete:

1. **One gesture configuration owner.** Replace independent masks with a composed state for all consumers. `AppleDevice.applyHoldActions()` currently writes exactly 8 or 0 during initialization and settings changes. A camera/custom-click feature that writes 1 or 7 independently would erase hold delegation, and a later hold update would erase the click request. `sendRawGesturesConfig()` only builds the four click/hold bits and does not provide ownership composition.
2. **Per-bud click preferences and dispatch.** Current settings only persist left/right hold actions; `hostHoldAction()` rejects every non-hold event. The service consumes only assistant/noise-cycle hold results. The presence of media entries in `StemAction` does not implement click dispatch. Add an explicit do-nothing action for intentional suppression, and decide host fallback for both buds.
3. **Swipe enum and parser support, if a separate swipe feature is chosen.** Current `StemPressType.fromByte()` only accepts `05–08`; `StemPressPacket.parse()` throws for `03/04`. Ordinary `0x19` swipes therefore cannot reach a new action handler until the type contract is extended. Do not turn on Button Send before a complete host policy exists for the other gesture families it replaces.
4. **Lifecycle and state confidence.** The current hold path marks local requested state after socket-write success. It does not wait for a `0x39` acknowledgement/readback. A new UI should distinguish requested configuration from device-confirmed application. This pass did not establish a read/query protocol for these fields, automatic expiry, or guaranteed reset on logical service closure.
5. **Explicit call/multipoint policy.** The firmware gate precedes call-context native behavior. Initial custom-control UX should make its scope explicit and avoid a promise that native call controls survive takeover. Retaining them requires verified restoration or equivalent host call handling and a test for transitions. Current peer-selection and source-socket guards are useful foundations but are not proof of every multipoint outcome.

For temporary ownership, save the app's composed configuration, restore it while the same accepted logical service is live, and retire pending actions on socket/service changes. If a previously observed device value is unavailable, writing zero is a clear request, not restoration of a known original value. Never send ordinary restoration writes after service-4 closure has been accepted. A nonzero request also changes peer-selection flags, so restoring one numeric mask does not establish full restoration of another host's routing state.

## Novelty and confidence boundaries

The new contribution is the **consumer-level replacement proof**, the six-bit mapping, the **secondary single→double/triple suppression**, and the per-peer/per-bud consequence. It explains why a custom-action feature can work, how to choose click masks, and why an independent UI toggle would conflict with current hold handling.

This pass does not revisit the rejected horizontal/finger-roll detection idea. Up/down remains the existing classified/raw evidence. It does not claim that raw IED or optical telemetry provides a better source of click events. The useful IED work remains a separate diagnostic lifecycle task.

## Evidence and reproduction

The proof package includes only 38 bounded firmware regions, their hashes, direct branch targets, selected literal words, and six public source files' hashes/excerpts. No complete firmware image, capture ZIP, device address, serial, key or personal log is included.

- `proof-spec.json`: exact bytes and SHA-256 for each range, plus branch/literal relationships.
- `firmware-excerpts.md`: annotated disassembly; tables and data are not decoded as code.
- `source-spec.json` and `source-excerpts.md`: pinned app provenance and relevant code.
- `extract_proof.py`: reproduces excerpts from a locally supplied original image and checkout.
- `verify_gestures.py`: standard-library verification of original-image identity, bounded bytes, branches, tables, semantic anchors and source hashes; also emits the explicitly scoped decision model.
- `verification.json`: the verifier receipt. This is a static verification result, not a hardware validation claim.

```sh
python verify_gestures.py --rkof /path/to/9B47/rkof.bin --repo /path/to/librepods
```

Source contents, rather than the checkout's current HEAD name, are verified. Later documentation-only commits can therefore reproduce the source audit if those app files are unchanged.
