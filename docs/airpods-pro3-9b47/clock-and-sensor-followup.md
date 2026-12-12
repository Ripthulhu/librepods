# Clock limits, receiver modes and stem timestamp provenance

This **11 December 2026** follow-up continues the
[protocol correction pass](protocol-corrections.md) on the same AirPods Pro 3 /
**9B47** images. It closes several gaps in the audio correction path and the
two time-shaped fields in a Neo stem report. The findings come from pinned
firmware instructions and controlled offline execution; they are not new
AirPods captures or a tested audio-stability fix.

| Area | Newly established result | Documentation consequence |
|---|---|---|
| Audio correction | An installed tracker caps proposed total deviation and each adjustment step after the PI calculation | The absence of a clamp inside the PI routine does not mean the complete path is unbounded |
| Limit selection | The closed setup producer selects profiles labeled ASRC and PLL | Do not call these the normal/Game Mode profiles or confuse their values with milliseconds |
| PLL arithmetic | Adjustments are offsets from the initialized baseline; repeated identical offsets do not accumulate in the translator | Track the requested offset separately from the prior divider and from PI integral state |
| Fractional encoding | The accepted `+1` endpoint encodes to a word the shared getter decodes as zero | Treat the translator's accepted interval separately from a successful software round trip or live hardware behavior |
| PLL reset | A local reset callback can return zero after its lower-level setter fails | That return alone is not proof of restored divider state; no host reset command is established |
| Alternate telemetry | Collector modes 4 and 5 select ULLA and ULLA Lite receiver proxies | Keep their property counters separate from the `dwn0` PLC/GAP histograms |
| Neo report tail | The pair comes from SCM channel-1 metadata and is reused for channel-0 data completion | Preserve the source pair separately from report dispatch time; it is not the later callback's supplied time |
| Neo report header | It reads an adjustable software clock over a masked 48-bit MMIO read | Repeated header values can result from a clock hold in controlled execution; a live cause remains unproved |

The [evidence index](evidence/protocol-followup-20261211/README.md) contains exact
input hashes, bounded code and data, reproducible source checks and machine-code
replays. No complete firmware image or private capture is published.

The subsequent [audio lifecycle follow-up](audio-lifecycle.md) traces installed
stream callers, pending tracker operations, ordinary pause/stop baseline
requests, scheduler cancellation/completion failures, and DSP client-request
aggregation. It preserves the remaining boundary between those internal
operations and actual host playback controls.

## 1. The audio correction path has two limits

The earlier [PI analysis](audio-runtime.md#1-playback-target-changes-retain-clock-controller-state)
showed that changing the playback target preserves the integral/history. Its
bounded calculation did not establish the downstream actuator limits. The
installed `A2DPSourceTracker` now closes that next layer.

The tracker reads the current PLL frequency, converts it to a signed integer,
and subtracts **12,288,000**. Call that deviation `D`, and call the requested
correction `q`. For finite valid readback, nonnegative caps and values without
32-bit overflow, the inspected instructions implement:

```text
bounded_request = clamp(D + q, -total_cap, total_cap) - D
step = clamp(bounded_request, -step_cap, step_cap)
```

The step formula applies when the bounded request is nonzero. The tracker
stores both quantities separately. It adds `D` to the backend argument only
when its previous stored step was nonzero. This state-dependent addition
matters when interpreting a trace: the requested PI correction, stored step
and final PLL argument are not interchangeable values.

For example, with current deviation `900`, total cap `921`, step cap `122`, a
request of `500` becomes a bounded request and step of `21`. With a previous
nonzero step, the argument sent to the backend is `921`. At current deviation
`921`, another positive request becomes zero and takes `_updateComplete`
without scheduling a PLL adjustment in that branch.

The setup profiles are:

| Label on the closed firmware producer | Setup selector | Step cap | Total-deviation cap |
|---|---:|---:|---:|
| ASRC | `0` | `122` | `921` |
| PLL | `1` | `614` | `122,880` |

These are **native frequency-adjustment values**. Relative to the 12,288,000
nominal comparison, the pairs correspond to approximately 9.93/74.95 ppm and
49.97/10,000 ppm. Those ppm values are derived for comparison; they are not
the integer representation passed to the backend.

The selector comes through `HeadsetLRSClientManager` property `lrsM`/`0x200`.
The closed producer makes it Boolean and labels its source choice PLL or
ASRC. A separate path selector determines whether the source tracker receives
this configuration. No trace equates the profile with LibrePods' Game Mode,
control `0x0b`, or selecting a 15 ms target.

These limits do not prove PI anti-windup or stable closed-loop behavior. They
are constraints after the PI calculation. The earlier conclusion that a target
change retains controller state remains valid.

**Proof:** [tracker arithmetic and binding](evidence/protocol-followup-20261211/tracker/FINDINGS.md),
[PLL/ASRC selector](evidence/protocol-followup-20261211/tracker-selector/FINDINGS.md),
and [tracker replay](evidence/protocol-followup-20261211/tracker/replay-results.json).

## 2. A PLL adjustment is relative to initialization

The installed tracker's backend is bound to the initialized PLL object at RAM
`0x2001126c`. Its constructor supplies the reference-frequency value
**40,000,000**. Initialization records the original divider combination and a
conversion scale. In simplified algebra, with floating-point rounding omitted:

```text
scale = (reference_divider × output_divider) / reference_frequency
baseline = original_integer_divider + original_fractional_divider
fraction_to_write = baseline + adjustment × scale - current_integer_divider
```

The frequency readback uses the reciprocal conversion. This connects the
adjustment to the reference-frequency units; it is not a native ppm argument.
The translator uses the saved baseline, not the previously written fractional
divider. Controlled execution confirms that applying the same offset twice
produces the same translated fraction. It does not keep adding that offset.

For finite computed fractions, the translator accepts **`-1 < f <= 1`**. A range
failure returns `0xe00002e8` and skips the lower-level setter/pair preparation.
Read, write and DMA-preparation failures are separately propagated by the
ordinary correction wrappers. This is a local conversion range; it does not
replace the earlier tracker caps or define a public AACP command range.

### The positive endpoint does not round-trip through the shared getter

The actual direct setter and DMA encoder use a 24-bit fractional scale and a
sign-related bit at position 24. A second replay runs those real encoders and
the common getter, with only register read/write methods supplied by the
harness:

| Requested fraction | Encoded low 25 bits | Getter result |
|---|---|---|
| `+0.25` | `0x00400000` | `+0.25` |
| `1 - 2^-24` | `0x00ffffff` | `1 - 2^-24` |
| **`+1`** | **`0x01000000`** | **`0`** |
| `-0.25` | `0x01c00000` | `-0.25` |

Thus the translator's accepted positive endpoint has a concrete software
encode/decode mismatch. The ordinary tracker's ability to reach it, the
hardware's interpretation of that register value, and any audible consequence
remain unproved. It is an exact edge condition to retain in the documentation,
not an established explanation for the reported glitch.

### Zero and reset at different layers

| Layer | Behavior proved in this pass or the preceding one |
|---|---|
| PI caller | Replaces raw zero with native value `1` |
| Tracker after its total-deviation limit | A bounded request of zero clears its stored step and calls `_updateComplete` |
| PLL translator reached with zero | Uses ordinary arithmetic to request the initialized baseline |
| Local PLL `_performReset` | Attempts to reapply its saved original fraction; clears its changed flag only after setter success |

The last row has an error-handling distinction. If the underlying reset setter
fails, the local reset callback logs the failure but still returns zero; it
leaves its changed flag unchanged. The controlled replay injects such a setter failure
and confirms the actual return and flag behavior. An ordinary correction
setter failure does propagate its error.

This identifies a diagnostic limitation in that local callback. It does not
show that the hardware setter fails in the user's session, that normal media
pause invokes this reset, or that a public reset packet exists. The full route
from host pause/resume to tracker, PLL and DSP reset boundaries remains open.

**Proof:** [PLL arithmetic, representation and errors](evidence/protocol-followup-20261211/pll/FINDINGS.md),
[PLL replay](evidence/protocol-followup-20261211/pll/replay-results.json),
[nine encoding/readback vectors](evidence/protocol-followup-20261211/pll/encoding-results.json),
and the [installed instance binding](evidence/protocol-followup-20261211/tracker/FINDINGS.md#1-installed-object-and-backend).

## 3. Alternate telemetry modes now have receiver identities

The preceding correction established that collector modes `4` and `5` put
different values into positions otherwise used for `dwn0` PLC/GAP histograms.
The new trace identifies the objects behind those alternative graph components:

| Cached sequence mode | Component | Installed receiver proxy |
|---|---|---|
| `4` | `0x64756c6c` / `dull` | `UllaRxClientMgrProxy.cpp` |
| `5` | `0x64756c74` / `dult` | `UllaLiteRxClientMgrProxy.cpp` |

The component registrations, object constructors and installed method filename
references all agree. These are source-backed receiver identities. They do not
establish standard LE Audio interoperability or that the app's Game Mode
command enables these paths.

The mode producer is also closed. Its internal audio-mode request types map to
the cached sequence configuration as follows:

| Internal request type | Cached sequence mode |
|---:|---:|
| `0` | `0` |
| `1` | `1` |
| `2` | `3`, subject to a separate gate |
| `3` | `4` |
| `4` | `5` |
| `5` | `6` |

These request types, sequence modes and stream types are separate namespaces.
The accepted setter copies the 28-byte configuration **before** its later
transition/application handling. The getter is therefore configuration
selection context; synchronized physical receiver state at the exact moment
of a sample has not been proved.

The previously traced stream-type and codec-related cache bytes occupy native
payload offsets `+0x51` and `+0x52`. They are lifecycle context, not a proved
collector-mode discriminator. The native audio record remains uncaptured, and
the record-specific mode/freshness boundary remains unresolved. Continue to
preserve the alternate counter positions without unconditional histogram labels.

**Proof:** [mode producer and proxy bindings](evidence/protocol-followup-20261211/mtic/FINDINGS.md),
[mode-request replay](evidence/protocol-followup-20261211/mtic/replay-results.json),
and the existing [mode-dependent payload layout](audio-transport.md#the-same-positions-carry-alternate-values-in-modes-4-and-5).

## 4. The stem report tail comes from SCM metadata

The 20-byte Neo report `01` / relay `D1` contains the report-header field at
bytes `2–9` and a second pair at bytes `12–19`. The previous pass followed the
second pair back to Mando message `+5/+9`. The new trace reaches the receive-ring
metadata that supplies it.

The SCM decoder consumes two metadata words and normalizes them as:

```text
source_low32  = metadata_word1
source_high32 = metadata_word0 & 0x1fffffff
```

Mando's channel-1 callback saves that pair in its wrapper. When its separate
channel-0 data-read callback runs later, it uses the saved pair, even though
the later callback receives its own timestamp-shaped arguments. The Mando
thread then places the saved pair in message `+5/+9`, and the previously
proved adapter/Neo path carries it unchanged into report `+12/+16`.

This is stronger provenance than an unidentified input-frame word. It still
does not identify the physical counter, the event that latches it, its unit,
epoch or relationship to report dispatch time. The 29-bit mask on the high
word establishes a packing rule, not 61 meaningful hardware counter bits.

A decoder can retain the existing raw field name and annotate this provenance.
There is no reason to mask an already delivered report value again. It should
not subtract this pair from the header and label the result gesture latency.

**Proof:** [SCM source and Mando reuse](evidence/protocol-followup-20261211/stem/FINDINGS.md#1-the-source-pair-comes-from-a-different-scm-channel-than-the-data-read-completion),
with [four controlled metadata cases](evidence/protocol-followup-20261211/stem/replay-results.json).

## 5. The report header is an adjustable clock result

The header source is a separate clock object. It reads MMIO words at
`0x44080008` and `0x4408000c`, retains 16 bits from the high word, then applies
a signed software offset. The underlying read retains 48 bits; the adjusted
report value is not consequently limited to 48 bits.

The object's initial scale field is `1,000,000`, and its two reciprocal scale
conversions are initially identities. The header read does not call either
conversion. These facts do not close the SCM source field's units or make the
two time domains interchangeable.

There is also an optional backward-adjustment hold. If enabled and a requested
clock setting is behind the prior adjusted time, reads can hold that prior value
until the raw counter advances **beyond** the backward gap. In a synthetic
example, setting raw time `2000` back to `1000` holds the returned value at
`2000` through raw time `3000`; at raw time `3001`, it returns `2001`.

Clock operation `3` clears the software offset and hold state. This is a local
clock operation, not evidence of a hardware-counter reset or a host command.
The replay proves the arithmetic and equality boundary. It does not show that
normal stem activity invokes a backward adjustment.

For diagnostic tools, preserve report counter, source pair, adjusted header and
host receive time separately. A repeated header value alone is not sufficient
to identify a repeated physical sample; nor does this newly found mechanism
explain a particular live repetition without a matching capture.

**Proof:** [adjustable header clock](evidence/protocol-followup-20261211/stem/FINDINGS.md#2-report-header-bytes-29-come-from-an-adjustable-48-bit-raw-read),
and [clock replay](evidence/protocol-followup-20261211/stem/header-clock-replay-results.json).

## What remains useful to investigate

For the reported persistent audio glitch, the highest-value missing link is
the complete lifecycle from host pause/resume to timing-tracker start/stop,
PLL application and DSP graph transitions. The target setter, PI state, tracker
caps, PLL baseline, scheduler and decoder-statistics resets are distinct
mechanisms. The current evidence supports recording their boundaries
separately; it does not justify resetting the integral periodically or adding
an undocumented reset packet.

For telemetry, the missing piece remains a live native audio-quality record
with trustworthy collection context and freshness. For stem timing, it is the
physical SCM timestamp source and its relation, if any, to the adjustable
header clock. The evidence bundle records these limits beside each new finding
so later decoders do not turn an established copy path into an unproved unit
or causal explanation.
