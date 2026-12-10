/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.presentation.components.primitives

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.unit.dp
import me.kavishdevar.librepods.presentation.design.DesignSystem
import me.kavishdevar.librepods.presentation.design.LocalDesignSystem
import me.kavishdevar.librepods.presentation.design.sectionHeader

/** A group description, collected without composing any of its rows. */
class StyledListSection internal constructor(
    internal val key: String,
    internal val title: String?,
    internal val rows: List<StyledListRow>,
)

@Composable
internal inline fun styledListSection(
    key: String,
    title: String? = null,
    content: @Composable StyledListScope.() -> Unit,
): StyledListSection {
    // Collection must restart as a whole. A restartable builder lambda could otherwise append to
    // its old scope and change tracked row lambdas while the returned descriptor snapshot stays
    // unchanged. Inline the builder so its state reads recreate the scope in the enclosing group.
    val scope = StyledListScope()
    scope.content()
    require(scope.items.all { it.key != null }) { "Lazy section rows need a stable key: $key" }
    require(scope.items.map { it.key }.distinct().size == scope.items.size) {
        "Lazy section rows need unique keys: $key"
    }
    return StyledListSection(key, title, scope.items.toList())
}

/**
 * Keep each control in its own lazy item. A whole multi-screen card in a single item defeats
 * LazyColumn's composition and measurement bounds. The row still receives its original group
 * position, so dividers and Material segmented shapes keep the same behavior as StyledList.
 */
fun LazyListScope.styledListSection(section: StyledListSection) {
    if (section.rows.isEmpty()) return
    section.title?.let { title ->
        item(key = "${section.key}/title", contentType = "styled-list-title") {
            val material = LocalDesignSystem.current == DesignSystem.Material
            Box(Modifier.fillMaxWidth()
                .background(if (material) Color.Transparent else MaterialTheme.colorScheme.surfaceContainer)
                .padding(horizontal = 16.dp)
                .padding(top = 4.dp, bottom = if (material) 12.dp else 4.dp)) {
                Text(title,
                    color = if (material) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.sectionHeader,
                    style = MaterialTheme.typography.labelMediumEmphasized)
            }
        }
    }
    itemsIndexed(section.rows,
        key = { _, row -> "${section.key}/${row.key}" },
        contentType = { _, row -> row.contentType },
    ) { index, row ->
        val material = LocalDesignSystem.current == DesignSystem.Material
        val shape = if (material) RectangleShape else RoundedCornerShape(
            topStart = if (index == 0) 28.dp else 0.dp,
            topEnd = if (index == 0) 28.dp else 0.dp,
            bottomStart = if (index == section.rows.lastIndex) 28.dp else 0.dp,
            bottomEnd = if (index == section.rows.lastIndex) 28.dp else 0.dp,
        )
        Box(Modifier.fillMaxWidth()
            .background(if (material) Color.Transparent else MaterialTheme.colorScheme.surfaceContainerHigh, shape)
            .clip(shape)) {
            row.content(index, section.rows.size)
        }
    }
    item(key = "${section.key}/end", contentType = "styled-list-spacing") {
        if (LocalDesignSystem.current == DesignSystem.Material) Spacer(Modifier.height(4.dp))
    }
}
