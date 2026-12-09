# Existing LibrePods configuration path

Repository commit: `bc556f1111cf98b838dd7d57e4605353ce15517e`.

These excerpts document existing code. No helper, setting change, Bluetooth restart, or device command was executed.

## android/app/src/main/cpp/fluoride_hooks.h

Lines 43–63:

```
typedef struct t_sdp_di_record {
    uint16_t vendor;
    uint16_t vendor_id_source;
    uint16_t product;
    uint16_t version;
    bool primary_record;
    char client_executable_url[400];
    char service_description[400];
    char documentation_url[400];
} tSDP_DI_RECORD;

inline tBTA_STATUS setLocalDiRecord(tSDP_DI_RECORD* record, uint32_t* handle, bool enabled,
                                  tBTA_STATUS (*original)(tSDP_DI_RECORD*, uint32_t*)) {
    if (!original) return BTA_FAILURE;
    if (enabled && record) {
        record->vendor = 0x004C;
        record->vendor_id_source = 0x0001;
    }
    return original(record, handle);
}
```

## android/app/src/main/cpp/fluoride_hooks.cpp

Lines 37–42:

```
#include "eld/pixel17_runtime.h"
#include <time.h>

static std::atomic<bool> enableSdpHook(false);

static HookFunType hook_func = nullptr;
```

Lines 57–66:

```

tBTA_STATUS fake_BTA_DmSetLocalDiRecord(tSDP_DI_RECORD *p_device_info, uint32_t *p_handle) {

    LOGD("fake_BTA_DmSetLocalDiRecord called");

    const auto status = setLocalDiRecord(p_device_info, p_handle,
                                        enableSdpHook.load(std::memory_order_relaxed),
                                        original_BTA_DmSetLocalDiRecord);
    LOGD("fake_BTA_DmSetLocalDiRecord: returning status %d", status);
    return status;
```

Lines 156–161:

```

    if (sdp_offset) {
        void *target = reinterpret_cast<void *>(base + sdp_offset);
        hook_func(target, (void *) fake_BTA_DmSetLocalDiRecord,
                  (void **) &original_BTA_DmSetLocalDiRecord);
        LOGI("hooked sdp");
```

Lines 169–178:

```
    eld::runtime_library_loaded(name, handle);
    LOGD("on_library_loaded called with name: %s", name);

    const int apiLevel = android_get_device_api_level();
    if (!useLegacyBluetoothIdentityHooks(apiLevel)) {
        if (strstr(name, "libbluetooth_jni.so") || strstr(name, "libbluetooth_qti.so"))
            LOGI("Legacy SDP/FCR hooks disabled for SDK %d; keeping platform Bluetooth handling", apiLevel);
        return;
    }
```

Lines 206–211:

```
extern "C" JNIEXPORT void JNICALL
Java_me_kavishdevar_librepods_utils_NativeBridge_setSdpHook(JNIEnv *, jobject,
                                                            jboolean enable) {
    LOGD("setSdpHook called with enable: %d", enable);
    enableSdpHook.store(enable, std::memory_order_relaxed);
```

## android/app/src/main/cpp/identity_hook_policy.h

Lines 1–8:

```
// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

// The old SDP/FCR detours do not have a verified Android 17 ABI.
constexpr bool useLegacyBluetoothIdentityHooks(int apiLevel) {
    return apiLevel > 0 && apiLevel < 37;
}
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/utils/KotlinModule.kt

Lines 171–182:

```
                    if (!loaded) {
                        log(Log.ERROR, TAG, "Could not load $soName from base or splits")
                        return
                    }

                    val remotePrefValue = getRemotePreferences("me.kavishdevar.librepods").getBoolean("vendor_id_hook", false)
                    log(Log.INFO, TAG, "sdp hook enabled (remote pref): $remotePrefValue")
                    NativeBridge.setSdpHook(remotePrefValue)
                    log(Log.INFO, TAG, "Native library loaded successfully")

                    // A codec failure must not undo the independent, existing identity hook.
                    installEldCodecBridge(param.defaultClassLoader,
```

## android/app/src/main/kotlin/me/kavishdevar/librepods/utils/BluetoothIdentitySettings.kt

Lines 111–129:

```
object BluetoothIdentitySettings {
    val usesNativeProperties: Boolean get() = Build.VERSION.SDK_INT >= 37
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    @Volatile private var preferences: SharedPreferences? = null
    private val controller by lazy {
        IdentityPreferenceController(usesNativeProperties,
            initialEnabled = preferences?.getBoolean("last-enabled", false) ?: false,
            readLegacy = { XposedServiceHolder.service?.getRemotePreferences("me.kavishdevar.librepods")
                ?.getBoolean("vendor_id_hook", false) },
            writeLegacy = { enabled ->
                XposedServiceHolder.service?.getRemotePreferences("me.kavishdevar.librepods")?.let { prefs ->
                    prefs.edit().putBoolean("vendor_id_hook", enabled).commit() &&
                        prefs.getBoolean("vendor_id_hook", !enabled) == enabled
                } == true
            },
            rootWasApproved = { preferences?.getBoolean("root-approved", false) == true },
            rememberApproval = { enabled -> preferences?.edit()?.putBoolean("root-approved", true)
                ?.putBoolean("last-enabled", enabled)?.commit(); Unit },
            root = ::runRootAction)
```

Lines 142–151:

```

    private suspend fun runRootAction(action: IdentityAction): IdentityHelperStatus? = runInterruptible(Dispatchers.IO) {
        // Commands are fixed literals; no device, setting value or user text becomes shell code.
        val command = when (action) {
            IdentityAction.STATUS -> "exec /system/bin/sh /data/adb/modules/librepods_bluetooth_identity/identity.sh status --stdin-lease"
            IdentityAction.ENABLE -> "exec /system/bin/sh /data/adb/modules/librepods_bluetooth_identity/identity.sh enable --stdin-lease"
            IdentityAction.DISABLE -> "exec /system/bin/sh /data/adb/modules/librepods_bluetooth_identity/identity.sh disable --stdin-lease"
        }
        val process = ProcessBuilder("su", "-c", command).redirectErrorStream(true).start()
        val captured = ByteArrayOutputStream()
```

## android/tools/bluetooth-identity-module/identity.sh

Lines 7–8:

```
VENDOR=bluetooth.device_id.vendor_id
SOURCE=bluetooth.device_id.vendor_id_source
```

Lines 151–157:

```
active() { matches_number "$(getprop "$VENDOR")" 76 4c && matches_number "$(getprop "$SOURCE")" 1 1; }
status() {
    printf 'version=1\n'
    if intent; then printf 'configured=1\n'; else printf 'configured=0\n'; fi
    if active; then printf 'active=1\n'; else printf 'active=0\n'; fi
}
if [ "$ACTION" = status ]; then status; exit 0; fi
```

Lines 161–167:

```
ROLLBACK=1
if [ "$ACTION" = enable ] || [ "$ACTION" = boot ]; then
    if ! intent || [ "$(cat "$BASELINE/boot" 2>/dev/null)" != "$BOOT" ]; then
        snapshot "$STATE_DIR/baseline.new" || exit 1
        clear_snapshot "$BASELINE" && mv "$STATE_DIR/baseline.new" "$BASELINE" || exit 1
    fi
    setprop "$VENDOR" 76 && setprop "$SOURCE" 1 && active && save_intent 1 || exit 1
```

## android/tools/bluetooth-identity-module/README.md

Lines 1–17:

```
# Native Bluetooth identity for Android 17

This KernelSU/Magisk module uses Android's supported Device ID properties.
It sets only `bluetooth.device_id.vendor_id=76` and
`bluetooth.device_id.vendor_id_source=1`. Android registers the SDP record.
Product, version, controller identity, codec settings and firmware are untouched.
There are no Bluetooth binary offsets or whole-image hash gates.

Install the ZIP in the root manager, then use LibrePods' existing **Act as an
Apple device** switch. Its initial opt-in is off. Grant root access to LibrePods
when explicitly changing the switch. A Bluetooth restart is needed to register
the new SDP identity; the app does not restart Bluetooth automatically.
Older Android versions retain the Xposed backend.

The helper stores the original two properties, including whether each was
absent. It records a fresh baseline before applying an enabled profile on each
boot, so disabling after an OTA restores that boot's defaults. It verifies writes
```

## android/app/src/main/res/values/strings.xml

Lines 163–163:

```
    <string name="act_as_an_apple_device">Act as an Apple device</string>
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/HostIdentity.kt

Lines 1–6:

```
package me.kavishdevar.librepods.core.bluetooth.aacp

internal fun sourceFeatureCapabilitiesPayload(hearing: Boolean): ByteArray =
    byteArrayOf(0xd7.toByte(), if (hearing) 2 else 0, 0, 0, 0, 0, 0, 0)

internal fun macSourceAnnouncementPayload(): ByteArray = byteArrayOf(2, 0, 1, 0, 0x10)
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/AACPManager.kt

Lines 319–328:

```
        if (ownsAudioSocket(expected)) {
            Log.i(TAG, "initializing connection hearingSupport=${settings.experimentalHearingCapability} " +
                "macSource=${settings.experimentalMacSourceAnnouncement}")

            if (!connectService4(expected)) return false
            delay(200.milliseconds)
            if (!sendSourceFeatureCapabilities(expected, settings.experimentalHearingCapability)) return false
            if (settings.experimentalMacSourceAnnouncement && !sendPacket(AACPPacket.createUnknownPacket(
                    MessageOpcode.DEVICE_INFO, macSourceAnnouncementPayload()), expected)) return false
            delay(200.milliseconds)
```

## android/core/src/main/kotlin/me/kavishdevar/librepods/core/bluetooth/aacp/types/Opcodes.kt

Lines 47–50:

```
    CASE_INFO_REQUEST(0x22),
    CASE_INFO(0x23),
    DEVICE_INFO(0x24),
    CERTIFICATES_REQUEST(0x26),
```

