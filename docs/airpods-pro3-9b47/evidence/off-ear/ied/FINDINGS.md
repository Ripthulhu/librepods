# IED state injection and the limits of an off-ear streaming override

## Result

The 9B47 `ied` service has a **real writable D9 state feature**. It accepts a
complete two-byte feature report, `D9 state`, for states 0 through 9. In addition
to changing the value returned by GET D9, its handler applies that raw state's
initialized source-policy row to both IED source adapters. This is a concrete
research route for temporarily reactivating IED inputs while physically off-ear.

It is **not a demonstrated persistent “keep all sensors awake” mode**. D9 adds
no force-state latch, ownership token, lease, or automatic release. Normal
classifier processing remains enabled and can overwrite the injected state.
The inspected path establishes neither sustained `devmotion6` output nor Neo
full-rate stem telemetry. No request in this package was sent to an accessory.

## Source and verification

| Source | Bytes | SHA-256 |
| --- | ---: | --- |
| AirPods Pro 3 / 9B47 `rtpf.bin` | 238176 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |

Offsets below are raw image offsets. The initialized DATA mapping is file
`0x38000` to RAM `0x20a00000`, as established in the existing mapping proof.
The whole firmware is not included.

`verify_ied_state_setter.py` checks the pinned image, 22 byte anchors, four
GET/SET selector targets, concrete source-adapter pointers and two initialized
policy rows. Optional Capstone disassembly produces `bounded-proof.txt`;
`verification.json` contains bounded region hashes and explicit scope limits.

`replay_ied_state_setter.py` executes the unchanged native D9 setter, getter,
source-policy adapters and native-request builders under Unicorn. **Six cases
pass.** The fixture supplies initialized policy tables and a synthetic current
TABLETOP runtime. Native writes, watchdog operations, clock, diagnostics and
state-event publication are hooked. This is an instruction replay, not an
accessory simulation or physical test.

## What D9 does

| Stage | Bounded receipt |
| --- | --- |
| SET selector | Table `0x465c`, D9 entry, resolves to `0x47ba` |
| Length | `0x47ba–0x47be`: exactly one data byte after the feature ID |
| State range | `0x47c2–0x47c8`: unsigned byte must be at most 9 |
| Change classifier value | `0x47d2–0x47d6`: old algorithm `+8` copied to `+9`; requested value written to `+8` |
| Watchdog handling | `0x47da–0x47e8` invokes the installed watchdog-support path and helper `0x43e8`; the label at `0x34994` names watchdog enable, not a radio/processor sleep inhibitor |
| State publication | `0x47ec–0x47f2` obtains the clock and reaches state producer `0x428c` through `0x2f80e` |
| Apply source policy | Loop `0x47f8–0x480e` visits every source adapter; `0x2eb7a` passes requested state to adapter vtable `+0x0c` |
| Concrete adapters | Initialized pointers at `0x30eb8` / `0x30ee8` resolve to Kadabra `0x5468` and acceleration `0x5804` |
| GET | D9 entry in table `0x4ada` resolves to `0x4d88`; it reads algorithm `+8`; the complete success reply is `D9 state` |

The established WX feature route passes complete report bytes to this native
handler without a feature-ID whitelist. It still requires a valid discovered
IED provider and an admitted current transport. The earlier capture's service
number is not a permanent IED address.

Unlike the normal worker's policy selection, this setter passes its requested
raw state directly. It does not call the ordinary selector `0x2938`, which may
choose row 9 for an in-ear state with a nonzero DWR mask. This is another reason
not to treat forced `IN_EAR` as equivalent to an ordinary physical transition.

## Actual instruction replay

Starting from a synthetic TABLETOP state and its cached source configuration:

| Operation | State / previous state | Source writes emitted by actual builders |
| --- | --- | --- |
| Initial GET D9 | `D9 03` | None |
| SET `D9 01` | 1 / 3; IED FSM enable byte remains 1 | Acceleration `00 20 4e 00 00`; Kadabra `48 ff ff 00 00`, `52 12 7a 00 00`, `50 01` |
| Subsequent GET D9 | `D9 01` | None |
| SET `D9 03` | 3 / 1; IED FSM enable byte remains 1 | Acceleration `00 00 00 00 00`; Kadabra `50 00` |
| Subsequent GET D9 | `D9 03` | None |
| Invalid length: `D9` or `D9 01 00` | State unchanged | Status `0x2c2`, no source writes |
| Invalid state: `D9 0A` or `D9 FF` | State unchanged | Status `0x2c2`, no source writes |

These are **service-local native reports**, not AACP opcodes. The existing
sampling proof identifies optical mode `50 01` with StartScan and `50 00` with
StopScan. The interval words retain their native units; this package does not
assign Hz or physical optical-current meaning to the other fields.
The adapters can log native-write failures and still cache their selected row;
a successful D9 SET response or GET readback alone is not proof that the
physical sensor accepted every request.

## Persistence and restoration

D9 writes the same current-state byte used by ordinary classifier transitions.
For example, the normal IN_EAR path at `0x259c–0x25b0` can set `IN_EAR_DETECT`
when its classifier condition is met and algorithm `+0x10` is enabled. Other
ordinary writes are visible at `0x2668`, `0x270c`, and `0x272c`. D9 does not disable
that processing. The replay deliberately does not run later classifier inputs,
so it must not be used to claim a measured duration for the forced state.

Writing the previously read D9 byte is another forced state write. It is not a
“return to automatic state” command: physical conditions may have changed since
the read, and ordinary classification was never placed in a separate override
mode by D9 in the first place. Repeated D9 writes could fight normal state
classification; this package does not recommend such a loop.

There is a separate **E0 algorithm enable control**: SET route `0x4774`, GET
route `0x4d66`, setter method `0x55c8`, enabled field `algorithm+0x10`. Re-enabling
with value 1 resets the existing algorithm and sets `IN_EAR_DETECT`; it does not
simply restore a previously captured state byte. Combining disabled classification
with a forced active state is a plausible research direction, but no such
combined procedure, disconnect recovery, or automatic cleanup is validated here.
It must not be described as a scoped reversible keep-streaming command.

## Aprelay namespace cross-check

This is a separate bounded static inspection of the same pinned RTPF image;
the following callback/table statements are **not included in the 22 automated
D9 byte-anchor checks or six D9 replay cases**.

IED subscribes to native `aprelay` (name string `0x3673f`, literal `0x2e558`)
at `0x2e1dc` and registers callback `0x2214c` through `0x1660c` at `0x2e1ec`.
The callback pointer literal is `0x2214d` at `0x2e55c`. Neo's subscription at
`0x2e35c` uses the same service name and callback `0x25d0c`.

IED's callback requires a ten-byte payload, reads a little-endian u32 type at
`+2`, and for type 2 reads the event at `+6`. Its table at `0x22170` admits
events 0–6 and constructs these complete IED reports before calling the
ordinary SET dispatcher `0x4624` at `0x221be`:

| Aprelay type-2 event | Constructed IED report | Native IED field |
| ---: | --- | --- |
| 0 | `D1 01` | Case state |
| 1 | `ED 01` | Motion state |
| 2 | `ED 02` | Motion state |
| 3 | None | No IED update from this callback |
| 4 | `D1 02` | Case state |
| 5 | `D2 02` | Lid state |
| 6 | `D2 01` | Lid state |

The native field labels are `_caseState` at `0x34533`, `_motionState` at
`0x3458f`, and `_lidState` at `0x345ef`. This is a mixed upstream event
namespace, not the raw D9 classifier enum; the callback does not establish a
physical meaning for event 3. Neo maps the same event byte through a different
table, documented in the [Neo proof](../neo/FINDINGS.md).

No host-accessible fresh natural-event query or immediate replay command is
established. Reading IED D9 is not a validated substitute for that missing
state. Clearing Neo C0 admits future events but does not immediately
resynchronize DE, as the separate Neo instruction replay demonstrates.

## Boundary with other sensor paths

The existing source-policy trace is specific: TABLETOP zeros this IED adapter's
native acceleration request and stops its optical scan. OFF_EAR itself uses
the active initialized rows. Neither finding says the global IMU or every
diagnostic stream is powered off. A successful D9 write and readback would show
state injection; actual advancing, nonrepeated off-ear `devmotion6` or Neo data
would still need an independent capture.

## Reproduce

```bash
python3 verify_ied_state_setter.py --rtpf /path/to/rtpf.bin --out verified
python3 replay_ied_state_setter.py --rtpf /path/to/rtpf.bin --out verified/replay.json
```

The first command requires only Python's standard library. Add `--disassemble`
when Capstone is installed. The second requires Unicorn 2.1.4. Neither program
contains Bluetooth, network, device-shell, firmware-patching or deployment code.
