/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.screens.apple

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.selectableGroup
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.*
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import me.kavishdevar.librepods.R
import me.kavishdevar.librepods.presentation.icons.LocalIcons
import me.kavishdevar.librepods.utils.*
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import kotlin.math.abs

@Composable
internal fun sealNumber(value: Float): String = when {
    value < 0 && value > -0.005f -> stringResource(R.string.seal_score_below_zero)
    value > 0 && value < 0.005f -> stringResource(R.string.seal_score_above_zero)
    else -> stringResource(R.string.seal_score, value)
}

@Composable
private fun TipSize.label() = if (this == TipSize.UNKNOWN) stringResource(R.string.seal_size_unknown) else name

@Composable
internal fun SealTipControls(history: SealLog, open: () -> Unit) {
    Column(Modifier.widthIn(max = 360.dp).fillMaxWidth().padding(top = 8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.seal_next_tips), modifier = Modifier.weight(1f),
                style = MaterialTheme.typography.labelLarge)
            TextButton(onClick = open, enabled = !history.busy) { Text(stringResource(R.string.seal_history_title)) }
        }
        Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            TipPicker(R.string.left, history.tips.left, !history.busy) { history.tips = history.tips.copy(left = it) }
            TipPicker(R.string.right, history.tips.right, !history.busy) { history.tips = history.tips.copy(right = it) }
        }
        history.error?.let { Text(stringResource(it), color = MaterialTheme.colorScheme.error) }
    }
}

@Composable
private fun RowScope.TipPicker(side: Int, size: TipSize, enabled: Boolean, pick: (TipSize) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val ear = stringResource(side)
    val choose = stringResource(R.string.seal_choose_size, ear)
    Box(Modifier.weight(1f)) {
        OutlinedButton(onClick = { open = true }, enabled = enabled,
            colors = ButtonDefaults.outlinedButtonColors(contentColor = MaterialTheme.colorScheme.onSurface),
            modifier = Modifier.fillMaxWidth().semantics { onClick(label = choose, action = null) },
            contentPadding = PaddingValues(horizontal = 8.dp, vertical = 10.dp)) {
            Text(stringResource(R.string.seal_tip_selection, ear, size.label()))
            Icon(Icons.Outlined.KeyboardArrowDown, null, Modifier.size(18.dp))
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            TipSize.entries.forEach { tip ->
                DropdownMenuItem(text = { Text(tip.label()) }, modifier = Modifier.semantics { selected = size == tip },
                    onClick = { open = false; pick(tip) })
            }
        }
    }
}

@Composable
internal fun SealHistoryPanel(
    entries: List<SealEntry>, error: Int?, busy: Boolean, modifier: Modifier = Modifier, clear: () -> Unit,
) {
    val locale = LocalConfiguration.current.locales[0]
    val zone = ZoneId.systemDefault()
    val stamp = remember(locale, zone) {
        DateTimeFormatter.ofLocalizedDateTime(FormatStyle.SHORT).withLocale(locale).withZone(zone)
    }
    fun date(millis: Long) = stamp.format(Instant.ofEpochMilli(millis))
    var confirm by remember { mutableStateOf(false) }
    var side by remember { mutableIntStateOf(R.string.left) }
    val left = side == R.string.left
    val sizes = remember(entries, left, zone) { entries.compareFits(left, zone) }
    var tip by remember(sizes, left) { mutableStateOf(sizes.maxByOrNull { it.latestTime }?.size) }
    val selected = sizes.find { it.size == tip }
    val repeats = remember(entries, left) { entries.distinctBy { it.reading(left).powers }.size < entries.size }
    val loose = remember(entries) { entries.repeatedLooseSide() }
    val mesh = remember(entries) { entries.meshEvents() }
    LazyColumn(modifier, horizontalAlignment = Alignment.CenterHorizontally,
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 16.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (error != null) item { Text(stringResource(error), color = MaterialTheme.colorScheme.error) }
        if (entries.isEmpty()) {
            item { HistoryCard(R.string.seal_compare_tips) { Hint(R.string.seal_history_empty) } }
        } else {
            item {
                HistoryCard(R.string.seal_compare_tips) {
                    EarChoice(side) { side = it }
                    if (side == R.string.seal_both) {
                        val latest = entries.last()
                        LogRow(stringResource(R.string.seal_history_stamp), stringResource(R.string.left),
                            stringResource(R.string.right), header = true)
                        LogRow(date(latest.timeMillis), latest.left.cell(), latest.right.cell())
                        SealGap(latest.left.score - latest.right.score)
                    } else if (sizes.isEmpty()) Hint(R.string.seal_select_size)
                    else {
                        SizeTable(sizes, tip) { tip = it }
                        Hint(R.string.seal_size_help)
                    }
                    if (side != R.string.seal_both && repeats) Hint(R.string.seal_repeats)
                    if (side == R.string.seal_both && loose != null) {
                        Text(stringResource(if (loose == LooseSide.LEFT) R.string.seal_loose_left else R.string.seal_loose_right),
                            style = MaterialTheme.typography.bodyMedium)
                    }
                }
            }
            if (side == R.string.seal_both) {
                mesh[entries.lastIndex]?.let { event -> item { MeshNotice(event) } }
                item { BalanceCard(entries, ::date) }
            } else if (selected != null) {
                item { TrendCard(selected) }
                item { ResponseCard(selected, ::date) }
            }
            item {
                Column(Modifier.widthIn(max = 540.dp).fillMaxWidth()) {
                    Text(stringResource(R.string.seal_all_tests), style = MaterialTheme.typography.titleLarge)
                    LogRow(stringResource(R.string.seal_history_stamp), stringResource(R.string.left),
                        stringResource(R.string.right), header = true)
                }
            }
            itemsIndexed(entries.asReversed()) { offset, entry ->
                Column(Modifier.widthIn(max = 540.dp).fillMaxWidth()) {
                    LogRow(date(entry.timeMillis), entry.left.cell(), entry.right.cell())
                    mesh[entries.lastIndex - offset]?.let { event ->
                        Text(stringResource(event.title(history = true)), modifier = Modifier.padding(horizontal = 6.dp),
                            style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                }
            }
            item { Box(Modifier.widthIn(max = 540.dp)) { Hint(R.string.mesh_history_help) } }
        }
        item { Box(Modifier.widthIn(max = 540.dp)) { Hint(R.string.seal_history_limits) } }
        if (entries.isNotEmpty() || error != null) item {
            TextButton(onClick = { confirm = true }, enabled = !busy) {
                Text(stringResource(R.string.seal_delete_history), color = MaterialTheme.colorScheme.error)
            }
        }
    }
    if (confirm) AlertDialog(
        onDismissRequest = { confirm = false },
        title = { Text(stringResource(R.string.seal_delete_history)) },
        text = { Text(stringResource(R.string.seal_delete_prompt)) },
        dismissButton = { TextButton(onClick = { confirm = false }) { Text(stringResource(R.string.cancel)) } },
        confirmButton = {
            TextButton(onClick = { confirm = false; clear() }, enabled = !busy) {
                Text(stringResource(R.string.seal_delete_confirm), color = MaterialTheme.colorScheme.error)
            }
        },
    )
}

private fun MeshEvent.title(history: Boolean) = when (this) {
    MeshEvent.CHECK_LEFT -> if (history) R.string.mesh_history_left else R.string.mesh_check_left
    MeshEvent.CHECK_RIGHT -> if (history) R.string.mesh_history_right else R.string.mesh_check_right
    MeshEvent.RETURNED_LEFT -> R.string.mesh_returned_left
    MeshEvent.RETURNED_RIGHT -> R.string.mesh_returned_right
}

@Composable
internal fun MeshNotice(event: MeshEvent) {
    val check = event == MeshEvent.CHECK_LEFT || event == MeshEvent.CHECK_RIGHT
    val scheme = MaterialTheme.colorScheme
    Surface(modifier = Modifier.widthIn(max = 540.dp).fillMaxWidth().padding(top = 12.dp)
        .semantics(mergeDescendants = true) { liveRegion = LiveRegionMode.Polite },
        color = if (check) scheme.tertiary.copy(alpha = .12f) else scheme.surfaceContainerHigh,
        contentColor = scheme.onSurface, shape = RoundedCornerShape(18.dp)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            Text(stringResource(event.title(history = false)), style = MaterialTheme.typography.titleSmall,
                fontWeight = FontWeight.Bold)
            Hint(if (check) R.string.mesh_explanation else R.string.mesh_returned_detail)
        }
    }
}

@Composable
private fun HistoryCard(title: Int, size: String = "", content: @Composable ColumnScope.() -> Unit) {
    Surface(Modifier.widthIn(max = 540.dp).fillMaxWidth(), shape = RoundedCornerShape(22.dp),
        color = MaterialTheme.colorScheme.surfaceContainerLow) {
        Column(Modifier.padding(18.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(stringResource(title, size), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.Bold)
            content()
        }
    }
}

@Composable
private fun Hint(id: Int) = Text(stringResource(id), style = MaterialTheme.typography.bodySmall,
    color = MaterialTheme.colorScheme.onSurfaceVariant)

@Composable
private fun EarChoice(selected: Int, change: (Int) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val shape = RoundedCornerShape(50)
    Row(Modifier.selectableGroup().background(scheme.surfaceContainerHighest, shape).padding(3.dp)) {
        for (side in listOf(R.string.left, R.string.right, R.string.seal_both)) {
            val active = selected == side
            Box(Modifier.weight(1f).clip(shape).background(if (active) scheme.surface else scheme.surfaceContainerHighest)
                .selectable(active, role = Role.Tab, onClick = { change(side) })
                .heightIn(min = 48.dp), contentAlignment = Alignment.Center) {
                Text(stringResource(side),
                    color = scheme.onSurface, fontWeight = if (active) FontWeight.Bold else FontWeight.Medium)
            }
        }
    }
}

@Composable
private fun SizeTable(sizes: List<SealComparison>, current: TipSize?, select: (TipSize) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.selectableGroup()) {
        LogRow(stringResource(R.string.seal_size), stringResource(R.string.seal_typical_score),
            stringResource(R.string.seal_good), header = true)
        sizes.forEach { fit ->
            val active = fit.size == current
            Surface(Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp))
                .selectable(active, role = Role.RadioButton, onClick = { select(fit.size) }),
                color = if (active) scheme.primary.copy(alpha = .18f) else scheme.surfaceContainerLow,
                contentColor = scheme.onSurface) {
                LogRow(fit.size.name, sealNumber(fit.median), stringResource(R.string.seal_good_count, fit.good, fit.count),
                    modifier = Modifier.heightIn(min = 48.dp))
            }
        }
    }
}

@Composable
private fun SealReading.cell(): String {
    val size = if (tip == TipSize.UNKNOWN) stringResource(R.string.seal_history_dash) else tip.name
    return stringResource(R.string.seal_log_cell, size, sealNumber(score))
}

@Composable
private fun LogRow(label: String, first: String, second: String, modifier: Modifier = Modifier, header: Boolean = false) {
    Row(modifier.widthIn(max = 540.dp).fillMaxWidth().padding(6.dp), verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        val style = if (header) MaterialTheme.typography.labelMedium else MaterialTheme.typography.bodyMedium
        Text(label, Modifier.weight(1.25f), style = style)
        Text(first, Modifier.weight(1f), style = style, textAlign = TextAlign.End)
        Text(second, Modifier.weight(1f), style = style, textAlign = TextAlign.End)
    }
}

@Composable
private fun TrendCard(fit: SealComparison) {
    HistoryCard(R.string.seal_trend_title, fit.size.name) {
        Hint(R.string.seal_daily)
        val scores = fit.dailyScores.takeLast(3)
        val text = scores.map { sealNumber(it) }.joinToString("   →   ")
        Text(text, style = MaterialTheme.typography.titleLarge)
        if (scores.size < 3) Hint(R.string.seal_trend_more)
        if (fit.falling) Text(stringResource(R.string.seal_trend_falling), style = MaterialTheme.typography.bodyMedium)
    }
}

@Composable
private fun ResponseCard(fit: SealComparison, date: (Long) -> String) {
    HistoryCard(R.string.seal_response, fit.size.name) {
        if (fit.referenceTime == null) Hint(R.string.seal_response_missing)
        else {
            ResponsePlot(fit.changes, R.string.seal_response_detail)
            Text(stringResource(R.string.seal_response_reference, date(fit.latestTime), date(fit.referenceTime)),
                style = MaterialTheme.typography.bodySmall)
            Hint(R.string.seal_response_note)
        }
    }
}

@Composable
private fun BalanceCard(entries: List<SealEntry>, date: (Long) -> String) {
    val comparison = remember(entries) { entries.balanceChange() }
    HistoryCard(R.string.seal_balance) {
        if (comparison == null) Hint(R.string.seal_balance_needed)
        else {
            ResponsePlot(comparison.changes, R.string.seal_balance_detail)
            Text(stringResource(R.string.seal_balance_caption, date(comparison.referenceTime)),
                style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Composable
private fun ResponsePlot(changes: List<Float?>, detail: Int) {
    val scheme = MaterialTheme.colorScheme
    val bins = changes.indices.filter { changes[it] != null }
    val peak = bins.maxByOrNull { abs(requireNotNull(changes[it])) } ?: return
    var picked by remember(changes, detail) { mutableStateOf<Int?>(null) }
    val bin = picked ?: peak
    val previous = bins.lastOrNull { it < bin }
    val next = bins.firstOrNull { it > bin }
    val change = requireNotNull(changes[bin])
    val label = stringResource(detail, (bin + 1) * 62.5, change)
    Row(verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = { picked = previous }, enabled = previous != null) {
            Icon(LocalIcons.current.ChevronLeft, stringResource(R.string.seal_lower_frequency))
        }
        Text(stringResource(if (picked == null) R.string.seal_response_peak else R.string.seal_chosen_bin,
            change, (bin + 1) * 62.5), Modifier.weight(1f).semantics { liveRegion = LiveRegionMode.Polite },
            textAlign = TextAlign.Center, style = MaterialTheme.typography.titleSmall)
        IconButton(onClick = { picked = next }, enabled = next != null) {
            Icon(LocalIcons.current.ChevronRight, stringResource(R.string.seal_higher_frequency))
        }
    }
    val limit = abs(requireNotNull(changes[peak])).coerceAtLeast(1f)
    Column {
        Text(stringResource(R.string.seal_response_scale, limit), style = MaterialTheme.typography.labelSmall)
        Canvas(Modifier.fillMaxWidth().padding(vertical = 6.dp).height(90.dp).semantics { contentDescription = label }
            .pointerInput(changes) {
                detectTapGestures {
                    val i = (it.x * changes.size / size.width).toInt()
                    picked = i.takeIf { changes.getOrNull(i) != null && picked != i }
                }
            }) {
            val step = size.width / changes.size
            val zero = size.height / 2
            drawLine(scheme.outline, Offset(0f, zero), Offset(size.width, zero), 1.dp.toPx())
            changes.forEachIndexed { index, value ->
                if (value != null) {
                    val x = (index + 0.5f) * step
                    val y = zero * (1f - value / limit)
                    drawLine(if (value >= 0f) scheme.primary else scheme.tertiary, Offset(x, zero), Offset(x, y), step * .64f)
                    drawCircle(scheme.onSurface, (if (bin == index) 4.dp else 1.5.dp).toPx(), Offset(x, y))
                }
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            for (id in listOf(R.string.seal_response_start, R.string.seal_response_label, R.string.seal_response_end)) {
                Text(stringResource(id), style = MaterialTheme.typography.labelSmall)
            }
        }
    }
}
