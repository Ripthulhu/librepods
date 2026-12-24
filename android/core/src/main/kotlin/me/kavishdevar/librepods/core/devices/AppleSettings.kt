package me.kavishdevar.librepods.core.devices

import androidx.annotation.IntRange
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemCameraAction
import me.kavishdevar.librepods.core.data.StemSwipeAction
import kotlin.time.Duration
import kotlin.time.Duration.Companion.milliseconds

@Serializable
data class AppleSettings(
    // Legacy routing choices are retained for saved settings; wear/proximity cannot claim audio.
    val disconnectWhenNotWearing: Boolean = true, // disconnect_when_not_wearing

    val earDetectionEnabled: Boolean = true,

    // Host playback automation is independent of the accessory's ear-detection configuration.
    val hostAutoPause: Boolean = true,
    val nativeGameModeEnabled: Boolean = false,
    val nativeGameReceiverTargetMs: Int? = null,
    val nativeGameAdaptiveBuffer: Boolean = false,
    val experimentalHearingCapability: Boolean = false,
    @SerialName("experimentalMacSourceAnnouncement") private val legacyMacSource: Boolean? = null,
    val sourceIdentity: SourceIdentity = when (legacyMacSource) {
        true -> SourceIdentity.MAC
        false -> SourceIdentity.OFF
        null -> SourceIdentity.IPHONE
    },
    val automaticStemDiscovery: Boolean = false,
    val savedUnconfirmedChoices: Map<String, String> = emptyMap(),

    val cacheDisconnectedComponentBattery: Boolean = true,

    val allowOffChoice: Boolean? = null,

    val headGesturesEnabled: Boolean = true, // head_gestures_enabled
    val headGesturesVerticalOffset: Int = 30,
    val headGesturesHorizontalOffset: Int = 28,
    val headTrackingInterval: Duration = 40.milliseconds,
    // Old saved values were never sent to the accessory; keep captured defaults until explicitly changed.
    val headTrackingIntervalConfigured: Boolean = false,

    val leftLongPressAction: StemAction = StemAction.CYCLE_NOISE_CONTROL_MODES, // left_long_press_action
    val rightLongPressAction: StemAction = StemAction.CYCLE_NOISE_CONTROL_MODES, // right_long_press_action

    val leftSinglePressAction: StemAction = StemAction.NATIVE,
    val rightSinglePressAction: StemAction = StemAction.NATIVE,
    val leftDoublePressAction: StemAction = StemAction.NATIVE,
    val rightDoublePressAction: StemAction = StemAction.NATIVE,
    val leftTriplePressAction: StemAction = StemAction.NATIVE,
    val rightTriplePressAction: StemAction = StemAction.NATIVE,
    val cameraAction: StemCameraAction = StemCameraAction.OFF,
    val cameraPackage: String? = null,

    val showIslandPopup: Boolean = true, // show_island_popup
    val showBottomSheetPopup: Boolean = true, // show_bottom_sheet_popup

    val takeoverWhenDisconnected: Boolean = true, // takeover_when_disconnected
    val takeoverWhenIdle: Boolean = true, // takeover_when_idle
    val takeoverWhenMusic: Boolean = true, // takeover_when_music
    val takeoverWhenCall: Boolean = true, // takeover_when_call

    val takeoverWhenRingingCall: Boolean = true, // takeover_when_ringing_call
    val takeoverWhenMediaStart: Boolean = true, // takeover_when_media_start

    val conversationAwarenessPauseMusicEnabled: Boolean = false, // conversation_awareness_pause_music
    val relativeConversationAwarenessVolumeEnabled: Boolean = true, // relative_conversation_awareness_volume

    val conversationAwarenessVolume: Float = 43f,
    val conversationAwarenessReducedVolume: Float = 20f,

    val hrmAlertEnabled: Boolean = false,
    @IntRange(from = 120, to = 200) val hrmAlertThreshold: Int = 150,

    val stemAppRules: Map<String, StemAppRule> = emptyMap(),
    val stemSwipeAction: StemSwipeAction = StemSwipeAction.VOLUME,
    // Local Find preference. A zero deadline is armed for the first matched setup advertisement.
    val caseSearchEnabled: Boolean = false,
    val caseSearchUntilMs: Long = 0L,
    // Elapsed time survives service restarts on the same boot. Older rows use the wall deadline once.
    val caseSearchBoot: Long? = null,
    val caseSearchElapsedUntilMs: Long = 0L,
    val caseSearchLidOpen: Boolean? = null,
): DeviceSettings {
    // Old CBOR rows usually omitted false. Once decoded, retain just the resolved choice.
    fun withoutLegacySourceFlag(): AppleSettings =
        if (legacyMacSource == null) this else copy(legacyMacSource = null)
}
