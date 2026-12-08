# IED TABLETOP source policy: bounded 9B47 firmware trace

## Finding

The initialized IED policy for `TABLETOP` (raw state 3) requests that the native optical service stop scanning and that this IED adapter stop requesting native acceleration samples. Starting an E9 statistics interval does not override those source settings. This supplies a concrete firmware mechanism consistent with the empty optical interval in the 23:19:23 capture.

The stop-scanning conclusion reaches a named native FSM event, not just an unidentified flag. The physical sensors' power state and successful completion of the native request are outside this proof. Policy tables reside in writable RAM; these are their initialized contents, not a readback from the captured device.

Only the supplied RTPF image was needed. No firmware was executed and no device, app, repository, capture, or earlier analysis artifact was changed.

## Pinned source and reproducibility

- Image: `rtpf.bin`, 238,176 bytes.
- SHA-256: `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`.
- `sampling-policy-evidence.json` contains the policy rows, branch targets, bounded region hashes, and scoped conclusions.
- `bounded-proof.txt` contains the corresponding Thumb disassembly; literal words and policy tables are printed as data.
- `verify_sampling_policy.py` independently parses the image's `fwsg` mapping and checks the pinned bytes, pointer values, branches, state-name strings, policy rows, and native selector targets. It verifies the receipts for the manual dataflow analysis; it is not firmware emulation.

Run the portable verifier without optional dependencies:

```bash
python3 verify_sampling_policy.py --rtpf /path/to/rtpf.bin --out /path/to/results
```

To regenerate the bounded disassembly as well, install Capstone for the selected Python interpreter and add `--disassemble`. In this workspace the command was:

```bash
PYTHONPATH=firmware-review/pydeps python re-pass3-20261208/ied-sampling/verify_sampling_policy.py --rtpf firmware-review/extracted/earbuds/FTAB/rtpf.bin --out re-pass3-20261208/ied-sampling --disassemble
```

Result: 24 byte anchors, 24 pointer words, 15 direct branches, 10 state names, 2 native selector targets, and all 10 policy rows passed.

All code and table offsets below refer to this pinned image. Initialized RAM addresses are identified explicitly. The `fwsg` footer at `0x3a240` identifies the segment table at `0x3a200`. Its DATA entry maps initialized RAM `[0x20a00000, 0x20a021ec)` to file `[0x38000, 0x3a1ec)`. The separate `data-mapping` audit independently corroborates this mapping.

## Complete initialized policy table

Acceleration rows are 8-byte `<II>` structures at RAM `0x20a001a0` / file `0x381a0`. Optical rows are 12-byte `<BxxxIHH>` structures at RAM `0x20a001f0` / file `0x381f0`.

| Policy row and firmware name | Accel mode | Accel interval word | Optical report mode | Optical interval word | Optical current-control u16 words |
|---|---:|---:|---:|---:|---|
| 0 `DISABLED` | 0 | 0 | 0 | 0 | `ffff`, `ffff` |
| 1 `IN_EAR` | 2 | 20000 | 1 | 31250 | `ffff`, `0000` |
| 2 `IN_EAR_DETECT` | 2 | 20000 | 1 | 31250 | `ffff`, `ffff` |
| 3 `TABLETOP` | 1 | 0 | 0 | 0 | `ffff`, `ffff` |
| 4 `IN_CASE_LID_CLOSED` | 0 | 0 | 0 | 0 | `ffff`, `ffff` |
| 5 `IN_CASE_LID_OPEN` | 0 | 0 | 1 | 31250 | `ffff`, `ffff` |
| 6 `OFF_EAR` | 2 | 20000 | 1 | 31250 | `ffff`, `ffff` |
| 7 `POCKET` | 2 | 20000 | 1 | 31250 | `ffff`, `ffff` |
| 8 `IN_EAR_MAYBE` | 2 | 20000 | 1 | 31250 | `ffff`, `ffff` |
| 9 `IN_EAR_TWO_LEDS` | 2 | 20000 | 1 | 31250 | `ffff`, `ffff` |

The interval words remain in native units: this pass does not assign microseconds, milliseconds, or Hz. The current-control fields remain raw u16 values; it does not assign LED identity, physical current units, or a special meaning to `ffff`.

### Raw classifier state is distinct from selected policy row

Algorithm virtual method `+0x20`, bound at `0x30db8` to `0x2938`, selects the policy row. It normally returns the raw state byte at algorithm object `+8`. For raw `IN_EAR` (1) or `IN_EAR_MAYBE` (8), a nonzero DWR mask at object `+0x0c` selects row 9 through predicate `0x2cae`. This does not rewrite the raw state returned by GET D9 or sent in native Input 2. TABLETOP always selects row 3 in this selector.

Consequently, a D9/Input-2 state value of 1 or 8 does not uniquely identify which of those initialized optical policy rows is selected. Row 9's firmware name should not be treated as an additional observed classifier transition in those circumstances.

## Concrete state-to-source chain

### 1. The worker applies a selected row to both adapters

The worker's state-change/state-hint path at `0x3d88–0x3da4` invokes the policy selector. Its loop at `0x3df8–0x3e10` calls each source adapter's virtual method `+0x0c` through helper `0x2ec4a`. Initialization supplies two source adapters: acceleration at RAM `0x20a02200` and Kadabra at RAM `0x20a022b8`.

For Kadabra, vtable `0x30eac + 0x0c` targets `0x5468`, which selects the 12-byte row, compares its cached configuration, and invokes the concrete change handler `0x4f30` through vtable `+0x24`. For acceleration, vtable `0x30edc + 0x0c` targets `0x5804`, which performs the corresponding 8-byte row selection and invokes `0x5a78` through vtable `+0x20`.

The adapters cache the selected configuration after the handler call. Native write failures have diagnostic paths, so the cached source policy is not proof of successful native application.

### 2. TABLETOP sends optical report mode 0 and reaches StopScan

Kadabra handler `0x4f30` prepares native feature report `0x50` with the selected report-mode byte. Its branch at `0x4f4e–0x4f56` skips the current-control and interval-setting paths unless report mode is 1. At `0x4fe6–0x4ff2` it submits the 2-byte mode report through native writer `0x16660`.

For TABLETOP the exact internal request is `50 00`. It does **not** send `52 00 00 00 00`: the mode-0 branch skips feature 0x52 entirely. That distinction is also corroborated by the native SET-0x52 handler at `0x7616–0x7632`, which rejects a zero interval.

The route from the IED adapter to the optical engine is bounded and concrete:

| Stage | Receipt |
|---|---|
| Native service identity | IED initialization resolves `kadabra` at string `0x36737`; pointer `0x4f14` |
| Service SET callback registration | `0x2da44–0x2da56` registers callback `0x2397c` for the same name |
| Native writer | `0x16660–0x1668c` invokes the registered SET callback |
| Ordinary feature forwarding | `0x239ac–0x239b0` forwards to `0x736c` |
| Feature 0x50 dispatch | TBH entry `0x740e` resolves to `0x76e8` |
| Mode payload validation | `0x76e8–0x7702` requires one data byte and calls mode setter `0x7310` |
| Mode-0 branch | `0x7334` selects event 3; `0x7338` calls FSM dispatcher `0x67bc` |
| Named event | Event table `0x31068`, entry 3, points to `kKadabraFSMEventStopScan` at `0x35228` |

An unchanged report mode returns without emitting another event. Mode 1 instead selects event 2, whose literal firmware string is `kkadabraFSMEventStartScan`, provided its stored interval is nonzero.

Firmware diagnostics substantiate the field labels: string `0x34cc3` names a failed Kadabra “report mode” setting; `0x34c6e` names a failed “report interval” setting. Reaching the StopScan dispatch in static code does not establish hardware power-off or its successful occurrence in the supplied capture.

### 3. TABLETOP disables this IED adapter's native acceleration request

At `0x5a7e–0x5a86`, the acceleration handler preserves the row's interval only for mode 2. Other modes force the requested native interval to zero. If the requested interval changes, it stores the new value at adapter `+0xb0`, builds native feature 0 plus the u32 interval, and submits it through `0x16660` at `0x5ace`.

For TABLETOP mode 1, interval 0, the resulting request is `00 00 00 00 00` when replacing a nonzero request. The native callback at `0x5af0` immediately returns when adapter `+0xb0` is zero (`0x5afc–0x5b02`).

This is specific to the IED adapter's native sampling path. The generic acceleration input path at `0x586a–0x5884` also contains a mode-1 gate that accepts only incoming internal messages whose byte `0x19` equals 1. That byte's physical meaning is not established here. TABLETOP therefore does not justify claiming that all motion detection or the global accelerometer is off.

### 4. E9 controls statistics collection independently

The previously traced E9/EA worker at `0x4090–0x40b8` invokes the existing algorithm's start/stop methods. Its start slot `+0x2c` is bound at `0x30dc4` to `0x2a12`. That method clears/reseeds statistics and enables collection at algorithm `+0x920`. It does not choose a different source-policy row, submit an optical mode/interval change, or force acceleration sampling.

An E9 acknowledgement consequently confirms neither that an optical scan was started nor that fresh samples will enter the interval. This behavior explains how a valid collection can finish with untouched optical reset extrema.

## Native payload summary

These are firmware-internal service writes, not AACP opcodes or proposed new host activation requests. Service-local feature identifiers must retain their service identity.

| Purpose | Exact bytes | Condition |
|---|---|---|
| TABLETOP optical report mode | `50 00` | Applied mode-0 row |
| TABLETOP IED acceleration request | `00 00 00 00 00` | Requested interval changes to zero |
| Active optical report mode | `50 01` | Applied mode-1 row |
| Active optical interval | `52 12 7a 00 00` | Interval changes to native value 31250 |
| Active IED acceleration interval | `00 20 4e 00 00` | Interval changes to native value 20000 |

## Relationship to the TABLETOP capture

The prior capture analysis is a separate evidence source, not a new inference from these firmware bytes. The capture ZIP SHA-256 is `2a4b8b1f1566686a54b99e5ca4fc64a8c8bccb469d8ae778b103dbc5d36f0503`. Its frozen detailed results are in `probe018-capture-231923-20261208/ied/capture-statistics.json` and `empty-window-proof.json`.

The user explicitly reported that the left bud was active and both buds were on the table. Independently, the capture records native TABLETOP at approximately 39.905 seconds, before E9 at 50.133 seconds, and a later D9 TABLETOP reply at 84.351 seconds. The returned optical extrema match the exact E9 reset seeds, proving no accepted fresh optical updates in the returned collection state. The nonzero retained B moments have a different scope and do not establish current-interval samples. Zero acceleration moments alone do not prove an exact sample count because that count is not on the wire.

These observations fit the initialized TABLETOP policy: optical scanning can remain stopped while E9 merely opens statistics collection. The capture does not expose the internal mode writes, native return statuses, runtime policy-table contents, or physical sensor power. The static mechanism is proved; its successful execution as the cause of this particular interval remains a well-supported interpretation rather than directly captured fact.

For protocol documentation and a future probe UI, the useful rule is to retain the observed state alongside an E9/EA interval and distinguish reset extrema from fresh optical data. No additional device request or policy override is needed to interpret this capture.
