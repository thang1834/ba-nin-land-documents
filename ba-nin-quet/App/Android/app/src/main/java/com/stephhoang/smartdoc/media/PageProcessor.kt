package com.stephhoang.smartdoc.media

import android.graphics.Bitmap
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.image.PaperFinder
import com.stephhoang.smartdoc.core.image.Pt
import com.stephhoang.smartdoc.core.image.Quality
import kotlin.math.max

/**
 * Xử lý một ảnh vừa chụp trước khi lưu: GCN cắt / nắn theo tờ giấy, GT cắt theo thẻ ID-1 về 1012 × 638 (như máy chủ Bá Nin),
 * chấm chất lượng. Cắt được thì giữ thêm ảnh gốc toàn khung (hoàn tác / cắt lại được, không xuất).
 */
object PageProcessor {
    /** Cạnh dài tối đa của ảnh lưu (ảnh camera 12–48 MP thu về đây; GCN 4000 px ≈ 12 MP). */
    const val MAX_SIDE = 4000
    val CARD_PX = 1012 to 638
    const val LEM_PX = 6

    data class Result(
        val page: ByteArray,
        val width: Int,
        val height: Int,
        /** Ảnh gốc toàn khung khi đã cắt; null khi giữ toàn ảnh. */
        val original: ByteArray?,
        val warnings: List<String>,
        /** Lý do không cắt (null khi đã cắt hoặc đã tắt cắt). */
        val keptReason: String?,
    )

    fun process(bytes: ByteArray, kind: DocumentKind, crop: Boolean): Result? {
        val full = Images.decode(bytes, MAX_SIDE) ?: return null
        val originalJpeg = Images.jpeg(full, 92)
        if (!crop) return whole(full, originalJpeg, kind, null)
        val work = Images.fit(full, PaperFinder.WORK_PX)
        val k = full.width.toDouble() / work.width
        val rgb = Images.toRgb(work)
        return if (kind == DocumentKind.GT) {
            val found = PaperFinder.findCard(rgb)
            val q = found.quad?.map { Pt(it.x * k, it.y * k) } ?: return whole(full, originalJpeg, kind, found.reason?.text)
            val (rw, rh) = PaperFinder.warpSize(q)
            val (cw, ch) = if (rw >= rh) CARD_PX else CARD_PX.second to CARD_PX.first
            // Khung nằm giữa vệt mờ của mép thẻ, nửa ngoài còn lẫn nền / bóng: lẹm LEM_PX mỗi cạnh rồi đưa về đúng cỡ (như `quet_the` của Bá Nin).
            var card = Images.warp(full, q, cw, ch).let {
                android.graphics.Bitmap.createScaledBitmap(android.graphics.Bitmap.createBitmap(it, LEM_PX, LEM_PX, cw - 2 * LEM_PX, ch - 2 * LEM_PX), cw, ch, true)
            }
            if (ch > cw) card = Images.rotate(card, -90)
            val warnings = Quality.cardWarnings(Images.toRgb(card), q, full.width, full.height)
            val out = Images.roundCardCorners(card)
            Result(Images.jpeg(out, 92), out.width, out.height, originalJpeg, warnings, null)
        } else {
            val found = PaperFinder.findPaper(rgb)
            val q = found.quad?.map { Pt(it.x * k, it.y * k) } ?: return whole(full, originalJpeg, kind, found.reason?.text)
            val g = PaperFinder.grown(q, full.width, full.height)
            val (w, h) = PaperFinder.warpSize(g)
            val page = Images.warp(full, g, w, h)
            val jpeg = Images.jpeg(page, 90)
            Result(jpeg, w, h, originalJpeg, warnings(page, kind), null)
        }
    }

    private fun whole(full: Bitmap, jpeg: ByteArray, kind: DocumentKind, reason: String?) =
        Result(jpeg, full.width, full.height, null, warnings(full, kind), reason)

    private fun warnings(bmp: Bitmap, kind: DocumentKind): List<String> {
        val small = Images.fit(bmp, max(Quality.MEASURE_PX, 1))
        return Quality.pageWarnings(Images.toRgb(small), kind, bmp.width, bmp.height)
    }
}
