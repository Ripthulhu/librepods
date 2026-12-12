# Public evidence receipts

This directory contains a compact, redacted reference for the [capture findings](../capture-findings.md) and related 9B47 protocol documentation. Original capture ZIPs, complete packet logs, full firmware, personal device identifiers, credentials, signing material, test-app sources, and APKs are not included.

| File | Purpose |
|---|---|
| [12 December UTP carrier, local completion and pmgr stage](audio-utp-carrier-completion-20261212/README.md) | Ten fixtures: three normal drain controls, two type4/service16 carrier controls, two local completion events and three pmgr/graph controls. Peer/session selection and the next LRS configuration-removal boundary remain open. |
| [12 December channel6, completion credit and PLL disable](audio-channel-credit-disable-20261212/README.md) | Ten fixtures: three installed service/channel controls, three original registration/completion-credit controls and four actual PLL-disable/graph controls. Final carrier destination, delivery and the next `pmgr` transition remain explicit boundaries. |
| [12 December LRS reset, PLL preparation and notification queue](audio-reset-pll-notifications-20261212/README.md) | Twenty-two fixtures: twelve reset/continuation controls, five actual PLL-preparation controls and five copied-notification/credit controls; source-bound audio-port and outgoing transport limits remain explicit. |
| [12 December LRS service, periodic update and Android contract](audio-service-periodic-20261212/README.md) | Fifteen firmware fixtures: six lower-service disable controls and nine ordinary PI/history/notification/step controls; separate pinned source audit of current logical closure and MTIC retention/interpretation. |
| [12 December audio teardown and completion ordering](audio-teardown-ordering-20261212/README.md) | Nineteen fixtures: seven retained-completion/new-update ordering cases, eight ST5 context/notification cases, and four last-LP graph/vote cases. Separately ordered local behavior, actual scanner order, undelivered policy and exclusive lower-service limits are distinguished. |
| [12 December audio targets and restart](audio-start-targets-20261212/README.md) | ReceiveBuffer active-target propagation and branch-specific range checks, installed START policy/create paths, local restart with retained events, and further Bluetooth-clock completion gates; bounded source and controlled instruction replays. |
| [12 December audio ingress and recovery](audio-ingress-20261212/README.md) | Actual AVDTP receive callbacks, real workloop pending/enable semantics, selected clock-completion subscribers, and ReceiveBuffer's RKOF-to-ACIB gap-monitor branch; bounded source and controlled original-instruction replay. |
| [12 December audio recovery](audio-recovery-20261212/README.md) | Installed diagnostic and disable-completion callbacks, delayed-workloop state guards, controlled failure continuation and target-update routing; pinned source and bounded execution. |
| [11 December audio lifecycle](audio-lifecycle-20261211/README.md) | Installed stream/clock callers, ten-state tracker table, retained PI state, ordinary baseline versus local reset, scheduler and cancellation failures, DSP client aggregation and graph reset boundaries; bounded source and controlled instruction replays. |
| [11 December protocol audit](protocol-audit-20261211/README.md) | Receiver width/range and canonical ingress, local control-dispatch coverage, mode-dependent MTIC counter meaning, named Neo double/triple classifiers and input-frame words; bounded proofs and controlled replay. |
| [11 December clock and sensor follow-up](protocol-followup-20261211/README.md) | Installed tracker limits and PLL/ASRC selection, PLL baseline/encoding/reset errors, ULLA mode bindings, SCM source metadata and adjustable header clock; pinned source checks and original-instruction replays. |
| [capture-summary.json](capture-summary.json) | Eight capture identities and their evidence boundaries; firmware hashes; the twenty-service catalog; separate app-decoded/literal counts; duplicate-route pairs; trace provenance. |
| [analytics-correlations.json](analytics-correlations.json) | All 39 ordered analytics/D1/ordinary-event associations across R014 and L015, with payload hashes, log references, observed words, and hold-release correspondence. |
| [host-source-summary.json](host-source-summary.json) | Allowlisted host/firmware image hashes, bounded offsets, claim levels, and limits supporting [host-features.md](../host-features.md). |
| [swipe-traces.csv](swipe-traces.csv) | 383 derived samples across all 27 selected classified swipe trajectories: 21 left, six right. |
| [swipe-trajectories.svg](swipe-trajectories.svg) | Text/vector figure comparing the two separately captured sides. |
| [plot-swipe-trajectories.py](plot-swipe-trajectories.py) | Portable figure reproducer using only the CSV and Matplotlib. |
| [Diagnostic evidence](diagnostics/README.md) | E018/T018 native IED state/interval and ring fixtures; bounded state-hint, input-policy and segment-mapping proofs; offline verification. |
| [Off-ear evidence](off-ear/README.md) | T018 continuing low-rate telemetry, IED D9 injection, Neo C0/DE recognition and restoration limits, and independent motion demand/output gates; offline verifiers and bounded replays, no validated device override. |
| [Audio runtime evidence](audio/) | Bounded source-clock PI/reset, decoder lifecycle/histogram, AMP microphone batching and ACIB controller-statistics proofs; pinned firmware identities and offline verifiers. |
| [Audio transport evidence](audio-transport/README.md) | Installed MTIC producer/layout, iOS AACP/UARP/XPC bridge, eighteen reconstructed Mac telemetry transfers, provider peer gate, legacy logging controls and gated controller tunnel. |
| [Audio enablement evidence](audio-enablement/README.md) | Remote SDP source/vendor chain, stream-teardown quality snapshot, logger initialization/queue state, MTIC solicitation and capture ordering, and existing app retention boundaries. |
| [Implementation-opportunity evidence](implementation-opportunities/README.md) | Gesture mask/ownership and native-dispatch bypass, camera raw-event/XPC boundary, battery charging reasons and temporary DEOC window, plus the historical logical-close receive gap at its pinned app revision. |
| [Temporary charging evidence](charging-override/README.md) | Apple inner writer and Unix clock, 9B47 DEOC/OBC handlers, actual policy replay retaining the enabled preference, expiry and constructed per-key cancellation; physical charging still untested. |

The latest [UTP carrier and local-completion reference](../audio-utp-carrier-and-completion.md)
adds **10 fixtures** with **463 declared regions / 11,874 selected bytes** across
four packages. It builds the normal channel6 frame, serializes the type4/service16
lower input, traces local capacity/error events through credit rearm and commits
the component's `pwrd` stage before LRS configuration removal. The aggregate
verifier checks separate fixtures' interface agreement without claiming a
continuous transmission. Peer identity, host receipt and LP closure remain open.

The preceding [channel, credit and PLL-disable reference](../audio-channel-credit-and-pll-disable.md)
adds **10 fixtures** with **260 declared regions / 5,322 selected bytes** across
three packages. It executes the installed adapter into the channel6 queue,
traces lower completion to status-independent boolean credit rearm, and binds
`audp` to the actual PLL before the next `pmgr` transition. Restored credit does
not prove delivery, and ordinary PLL disable does not restore its saved
correction state. Final transport and complete resource shutdown remain open.

The preceding [LRS reset, PLL preparation and notification reference](../audio-reset-pll-notifications.md)
adds **22 fixtures** with **445 declared regions / 15,330 selected bytes** across
three packages. It advances the reset to the next `audp` disable, replaces the
opaque periodic PLL-preparation reply with actual encoding, and follows a copied
correction notification through flag/credit gates to outgoing entry `0xddb18`.
The region/byte sums can overlap across packages. Physical programming, complete
resource teardown and final notification transport remain separate boundaries.

The preceding [LRS service and periodic-update reference](../audio-service-and-periodic-update.md)
adds six controls through actual shared-LRS disable, stopping the connected
last-LP cases before generic reset, and nine controls through the ordinary PI
calculator and submission path. A separate 20-file Android source audit updates
current closure and optional MTIC-capture status while identifying the existing
decoder's missing producer-provenance qualification. These are separate evidence
types; the source audit adds no firmware fixture or app runtime test.

The preceding [audio teardown and completion-ordering reference](../audio-teardown-and-ordering.md)
draws on **19 new fixtures**, with **1,026 bounded regions / 28,524 selected
bytes**, without rerunning the inherited suites as new results. Its
[seven ordering cases](audio-teardown-ordering-20261212/restart-ordering/FINDINGS.md)
separately arrange a new update before an old completion, while the actual
scanner control with both sources pending visits completion first; production
reachability remains open. The
[eight ST5 cases](audio-teardown-ordering-20261212/st5-stream-effects/FINDINGS.md)
execute matching/readiness-gated context retirement and preserve the original
stream ID in queued policy `0x10c`; policy delivery and the actual analytics
interface remain open. The
[four last-LP cases](audio-teardown-ordering-20261212/lp-idle-effects/FINDINGS.md)
execute generic component state and resource-vote handling. Exclusive votes stop
before lower `0x1670ac` through `lrs0+0x28`; two controls obtain original graph
success and LP completion while leaving BT `0x109` pending. These findings do
not close successful START arbitration or establish hardware effects.

The [audio runtime reference](../audio-runtime.md) extends the earlier static
findings with four separate proof bundles: [receiver](audio/receiver/FINDINGS.md),
[decoder diagnostics](audio/diagnostics/FINDINGS.md),
[microphone](audio/microphone/FINDINGS.md), and
[controller](audio/controller/FINDINGS.md). Their arithmetic examples are
source-derived models, not new hardware captures or whole-firmware execution.
The [transport follow-up](../audio-transport.md), qualified by the
[collector-mode correction](protocol-audit-20261211/mtic/FINDINGS.md), establishes
the installed DSP histogram exporter and Apple host transport; the particular audio-quality row
remains absent from the capture. The separate controller tunnel is compiled
but is not a demonstrated retail-phone API.
The [enablement follow-up](../audio-enablement.md) narrows the provider and
report-trigger questions, while preserving the missing Android audio record as
an open result. Its capture receipt contains structural metadata and hashes,
not reconstructed HSML/VERS assets or complete telemetry payloads.

## Capture IDs and source boundaries

`B010`, `C011`, `D012`, `N013`, `P013`, and `F013` identify the earlier baseline, forwarding, reconnect, service-discovery, and no-raw-input experiments. Their exact source ZIP hashes are in the summary; B010's original filename is not asserted because its retained redacted report records only the hash. Early-stage facts are transcribed from the retained analysis reports, with a direct sanitized metadata recheck for N013/P013/F013.

`R014` identifies the 18:30:08 Probe 0.1.4 capture, whose raw stream correlates with the right stem. `L015` identifies the 19:03:11 Probe 0.1.5 capture, whose raw stream correlates with the left stem. Times in those labels are capture-filename identifiers. The original inputs are not publicly linked by this directory; hashes identify the exact source material for holders of those files.

The two later captures have independent literal-wire, marker, and decoder audits. The summary retains SHA-256 receipts for their source analysis outputs. It provides reviewable numeric claims and sample provenance, not a replacement for the complete original recording or a promise that private inputs can be downloaded.

The host-source receipt separately identifies static host/firmware evidence and its address spaces. Supplied build labels are retained, but original extraction/signature provenance is incomplete; hash consistency is not independent Apple signature verification. Static host support is not presented as live AirPods negotiation.

Only canonical relay service 9 is used for the swipe data. Native Neo duplicates are excluded. Physical side comes from action labels and correlated ordinary gesture notifications, not a universal interpretation of a service ID, model number, or `LocationID`.

## CSV fields and selection

| Column | Meaning |
|---|---|
| `trace_id` | Capture, direction, and ordinal identifying one plotted trajectory. |
| `capture` | `R014` or `L015`; resolves to an exact ZIP hash in the summary. |
| `side` | Physical side inferred from the marked experiment. |
| `direction` | Observed marked/classified swipe direction. |
| `sample_index` | Zero-based sample ordinal within the selected trace. |
| `receive_offset_s` | Phone receive/app-event time relative to that trace's first retained sample. |
| `session_time_s` | The same event's time relative to `session.json.started_elapsed_ns`. |
| `trajectory_x100_s16` | Literal D4 bytes 51–52 interpreted as signed little-endian 16-bit. |
| `app_log_seq` | Source app-decoded touch-event sequence; this is not the enclosing raw packet sequence. |

L015 trajectories are segmented at raw-field resets/report gaps and each has a unique D1/ordinary classifier match. R014's six isolated marked swipes are retained through their final nonzero value. Terminal zero tails are omitted; interior points are retained. The trace index in `capture-summary.json` gives sample counts, marker indices, endpoint values, and source log ranges. One additional unclassified positive-only L015 run is described in the findings and is not included among successful classified swipes.

The signed encoding and internal scale ×100 have firmware support in [stem-input.md](../stem-input.md#trajectory-and-vector-touch-neo-04--relay-d4). The CSV supplies no calibrated physical distance unit, universal coordinate origin, simultaneous two-bud trace, or end-to-end latency measurement.

## Regenerate the figure

From this directory, with Matplotlib installed:

```bash
python3 plot-swipe-trajectories.py swipe-traces.csv --output swipe-trajectories.svg
```

Matplotlib 3.10.8 produced the committed SVG. The script uses a fixed SVG ID salt, omits the generated date, preserves text as text, and checks the expected 11/10 left and 3/3 right trace counts and directions. An optional `--png PATH` writes a raster preview. The CSV and figure can be used without the original captures or firmware. Other library/font versions may change rendering while preserving the numeric data.

## Analytics field provenance

The analytics correlation receipt uses full-report offsets including the report-ID byte. Its word-19 family and word-21 classifier interpretations are measured across the 39 ordered associations. Subsequent bounded firmware producer analysis supports these offsets and additional field layouts in the [diagnostic schema](diagnostics/firmware/analytics-layout/diagnostic-schemas.json). The original correlation receipt remains unchanged. Individual payload hashes and source log references permit correlation without publishing the 163-byte payloads.

Hold-associated analytics shares the physical release envelope and may arrive well after its hold classifier. These records should not be treated as independent user gestures or matched blindly to the nearest gesture in time. The correlation receipt leaves the remaining variable fields uninterpreted; later field meanings require the separate diagnostic firmware evidence.
