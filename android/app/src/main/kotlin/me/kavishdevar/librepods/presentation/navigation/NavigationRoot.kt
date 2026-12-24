package me.kavishdevar.librepods.presentation.navigation

import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSerializable
import androidx.navigation3.runtime.NavBackStack
import kotlinx.serialization.serializer
import me.kavishdevar.librepods.core.bluetooth.MacAddress
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.core.devices.ConnectionState
import me.kavishdevar.librepods.core.devices.Device
import me.kavishdevar.librepods.bluetooth.DeviceSettingsRefreshResult
import me.kavishdevar.librepods.presentation.screens.apple.RefreshStemDiscovery

@Composable
fun rememberScreenNavBackStack(vararg elements: Screen): NavBackStack<Screen> {
    return rememberSerializable(serializer = serializer()) {
        NavBackStack(*elements)
    }
}

@Composable
fun NavigationRoot(
    showReleaseNotes: Boolean = false,
    updatesShown: () -> Unit = {},
    showOnboarding: Boolean = false,
    onboardingComplete: () -> Unit = {},
    devicesState: State<Map<MacAddress, Device<*, *, *>>>,
    refreshDeviceSettings: suspend (AppleDevice) -> DeviceSettingsRefreshResult,
    firmwareDevice: MacAddress? = null,
    firmwareOpened: () -> Unit = {},
    refreshStemDiscovery: RefreshStemDiscovery? = null,
) {
    val devices by devicesState

    val backStack = rememberScreenNavBackStack(if (showOnboarding) Screen.Onboarding else Screen.DeviceList)

    val connectedDevice = devices.values.firstOrNull { it.connectionState.collectAsState().value == ConnectionState.CONNECTED }

    val findSelection = remember(backStack.lastOrNull()) { mutableStateOf<AppleDevice?>(null) }
    AutoOpenConnectedDevice(backStack, connectedDevice?.macAddress, showOnboarding, firmwareDevice,
        finding = findSelection.value?.let { devices[it.macAddress] === it } == true)

    val firmwareTarget = firmwareDevice?.let { devices[it] as? AppleDevice }
    LaunchedEffect(showOnboarding, firmwareTarget) {
        if (showOnboarding || firmwareTarget == null) return@LaunchedEffect
        val destination = Screen.VersionInfo(firmwareTarget.macAddress)
        if (backStack.lastOrNull() != destination) {
            backStack.clear()
            backStack.add(Screen.DeviceList)
            backStack.add(Screen.AppleScreen(firmwareTarget.macAddress))
            backStack.add(destination)
        }
        firmwareOpened()
    }

    AppNavGraph(
        backStack = backStack,
        devicesState = devicesState,
        showReleaseNotes = showReleaseNotes,
        updatesShown = updatesShown,
        onboardingComplete = onboardingComplete,
        refreshDeviceSettings = refreshDeviceSettings,
        refreshStemDiscovery = refreshStemDiscovery,
        findSelection = findSelection,
    )
}

@Composable
internal fun AutoOpenConnectedDevice(backStack: NavBackStack<Screen>, address: MacAddress?,
                                    showOnboarding: Boolean, firmwareDevice: MacAddress?, finding: Boolean = false) {
    // Find consumes a connection edge. Dismissing its sheet must not replay that connection.
    LaunchedEffect(address, showOnboarding) {
        if (address == null) return@LaunchedEffect
        if (showOnboarding || firmwareDevice != null || finding) return@LaunchedEffect
        val target = Screen.AppleScreen(address)
        if (backStack.lastOrNull() == Screen.DeviceList && target !in backStack) backStack.add(target)
    }
}
