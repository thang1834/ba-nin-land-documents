package com.stephhoang.smartdoc.core.image

import kotlin.math.abs
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/**
 * Tìm tờ giấy (GCN) hoặc thẻ căn cước trên ảnh chụp — chuyển từ `scripts/may_chu/cat_giay.py` và phần tìm khung theo màu của
 * `cccd.py` (Bá Nin). Không chắc thì không cắt (giữ toàn ảnh) và trả lý do: cắt sai mất chữ còn tệ hơn để thừa nền.
 */
object PaperFinder {
    const val WORK_PX = 1000            // CAT_PX: tìm khung trên ảnh thu về cạnh dài này
    const val MIN_AREA = 0.04           // DIEN_TICH_MIN
    const val SIMILAR = 0.5             // TUONG_DUONG
    const val NEAR_EDGE = 0.005         // SAT_MEP
    const val SOLID = 0.85              // DAC
    const val EDGE_REAL = 0.6           // NGUONG_MEP
    const val EDGE_REAL_SIDE = 0.4      // NGUONG_MEP_CANH
    const val COLOR_STEP = 18f          // CHENH_MAU
    const val POINTS_PER_SIDE = 24      // DIEM_MOI_CANH
    const val OUTER_BAND = 0.03         // DAI_NGOAI
    const val OUTER_EDGE_RATIO = 0.15   // TI_NGOAI
    const val BG_THRESHOLD = 25f        // NGUONG_NEN
    const val OUTER_OBJECT = 0.15       // VAT_NGOAI
    const val OUTER_DENSITY = 0.005     // MAT_DO_NGOAI
    const val GROW = 0.015              // NOI

    const val CARD_RATIO = 85.6 / 54
    const val CARD_RATIO_LOG = 0.2      // LECH_TY_LE
    const val CARD_MIN_AREA = 0.02
    val CARD_BG_THRESHOLDS = floatArrayOf(10f, 15f, 20f, 28f, 38f, 50f)

    enum class Reason(val text: String) {
        NOT_FOUND("không thấy tờ giấy"),
        TWO_OBJECTS("có hai vật cỡ tương đương"),
        NOT_QUAD("tờ giấy không ra tứ giác"),
        TOUCHES_EDGE("tờ giấy chạm mép khung ảnh"),
        WEAK_EDGE("mép tờ giấy không rõ"),
        OUTSIDE("ngoài khung còn chữ hoặc trang khác"),
        NO_CARD("không thấy viền thẻ"),
    }

    /** Kết quả: 4 góc trên ảnh vào (trên-trái → dưới-trái), hoặc null + lý do. */
    data class Found(val quad: List<Pt>?, val reason: Reason?) {
        val ok get() = quad != null
    }

    /** Dữ liệu dùng chung cho các phép kiểm, tính một lần trên ảnh nhỏ. */
    private class Work(val small: Rgb, val s: Double) {
        val w = small.width
        val h = small.height
        val lab: Array<Plane> by lazy { small.blurred(2 * s).lab() }
        val bgDist: Plane by lazy { backgroundDistance(small, 4 * s, max(2, (12 * s).roundToInt())) }
        val edges: Mask by lazy { edgeMask(small.gray().gaussian(1.1 * s), 50f, 150f) }
        fun k(size: Int) = max(1, (size * s).roundToInt()).let { if (it % 2 == 0) it + 1 else it }
    }

    private fun work(img: Rgb, side: Int): Pair<Work, Double> {
        val k = min(1.0, side.toDouble() / max(img.width, img.height))
        val small = img.downscaled(side)
        return Work(small, max(small.width, small.height) / WORK_PX.toDouble()) to k
    }

    /** Tìm tờ giấy. `side` nhỏ hơn 1000 dùng cho khung trực tiếp trên camera (nhanh hơn, cùng quy tắc). */
    fun findPaper(img: Rgb, side: Int = WORK_PX): Found {
        val (wk, k) = work(img, side)
        var reason: Reason? = null
        for (mask in paperMasks(wk)) {
            val (q, r) = examine(mask, wk)
            if (q != null) return Found(q.map { Pt(it.x / k, it.y / k) }, null)
            if (reason == null || reason == Reason.NOT_FOUND) reason = r
        }
        return Found(null, reason ?: Reason.NOT_FOUND)
    }

    /** Tìm thẻ ID-1 (85,6 × 54 mm) theo màu khác nền, như khung theo màu của `cccd.tim_the`. */
    fun findCard(img: Rgb, side: Int = WORK_PX): Found {
        val (wk, k) = work(img, side)
        val masks = sequence {
            yield(otsuBackgroundMask(wk))
            for (t in CARD_BG_THRESHOLDS) yield(threshold(wk.bgDist, t).close(wk.k(15)).open(wk.k(7)))
        }
        for (mask in masks) {
            val filled = fillHoles(mask)
            val comps = filled.components().filter { it.area >= CARD_MIN_AREA * wk.w * wk.h }
            for (c in comps.take(3)) {
                if (touchesEdge(c, wk)) continue
                val q = quadOf(c) ?: continue
                if (abs(ln(trueRatio(q) / CARD_RATIO)) > CARD_RATIO_LOG) continue
                return Found(q.map { Pt(it.x / k, it.y / k) }, null)
            }
        }
        return Found(null, Reason.NO_CARD)
    }

    /** Tỉ lệ cạnh dài / cạnh ngắn của tứ giác (trung bình hai cặp cạnh đối). */
    fun trueRatio(q: List<Pt>): Double {
        val a = (q[0].dist(q[1]) + q[2].dist(q[3])) / 2
        val b = (q[1].dist(q[2]) + q[3].dist(q[0])) / 2
        return max(a, b) / max(1e-9, min(a, b))
    }

    private fun paperMasks(wk: Work) = sequence {
        val gray = wk.small.gray().gaussian(1.4 * wk.s)
        val t = otsu(gray.v)
        yield(threshold(gray, t).close(wk.k(15)).open(wk.k(7)))
        yield(threshold(wk.bgDist, BG_THRESHOLD).close(wk.k(15)).open(wk.k(7)))
        yield(wk.edges.dilate(3).dilate(3))
    }

    private fun touchesEdge(c: Component, wk: Work): Boolean {
        val le = NEAR_EDGE * max(wk.w, wk.h)
        return c.minX <= le || c.minY <= le || c.maxX + 1 >= wk.w - 1 - le || c.maxY + 1 >= wk.h - 1 - le
    }

    /** Vùng → tứ giác lồi (bao lồi rồi Douglas–Peucker với ε 1–5 % chu vi), đủ đặc. */
    private fun quadOf(c: Component): List<Pt>? {
        val hull = Geometry.hull(c.boundary)
        if (hull.size < 4) return null
        val per = Geometry.perimeter(hull)
        for (e in doubleArrayOf(0.01, 0.02, 0.03, 0.04, 0.05)) {
            val g = Geometry.approxClosed(hull, e * per)
            if (g.size == 4) {
                if (c.area < SOLID * Geometry.area(g)) return null
                return refine(Geometry.ordered(g), c.boundary)
            }
        }
        return null
    }

    /**
     * Khớp lại từng cạnh bằng đường thẳng qua các điểm viền nằm giữa cạnh (bỏ 15 % hai đầu), rồi lấy giao điểm hai cạnh kề làm
     * góc. Góc bo tròn (thẻ ID-1, giấy quăn góc) làm Douglas–Peucker đặt góc lệch vào cung bo; giao hai cạnh thẳng cho đúng
     * góc nhọn ảo. Cạnh không đủ điểm hay góc mới lệch quá xa thì giữ góc cũ.
     */
    fun refine(q: List<Pt>, boundary: List<Pt>): List<Pt> {
        val lines = (0 until 4).map { i ->
            val a = q[i]; val b = q[(i + 1) % 4]
            val len = a.dist(b)
            val dx = (b.x - a.x) / len; val dy = (b.y - a.y) / len
            val band = max(2.0, 0.03 * len)
            val pts = boundary.filter { p ->
                val t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / len
                val d = abs((p.x - a.x) * dy - (p.y - a.y) * dx)
                t in 0.15..0.85 && d <= band
            }
            if (pts.size < 8) null else fitLine(pts)
        }
        val minSide = (0 until 4).minOf { q[it].dist(q[(it + 1) % 4]) }
        return List(4) { i ->
            val l1 = lines[(i + 3) % 4]; val l2 = lines[i]
            val p = if (l1 != null && l2 != null) intersect(l1, l2) else null
            if (p != null && p.dist(q[i]) <= 0.12 * minSide) p else q[i]
        }
    }

    /** Đường thẳng tổng bình phương nhỏ nhất: (điểm giữa, hướng). */
    private fun fitLine(pts: List<Pt>): Pair<Pt, Pt> {
        val mx = pts.sumOf { it.x } / pts.size; val my = pts.sumOf { it.y } / pts.size
        var sxx = 0.0; var syy = 0.0; var sxy = 0.0
        for (p in pts) { val x = p.x - mx; val y = p.y - my; sxx += x * x; syy += y * y; sxy += x * y }
        val angle = 0.5 * kotlin.math.atan2(2 * sxy, sxx - syy)
        return Pt(mx, my) to Pt(kotlin.math.cos(angle), kotlin.math.sin(angle))
    }

    private fun intersect(l1: Pair<Pt, Pt>, l2: Pair<Pt, Pt>): Pt? {
        val (p, r) = l1; val (s, u) = l2
        val den = r.x * u.y - r.y * u.x
        if (abs(den) < 1e-9) return null
        val t = ((s.x - p.x) * u.y - (s.y - p.y) * u.x) / den
        return Pt(p.x + r.x * t, p.y + r.y * t)
    }

    private fun examine(mask: Mask, wk: Work): Pair<List<Pt>?, Reason> {
        val filled = fillHoles(mask)
        val comps = filled.components().filter { it.area >= MIN_AREA * wk.w * wk.h }
        if (comps.isEmpty()) return null to Reason.NOT_FOUND
        if (comps.size >= 2 && comps[1].area >= SIMILAR * comps[0].area) return null to Reason.TWO_OBJECTS
        if (touchesEdge(comps[0], wk)) return null to Reason.TOUCHES_EDGE
        val q = quadOf(comps[0]) ?: return null to Reason.NOT_QUAD
        val step = edgeContrast(wk.lab, q)
        if (step.sum() / 4 < EDGE_REAL || step.min() < EDGE_REAL_SIDE) return null to Reason.WEAK_EDGE
        if (somethingOutside(wk, q)) return null to Reason.OUTSIDE
        return q to Reason.NOT_FOUND
    }

    /** Phần điểm trên từng cạnh có màu Lab hai phía chênh ≥ COLOR_STEP (`_ti_le_chenh`). */
    fun edgeContrast(lab: Array<Plane>, q: List<Pt>): DoubleArray {
        val w = lab[0].width; val h = lab[0].height
        val cx = q.sumOf { it.x } / 4; val cy = q.sumOf { it.y } / 4
        val lens = DoubleArray(4) { q[it].dist(q[(it + 1) % 4]) }
        val d = max(4.0, 0.02 * lens.min())
        return DoubleArray(4) { i ->
            val a = q[i]; val b = q[(i + 1) % 4]
            val dx = (b.x - a.x) / max(lens[i], 1e-9); val dy = (b.y - a.y) / max(lens[i], 1e-9)
            var nx = -dy; var ny = dx
            if (((a.x + b.x) / 2 - cx) * nx + ((a.y + b.y) / 2 - cy) * ny < 0) { nx = -nx; ny = -ny }
            var hits = 0
            for (j in 0 until POINTS_PER_SIDE) {
                val t = 0.1 + 0.8 * j / (POINTS_PER_SIDE - 1)
                val px = a.x + (b.x - a.x) * t; val py = a.y + (b.y - a.y) * t
                val ix = (px - nx * d).roundToInt(); val iy = (py - ny * d).roundToInt()
                val ox = (px + nx * d).roundToInt(); val oy = (py + ny * d).roundToInt()
                if (ix < 0 || iy < 0 || ox < 0 || oy < 0 || ix >= w || ox >= w || iy >= h || oy >= h) continue
                var s = 0f
                for (c in 0..2) { val diff = lab[c][ix, iy] - lab[c][ox, oy]; s += diff * diff }
                if (sqrt(s) >= COLOR_STEP) hits++
            }
            hits.toDouble() / POINTS_PER_SIDE
        }
    }

    /** Ngoài tứ giác còn chữ / trang khác (`_con_ngoai`). */
    private fun somethingOutside(wk: Work, q: List<Pt>): Boolean {
        val band = OUTER_BAND * max(wk.w, wk.h)
        var outN = 0; var outBg = 0; var outEdge = 0; var inN = 0; var inEdge = 0
        for (y in 0 until wk.h) for (x in 0 until wk.w) {
            val p = Pt(x + 0.5, y + 0.5)
            val inside = Geometry.pointInConvex(p, q)
            val far = Geometry.distanceToEdges(p, q) > band
            if (!far) continue
            val i = y * wk.w + x
            if (inside) { inN++; if (wk.edges.on[i]) inEdge++ } else {
                outN++; if (wk.edges.on[i]) outEdge++; if (wk.bgDist.v[i] > BG_THRESHOLD) outBg++
            }
        }
        if (outN < 0.05 * wk.w * wk.h || inN == 0) return false
        if (outBg.toDouble() / outN >= OUTER_OBJECT) return true
        val dOut = outEdge.toDouble() / outN; val dIn = inEdge.toDouble() / inN
        return dOut >= OUTER_DENSITY && dOut >= OUTER_EDGE_RATIO * dIn
    }

    // ---- mặt nạ

    fun threshold(p: Plane, t: Float) = Mask(p.width, p.height, BooleanArray(p.v.size) { p.v[it] > t })

    /** Khoảng cách Lab tới màu nền = trung vị dải mép ảnh (`_kc_nen`). */
    fun backgroundDistance(img: Rgb, sigma: Double, band: Int): Plane {
        val lab = img.blurred(sigma).lab()
        val w = img.width; val h = img.height
        val idx = ArrayList<Int>()
        for (y in 0 until h) for (x in 0 until w) if (y < band || y >= h - band || x < band || x >= w - band) idx.add(y * w + x)
        val med = FloatArray(3) { c -> Plane.percentileOf(FloatArray(idx.size) { lab[c].v[idx[it]] }, 50.0) }
        return Plane(w, h, FloatArray(w * h) { i ->
            var s = 0f
            for (c in 0..2) { val d = lab[c].v[i] - med[c]; s += d * d }
            sqrt(s)
        })
    }

    /** Khác màu nền với ngưỡng Otsu, không thấp hơn 1,2 × phân vị 90 độ lệch dải mép (`_mat_na_otsu`). */
    private fun otsuBackgroundMask(wk: Work): Mask {
        val band = max(2, (12 * wk.s).roundToInt())
        val kc = backgroundDistance(wk.small, 1.4 * wk.s, band)
        val top = max(kc.v.max(), 1f)
        val k8 = Plane(kc.width, kc.height, FloatArray(kc.v.size) { (kc.v[it] / top * 255).coerceIn(0f, 255f) })
        val border = ArrayList<Float>()
        for (y in 0 until kc.height) for (x in 0 until kc.width)
            if (y < band || y >= kc.height - band || x < band || x >= kc.width - band) border.add(k8[x, y])
        val t = max(otsu(k8.v), Plane.percentileOf(border.toFloatArray(), 90.0) * 1.2f)
        return threshold(k8, t).close(wk.k(15)).open(wk.k(7))
    }

    /** Cạnh kiểu Canny gọn: Sobel, bỏ điểm không cực đại theo hướng gradient, ngưỡng trễ thấp / cao. */
    fun edgeMask(gray: Plane, low: Float, high: Float): Mask {
        val w = gray.width; val h = gray.height
        val gx = FloatArray(w * h); val gy = FloatArray(w * h); val mag = FloatArray(w * h)
        for (y in 1 until h - 1) for (x in 1 until w - 1) {
            fun p(dx: Int, dy: Int) = gray.v[(y + dy) * w + x + dx]
            val a = p(1, -1) + 2 * p(1, 0) + p(1, 1) - p(-1, -1) - 2 * p(-1, 0) - p(-1, 1)
            val b = p(-1, 1) + 2 * p(0, 1) + p(1, 1) - p(-1, -1) - 2 * p(0, -1) - p(1, -1)
            val i = y * w + x
            gx[i] = a; gy[i] = b; mag[i] = abs(a) + abs(b)
        }
        val strong = BooleanArray(w * h); val weak = BooleanArray(w * h)
        for (y in 1 until h - 1) for (x in 1 until w - 1) {
            val i = y * w + x
            val m = mag[i]
            if (m < low) continue
            val ax = abs(gx[i]); val ay = abs(gy[i])
            val (n1, n2) = when {
                ay <= ax * 0.4142f -> mag[i - 1] to mag[i + 1]
                ay >= ax * 2.4142f -> mag[i - w] to mag[i + w]
                (gx[i] > 0) == (gy[i] > 0) -> mag[i - w - 1] to mag[i + w + 1]
                else -> mag[i - w + 1] to mag[i + w - 1]
            }
            if (m < n1 || m < n2) continue
            if (m >= high) strong[i] = true else weak[i] = true
        }
        // nối điểm yếu chạm điểm mạnh
        val stack = ArrayDeque<Int>()
        for (i in strong.indices) if (strong[i]) stack.add(i)
        while (stack.isNotEmpty()) {
            val i = stack.removeLast()
            val x = i % w; val y = i / w
            for (dy in -1..1) for (dx in -1..1) {
                val nx = x + dx; val ny = y + dy
                if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue
                val j = ny * w + nx
                if (weak[j]) { weak[j] = false; strong[j] = true; stack.add(j) }
            }
        }
        return Mask(w, h, strong)
    }

    /** Lấp lỗ: điểm nền không nối được ra mép ảnh thành điểm bật (diện tích như đường viền ngoài của `findContours`). */
    fun fillHoles(m: Mask): Mask {
        val w = m.width; val h = m.height
        val reached = BooleanArray(w * h)
        val stack = ArrayDeque<Int>()
        fun seed(i: Int) { if (!m.on[i] && !reached[i]) { reached[i] = true; stack.add(i) } }
        for (x in 0 until w) { seed(x); seed((h - 1) * w + x) }
        for (y in 0 until h) { seed(y * w); seed(y * w + w - 1) }
        while (stack.isNotEmpty()) {
            val i = stack.removeLast()
            val x = i % w; val y = i / w
            if (x > 0) seed(i - 1); if (x < w - 1) seed(i + 1); if (y > 0) seed(i - w); if (y < h - 1) seed(i + w)
        }
        return Mask(w, h, BooleanArray(w * h) { !reached[it] })
    }

    /** Nới tứ giác `GROW` quanh tâm, không quá khung ảnh (`_nan`). */
    fun grown(q: List<Pt>, width: Int, height: Int, grow: Double = GROW): List<Pt> {
        val cx = q.sumOf { it.x } / 4; val cy = q.sumOf { it.y } / 4
        return q.map { Pt((cx + (it.x - cx) * (1 + grow)).coerceIn(0.0, width - 1.0), (cy + (it.y - cy) * (1 + grow)).coerceIn(0.0, height - 1.0)) }
    }

    /** Cỡ ảnh sau khi nắn: cạnh dài nhất mỗi chiều. */
    fun warpSize(q: List<Pt>): Pair<Int, Int> {
        val (tl, tr, br, bl) = q
        val w = max(tr.dist(tl), br.dist(bl)).roundToInt()
        val h = max(bl.dist(tl), br.dist(tr)).roundToInt()
        return max(1, w) to max(1, h)
    }
}
