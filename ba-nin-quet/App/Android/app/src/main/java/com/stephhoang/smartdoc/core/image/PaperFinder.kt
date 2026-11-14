package com.stephhoang.smartdoc.core.image

import kotlin.math.abs
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sqrt

/**
 * Tìm tờ giấy (GCN) hoặc thẻ căn cước trên ảnh chụp. Tờ giấy chuyển từ `scripts/may_chu/cat_giay.py` (Bá Nin); thẻ tìm theo
 * cạnh màu (xem [findCard]) vì khung theo màu nền của `cccd.py` hỏng trên ảnh điện thoại thật. Không chắc thì không cắt (giữ
 * toàn ảnh) và trả lý do: cắt sai mất chữ còn tệ hơn để thừa nền.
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
    /** Ngưỡng trễ thấp của mặt nạ cạnh thẻ (gradient màu, đơn vị Lab 8 bit / điểm ảnh); ngưỡng cao = 2,5 × thấp. */
    val CARD_EDGE_LOW = floatArrayOf(1.5f, 2.5f, 4f, 7f, 12f)
    const val CARD_EDGE_MAG = 1.2f      // gradient tối thiểu của một điểm cạnh thẻ…
    const val CARD_EDGE_NOISE = 3f      // … và của ngưỡng thấp: không dưới 3 × mức vân tại chỗ (vân vải, gỗ, cỏ)
    const val CARD_EDGE_MEAN = 0.85     // phần điểm có cạnh, trung bình bốn cạnh
    const val CARD_EDGE_SIDE = 0.65     // … cạnh yếu nhất (ngón tay che quá 35 % một cạnh thì thôi)
    const val CARD_SOLID = 0.6          // vùng thẻ đủ đặc: thấp hơn giấy vì ngón tay nối dòng chữ ra mép làm lỗ không lấp được
    const val CARD_CUT = 0.45           // nhân "mở" cắt phần lồi (ngón tay): phần này của cạnh ngắn ước tính của thẻ
    const val CARD_TOUCH_MAX = 0.5      // vùng chạm mép khung nhỏ hơn phần này của ảnh vẫn thử cắt phần lồi (tay cầm thẻ)…
    const val CARD_TOUCH_SPAN = 0.5     // … vùng kín giữa các cạnh thì chỉ khi đoạn chạm mép ≤ phần này của √diện tích (dải lề giấy)
    const val CARD_EDGE_RUN = 0.04      // chuỗi cạnh yếu trải dài ≥ phần này của cạnh ngắn ảnh: giữ dù không nối tới điểm mạnh
    const val CARD_GAP = 17             // mặt nạ cạnh đóng khe ngần này px (ảnh 500 px): mép thẻ mờ đứt quãng vẫn khép thành vùng
    const val CARD_FIX_MIN = 0.045      // khung lệch tỉ lệ ≥ 4,5 % thì bù (kéo cạnh bám nhầm dòng chữ ra)
    const val CARD_FIX_STRIP = 0.12     // dải trong cạnh đo nội dung chạm sát, theo cạnh ngắn
    const val CARD_PLAIN_GAP = 0.06     // dải nền ngoài khung: từ … (theo cạnh ngắn của khung)
    const val CARD_PLAIN_BAND = 0.12    // … đến
    const val CARD_PLAIN_MAX = 0.04     // dải nền trơn: tối đa phần điểm có gradient ≥ mức cạnh
    const val CARD_PLAIN_SIDE = 0.5     // thẻ trên nền trơn: cạnh yếu nhất (không kể cạnh đã bù tỉ lệ)…
    const val CARD_PLAIN_MEAN = 0.7     // … và trung bình đỡ cạnh
    const val CARD_PLAIN_RATIO = 0.025  // … tỉ lệ lệch tối đa (log)
    const val CARD_PLAIN_SKEW = 5.0     // … hai cạnh đối lệch nhau tối đa (độ): mép dưới bám nửa dòng chữ nửa mép thật thì xoay lệch
    const val CARD_SKEW = 12.0          // hai cạnh đối của thẻ lệch nhau tối đa (độ)
    const val CARD_HULL_FILL = 0.9      // tứ giác thẻ phủ tối thiểu phần này của bao lồi vùng…
    const val CARD_HULL_FILL_CUT = 0.75 // … của vùng đã cắt phần lồi (góc bị gọt)
    const val CARD_INNER = 1.5          // khung bao ngoài to hơn ứng viên tốt nhất ngần này lần thì coi ứng viên là vật trên thẻ
    const val CARD_RETRY_PX = 360       // … không thấy thì tìm lại trên ảnh cỡ khung trực tiếp
    const val CARD_SEARCH_PX = 500      // tìm ứng viên thẻ trên ảnh cạnh dài này, rồi bám lại trên ảnh lớn
    const val SNAP_SAMPLES = 32
    const val SUPPORT_SAMPLES = 40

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
        val grad: ColorGradient by lazy { ColorGradient.of(small.blurred(max(0.7, s)).lab()) }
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

    /**
     * Tìm thẻ ID-1 (85,6 × 54 mm) theo cạnh, không theo màu nền: nền sáng không đều (vải trắng, sàn tối ở mép) hay nhiều màu
     * (tranh) làm "màu nền lấy ở dải mép ảnh" mất nghĩa. Tìm trên ảnh [CARD_SEARCH_PX]:
     * - Ứng viên: cạnh màu Lab kiểu Canny ở nhiều ngưỡng ([CARD_EDGE_LOW], không dưới mức vân tại chỗ —
     *   [ColorGradient.noiseAt]; chuỗi cạnh yếu đủ dài cũng giữ), mỗi ngưỡng cho hai mặt nạ — viền cạnh khép kín (lấp trong) và
     *   vùng kín giữa các cạnh (bền khi ngón tay hay vật khác chạm mép thẻ); ngưỡng thấp nhất thêm viền đóng khe [CARD_GAP]
     *   (thẻ nhạt trên tường trắng: mép đứt quãng).
     * - Mỗi vùng → tứ giác ([cardQuadOf]) → bám vào cạnh thật ([snapToEdges]) → lệch tỉ lệ thì kéo cạnh bám nhầm dòng chữ ra
     *   ([fixRatio]) → nhận khi tỉ lệ gần 1,585, hai cạnh đối gần song song ([CARD_SKEW]) và cả bốn cạnh có gradient cùng hướng
     *   chạy dọc ([cardEdgeSupport] ≥ [CARD_EDGE_MEAN] / [CARD_EDGE_SIDE]); hoặc thẻ nằm riêng trên nền trơn ([plainAround]) với
     *   ngưỡng thấp hơn ([CARD_PLAIN_MEAN] / [CARD_PLAIN_SIDE]).
     * - Bỏ khung bao một khung khác to gần bằng mà hai đầu dải chênh không có cạnh ([stripEndsAreEdges]: thẻ + dải lề giấy).
     * - Chọn: ứng viên đỡ cạnh tốt nhất; khung đạt chuẩn bao trọn nó và to hơn hẳn thì lên khung đó (ô ảnh, khối chữ trên thẻ
     *   cũng ra tứ giác); hai thẻ rời cỡ tương đương thì không đoán ([Reason.TWO_OBJECTS]).
     * `side` lớn hơn [CARD_SEARCH_PX] (ảnh chụp) thì bám lại cạnh trên ảnh `side` cho góc chính xác (không thấy thẻ thì tìm lại
     * trên ảnh [CARD_RETRY_PX]); khung trực tiếp trên camera (360 px) dùng thẳng kết quả.
     */
    fun findCard(img: Rgb, side: Int = WORK_PX): Found {
        val r = findCardAt(img, side, min(side, CARD_SEARCH_PX))
        if (r.reason != Reason.NO_CARD || side <= CARD_SEARCH_PX) return r
        // Mép thẻ mờ (thẻ nhạt trên tường trắng) có khi liền nét ở ảnh nhỏ hơn mà đứt ở 500 px → tìm lại cỡ khung trực tiếp.
        return findCardAt(img, side, CARD_RETRY_PX)
    }

    private fun findCardAt(img: Rgb, side: Int, search: Int): Found {
        val (wk, k) = work(img, search)
        val minArea = CARD_MIN_AREA * wk.w * wk.h
        val passed = ArrayList<Candidate>()
        for ((mask, ring) in cardMasks(wk)) for ((c, cut) in regions(mask, minArea.toInt(), ring == true)) {
            val q0 = cardQuadOf(c, loose = ring == null) ?: cut()?.let { cardQuadOf(it, cut = true) } ?: continue
            val q1 = snapToEdges(wk.grad, q0) ?: continue
            if (abs(ln(trueRatio(q1) / CARD_RATIO)) > CARD_RATIO_LOG || Geometry.area(q1) < minArea) continue
            if (q1.any { it.x < 0 || it.y < 0 || it.x > wk.w || it.y > wk.h } || skew(q1) > CARD_SKEW) continue
            fun fits(q: List<Pt>) = abs(ln(trueRatio(q) / CARD_RATIO)) <= CARD_RATIO_LOG && Geometry.area(q) >= minArea &&
                q.none { it.x < 0 || it.y < 0 || it.x > wk.w || it.y > wk.h }
            var (q, moved) = fixRatio(wk.grad, q1, CARD_FIX_MIN)
            if (!fits(q)) continue
            var sup = cardEdgeSupport(wk.grad, q)
            if (sup.min() < CARD_EDGE_SIDE || sup.average() < CARD_EDGE_MEAN) {
                // Thẻ nằm riêng trên nền trơn (mép mờ đứt quãng): ngưỡng đỡ thấp hơn, không tính cạnh đã bù tỉ lệ; bằng chứng yếu nên
                // tỉ lệ phải gần đúng — lệch [CARD_PLAIN_RATIO]…[CARD_FIX_MIN] thì bù trước (mép dưới mờ bám dòng chữ cuối).
                if (moved < 0) {
                    val (q2, m2) = fixRatio(wk.grad, q1, CARD_PLAIN_RATIO)
                    if (m2 >= 0 && fits(q2)) { q = q2; moved = m2; sup = cardEdgeSupport(wk.grad, q) }
                }
                val rest = sup.filterIndexed { i, _ -> i != moved }
                if (abs(ln(trueRatio(q) / CARD_RATIO)) > CARD_PLAIN_RATIO || rest.min() < CARD_PLAIN_SIDE ||
                    rest.average() < CARD_PLAIN_MEAN || skew(q) > CARD_PLAIN_SKEW || !plainAround(wk.grad, q, sup)) continue
            }
            val kept = sup.filterIndexed { i, _ -> i != moved }
            val band = plainSides(wk.grad, q)
            // Cạnh yếu mà ngay ngoài có cạnh: mép thật nằm ngoài (đã bám nhầm dòng chữ) → xếp sau khung không có cạnh như vậy.
            passed.add(Candidate(q, kept.average(), edgeStrength(wk.grad, q), band.indices.none { band[it] > CARD_PLAIN_MAX && sup[it] < CARD_EDGE_MEAN }))
        }
        // Ứng viên gần trùng (cùng thẻ qua nhiều mặt nạ, thẻ + bóng đổ) → giữ cái cạnh sắc nhất.
        val near = ArrayList<Candidate>()
        for (c in passed.sortedByDescending { it.strength }) if (near.none { same(it.q, c.q) }) near.add(c)
        // Khung bao một khung khác to gần bằng (< CARD_INNER) mà hai đầu dải chênh không có cạnh thật: thẻ + dải nền liền mép
        // (lề giấy trắng, vệt sáng chạy dài quá thẻ) → bỏ khung bao, giữ khung trong.
        val kept = near.filter { o ->
            near.none { i ->
                i !== o && Geometry.area(i.q) < Geometry.area(o.q) && Geometry.area(o.q) < CARD_INNER * Geometry.area(i.q) &&
                    contains(o.q, i.q) && !stripEndsAreEdges(wk.grad, i.q, o.q)
            }
        }
        // Lấy ứng viên đỡ cạnh tốt nhất; có khung đạt chuẩn bao trọn nó và to hơn hẳn (ô ảnh, khối chữ nằm trong thẻ) thì lên khung đó.
        val rank = compareBy<Candidate>({ it.clean }, { (it.support * 20).roundToInt() }, { it.strength })
        var best = kept.maxWithOrNull(rank) ?: return Found(null, Reason.NO_CARD)
        while (true) {
            val b = best
            best = kept.filter { it !== b && Geometry.area(it.q) >= CARD_INNER * Geometry.area(b.q) && contains(it.q, b.q) }.maxWithOrNull(rank) ?: break
        }
        // Khung bao trọn, to hơn ít (< CARD_INNER) mà dải chênh giữa hai khung cùng màu phía trong thẻ: khung nhỏ đã bám nhầm
        // dòng chữ / hoa văn gần mép → lên khung lớn (cắt mất chữ tệ hơn thừa nền). Dải giống nền ngoài thì giữ khung nhỏ.
        val b0 = best
        kept.filter { it !== b0 && Geometry.area(it.q) > Geometry.area(b0.q) && contains(it.q, b0.q) && stripIsCard(wk, b0.q, it.q) }
            .maxByOrNull { Geometry.area(it.q) }?.let { best = it }
        val bestArea = Geometry.area(best.q)
        val other = kept.any { c ->
            val m = Pt(c.q.sumOf { it.x } / 4, c.q.sumOf { it.y } / 4)
            !Geometry.pointInConvex(m, best.q) && Geometry.area(c.q) >= SIMILAR * bestArea
        }
        if (other) return Found(null, Reason.TWO_OBJECTS)
        if (side <= search) return Found(best.q.map { Pt(it.x / k, it.y / k) }, null)
        // Bám lại trên ảnh `side` cho góc chính xác (tìm ở ảnh nhỏ: cạnh mờ gọn lại, mặt nạ ít vụn, nhanh hơn).
        val (wf, kf) = work(img, side)
        val up = best.q.map { Pt(it.x * kf / k, it.y * kf / k) }
        val fine = snapToEdges(wf.grad, up, max(3.0, 2.0 * kf / k)) ?: up
        return Found(fine.map { Pt(it.x / kf, it.y / kf) }, null)
    }

    /** Góc lệch lớn nhất (độ) giữa hai cạnh đối: chụp nghiêng chỉ làm lệch vài độ, cạnh bám nhầm hàng chữ thì lệch nhiều. */
    fun skew(q: List<Pt>): Double = (0..1).maxOf { i ->
        val a = q[i + 1] - q[i]; val b = q[(i + 3) % 4] - q[i + 2]   // cạnh i và cạnh đối (đảo chiều cho cùng hướng)
        val d = Math.toDegrees(kotlin.math.atan2(a.y, a.x) - kotlin.math.atan2(-b.y, -b.x))
        abs((d + 540) % 360 - 180)
    }

    /**
     * Dải nằm trong `outer` mà ngoài `inner` có màu gần với dải sát mép phía trong `inner` hơn là với dải sát mép phía ngoài
     * `outer` (Lab trung bình trên ảnh làm mờ).
     */
    private fun stripIsCard(wk: Work, inner: List<Pt>, outer: List<Pt>): Boolean {
        val band = max(3.0, 0.04 * (0 until 4).minOf { inner[it].dist(inner[(it + 1) % 4]) })
        val strip = DoubleArray(3); val inn = DoubleArray(3); val out = DoubleArray(3)
        var ns = 0; var ni = 0; var no = 0
        val g = grown(outer, wk.w, wk.h, 0.15)
        val x0 = max(0, g.minOf { it.x }.toInt()); val x1 = min(wk.w - 1, g.maxOf { it.x }.toInt())
        val y0 = max(0, g.minOf { it.y }.toInt()); val y1 = min(wk.h - 1, g.maxOf { it.y }.toInt())
        for (y in y0..y1) for (x in x0..x1) {
            val p = Pt(x + 0.5, y + 0.5)
            val inO = Geometry.pointInConvex(p, outer); val inI = Geometry.pointInConvex(p, inner)
            val acc = when {
                inO && !inI -> { ns++; strip }
                inI && Geometry.distanceToEdges(p, inner) <= band -> { ni++; inn }
                !inO && Geometry.distanceToEdges(p, outer) <= band -> { no++; out }
                else -> null
            } ?: continue
            for (c in 0..2) acc[c] += wk.lab[c][x, y].toDouble()
        }
        if (ns == 0 || ni == 0 || no == 0) return false
        fun d(a: DoubleArray, na: Int, b: DoubleArray, nb: Int) = sqrt((0..2).sumOf { val v = a[it] / na - b[it] / nb; v * v })
        return d(strip, ns, inn, ni) < d(strip, ns, out, no)
    }

    /**
     * Mỗi cạnh của `outer` có đoạn nằm ngoài `inner` (ngoài phần nới 4 %) đủ dài thì đoạn đó phải có cạnh thật như
     * [cardEdgeSupport]: dải chênh thuộc thẻ thì mép thẻ chạy suốt qua hai đầu dải; dải lề giấy, vệt nền chạy dài quá thẻ thì
     * hai đầu dải không có cạnh.
     */
    private fun stripEndsAreEdges(g: ColorGradient, inner: List<Pt>, outer: List<Pt>): Boolean {
        val gi = grown(inner, Int.MAX_VALUE, Int.MAX_VALUE, 0.04)
        return (0 until 4).all { i ->
            val a = outer[i]; val b = outer[(i + 1) % 4]
            val len = max(a.dist(b), 1e-9)
            val nx = -(b.y - a.y) / len; val ny = (b.x - a.x) / len
            var n = 0; var hits = 0
            for (j in 0 until 100) {
                val t = 0.06 + 0.88 * j / 99
                val px = a.x + (b.x - a.x) * t; val py = a.y + (b.y - a.y) * t
                if (Geometry.pointInConvex(Pt(px, py), gi)) continue
                n++
                if (edgeAt(g, px, py, nx, ny)) hits++
            }
            n < 4 || hits >= CARD_EDGE_SIDE * n
        }
    }

    /** Có đỉnh gradient cùng hướng pháp tuyến (nx, ny), đủ mạnh, trong ±2 px quanh (px, py). */
    private fun edgeAt(g: ColorGradient, px: Double, py: Double, nx: Double, ny: Double): Boolean {
        val m = DoubleArray(7) { s -> g.along(px + nx * (s - 3), py + ny * (s - 3), nx, ny) }
        return (1..5).any { s -> m[s] >= g.edgeMinAt(px, py) && m[s] >= m[s - 1] && m[s] >= m[s + 1] }
    }

    private class Candidate(val q: List<Pt>, val support: Double, val strength: Double, val clean: Boolean = true)

    /** `outer` chứa trọn `inner` (cho lố 3 % quanh tâm `outer`). */
    private fun contains(outer: List<Pt>, inner: List<Pt>): Boolean {
        val g = grown(outer, Int.MAX_VALUE, Int.MAX_VALUE, 0.03)
        return inner.all { Geometry.pointInConvex(it, g) }
    }

    /**
     * Vùng → tứ giác cho thẻ: tứ giác diện tích lớn nhất có đỉnh trên bao lồi (không như Douglas–Peucker, không lệ thuộc điểm
     * bắt đầu nên không cắt mất góc), phải phủ ≥ 90 % bao lồi (loại tròn / elip) và vùng đủ đặc ([CARD_SOLID]); rồi khớp lại cạnh.
     * Vùng đã "mở" (`cut`) bị gọt góc sâu nên chỉ cần phủ ≥ 75 % và góc được dời xa hơn khi khớp cạnh.
     */
    private fun cardQuadOf(c: Component, cut: Boolean = false, loose: Boolean = false): List<Pt>? {
        var hull = Geometry.hull(c.boundary)
        if (hull.size < 4) return null
        if (hull.size > 90) hull = List(90) { hull[it * hull.size / 90] }
        val g = maxAreaQuad(hull)
        val area = Geometry.area(g)
        if (area < (if (cut || loose) CARD_HULL_FILL_CUT else CARD_HULL_FILL) * Geometry.area(hull) || c.area < CARD_SOLID * area) return null
        return refine(Geometry.ordered(g), c.boundary, if (cut) 0.3 else 0.12)
    }

    /** Tứ giác diện tích lớn nhất có đỉnh là đỉnh của đa giác lồi `h` (vét O(n³), n ≤ 90). */
    fun maxAreaQuad(h: List<Pt>): List<Pt> {
        val n = h.size
        if (n <= 4) return h
        var best = -1.0; var bi = 0; var bj = 1; var bk = 2; var bl = 3
        for (i in 0 until n) for (k in i + 2 until n) {
            if (i == 0 && k == n - 1) continue
            var a1 = -1.0; var j1 = -1
            for (j in i + 1 until k) { val a = abs(Geometry.cross(h[i], h[k], h[j])); if (a > a1) { a1 = a; j1 = j } }
            var a2 = -1.0; var l2 = -1
            for (t in k + 1 until i + n) { val l = t % n; val a = abs(Geometry.cross(h[i], h[k], h[l])); if (a > a2) { a2 = a; l2 = l } }
            if (j1 < 0 || l2 < 0) continue
            if (a1 + a2 > best) { best = a1 + a2; bi = i; bj = j1; bk = k; bl = l2 }
        }
        return listOf(h[bi], h[bj], h[bk], h[bl])
    }

    /** Hai tứ giác (đã xếp góc) coi là một khi mọi góc lệch không quá 6 % cạnh ngắn. */
    private fun same(a: List<Pt>, b: List<Pt>): Boolean {
        val lim = 0.06 * (0 until 4).minOf { a[it].dist(a[(it + 1) % 4]) }
        return (0 until 4).all { a[it].dist(b[it]) <= lim }
    }

    /** Độ lớn gradient cùng hướng trung bình dọc bốn cạnh (lấy cực đại trong ±2 px): cạnh thẻ sắc, rìa bóng đổ mờ. */
    private fun edgeStrength(g: ColorGradient, q: List<Pt>): Double {
        var sum = 0.0; var n = 0
        for (i in 0 until 4) {
            val a = q[i]; val b = q[(i + 1) % 4]
            val len = max(a.dist(b), 1e-9)
            val nx = -(b.y - a.y) / len; val ny = (b.x - a.x) / len
            for (j in 0 until SUPPORT_SAMPLES) {
                val t = 0.06 + 0.88 * j / (SUPPORT_SAMPLES - 1)
                val px = a.x + (b.x - a.x) * t; val py = a.y + (b.y - a.y) * t
                sum += (-2..2).maxOf { s -> g.along(px + nx * s, py + ny * s, nx, ny) }; n++
            }
        }
        return sum / n
    }

    /** Gradient tối thiểu của một điểm cạnh thẻ tại (x, y): không dưới [CARD_EDGE_NOISE] × mức vân tại chỗ. */
    private fun ColorGradient.edgeMinAt(x: Double, y: Double) =
        max(CARD_EDGE_MAG, CARD_EDGE_NOISE * noiseAt(x.roundToInt(), y.roundToInt())).toDouble()

    private fun cardMasks(wk: Work) = sequence {
        // Mức dưới [CARD_EDGE_NOISE] × vân chung cho cùng mặt nạ ở chỗ có vân, chỉ khác nhau ở chỗ phẳng (lề giấy, mặt thẻ):
        // giữ mức thấp nhất trong số đó.
        val floor = CARD_EDGE_NOISE * wk.grad.median
        val levels = listOfNotNull(CARD_EDGE_LOW.firstOrNull { it <= floor }) + CARD_EDGE_LOW.filter { it > floor }
        for (low in levels) {
            val run = if (low == levels.first()) (CARD_EDGE_RUN * min(wk.w, wk.h)).roundToInt() else 0   // chỉ ở ngưỡng thấp nhất
            val edges = wk.grad.edges(low, 2.5f * low, CARD_EDGE_NOISE, run).dilate(max(3, wk.k(3)))   // ≥ 3 px: nét 1 px không ngăn được vùng 8 hướng
            yield(edges to true)                                                     // viền cạnh khép kín (lấp trong)
            // Viền đóng khe (mép thẻ nhạt đứt quãng gộp với chữ, ảnh trong thẻ thành một khối): null = vùng lấp, nới độ phủ bao lồi.
            if (low == levels.first()) yield(edges.close(wk.k(CARD_GAP)) to null)
            yield(Mask(wk.w, wk.h, BooleanArray(edges.on.size) { !edges.on[it] }) to false)   // vùng kín giữa các cạnh
        }
    }

    /**
     * Các vùng liên thông 8 hướng của `mask` đủ `minArea`, không chạm mép khung, mỗi vùng lấp lỗ riêng (chữ, ảnh trên thẻ là
     * lỗ của vùng thẻ). Lấp riêng từng vùng vì lấp cả mặt nạ sẽ nối vùng thẻ với vùng nền quanh nó qua viền cạnh.
     * Kèm bản "mở" hình thái với nhân ~45 % cạnh ngắn ước tính của thẻ: cắt phần lồi mảnh dính vào thẻ (ngón tay cầm thẻ,
     * nét bút) mà vẫn giữ thân thẻ; dùng khi vùng nguyên không ra tứ giác. Vùng chạm mép khung (không quá [CARD_TOUCH_MAX]
     * ảnh) cũng thử bản đã cắt, nhận khi bản đó không còn chạm mép: mặt nạ viền cạnh (`ring`: viền thẻ dính viền tay đi từ
     * ngoài khung vào) thì luôn thử; vùng kín giữa các cạnh (thẻ liền dải lề giấy chạy suốt khung qua chỗ mép thẻ mờ) chỉ khi
     * đoạn chạm mép ngắn ([CARD_TOUCH_SPAN]) — mảng nền chạm mép dài thì bỏ cho nhanh.
     */
    private fun regions(mask: Mask, minArea: Int, ring: Boolean): List<Pair<Component, () -> Component?>> {
        val w = mask.width; val h = mask.height
        val label = IntArray(w * h) { -1 }
        val stack = IntArray(w * h)
        val le = NEAR_EDGE * max(w, h)
        val out = ArrayList<Pair<Component, () -> Component?>>()
        var id = 0
        for (start in 0 until w * h) {
            if (!mask.on[start] || label[start] >= 0) continue
            var top = 0; stack[top++] = start; label[start] = id
            var area = 0; var minX = w; var minY = h; var maxX = -1; var maxY = -1; var span = 0
            while (top > 0) {
                val p = stack[--top]
                area++
                val x = p % w; val y = p / w
                if (x == 0 || y == 0 || x == w - 1 || y == h - 1) span++
                if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y
                for (dy in -1..1) for (dx in -1..1) {
                    val nx = x + dx; val ny = y + dy
                    if (nx < 0 || ny < 0 || nx >= w || ny >= h) continue
                    val q = ny * w + nx
                    if (mask.on[q] && label[q] < 0) { label[q] = id; stack[top++] = q }
                }
            }
            val touches = minX <= le || minY <= le || maxX + 1 >= w - 1 - le || maxY + 1 >= h - 1 - le
            // Chạm mép mà không quá to: có thể là thẻ + tay cầm từ ngoài khung vào → chỉ thử bản đã cắt phần lồi.
            val tryTouching = area <= CARD_TOUCH_MAX * w * h && (ring || span <= CARD_TOUCH_SPAN * sqrt(area.toDouble()))
            if ((!touches || tryTouching) && (maxX - minX + 1) * (maxY - minY + 1) >= minArea) {
                val bw = maxX - minX + 3; val bh = maxY - minY + 3
                val sub = Mask(bw, bh)
                for (y in minY..maxY) for (x in minX..maxX) if (label[y * w + x] == id) sub.on[(y - minY + 1) * bw + x - minX + 1] = true
                val filled = fillHoles(sub)
                fun shift(x: Component) = Component(x.area, x.minX + minX - 1, x.minY + minY - 1, x.maxX + minX - 1, x.maxY + minY - 1,
                    x.boundary.map { Pt(it.x + minX - 1, it.y + minY - 1) })
                val c = filled.components().firstOrNull()
                if (c != null && c.area >= minArea) {
                    val cut = lazy {
                        val k = (CARD_CUT * sqrt(c.area / CARD_RATIO)).roundToInt() or 1
                        filled.open(k).components().firstOrNull()?.takeIf { it.area >= minArea }?.let(::shift)
                            ?.takeIf { it.minX > le && it.minY > le && it.maxX + 1 < w - 1 - le && it.maxY + 1 < h - 1 - le }
                    }
                    if (!touches) out.add(shift(c) to { cut.value })
                    else cut.value?.let { out.add(it to { it }) }
                }
            }
            id++
        }
        return out
    }

    /**
     * Bám từng cạnh tứ giác vào cạnh thật: dời hai đầu cạnh dọc pháp tuyến (bước 0,5 px) trong tầm `reach` — mặc định vào trong
     * 5 % cạnh ngắn, ra ngoài 12 % (vùng kín giữa các cạnh hay mất dải lề thẻ giữa mép và hàng chữ / ô ảnh). Trong các đường có
     * số điểm mẫu nằm trên đỉnh gradient cùng hướng ≥ 90 % mức nhiều nhất, giữ đường có tổng gradient lớn nhất; rồi lấy giao hai
     * cạnh kề làm góc. Đếm điểm trước: cạnh thẻ mờ mà chạy suốt chiều dài phải thắng dòng chữ / đáy ô ảnh đậm chỉ phủ một đoạn;
     * giữa các đường cùng chạy suốt, rìa bóng đổ mờ thua cạnh thẻ sắc ở tổng gradient. Trả null khi tứ giác vỡ.
     */
    fun snapToEdges(g: ColorGradient, q: List<Pt>, reach: Double = 0.0): List<Pt>? {
        val minSide = (0 until 4).minOf { q[it].dist(q[(it + 1) % 4]) }
        val inward = (2 * (if (reach > 0) reach else max(3.0, 0.05 * minSide))).roundToInt()
        val outward = (2 * (if (reach > 0) reach else max(3.0, 0.12 * minSide))).roundToInt()
        val cx = q.sumOf { it.x } / 4; val cy = q.sumOf { it.y } / 4
        val lines = (0 until 4).map { i ->
            val a = q[i]; val b = q[(i + 1) % 4]
            val len = a.dist(b)
            var nx = -(b.y - a.y) / len; var ny = (b.x - a.x) / len
            if (((a.x + b.x) / 2 - cx) * nx + ((a.y + b.y) / 2 - cy) * ny < 0) { nx = -nx; ny = -ny }   // pháp tuyến hướng ra ngoài
            val side = inward + outward + 1
            val counts = IntArray(side * side); val sums = DoubleArray(side * side)
            for (ia in -inward..outward) for (ib in -inward..outward) {
                val pa = Pt(a.x + nx * ia * 0.5, a.y + ny * ia * 0.5); val pb = Pt(b.x + nx * ib * 0.5, b.y + ny * ib * 0.5)
                val l = pa.dist(pb)
                val ux = -(pb.y - pa.y) / l; val uy = (pb.x - pa.x) / l
                var sum = 0.0; var n = 0
                for (j in 0 until SNAP_SAMPLES) {
                    val t = 0.06 + 0.88 * j / (SNAP_SAMPLES - 1)
                    val px = pa.x + (pb.x - pa.x) * t; val py = pa.y + (pb.y - pa.y) * t
                    val m = g.along(px, py, ux, uy)
                    sum += m
                    if (m >= g.edgeMinAt(px, py) && m >= g.along(px + ux, py + uy, ux, uy) && m >= g.along(px - ux, py - uy, ux, uy)) n++
                }
                counts[(ia + inward) * side + ib + inward] = n; sums[(ia + inward) * side + ib + inward] = sum
            }
            val enough = 0.9 * counts.max()
            val pick = counts.indices.filter { counts[it] >= enough }.maxBy { sums[it] }
            val ia = pick / side - inward; val ib = pick % side - inward
            val bestA = Pt(a.x + nx * ia * 0.5, a.y + ny * ia * 0.5); val bestB = Pt(b.x + nx * ib * 0.5, b.y + ny * ib * 0.5)
            bestA to Pt((bestB.x - bestA.x) / bestA.dist(bestB), (bestB.y - bestA.y) / bestA.dist(bestB))
        }
        val out = List(4) { i -> intersect(lines[(i + 3) % 4], lines[i]) ?: return null }
        if ((0 until 4).any { out[it].dist(q[it]) > 0.3 * minSide }) return null
        return Geometry.ordered(out)
    }

    /**
     * Khung lệch tỉ lệ thẻ `minDev`…[CARD_RATIO_LOG] (cả tỉ lệ thật lẫn tỉ lệ trên ảnh, cùng chiều): một cạnh đã bám vào dòng chữ
     * trong thẻ vì mép thật quá mờ (đáy thẻ nhạt trên tường trắng). Kéo cạnh có nội dung chạm sát phía trong (gradient dải trong
     * nhiều hơn cạnh đối) ra cho đủ tỉ lệ; cạnh thật có lề trống thì giữ. Trả về (khung, chỉ số cạnh đã kéo hoặc -1).
     */
    private fun fixRatio(g: ColorGradient, q: List<Pt>, minDev: Double): Pair<List<Pt>, Int> {
        val len = DoubleArray(4) { q[it].dist(q[(it + 1) % 4]) }
        val longPair = if (len[0] + len[2] >= len[1] + len[3]) 0 else 1      // cạnh 0/2 hay 1/3 là cạnh dài
        val r = trueRatio(q) / CARD_RATIO
        val raw = ((len[longPair] + len[longPair + 2]) / (len[1 - longPair] + len[3 - longPair])) / CARD_RATIO
        if (abs(ln(r)) < minDev || abs(ln(raw)) < minDev || (r > 1) != (raw > 1)) return q to -1
        // r > 1: cạnh ngắn quá ngắn → kéo một cạnh dài; r < 1: kéo một cạnh ngắn.
        val pair = if (r > 1) longPair else 1 - longPair
        val short = min(len[1 - longPair], len[3 - longPair])
        val side = listOf(pair, pair + 2).maxBy { innerDetail(g, q, it, CARD_FIX_STRIP * short) }
        return inferSide(q, side, r > 1) to side
    }

    /** Trung bình gradient dải rộng `width` nằm trong cạnh `side` (bỏ 10 % hai đầu). */
    private fun innerDetail(g: ColorGradient, q: List<Pt>, side: Int, width: Double): Double {
        val c = Pt(q.sumOf { it.x } / 4, q.sumOf { it.y } / 4)
        val a = q[side]; val b = q[(side + 1) % 4]
        val l = max(a.dist(b), 1e-9)
        var nx = -(b.y - a.y) / l; var ny = (b.x - a.x) / l
        if ((c.x - a.x) * nx + (c.y - a.y) * ny < 0) { nx = -nx; ny = -ny }
        var sum = 0.0; var n = 0
        for (j in 0 until 30) for (k in 1..max(2, width.roundToInt())) {
            val t = 0.1 + 0.8 * j / 29
            val x = (a.x + (b.x - a.x) * t + nx * (k + 1)).roundToInt(); val y = (a.y + (b.y - a.y) * t + ny * (k + 1)).roundToInt()
            if (x < 0 || y < 0 || x >= g.width || y >= g.height) continue
            sum += g.mag[y * g.width + x]; n++
        }
        return if (n == 0) 0.0 else sum / n
    }

    /**
     * Dựng lại cạnh `side` từ cạnh đối và hai cạnh kề: dời hai đầu dọc hai cạnh kề sao cho cạnh kề dài bằng cạnh đối ÷ [CARD_RATIO]
     * (`long`: cạnh `side` thuộc cặp cạnh dài) hoặc × [CARD_RATIO].
     */
    private fun inferSide(q: List<Pt>, side: Int, long: Boolean): List<Pt> {
        val a = (side + 3) % 4; val b = (side + 2) % 4
        val d = q[a].dist(q[b]).let { if (long) it / CARD_RATIO else it * CARD_RATIO }
        fun along(from: Pt, to: Pt): Pt {
            val l = max(from.dist(to), 1e-9)
            return Pt(from.x + (to.x - from.x) * d / l, from.y + (to.y - from.y) * d / l)
        }
        val out = q.toMutableList()
        out[side] = along(q[a], q[side]); out[(side + 1) % 4] = along(q[b], q[(side + 1) % 4])
        return out
    }

    /**
     * Dải nền ngay ngoài khung (cách mép [CARD_PLAIN_GAP]…[CARD_PLAIN_BAND] cạnh ngắn) gần như không có cạnh: thẻ nằm riêng trên nền trơn
     * (tường, vải trắng). Khi đó mép thẻ mờ đứt quãng vẫn nhận với ngưỡng đỡ cạnh thấp hơn.
     */
    private fun plainAround(g: ColorGradient, q: List<Pt>, sup: DoubleArray): Boolean =
        plainSides(g, q).withIndex().all { (i, f) -> f <= CARD_PLAIN_MAX || sup[i] >= CARD_EDGE_MEAN }

    /** Phần điểm có gradient ≥ mức cạnh trong dải nền ngoài từng cạnh (ra ngoài ảnh: 1). */
    private fun plainSides(g: ColorGradient, q: List<Pt>): DoubleArray {
        val c = Pt(q.sumOf { it.x } / 4, q.sumOf { it.y } / 4)
        val short = (0 until 4).minOf { q[it].dist(q[(it + 1) % 4]) }
        return DoubleArray(4) { i ->
            var hit = 0; var n = 0
            val a = q[i]; val b = q[(i + 1) % 4]
            val l = max(a.dist(b), 1e-9)
            var nx = -(b.y - a.y) / l; var ny = (b.x - a.x) / l
            if ((c.x - a.x) * nx + (c.y - a.y) * ny > 0) { nx = -nx; ny = -ny }
            for (j in 0 until 40) {
                val t = j / 39.0
                for (k in 0 until 4) {
                    val off = short * (CARD_PLAIN_GAP + (CARD_PLAIN_BAND - CARD_PLAIN_GAP) * k / 3)
                    val x = (a.x + (b.x - a.x) * t + nx * off).roundToInt(); val y = (a.y + (b.y - a.y) * t + ny * off).roundToInt()
                    n++
                    if (x < 0 || y < 0 || x >= g.width || y >= g.height || g.mag[y * g.width + x] >= CARD_EDGE_NOISE * g.noiseAt(x, y)) hit++
                }
            }
            hit.toDouble() / n
        }
    }

    /**
     * Phần điểm trên từng cạnh có gradient cùng hướng cạnh (cực đại dọc pháp tuyến trong ±2 px) đủ mạnh — cạnh thẻ thật
     * chạy suốt; cạnh ghép từ mép vật khác hay vùng tô sáng thì đứt. Ngón tay che một đoạn chỉ làm hụt phần đó.
     */
    fun cardEdgeSupport(g: ColorGradient, q: List<Pt>): DoubleArray = DoubleArray(4) { i ->
        val a = q[i]; val b = q[(i + 1) % 4]
        val len = max(a.dist(b), 1e-9)
        val nx = -(b.y - a.y) / len; val ny = (b.x - a.x) / len
        var hits = 0
        for (j in 0 until SUPPORT_SAMPLES) {
            val t = 0.06 + 0.88 * j / (SUPPORT_SAMPLES - 1)
            if (edgeAt(g, a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t, nx, ny)) hits++
        }
        hits.toDouble() / SUPPORT_SAMPLES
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
    fun refine(q: List<Pt>, boundary: List<Pt>, maxMove: Double = 0.12): List<Pt> {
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
            if (p != null && p.dist(q[i]) <= maxMove * minSide) p else q[i]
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
