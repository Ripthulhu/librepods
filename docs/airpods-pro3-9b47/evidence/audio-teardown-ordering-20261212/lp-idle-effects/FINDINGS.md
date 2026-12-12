# Last-LP idle request: component state ladder and resource votes

## Result

The last-LP request now executes beyond the previous graph lookup boundary: original `lrsM` property dispatch `0x12c200` calls generic dispatch `0x15a9cc`, which reaches state handling `0x15ae0c`. The request uses property `0xca`, length 40, and target `idle` at byte offset `0x14`.

With explicitly seeded `lrsM` state `runn` and no other running resource clients, the first requested step is `pwrd`. Original code validates all three resource dependencies, stores `lrsM` property `0xc9 = pwrd`, changes the `lrs0` resource's `lrsM` vote and aggregate target to `pwrd`, and enters the installed `lrs0` operation `0x128b84` with operation `0x6a`. That operation calls `0x1d1346`, which sets argument 1 to zero and branches to `0x1670ac`.

**The exclusive-resource fixture stops before the first instruction of `0x1670ac`.** No return is supplied. `lrsM` current state `0xc8` is still `runn`, the `lrs0` current state is still `runn`, LP remains state 5, and BT remains state 16. The generic request has not completed and LP message `0x105` has not been queued.

Two controls also obtain actual success from original generic code. An already-idle component needs no child transition. A component whose other resource clients hold `runn` walks all four descending steps while changing only its own resource votes. Both controls record return zero at the original state-helper return (`0x15aae6`) and the generic-dispatch return (`0x12c268`), then reach original LP completion without executing a lower resource operation. They preserve the failed-cancellation tracker's `updt` state and its PI values. Consequently, successful component-idle handling and LP completion alone do not establish tracker reset or physical resource shutdown in these finite configurations.

Evidence is in [bounded-proof.txt](bounded-proof.txt), [verification.json](verification.json), and [replay-results.json](replay-results.json). The replay and static verifier are separate programs. All code/data addresses below are private-image file offsets unless explicitly labeled RAM.

## Source identity and inherited work

| Item | Value |
| --- | --- |
| Image | `rkof.bin` |
| Image bytes | 2,546,848 |
| SHA-256 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| Prior published baseline | `687dc1d80511b08b9d9ca525e9a44166d76a7740` |
| New replay cases | 4 |
| Bounded source regions | 346 |
| Bounded source bytes | 8,232 |
| Literal/table words checked | 148 |
| Instruction anchors / direct branches checked | 32 / 18 |
| Pinned baseline files | 7 |

The pinned [BT completion package](../../audio-start-targets-20261212/bt-completion/FINDINGS.md) supplies the lower-disable call, original broker/state-engine delivery, radio callback input, and last-LP sequence request. The [clock subscriber package](../../audio-ingress-20261212/clock-subscribers/FINDINGS.md) and [tracker lifecycle package](../../audio-lifecycle-20261211/tracker/FINDINGS.md) supply their existing object fixtures and explicit environmental boundaries.

`proof-spec.json` pins the exact four inherited replay scripts and three inherited source manifests. The AST loader imports only their imports, uppercase constants, and designated replay classes; it does not execute their command-line suites. Those dependencies are referenced by relative evidence paths. No private source path or complete firmware image is included.

Across setup and the four cases, 3,587 distinct source instruction-hook addresses are covered: 2,235 by this package's code regions and 1,352 by the pinned baseline regions, with zero uncovered addresses. This is hook coverage, including intercepted source entries and constructors. It is not a count of retired original instructions and does not imply execution of a substituted service body.

## 1. The source-installed graph contains three resources

The `lrsM` bootstrap at `0x1d7578` copies the 32-byte table at `0x23c9e0`. It initializes the generic component members, fixed property pool, dependency container, and two ordering containers before calling `0x15b30c` with the `lrsM` identifier.

The main component is RAM `0x20081e50`, with installed vtable `0x23e1fc`. Its generic members are:

| Member | Source-backed placement | Meaning in this replay |
| --- | --- | --- |
| `+0x0c` | property map at object `+0x274` | Original property lookup and writes |
| `+0x20` | dependency container at object `+0x5bc` | Three child component names |
| `+0x50` | order map at object `+0x628` | Two transition order lists |
| first order list | object `+0x5e0`, key 6 | `pmgr`, `lrs0`, `audp` |
| second order list | object `+0x604`, key 110 | `lrs0`, `audp`, `pmgr` |

The dependency container constructed by `0x124100` is sorted. Prechecks therefore visit **`audp`, `lrs0`, `pmgr`**. The order-list constructor `0x124228` preserves the table's insertion order. Downward resource state calls visit **`lrs0`, `audp`, `pmgr`**. Those two orders are asserted separately in the replay; they must not be conflated.

The concrete resource objects and methods come from the bootstrap literals and installed vtables:

| Resource | Object RAM | Vtable | Precheck, slot `+0x74` | Vote handler, slot `+0x7c` | Native operation, slot `+0x88` |
| --- | --- | --- | --- | --- | --- |
| `pmgr` | `0x2007e5a4` | `0x23daac` | `0x15ba8c` | `0x15bcb8` | `0x12d304` |
| `lrs0` | `0x2007e870` | `0x23db64` | `0x15ba8c` | `0x15bcb8` | `0x128b84` |
| `audp` | `0x2007ec10` | `0x23dc14` | `0x15ba8c` | `0x15bcb8` | `0x138800` |

The replay runs original constructors for these objects' property maps and client maps. It retains all 15 `pmgr` client names and all seven `lrs0`/`audp` client names from tables `0x23c6c4` and `0x23c700`. A finite three-entry component registry is constructed and searched by original sorted-map methods. The registry's placement and completeness are fixture assumptions; it is not a dump of a live firmware registry.

## 2. Property `0xca` performs a state ladder

The source request is forwarded into original `0x12c200`; its generic fallback calls `0x15a9cc`. The 40-byte path clears the request word at `+0x20`, then invokes `0x15ae0c`. The request passed in this replay already has zero there. Its bytes are recorded before dispatch and after storage in the component's property `0xca` buffer.

Original state handling reads current property `0xc8`, reads intermediate/requested property `0xc9`, and checks their normalized state ranks. In all four replay cases these start equal. It then stores the request and determines direction and intermediate steps with `0x15b064`.

The source rank table at `0x241254` is:

| Rank | Four-character state |
| --- | --- |
| 0 | `undf` |
| 1 | `err ` |
| 2 | `idle` |
| 3 | `pw0 ` |
| 4 | `pw1 ` |
| 5 | `pwrd` |
| 6 | `prme` |
| 7 | `runn` |

For downward motion from `runn`, the next-step implementation explicitly skips `prme`. The fully executed held-resource control follows:

`runn` → `pwrd` → `pw1 ` → `pw0 ` → `idle`.

Each step calls `0x15b0c4`. It first invokes each child's original precheck `0x15ba8c` using requester `lrsM` and the proposed step. Once those checks return zero, it writes the step to `lrsM` property `0xc9` and invokes the component's original network method `0x15c1f0`.

For the first downward step, the operation selector is `0x6a`. The order map has no specific `0x6a` entry, so the original network implementation uses the source default downward key 110. It calls each resource through `0x15c0a4` and installed slot `+0x7c`. The component's current `0xc8` is updated only after the required child calls have returned without a deferred-state indication in these cases.

This package does not claim coverage of mismatched initial `0xc8`/`0xc9`, rollback after a lower-operation error, deferred asynchronous child transitions, upward transitions, or all invalid-state paths. Their presence in a bounded source excerpt does not mean they were replayed.

## 3. Resource votes mediate the concrete native operation

The original resource handler `0x15bcb8` first writes the requesting client's state through `0x15b670`. It then scans the source-installed client-state map and selects the highest-ranked participating vote. The resource uses property `0x65` for the aggregate target and property `0x64` for its current state; property `0x64` is a pointer-backed view of resource member `+0x24`.

If the aggregate target differs from the current state and the transition checks pass, the resource stores the aggregate target, derives the operation number, and calls its installed slot `+0x88`. If another vote keeps the aggregate at the current state, the original handler returns success without calling that native operation.

### Exclusive `lrsM` resource votes

Initial state is an explicit compatible fixture: `lrsM` `0xc8 = 0xc9 = runn`; all three resources have current `0x64 = runn`, aggregate `0x65 = runn`, and `lrsM` vote `runn`; all their other listed client votes are `idle`.

At the stop boundary, original instructions have produced:

| Field | Before request | At `0x1670ac` entry |
| --- | --- | --- |
| `lrsM` current `0xc8` | `runn` | `runn` |
| `lrsM` intermediate `0xc9` | `runn` | `pwrd` |
| `lrsM` stored request target | zero-filled initial request buffer | `idle` |
| `lrs0` vote for `lrsM` | `runn` | `pwrd` |
| `lrs0` aggregate target `0x65` | `runn` | `pwrd` |
| `lrs0` current state `0x64` | `runn` | `runn` |
| `audp` and `pmgr` votes for `lrsM` | `runn` | `runn` |
| LP state | 5 at graph dispatch | 5 |
| BT state | 16 at graph dispatch | 16 |
| LP selected handle / pending flag | `0x22` / 1 | `0x22` / 1 |
| LP message `0x105` | absent | absent |

The installed `lrs0` method receives `(lrs0, lrsM, 0x6a, flag_pointer)`. Original `0x128b84` maps this operation between `runn` and `pwrd`, checks property `0x1f4 = 0`, and takes the call at `0x128cac`. The wrapper `0x1d1346` sets `r1 = 0` and branches to `0x1670ac` with the resource's lower-service pointer in `r0`.

That pointer is an explicitly opaque fixture handle, RAM `0x20187000`. Its service object, internal state, and hardware behavior are not modeled. Execution stops at the callee entry, before executing the callee's first instruction. The public receipt records `body_executed: false` and `return_supplied: false`.

The case is run twice, once after controlled scheduler cancellation failure and once after cancellation success. Both produce the same component/resource boundary. The tracker remains exactly at its post-lower-disable snapshot: respectively `updt` or `idle`. The graph work has not supplied another tracker cancellation or performed a PI initialization.

### Other clients hold the resources running

This control keeps one additional source-listed client at `runn` in each resource: `pmgr.anc0`, `lrs0.dl0l`, and `audp.dl0l`. Every other listed vote is `idle`, except the initial `lrsM` votes, which begin at `runn`.

Original code executes all four descending component steps. At each step it validates children in sorted dependency order and updates their `lrsM` votes in the source downward order. All three aggregate targets remain `runn`, matching their current states. No installed native resource operation is called. At the end:

- `lrsM` current `0xc8` and intermediate `0xc9` are both `idle`.
- Each resource's `lrsM` vote is `idle`.
- Each resource's aggregate target `0x65` and current `0x64` remain `runn`.
- The original graph request returns zero and the original LP callback queues `0x105`.

These retained resource clients are separate fixture inputs from the LP provider's client list. The scenario demonstrates the actual aggregation rule; it does not establish that this configuration occurs on hardware during every last-LP release.

### Already-idle control

With `lrsM` current/intermediate state and all resource states/votes initialized to `idle`, the original request is stored and returns zero without an intermediate step, child precheck, child state call, or native resource operation. This is a no-change control for the same 40-byte request and original dispatch chain.

## 4. LP completion remains separate from tracker state

For both native-success controls, the replay explicitly delivers the original queued LP message `0x105`. The source LP engine transitions 5 → 0, clears the selected client record, and publishes namespace `0x4c50`, code 0, handle `0x22`. The installed BT listener queues BT message `0x109`.

That BT message is left pending. BT therefore remains state 16, and the selected ST5 consumers and app receiver have not executed. This stop point keeps the result focused on the newly executed generic graph and LP boundary.

In both controls, the prior scheduler cancellation result is failure `0xe00002bc`. The tracker's snapshot remains identical to the post-disable snapshot, including:

| Tracker field | Preserved value |
| --- | --- |
| state | `updt` |
| PI integral | 125.25 |
| counter | 19 |
| history index | 5 |
| preserved fields `+0x128`, `+0x12c` | `0x12345678`, `0x11223344` |
| scaled residual | -17.5 |
| pending update words | four zero words, as already produced by the lower cancellation attempt |

These results are bounded to the selected initialized objects and delivery order. They do not model an independently retained tracker-completion callback arriving later or a new update racing with it; the separate completion-ordering work owns those questions.

## Replay matrix

| Case | Graph execution | LP result | Tracker result |
| --- | --- | --- | --- |
| Exclusive resource votes; cancellation fails | First `pwrd` step reaches lower `0x1670ac`; stopped without return | State 5; no `0x105` | Preserves post-disable `updt` |
| Exclusive resource votes; cancellation succeeds | Same precise lower-service boundary | State 5; no `0x105` | Preserves post-disable `idle` |
| Already `idle`; cancellation fails | Original no-change success | Delivering original `0x105` reaches state 0; BT `0x109` pending | Preserves post-disable `updt` |
| Other resource votes hold `runn`; cancellation fails | Four original descending steps; original aggregate-vote success | Delivering original `0x105` reaches state 0; BT `0x109` pending | Preserves post-disable `updt` |

## Assumptions and service boundaries

The inherited queue, radio, reader, PLL, scheduler-cancellation, timestamp, lock-token, and diagnostic boundaries remain exactly those of the pinned baseline. The radio command sink records its request; backend completion status zero is supplied as explicit input. No radio firmware is run.

The generic component graph uses source constructors, member offsets, fixed pools, vtables, client-name tables, and order tables. Current states, resource votes, registration into a finite three-entry component registry, and lower-service handles are explicit fixture inputs. The full boot sequence and a live registry are not emulated. Only generic base properties and the selected eligibility field needed by the covered paths are initialized; unrelated vendor-specific properties are not reconstructed. Property observers are absent. Resource property `0x1f4` is zero, property 4 is the constructor value `undf`, and component recovery/logging flags are zero. The `lrs0` thresholds `pwrd`/`runn`, frequency 12,288,000, and adjacent value 1 follow bootstrap; the source service object behind member `+0x28` remains unresolved here.

No new child precheck, vote handler, native resource method, or graph-result stub supplies success. The only new resolution substitution is forwarding the known `lrsM` graph name to its installed object; its entire selected property-dispatch chain then runs. The exclusive case stops at a newly identified lower-service entry. The success controls obtain their result from original code under their stated states and votes.

Execution is single-threaded. This does not establish complete graph teardown, service cancellation semantics, hardware power transitions, playback recovery, stream startup, MTIC framing, or concurrency/lifetime safety. The most direct next boundary is to resolve and initialize `lrs0+0x28` from bootstrap, then execute `0x1670ac(..., 0)` with its real lower-service layout and stop at any unmodeled external operation.

## Reproduction

Use Python 3 with Capstone and Unicorn installed. Supply the private image locally; do not copy it into the publication directory. From this package's intended directory, the default evidence root locates the pinned sibling packages:

```bash
python verify_source.py --rkof /path/to/private/rkof.bin \
  --out verification.json --proof bounded-proof.txt
python replay_lp_idle.py --rkof /path/to/private/rkof.bin \
  --out replay-results.json
```

When running from a separate staging directory, add `--evidence-root /path/to/repository/docs/airpods-pro3-9b47/evidence` to both commands. Run without Python `-O` or `-OO`; replay assertions are required.

The verifier checks image identity, bounded region hashes, instruction boundaries, literal words, direct branches, source order/client tables, and installed object/vtable relationships. The replay verifies dependency identity before loading, executes the four cases, asserts states and event ordering, and requires complete source-hook coverage against this package or the pinned baseline manifests.

## Publication allowlist

Only these seven files belong to this evidence package:

- `FINDINGS.md`
- `proof-spec.json`
- `bounded-proof.txt`
- `verify_source.py`
- `verification.json`
- `replay_lp_idle.py`
- `replay-results.json`

Preparation probes, generated caches, full images, environment paths, and temporary source-hook inventories are excluded.
