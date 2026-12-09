# The audio-provider peer gate comes from Device ID SDP

Date: 2026-12-09. Static analysis of AirPods Pro 3 9B47 RKOF and existing LibrePods code at commit `bc556f1111cf98b838dd7d57e4605353ce15517e`.

## Result

The source/vendor check previously traced to the audio-provider gate is fed by **remote Bluetooth Device Identification SDP**, service UUID `0x1200`. The firmware requests attribute `0x0201` for the vendor and `0x0205` for the vendor ID source, parses the reply, and carries those fields through its peer-properties callback to the predicate at `0xa76dc`.

LibrePods already has a configuration path that supplies one accepted pair: **“Act as an Apple device”**, which publishes source `1`, vendor `0x004c`. The pre-Android-17 path modifies the local SDP record through its existing Xposed/native hook. The Android 17 path sets the platform Device ID properties through the existing root helper. This is a match between existing code and the firmware predicate; it is not a new experimental activation packet.

**This establishes how one producer gate can become true. It does not establish that enabling that setting is necessary in every current state, or that identity alone makes an MTIC asset appear.** The initialized global gate is already `1`, and the examined update can retain a cached positive peer classification. No current phone setting, registered SDP record, AirPods RAM byte, or asset export was observed in this pass.

## Image and repository identity

| Source | Identity |
|---|---|
| RKOF | 2,546,848 bytes; SHA-256 `576004812545fab41dfe354e5fa24f9196e2bd751102c84ccb2b0d8e595d77dd` |
| LibrePods source | Commit `bc556f1111cf98b838dd7d57e4605353ce15517e`; exact hashes for 11 source files in `proof-spec.json` |
| Address convention | RKOF file offsets equal the mapped code addresses used here; RAM globals are labelled separately |

## Bounded producer-to-gate chain

| Stage | Concrete evidence |
|---|---|
| Installed discovery objects | `0x180fd0`–`0x181000` installs provider RAM `0x201160b0`, vtable `0x2431c8`, in manager RAM `0x200cf118` at `+0x2c`. The manager descriptor `0x234814` points to state/action tables and dispatcher `0xf457c`. Action zero calls provider slot `+8`, `0xe8720`, which registers callback table `0x2329dc` in RAM `0x20116204`. |
| Request selection | `0xabb2c` iterates enabled property indices through provider slot `+0x14` (`0xe87c0`). Property index zero maps to SDP class two via `0x2329e8`. The request branch is `0xe887e`. |
| Requested service and attributes | `0xe887e` builds UUID `0x11fc + 4 = 0x1200`, supplies the attribute table at `0x22e3bc`, and registers response callback `0x7eb40` while calling `0x6c8b4`. The attributes are `0201`, `0202`, `0203`, `0205`, `A000`, `A001`, `AFFF`. On the examined `0x330` fallback it retries the first four standard fields. Successful submission records class two at RAM `0x20116204+0x10`, `0xe89c2`. |
| Wire field to native field | The class-two branch of `0x7eb40` allocates a 24-byte result. Attribute `0x0201` reaches `0x7ec4e`, storing its value as a halfword at native `+2`. Attribute `0x0205` reaches `0x7ec76`, storing its value as a byte at native `+0`. The source is therefore the Device ID vendor source, not a local guess based on a product number. |
| Response adapter | `0x7ecf8` invokes callback-table slot `+8`, `0xe8b14`. The class map at `0x2329fc` maps class two to property type zero. At `0xe8bc2` the source goes to event `+0x10`; vendor/product goes to event `+0x12`. The adapter posts event `0x10b`, property type zero. |
| Manager consumes that event | The active-object dispatcher uses the event low byte (`0x807d4`). State five's transition 13 in table `0x2347cc` is `[action 7, event 0x0b, next-state 0xff]`. Action seven resolves to `0xf46c2`; property type zero copies 24 bytes from event `+0x10` into manager `+0x80` at `0xf46ec`. This is a compiled route in the applicable state, not a claim that every connection has reached that state. |
| Completed peer-properties callback | Default callback `0xa9b28` is installed in manager `+0x54` at `0x9a05a`, selected when a request has no explicit callback, and carried through the pending queue into manager `+0x68`. Completion at `0xf45c4` passes manager `+0x78` as the properties result. Therefore the just-copied source and vendor appear at result `+8` and `+0x0a`. |
| Per-peer copy | The successful callback copies source to RAM `0x201189b4+0x18`, vendor/product to `+0x1a`, then dispatches property event `0x80` to `0xab090`. The `0xab440` branch copies 24 bytes from that global `+0x18` to the selected peer record `+0x28`. Peer records have base RAM `0x20071968`, stride `0x98`. |
| Predicate and provider | At `0xab4a4` the peer's `+0x41` byte is read; a nonzero cached value skips reevaluation and yields `1`. Otherwise `0xa76dc` reads source at peer-property `+0` and vendor at `+2`. The result is stored in peer `+0x41` and RAM `0x2000b37c+0x17 = 0x2000b393`. Audio-provider method `0xe00a4` returns this byte AND the Boolean value of its pointer argument. |

The accepted numerical pairs are:

| Vendor ID source | Vendor | Predicate |
|---|---:|---|
| `1` | `0x004c` | True |
| `2` | `0x05ac` | True |
| Other combinations | Any | False on this predicate |

The standard meaning of the UUID/attribute/source numbers is independently confirmed by [AOSP's SDP definitions at a pinned revision](https://android.googlesource.com/platform/system/bt/+/1f118853c585488577a1d929014973a6a9a04064/stack/include/sdpdefs.h): UUID `0x1200` is Device Identification; source `1` is the Bluetooth SIG namespace and source `2` is the USB-IF namespace. The firmware-to-field mapping above is separately established from RKOF bytes, rather than inferred from the familiar vendor constants.

## Existing LibrePods configuration path

The following is a source review, not a record of changing the user's phone. Exact excerpts and hashes are included in [app-source-excerpts.md](app-source-excerpts.md) and [proof-spec.json](proof-spec.json).

| Platform path | Existing behavior and practical boundary |
|---|---|
| SDK below 37 | `identity_hook_policy.h` enables the legacy path for positive API levels below 37. `fluoride_hooks.cpp` hooks `BTA_DmSetLocalDiRecord`; `setLocalDiRecord()` in `fluoride_hooks.h` changes `vendor` to `0x004c` and `vendor_id_source` to `1` when enabled, then calls the original registration function. The native atomic starts false. `KotlinModule.kt` reads `vendor_id_hook` with default false and passes it to `NativeBridge.setSdpHook()`. The hook must actually be loaded and active when Android registers its record. |
| SDK 37 and above | `BluetoothIdentitySettings.kt` chooses the native-properties backend. Its existing root helper sets only `bluetooth.device_id.vendor_id=76` and `bluetooth.device_id.vendor_id_source=1`. The helper's `active()` status checks property values; it does not inspect the remote over-the-air SDP response. The module README says Bluetooth must restart to register a changed identity, and the app does not restart Bluetooth automatically. |
| Existing UI | The resource label is “Act as an Apple device”. Its default preference/configuration is opt-in. The current user's value was not read. |

Consequently, a phone whose correctly registered SDP record supplies source `1` / vendor `0x004c`, and whose successful discovery result follows the traced update, supplies the exact inputs required by `0xa76dc`. No additional identity format needs to be invented for this check.

This is separate from the optional AACP `0x24` `DEVICE_INFO` source announcement in `AACPManager.kt`. Its helper constructs the five bytes `02 00 01 00 10`. **The positive producer traced here is the SDP response and its native callback.** This pass does not claim an exhaustive absence of other writers or indirect effects of AACP identity messages.

## Cache, lifecycle, and remaining boundaries

- The initialized RAM gate byte is `1`. RKOF's own `__DATA` descriptor maps it to file `0x26b393`; this is verified, rather than assumed to be zero-initialized memory.
- After the calls preceding `0xab4a4`, a positive peer `+0x41` byte bypasses the new numerical check. This proves positive caching at that point. Cache invalidation, disconnect behavior, and whether a particular reconnect reruns SDP were not traced here.
- The property record is per peer, but the audio-provider byte is global. The inspected update does not establish which peer owns the global value during multipoint operation. Do not equate it unconditionally with the current audio source.
- A matching identity makes this predicate true when evaluated. It does not prove the downstream metric manager is enabled, an export session exists, a snapshot has been generated, the asset scheduler is ready, or the phone implements UARP asset consumption.
- Existing logging commands `8`/`9` are not shown to be prerequisites for this Device ID path. This package neither sends them nor reinterprets them as MTIC activation.
- A read-only SDP/HCI capture can settle what identity Android actually registered and what the AirPods received. The existing switch value or property readback alone cannot settle that wire-level question. No new capture was made here.

## Reproduce the checks

From a workspace containing the original firmware and the pinned repository tree:

```sh
python peer-gate/verify_peer_gate.py \
  --rkof firmware-review/extracted/earbuds/FTAB/rkof.bin \
  --repo librepods-protocol-docs \
  --out peer-gate-check
```

`--repo` is optional: without it, the verifier checks the image, bounded code, branches, tables, semantic anchors, and the stored source-excerpt digests, but it does not assert that a current checkout matches. With it, it also verifies all 11 exact source files and their excerpts. `--out` must be outside this evidence directory. The supplied receipt passed 37 regions / 1,592 code bytes, 36 direct branches, 43 literal words, 13 data/branch tables, 23 semantic anchors, 18 excerpt digests, and 11 repository source files.

The verifier uses the Python standard library, has no network or Bluetooth operations, and does not execute the firmware or identity helper. No repository changes, APK builds, phone commands, configuration changes, or gate overrides were performed for this package.

Publication allowlist: `FINDINGS.md`, `bounded-proof.txt`, `proof-spec.json`, `app-source-excerpts.md`, `verify_peer_gate.py`, `verification.json`, `MANIFEST.json`. The Capstone extraction script is a scratch preparation aid and is not part of the frozen publication bundle.
