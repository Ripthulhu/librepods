package me.kavishdevar.librepods.presentation.icons

import androidx.compose.ui.graphics.vector.ImageVector
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertSame
import org.junit.Test

class IconSetLookupTest {
    @Test fun lookupResolvesOnlyTheRequestedIconOnTheCurrentSet() {
        val icons = CheckOnlyIcons()

        assertSame(AppleIcons.Check, icons.fromName("Check"))
        assertEquals(1, icons.checkReads)
        assertSame(AppleIcons.Check, icons.fromName("Check"))
        assertEquals(2, icons.checkReads)
    }

    @Test fun unknownNamesDoNotResolveAnyIcons() {
        val icons = CheckOnlyIcons()

        assertNull(icons.fromName("Unknown"))
        assertNull(icons.fromName("check"))
        assertNull(icons.fromName(""))
        assertEquals(0, icons.checkReads)
    }

    private class CheckOnlyIcons : IconSet by AppleIcons {
        var checkReads = 0

        override val Check: ImageVector
            get() {
                checkReads++
                return AppleIcons.Check
            }

        override val Headphones: ImageVector
            get() = error("A checkmark lookup must not resolve an unrelated icon")

        override val AirPodsPro3: ImageVector
            get() = error("A checkmark lookup must not initialize an unrelated AirPods vector")

        override val IconMap: Map<String, ImageVector>
            get() = error("A single lookup must not enumerate the icon set")

        override fun fromName(name: String): ImageVector? = super<IconSet>.fromName(name)
    }
}
