package com.stephhoang.smartdoc.core.image

import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.max
import kotlin.math.min
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Cảnh chụp thẻ ID-1 dựng giả cho test bộ tìm thẻ: thẻ "kiểu căn cước" vẽ bằng khối màu (không chữ, không ảnh, không số thật),
 * đặt nghiêng phối cảnh trên nền vải trắng sáng không đều, gỗ, tranh nhiều màu…; có bóng đổ, ngón tay che mép, nhòe và nhiễu.
 * Mỗi cảnh trả 4 góc nhọn ảo của thẻ (trên-trái → dưới-trái) để so.
 */
object CardScenes {
    class Scene(val name: String, val img: Rgb, val card: List<Pt>?)

    private const val CARD_W = 85.6
    private const val CARD_H = 54.0

    // ---- dựng cảnh

    fun whiteCloth(w: Int = 1000, h: Int = 750) = scene(
        "vải trắng sáng không đều", w, h, cardAt(w, h, 0.47, 0.44, 0.09, 7.0, 0.05), ::frontFace, shadow = true,
        bg = { x, y -> cloth(x / w, y / h, w, h) },
    )

    fun whiteClothBack(w: Int = 1000, h: Int = 750) = scene(
        "mặt sau thẻ trên vải trắng", w, h, cardAt(w, h, 0.55, 0.5, 0.1, -4.0, 0.04), ::backFace, shadow = true,
        bg = { x, y -> cloth(x / w, y / h, w, h) },
    )

    fun wood(w: Int = 1000, h: Int = 750) = scene(
        "nền gỗ", w, h, cardAt(w, h, 0.52, 0.48, 0.1, -12.0, 0.06), ::frontFace, shadow = true,
        bg = { x, y -> woodAt(x, y) },
    )

    fun painting(w: Int = 1000, h: Int = 750): Scene {
        val shapes = paintingShapes(w, h, 70, 31)
        return scene("tranh nhiều màu", w, h, cardAt(w, h, 0.45, 0.52, 0.12, 15.0, 0.05), ::frontFace, shadow = true,
            bg = { x, y -> paintingAt(shapes, x, y) })
    }

    fun smallCard(w: Int = 1000, h: Int = 750) = scene(
        "thẻ nhỏ 5 % trên thảm", w, h, cardAt(w, h, 0.62, 0.40, 0.05, 24.0, 0.03), ::frontFace, shadow = true,
        bg = { x, y -> carpet(x, y) },
    )

    fun finger(w: Int = 1000, h: Int = 750): Scene {
        val q = cardAt(w, h, 0.5, 0.47, 0.1, -6.0, 0.04)
        // ngón tay từ dưới lên, đè qua cạnh dài dưới khoảng 20 % chiều cao thẻ
        val bl = q[3]; val br = q[2]; val tl = q[0]
        val along = Pt((br.x - bl.x), (br.y - bl.y)); val up = Pt(tl.x - bl.x, tl.y - bl.y)
        val tip = bl + along * 0.42 + up * 0.2
        val base = tip + Pt(-0.15 * along.x - 1.6 * up.x, -0.15 * along.y - 1.6 * up.y)
        val r = 0.09 * q[0].dist(q[1])
        return scene("ngón tay che mép", w, h, q, ::frontFace, shadow = true, bg = { x, y -> cloth(x / w, y / h, w, h) },
            over = { x, y -> fingerAt(x, y, tip, base, r) })
    }

    /** Tay cầm thẻ từ ngoài khung vào: ngón tay chạm mép ảnh, đè lên các dòng chữ của mặt sau. */
    fun hand(w: Int = 1000, h: Int = 750): Scene {
        val q = cardAt(w, h, 0.5, 0.42, 0.12, 9.0, 0.03)
        val bl = q[3]; val br = q[2]; val tl = q[0]
        val along = Pt(br.x - bl.x, br.y - bl.y); val up = Pt(tl.x - bl.x, tl.y - bl.y)
        val tip = bl + along * 0.35 + up * 0.3
        val base = Pt(tip.x - 40, h + 60.0)
        val r = 0.1 * q[0].dist(q[1])
        return scene("tay cầm thẻ từ ngoài khung", w, h, q, ::backFace, shadow = true, bg = { x, y -> cloth(x / w, y / h, w, h) },
            over = { x, y -> fingerAt(x, y, tip, base, r) })
    }

    /**
     * Ca hỏng trên S22 14/11/2026: ảnh dọc, thẻ to (~85 % bề ngang) nghiêng 2° nằm trên trang sách tranh màu đậm (cỏ xanh,
     * hoa hồng / trắng, hình xanh dương / đen); mép trên thẻ nằm trên dải lề giấy trắng chạy suốt khung; vệt lóa tròn ở nửa
     * phải thẻ. `dense` > 0: cỏ phủ cả trên dải lề (thay mặt bàn), vân cỏ đậm gấp (1 + dense) lần — mức vân chung của ảnh vượt
     * cạnh mờ giữa thẻ và lề giấy.
     */
    fun storybook(w: Int = 750, h: Int = 1000, dense: Double = 0.0, card: Boolean = true): Scene {
        val cw = 0.85 * w
        val area = cw * cw * CARD_H / CARD_W
        val q = cardAt(w, h, 0.5, 0.47, area / (w.toDouble() * h), 2.0, 0.02)
        val top = min(q[0].y, q[1].y); val low = max(q[0].y, q[1].y)
        val shapes = storybookShapes(w, h, 17)
        val glare = 0.13 * q[0].dist(q[1])
        val name = "trang sách tranh" + (if (dense > 0) " cỏ rậm" else "") + (if (card) ", dải lề trắng sát mép trên, lóa" else " không thẻ")
        return scene(name, w, h, q.takeIf { card }, { u, v ->
            val c = frontFace(u, v)
            val d = sqrt(sq((u - 0.7) * CARD_W) + sq((v - 0.45) * CARD_H)) / CARD_W * q[0].dist(q[1]) / glare
            if (d >= 1) c else mix(c, rgb(255.0, 255.0, 255.0), (1 - d * d).coerceIn(0.0, 1.0).let { sqrt(it) })
        }, shadow = card, bg = { x, y ->
            when {
                y < top - 48 && dense == 0.0 -> scale(rgb(118.0, 98.0, 84.0), 1 + 0.06 * noise(x * 0.05, y * 0.05, 21))       // mặt bàn
                y in (top - 48)..(low + 4) -> scale(rgb(244.0, 242.0, 236.0), 1 - 0.02 * noise(x * 0.02, y * 0.02, 22))     // lề giấy trắng
                else -> storybookAt(shapes, x, y, dense)
            }
        })
    }

    /**
     * Thẻ nhạt ~36 % bề ngang trên tường trắng có hạt vân, sáng không đều (ca S22 14/11 21:08): mép thẻ chỉ chênh màu nhẹ, dải đáy thẻ
     * gần trùng màu tường (mép dưới gần như không thấy), phía trên có dải tối chạy ngang khung, bên phải vệt tối, dưới thẻ một sợi
     * dây trắng cong, vệt lóa trên ô ảnh.
     */
    fun whiteWall(w: Int = 750, h: Int = 1000, card: Boolean = true): Scene {
        val cw = 0.36 * w
        val q = cardAt(w, h, 0.37, 0.43, cw * cw * CARD_H / CARD_W / (w.toDouble() * h), -5.0, 0.03)
        val wall = rgb(234.0, 232.0, 226.0)
        val name = "tường trắng có vân, " + if (card) "thẻ nhạt mép dưới mờ, dải tối phía trên, dây" else "không thẻ"
        return scene(name, w, h, q.takeIf { card }, { u, v ->
            var c = frontFace(u, v)
            if (v in 0.84..0.875 && u in 0.30..0.90 && glyph(u, 90)) c = rgb(35.0, 38.0, 48.0)            // dòng địa chỉ dài sát đáy
            val edge = min(min(u, 1 - u) * CARD_W, min(v, 1 - v) * CARD_H)                          // mm tới mép thẻ
            if (edge < 1.5) c = mix(c, wall, 0.4 * (1 - edge / 1.5))                                    // viền thẻ nhạt dần
            if (v > 0.89) c = mix(c, wall, smooth((v - 0.89) / 0.05))                                   // dải đáy trùng màu tường
            val d = sqrt(sq((u - 0.16) * CARD_W) + sq((v - 0.52) * CARD_H)) / 7
            if (d < 1) mix(c, rgb(255.0, 255.0, 255.0), sqrt(1 - d * d)) else c                          // lóa
        }, shadow = false, bg = { x, y ->
            val fx = x / w; val fy = y / h
            val grain = 0.035 * noise(x * 0.7, y * 0.7, 31) + 0.02 * noise(x * 0.25, y * 0.25, 32) + 0.02 * noise(x * 0.04, y * 0.04, 33)
            var c = scale(wall, 1.0 - 0.12 * fx - 0.06 * sq(fy - 0.4) + grain)
            val arc = sqrt(sq(x - 0.42 * w) + sq(y - 0.98 * h)) - 0.22 * w                              // dây trắng cong
            if (y < 0.98 * h && abs(arc) < 4) c = rgb(250.0, 250.0, 248.0)
            else if (y < 0.98 * h && abs(arc) < 6) c = scale(c, 0.85)
            val stain = smooth((fx - 0.8) / 0.06) * (0.5 + 0.2 * noise(x * 0.05, y * 0.05, 34))        // vệt tối bên phải
            if (stain > 0) c = mix(c, rgb(70.0, 66.0, 62.0), stain)
            if (fy < 0.1 && fx in 0.18..0.74) c = rgb(26.0, 26.0, 30.0)                                // vật tối chạy ngang phía trên
            c
        })
    }

    fun emptyCloth(w: Int = 1000, h: Int = 750) = scene("vải trắng không thẻ", w, h, null, ::frontFace, false,
        bg = { x, y -> cloth(x / w, y / h, w, h) })

    fun emptyPainting(w: Int = 1000, h: Int = 750): Scene {
        val shapes = paintingShapes(w, h, 70, 31)
        return scene("tranh không thẻ", w, h, null, ::frontFace, false, bg = { x, y -> paintingAt(shapes, x, y) })
    }

    /** Ảnh nhòe (lấy nét trượt): làm mờ thêm σ 2,5 px. */
    fun blurred(w: Int = 1000, h: Int = 750): Scene {
        val s = whiteCloth(w, h)
        return Scene("vải trắng, ảnh nhòe", s.img.blurred(2.5), s.card)
    }

    /** Thẻ to (35 % ảnh), ô ảnh và khối chữ trên thẻ đủ lớn để thành tứ giác riêng. */
    fun bigCard(w: Int = 1000, h: Int = 750) = scene(
        "thẻ to 35 %", w, h, cardAt(w, h, 0.5, 0.5, 0.35, 3.0, 0.04), ::frontFace, shadow = true,
        bg = { x, y -> woodAt(x, y) },
    )

    fun twoCards(w: Int = 1000, h: Int = 750): Scene {
        val a = cardAt(w, h, 0.28, 0.5, 0.08, 4.0, 0.03)
        val b = cardAt(w, h, 0.72, 0.5, 0.08, -3.0, 0.03)
        val ta = homography(a, listOf(Pt(0.0, 0.0), Pt(1.0, 0.0), Pt(1.0, 1.0), Pt(0.0, 1.0)))
        val tb = homography(b, listOf(Pt(0.0, 0.0), Pt(1.0, 0.0), Pt(1.0, 1.0), Pt(0.0, 1.0)))
        return scene("hai thẻ cạnh nhau", w, h, null, ::frontFace, false, bg = { x, y -> carpet(x, y) }, over = { x, y ->
            val (u, v) = apply(ta, x, y); val (p, r) = apply(tb, x, y)
            when {
                u in 0.0..1.0 && v in 0.0..1.0 && insideRounded(u, v) -> frontFace(u, v)
                p in 0.0..1.0 && r in 0.0..1.0 && insideRounded(p, r) -> backFace(p, r)
                else -> -1
            }
        })
    }

    /** Thẻ lấn ra ngoài khung ảnh. */
    fun cutOff(w: Int = 1000, h: Int = 750) = scene(
        "thẻ chạm mép khung", w, h, cardAt(w, h, 0.12, 0.5, 0.12, 0.0, 0.0), ::frontFace, shadow = true,
        bg = { x, y -> cloth(x / w, y / h, w, h) },
    )

    fun emptyWood(w: Int = 1000, h: Int = 750) = scene("gỗ không thẻ", w, h, null, ::frontFace, false, bg = { x, y -> woodAt(x, y) })

    fun emptyCarpet(w: Int = 1000, h: Int = 750) = scene("thảm không thẻ", w, h, null, ::frontFace, false, bg = { x, y -> carpet(x, y) })

    /**
     * Cảnh ngẫu nhiên theo `seed`: nền (vải / gỗ / thảm / tranh), mặt thẻ, cỡ 5–15 %, xoay ±35°, phối cảnh, có khi ngón tay.
     * `face` thay mặt thẻ giả (thử tay bằng ảnh thẻ đã cắt nằm ngoài repo — không đưa ảnh thẻ thật vào test).
     */
    fun random(seed: Int, w: Int = 1000, h: Int = 750, face: ((Double, Double) -> Int)? = null): Scene {
        var st = seed.toLong()
        fun rnd(): Double { // splitmix64
            st += -0x61c8864680b583ebL
            var z = st
            z = (z xor (z ushr 30)) * -0x40a7b892e31b1a47L; z = (z xor (z ushr 27)) * -0x6b2fb644ecceee15L; z = z xor (z ushr 31)
            return (z ushr 11).toDouble() / (1L shl 53)
        }
        val bgKind = (rnd() * 4).toInt()
        val fake: (Double, Double) -> Int = if (rnd() < 0.7) ::frontFace else ::backFace
        val frac = 0.05 + 0.10 * rnd()
        val deg = -35 + 70 * rnd()
        val persp = 0.08 * rnd()
        val q = cardAt(w, h, 0.32 + 0.36 * rnd(), 0.34 + 0.32 * rnd(), frac, deg, persp)
        val shapes = paintingShapes(w, h, 70, seed)
        val bg: (Double, Double) -> Int = when (bgKind) {
            0 -> { x, y -> cloth(x / w, y / h, w, h) }
            1 -> { x, y -> woodAt(x, y) }
            2 -> { x, y -> carpet(x, y) }
            else -> { x, y -> paintingAt(shapes, x, y) }
        }
        val over: ((Double, Double) -> Int)? = if (rnd() < 0.3) {
            val bl = q[3]; val br = q[2]; val tl = q[0]
            val along = Pt(br.x - bl.x, br.y - bl.y); val up = Pt(tl.x - bl.x, tl.y - bl.y)
            val tip = bl + along * (0.2 + 0.6 * rnd()) + up * 0.15
            val base = tip + Pt(-1.6 * up.x, -1.6 * up.y)
            val r = 0.08 * q[0].dist(q[1]);
            { x, y -> fingerAt(x, y, tip, base, r) }
        } else null
        val name = "ngẫu nhiên $seed: nền ${listOf("vải", "gỗ", "thảm", "tranh")[bgKind]}, ${"%.0f".format(frac * 100)} %, ${"%.0f".format(deg)}°" +
            (if (over != null) ", ngón tay" else "")
        return scene(name, w, h, q, face ?: fake, shadow = true, bg = bg, over = over)
    }

    /** Các cảnh có đúng một thẻ nằm trọn trong khung — phải cắt được. */
    fun all() = listOf(whiteCloth(), whiteClothBack(), wood(), painting(), smallCard(), finger(), hand(), blurred(), bigCard(), storybook(), storybook(dense = 2.0), whiteWall())

    /** Các cảnh phải giữ toàn ảnh. */
    fun noCrop() = listOf(emptyCloth(), emptyPainting(), emptyWood(), emptyCarpet(), twoCards(), cutOff(), storybook(dense = 2.0, card = false), whiteWall(card = false))

    /** Thẻ chiếm `frac` diện tích ảnh, tâm (cx, cy) theo tỉ lệ, xoay `deg`, méo phối cảnh `persp` (góc lệch theo tỉ lệ cạnh). */
    fun cardAt(w: Int, h: Int, cx: Double, cy: Double, frac: Double, deg: Double, persp: Double): List<Pt> {
        val area = frac * w * h
        val cw = sqrt(area * CARD_W / CARD_H); val ch = area / cw
        val a = Math.toRadians(deg); val c = cos(a); val s = sin(a)
        val k = listOf(Pt(-1.0 + persp, -1.0), Pt(1.0 - persp, -1.0), Pt(1.0, 1.0), Pt(-1.0, 1.0)) // hình thang: cạnh trên ngắn hơn
        return k.map { p ->
            val x = p.x * cw / 2; val y = p.y * ch / 2
            Pt(cx * w + x * c - y * s, cy * h + x * s + y * c)
        }
    }

    private fun scene(
        name: String, w: Int, h: Int, card: List<Pt>?, face: (Double, Double) -> Int, shadow: Boolean,
        bg: (Double, Double) -> Int, over: ((Double, Double) -> Int)? = null,
    ): Scene {
        val toCard = card?.let { homography(it, listOf(Pt(0.0, 0.0), Pt(1.0, 0.0), Pt(1.0, 1.0), Pt(0.0, 1.0))) }
        val shadowQ = card?.map { Pt(it.x + 5, it.y + 6) }
        val px = IntArray(w * h)
        val ss = doubleArrayOf(0.25, 0.75)
        for (y in 0 until h) for (x in 0 until w) {
            var r = 0; var g = 0; var b = 0
            for (sy in ss) for (sx in ss) {
                val fx = x + sx; val fy = y + sy
                var c = over?.invoke(fx, fy) ?: -1
                if (c == -1 && toCard != null) {
                    val (u, v) = apply(toCard, fx, fy)
                    if (u in 0.0..1.0 && v in 0.0..1.0 && insideRounded(u, v)) c = face(u, v)
                }
                if (c == -1) {
                    c = bg(fx, fy)
                    if (shadow && shadowQ != null) {
                        val inS = Geometry.pointInConvex(Pt(fx, fy), shadowQ)
                        val d = Geometry.distanceToEdges(Pt(fx, fy), shadowQ)
                        val k = if (inS) 0.78 + 0.22 * (1 - min(1.0, d / 6)) * 0.5 else 1 - 0.22 * exp(-d / 3) * 0.5
                        c = scale(c, k)
                    }
                }
                r += c shr 16 and 0xFF; g += c shr 8 and 0xFF; b += c and 0xFF
            }
            px[y * w + x] = rgb(r / 4.0, g / 4.0, b / 4.0)
        }
        val blurred = Rgb(w, h, px).blurred(0.7)
        var seed = name.hashCode()
        for (i in blurred.argb.indices) {
            seed = seed * 1103515245 + 12345
            val n = ((seed ushr 16) and 0xFF) % 7 - 3
            val p = blurred.argb[i]
            blurred.argb[i] = rgb(((p shr 16 and 0xFF) + n).toDouble(), ((p shr 8 and 0xFF) + n).toDouble(), ((p and 0xFF) + n).toDouble())
        }
        return Scene(name, blurred, card)
    }

    // ---- mặt thẻ (khối màu, không chữ thật)

    private fun insideRounded(u: Double, v: Double): Boolean {
        val ru = 3.18 / CARD_W; val rv = 3.18 / CARD_H
        val du = max(0.0, max(ru - u, u - (1 - ru))) / ru; val dv = max(0.0, max(rv - v, v - (1 - rv))) / rv
        return du * du + dv * dv <= 1
    }

    fun frontFace(u: Double, v: Double): Int {
        val wave = 3 * sin(40 * u + 22 * v) + 2 * sin(70 * v - 15 * u)
        var r = 208 + 14 * u + wave; var g = 224 + 10 * u + wave; var b = 236 + 6 * u + wave
        val uy = v * CARD_H / CARD_W
        if (sq(u - 0.12) + sq(uy - 0.11) < sq(0.065)) { r = 196.0; g = 46.0; b = 42.0 }                       // quốc huy: tròn đỏ
        if (sq(u - 0.12) + sq(uy - 0.11) < sq(0.025)) { r = 236.0; g = 200.0; b = 60.0 }
        if (v in 0.07..0.12 && u in 0.28..0.88 && glyph(u, 60)) { r = 160.0; g = 40.0; b = 44.0 }             // dòng tiêu đề
        if (v in 0.16..0.20 && u in 0.34..0.80 && glyph(u, 70)) { r = 40.0; g = 60.0; b = 120.0 }
        if (u in 0.04..0.29 && v in 0.34..0.88) {                                                              // ô ảnh
            r = 150.0; g = 160.0; b = 170.0
            if (sq((u - 0.165) / 0.08) + sq((v - 0.55) / 0.14) < 1) { r = 205.0; g = 175.0; b = 150.0 }
            if (sq((u - 0.165) / 0.12) + sq((v - 0.92) / 0.2) < 1) { r = 60.0; g = 70.0; b = 90.0 }
        }
        for (row in 0 until 6) {
            val v0 = 0.32 + row * 0.095
            val len = 0.28 + 0.06 * ((row * 7) % 5)
            if (v in v0..(v0 + 0.04) && u in 0.34..(0.34 + len) && glyph(u, 90)) { r = 35.0; g = 38.0; b = 48.0 }
        }
        return rgb(r, g, b)
    }

    fun backFace(u: Double, v: Double): Int {
        var r = 230 + 6 * v; var g = 234 + 4 * v; var b = 236.0
        if (u in 0.70..0.94 && v in 0.08..0.46) {                                                              // ô vuông kiểu mã QR
            val cell = ((u - 0.70) / 0.24 * 21).toInt() * 31 + ((v - 0.08) / 0.38 * 21).toInt() * 17
            if ((cell * 2654435761L).toInt() ushr 29 >= 4) { r = 20.0; g = 20.0; b = 20.0 } else { r = 250.0; g = 250.0; b = 250.0 }
        }
        for (i in 0 until 2) if (u in (0.06 + 0.2 * i)..(0.22 + 0.2 * i) && v in 0.1..0.5) {                   // ô vân tay
            val ring = sin(90 * sqrt(sq(u - 0.14 - 0.2 * i) + sq(v - 0.3)))
            if (ring > 0.3) { r = 120.0; g = 120.0; b = 130.0 }
        }
        for (row in 0 until 3) {
            val v0 = 0.66 + row * 0.1
            if (v in v0..(v0 + 0.05) && u in 0.05..0.95 && glyph(u, 110)) { r = 30.0; g = 30.0; b = 30.0 }       // dòng MRZ
        }
        return rgb(r, g, b)
    }

    private fun glyph(u: Double, n: Int) = (u * n).toInt() % 3 != 2

    // ---- nền

    /** Vải trắng: sáng giữa, tối dần ra góc, nếp gấp, mép dưới là sàn tối. */
    private fun cloth(fx: Double, fy: Double, w: Int, h: Int): Int {
        val light = 1.0 - 0.28 * (sq(fx - 0.35) + sq(fy - 0.3) * 1.3) - 0.08 * fx
        val fold = 0.035 * sin(9 * fx + 4 * fy + 2 * sin(5 * fy)) + 0.02 * noise(fx * 18, fy * 18, 3)
        var c = scale(rgb(240.0, 238.0, 232.0), light + fold)
        val floor = smooth((fy - 0.92) / 0.02)
        if (floor > 0) c = mix(c, rgb(78.0 + 10 * noise(fx * 40, fy * 40, 5), 62.0, 52.0), floor)
        return c
    }

    private fun woodAt(x: Double, y: Double): Int {
        val grain = sin(y * 0.11 + 2.5 * sin(x * 0.004) + 1.8 * noise(x * 0.01, y * 0.03, 7))
        val ring = 0.5 + 0.5 * grain
        val streak = 0.12 * noise(x * 0.002, y * 0.15, 9)
        val k = 0.78 + 0.28 * ring + streak
        val plank = if (((y + 40 * sin(x * 0.001)) / 260).toInt() % 2 == 0) 1.0 else 0.9
        val seam = if (abs(((y + 40 * sin(x * 0.001)) % 260) - 0) < 2) 0.55 else 1.0
        return scale(rgb(156.0, 108.0, 66.0), k * plank * seam)
    }

    private fun carpet(x: Double, y: Double): Int {
        val n = noise(x * 0.35, y * 0.35, 11) * 0.10 + noise(x * 0.05, y * 0.05, 13) * 0.08
        return scale(rgb(150.0, 140.0, 124.0), 1 + n - 0.1 * (y / 750))
    }

    private class Shape(val kind: Int, val cx: Double, val cy: Double, val a: Double, val b: Double, val ang: Double, val color: Int)

    private fun paintingShapes(w: Int, h: Int, n: Int, seed0: Int): List<Shape> {
        var seed = seed0.toLong()
        fun rnd(): Double { seed = (seed * 6364136223846793005L + 1442695040888963407L); return ((seed ushr 11) and 0xFFFFFFL).toDouble() / 0x1000000 }
        val palette = intArrayOf(0xD8402F, 0x2F6FD8, 0xF2C230, 0x2E9E5B, 0x8A3FB8, 0xF08A24, 0x1B1B1B, 0xF5F1E6, 0x5BC8D8, 0xB8D86E)
        return List(n) {
            val kind = (rnd() * 3).toInt()
            var a = 30 + rnd() * 160; var b = 20 + rnd() * 120
            if (kind == 1) { // hình chữ nhật: tránh tỉ lệ gần thẻ
                val ratio = max(a, b) / min(a, b)
                if (ratio in 1.25..2.0) b = a * if (rnd() < 0.5) 1.0 else 0.35
            }
            if (kind == 2) { a = 120 + rnd() * 300; b = 4 + rnd() * 10 } // nét cọ
            Shape(kind, rnd() * w, rnd() * h, a, b, rnd() * Math.PI, palette[(rnd() * palette.size).toInt()])
        }
    }

    private fun paintingAt(shapes: List<Shape>, x: Double, y: Double): Int {
        var c = rgb(226.0, 214.0, 190.0)
        for (s in shapes) {
            val dx = x - s.cx; val dy = y - s.cy
            if (abs(dx) > s.a + s.b || abs(dy) > s.a + s.b) continue
            val u = dx * cos(s.ang) + dy * sin(s.ang); val v = -dx * sin(s.ang) + dy * cos(s.ang)
            val inside = when (s.kind) {
                0 -> sq(u / s.a) + sq(v / s.b) <= 1
                else -> abs(u) <= s.a / 2 && abs(v) <= s.b / 2
            }
            if (inside) c = scale(s.color or (0xFF shl 24), 0.92 + 0.08 * sin(u * 0.05))
        }
        return c
    }

    /** Trang sách tranh: cỏ xanh đậm có vân lá, hoa hồng / trắng, hình hoạt hình xanh dương viền đen. */
    private fun storybookShapes(w: Int, h: Int, seed0: Int): List<Shape> {
        var seed = seed0.toLong()
        fun rnd(): Double { seed = (seed * 6364136223846793005L + 1442695040888963407L); return ((seed ushr 11) and 0xFFFFFFL).toDouble() / 0x1000000 }
        val out = ArrayList<Shape>()
        repeat(60) { // hoa: viền tối rồi cánh hồng / trắng
            val cx = rnd() * w; val cy = rnd() * h; val r = 10 + rnd() * 22
            val col = if (rnd() < 0.5) 0xF07AB0 else 0xFAF6F0
            out.add(Shape(0, cx, cy, r + 2, r + 2, 0.0, 0x203018))
            out.add(Shape(0, cx, cy, r, r, 0.0, col))
            out.add(Shape(0, cx, cy, r * 0.3, r * 0.3, 0.0, 0xF2C230))
        }
        repeat(8) { // hình hoạt hình: khối xanh dương viền đen
            val cx = rnd() * w; val cy = rnd() * h; val a = 40 + rnd() * 90; val b = 30 + rnd() * 70; val ang = rnd() * Math.PI
            out.add(Shape(0, cx, cy, a + 5, b + 5, ang, 0x141414))
            out.add(Shape(0, cx, cy, a, b, ang, 0x2F6FD8))
        }
        return out
    }

    private fun storybookAt(shapes: List<Shape>, x: Double, y: Double, dense: Double): Int {
        val blade = 0.5 + 0.5 * sin(x * 0.9 + 3 * noise(x * 0.05, y * 0.02, 31))
        var c = scale(rgb(46.0, 112.0, 40.0), 0.8 + 0.3 * (1 + dense) * blade + 0.1 * (1 + dense) * noise(x * 0.1, y * 0.1, 32))
        for (s in shapes) {
            val dx = x - s.cx; val dy = y - s.cy
            if (abs(dx) > s.a + s.b || abs(dy) > s.a + s.b) continue
            val u = dx * cos(s.ang) + dy * sin(s.ang); val v = -dx * sin(s.ang) + dy * cos(s.ang)
            if (sq(u / s.a) + sq(v / s.b) <= 1) c = s.color or (0xFF shl 24)
        }
        return c
    }

    private fun fingerAt(x: Double, y: Double, tip: Pt, base: Pt, r: Double): Int {
        val d = base - tip
        val len2 = d.x * d.x + d.y * d.y
        val t = (((x - tip.x) * d.x + (y - tip.y) * d.y) / len2).coerceIn(0.0, 1.0)
        val dist = Pt(x, y).dist(tip + d * t)
        if (dist > r) return -1
        val shade = 0.75 + 0.25 * sqrt(1 - sq(dist / r))
        return scale(rgb(224.0, 172.0, 142.0), shade)
    }

    // ---- tiện ích

    /** Ma trận chiếu 3×3 (h33 = 1) đưa 4 điểm `src` về `dst`. */
    fun homography(src: List<Pt>, dst: List<Pt>): DoubleArray {
        val a = Array(8) { DoubleArray(9) }
        for (i in 0 until 4) {
            val (x, y) = src[i]; val (u, v) = dst[i]
            a[2 * i] = doubleArrayOf(x, y, 1.0, 0.0, 0.0, 0.0, -u * x, -u * y, u)
            a[2 * i + 1] = doubleArrayOf(0.0, 0.0, 0.0, x, y, 1.0, -v * x, -v * y, v)
        }
        for (c in 0 until 8) {
            val p = (c until 8).maxBy { abs(a[it][c]) }
            val t = a[c]; a[c] = a[p]; a[p] = t
            for (r in 0 until 8) if (r != c) {
                val f = a[r][c] / a[c][c]
                for (k in c..8) a[r][k] -= f * a[c][k]
            }
        }
        return DoubleArray(9) { if (it == 8) 1.0 else a[it][8] / a[it][it] }
    }

    private fun apply(m: DoubleArray, x: Double, y: Double): Pair<Double, Double> {
        val z = m[6] * x + m[7] * y + m[8]
        return (m[0] * x + m[1] * y + m[2]) / z to (m[3] * x + m[4] * y + m[5]) / z
    }

    private fun sq(v: Double) = v * v
    private fun smooth(t: Double) = t.coerceIn(0.0, 1.0).let { it * it * (3 - 2 * it) }
    private fun rgb(r: Double, g: Double, b: Double) =
        (0xFF shl 24) or (r.toInt().coerceIn(0, 255) shl 16) or (g.toInt().coerceIn(0, 255) shl 8) or b.toInt().coerceIn(0, 255)
    private fun scale(c: Int, k: Double) = rgb((c shr 16 and 0xFF) * k, (c shr 8 and 0xFF) * k, (c and 0xFF) * k)
    private fun mix(a: Int, b: Int, t: Double) = rgb(
        (a shr 16 and 0xFF) * (1 - t) + (b shr 16 and 0xFF) * t, (a shr 8 and 0xFF) * (1 - t) + (b shr 8 and 0xFF) * t, (a and 0xFF) * (1 - t) + (b and 0xFF) * t,
    )

    /** Nhiễu giá trị trơn trong [-1, 1]. */
    private fun noise(x: Double, y: Double, seed: Int): Double {
        val x0 = floor(x).toInt(); val y0 = floor(y).toInt()
        val tx = x - x0; val ty = y - y0
        fun h(i: Int, j: Int): Double {
            var n = i * 374761393 + j * 668265263 + seed * 144269504
            n = (n xor (n ushr 13)) * 1274126177
            return ((n xor (n ushr 16)) and 0xFFFF) / 32767.5 - 1
        }
        val sx = tx * tx * (3 - 2 * tx); val sy = ty * ty * (3 - 2 * ty)
        val a = h(x0, y0) + (h(x0 + 1, y0) - h(x0, y0)) * sx
        val b = h(x0, y0 + 1) + (h(x0 + 1, y0 + 1) - h(x0, y0 + 1)) * sx
        return a + (b - a) * sy
    }
}
