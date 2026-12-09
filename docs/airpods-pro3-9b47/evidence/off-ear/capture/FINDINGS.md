# T018 continued telemetry and cadence

This audit reuses the existing AirPods Pro 3 / 9B47 T018 Probe capture. The
operator reported both buds on the table, with the left bud active. The capture
has no timestamped physical placement marker. No new device experiment or
override was performed.

| Input | SHA-256 |
| --- | --- |
| Original T018 ZIP | `2a4b8b1f1566686a54b99e5ca4fc64a8c8bccb469d8ae778b103dbc5d36f0503` |
| `events.jsonl` inside that ZIP | `40c2aefb27b5455e782cf4272c219bc6bbcc37aba018298d6ae67d904dde0178` |

`analyze_capture.py` reads literal received WX field-7 input messages. It pins
the connection, provider names, Apple VendorID 1452 and exact descriptor
hashes; it rejects provider reannouncement rather than silently merging scopes.
The dynamic IDs 7/8/9 identify IED/Neo/neorelay only in this capture.

It finds 1,281 native Neo 28-byte report-02 force messages and cross-checks their
multiset against the app's decoded records. Counts use native Neo only, avoiding
duplicate relay D2 reports. All windows below use phone packet `elapsed_ns`
relative to `session.json.started_elapsed_ns`.

| Window | Native force count | Observed cadence | Force algorithm-state byte |
| --- | ---: | ---: | ---: |
| 15 ≤ t < 30 seconds | 900 | 60 reports/s | 1 |
| 45 ≤ t < 95 seconds | 50 | 1 report/s | 0 |

The late window also has 50 expanded Mando and 50 mixed-touch reports. Its
native-force median host interval is 1.00046849 seconds. The device clock word
strictly advances, with successive deltas 999,961–1,000,039, and the 8-bit
counter increments by one modulo 256. This establishes new report instances,
not an old UI value being repeated.

Native IED messages contain state 2 (`IN_EAR_DETECT`) at 32.349583 seconds and
state 3 (`TABLETOP`) at 39.905014 seconds. There are 59 native-force messages
after the TABLETOP receipt. The bounded JSON retains those IED messages and
three force receipts with source RX record numbers, without publishing the
complete packet log. The IED layout/state names are established separately in
[IED diagnostics](../../../ied-diagnostics.md).

The report-state byte's active/inactive interpretation comes from the separate
[Neo firmware proof](../neo/FINDINGS.md), not from its numeric value alone.
The cadence is an observed arrival rate, not a calibrated physical scan-rate
or energy measurement. This capture does not establish the exact removal time,
off-ear `devmotion6` behavior, or a successful off-ear classified-gesture override.

## Reproduce

With Python's standard library and the original private ZIP:

```bash
python3 analyze_capture.py --capture /path/to/T018.zip --out /tmp/offear-cadence.json
```

The expected derived result is [cadence-results.json](cadence-results.json).
The original ZIP is not redistributed.
