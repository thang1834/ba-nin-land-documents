package com.stephhoang.smartdoc.core.image

import com.stephhoang.smartdoc.core.DocumentKind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class QualityTest {
    /** Trang giả: nền giấy sáng, các dòng "chữ" tối sắc nét. */
    private fun page(w: Int, h: Int, paper: Int = 235, ink: Int = 40): Rgb {
        val px = IntArray(w * h) { i ->
            val x = i % w; val y = i / w
            val v = if (y % 7 < 2 && x % 5 < 3) ink else paper
            (0xFF shl 24) or (v shl 16) or (v shl 8) or v
        }
        return Rgb(w, h, px)
    }

    private fun blur(img: Rgb, sigma: Double) = img.blurred(sigma)

    @Test fun sharpBrightPagePasses() {
        val img = page(1200, 1600)
        assertEquals(emptyList<String>(), Quality.pageWarnings(img, DocumentKind.GCN, 2400, 3200))
    }

    @Test fun lowPixelsBlurAndDarkAreReported() {
        val img = page(1200, 1600)
        assertTrue(Quality.LOW_PIXELS in Quality.pageWarnings(img, DocumentKind.GCN, 1200, 1600))
        assertTrue(Quality.LOW_PIXELS !in Quality.pageWarnings(img, DocumentKind.GT, 1200, 1600))
        assertTrue(Quality.BLURRY in Quality.pageWarnings(blur(img, 4.0), DocumentKind.GCN, 2400, 3200))
        assertTrue(Quality.DARK in Quality.pageWarnings(page(1200, 1600, paper = 90, ink = 20), DocumentKind.GCN, 2400, 3200))
    }

    @Test fun glareOnCard() {
        val card = page(1012, 638, paper = 200)
        assertTrue(Quality.glare(card) < Quality.CARD_GLARE_MAX)
        val px = card.argb.copyOf()
        for (y in 100..300) for (x in 100..400) px[y * 1012 + x] = -1   // trắng cháy
        assertTrue(Quality.glare(Rgb(1012, 638, px)) > Quality.CARD_GLARE_MAX)
    }

    @Test fun smallCardIsReported() {
        val card = page(1012, 638, paper = 200)
        val small = listOf(Pt(100.0, 100.0), Pt(600.0, 100.0), Pt(600.0, 415.0), Pt(100.0, 415.0))
        val big = listOf(Pt(100.0, 100.0), Pt(1100.0, 100.0), Pt(1100.0, 730.0), Pt(100.0, 730.0))
        assertTrue(Quality.cardWarnings(card, small, 2000, 1500).any { it.startsWith("thẻ nhỏ") })
        assertEquals(emptyList<String>(), Quality.cardWarnings(card, big, 2000, 1500))
        assertTrue(Quality.cardWarnings(card, big, 1000, 700).any { it.startsWith("thẻ chạm mép") })
    }
}
