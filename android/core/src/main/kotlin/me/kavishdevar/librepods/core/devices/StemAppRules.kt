/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.devices

import kotlinx.serialization.Serializable
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.data.StemSwipeAction

/** Null inherits the general choice; NATIVE explicitly selects the AirPods media default. */
@Serializable
data class StemAppRule(
    val leftSinglePressAction: StemAction? = null,
    val rightSinglePressAction: StemAction? = null,
    val leftDoublePressAction: StemAction? = null,
    val rightDoublePressAction: StemAction? = null,
    val leftTriplePressAction: StemAction? = null,
    val rightTriplePressAction: StemAction? = null,
    val swipeAction: StemSwipeAction? = null,
) {
    val isEmpty: Boolean get() = swipeAction == null && listOf(leftSinglePressAction, rightSinglePressAction,
        leftDoublePressAction, rightDoublePressAction, leftTriplePressAction, rightTriplePressAction).all { it == null }

    fun clickAction(type: StemPressType, bud: StemPressBud): StemAction? = when (type) {
        StemPressType.SINGLE_PRESS -> if (bud == StemPressBud.LEFT) leftSinglePressAction else rightSinglePressAction
        StemPressType.DOUBLE_PRESS -> if (bud == StemPressBud.LEFT) leftDoublePressAction else rightDoublePressAction
        StemPressType.TRIPLE_PRESS -> if (bud == StemPressBud.LEFT) leftTriplePressAction else rightTriplePressAction
        else -> null
    }

    internal fun withClickAction(type: StemPressType, bud: StemPressBud, action: StemAction?): StemAppRule = when (type) {
        StemPressType.SINGLE_PRESS -> if (bud == StemPressBud.LEFT) copy(leftSinglePressAction = action) else copy(rightSinglePressAction = action)
        StemPressType.DOUBLE_PRESS -> if (bud == StemPressBud.LEFT) copy(leftDoublePressAction = action) else copy(rightDoublePressAction = action)
        StemPressType.TRIPLE_PRESS -> if (bud == StemPressBud.LEFT) copy(leftTriplePressAction = action) else copy(rightTriplePressAction = action)
        else -> this
    }
}

private val stemAppPackagePattern = Regex("[A-Za-z_][A-Za-z0-9_]*(\\.[A-Za-z_][A-Za-z0-9_]*)*")

internal fun validStemAppPackage(packageName: String): Boolean =
    packageName.length in 1..255 && stemAppPackagePattern.matches(packageName)

private fun AppleSettings.stemAppRule(foregroundAppPackage: String?): StemAppRule? =
    foregroundAppPackage?.takeIf(::validStemAppPackage)?.let(stemAppRules::get)

/** Package matching is exact. An unavailable foreground app always uses the general choices. */
fun AppleSettings.stemClickAction(type: StemPressType, bud: StemPressBud, foregroundAppPackage: String?): StemAction =
    stemAppRule(foregroundAppPackage)?.clickAction(type, bud)?.takeIf { it in StemAction.clickActions }
        ?: clickAction(type, bud)

fun AppleSettings.effectiveStemSwipeAction(foregroundAppPackage: String?): StemSwipeAction =
    stemAppRule(foregroundAppPackage)?.swipeAction ?: stemSwipeAction

fun AppleSettings.hasStemScrollingRules(): Boolean = stemSwipeAction == StemSwipeAction.SCROLL_SCREEN ||
    stemAppRules.values.any { it.swipeAction == StemSwipeAction.SCROLL_SCREEN }

internal fun AppleSettings.withStemAppAction(packageName: String, type: StemPressType, bud: StemPressBud,
                                           action: StemAction?): AppleSettings =
    withStemAppRule(packageName, (stemAppRules[packageName] ?: StemAppRule()).withClickAction(type, bud, action))

internal fun AppleSettings.withStemAppSwipeAction(packageName: String, action: StemSwipeAction?): AppleSettings =
    withStemAppRule(packageName, (stemAppRules[packageName] ?: StemAppRule()).copy(swipeAction = action))

private fun AppleSettings.withStemAppRule(packageName: String, rule: StemAppRule): AppleSettings =
    copy(stemAppRules = if (rule.isEmpty) stemAppRules - packageName else stemAppRules + (packageName to rule))
