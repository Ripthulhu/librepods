# 9B47 logging control and the audio-provider peer gate

## Result and scope

Two distinct mechanisms are established in the pinned RKOF image:

1. AACP debug selector **`0x00000200`** delivers the host's six-byte logging commands to a real firmware handler. Command **8** enters a stored logger state `2`; command **9** clears that state to `0`. The setting is named **`log_stat`**, and the state is loaded during initialization. These are not established as temporary, capture-only subscriptions.
2. The audio-quality provider's eligibility callback reads **RAM `0x2000b393`**, whose initialized value is `1`, but whose value can subsequently be replaced by a **numeric peer-vendor predicate**. That predicate accepts exactly `(source=1, vendor=0x004c)` or `(source=2, vendor=0x05ac)`, unless the peer's cached positive classification already bypasses re-evaluation in this block. Those constants are consistent with Apple vendor identification. The exact numeric tests and data flow are proved here; the external source of the peer-property structure is not completely traced here.

**These are separate findings.** Nothing in this evidence proves that sending logging command 8 activates the currently installed audio-quality provider's AWD/MTIC export. The current producer/export route must be assessed using the separate producer evidence. A host parser for older `0x17 / 0x400` audio records does not establish that the current provider feeds that parser.

This package is static analysis only. No command was transmitted, no setting was changed, no firmware was executed, and no production-related gate was overridden.

## Source and verification

| Image | Bytes | SHA-256 |
|---|---:|---|
| RKOF | 2,546,848 | `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |

Code addresses below are file offsets, also the zero-based TEXT virtual addresses in this image. RAM addresses are stated explicitly. The evidence contains 45 bounded code regions totaling 2,466 bytes, with separately pinned literal words, branch tables, and initialized DATA anchors. The listing annotates consumed PC-relative literal words; it does not disassemble the branch-table entries as instructions.

Run the standard-library verifier against the original image:

```sh
python -B verify_normal_subscription.py --rkof /path/to/rkof.bin
```

`--out /path/outside/this/package` optionally writes a new receipt. The package's existing `verification.json` records the successful offline run. `MANIFEST.json` is the publication allowlist; the scratch-only `extract_proof.py` is excluded. No complete firmware or private packet capture is included.

## 1. Normal selector `0x200` reaches a six-byte command handler

The AACP `0x17` debug dispatcher distinguishes selector `0x200` at `0x79400`. Its handler starts at `0x794a4`. It reads **body byte 4** and handles values `5` and `8` specially before the generic route. Other values, including the host's normal initialization reason/type `2`, reach the registered debug callback through `0x79550..0x79562`.

The callback chain is concrete:

| Stage | Pinned code and data |
|---|---|
| Global callbacks | Initialization places RAM `0x20070f44` in the pointer at RAM `0x2005ef6c`, at `0x99b20..0x99b30`. |
| Generic debug callback | Constructor `0xe29c0` installs Thumb pointer `0xe3069` at callback offset `+0x48`; literal at `0xe2bb0`. |
| Deferred copy | `0xe3068` copies the payload and schedules `0xe46fc`, whose Thumb pointer is at `0xe30b4`. |
| Mask dispatch | `0xe46fc` walks twelve-byte entries at RAM `0x20060df0`; it calls entries whose mask intersects the selector. |
| Logger registration | `0x16f0c4..0x16f0ca` registers callback `0xc5a04` with mask `0x200`, using `0x97760`. |
| Six-byte copy | `0xc5a04` checks selector `0x200`, copies a 16-bit value from body `+0` and a 32-bit value from body `+2`, then calls `0xc5e9c`. |

The copied record consists of six bytes of peer identity followed by the six command bytes. The command handler reads its command at record `+6`, corresponding to **body byte 0**. Its reads of record `+7..+0xb` correspond to the remaining five command bytes.

The Apple-host investigation supplies the names `[command, device, module, submodule, type, level]`. This RKOF package independently establishes the six-byte copy, command discriminator, and byte-4 special interception. It does not claim that all six bytes are interchangeable or ignored. In particular, a universal literal enable packet cannot be inferred merely from command number 8.

## 2. Commands 8 and 9 change a stored state

At `0xc5ed6`, the firmware subtracts five from the command and uses the byte table at `0xc5ee8`. The verifier independently decodes the table:

| Command | Target | Established behavior |
|---:|---|---|
| 8 | `0xc5f92` | Enter the limited-logging state when the production-related predicate permits this path. |
| 9 | `0xc5fdc` | Clear the limited-logging state only if the current state equals `2`. |

### Enable path and gate polarity

Command 8 calls `0x252e8` at `0xc5f94`. **A zero return skips the enable operation.** A nonzero return calls `0xc5d94` with `r0=2` and obtains a sixteen-byte peer-associated identity through `0xa2ba0` for RAM `0x20115cc0+0x20`.

This is the **opposite conditional polarity** to the separately traced vendor-HCI tunnel, whose AACP branch skips the tunnel when `0x252e8` returns nonzero. The normal logging enable operation must not inherit the tunnel's claimed gating behavior merely because both call the same helper.

The helper is production-related because it reads the named `is_prod_override` setting and otherwise checks a platform value. The predicate is pinned in this package, but its value on the user's actual earbuds is not observed. No override was attempted. This evidence therefore proves a compiled path consistent with production limited logging, rather than successful acceptance on a particular device.

### Store and initialization

`0xc5d94` writes the state to **RAM `0x201148d4+0x70`**, then calls `0xc5e2c`. The latter writes the named `log_stat` setting through `0x27c8c`, calls another setting routine with `state != 0`, and completes the settings operation. The initializer at `0x16f0ba` calls `0xc6404` and stores its result in the same state field.

`0xc6404` loads `log_stat` through `0x27c2c`. If that load succeeds, it returns the stored value. If it fails, it calls `0x252e8`: a nonzero result gives default state `0`; zero gives default state `1` and writes `logEver=1`.

This paired read/write path supports calling `log_stat` a stored setting. It does not establish how the settings backend handles every power-loss boundary or whether every storage operation succeeds at runtime.

### Disable and lifecycle

Command 9 acts only when the current state is `2`. It calls helper `0x1d3f2c`, which passes `0` to the same state setter. Consequently, this command does not indiscriminately overwrite state `1`.

The lifecycle callback `0xc5a30` is registered at `0x16f0d0` using `0x9527c`. In its numeric `r1=1, r2=0` path, it checks for state `2`, compares a peer-associated identity using `0xc5d54`, and conditionally resets the state to zero before `0xc5db8` refreshes the owner-related state. Other callback conditions perform different logging cleanup.

The event names are not independently established in this package. **Do not translate this into “logging always resets on disconnect,” “Stop capture automatically undoes it,” or “this is a session-only flag.”** The stored setting and conditional owner checks require explicit lifecycle handling in any future probe implementation.

## 3. The current audio provider has a peer-dependent eligibility gate

The provider callback at `0xe00a4` computes, literally:

```text
boolean(r1_pointer) & byte_at_RAM_0x2000b393
```

Because the pointer is normalized to zero or one, only bit zero of that byte contributes to the result. This is the provider's eligibility callback, not an AACP transport send function.

### Initialized state

The RKOF DATA descriptor at file `0x26dc60` specifies virtual base `0x20000000`, file base `0x260000`, and initialized length `0xdc28`. Thus RAM `0x2000b393` maps to file `0x26b393`, which contains **`01`**. The verifier checks the segment metadata and mapping. This is the initialized image value, not a claim that the byte remains one during a phone session.

### Update from peer properties

The status callback at `0xa9b28`, on its success path, copies remote properties into RAM `0x201189b4`. In particular, input byte `+8` reaches global `+0x18`, and input bytes `+0xa..+0xd` reach global `+0x1a..+0x1d`. It then invokes `0xab090` with event/property identifier `0x80` and zero status.

The `0x80` branch at `0xab440` copies twenty-four bytes starting at that global's `+0x18` into the per-peer record at **RAM `0x20071968 + 0x98*index + 0x28`**. The record index/stride calculation is pinned at `0xab0b0..0xab0ce`.

At `0xab4a4..0xab4ba`, an already nonzero peer byte `+0x41` results in `1`. Otherwise, helper `0xa76dc` evaluates the copied structure at peer `+0x28`. The result is stored both in peer `+0x41` and in **the global byte at RAM `0x2000b393`**.

The helper accepts these exact pairs:

| Structure byte 0 | Little-endian halfword at `+2` | Result |
|---:|---:|---:|
| 1 | `0x004c` | 1 |
| 2 | `0x05ac` | 1 |
| Other combinations | Any other tested value | 0 |

The source-two path subtracts `0x05ac` and uses the zero-to-boolean helper `0x1ca1fc`. These numeric patterns are consistent with Apple Bluetooth/USB vendor identification, but this package does not finish the remote Device-ID/SDP parser chain. It does not prove that a particular host profile, advertised host-feature mask, or model name changes these fields.

There are two important practical limits. First, the provider reads a **global** byte while this update originates in a **per-peer** record; this pass does not prove which peer's result is current during every multipoint situation. Second, reset of the cached positive classification is not traced here. A fresh connection's result cannot be inferred from the initialized byte alone.

## 4. Normal outgoing debug traffic has its own connection gates

For selector `0x400`, wrapper `0x97530` can use the direct path at `0x9757c..0x97580`, then call `0x97694`. That sender:

- Requires `0x957f8` to return true. That helper extracts bit 4 of the per-peer channel bitmap returned by `0xaafbc`; a missing peer returns zero.
- Uses routing tag `0x11` for selector `0x400`.
- Has an additional state/flag guard involving RAM `0x201145ec+0x14` and bit 2 of RAM `0x20114088+0x1f`.
- Calls shared AACP serializer `0x7a40c` on the permitted path.

These are real compiled send conditions. They do not prove that the current AWD/MTIC audio metric calls this debug sender, nor that state `2` is sufficient to generate any particular record. The current provider's export route remains a separate chain of evidence.

## 5. Bounded negative: control ID `0x09` is not this activation path

Some public protocol descriptions label control ID `0x09` as “Debug Get Data.” In this specific image, the **AACP opcode `0x09`** parser invokes callback-table offset `+0x20`, installed as `0xe2d4c`. That callback schedules `0x9640c`.

`0x9640c` subtracts one from the control ID and dispatches through the halfword table at `0x9643c`. For **control ID 9**, entry index 8 at file `0x9644c` is `0x060a`, giving target:

```text
0x9643c + 2 * 0x060a = 0x97050
```

`0x97050` is the default return path. The verifier independently checks both the AACP-opcode table entry and this control-ID table entry. This is a bounded negative for the installed 9B47 handler, not a claim that every Apple firmware generation lacks such a command.

## Remaining boundary

The six-byte logger commands, their stored state, and the audio provider's numeric peer gate are now established independently. What is **not** established here is a supported Android request that turns the current AWD/MTIC audio-quality metric into an accessible packet stream. That requires the complete producer-to-export transport path and actual runtime observation of the relevant peer classification, manager eligibility, and host policy. The ordinary logging command must not be presented as a proven solution to that separate problem.
