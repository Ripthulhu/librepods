# Live capture findings: AirPods Pro 3 / 9B47

The diagnostic captures establish classified swipe forwarding, a twenty-service WX catalog, and continuous raw stem input on each physical side in **separate sessions**. The successful raw stream carries original channel readings, force, touch diagnostics, physical squeeze transitions, and internal classifications. A signed D4 field supplies a continuous trajectory whose direction agrees with all **21 left and six right** classified swipes examined here.

These are observations from the standalone AirPods Probe experiments on 8 December 2026. Firmware-backed layouts and implementation constraints are documented in [stem-input.md](stem-input.md); host-side static findings are in [host-features.md](host-features.md). The [public evidence index](evidence/README.md) contains compact numeric receipts and a reproducible figure. Original captures and firmware are not distributed here.

Later Probe 0.1.8 captures establish native IED state and collection responses,
including a tabletop empty optical interval. Their packet formats, state/hint
semantics and input policies are in [IED and diagnostics](ied-diagnostics.md).

## Progress from five services to raw input

The early IDs below identify exact capture hashes in [capture-summary.json](evidence/capture-summary.json); E018/T018 resolve through the [diagnostic capture index](evidence/diagnostics/capture-index.json). They distinguish service discovery, feature-operation success, and actual input delivery.

| Capture | Probe / experiment | Observed result |
|---|---|---|
| **B010** | 0.1.0, D7/WX, delegated gestures | Five services, nine ordinary press/hold events, no ordinary `03`/`04` swipe packets, no raw stem providers or raw stem inputs. |
| **C011** | 0.1.1, control `0x39=0`, then `0x05=1` | Four marked actions establish ordinary event `03=up`, `04=down`, bud `01=left`, `02=right`. The catalog still has five services. |
| **D012** | 0.1.2, reconnect without `0x45` | A logical service-4 disconnect precedes every interaction marker. The stale recording UI was a lifecycle bug; this run cannot establish gesture behavior during a live marker window. |
| **N013** | 0.1.3, matched reconnect without `0x45` | Five services and eighteen classified gestures. No raw request or raw input. |
| **P013** | 0.1.3, one `0x45` request then control-channel reconnect | Twenty services, eighteen classified gestures. No raw-enable command was transmitted, so this is discovery evidence only. |
| **F013** | 0.1.3, prime/reconnect plus relay raw requests | All three relay SET operations succeed, but no raw input arrives during approximately 170.2 seconds after configuration. The separate driver-forwarding feature was neither read nor set. |
| **R014** | 0.1.4, checked relay settings plus driver feature `82` | The driver baseline is read as zero; enabling it is followed by continuous raw input correlated with right-stem interactions. |
| **L015** | 0.1.5, same outbound sequence, left-labelled capture | Raw input correlates with the left stem. Every decoded input dictionary matches its literal report, and all twenty service descriptors remain unchanged. |
| **E018** | 0.1.8, IED interval/state and driver-ring diagnostics | Fourteen passive IED messages, D9 `IN_EAR`, populated analytics report 0x0d, complete GET83. User reports active left in ear/right on table; no markers. The log cap prevents final cleanup observation. |
| **T018** | 0.1.8, tabletop comparison | Passive state 3/group 3 and D9 `TABLETOP` match the user's active-left/both-table setup. Report 0x0d contains untouched optical reset extrema. Normal export preserves five successful-status raw-cleanup replies, without final GET readback. |

The ordinary five-service catalog is `devmotion6`, `activity`, `SPL0`, `HostLibHID`, and `HeartRate`. The expanded catalog additionally exposes `drvcomm`, `ttr`, `analytics`, `actin`, `kadabra`, `mando`, `ied`, `neo`, `neorelay`, `comm`, `accel`, `gyro`, `pdr`, `cma`, and `motion_alarms`. The original five HID descriptors are unchanged. Provider names alone do not establish which controls or measurements a service supports.

In P013, literal TX record 17 contains the minimal `0x45` request. The twenty descriptors arrive at approximately 37.65–37.73 seconds; matching relay discovery is record 180. The capture connection's ordinary setup matches N013 byte-for-byte. This is a useful prime/reconnect association, but reporting-bud and peer-state differences prevent assigning the catalog expansion exclusively to `0x45`. A later F013 run exposes the same expanded catalog with the other reported model. All these successful sessions use the D7 host profile; an Apple-silicon host identity was not required for the observed result.

## Classified forwarding and raw forwarding are separate results

C011's isolated control-`0x05` route delivers the four marked up/down combinations while the raw providers remain absent. The marker-to-packet gaps include the operator's reaction and movement; they are not gesture latency measurements. No readback of controls `0x05` or `0x39` establishes their prior values in that early run.

F013 later discovers the providers and sends full feature reports `d1 01`, `d2 01 00 00 00 00 00 00 00`, and `fa fd`. All three operations return success, yet independently parsed literal WX envelopes contain neither field-3 nor field-7 inputs. The eighteen ordinary classified actions still arrive. This separates successful provider configuration from delivery through the driver forwarding path.

The subsequent firmware trace identifies driver feature `82` as the forwarding gate; see the [raw stem negotiation](stem-input.md) and its pinned RKOF evidence. **F013 did not read this flag, so its live value cannot retrospectively be asserted to have been zero.** R014 and L015 do read a zero baseline, configure and verify the relay settings, enable the driver, and observe actual reports. Their enable-to-first-input receive intervals are approximately **54.395 ms** and **50.533 ms**, respectively. These are host observations around negotiation, not touch-to-event or acoustic latency.

## Raw capture identities

| ID | Exact original ZIP | SHA-256 |
|---|---|---|
| R014 | `AirPodsProbe-20261208-183008-4fcee5ef-596b0af0.zip` | `bcd2c6476dbba3896e1176602e8ffb1c92fbe5b420f81c2f2aa6a0865e399294` |
| L015 | `AirPodsProbe-20261208-190311-36e18445-d70be9f4.zip` | `d9356bbb031ac1b28e257194d80de7071ee1db06a7aca6e6b751e3795b5c5a6b` |

Both report firmware **9B47**. The pinned earbud RTPF image is 238,176 bytes, SHA-256 `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb`. Its decoder offsets are described in [stem-input.md](stem-input.md). The companion RKOF hash and earlier capture identities are retained in the machine-readable summary.

| Observation | R014 | L015 |
|---|---|---|
| Probe version / code | 0.1.4 / 5 | 0.1.5 / 6 |
| Reported model | A3063 | A3064 |
| Reported `LocationID`, services 1–17 and 20 | 1 | 2 |
| `LocationID`, services 18/19 | Omitted | Omitted |
| Raw response inferred from marked actions | Right stem | Left stem |
| Session duration | 447.828 s | 285.787 s |
| Contiguous log records | 213,675 | 126,111 |
| Continuous raw-stream span | Approximately 397.1 s | Approximately 233.7 s |

All twenty service IDs, names, vendor IDs, HID descriptor lengths, and HID descriptor hashes agree between these two captures. Their **entire ordered sequence of 28 outbound packets is byte-for-byte identical**, including connection grouping. The different model/location observations accompany the physical-side correlation; they do not establish a universal model or `LocationID`-to-side rule.

## Counts, duplicate routes, and Stop boundaries

The table below counts **literal RX reports on canonical relay service 9**. It includes packets in the closing tail after the app stops generating decoded records.

| Report family | Full report bytes | R014 | L015 |
|---|---:|---:|---:|
| Mando `02` | 17 | 22,562 | 11,398 |
| Mando `07` | 27 | 1,266 | 2,624 |
| Force `D2` | 28 | 23,828 | 14,022 |
| Touch `D4` | 94 | 882 | 2,412 |
| Touch `D5` | 35 | 22,562 | 11,398 |
| Touch `D6` | 70 | 384 | 212 |
| Edge/classifier `D1` | 20 | 18 | 45 |
| **All canonical relay records** | | **71,502** | **42,111** |
| **App-decoded canonical relay records** | | **71,494** | **42,096** |

Native Neo service 8 also delivers force, touch, and D1 content. Every relay copy matches a native copy after the report-ID byte. R014 has **47,674 duplicate route pairs** and two final native-only reports, one force and one compact-touch. L015 has **28,089 pairs**, with every native and relay copy paired. Six L015 force pairs arrive in different RX envelopes. Counting both paths as two physical stems would double the same telemetry.

The marker plots use the app-decoded canonical route: R014 has 23,826 Mando, 23,825 force, and 23,825 combined touch records; L015 has 14,017 of each. The remaining eight and fifteen relay records are accounted for in their shutdown tails. Across all providers, L015 contains **70,229 literal inputs** and **70,204 decoded input records**. All 25 unmatched literal reports are logged after Stop; one was received just before Stop but processed afterward. There is no unexplained interior decoder gap.

WX sequence numbers are continuous modulo 16,384, and the audited Neo/relay report counters are continuous modulo 256. The continuous categories run at approximately 60 Hz. Host receives are batched and irregular, so the receive-time median or maximum gap is not a sensor sample-period or radio-retry measurement.

Both captures receive successful responses to all five cleanup SETs. Neither performs a final GET proving restored state. The final raw report arrives approximately 53.065 ms after driver-off TX in R014 and 50.645 ms after it in L015. The bounded tail is followed by a quiet closing interval. Successful cleanup replies should be described as accepted operations, not readback-confirmed restoration.

## Signed decoding and physical-side evidence

The firmware-backed [D2 force layout](stem-input.md#force-neo-02--relay-d2) corrects the processed-force and baseline words to signed 16-bit. For example, wire words displayed by 0.1.4 as `65533` and `62378` represent **−3** and **−3158**. Those unsigned displays are not large physical force spikes. The signed loads at RTPF `0x284b0`/`0x285c8` and the builder/serializer path at `0x29b48`/`0x26d4a` anchor the interpretation.

The [D5 compact-touch layout](stem-input.md#compact-touch-neo-05--relay-d5) starts its raw scalar at offset **26**, and [D4](stem-input.md#trajectory-and-vector-touch-neo-04--relay-d4) has a distinct vector/trajectory layout. RTPF's builder at `0x29d02`, conversion helper at `0x2ec9e`, and `100.0f` constant at `0x2a09c` establish the signed x100 encoding of D4 offset 51. Physical distance and force units remain uncalibrated. [D6](stem-input.md#mixed-touch-neo-06--relay-d6) remains opaque in the probe even though the offline firmware work checks some of its arithmetic.

L015's full audit compares every one of **70,204 decoded input dictionaries** with its literal source, including field presence, value types, numeric fields, source information, preserved hex, and display text. **1,078,859 expected field values** are checked with **zero mismatched records**. This verifies the live decoder against this recording; it does not establish physical calibration or every unobserved hardware behavior.

R014 contains twelve ordinary left gestures while the raw stream remains close to background. Its strong force/touch responses, all 882 D4 reports, and all eighteen D1 records occur in the right-labelled phase. In L015, six left light touches produce D4 response without press classifications, and left holds produce force plateaus plus down/up events. The final approximately 24.4-second no-touch phase returns to processed-force median zero with no D4 or D1 records. Force amplitudes across these attempts or between sides do not establish a universal pressure threshold.

## Swipe trajectories and marker ambiguities

![All classified swipe traces from separate left and right captures](evidence/swipe-trajectories.svg)

The [CSV](evidence/swipe-traces.csv) contains **383 derived samples in 27 traces**, with source capture IDs and app-log sequence references. It preserves all samples in the selected active trajectories; terminal zero tails are omitted. The [plot script](evidence/plot-swipe-trajectories.py) renders the figure without access to the private captures.

- All **eleven left upward** and **three right upward** traces move negative → positive.
- All **ten left downward** and **three right downward** traces move positive → negative.
- Left trajectories are split by raw-field resets and matched to distinct D1/ordinary classifications. Ten up markers contain eleven swipes, and nine down markers contain ten; the extra actions have separate trajectories.
- A positive-only left touch run at approximately 190.142–190.307 seconds has no nearby swipe classification. It is not included among the 21 classified left swipe traces.

The following annotation limits remain relevant when interpreting event tables:

| Capture / observation | Interpretation retained |
|---|---|
| R014: a right light-touch marker is followed by “previous one was too hard” | The preceding touch has down/up plus a single-press classification. The correction explains an accidental press. |
| R014: an extra left-up marker is followed much later by a left-down event | The approximately 14.1-second delay and next marker placement prevent a confident misclassification claim. |
| L015: “double pressed last time.” | The preceding records show a hold followed by a separate short single press. No internal double-press code appears. |
| L015: “single.pressed.last time” | The preceding attempt is classified as a single press; the next attempt produces a hold. |
| D012: a reported mislabeled single-press marker | All markers occur after logical service closure; no gesture packet identifies the mislabeled action. |

R014's eighteen D1 reports are **four down, four up, and ten classifier records**. L015's forty-five are **eight down, eight up, and twenty-nine classifier records**. The observed classifier codes are `1` for single, `3` for hold, `5` for up, and `6` for down. **Codes 2 and 4 are absent; no meaning for them is inferred.** See the [D1 schema](stem-input.md#classified-and-physical-stem-events-neo-01--relay-d1) for the distinction between physical edges and classifications.

## Analytics provides event-associated diagnostics

Service 3 supplies ten analytics reports in R014 and twenty-nine in L015. All are HID report **2**, **163 bytes**. Neither of these two early raw captures contains report 13. The later E018/T018 diagnostic captures each receive an 85-byte report **0x0d** after an IED collection; see its [separate schema](ied-diagnostics.md#native-summary-layout).

The [analytics correlation receipt](evidence/analytics-correlations.json) retains all 39 ordered associations, capture hashes, individual payload hashes, log references, and receive-time differences. Every report corresponds to the active raw provider's D1 classification and the matching ordinary gesture. R014's other twelve ordinary left events have no local D1/analytics counterpart.

| Full-report offset | Observation in all 39 reports |
|---|---|
| 0 | Report ID `2` |
| 1–2 | Little-endian `160`, equal to the remaining payload length |
| 3–18 | Sixteen zero bytes |
| 19–20 | Little-endian `8` for single/hold; `13` for up/down |
| 21–22 | Little-endian value equal to the associated D1 classifier: `1`, `3`, `5`, or `6` |

These 39 records establish the original **observed correlations**. Subsequent bounded producer analysis independently supports the family/classifier offsets and additional layouts in the [firmware-derived analytics schema](evidence/diagnostics/firmware/analytics-layout/diagnostic-schemas.json). Word 19's value `13` is an internal payload value, not HID report ID 13. The ordinary event correspondences are D1 `1→05`, `3→08`, `5→03`, and `6→04`.

All **nine hold-associated analytics reports share the exact RX envelope with the physical release/up record**, after the earlier hold classifier. All three single-press analytics reports share their classification envelope. Swipe analytics follows classification by approximately 3.771–58.752 ms across these captures. Matching analytics blindly to the nearest classification in time would misassociate a hold diagnostic with a later single press in L015. Analytics arrival must not be counted as another independent user gesture. This correlation receipt alone assigns no time, duration, calibration, or force meaning to the remaining variable bytes; later static field evidence is recorded separately in the schema above.

## Remaining boundaries

The evidence supports raw input on both physical sides across separate sessions, not simultaneous two-bud streaming or a universal role-selection API. Provider IDs and locations remain discovery-scoped. The broader catalog does not prove that every advertised service is usable. Live continuity here does not guarantee indefinite operation, zero Bluetooth retries, or behavior on other models/firmware. D4 coordinate semantics, physical calibration, unknown classifier codes, and unmapped analytics fields remain open.

This documentation records protocol results and their evidence; it does not change application behavior or introduce a new APK build.
