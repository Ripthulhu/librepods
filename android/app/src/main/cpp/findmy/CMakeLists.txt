# SPDX-License-Identifier: GPL-3.0-or-later
# Build the Rust archive with Cargo. Let the regular Android NDK toolchain link JNI.
set(triple_arm64-v8a aarch64-linux-android)
set(triple_armeabi-v7a armv7-linux-androideabi)
set(triple_x86 i686-linux-android)
set(triple_x86_64 x86_64-linux-android)
set(triple "${triple_${ANDROID_ABI}}")
if(NOT triple)
    message(FATAL_ERROR "No Rust Android target for ${ANDROID_ABI}")
endif()
find_program(RUSTUP rustup HINTS "$ENV{CARGO_HOME}/bin" "$ENV{USERPROFILE}/.cargo/bin"
    "$ENV{HOME}/.cargo/bin" NO_CMAKE_FIND_ROOT_PATH REQUIRED)

get_filename_component(reader "${CMAKE_CURRENT_SOURCE_DIR}/../../../../../tools/findmy-registration" ABSOLUTE)
include("${reader}/prepare.cmake")
file(GLOB_RECURSE sources CONFIGURE_DEPENDS "${reader}/src/*.rs")
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${schema_files})

# Cargo serializes concurrent ABI builds and reuses their host-side build tools.
set(output "${reader}/target/android")
set(archive "${output}/${triple}/release/liblibrepods_findmy_report.a")
add_custom_command(OUTPUT "${archive}"
    COMMAND "${CMAKE_COMMAND}" -E env "PROTOC=${host_protoc}"
        "${RUSTUP}" run 1.95.0 cargo build --lib --locked --release --target "${triple}" --target-dir "${output}"
    WORKING_DIRECTORY "${reader}"
    DEPENDS ${sources} ${schema_files} "${reader}/Cargo.toml" "${reader}/Cargo.lock"
        "${reader}/prepare.cmake" "${host_protoc}"
    COMMENT "Building private Find My reader for ${triple}"
    VERBATIM)
add_custom_target(findmy_rust DEPENDS "${archive}")
add_library(lp_findmy SHARED bridge.cpp)
add_dependencies(lp_findmy findmy_rust)
target_link_options(lp_findmy PRIVATE -Wl,--exclude-libs,ALL -Wl,--gc-sections -Wl,-z,max-page-size=16384)
target_link_libraries(lp_findmy PRIVATE "${archive}" android log dl m)
