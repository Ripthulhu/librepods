/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.annotation.StringRes
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.text.input.rememberTextFieldState
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.devices.AppleDevice
import me.kavishdevar.librepods.presentation.components.primitives.StyledInputField
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledListItem
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import me.kavishdevar.librepods.services.LibrePodsAccessibilityService

@Composable
fun StemAppRulesScreen(
    device: AppleDevice,
    navigateBack: (() -> Unit)?,
    navigateToAddApp: () -> Unit,
    navigateToAppRule: (String) -> Unit,
) {
    val settings by device.settings.collectAsState()
    val service by LibrePodsAccessibilityService.instance.collectAsState()
    val apps by rememberStemRuleApps(settings.stemAppRules.keys)
    var error by remember { mutableStateOf<Int?>(null) }
    val setup = rememberStemAccessibilitySetup { error = R.string.stem_accessibility_failed }
    StemAppRulesContent(apps, settings.stemAppRules.isNotEmpty() && apps.isEmpty(), service != null,
        error, navigateBack, navigateToAddApp, navigateToAppRule, setup)
}

@Composable
internal fun StemAppRulesContent(
    apps: List<StemRuleApp>, loading: Boolean, accessibilityAvailable: Boolean, @StringRes error: Int?,
    navigateBack: (() -> Unit)?, onAddApp: () -> Unit, onApp: (String) -> Unit, onAccessibility: () -> Unit,
) {
    StemRulesPage(stringResource(R.string.stem_app_rules_title), navigateBack) {
        StyledList {
            styledListItem(modifier = Modifier.testTag("stem-app-add"),
                contentText = stringResource(R.string.stem_app_rules_add), onClick = onAddApp)
        }
        if (apps.isNotEmpty()) StyledList(key = apps) {
            for (app in apps) styledListItem(modifier = Modifier.testTag("stem-rule-${app.packageName}"),
                contentText = app.label,
                supportingText = if (app.available) null else stringResource(R.string.stem_app_rules_app_missing),
                onClick = { onApp(app.packageName) })
        } else StemControlNote(if (loading) R.string.stem_app_rules_loading else R.string.stem_app_rules_empty)
        if (!accessibilityAvailable) StemAppAccessSetup(onAccessibility)
        StemRulesStatus(connected = true, writing = false, error = error)
        StemControlNote(R.string.stem_app_rules_scope)
    }
}

@Composable
fun StemAppPickerScreen(device: AppleDevice, navigateBack: (() -> Unit)?, onApp: (String) -> Unit) {
    val apps by rememberLauncherStemApps()
    val settings by device.settings.collectAsState()
    StemAppPickerContent(apps, settings.stemAppRules.keys, navigateBack, onApp)
}

@Composable
internal fun StemAppPickerContent(
    apps: List<StemRuleApp>?, configuredPackages: Set<String>, navigateBack: (() -> Unit)?, onApp: (String) -> Unit,
) {
    val search = rememberTextFieldState()
    val focus = remember { FocusRequester() }
    val query = search.text.toString().trim()
    val filtered = apps.orEmpty().filter { it.label.contains(query, ignoreCase = true) }
    StyledScaffold(title = stringResource(R.string.stem_app_rules_choose), navigateBack = navigateBack) { top, bottom ->
        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer).imePadding()
            .padding(horizontal = 16.dp).padding(top = top + 8.dp, bottom = bottom + 16.dp),
            verticalArrangement = Arrangement.spacedBy(16.dp)) {
            StyledInputField(search, focus, placeholder = stringResource(R.string.stem_app_rules_search),
                modifier = Modifier.testTag("stem-app-search"))
            if (apps == null) StemControlNote(R.string.stem_app_rules_loading)
            else if (filtered.isEmpty()) StemControlNote(R.string.stem_app_rules_no_results)
            LazyColumn(Modifier.weight(1f)) {
                itemsIndexed(filtered, key = { _, app -> app.packageName }) { index, app ->
                    StyledListItem(modifier = Modifier.testTag("stem-app-choice-${app.packageName}"),
                        contentText = app.label,
                        supportingText = if (app.packageName in configuredPackages) stringResource(R.string.stem_app_rules_existing) else null,
                        index = index, count = filtered.size, onClick = { onApp(app.packageName) })
                }
            }
        }
    }
}
