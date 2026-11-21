package com.stephhoang.smartdoc.core.image

import com.stephhoang.smartdoc.core.DocumentKind
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin

/** Ảnh dựng sẵn: nền vải / bàn, tờ giấy hay thẻ xoay nghiêng, có dòng "chữ". Không dùng ảnh hồ sơ thật. */
class PaperFinderTest {
    private fun canvas(w: Int, h: Int, bg: Int, noise: Int = 6): Rgb {
        val px = IntArray(w * h)
        var seed = 12345
        for (i in px.indices) {
            seed = seed * 1103515245 + 12345
            val n = ((seed ushr 16) and 0xFF) % (2 * noise + 1) - noise
            val r = ((bg shr 16 and 0xFF) + n).coerceIn(0, 255); val g = ((bg shr 8 and 0xFF) + n).coerceIn(0, 255); val b = ((bg and 0xFF) + n).coerceIn(0, 255)
            px[i] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
        }
        return Rgb(w, h, px)
    }

    private fun rect(cx: Double, cy: Double, w: Double, h: Double, deg: Double): List<Pt> {
        val a = Math.toRadians(deg); val c = cos(a); val s = sin(a)
        return listOf(Pt(-w / 2, -h / 2), Pt(w / 2, -h / 2), Pt(w / 2, h / 2), Pt(-w / 2, h / 2))
            .map { Pt(cx + it.x * c - it.y * s, cy + it.x * s + it.y * c) }
    }

    /** Tô tứ giác; `lines` vẽ thêm các dòng tối bên trong (như chữ). */
    private fun fill(img: Rgb, q: List<Pt>, color: Int, lines: Boolean = true) {
        val minX = q.minOf { it.x }.toInt(); val maxX = q.maxOf { it.x }.toInt()
        val minY = q.minOf { it.y }.toInt(); val maxY = q.maxOf { it.y }.toInt()
        for (y in maxOf(0, minY)..minOf(img.height - 1, maxY)) for (x in maxOf(0, minX)..minOf(img.width - 1, maxX)) {
            val p = Pt(x + 0.5, y + 0.5)
            if (!Geometry.pointInConvex(p, q)) continue
            val inner = Geometry.distanceToEdges(p, q)
            val text = lines && inner > 40 && (y / 9) % 3 == 0 && (x / 5) % 4 != 0
            img.argb[y * img.width + x] = if (text) 0xFF333333.toInt() else color
        }
    }

    private fun near(expected: List<Pt>, got: List<Pt>, tol: Double) {
        val e = Geometry.ordered(expected)
        for (i in 0 until 4) assertTrue("góc $i: ${e[i]} vs ${got[i]}", e[i].dist(got[i]) <= tol)
    }

    @Test fun findsTiltedPaperOnDarkDesk() {
        val img = canvas(1000, 750, 0xFF3C3A38.toInt())
        val q = rect(500.0, 380.0, 520.0, 600.0, 8.0)
        fill(img, q, 0xFFF4F1EA.toInt())
        val found = PaperFinder.findPaper(img)
        assertNotNull(found.reason?.text, found.quad)
        near(q, found.quad!!, 12.0)
    }

    @Test fun sameRuleOnSmallLiveFrame() {
        val img = canvas(1000, 750, 0xFF3C3A38.toInt())
        fill(img, rect(500.0, 380.0, 520.0, 600.0, -5.0), 0xFFF4F1EA.toInt())
        val found = PaperFinder.findPaper(img.downscaled(360), 360)
        assertNotNull(found.reason?.text, found.quad)
    }

    @Test fun paperFillingFrameHeightIsStillCut() {
        // Như máy chủ (goc_tu_do): tờ giấy / cuốn sổ kín bề cao ảnh, hai bên còn nền — vẫn cắt, cạnh trên / dưới theo mép khung.
        val img = canvas(1000, 750, 0xFF3C3A38.toInt())
        fill(img, rect(500.0, 375.0, 560.0, 900.0, 0.0), 0xFFF4F1EA.toInt(), lines = false)    // lề trên / dưới trắng như giấy thật
        fill(img, rect(500.0, 375.0, 440.0, 560.0, 0.0), 0xFFF4F1EA.toInt())
        val q = PaperFinder.findPaper(img).quad
        assertNotNull(q)
        assertTrue(q.toString(), q!!.all { abs(it.x - 220) < 12 || abs(it.x - 780) < 12 })
        // chạm ba mép: không có gì để cắt
        val full = canvas(1000, 750, 0xFF3C3A38.toInt())
        fill(full, listOf(Pt(-50.0, -50.0), Pt(780.0, -50.0), Pt(780.0, 800.0), Pt(-50.0, 800.0)), 0xFFF4F1EA.toInt())
        assertNull(PaperFinder.findPaper(full).quad)
    }

    @Test fun paperHalfInPhoneShadowIsFound() {
        // Ảnh thật 21/11/2026: bóng điện thoại đè góc trên trái tờ A4 trên bàn gỗ tối — phần giấy trong bóng tối hơn ngưỡng giấy
        // (L ~ 0,64 phân vị 95, ngả vàng); máy chủ / app cũ không cắt.
        val img = canvas(1000, 750, 0xFF1E1A16.toInt())
        val q = rect(500.0, 380.0, 470.0, 640.0, 4.0)
        fill(img, q, 0xFFF0EEE8.toInt())
        for (y in 0 until img.height) for (x in 0 until img.width) {
            if (x + 1.3 * y > 700) continue
            val i = y * img.width + x; val p = img.argb[i]
            val r = ((p shr 16 and 0xFF) * 0.62).toInt(); val g = ((p shr 8 and 0xFF) * 0.58).toInt(); val b = ((p and 0xFF) * 0.45).toInt()
            img.argb[i] = (0xFF shl 24) or (r shl 16) or (g shl 8) or b
        }
        val found = PaperFinder.findPaper(img)
        assertNotNull(found.reason?.text, found.quad)
        near(q, found.quad!!, 12.0)
    }

    @Test fun emptyDeskHasNoPaper() {
        val found = PaperFinder.findPaper(canvas(800, 600, 0xFF3C3A38.toInt()))
        assertNull(found.quad)
        assertNotNull(found.reason)
    }

    @Test fun findsIdCardOnLightCloth() {
        val img = canvas(1200, 900, 0xFFD9D4CC.toInt())
        val q = rect(600.0, 450.0, 856.0, 540.0, 6.0)
        fill(img, q, 0xFF6E8FB8.toInt())
        val found = PaperFinder.findCard(img)
        assertNotNull(found.quad)
        near(q, found.quad!!, 15.0)
        assertTrue(PaperFinder.trueRatio(found.quad!!) in 1.45..1.72)
    }

    @Test fun roundedCardCornersAreTheVirtualSharpCorners() {
        // Thẻ góc bo bán kính 3,18 mm (như thẻ thật), nghiêng −9°: góc tìm được phải là giao hai cạnh, không nằm trên cung bo.
        val img = canvas(1200, 900, 0xFFE2DED6.toInt())
        val w = 760.0; val h = 480.0; val r = 3.18 / 85.6 * w; val deg = -9.0
        val a = Math.toRadians(deg); val c = cos(a); val s = sin(a)
        for (y in 0 until img.height) for (x in 0 until img.width) {
            val dx = x + 0.5 - 600; val dy = y + 0.5 - 450
            val u = abs(dx * c + dy * s); val v = abs(-dx * s + dy * c)
            if (u > w / 2 || v > h / 2) continue
            val cu = u - (w / 2 - r); val cv = v - (h / 2 - r)
            if (cu > 0 && cv > 0 && cu * cu + cv * cv > r * r) continue
            img.argb[y * img.width + x] = 0xFF7FA6CC.toInt()
        }
        val found = PaperFinder.findCard(img)
        assertNotNull(found.quad)
        near(rect(600.0, 450.0, w, h, deg), found.quad!!, 4.0)
    }

    @Test fun squareIsNotACard() {
        val img = canvas(1000, 800, 0xFFD9D4CC.toInt())
        fill(img, rect(500.0, 400.0, 400.0, 400.0, 0.0), 0xFF6E8FB8.toInt())
        assertNull(PaperFinder.findCard(img).quad)
    }

    @Test fun liveVerdictColours() {
        val q = rect(500.0, 375.0, 500.0, 600.0, 0.0)
        val ok = PaperFinder.Found(Geometry.ordered(q), null)
        assertEquals(LiveVerdict.Tone.GREEN, LiveVerdict.of(ok, DocumentKind.GCN, 1000, 750, 12.0, true).tone)
        // tờ giấy chiếm 40 % khung 3 MP → ~1,2 MP < 2 MP
        assertEquals(LiveVerdict.Tone.YELLOW, LiveVerdict.of(ok, DocumentKind.GCN, 1000, 750, 3.0, true).tone)
        assertEquals(LiveVerdict.Tone.ORANGE, LiveVerdict.of(PaperFinder.Found(null, PaperFinder.Reason.TWO_OBJECTS), DocumentKind.GCN, 1000, 750, 12.0, true).tone)
        assertEquals(LiveVerdict.Tone.ORANGE, LiveVerdict.of(ok, DocumentKind.GCN, 1000, 750, 12.0, false).tone)
        assertEquals(LiveVerdict.Tone.WHITE, LiveVerdict.of(null, DocumentKind.GCN, 1000, 750, 12.0, true).tone)
    }
}
