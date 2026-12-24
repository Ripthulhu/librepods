# Find My registration reader

The private Android build links the [rustpush CloudKit schema](https://github.com/OpenBubbles/rustpush/tree/b3c96c23e1aae78d1229ebaccb12027624f1eaff/cloudkit-proto)
and this Rust library into LibrePods. No companion app, shared signing
certificate or cross-app account access is needed. The reader compares
existing AirPods Pro 3 metadata. The separate [owner client](client/src/lib.rs)
requires a platform with trusted Apple Account access. The current APK
can compare saved data. It cannot retrieve live records or enroll accessories.

## Build the private reader

Run these commands from `android/` with the usual Android build tools and
`rustup` available.

```sh
rustup toolchain install 1.95.0 --profile minimal
rustup target add --toolchain 1.95.0 aarch64-linux-android armv7-linux-androideabi i686-linux-android x86_64-linux-android
./gradlew -PlibrePodsFindMyRust=true :app:assembleDebug
```

[prepare.cmake](prepare.cmake) downloads four source files at the pinned
revision and verifies each SHA-256 digest. On Windows and x86-64 Linux it
can obtain a pinned host protobuf compiler. Set `PROTOC` to an existing
host executable on other platforms. Cargo uses [Cargo.lock](Cargo.lock).
The first build needs network access to populate those caches.

The normal APK keeps the JSON reader and builds without Rust. Keep the
native variant private pending review of the [upstream license](https://github.com/OpenBubbles/rustpush/tree/b3c96c23e1aae78d1229ebaccb12027624f1eaff).

## Apple Account and CloudKit

**Find AirPods on iCloud.com** opens Apple’s Find Devices in the browser.
LibrePods receives no account data or registration result from that page.

A developer account and a LibrePods CloudKit container are unnecessary
for the owner-client path. [Apple’s web service tokens](https://developer.apple.com/documentation/cloudkit/obtaining-an-api-token-for-an-icloud-container)
are scoped to the developer’s container. A successful read there says
nothing about access to Find My.

[The optional native client](client/src/lib.rs) uses rustpush’s own
[Apple Account and CloudKit services](https://github.com/OpenBubbles/rustpush/blob/a7fab473e7a33325a760635285db2860de8e1cb0/src/auth.rs).
It starts **after** interactive Apple Account sign-in. It rejects pending
verification, extra consent and incomplete sign-in, and requests service
authorization from the signed-in client. That step alone cannot read
the protected accessory records.

The [Find My item client](https://github.com/OpenBubbles/rustpush/blob/a7fab473e7a33325a760635285db2860de8e1cb0/src/findmy.rs#L807-L856)
also requires an authorized device context, push services and iCloud
Keychain access. The public checkout references activation assets it
doesn’t supply. Its optional macOS validation dependency is [a development stub](https://github.com/OpenBubbles/OpenAbsinthe-Stub).
The adapter disables that default feature. LibrePods has no standalone
Pixel provider for those prerequisites or for interactive Apple Account
sign-in. No password, second factor or account archive passes through JNI.

### In-process integration

The separate [client crate](client/Cargo.toml) targets rustpush
[`a7fab473`](https://github.com/OpenBubbles/rustpush/tree/a7fab473e7a33325a760635285db2860de8e1cb0)
and its matching public submodules. Build it in a separate tree with
that checkout at `rustpush/` alongside `src/` and `client/`, so the reader
and client share one schema crate. Keep the pinned schema-only Android
cache separate. The client crate is excluded from both APKs built here.

1. An authorized platform integration finishes the user’s interactive
   sign-in and passes the resulting account to `Owner::after_login`.
   Use its `cloud()` for the same account’s trusted item client.
2. In the native library containing the Android reader, call `Owner::bind`
   on a running multi-thread Tokio runtime. Keep the binding with that
   login. Drop it on logout. Notify `RustpushRecords.ownerChanged()` on
   attach, replacement and sign-out.
3. **Compare with Find My** appears only while a binding exists and the
   connected Pro 3 reports all three serials. An explicit tap initiates
   a fresh comparison. A sign-out, account replacement, primary change
   or disconnect retires the result. Cancel dismisses an outstanding
   result. An already submitted request can still finish.

The client opens the item container through rustpush and requires
existing access to the private zone. It skips general item sync and
never sets up a missing zone or initiates a Keychain sync. Missing
protected access fails the comparison. A completed read with no unique
matching group cannot establish that the AirPods are unregistered.

## Compare a report

Open **Debug → Audio diagnostics** with AirPods Pro 3 connected. Select
**Find My** if recording is on, then **Compare saved report**.
[Result meanings](../../../docs/protocol/find-my.md#compare-an-existing-registration)
are the same for both formats. Keep reports private. They contain serial
numbers and record identifiers.

* All builds accept a `librepods.findmy.v1` JSON report. The
  [example](../../app/src/test/resources/findmy/owner.json) is synthetic.
* Private builds also accept a decoded metadata snapshot served as
  `application/x-protobuf`. [The native reader](src/android.rs) requires
  a finished `RetrieveChangesResponse` containing one `BeaconGroup` and
  up to three `MasterBeaconRecord` rows, with matching identifiers.
  It rejects unfinished pages, deltas, sharing data, keys and unrelated
  record fields. Each input is limited to 8 KiB. Do not select an account
  archive or an encrypted database.

## Record sources

An authorized owner client can call [live_owner_report](src/live.rs)
with its own private-zone reader and field decoder. That library routine
starts a fresh read, applies deletions and discards incomplete results.
Only one group matching all three distinct serials can return a report.
Each explicit role must agree with the connected pair. A locked or
incomplete entry without a role can show a warning for its serial.
It cannot establish a match or cause a member lookup.
The display list from the [upstream sync loop](https://github.com/OpenBubbles/rustpush/blob/b3c96c23e1aae78d1229ebaccb12027624f1eaff/src/findmy.rs#L872-L957)
lacks the links needed to reconstruct a group.

For an already decoded view, [from_owner_records](src/lib.rs) accepts
the owner zone, group and members. The relevant fields are `beaconMap`,
optional `isFMNEnabled` and the members’ independent `groupIdentifier`
values. Use `owner_report` for a lookup against the same in-memory view.
Never infer a member’s backlink from its place in the group.

## Format assumptions

On iOS 24A446 the group decoder reads a Swift dictionary encoded by Foundation JSON. Its custom key is a serial number backed by Data. [Swift's dictionary encoding](https://github.com/swiftlang/swift-evolution/blob/main/proposals/0320-codingkeyrepresentable.md) explains the alternating key and value layout. The adapter only accepts the observed Pro 3 layout. A different format can fail comparison even when an accessory works.

* Serial keys use `rawValue` with standard base64. Only trailing zero padding is removed. The adapter accepts 1–20 ASCII alphanumeric bytes, preserving case.
* A paired value starts with `p` and the member UUID. A complete numeric suffix has positive pairing time, part ID and transport. Unpaired values use `u` and can supply the last two numbers. Locked values use `l` alone. Optional address and data fields stay out of the report.
* Missing positions in short numeric suffixes are ambiguous. A paired entry without a definite role becomes unknown. A matching serial alone can place a warning but can never confirm pairing. The phone recognizes 0 and 1 as the left and right buds and 2 as the case. The expected transports are Classic, Classic and Low Energy.
* This is a conservative reading of saved firmware code. The tests use synthetic records.

## Regression tests

After preparing the pinned schema, run `cargo test --locked` in this
directory with `protoc` available. From `android/`, run
`./gradlew :app:testDebugUnitTest --tests '*FindMy*'`.
These tests use simulated responses and synthetic records. They require
no account, Bluetooth connection or access to a live container.

The client crate’s separate `cargo test --lib` checks how the adapter
handles upstream sign-in states. An offline build check of the public
source used inert stand-ins for missing compile-time assets. That check
establishes type compatibility only. It cannot validate device trust,
Apple Account authorization, the live record format or hardware behavior.
