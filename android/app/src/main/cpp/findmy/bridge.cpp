// SPDX-License-Identifier: GPL-3.0-or-later
#include <jni.h>
#include <array>
#include <cstdint>
#include <cstddef>

extern "C" size_t lp_findmy_project(const uint8_t*, size_t, uint8_t*, size_t);
extern "C" int64_t lp_findmy_owner_generation();
extern "C" std::ptrdiff_t lp_findmy_read(int64_t, const uint8_t*, size_t, uint8_t*, size_t);

namespace {
struct Snapshot {
    std::array<uint8_t, 8192> bytes{};
    ~Snapshot() {
        // Keep the erasure even when link-time optimization is enabled.
        for (volatile uint8_t& value : bytes) value = 0;
    }
};

jbyteArray compare(JNIEnv* env, jbyteArray input, int64_t generation) {
    if (!input) return nullptr;
    const auto size = env->GetArrayLength(input);
    Snapshot view;
    if (size <= 0 || static_cast<size_t>(size) > view.bytes.size()) return nullptr;
    env->GetByteArrayRegion(input, 0, size, reinterpret_cast<jbyte*>(view.bytes.data()));
    if (env->ExceptionCheck()) return nullptr;
    Snapshot output;
    const auto length = generation > 0
        ? lp_findmy_read(generation, view.bytes.data(), size, output.bytes.data(), output.bytes.size())
        : static_cast<std::ptrdiff_t>(lp_findmy_project(view.bytes.data(), size, output.bytes.data(), output.bytes.size()));
    if (length < 0 || (!generation && !length) || static_cast<size_t>(length) > output.bytes.size()) return nullptr;
    auto result = env->NewByteArray(static_cast<jsize>(length));
    if (result) env->SetByteArrayRegion(result, 0, static_cast<jsize>(length),
            reinterpret_cast<const jbyte*>(output.bytes.data()));
    return result;
}
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_me_kavishdevar_librepods_presentation_screens_apple_RustpushRecords_project(
        JNIEnv* env, jobject, jbyteArray input) {
    return compare(env, input, 0);
}

extern "C" JNIEXPORT jlong JNICALL
Java_me_kavishdevar_librepods_presentation_screens_apple_RustpushRecords_ownerGeneration(
        JNIEnv*, jobject) {
    return lp_findmy_owner_generation();
}

extern "C" JNIEXPORT jbyteArray JNICALL
Java_me_kavishdevar_librepods_presentation_screens_apple_RustpushRecords_projectOwner(
        JNIEnv* env, jobject, jlong generation, jbyteArray input) {
    return generation > 0 ? compare(env, input, generation) : nullptr;
}
