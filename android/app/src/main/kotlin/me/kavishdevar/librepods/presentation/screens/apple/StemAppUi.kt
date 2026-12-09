/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import android.content.Context
import android.content.Intent
import android.provider.Settings
import androidx.annotation.StringRes
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.State
import androidx.compose.runtime.produceState
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.devices.StemAppRule
import me.kavishdevar.librepods.presentation.components.primitives.StyledList
import me.kavishdevar.librepods.presentation.components.primitives.StyledListItemOrientation
import me.kavishdevar.librepods.presentation.components.primitives.StyledScaffold
import me.kavishdevar.librepods.presentation.components.primitives.styledListItem
import java.text.Collator

internal data class StemRuleApp(val packageName: String, val label: String, val available: Boolean = true)

/** Queries only launcher activities covered by the manifest's MAIN/LAUNCHER signature. */
private fun launcherStemApps(context: Context): List<StemRuleApp> {
    val manager = context.packageManager
    val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
    val packages = manager.queryIntentActivities(intent, 0).mapNotNull { it.activityInfo?.packageName }.distinct()
    return sortedStemApps(packages.map { stemRuleApp(context, it) })
}

private fun stemRuleApp(context: Context, packageName: String): StemRuleApp {
    val manager = context.packageManager
    val label = runCatching { manager.getApplicationInfo(packageName, 0).loadLabel(manager).toString() }
        .getOrNull()?.takeIf { it.isNotBlank() && it != packageName }
    return StemRuleApp(packageName, label ?: context.getString(R.string.stem_app_rules_unavailable_app), label != null)
}

private fun sortedStemApps(apps: List<StemRuleApp>): List<StemRuleApp> {
    val collator = Collator.getInstance()
    return apps.sortedWith { first, second -> collator.compare(first.label, second.label) }
}

@Composable
internal fun rememberLauncherStemApps(): State<List<StemRuleApp>?> {
    val context = LocalContext.current.applicationContext
    return produceState<List<StemRuleApp>?>(null, context) {
        value = withContext(Dispatchers.IO) { runCatching { launcherStemApps(context) }.getOrDefault(emptyList()) }
    }
}

@Composable
internal fun rememberStemRuleApps(packages: Set<String>): State<List<StemRuleApp>> {
    val context = LocalContext.current.applicationContext
    return produceState<List<StemRuleApp>>(emptyList(), context, packages) {
        value = withContext(Dispatchers.IO) { sortedStemApps(packages.map { stemRuleApp(context, it) }) }
    }
}

@Composable
internal fun rememberStemAppName(packageName: String?): State<String?> {
    val context = LocalContext.current.applicationContext
    val fallback = packageName?.let { stringResource(R.string.stem_app_rules_unavailable_app) }
    return produceState<String?>(fallback, context, packageName) {
        value = packageName?.let { withContext(Dispatchers.IO) { stemRuleApp(context, it).label } }
    }
}

internal fun StemAppRule?.stemRuleAction(side: String, type: StemPressType) =
    this?.clickAction(type, if (side == "left") StemPressBud.LEFT else StemPressBud.RIGHT)

@Composable
internal fun rememberStemAccessibilitySetup(onFailure: () -> Unit): () -> Unit {
    val context = LocalContext.current
    return {
        runCatching { context.startActivity(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
            .onFailure { onFailure() }
    }
}

@Composable
internal fun StemAppAccessSetup(onAccessibility: () -> Unit) {
    StyledList(description = stringResource(R.string.stem_app_rule_access_description)) {
        styledListItem(modifier = Modifier.testTag("stem-app-accessibility"),
            contentText = stringResource(R.string.stem_app_rule_access_title),
            supportingText = stringResource(R.string.stem_accessibility_enable),
            orientation = StyledListItemOrientation.Vertical, onClick = onAccessibility)
    }
}

@Composable
internal fun StemRulesPage(title: String, navigateBack: (() -> Unit)?, content: @Composable ColumnScope.() -> Unit) {
    StyledScaffold(title = title, navigateBack = navigateBack) { top, bottom ->
        Column(Modifier.fillMaxSize().background(MaterialTheme.colorScheme.surfaceContainer)
            .verticalScroll(rememberScrollState()).padding(horizontal = 16.dp)
            .padding(top = top + 8.dp, bottom = bottom + 24.dp), verticalArrangement = Arrangement.spacedBy(16.dp),
            content = content)
    }
}

@Composable
internal fun StemRulesStatus(connected: Boolean, writing: Boolean, @StringRes error: Int?) {
    if (!connected) StemControlNote(R.string.stem_controls_connect)
    if (writing) StemControlNote(R.string.stem_ui_saving)
    error?.let { Text(stringResource(it), modifier = Modifier.padding(horizontal = 16.dp),
        style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error) }
}
