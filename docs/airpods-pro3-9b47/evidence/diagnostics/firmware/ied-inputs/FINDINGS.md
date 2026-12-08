# Second RE pass: IED input sources and collection lifetime

## Result

Three previously unresolved details now have a bounded source explanation:

1. **IED channel A is the calibrated input associated with the firmware's
   `LoWavelengthLED` path; channel B belongs to `HiWavelengthLED`.** The producer
   is the named `kadabra` service. This follows the callback, byte copies,
   consumer, and explicitly named baseline-update paths, rather than an inference
   from numerical values or a service nickname.
2. **The acceleration adapter consumes signed Q16.16 readings.** Its native
   `accel` input supplies three signed 32-bit values which the adapter multiplies
   by exactly `1/65536` before delivering floats to IED. Numerical conversion is
   proved; physical units and the axis convention remain unknown.
3. **Channel B's mean and variance really persist across the reviewed normal
   collection path.** A new algorithm allocation initializes them, but the
   E9/EA start/stop path, ordinary algorithm reset, configuration reset, and
   enable toggles do not. Within the same algorithm object, subsequent collection
   periods add samples to B's existing moments. B's minimum and maximum restart
   each interval, so those four B statistics can represent different windows.

This pass made no app, repository, APK, device, or older-evidence changes. It adds
source interpretation and offline verification. None of the five previously
inventoried captures contained analytics **HID report 13**, so the interval
behavior remains an instruction-backed prediction awaiting a native capture.

## Source boundary

The only firmware image used for the new claims is:

| Item | Identity |
|---|---|
| Filename | `rtpf.bin` |
| Firmware family | AirPods Pro 3 / 9B47 |
| Length | 238,176 bytes |
| SHA-256 | `5b244ab9ee55aa262be4f65dce41fe345fd2033e7ae37c35677e62fb9cce4dbb` |
| Address convention | Raw file offsets; Thumb code; range ends are exclusive |

The preceding report-13 layout and A/B statistical mapping come from the frozen
`diagnostic-schemas.json`, SHA-256
`b684c2a3b393a76994987a35f3128e6b883a7497e413b74dac050934facd1eae`.
The five-capture absence result comes from the earlier `capture-inventory.json`,
SHA-256 `961ff676ab833626e4964c0a6a8a39e903784558c1b7cb60989a140f5f27868e`.
Neither earlier analysis was rewritten or counted again for this pass.

All new relationships are recorded in [input-lifecycle-evidence.json](input-lifecycle-evidence.json).
The bounded instruction excerpts are in [firmware-proof.txt](firmware-proof.txt),
with per-region hashes in [proof-regions.json](proof-regions.json).

## 1. Where A and B originate

### Native driver registration

`KadabraIEDRTP` initialization at `0x4e90` resolves the literal service name
`kadabra` at `0x36737`, registers callback `0x5020` through the native subscription
helper, and requests the native mode represented by bytes `51 04`. Its error
string at `0x34a81` explicitly calls this mode “raw and calibrated.” This is
observed firmware-internal initialization, not an instruction to send a new
host command.

The callback at `0x5020` builds an internal IED message with type `7`, version
`1`, and a 44-byte body. Its dispatch table at `0x50ee` selects two useful source
formats. The exact Kadabra HID descriptor, 298 bytes at `0x30f04`, independently
declares their total lengths. Its SHA-256 is
`a314aacb1385eba43131e1e21ec74f078b54ced17dcf2586be23d3509610d060`.

| Native Kadabra report | Total length including ID | A source offset | B source offset | Destination within internal IED message |
|---|---:|---:|---:|---|
| `2`, calibrated format | 37 bytes | 16 | 24 | A: float at 38; B: float at 42 |
| `4`, combined raw and calibrated format | 53 bytes | 32 | 40 | A: float at 38; B: float at 42 |

These are little-endian IEEE-754 float32 byte copies. The callback reorganizes
four floats; A and B are **not simply the first two floats** of the native
calibrated array. The source selection is at `0x5108–0x51e6` and the relevant
copies at `0x51e6–0x52fc`. Native IDs `1` and `8` take an early return in this
adapter. This is an adapter statement, not a claim that those report IDs have no
purpose elsewhere.

The internal packet begins at adapter offset `0x81`. Its A/B destinations are
adapter `+0xa7/+0xab`, corresponding to packet `+38/+42`. The IED consumer at
`0x1dac` copies the body beginning at packet `+11` to algorithm `+0x7f8`;
therefore A and B arrive at algorithm `+0x813/+0x817`. This connects the native
Kadabra source directly to the samples used by the earlier report-13 analysis.

### Why the lower-/higher-wavelength names are justified

In the consumer's ordinary classifier path, A is loaded into `s18`, B into
`s16`, and the two values feed separate baseline calculations. The decisive
branches are:

| Channel | Baseline call | Baseline storage | Result log literal |
|---|---|---|---|
| A | `0x24b4`, with `s0 = s18` | Algorithm `+0x1d4` | `0x34238`: `[IED] LoWavelengthLED baseline updated to %s` |
| B | `0x24f6`, with `s0 = s16` | Algorithm `+0x1d8` | `0x343d9`: `[IED] HiWavelengthLED baseline updated to %s` |

The preceding assignments and the log pointers at `0x2574/0x257c` prevent a
channel-name swap. The statistical collection branch runs before the
IED-specific baseline subtraction used in the classifier branch. Consequently,
the interval statistics describe the accepted, calibrated Kadabra inputs, with
the firmware's collection validity bounds, rather than directly exposing those
later baseline-subtracted classifier values.

**What this establishes:** two calibrated input channels associated with the
firmware's lower-/higher-wavelength LED paths. **What it leaves unresolved:**
the actual wavelengths in nanometres, the calibrated numerical unit, optical
power, the emitter/receiver part, or a clinical/health interpretation. No such
meaning should be added to a decoder or display on this evidence alone.

The map permits clearer report-13 labels while retaining the original A/B keys:

| Existing report-13 fields | Source label now supported |
|---|---|
| A min/max/mean/SD at offsets 3/7/11/15 | Lower-wavelength LED calibrated channel |
| B min/max/mean/SD at offsets 19/23/27/31 | Higher-wavelength LED calibrated channel |

## 2. Acceleration source and conversion

`AccelIEDRTP` initialization at `0x59f0` resolves the native service name
`accel` at `0x35854` and subscribes callback `0x5af0`. The callback is inactive
when adapter `+0xb0`, its requested minimum interval, is zero. It also checks a
native 32-bit discriminator of `0x16` and enforces a timestamp-spacing gate.

| Native field | Source format | IED destination |
|---|---|---|
| Offset `0x1e` | Signed 32-bit integer | Type-0 message float at offset 11 |
| Offset `0x22` | Signed 32-bit integer | Type-0 message float at offset 15 |
| Offset `0x26` | Signed 32-bit integer | Type-0 message float at offset 19 |

The signed conversions are `VCVT.F32.S32` at `0x5c12`, `0x5c48`, and `0x5c82`.
Each is followed by multiplication by the float literal at `0x5d44`:

```text
0x37800000 = 0.0000152587890625 = 2^-16
IED axis value = float32(signed_native_word) × 2^-16
```

The earlier report-13 acceleration means and SDs at offsets `35/39`, `43/47`,
and `51/55` consequently summarize these converted inputs. The synthetic
fixture checks that raw words `-65536`, `32768`, and `131072` convert to `-1`,
`0.5`, and `2`; it is not a recorded hardware sample.

This proves the **Q16.16 representation**. The report should still use “axis
0/1/2” and “native acceleration units.” A value near 1 does not by itself prove
g-units, gravity inclusion, or physical x/y/z orientation. The connection from
this internal native packet to any separately advertised host HID acceleration
format also remains outside the proved map.

## 3. Does anything normally reset B between intervals?

### B is initialized on a new allocation

The startup path calls initialization at `0x3884`, which allocates an algorithm
object of `0x928` bytes. Constructor code uses `r6 = object + 0x524` and zero
register `r8`. Three stores give an exact initialization receipt:

| Instruction | Effective object offset | Meaning from the statistic helper |
|---|---:|---|
| `0x39d6` | `0x8d8` | B accumulated squared deviations, M2 |
| `0x39d2` | `0x8dc` | B running mean |
| `0x39da` | `0x8e0` | B sample count |

The new object is installed into the IED core at `0x3a6e`. The inspected startup
call at `0x2e1c0` reaches this allocation. This establishes a fresh-object reset,
not a claim that a Bluetooth reconnect, app restart, or host feature toggle
causes a fresh allocation.

### E9 and EA retain the same object

The collection worker at `0x4090–0x40b8` loads the existing algorithm pointer
from IED core `+0x10`, then calls the start or stop vtable method. It does not
replace the object along this path.

Start (`0x2a12`, E9) clears the 82-byte output staging buffer and explicitly
resets A's, the three acceleration axes', and the A/B ratio's running moments.
It also restarts min/max tracking. The B moment addresses above are outside the
buffer clear and absent from the explicit moment-zero stores. Stop (`0x2ac8`,
EA) builds and sends the current payload and clears the collection-active flag
at object `+0x920`; it does not clear B's moments.

| Operation | B minimum / maximum | B mean / M2 / sample count |
|---|---|---|
| New algorithm allocation | Initialized | Zeroed |
| E9 start on existing object | Restarted | Preserved |
| Accepted type-7 sample while collecting | Updated | Added to retained running state |
| EA flush and stop | Emitted | Emitted; state preserved |
| Samples while collection flag is off | Not collected into interval statistics | Not collected into interval statistics |

### Ordinary reset and re-enable do not repair the asymmetry

The reviewed adjacent reset routes also retain B:

| Path | Evidence and extent |
|---|---|
| Algorithm reset `0x1a96` | Clears classifier/filter/history state; its helper ranges do not cover `0x8d8–0x8e3` |
| Configuration/state reset `0x1b00` | Writes earlier configuration fields and dispatches to the same algorithm reset through `0x2f5b6` |
| Enable method `0x55c8` | Changes the enabled state on the existing object; re-enable calls the normal reset method |
| Core enable wrapper `0x3f54` | Fetches the existing algorithm object and invokes that enable method |

The ordinary history helper at `0x558c`, called with object `+0x5c0`, reaches
only through object `+0x7d3`; it is not a hidden large clear of the later
statistics. The other reviewed filter clears are earlier still. The separate
reset at object `+0x921` does not overlap B's three words.

**Bounded conclusion:** for successive E9/EA intervals on the same algorithm
object through these paths, B mean/SD describe accumulated accepted samples
across collection-enabled periods; B min/max describe the most recent start.
A new allocation clears the retained state. This pass does not prove that every
unreviewed boot, debug, or memory-reset path preserves it, and does not propose
a feature-toggle or reconnect workaround.

### Concrete arithmetic consequence

The verifier models the firmware's Welford helper at `0x590a` with simple
synthetic, exactly representable inputs:

| Case | Samples represented by mean/SD | Mean | Population SD | Current min/max |
|---|---|---:|---:|---|
| First collection | 2, 4 | 3 | 1 | 2 / 4 |
| A after second start and samples 6, 8 | 6, 8 | 7 | 1 | 6 / 8 |
| B after second start and samples 6, 8 | 2, 4, 6, 8 | 5 | approximately 2.236 | 6 / 8 |

Thus a B mean outside the current B min/max need not indicate corrupt float
decoding. This is a source-equation demonstration, not a device measurement or
a claim that the firmware behavior is intentional. The outgoing interval
message does not supply the retained sample count identified in the internal
state, so an offline decoder cannot generally reconstruct an independent
second-window B mean/SD from the report alone.

## Implementation implications

These findings support passive, explicitly scoped interpretation:

- Preserve raw A/B values and add the proved lower-/higher-wavelength channel
  labels. Keep their calibrated physical units unspecified.
- Mark B mean/SD as accumulated collection state within the same algorithm
  object, separately from current-interval B min/max. Keep an explicit static
  evidence qualification until a native report-13 capture validates the path.
- Record the acceleration input conversion as signed Q16.16. Do not silently
  assign g-units or a physical axis convention.
- Keep E9/EA routing and any future collection action separate from passive
  interpretation. No automatic control, reset, or new host request is implied.

The preceding pass already established the native IED E9/EA handler route.
This pass deliberately does not extend that into an end-to-end claim that
unadvertised selectors will traverse every host-facing transport gate. No
extra active probing was needed to establish the new input and lifecycle facts.

## Reproduce the bounded checks

Use the exact `rtpf.bin` identified above; the firmware is not redistributed.
From this directory, the standard-library verifier runs as:

```bash
python3 verify_ied_inputs_lifecycle.py --rtpf /path/to/rtpf.bin --out verified
```

To regenerate the bounded disassembly as well, use a Python environment with
Capstone and add `--disassemble`:

```bash
python3 verify_ied_inputs_lifecycle.py --rtpf /path/to/rtpf.bin --out verified --disassemble
```

The recorded run passed **108 checks**. They verify the image and region hashes,
selected instruction encodings, literal pointers and strings, HID sizes and
dispatch targets, A/B offset relationships, signed acceleration conversion,
constructor/E9 stores, and the synthetic two-window calculation. These checks
complement the manually reviewed control/data flow; they are not whole-program
formal verification or a substitute for a device capture.

`synthetic-fixtures.json` contains generated mapping examples only. It includes
no private capture contents, identifiers, full firmware image, signing material,
or executable device commands. The original exploratory disassemblies are not
part of the frozen deliverable allowlist.
