package com.stephhoang.smartdoc.core.image

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.ceil
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sign
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Tìm cuốn GCN / tờ giấy trên ảnh chụp — chuyển từ `cat_giay.tim_gcn` của máy chủ Bá Nin (20/11/2026, chịu bóng 21/11/2026),
 * cùng hằng số, cùng các bước:
 * - Sinh nhiều khung ứng viên: đường viền vùng sáng (ba ngưỡng quanh Otsu, có / không kèm vùng đỏ bìa, có / không mở hình thái
 *   nhân lớn cắt chỗ dính hẹp với tờ giấy khác) → tứ giác Douglas–Peucker của bao lồi, tứ giác lớn nhất nội tiếp bao lồi, hình chữ
 *   nhật nhỏ nhất bao quanh; và tứ
 *   giác ghép từ đường thẳng ([Lsd] gom lại) cùng bốn mép khung ảnh.
 * - Chấm từng cạnh theo mép thật ([Measure]): phía trong là giấy (hoặc giấy trong bóng sáng hơn hẳn phía ngoài), phía ngoài không
 *   phải giấy, chênh màu rõ. Cạnh nằm dọc mép khung ảnh mà sát trong là giấy (tờ giấy tràn khung) thì không tính, không phạt nặng.
 * - Điểm khung = trung bình × √(cạnh kém nhất) × đủ lớn × gần tỉ lệ 1,41 sau khi khử phối cảnh; trong các khung ≥ 75 % điểm cao
 *   nhất lấy khung lớn nhất (cả cuốn mở đôi chứ không một trang); dưới [SCORE_MIN] thì không cắt.
 * Máy chủ dùng LSD của OpenCV; ở đây [Lsd] là LSD rút gọn (bỏ phép NFA). Không có đường viền xếp theo thứ tự như `findContours`
 * nên khung vùng lấy từ bao lồi, thêm tứ giác lớn nhất nội tiếp bao lồi. Đo 21/11/2026 trên 31 ảnh GCN thật 1000 px: máy chủ 27
 * khung, ở đây 27 (26 trùng, lệch góc đa số ≤ 2 %; thêm 1 ảnh chụp màn hình laptop máy chủ bỏ), khung ngắm 640 px 28.
 */
object GcnFinder {
    const val WORK_PX = 1000            // GCN_PX: hằng số điểm ảnh dưới đây theo ảnh cạnh dài này (ảnh nhỏ hơn thì nhân theo)
    const val RATIO = 1.41              // GCN_TY_LE
    const val COLOR_STEP = 16f          // GCN_CHENH
    const val SCORE_MIN = 0.55          // GCN_DIEM_MIN
    const val NEAR_BEST = 0.75          // GCN_GAN_TOT
    const val SIDE_MIN = 0.45           // GCN_CANH_MIN
    const val AREA_MIN = 0.08           // GCN_DIEN_TICH
    const val STEP = 2.0                // GCN_BUOC
    const val TRIM = 0.06               // GCN_BO_DAU
    const val BRIGHT = 0.7              // GCN_SANG
    const val CHROMA = 30f              // GCN_SAC
    const val RED = 22f                 // GCN_DO
    const val SHADE_BRIGHT = 0.4        // GCN_BONG_SANG
    const val SHADE_CHROMA = 45f        // GCN_BONG_SAC
    const val SHADE_STEP = 50f          // GCN_BONG_CHENH

    /** 4 góc (trên-trái → dưới-trái) trên ảnh vào, hoặc null khi không chắc. `side` < 1000 cho khung ngắm trên camera. */
    fun find(img: Rgb, side: Int = WORK_PX): List<Pt>? {
        val k = min(1.0, side.toDouble() / max(img.width, img.height))
        val small = img.downscaled(side)
        val s = max(small.width, small.height) / WORK_PX.toDouble()
        val w = small.width; val h = small.height
        val lab = small.blurred(2 * s).lab()
        val m = Measure(lab, s)
        val cands = ArrayList<Pair<Double, List<Pt>>>()
        for (q in regionQuads(small, lab, s)) score(m.sides(q), q, w, h)?.let { cands.add(it) }
        for ((q, e) in lineQuads(small, m, s)) score(e, q, w, h)?.let { cands.add(it) }
        if (cands.isEmpty()) return null
        val best = cands.maxOf { it.first }
        val (sc, q) = cands.filter { it.first >= NEAR_BEST * best }.maxBy { Geometry.area(it.second) }
        return if (sc >= SCORE_MIN) q.map { Pt(it.x / k, it.y / k) } else null
    }

    // ---- chấm điểm

    /** `_diem_khung`: điểm 4 cạnh `e` (null = dọc mép khung, không đo được) → (điểm, 4 góc xếp vòng) hoặc null. */
    private fun score(e: List<Double?>, q: List<Pt>, w: Int, h: Int): Pair<Double, List<Pt>>? {
        val ok = e.filterNotNull()
        if (ok.size < 2) return null
        val area = Geometry.area(q)
        if (area < AREA_MIN * w * h) return null
        var s = ok.average() * sqrt(ok.min()) * min(1.0, area / (0.2 * w * h)) * 0.92.pow(4 - ok.size)
        if (s < 0.25) return null
        val qv = Geometry.ordered(q)
        var ty = trueRatio(qv, w, h)
        ty = max(ty, 1 / ty)
        if (ok.size == 4) {
            if (ty <= 1.12 || ty >= 1.9) return null
            s *= exp(-abs(ln(ty / RATIO)) * 2.5)
        } else if (ty < 1.0 || ty >= 2.6) return null
        return if (s > 0) s to qv else null
    }

    private fun Double.pow(n: Int): Double { var r = 1.0; repeat(n) { r *= this }; return r }

    /** `_gia_tri_canh`: phần mẫu là mép thật; cạnh dọc mép khung (dưới nửa điểm ngoài còn trong ảnh) → null khi sát trong là giấy. */
    private fun sideValue(n: Int, c: IntArray): Double? {
        if (n < 3) return 0.0
        if (c[2] < 0.5 * n) return if (c[3] >= 0.8 * n) null else 0.0
        return c[0] / max(c[1].toDouble(), 1e-9)
    }

    /** `_DoMep`: đo mép giấy dọc pháp tuyến. */
    private class Measure(val lab: Array<Plane>, s: Double) {
        val w = lab[0].width
        val h = lab[0].height
        val d = max(5.0 * s, 0.012 * min(w, h))
        val step = max(1.0, STEP * s)
        val paper: BooleanArray
        val inner: BooleanArray     // giấy hoặc giấy trong bóng (chỉ dùng cho điểm phía trong)

        init {
            val p95 = lab[0].percentile(95.0)
            val n = w * h
            paper = BooleanArray(n); inner = BooleanArray(n)
            for (i in 0 until n) {
                val l = lab[0].v[i]; val a = lab[1].v[i] - 128f; val b = lab[2].v[i] - 128f
                val c = hypot(a, b)
                paper[i] = (l >= BRIGHT * p95 && c <= CHROMA) || (a >= RED && l >= 50f)
                inner[i] = paper[i] || (l >= SHADE_BRIGHT * p95 && c <= SHADE_CHROMA)
            }
        }

        private fun r(v: Double) = Math.rint(v).toInt()
        private fun inside(x: Int, y: Int) = x in 0 until w && y in 0 until h

        /** Điểm (px, py), pháp tuyến (nx, ny) hướng vào giấy → cộng vào acc: [mép thật, đo được, ngoài trong ảnh, sát trong là giấy]. */
        fun sample(px: Double, py: Double, nx: Double, ny: Double, acc: IntArray) {
            val tx = r(px + nx * d); val ty = r(py + ny * d)
            val ox = r(px - nx * d); val oy = r(py - ny * d)
            val vn = inside(ox, oy)
            if (vn) acc[2]++
            if (vn && inside(tx, ty)) {
                acc[1]++
                val xx = r(px - nx * 3 * d).coerceIn(0, w - 1); val xy = r(py - ny * 3 * d).coerceIn(0, h - 1)
                val ti = ty * w + tx; val ni = oy * w + ox; val xi = xy * w + xx
                var de = 0f
                for (c in 0..2) { val v = lab[c].v[ti] - lab[c].v[ni]; de += v * v }
                val lt = lab[0].v[ti]
                val trong = paper[ti] || (inner[ti] && lt - lab[0].v[ni] >= SHADE_STEP && lt - lab[0].v[xi] >= SHADE_STEP)
                if (sqrt(de) >= COLOR_STEP && trong && !paper[ni] && !paper[xi]) acc[0]++
            }
            val sx = r(px + nx * 2).coerceIn(0, w - 1); val sy = r(py + ny * 2).coerceIn(0, h - 1)
            if (paper[sy * w + sx]) acc[3]++
        }

        /** `_canh_khung`: điểm 4 cạnh của một tứ giác bất kỳ. */
        fun sides(q: List<Pt>): List<Double?> {
            val cx = q.sumOf { it.x } / 4; val cy = q.sumOf { it.y } / 4
            return List(4) { i ->
                val a = q[i]; val b = q[(i + 1) % 4]
                val len = a.dist(b)
                if (len < 1) return@List 0.0
                val dx = (b.x - a.x) / len; val dy = (b.y - a.y) / len
                var nx = -dy; var ny = dx
                if ((cx - (a.x + b.x) / 2) * nx + (cy - (a.y + b.y) / 2) * ny < 0) { nx = -nx; ny = -ny }
                val acc = IntArray(4)
                val n = max(0, ceil(((1 - TRIM) * len - TRIM * len) / step).toInt())
                for (j in 0 until n) { val t = TRIM * len + j * step; sample(a.x + dx * t, a.y + dy * t, nx, ny, acc) }
                sideValue(n, acc)
            }
        }
    }

    /** `_DuongMep`: một đường (điểm o, hướng u) và tổng dồn phép đo mỗi `step` px dọc nó, cả hai phía. */
    private class Line(m: Measure, val o: Pt, val u: Pt) {
        val n = Pt(-u.y, u.x)
        val step = m.step
        val t0: Double
        val cum: Array<IntArray>        // [phía +1, phía −1], mỗi phía (số mẫu + 1) × 4

        init {
            val diag = hypot(m.w.toDouble(), m.h.toDouble())
            val ts = ArrayList<Double>()
            var t = -diag
            while (t < diag) {
                val x = o.x + u.x * t; val y = o.y + u.y * t
                if (x >= -1 && x <= m.w && y >= -1 && y <= m.h) ts.add(t)
                t += step
            }
            t0 = ts.firstOrNull() ?: 0.0
            cum = Array(2) { side ->
                val sg = if (side == 0) 1.0 else -1.0
                val c = IntArray((ts.size + 1) * 4)
                val acc = IntArray(4)
                for ((j, tt) in ts.withIndex()) {
                    acc.fill(0)
                    m.sample(o.x + u.x * tt, o.y + u.y * tt, n.x * sg, n.y * sg, acc)
                    for (z in 0..3) c[(j + 1) * 4 + z] = c[j * 4 + z] + acc[z]
                }
                c
            }
        }

        /** Điểm đoạn a → b của đường (giấy ở phía có điểm `tam`). */
        fun side(a: Pt, b: Pt, tam: Pt): Double? {
            val pa = (a.x - o.x) * u.x + (a.y - o.y) * u.y
            val pb = (b.x - o.x) * u.x + (b.y - o.y) * u.y
            val ta = min(pa, pb); val tb = max(pa, pb)
            val len = tb - ta
            val c = cum[if ((tam.x - o.x) * n.x + (tam.y - o.y) * n.y > 0) 0 else 1]
            val rows = c.size / 4
            val i0 = ceil((ta + TRIM * len - t0) / step).toInt().coerceIn(0, rows - 1)
            val i1 = (floor((tb - TRIM * len - t0) / step).toInt() + 1).coerceIn(i0, rows - 1)
            return sideValue(i1 - i0, IntArray(4) { c[i1 * 4 + it] - c[i0 * 4 + it] })
        }
    }

    // ---- khung ứng viên

    /** `_khung_vung`: khung theo vùng sáng / vùng sáng + đỏ bìa. */
    private fun regionQuads(small: Rgb, lab: Array<Plane>, s: Double) = sequence {
        val w = small.width; val h = small.height
        val gray = small.gray().gaussian(1.4 * s)
        val t = otsu(gray.v)
        val red = BooleanArray(w * h) { lab[1].v[it] - 128f > RED && lab[0].v[it] > 60f }
        fun odd(v: Double) = max(1, v.roundToInt()).let { if (it % 2 == 0) it + 1 else it }
        val big = max(9, (0.04 * max(w, h)).toInt()) or 1
        for (tt in floatArrayOf(0.8f * t, t, 1.15f * t)) {
            for (withRed in booleanArrayOf(false, true)) {
                val m0 = Mask(w, h, BooleanArray(w * h) { gray.v[it] > tt || (withRed && red[it]) })
                val m = m0.close(odd(15 * s)).open(odd(7 * s))
                for (mm in listOf(m, openEllipse(m, big))) {
                    for (c in mm.components().take(3)) {
                        if (c.area < AREA_MIN * w * h) break
                        val hull = Geometry.hull(c.boundary)
                        if (hull.size < 4) continue
                        val per = Geometry.perimeter(hull)
                        for (e in doubleArrayOf(0.01, 0.02, 0.03, 0.05, 0.08)) {
                            val g = Geometry.approxClosed(hull, e * per)
                            if (g.size == 4 && convex(g)) { yield(g); break }
                        }
                        // Không có đường viền theo thứ tự như OpenCV (chỉ bao lồi): Douglas–Peucker trên bao lồi có khi đặt góc vào chỗ lồi
                        // của vật dính mép (dây, góc giấy quăn) → thêm tứ giác lớn nhất nội tiếp bao lồi (đã rút gọn 0,5 % chu vi).
                        yield(PaperFinder.maxAreaQuad(Geometry.approxClosed(hull, 0.005 * per)))
                        yield(minAreaRect(hull))
                    }
                }
            }
        }
    }

    /**
     * Mở hình thái (co rồi giãn) bằng nhân tròn cạnh `k` — tương đương `getStructuringElement(MORPH_ELLIPSE)` của OpenCV (nửa bề
     * rộng mỗi hàng làm tròn: khoảng cách² ≤ r² + r); ngoài ảnh: bật khi co, tắt khi giãn. Tính bằng biến đổi khoảng cách Euclid
     * (Felzenszwalb & Huttenlocher), O(số điểm ảnh) thay vì O(điểm × k).
     */
    fun openEllipse(m: Mask, k: Int): Mask {
        val r = k / 2
        if (r < 1) return m
        val lim = (r * r + r).toFloat()
        val eroded = distSq(m, false).let { d -> Mask(m.width, m.height, BooleanArray(d.size) { d[it] > lim }) }
        return distSq(eroded, true).let { d -> Mask(m.width, m.height, BooleanArray(d.size) { d[it] <= lim }) }
    }

    /** Bình phương khoảng cách Euclid từ mỗi điểm tới điểm gần nhất có `on == target` (chỉ trong ảnh). */
    private fun distSq(m: Mask, target: Boolean): FloatArray {
        val w = m.width; val h = m.height
        val inf = 1e20f
        val d = FloatArray(w * h) { if (m.on[it] == target) 0f else inf }
        val n = max(w, h)
        val f = FloatArray(n); val out = FloatArray(n); val v = IntArray(n); val z = FloatArray(n + 1)
        fun pass(len: Int) {
            var kk = 0; v[0] = 0; z[0] = -inf; z[1] = inf
            for (q in 1 until len) {
                var sx: Float
                while (true) {
                    val p = v[kk]
                    sx = ((f[q] + q.toFloat() * q) - (f[p] + p.toFloat() * p)) / (2f * (q - p))
                    if (sx <= z[kk] && kk > 0) kk-- else break
                }
                if (sx <= z[kk]) { v[kk] = q; z[kk] = -inf; z[kk + 1] = inf; continue }
                kk++; v[kk] = q; z[kk] = sx; z[kk + 1] = inf
            }
            kk = 0
            for (q in 0 until len) {
                while (z[kk + 1] < q) kk++
                val p = v[kk]
                out[q] = (q - p).toFloat() * (q - p) + f[p]
            }
        }
        for (x in 0 until w) { for (y in 0 until h) f[y] = d[y * w + x]; pass(h); for (y in 0 until h) d[y * w + x] = out[y] }
        for (y in 0 until h) { for (x in 0 until w) f[x] = d[y * w + x]; pass(w); for (x in 0 until w) d[y * w + x] = out[x] }
        return d
    }

    /** `_khung_duong`: tứ giác ghép từ hai cặp đường gần song song cắt nhau ≥ 60°; bỏ sớm khi một cạnh dưới [SIDE_MIN]. */
    private fun lineQuads(small: Rgb, m: Measure, s: Double) = sequence {
        val w = small.width; val h = small.height
        val segs = Lsd.segments(small.gray(), 0.02 * max(w, h))
        val ds = ArrayList<Line>()
        for ((o, u, len) in groupLines(segs, max(1.5, 4.0 * s), 30)) if (len >= 0.08 * min(w, h)) ds.add(Line(m, o, u))
        for ((o, u) in listOf(Pt(0.0, 0.0) to Pt(1.0, 0.0), Pt(0.0, h - 1.0) to Pt(1.0, 0.0),
                Pt(0.0, 0.0) to Pt(0.0, 1.0), Pt(w - 1.0, 0.0) to Pt(0.0, 1.0))) ds.add(Line(m, o, u))
        fun mod(a: Double) = ((a % PI) + PI) % PI
        val dir = ds.map { mod(atan2(it.u.y, it.u.x)) }
        val pairs = ArrayList<Triple<Int, Int, Double>>()
        val minGap = 0.25 * min(w, h)
        for (i in ds.indices) for (j in i + 1 until ds.size) {
            val dg = abs(dir[i] - dir[j])
            if (min(dg, PI - dg) <= Math.toRadians(20.0) &&
                abs((ds[j].o.x - ds[i].o.x) * ds[i].n.x + (ds[j].o.y - ds[i].o.y) * ds[i].n.y) >= minGap) {
                val sg = sign(ds[i].u.x * ds[j].u.x + ds[i].u.y * ds[j].u.y)
                pairs.add(Triple(i, j, mod(atan2(ds[i].u.y + ds[j].u.y * sg, ds[i].u.x + ds[j].u.x * sg))))
            }
        }
        for (x in pairs.indices) {
            val (i, j, g1) = pairs[x]
            for (y in x + 1 until pairs.size) {
                val (p, q, g2) = pairs[y]
                val dg = abs(g1 - g2)
                if (setOf(i, j, p, q).size < 4 || min(dg, PI - dg) < Math.toRadians(60.0)) continue
                val c = listOf(meet(ds[i], ds[p]), meet(ds[p], ds[j]), meet(ds[j], ds[q]), meet(ds[q], ds[i]))
                if (c.any { it == null }) continue
                val cc = c.map { it!! }
                if (cc.any { it.x < -0.02 * w || it.y < -0.02 * h || it.x > 1.02 * w || it.y > 1.02 * h } || !convex(cc)) continue
                val tam = Pt(cc.sumOf { it.x } / 4, cc.sumOf { it.y } / 4)
                val e = ArrayList<Double?>(4)
                var ok = true
                for ((kk, l) in listOf(p, j, q, i).withIndex()) {
                    val v = ds[l].side(cc[kk], cc[(kk + 1) % 4], tam)
                    if (v != null && v < SIDE_MIN) { ok = false; break }
                    e.add(v)
                }
                if (ok) yield(cc.map { Pt(it.x.coerceIn(0.0, w - 1.0), it.y.coerceIn(0.0, h - 1.0)) } to e)
            }
        }
    }

    private fun meet(a: Line, b: Line): Pt? {
        val cross = a.u.x * b.u.y - a.u.y * b.u.x
        if (abs(cross) < 1e-6) return null
        val t = ((b.o.x - a.o.x) * b.u.y - (b.o.y - a.o.y) * b.u.x) / cross
        return Pt(a.o.x + a.u.x * t, a.o.y + a.u.y * t)
    }

    /** Tứ giác lồi (như `isContourConvex`): mọi tích có hướng cùng dấu, khác 0. */
    fun convex(q: List<Pt>): Boolean {
        var sg = 0
        for (i in q.indices) {
            val c = Geometry.cross(q[i], q[(i + 1) % q.size], q[(i + 2) % q.size])
            val v = if (c > 0) 1 else if (c < 0) -1 else return false
            if (sg == 0) sg = v else if (v != sg) return false
        }
        return true
    }

    /** Hình chữ nhật diện tích nhỏ nhất bao đa giác lồi (như `boxPoints(minAreaRect)`), quay theo từng cạnh bao lồi. */
    fun minAreaRect(hull: List<Pt>): List<Pt> {
        var best: List<Pt> = hull
        var bestArea = Double.MAX_VALUE
        for (i in hull.indices) {
            val a = hull[i]; val b = hull[(i + 1) % hull.size]
            val len = a.dist(b)
            if (len < 1e-9) continue
            val ux = (b.x - a.x) / len; val uy = (b.y - a.y) / len
            var l0 = Double.MAX_VALUE; var l1 = -Double.MAX_VALUE; var n0 = Double.MAX_VALUE; var n1 = -Double.MAX_VALUE
            for (p in hull) {
                val l = (p.x - a.x) * ux + (p.y - a.y) * uy; val n = -(p.x - a.x) * uy + (p.y - a.y) * ux
                l0 = min(l0, l); l1 = max(l1, l); n0 = min(n0, n); n1 = max(n1, n)
            }
            val area = (l1 - l0) * (n1 - n0)
            if (area < bestArea) {
                bestArea = area
                fun at(l: Double, n: Double) = Pt(a.x + ux * l - uy * n, a.y + uy * l + ux * n)
                best = listOf(at(l0, n0), at(l1, n0), at(l1, n1), at(l0, n1))
            }
        }
        return best
    }

    /** `_gom_duong`: đoạn → đường (điểm giữa, hướng, tổng dài); đoạn dài trước, đoạn cùng hướng (±2,5°) sát đường thì vào chung. */
    fun groupLines(segs: List<DoubleArray>, distTol: Double, limit: Int): List<Triple<Pt, Pt, Double>> {
        val sinTol = sin(Math.toRadians(2.5))
        val len = segs.map { hypot(it[2] - it[0], it[3] - it[1]) }
        val groups = ArrayList<ArrayList<Int>>()
        val reps = ArrayList<Pair<Pt, Pt>>()      // (điểm a, pháp tuyến)
        for (i in segs.indices.sortedByDescending { len[it] }) {
            val d = segs[i]
            val ux = (d[2] - d[0]) / len[i]; val uy = (d[3] - d[1]) / len[i]
            var joined = false
            for ((c, rep) in reps.withIndex()) {
                val (o, n) = rep
                if (abs(ux * n.x + uy * n.y) <= sinTol && abs((d[0] - o.x) * n.x + (d[1] - o.y) * n.y) <= distTol &&
                    abs((d[2] - o.x) * n.x + (d[3] - o.y) * n.y) <= distTol) { groups[c].add(i); joined = true; break }
            }
            if (!joined) { groups.add(arrayListOf(i)); reps.add(Pt(d[0], d[1]) to Pt(-uy, ux)) }
        }
        return groups.map { g ->
            var sw = 0.0; var mx = 0.0; var my = 0.0
            for (i in g) { val d = segs[i]; sw += 2 * len[i]; mx += (d[0] + d[2]) * len[i]; my += (d[1] + d[3]) * len[i] }
            mx /= sw; my /= sw
            var sxx = 0.0; var syy = 0.0; var sxy = 0.0
            for (i in g) {
                val d = segs[i]
                for (e in 0..1) { val x = d[2 * e] - mx; val y = d[2 * e + 1] - my; sxx += len[i] * x * x; syy += len[i] * y * y; sxy += len[i] * x * y }
            }
            val th = 0.5 * atan2(2 * sxy, sxx - syy)
            Triple(Pt(mx, my), Pt(cos(th), sin(th)), g.sumOf { len[it] })
        }.sortedByDescending { it.third }.take(limit)
    }

    /**
     * `cccd._ty_le_that`: tỉ lệ rộng / cao thật của hình chữ nhật chụp phối cảnh (Zhang & He 2007), tâm quang học giữa ảnh;
     * không ước được tiêu cự hợp lý thì tỉ lệ cạnh trung bình trên ảnh. `q` xếp trên-trái → dưới-trái.
     */
    fun trueRatio(q: List<Pt>, w: Int, h: Int): Double {
        val (x0, y0) = q[0].x to q[0].y; val (x1, y1) = q[1].x to q[1].y
        val (x2, y2) = q[2].x to q[2].y; val (x3, y3) = q[3].x to q[3].y
        val apparent = (hypot(x1 - x0, y1 - y0) + hypot(x2 - x3, y2 - y3)) / max(hypot(x3 - x0, y3 - y0) + hypot(x2 - x1, y2 - y1), 1e-9)
        fun cross(a: DoubleArray, b: DoubleArray) = doubleArrayOf(a[1] - b[1], b[0] - a[0], a[0] * b[1] - a[1] * b[0])
        fun dot(a: DoubleArray, b: DoubleArray) = a[0] * b[0] + a[1] * b[1] + a[2]
        fun div(t: Double, m: Double) = if (m != 0.0) t / m else if (t == 0.0) Double.NaN else Double.POSITIVE_INFINITY * sign(t) * sign(m).let { if (it == 0.0) 1.0 else it }
        val tl = doubleArrayOf(x0, y0, 1.0); val tr = doubleArrayOf(x1, y1, 1.0)
        val br = doubleArrayOf(x2, y2, 1.0); val bl = doubleArrayOf(x3, y3, 1.0)
        val k2 = div(dot(cross(tl, br), bl), dot(cross(tr, br), bl))
        val k3 = div(dot(cross(tl, br), tr), dot(cross(bl, br), tr))
        val n2 = doubleArrayOf(k2 * x1 - x0, k2 * y1 - y0, k2 - 1.0)
        val n3 = doubleArrayOf(k3 * x3 - x0, k3 * y3 - y0, k3 - 1.0)
        val u0 = w / 2.0; val v0 = h / 2.0
        if (!(n2 + n3).all { it.isFinite() } || abs(n2[2] * n3[2]) < 1e-9) return apparent
        val f2 = -((n2[0] * n3[0] - (n2[0] * n3[2] + n2[2] * n3[0]) * u0 + n2[2] * n3[2] * u0 * u0) +
            (n2[1] * n3[1] - (n2[1] * n3[2] + n2[2] * n3[1]) * v0 + n2[2] * n3[2] * v0 * v0)) / (n2[2] * n3[2])
        val big = max(w, h).toDouble()
        if (!f2.isFinite() || f2 <= 0 || sqrt(f2) < 0.5 * big || sqrt(f2) > 3 * big) return apparent
        val f = sqrt(f2)
        fun len2(n: DoubleArray) = ((n[0] - u0 * n[2]) / f).let { it * it } + ((n[1] - v0 * n[2]) / f).let { it * it } + n[2] * n[2]
        val r2 = div(len2(n2), len2(n3))
        return if (r2.isFinite() && r2 > 0) sqrt(r2) else apparent
    }
}

/**
 * Đoạn thẳng kiểu LSD (von Gioi và cộng sự 2010) rút gọn, không phép thử NFA: ảnh xám làm mờ Gauss 0,75 rồi thu 0,8 lần (như
 * LSD), gradient 2 × 2, điểm có gradient > 2 / sin 22,5° xếp theo độ lớn giảm dần; mỗi hạt gom các điểm lân cận 8 hướng có hướng
 * đường đồng mức lệch ≤ 22,5° so với hướng vùng; vùng → hình chữ nhật theo trục quán tính. Vùng thưa (mật độ < 0,7) thì gom lại
 * với sai số góc = 2 × độ lệch góc quanh hạt, rồi thu bán kính quanh hạt 0,75 lần mỗi lượt (điểm bỏ ra trả lại cho hạt sau).
 */
object Lsd {
    private val TAU = Math.toRadians(22.5)
    private val RHO = 2.0 / sin(TAU)
    private const val DENSITY = 0.7
    private const val SCALE = 0.8
    private const val SIGMA = 0.6 / 0.8
    private const val MIN_REGION = 5

    /** Đoạn [x1, y1, x2, y2] trên ảnh `gray` dài ít nhất `minLen` px. */
    fun segments(gray: Plane, minLen: Double): List<DoubleArray> {
        val st = State(gray)
        val order = (0 until st.n).filter { st.free[it] }.sortedByDescending { st.mag[it] }
        val out = ArrayList<DoubleArray>()
        for (seed in order) {
            if (!st.free[seed]) continue
            val d = st.one(seed) ?: continue
            if (hypot(d[2] - d[0], d[3] - d[1]) >= minLen) out.add(d)
        }
        return out
    }

    private class State(gray: Plane) {
        val w = floor(gray.width * SCALE).toInt()
        val h = floor(gray.height * SCALE).toInt()
        val n = w * h
        val mag = FloatArray(n)
        val ang = FloatArray(n)
        val cs = FloatArray(n)
        val sn = FloatArray(n)
        val free = BooleanArray(n)
        private var buf = IntArray(1024)

        init {
            val g = gray.gaussian(SIGMA)
            // thu nhỏ song tuyến như cv2.INTER_LINEAR
            val img = FloatArray(n)
            val kx = gray.width.toDouble() / w; val ky = gray.height.toDouble() / h
            for (y in 0 until h) {
                val fy = ((y + 0.5) * ky - 0.5).coerceIn(0.0, gray.height - 1.0)
                val y0 = fy.toInt(); val y1 = min(y0 + 1, gray.height - 1); val ay = (fy - y0).toFloat()
                for (x in 0 until w) {
                    val fx = ((x + 0.5) * kx - 0.5).coerceIn(0.0, gray.width - 1.0)
                    val x0 = fx.toInt(); val x1 = min(x0 + 1, gray.width - 1); val ax = (fx - x0).toFloat()
                    val top = g.v[y0 * gray.width + x0] * (1 - ax) + g.v[y0 * gray.width + x1] * ax
                    val bot = g.v[y1 * gray.width + x0] * (1 - ax) + g.v[y1 * gray.width + x1] * ax
                    img[y * w + x] = top * (1 - ay) + bot * ay
                }
            }
            for (y in 0 until h - 1) for (x in 0 until w - 1) {
                val i = y * w + x
                val c1 = img[i + w + 1] - img[i]
                val c2 = img[i + 1] - img[i + w]
                val gx = c1 + c2; val gy = c1 - c2
                mag[i] = sqrt(gx * gx + gy * gy) / 2
                ang[i] = atan2(gx, -gy)
                cs[i] = cos(ang[i]); sn[i] = sin(ang[i])
                free[i] = mag[i] > RHO
            }
        }

        /** Gom vùng từ hạt với sai số góc `tau` → (điểm, số điểm) trong `buf`. */
        fun grow(seed: Int, tau: Double): Int {
            free[seed] = false
            var size = 0
            fun push(p: Int) { if (size == buf.size) buf = buf.copyOf(size * 2); buf[size++] = p }
            push(seed)
            var sc = cs[seed].toDouble(); var ss = sn[seed].toDouble()
            var dir = ang[seed].toDouble()
            var i = 0
            while (i < size) {
                val p = buf[i++]
                val x = p % w; val y = p / w
                for (yy in y - 1..y + 1) {
                    if (yy < 0 || yy >= h) continue
                    for (xx in x - 1..x + 1) {
                        if (xx < 0 || xx >= w) continue
                        val q = yy * w + xx
                        if (!free[q]) continue
                        var d = abs(ang[q] - dir)
                        if (d > PI) d = 2 * PI - d
                        if (d <= tau) {
                            free[q] = false
                            push(q)
                            sc += cs[q]; ss += sn[q]
                            dir = atan2(ss, sc)
                        }
                    }
                }
            }
            return size
        }

        /** Hình chữ nhật của vùng: [cx, cy, ux, uy, l0, l1, rộng, mật độ]. */
        fun rect(pts: IntArray, size: Int): DoubleArray {
            var sw = 0.0; var cx = 0.0; var cy = 0.0
            for (k in 0 until size) { val p = pts[k]; val m = mag[p].toDouble(); sw += m; cx += m * (p % w + 0.5); cy += m * (p / w + 0.5) }
            cx /= sw; cy /= sw
            var ixx = 0.0; var iyy = 0.0; var ixy = 0.0
            for (k in 0 until size) {
                val p = pts[k]; val m = mag[p].toDouble(); val dx = p % w + 0.5 - cx; val dy = p / w + 0.5 - cy
                ixx += m * dy * dy; iyy += m * dx * dx; ixy -= m * dx * dy
            }
            val lam = 0.5 * (ixx + iyy - sqrt((ixx - iyy) * (ixx - iyy) + 4 * ixy * ixy))
            val th = if (abs(ixx) > abs(iyy)) atan2(lam - ixx, ixy) else atan2(ixy, lam - iyy)
            val ux = cos(th); val uy = sin(th)
            var l0 = Double.MAX_VALUE; var l1 = -Double.MAX_VALUE; var n0 = Double.MAX_VALUE; var n1 = -Double.MAX_VALUE
            for (k in 0 until size) {
                val p = pts[k]; val dx = p % w + 0.5 - cx; val dy = p / w + 0.5 - cy
                val l = dx * ux + dy * uy; val nn = -dx * uy + dy * ux
                l0 = min(l0, l); l1 = max(l1, l); n0 = min(n0, nn); n1 = max(n1, nn)
            }
            val width = n1 - n0
            return doubleArrayOf(cx, cy, ux, uy, l0, l1, width, size / max((l1 - l0 + 1) * (width + 1), 1e-9))
        }

        private fun release(pts: IntArray, from: Int, to: Int) { for (k in from until to) free[pts[k]] = true }

        fun one(seed: Int): DoubleArray? {
            var size = grow(seed, TAU)
            if (size < MIN_REGION) return null
            var pts = buf.copyOf(size)
            var r = rect(pts, size)
            if (r[7] < DENSITY) {
                val sx = seed % w + 0.5; val sy = seed / w + 0.5
                val a0 = ang[seed].toDouble()
                var cnt = 0; var sum = 0.0; var sum2 = 0.0
                for (k in 0 until size) {
                    val p = pts[k]
                    if (hypot(p % w + 0.5 - sx, p / w + 0.5 - sy) < r[6]) {
                        var d = ang[p] - a0
                        while (d > PI) d -= 2 * PI
                        while (d < -PI) d += 2 * PI
                        cnt++; sum += d; sum2 += d * d
                    }
                }
                val tau2 = if (cnt > 1) 2 * sqrt(max(sum2 / cnt - (sum / cnt) * (sum / cnt), 0.0)) else TAU
                release(pts, 0, size)
                size = grow(seed, min(tau2, TAU))
                if (size < 2) return null
                pts = buf.copyOf(size)
                r = rect(pts, size)
                while (r[7] < DENSITY) {
                    var far = 0.0
                    for (k in 0 until size) { val p = pts[k]; far = max(far, hypot(p % w + 0.5 - sx, p / w + 0.5 - sy)) }
                    val rad = 0.75 * far
                    val keep = IntArray(size); var nk = 0; val drop = IntArray(size); var nd = 0
                    for (k in 0 until size) {
                        val p = pts[k]
                        if (hypot(p % w + 0.5 - sx, p / w + 0.5 - sy) <= rad) keep[nk++] = p else drop[nd++] = p
                    }
                    if (nk < 2 || nd == 0) { release(pts, 0, size); return null }
                    release(drop, 0, nd)
                    pts = keep; size = nk
                    r = rect(pts, size)
                }
            }
            val (cx, cy, ux, uy, l0) = r
            val l1 = r[5]
            return doubleArrayOf((cx + ux * l0) / SCALE, (cy + uy * l0) / SCALE, (cx + ux * l1) / SCALE, (cy + uy * l1) / SCALE)
        }
    }
}
