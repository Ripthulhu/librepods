/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.overlays

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Checkbox
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.Role
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LocalDesignSystem
import me.kavishdevar.librepods.presentation.icons.LocalIcons
import androidx.compose.ui.unit.dp

internal val quickSettingsOrder = listOf(QuickSetting.CONVERSATION_AWARENESS, QuickSetting.PERSONALIZED_VOLUME,
    QuickSetting.EAR_DETECTION, QuickSetting.GAME_MODE, QuickSetting.LOUD_SOUND_REDUCTION,
    QuickSetting.EN352_PROTECTION, QuickSetting.HEARING_AID, QuickSetting.MEDIA_ASSIST,
    QuickSetting.SPATIAL_AUDIO, QuickSetting.HEAD_TRACKING)

/** Presentation preferences only: these callbacks never change the AirPods settings. */
@Composable
internal fun QuickSettingsChoices(settings: List<QuickSetting>, hiddenSettings: Set<QuickSetting>,
    onVisibilityChanged: (QuickSetting, Boolean) -> Unit, modifier: Modifier = Modifier) {
    val foreground = MaterialTheme.colorScheme.onSurface
    Column(modifier.fillMaxWidth().clip(RoundedCornerShape(28.dp))
        .background(MaterialTheme.colorScheme.surfaceContainerHigh)) {
        settings.forEachIndexed { index, setting ->
            val visible = setting !in hiddenSettings
            Row(Modifier.fillMaxWidth().heightIn(min = 58.dp)
                .toggleable(visible, role = Role.Checkbox,
                    onValueChange = { onVisibilityChanged(setting, it) })
                .testTag("quick-setting-choice-${setting.name}")
                .padding(horizontal = 16.dp, vertical = 8.dp),
                verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Icon(quickSettingIcon(setting), null, Modifier.size(24.dp), tint = foreground)
                Text(stringResource(quickSettingLabel(setting)), Modifier.weight(1f),
                    style = MaterialTheme.typography.bodyMedium, color = foreground)
                if (LocalDesignSystem.current == DesignSystem.Material) {
                    Checkbox(checked = visible, onCheckedChange = null)
                } else {
                    Box(Modifier.size(26.dp).clip(CircleShape)
                        .then(if (visible) Modifier.background(MaterialTheme.colorScheme.primary)
                            else Modifier.border(1.5.dp, MaterialTheme.colorScheme.outline, CircleShape)),
                        contentAlignment = Alignment.Center) {
                        if (visible) Icon(LocalIcons.current.Check, null, Modifier.size(17.dp),
                            tint = MaterialTheme.colorScheme.onPrimary)
                    }
                }
            }
            if (index != settings.lastIndex) {
                HorizontalDivider(Modifier.padding(start = 52.dp, end = 16.dp),
                    color = MaterialTheme.colorScheme.outlineVariant)
            }
        }
    }
}

internal fun quickSettingLabel(setting: QuickSetting): Int = when (setting) {
    QuickSetting.CONVERSATION_AWARENESS -> R.string.conversation_awareness
    QuickSetting.EAR_DETECTION -> R.string.ear_detection
    QuickSetting.GAME_MODE -> R.string.native_game_mode
    QuickSetting.PERSONALIZED_VOLUME -> R.string.personalized_volume
    QuickSetting.LOUD_SOUND_REDUCTION -> R.string.loud_sound_reduction
    QuickSetting.EN352_PROTECTION -> R.string.ppe
    QuickSetting.HEARING_AID -> R.string.hearing_aid
    QuickSetting.MEDIA_ASSIST -> R.string.media_assist
    QuickSetting.SPATIAL_AUDIO -> R.string.quick_settings_spatial_audio
    QuickSetting.HEAD_TRACKING -> R.string.spatial_calibration_title
}

@Composable
internal fun quickSettingIcon(setting: QuickSetting): ImageVector = when (setting) {
    QuickSetting.CONVERSATION_AWARENESS -> QuickSettingIcons.Conversation
    QuickSetting.EAR_DETECTION -> QuickSettingIcons.Ear
    QuickSetting.GAME_MODE -> QuickSettingIcons.Game
    QuickSetting.PERSONALIZED_VOLUME -> LocalIcons.current.SpeakerMax
    QuickSetting.LOUD_SOUND_REDUCTION -> QuickSettingIcons.Protection
    QuickSetting.EN352_PROTECTION -> QuickSettingIcons.Protection
    QuickSetting.HEARING_AID -> QuickSettingIcons.Hearing
    QuickSetting.MEDIA_ASSIST -> LocalIcons.current.Headphones
    QuickSetting.SPATIAL_AUDIO -> QuickSettingIcons.SpatialAudio
    QuickSetting.HEAD_TRACKING -> QuickSettingIcons.HeadTracking
}
