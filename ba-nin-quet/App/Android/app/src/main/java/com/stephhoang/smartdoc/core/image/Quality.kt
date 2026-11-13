package com.stephhoang.smartdoc.core.image

import com.stephhoang.smartdoc.core.DocumentKind
import kotlin.math.max

/**
 * Chấm chất lượng ảnh như máy chủ tiếp nhận Bá Nin: `anh.cham_anh` cho trang (ít điểm ảnh / mờ / tối) và `cccd.danh_gia`
 * cho ảnh thẻ (mờ / lóa / thẻ nhỏ / chạm mép / tối). Rỗng là đạt. Chỉ là lời nhắc, không chặn lưu.
 */
object Quality {
    /** Triệu điểm ảnh tối thiểu của trang đã lưu (mức của SmartDoc Scanner). */
    fun minMegapixels(kind: DocumentKind) = if (kind == DocumentKind.GCN) 2.0 else 0.5
    const val MEASURE_PX = 1200
    const val SHARP_MIN = 40.0
    const val BRIGHT_MIN = 110.0

    const val LOW_PIXELS = "ít điểm ảnh, đưa máy lại gần"
    const val BLURRY = "ảnh mờ"
    const val DARK = "ảnh tối"

    data class Measure(val sharpness: Double, val brightness: Double)

    /** `do_anh`: phân vị 90 phương sai Laplacian theo ô 6 × 8, phân vị 90 độ sáng, trên ảnh xám cạnh dài ≤ 1200. */
    fun measure(img: Rgb): Measure {
        val g = img.downscaled(MEASURE_PX).gray()
        if (g.width < 30 || g.height < 30) return Measure(0.0, g.v.average())
        val lap = g.laplacian()
        val tiles = FloatArray(48)
        var k = 0
        for (r in 0 until 6) for (c in 0 until 8) {
            tiles[k++] = lap.variance(c * lap.width / 8, r * lap.height / 6, (c + 1) * lap.width / 8, (r + 1) * lap.height / 6).toFloat()
        }
        return Measure(Plane.percentileOf(tiles, 90.0).toDouble(), g.percentile(90.0).toDouble())
    }

    /** Lời nhắc cho một trang đã lưu, `width × height` là cỡ trang lưu. */
    fun pageWarnings(img: Rgb, kind: DocumentKind, width: Int = img.width, height: Int = img.height): List<String> {
        val out = ArrayList<String>()
        if (width.toDouble() * height < minMegapixels(kind) * 1_000_000) out += LOW_PIXELS
        val m = measure(img)
        if (m.sharpness < SHARP_MIN) out += BLURRY
        if (m.brightness < BRIGHT_MIN) out += DARK
        return out
    }

    // ---- thẻ

    const val CARD_SHARP_MIN = 25.0
    const val CARD_GLARE_MAX = 0.012
    const val CARD_SMALL_PX = 800.0
    const val CARD_DARK = 70.0
    const val CORNER_RADIUS = 3.18 / 85.6

    /** `danh_gia`: `card` là thẻ đã nắn (chưa làm rõ), `quad` là 4 góc thẻ trên ảnh chụp cỡ `photoW × photoH`. */
    fun cardWarnings(card: Rgb, quad: List<Pt>, photoW: Int, photoH: Int): List<String> {
        val out = ArrayList<String>()
        val g = card.gray()
        val lap = g.laplacian()
        val tiles = ArrayList<Float>()
        for (r in 1 until 5) for (c in 1 until 7) {
            tiles += lap.variance(c * lap.width / 8, r * lap.height / 6, (c + 1) * lap.width / 8, (r + 1) * lap.height / 6).toFloat()
        }
        if (Plane.percentileOf(tiles.toFloatArray(), 90.0) < CARD_SHARP_MIN) out += BLURRY
        if (glare(card) > CARD_GLARE_MAX) out += "lóa đèn trên thẻ"
        val longest = (0 until 4).maxOf { quad[it].dist(quad[(it + 1) % 4]) }
        if (longest < CARD_SMALL_PX) out += "thẻ nhỏ quá, đưa máy lại gần"
        val le = 0.45 * CORNER_RADIUS * longest
        if (quad.any { it.x < -le || it.y < -le || it.x > photoW - 1 + le || it.y > photoH - 1 + le }) out += "thẻ chạm mép ảnh, chụp lùi ra"
        if (g.v.average() < CARD_DARK) out += DARK
        return out
    }

    /** Phần mặt thẻ cháy sáng thành mảng: cả ba kênh ≥ 252 ở ≥ 90 % ô 15 × 15 quanh điểm. */
    fun glare(card: Rgb): Double {
        val w = card.width; val h = card.height
        val hot = IntArray((w + 1) * (h + 1))   // tổng tích lũy 2 chiều
        for (y in 0 until h) {
            var row = 0
            for (x in 0 until w) {
                val i = y * w + x
                if (minOf(card.r(i), card.g(i), card.b(i)) >= 252) row++
                hot[(y + 1) * (w + 1) + x + 1] = hot[y * (w + 1) + x + 1] + row
            }
        }
        var n = 0
        for (y in 0 until h) for (x in 0 until w) {
            val x0 = max(0, x - 7); val y0 = max(0, y - 7); val x1 = minOf(w, x + 8); val y1 = minOf(h, y + 8)
            val s = hot[y1 * (w + 1) + x1] - hot[y0 * (w + 1) + x1] - hot[y1 * (w + 1) + x0] + hot[y0 * (w + 1) + x0]
            if (s >= 0.9 * 225) n++
        }
        return n.toDouble() / (w * h)
    }
}

/**
 * Màu khung giấy trên camera, như `LiveFrame` của app iPhone: xanh = sẽ cắt theo giấy, vàng = cắt nhưng ít điểm ảnh,
 * cam = giữ toàn ảnh (kèm lý do), trắng = chưa có kết quả.
 */
object LiveVerdict {
    enum class Tone { WHITE, GREEN, YELLOW, ORANGE }

    data class Verdict(val tone: Tone, val text: String)

    /**
     * `found` tìm trên khung phân tích cỡ `frameW × frameH`; `captureMegapixels` là cỡ ảnh sẽ chụp. Ảnh sau cắt ước theo
     * phần diện tích tứ giác trong khung.
     */
    fun of(found: PaperFinder.Found?, kind: DocumentKind, frameW: Int, frameH: Int, captureMegapixels: Double, cropOn: Boolean): Verdict {
        if (!cropOn) return Verdict(Tone.ORANGE, "Giữ toàn ảnh (đã tắt cắt theo giấy)")
        if (found == null) return Verdict(Tone.WHITE, "")
        val q = found.quad ?: return Verdict(Tone.ORANGE, "Giữ toàn ảnh: ${found.reason?.text ?: "không thấy tờ giấy"}")
        val share = Geometry.area(q) / (frameW.toDouble() * frameH)
        val mp = share * captureMegapixels
        return if (kind == DocumentKind.GT || mp >= Quality.minMegapixels(kind)) {
            Verdict(Tone.GREEN, if (kind == DocumentKind.GT) "Cắt theo thẻ" else "Cắt theo tờ giấy")
        } else {
            Verdict(Tone.YELLOW, "Cắt được nhưng ít điểm ảnh (~%.1f MP), đưa máy lại gần".format(mp))
        }
    }
}
