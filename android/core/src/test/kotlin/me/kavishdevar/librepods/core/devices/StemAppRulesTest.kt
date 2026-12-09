/* SPDX-License-Identifier: GPL-3.0-or-later */
package me.kavishdevar.librepods.core.devices

import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import me.kavishdevar.librepods.core.data.StemAction
import me.kavishdevar.librepods.core.data.StemPressBud
import me.kavishdevar.librepods.core.data.StemPressType
import me.kavishdevar.librepods.core.data.StemSwipeAction
import org.junit.Assert.*
import org.junit.Test

class StemAppRulesTest {
    private val reader = "example.reader"
    private val music = "example.music"

    @Test fun oldSettingsKeepGeneralActionsAndNativeVolumeWithoutAppRules() {
        val settings = Json.decodeFromString<AppleSettings>("""{"leftTriplePressAction":"TOGGLE_CONVERSATION_AWARENESS"}""")
        assertTrue(settings.stemAppRules.isEmpty())
        assertEquals(StemSwipeAction.VOLUME, settings.stemSwipeAction)
        assertEquals(StemAction.TOGGLE_CONVERSATION_AWARENESS,
            settings.stemClickAction(StemPressType.TRIPLE_PRESS, StemPressBud.LEFT, reader))
        assertFalse(settings.hasStemScrollingRules())
    }

    @Test fun nullableInheritanceExplicitNativeAndSwipeOverridesSurviveSerialization() {
        val rule = StemAppRule(leftSinglePressAction = StemAction.NATIVE,
            rightDoublePressAction = StemAction.DO_NOTHING,
            leftTriplePressAction = StemAction.TOGGLE_CONVERSATION_AWARENESS,
            swipeAction = StemSwipeAction.SCROLL_SCREEN)
        val settings = AppleSettings(leftSinglePressAction = StemAction.DIGITAL_ASSISTANT,
            stemAppRules = mapOf(reader to rule))
        val restored = Json.decodeFromString<AppleSettings>(Json.encodeToString(settings))
        assertEquals(settings, restored)
        assertNull(restored.stemAppRules.getValue(reader).rightSinglePressAction)
        assertEquals(StemAction.NATIVE, restored.stemClickAction(StemPressType.SINGLE_PRESS, StemPressBud.LEFT, reader))
        assertEquals(StemAction.DIGITAL_ASSISTANT, restored.stemClickAction(StemPressType.SINGLE_PRESS, StemPressBud.LEFT, null))
        assertTrue(restored.hasStemScrollingRules())
    }

    @Test fun eachSideAndPressCanOverrideWithoutChangingTheOtherFiveAssignments() {
        val general = AppleSettings(leftSinglePressAction = StemAction.DO_NOTHING,
            rightSinglePressAction = StemAction.PLAY_PAUSE,
            leftDoublePressAction = StemAction.DIGITAL_ASSISTANT,
            rightDoublePressAction = StemAction.PREVIOUS_TRACK,
            leftTriplePressAction = StemAction.TOGGLE_CONVERSATION_AWARENESS,
            rightTriplePressAction = StemAction.NEXT_TRACK)
        val expected = mapOf(
            (StemPressType.SINGLE_PRESS to StemPressBud.LEFT) to StemAction.DO_NOTHING,
            (StemPressType.SINGLE_PRESS to StemPressBud.RIGHT) to StemAction.PLAY_PAUSE,
            (StemPressType.DOUBLE_PRESS to StemPressBud.LEFT) to StemAction.DIGITAL_ASSISTANT,
            (StemPressType.DOUBLE_PRESS to StemPressBud.RIGHT) to StemAction.PREVIOUS_TRACK,
            (StemPressType.TRIPLE_PRESS to StemPressBud.LEFT) to StemAction.TOGGLE_CONVERSATION_AWARENESS,
            (StemPressType.TRIPLE_PRESS to StemPressBud.RIGHT) to StemAction.NEXT_TRACK,
        )
        for (target in expected.keys) {
            val settings = general.withStemAppAction(reader, target.first, target.second, StemAction.NATIVE)
            for ((gesture, action) in expected) {
                assertEquals(if (gesture == target) StemAction.NATIVE else action,
                    settings.stemClickAction(gesture.first, gesture.second, reader))
                assertEquals(action, settings.stemClickAction(gesture.first, gesture.second, music))
            }
        }
    }

    @Test fun inheritanceFollowsLaterGeneralChangesAndAppMatchingIsExact() {
        val original = AppleSettings(leftSinglePressAction = StemAction.DIGITAL_ASSISTANT,
            leftDoublePressAction = StemAction.NEXT_TRACK,
            stemAppRules = mapOf(reader to StemAppRule(leftSinglePressAction = StemAction.DO_NOTHING)))
        val changed = original.copy(leftDoublePressAction = StemAction.TOGGLE_CONVERSATION_AWARENESS)
        assertEquals(StemAction.DO_NOTHING, changed.stemClickAction(StemPressType.SINGLE_PRESS, StemPressBud.LEFT, reader))
        assertEquals(StemAction.TOGGLE_CONVERSATION_AWARENESS,
            changed.stemClickAction(StemPressType.DOUBLE_PRESS, StemPressBud.LEFT, reader))
        for (foreground in listOf(null, music, "example.Reader", "$reader.extra", " $reader", "example.*"))
            assertEquals(StemAction.DIGITAL_ASSISTANT,
                changed.stemClickAction(StemPressType.SINGLE_PRESS, StemPressBud.LEFT, foreground))
    }

    @Test fun removingOneOverridePreservesOtherGesturesAppsAndSwipeUntilTheRuleIsEmpty() {
        val settings = AppleSettings()
            .withStemAppAction(reader, StemPressType.TRIPLE_PRESS, StemPressBud.LEFT, StemAction.TOGGLE_CONVERSATION_AWARENESS)
            .withStemAppSwipeAction(reader, StemSwipeAction.SCROLL_SCREEN)
            .withStemAppAction(music, StemPressType.DOUBLE_PRESS, StemPressBud.RIGHT, StemAction.PREVIOUS_TRACK)
        val clearedClick = settings.withStemAppAction(reader, StemPressType.TRIPLE_PRESS, StemPressBud.LEFT, null)
        assertEquals(StemAppRule(swipeAction = StemSwipeAction.SCROLL_SCREEN), clearedClick.stemAppRules[reader])
        assertEquals(settings.stemAppRules[music], clearedClick.stemAppRules[music])
        val clearedSwipe = clearedClick.withStemAppSwipeAction(reader, null)
        assertFalse(reader in clearedSwipe.stemAppRules)
        assertEquals(settings.stemAppRules[music], clearedSwipe.stemAppRules[music])
        val explicitNative = clearedSwipe.withStemAppAction(reader, StemPressType.SINGLE_PRESS, StemPressBud.LEFT, StemAction.NATIVE)
        assertFalse(explicitNative.stemAppRules.getValue(reader).isEmpty)
        assertTrue(StemAppRule().isEmpty)
    }

    @Test fun appSwipeCanOptIntoScrollingOrKeepVolumeWhileTheGeneralChoiceChanges() {
        val settings = AppleSettings(stemAppRules = mapOf(reader to StemAppRule(swipeAction = StemSwipeAction.SCROLL_SCREEN),
            music to StemAppRule(swipeAction = StemSwipeAction.VOLUME)))
        assertEquals(StemSwipeAction.SCROLL_SCREEN, settings.effectiveStemSwipeAction(reader))
        assertEquals(StemSwipeAction.VOLUME, settings.effectiveStemSwipeAction(null))
        val generalScroll = settings.copy(stemSwipeAction = StemSwipeAction.SCROLL_SCREEN)
        assertEquals(StemSwipeAction.VOLUME, generalScroll.effectiveStemSwipeAction(music))
        assertEquals(StemSwipeAction.SCROLL_SCREEN, generalScroll.effectiveStemSwipeAction("example.other"))
        assertEquals(StemSwipeAction.SCROLL_SCREEN,
            generalScroll.withStemAppSwipeAction(music, null).effectiveStemSwipeAction(music))
        assertTrue(generalScroll.hasStemScrollingRules())
        assertFalse(AppleSettings(stemAppRules = mapOf(music to StemAppRule(swipeAction = StemSwipeAction.VOLUME)))
            .hasStemScrollingRules())
    }

    @Test fun transientCameraActionsAndNonClickGesturesCannotBecomeAppClickOverrides() {
        val rule = StemAppRule(leftSinglePressAction = StemAction.CAMERA_SHUTTER)
        val settings = AppleSettings(leftSinglePressAction = StemAction.DO_NOTHING, stemAppRules = mapOf(reader to rule))
        assertEquals(StemAction.DO_NOTHING, settings.stemClickAction(StemPressType.SINGLE_PRESS, StemPressBud.LEFT, reader))
        for (type in listOf(StemPressType.LONG_PRESS, StemPressType.SWIPE_UP, StemPressType.SWIPE_DOWN)) {
            assertNull(rule.clickAction(type, StemPressBud.LEFT))
            assertEquals(rule, rule.withClickAction(type, StemPressBud.LEFT, StemAction.NATIVE))
        }
    }

    @Test fun appPackageValidationRejectsPatternsWhitespaceAndMalformedNames() {
        for (name in listOf(reader, "com.google.android.GoogleCamera", "android", "example.app_2"))
            assertTrue(name, validStemAppPackage(name))
        for (name in listOf("", " ", " example.reader", "example.reader ", "example.*", ".example", "example..reader",
            "example/reader", "example:reader", "example.2reader", "a".repeat(256)))
            assertFalse(name, validStemAppPackage(name))
    }
}
