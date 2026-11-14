package com.stephhoang.smartdoc.core.image

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Bộ tìm thẻ ID-1 trên cảnh chụp dựng giả ([CardScenes]: thẻ khối màu, không chữ / ảnh / số thật) — các ca hỏng trên điện
 * thoại thật 14/11/2026: vải trắng sáng không đều có sàn tối ở mép, tranh nhiều màu, thẻ nhỏ, ngón tay che mép.
 */
class CardFinderTest {
    companion object {
        private val crop by lazy { CardScenes.all() }
        private val keep by lazy { CardScenes.noCrop() }
        private const val LIVE = 360
    }

    /** Lệch góc lớn nhất (điểm ảnh của cảnh 1000 px); `k` = tỉ lệ ảnh đã tìm so với cảnh. */
    private fun err(card: List<Pt>, got: List<Pt>, k: Double = 1.0) =
        Geometry.ordered(card).zip(got).maxOf { (a, b) -> a.dist(Pt(b.x / k, b.y / k)) }

    @Test fun cropsCardOnEveryBackground() {
        for (s in crop) {
            val f = PaperFinder.findCard(s.img)
            assertNotNull("${s.name}: ${f.reason?.text}", f.quad)
            val e = err(s.card!!, f.quad!!)
            assertTrue("${s.name}: lệch ${"%.1f".format(e)} px", e <= 4.0)
        }
    }

    @Test fun liveFrameFindsTheSameCard() {
        val k = LIVE / 1000.0
        for (s in crop) {
            val f = PaperFinder.findCard(s.img.downscaled(LIVE), LIVE)
            assertNotNull("${s.name}: ${f.reason?.text}", f.quad)
            val e = err(s.card!!, f.quad!!, k)
            assertTrue("${s.name}: lệch ${"%.1f".format(e)} px", e <= 8.0)
        }
    }

    @Test fun keepsWholeImageWhenUnsure() {
        for (s in keep) {
            assertNull(s.name, PaperFinder.findCard(s.img).quad)
            assertNull("${s.name} (khung trực tiếp)", PaperFinder.findCard(s.img.downscaled(LIVE), LIVE).quad)
        }
    }

    @Test fun twoCardsAreNotGuessed() {
        assertEquals(PaperFinder.Reason.TWO_OBJECTS, PaperFinder.findCard(CardScenes.twoCards().img).reason)
    }

    @Test fun randomScenesNeverCropWrong() {
        // Nền vải / gỗ / thảm / tranh, mặt trước / sau, cỡ 5–15 %, xoay ±35°, phối cảnh, ngón tay: có thể giữ toàn ảnh
        // (tranh dày đặc), nhưng đã cắt thì phải đúng.
        val n = 16
        var cropped = 0
        for (seed in 1..n) {
            val s = CardScenes.random(seed)
            val q = PaperFinder.findCard(s.img).quad ?: continue
            val e = err(s.card!!, q)
            assertTrue("${s.name}: lệch ${"%.1f".format(e)} px", e <= 4.0)
            cropped++
        }
        assertTrue("chỉ cắt $cropped / $n", cropped >= n * 0.85)
    }

    @Test fun maxAreaQuadPicksTheCorners() {
        // Bao lồi của hình chữ nhật góc bo: đỉnh xuất phát (điểm trái nhất) nằm giữa cung bo, không được cắt góc.
        val pts = ArrayList<Pt>()
        val r = 8.0
        for ((cx, cy, a0) in listOf(Triple(r, r, 180.0), Triple(200 - r, r, 270.0), Triple(200 - r, 126 - r, 0.0), Triple(r, 126 - r, 90.0)))
            for (d in 0..90 step 10) { val a = Math.toRadians(a0 + d); pts.add(Pt(cx + r * kotlin.math.cos(a), cy + r * kotlin.math.sin(a))) }
        val q = Geometry.ordered(PaperFinder.maxAreaQuad(Geometry.hull(pts)))
        val want = listOf(Pt(0.0, 0.0), Pt(200.0, 0.0), Pt(200.0, 126.0), Pt(0.0, 126.0))
        for (i in 0 until 4) assertTrue("góc $i: ${q[i]}", q[i].dist(want[i]) <= r)
    }
}
