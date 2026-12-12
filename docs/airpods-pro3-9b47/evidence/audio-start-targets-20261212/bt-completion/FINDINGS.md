# 9B47 last-client Bluetooth completion and selected ST5 consumers

## Result

The previously queued Bluetooth-clock message **`0x105`** is now followed through its installed backend, registered completion callback, and second provider release. For the selected state sequence, a successful backend response does **not** immediately finish Bluetooth cleanup: it releases an **LP provider session**, whose matching completion then permits the Bluetooth clock, synchronization object and shared stream to advance.

With another LP client present, the original instruction replay reaches shared-stream state `40` and emits **ST5** even when the earlier tracker cancellation returned `0xe00002bc`. At ST5 emission, that fixture's tracker is still `updt`. Its integral and other monitored calculator fields remain unchanged throughout the executed continuation. This extends the earlier “another Bluetooth client remains” result to **the last Bluetooth client with another LP client remaining**.

Two limits materially qualify that result:

* Releasing the **last LP client** calls the sequence manager's generic `lrsM` property **`0xca`**, requesting state **`idle`**. The replay stops before graph dispatch. The effects of that generic state request, including any reset or lower lifecycle operation, are not established here.
* The selected audio-manager ST5 consumer calls a **lower stream API before forwarding its app event**. A2DP uses `0x789f4`; HFP uses `0x7d4ec`. Those bodies are explicit recording boundaries. ST5 handling therefore cannot be described globally as harmless logging or pure bookkeeping.

The selected metrics consumer has a narrower, positive result: with its eligibility guards satisfied, **ST5 takes the immediate epilogue and leaves the 72-byte metrics cache unchanged**.

## Evidence and identities

Source is the supplied AirPods Pro 3 9B47 `rkof.bin`, **2,546,848 bytes**, SHA-256:

```text
576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd
```

Code and table addresses are image-relative file offsets. Runtime locations are identified as RAM. This package contains **75 bounded source ranges covering 3,448 bytes**, **31 pinned words**, **28 instruction anchors**, **118 direct branches**, independently decoded state/event tables, and **six controlled original-instruction fixtures**. Counts describe finite evidence coverage; they are not whole-firmware or hardware coverage.

`proof-spec.json` pins the source bytes and the three prerequisite replay scripts. `verify_source.py` checks the image identity, exact ranges, complete Thumb instruction boundaries, direct branches, selected state-table semantics and initialized DATA mapping. `bounded-proof.txt` is its finite source rendering; `verification.json` and `replay-results.json` are the checked receipts.

The replay extends the published [clock-subscriber baseline](../../audio-ingress-20261212/clock-subscribers/FINDINGS.md) and its lifecycle fixture. When this package is placed under an evidence collection, the prerequisite is the sibling collection `audio-ingress-20261212/clock-subscribers`; the command-line options also accept an explicit location. The earlier stream-stop source investigation is [audio-trigger](../../audio-enablement/audio-trigger/FINDINGS.md).

## 1. The installed Bluetooth backend and command boundary

The bootstrap binds the RAM Bluetooth provider **`0x20074840`** to a concrete backend with vtable **`0x238b1c`**. The owner literal at `0x1105b4` is RAM `0x201169f8`; the backend is embedded at owner `+0x60`, RAM **`0x20116a58`**. The binding is at `0x110e2a..0x110e80`, and the constructor stores the backend at provider `+0x2c`.

The selected continuation is:

| Step | Source and behavior |
|---|---|
| Deliver Bluetooth message `0x105` in state `9` | Low-byte event `5` transitions to state `11`; its entry action is `26`. |
| Run entry action `26` | `0x113810` calls provider `+0x2c`, virtual slot `+4`. |
| Resolve the installed method | Vtable word `0x238b20` is Thumb `0x10ab8c`. |
| Build the queued backend request | `0x10ab8c` resolves provider byte `0x40` through the controller map, copies an invalid handle `0xffff` and controller selector into a four-byte context, and schedules `0x10abfc`. |
| Execute the queued callback | `0x10abfc` calls `0x30488(controller_selector, 0xffff, 0)`. |
| Build the lower command | `0x30488` submits internal operation **`0x15`**, four bytes **`00 01 ff ff`**, to `0x2fe68` in the selected fixture. |

The initialized DATA entries at file `0x26b5e0` map controller selector `0` to provider byte `0xa0`, and selector `1` to byte `0x40`. The bootstrap fills their runtime provider pointers at RAM `0x2000b5e4` and `0x2000b5ec`. The verifier checks the image's DATA segment descriptor before using that mapping.

Operation `0x15` is the identifier of this internal lower command interface. This evidence does not equate it with an AACP command or an HCI opcode. The replay records the command at `0x2fe68`; radio execution and response timing are not emulated.

## 2. Backend completion has distinct success and assertion branches

The bootstrap at `0x110f70..0x110f7c` registers **`0x10ac20`** for the same internal operation `0x15` through `0x2fd58`. The lower response-listener dispatcher at `0x30514..0x305ba` checks the operation and record shape before invoking registered callbacks. The replay enters the registered callback with an explicitly supplied controller selector and status; it does not fabricate a packet capture or claim that a real radio completed the command.

`0x10ac20` maps the supplied controller selector back to the provider and builds one of two messages:

| Supplied backend status | Message | Selected Bluetooth state `11` behavior |
|---|---|---|
| `0` | `0x107` | Event `7` runs action `12` and transitions to state `16`. Action `12` releases the LP session. |
| Nonzero, tested with `1` | `0x108` | Event `8` runs action `16`, reaching the firmware assertion at `0xfdc04`, line `0x13c`. |

The nonzero-status fixture stops at the original assertion call. It does not convert an assertion into a recoverable error return, complete cleanup, or issue ST5. This backend status is distinct from the earlier controlled **tracker scheduler-cancellation error**; the two failure inputs occur at different interfaces.

## 3. LP completion is a second gate

The constructor stores the second provider at Bluetooth `+0x5c`. The bootstrap's saved provider at `0x11094e`, carried through `0x110e46..0x110e76`, is RAM **`0x200744f0`**, with vtable **`0x237534`** and descriptor **`0x23975c`**. Its namespace is **`0x4c50`**, written here as LP without claiming a recovered source enum name.

Bluetooth action `12` at `0x113890` calls this provider's virtual `+0x10`, **`0xfee58`**, supplying the handle from Bluetooth `+0x78`. The LP method queues message `0x102`; the selected LP state `3` accepts event `2` with action `2`.

### Another LP client remains

The original LP session code marks the selected session pending, counts existing sessions, removes this session when another remains, and emits LP notification **code `0`**. The installed Bluetooth listener, **`0xfd838`**, requires the notification handle to match Bluetooth `+0x78`. A matching notification whose low flag bit is zero queues Bluetooth **`0x109`**. The wrong-handle fixture confirms that no such message is queued for a different handle.

Delivering `0x109` in Bluetooth state `16` exits parent state `10`, runs its exit action `25`, and then performs action `20` while transitioning to state `0`:

1. Exit action `25` emits BC notification **code `4`** with provider byte `0x40` and its record.
2. Action `20` completes and removes pending Bluetooth sessions through `0xfdfda`, invoking `0xfdc6e` to emit BC **code `1`** for the selected client handle.
3. The already registered synchronization listener queues `0x117`; delivery takes sync state `46` to `109`.
4. The resulting shared-stream `0x126` takes stream state `39` to `40`, whose entry action emits ST5.

The successful-cancellation and failed-cancellation fixtures execute this same continuation. Both require the selected LP session to disappear while the other remains, the selected Bluetooth session to disappear, every generated state-machine message to be delivered, and the expected state and notification outcomes. In the failed-cancellation case, the original two error reports remain visible, the tracker stays `updt`, and neither `perform_stop` nor `pi_initialize` executes in the bounded continuation.

### Last LP client

When that LP session is the last one, LP action `2` queues **`0x104`** instead of completing the session locally. Delivery enters state `4` and its default child `5`; entry action `7` invokes backend `0x10c348`, which schedules callback **`0x10c360`**.

That callback calls sequence singleton RAM `0x20076388`, installed vtable `0x23c198`, slot **`+0xf8`**. The slot resolves to **`0x133c78`**. It builds a 40-byte generic property request:

| Field | Verified value |
|---|---|
| Component | `lrsM`, `0x6c72734d` |
| Property | `0xca` |
| Payload size | `40` bytes |
| Target state word at payload `+0x14` | `idle`, `0x69646c65` |

The source fallback is LRS dispatch `0x12c200` → base property dispatch `0x15a9cc` → state-request helper `0x15ae0c`. Those source edges are pinned, but the replay **stops before the graph property interface executes this request**. At the stop, LP is in state `5`, Bluetooth in `16`, sync in `46`, and the shared stream in `39`. Both selected LP and Bluetooth records remain pending; ST5 has not occurred.

The code after a successful sequence return would queue LP `0x105`, and the LP table routes event `5` toward state `0` and pending-client completion. That is a static conditional continuation, not a replayed successful graph idle operation. Closing the actual `0x15ae0c` lifecycle effects is an outstanding lead.

## 4. Selected ST5 consumers

This package adds two production listener classes to the broker fixture. Their list links and object readiness are explicit seeds, and the original broker's namespace subscription and dispatch run. This is not a claim that every production listener has been enumerated or that boot constructed these particular live objects during the replay.

### Metrics listener

The installed metrics listener table **`0x237588`** points to **`0xff070`**. The handler resolves the stream, requires virtual `+0x10` to be nonzero, and accepts stream types `2` or `1`. The fixture uses the real installed A2DP and HFP getter slots and seeds stream `u16 +0x3c` to `1`, so its no-write result does not rely on an early failed eligibility check.

For ST5, the switch at `0xff0b8`, indexed by `code-2`, selects **`0xff15a`**, the immediate epilogue. A nonzero sentinel pattern across all **72 cache bytes at metrics `+0x24`** remains unchanged. The replay also requires the post-guard switch path and epilogue to execute, and the distinct ST2 clear and ST4 finalization blocks to remain unvisited in the connected A2DP cases.

This establishes the selected metrics handler's ST5 behavior. It does not claim that earlier ST2/ST4 or the DSP snapshot did not update that shared cache.

### Audio-manager listener and its lower API boundary

The installed audio-manager listener table **`0x238f14`** points to **`0x10ea8c`**. It resolves the stream, retains its type, event and ID, and schedules the real **`0x10ed00`** callback with a 24-byte context.

With the selected fixtures' stream ID `0x55aa`, the callback performs:

| Stream class | Lower API entry | Actual argument values at that boundary | Later app event |
|---|---|---|---:|
| A2DP, type `2` | `0x789f4` | `(0x55aa, 1, 0, 0)` | `5` |
| HFP, type `1` | `0x7d4ec` | `(0x55aa, 1, 0, 0)` | `9` |

The lower call occurs **before** the ST5 app mapping. The replay records its exact original arguments, substitutes return `0`, and then executes the later mapping and readiness checks. It calls the source-initialized app receiver address **`0x8f988`**, which is a second recording boundary. The mapping itself is table `0x238f70`: type `2` → event `5`, type `1` → event `9`.

The lower API bodies, app-manager/link state continuation and any MTIC exporter are **not executed in these new fixtures**. Their production side effects, including whether either lower API performs a reset, cannot be inferred from the unchanged tracker sentinel in a run that controls those interfaces. The earlier static audio-trigger package follows the app event to link reporting; that separate source result is not relabeled as new execution here.

## 5. Six fixtures and explicit scope

| Fixture | Required outcome |
|---|---|
| Cancellation success, last BT client, another LP client | Bluetooth `0`, LP `3`, sync `109`, stream `40`; ST5; A2DP lower-API call and app `5`; tracker remains at its post-cancellation snapshot. |
| Cancellation failure, last BT client, another LP client | Same higher-layer completion; tracker remains `updt`, integral `125.25`, two recorded errors, no tracker stop or PI initialization in the executed path. |
| Nonzero Bluetooth backend status | Original BT state-`11` event-`8` assertion reached; no LP release or ST5. |
| Last LP client | Stops at the exact generic `lrsM` idle graph request, with LP `5`, BT `16`, sync `46`, stream `39`. |
| Wrong LP completion handle | No Bluetooth completion message; BT remains `16`. |
| HFP ST5 selected consumers | Metrics cache unchanged, lower HFP API called at its boundary, then app event `9`; this isolated fixture does not establish HFP reachability through the A2DP synchronization sequence. |

The inherited initial states are clock `6`, synchronization `45`, shared stream `39`, and Bluetooth `9`; LP state `3` is added here. Client records, ownership links, registry return, observer interface and app readiness are controlled inputs. Source proves the class and provider bindings, but this fixture does not prove that a live device reached those seeded states together.

Successful allocation, explicit ordered queue deliveries and supplied callback status are part of the test conditions. The inherited tracker fixture controls locks, timestamps, scheduler-cancel result, companion-reader operations, ordinary PLL interface and graph component lookup. Observer/logging and stated diagnostic formatting boundaries remain controlled. Every normal replay call must reach its return sentinel; the two deliberate stops must reach their named boundary.

There is no full firmware boot, IRQ/thread interleaving, radio execution, audible output, host action, device change or on-hardware recovery evidence. These fixtures do not establish that a playback pause or stop in a user interface is equivalent to any numeric state transition above.

## Reproduction

Use Python with Capstone for the source verifier and Unicorn for the replay. The private source file is an input and is not included in this package. The replay requires the hash-pinned published clock-subscriber and lifecycle scripts.

```sh
python verify_source.py \
  --rkof /path/to/rkof.bin \
  --out /tmp/bt-completion-source.json \
  --proof /tmp/bt-completion-proof.txt

python replay_bt_completion.py \
  --rkof /path/to/rkof.bin \
  --baseline /path/to/evidence/audio-ingress-20261212/clock-subscribers \
  --lifecycle-dir /path/to/evidence/audio-lifecycle-20261211/tracker \
  --out /tmp/bt-completion-replay.json
```

Run the replay without `-O` or `-OO`; its assertions are required. The baseline loader executes only the pinned module's imports, constants and replay class, leaving its command-line parser and old fixture suite unexecuted.

Publication allowlist: `FINDINGS.md`, `proof-spec.json`, `bounded-proof.txt`, `verify_source.py`, `verification.json`, `replay_bt_completion.py`, `replay-results.json`. The analysis-time preparation helper is excluded.
