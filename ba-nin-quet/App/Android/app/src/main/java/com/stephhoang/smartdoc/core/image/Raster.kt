package com.stephhoang.smartdoc.core.image

import kotlin.math.abs
import kotlin.math.cbrt
import kotlin.math.exp
import kotlin.math.max
import kotlin.math.min
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sqrt

/**
 * Ảnh màu thuần Kotlin (ARGB như `Bitmap.getPixels`) và các phép cơ bản cần cho tìm tờ giấy / thẻ — tương đương phần OpenCV
 * mà `cat_giay.py`, `cccd.py`, `anh.py` của Bá Nin dùng. Không phụ thuộc Android nên test JVM được.
 */
class Rgb(val width: Int, val height: Int, val argb: IntArray) {
    init { require(argb.size == width * height) }

    fun r(i: Int) = (argb[i] shr 16) and 0xFF
    fun g(i: Int) = (argb[i] shr 8) and 0xFF
    fun b(i: Int) = argb[i] and 0xFF

    /** Thu nhỏ trung bình vùng (INTER_AREA) cho cạnh dài ≤ `maxSide`. Không phóng to. */
    fun downscaled(maxSide: Int): Rgb {
        val k = maxSide.toDouble() / max(width, height)
        if (k >= 1.0) return this
        val w = max(1, (width * k).roundToInt())
        val h = max(1, (height * k).roundToInt())
        val out = IntArray(w * h)
        for (y in 0 until h) {
            val y0 = y * height / h
            val y1 = max(y0 + 1, (y + 1) * height / h)
            for (x in 0 until w) {
                val x0 = x * width / w
                val x1 = max(x0 + 1, (x + 1) * width / w)
                var sr = 0; var sg = 0; var sb = 0; var n = 0
                for (yy in y0 until y1) {
                    var i = yy * width + x0
                    for (xx in x0 until x1) {
                        val p = argb[i++]
                        sr += (p shr 16) and 0xFF; sg += (p shr 8) and 0xFF; sb += p and 0xFF; n++
                    }
                }
                out[y * w + x] = (0xFF shl 24) or ((sr / n) shl 16) or ((sg / n) shl 8) or (sb / n)
            }
        }
        return Rgb(w, h, out)
    }

    fun gray(): Plane {
        val out = FloatArray(width * height)
        for (i in out.indices) out[i] = (0.299f * r(i) + 0.587f * g(i) + 0.114f * b(i))
        return Plane(width, height, out)
    }

    /** Ba kênh Lab theo thang 8 bit của OpenCV (L·2,55; a+128; b+128). */
    fun lab(): Array<Plane> {
        val n = width * height
        val l = FloatArray(n); val a = FloatArray(n); val bb = FloatArray(n)
        for (i in 0 until n) {
            val rl = LIN[r(i)]; val gl = LIN[g(i)]; val bl = LIN[b(i)]
            val x = (0.412453f * rl + 0.357580f * gl + 0.180423f * bl) / 0.950456f
            val y = 0.212671f * rl + 0.715160f * gl + 0.072169f * bl
            val z = (0.019334f * rl + 0.119193f * gl + 0.950227f * bl) / 1.088754f
            val fx = f(x); val fy = f(y); val fz = f(z)
            l[i] = (if (y > 0.008856f) 116f * fy - 16f else 903.3f * y) * 2.55f
            a[i] = 500f * (fx - fy) + 128f
            bb[i] = 200f * (fy - fz) + 128f
        }
        return arrayOf(Plane(width, height, l), Plane(width, height, a), Plane(width, height, bb))
    }

    fun channels(): Array<Plane> {
        val n = width * height
        val rr = FloatArray(n); val gg = FloatArray(n); val bb = FloatArray(n)
        for (i in 0 until n) { rr[i] = r(i).toFloat(); gg[i] = g(i).toFloat(); bb[i] = b(i).toFloat() }
        return arrayOf(Plane(width, height, rr), Plane(width, height, gg), Plane(width, height, bb))
    }

    fun blurred(sigma: Double): Rgb {
        val c = channels().map { it.gaussian(sigma) }
        val out = IntArray(width * height)
        for (i in out.indices) {
            out[i] = (0xFF shl 24) or (clamp8(c[0].v[i]) shl 16) or (clamp8(c[1].v[i]) shl 8) or clamp8(c[2].v[i])
        }
        return Rgb(width, height, out)
    }

    companion object {
        private val LIN = FloatArray(256) { v ->
            val c = v / 255.0
            (if (c <= 0.04045) c / 12.92 else ((c + 0.055) / 1.055).pow(2.4)).toFloat()
        }
        private fun f(t: Float) = if (t > 0.008856f) cbrt(t) else 7.787f * t + 16f / 116f
        fun clamp8(v: Float) = v.roundToInt().coerceIn(0, 255)
    }
}

/** Một kênh số thực. */
class Plane(val width: Int, val height: Int, val v: FloatArray) {
    operator fun get(x: Int, y: Int) = v[y * width + x]

    /** Làm mờ Gauss tách hai chiều, mép lặp điểm biên (BORDER_REPLICATE gần đúng). */
    fun gaussian(sigma: Double): Plane {
        if (sigma <= 0) return this
        val radius = max(1, (sigma * 3).roundToInt())
        val k = FloatArray(2 * radius + 1) { i -> exp(-((i - radius) * (i - radius)) / (2 * sigma * sigma)).toFloat() }
        val s = k.sum(); for (i in k.indices) k[i] /= s
        val tmp = FloatArray(v.size)
        for (y in 0 until height) for (x in 0 until width) {
            var acc = 0f
            for (j in k.indices) acc += k[j] * v[y * width + (x + j - radius).coerceIn(0, width - 1)]
            tmp[y * width + x] = acc
        }
        val out = FloatArray(v.size)
        for (y in 0 until height) for (x in 0 until width) {
            var acc = 0f
            for (j in k.indices) acc += k[j] * tmp[(y + j - radius).coerceIn(0, height - 1) * width + x]
            out[y * width + x] = acc
        }
        return Plane(width, height, out)
    }

    fun percentile(p: Double): Float = percentileOf(v, p)

    /** Laplacian 4 lân cận (như `do_anh` của Bá Nin: a[:-2,1:-1]+a[2:,1:-1]+a[1:-1,:-2]+a[1:-1,2:]-4a), cỡ (w-2)×(h-2). */
    fun laplacian(): Plane {
        val w = width - 2; val h = height - 2
        val out = FloatArray(max(0, w) * max(0, h))
        for (y in 0 until h) for (x in 0 until w) {
            val c = v[(y + 1) * width + x + 1]
            out[y * w + x] = v[y * width + x + 1] + v[(y + 2) * width + x + 1] + v[(y + 1) * width + x] + v[(y + 1) * width + x + 2] - 4 * c
        }
        return Plane(w, h, out)
    }

    /** Phương sai của ô [x0,x1)×[y0,y1). */
    fun variance(x0: Int, y0: Int, x1: Int, y1: Int): Double {
        var s = 0.0; var s2 = 0.0; var n = 0
        for (y in y0 until y1) for (x in x0 until x1) { val a = v[y * width + x].toDouble(); s += a; s2 += a * a; n++ }
        if (n == 0) return 0.0
        val m = s / n
        return s2 / n - m * m
    }

    /** Độ lớn gradient Sobel. */
    fun sobel(): Plane {
        val out = FloatArray(v.size)
        for (y in 1 until height - 1) for (x in 1 until width - 1) {
            fun p(dx: Int, dy: Int) = v[(y + dy) * width + x + dx]
            val gx = p(1, -1) + 2 * p(1, 0) + p(1, 1) - p(-1, -1) - 2 * p(-1, 0) - p(-1, 1)
            val gy = p(-1, 1) + 2 * p(0, 1) + p(1, 1) - p(-1, -1) - 2 * p(0, -1) - p(1, -1)
            out[y * width + x] = sqrt(gx * gx + gy * gy)
        }
        return Plane(width, height, out)
    }

    companion object {
        fun percentileOf(values: FloatArray, p: Double): Float {
            if (values.isEmpty()) return 0f
            val s = values.copyOf(); s.sort()
            val pos = p / 100.0 * (s.size - 1)
            val lo = pos.toInt(); val hi = min(lo + 1, s.size - 1)
            return (s[lo] + (s[hi] - s[lo]) * (pos - lo)).toFloat()
        }
    }
}

/**
 * Gradient màu Di Zenzo trên ba kênh Lab: độ lớn (đơn vị Lab 8 bit / điểm ảnh, như Sobel ÷ 8) và hướng pháp tuyến cạnh
 * (nx, ny). Bắt được cạnh thẻ xanh nhạt trên nền trắng — chênh sáng ít nhưng chênh màu (kênh b) rõ.
 */
class ColorGradient(val width: Int, val height: Int, val mag: FloatArray, val nx: FloatArray, val ny: FloatArray) {
    /** Độ lớn tại điểm gần (x, y) nhất nếu hướng gradient lệch hướng (ux, uy) không quá ~32°, ngoài ra 0. */
    fun along(x: Double, y: Double, ux: Double, uy: Double): Double {
        val ix = x.roundToInt(); val iy = y.roundToInt()
        if (ix < 0 || iy < 0 || ix >= width || iy >= height) return 0.0
        val i = iy * width + ix
        return if (abs(nx[i] * ux + ny[i] * uy) >= 0.85) mag[i].toDouble() else 0.0
    }

    /** Cạnh ô vuông đo mức vân tại chỗ: ~1/24 cạnh ngắn của ảnh (16 px trên ảnh 375 × 500). */
    val block = max(8, min(width, height) / 24)
    private val cols = (width + block - 1) / block

    /**
     * Trung vị độ lớn trong từng ô [block] × [block] — mức "vân" tại chỗ (vải, gỗ, cỏ trong tranh). Đo theo ô, không cả ảnh:
     * tranh có cỏ rậm mà mép thẻ nằm trên lề giấy trắng thì vân cỏ không được đè mất cạnh mờ giữa thẻ và lề giấy.
     */
    private val localMedian: FloatArray by lazy {
        val rows = (height + block - 1) / block
        FloatArray(cols * rows) { b ->
            val x0 = (b % cols) * block; val y0 = (b / cols) * block
            val x1 = min(width, x0 + block); val y1 = min(height, y0 + block)
            val v = FloatArray((x1 - x0) * (y1 - y0))
            var k = 0
            for (y in y0 until y1) for (x in x0 until x1) v[k++] = mag[y * width + x]
            Plane.percentileOf(v, 50.0)
        }
    }

    /** Trung vị độ lớn cả ảnh — mức "vân" chung (vải, gỗ, thảm), lấy trên lưới thưa cho nhanh. */
    val median: Float by lazy {
        val step = max(1, (mag.size / 20000.0).roundToInt())
        Plane.percentileOf(FloatArray(mag.size / step) { mag[it * step] }, 50.0)
    }

    /**
     * Mức vân tại điểm (x, y): trung vị của ô chứa điểm, không quá [median] — chỗ phẳng (lề giấy, mặt thẻ) hạ ngưỡng xuống,
     * nhưng ô lẫn nửa cỏ nửa thẻ không được nâng ngưỡng lên quá mức chung (sẽ đè mất cạnh thẻ thật).
     */
    fun noiseAt(x: Int, y: Int): Float =
        min(median, localMedian[(y.coerceIn(0, height - 1) / block) * cols + x.coerceIn(0, width - 1) / block])

    /**
     * Cạnh kiểu Canny trên gradient màu: giữ điểm cực đại dọc pháp tuyến, ngưỡng trễ — điểm yếu (≥ `low`) giữ lại khi nối được
     * tới điểm mạnh (≥ `high`), nên cạnh mờ mà liền mạch (thẻ nhạt trên nền trắng) vẫn liền, còn nhiễu rời thì rơi.
     * `noise` > 0: hai ngưỡng tại mỗi điểm nâng lên ít nhất `noise` × [noiseAt] (giữ tỉ lệ cao / thấp).
     * `minRun` > 0: chuỗi điểm yếu không nối tới điểm mạnh vẫn giữ khi trải dài ≥ `minRun` px.
     */
    fun edges(low: Float, high: Float, noise: Float = 0f, minRun: Int = 0): Mask {
        val w = width; val h = height
        val strong = BooleanArray(w * h); val weak = BooleanArray(w * h)
        val ratio = high / low
        for (y in 1 until h - 1) for (x in 1 until w - 1) {
            val i = y * w + x
            val m = mag[i]
            if (m < low) continue
            val lo = if (noise > 0f) max(low, noise * noiseAt(x, y)) else low
            if (m < lo) continue
            val hi = lo * ratio
            val ax = abs(nx[i]); val ay = abs(ny[i])
            val (n1, n2) = when {
                ay <= ax * 0.4142f -> mag[i - 1] to mag[i + 1]
                ay >= ax * 2.4142f -> mag[i - w] to mag[i + w]
                (nx[i] > 0) == (ny[i] > 0) -> mag[i - w - 1] to mag[i + w + 1]
                else -> mag[i - w + 1] to mag[i + w - 1]
            }
            if (m < n1 || m < n2) continue
            if (m >= hi) strong[i] = true else weak[i] = true
        }
        val stack = ArrayDeque<Int>()
        for (i in strong.indices) if (strong[i]) stack.add(i)
        while (stack.isNotEmpty()) {
            val i = stack.removeLast()
            val x = i % w; val y = i / w
            for (dy in -1..1) for (dx in -1..1) {
                val qx = x + dx; val qy = y + dy
                if (qx < 0 || qy < 0 || qx >= w || qy >= h) continue
                val j = qy * w + qx
                if (weak[j]) { weak[j] = false; strong[j] = true; stack.add(j) }
            }
        }
        if (minRun > 0) for (start in weak.indices) {
            if (!weak[start]) continue
            // Chuỗi yếu không nối tới điểm mạnh: giữ khi trải dài ≥ minRun (cạnh thẻ mờ trên tường trắng có vân), bỏ khi gọn (hạt vân).
            val chain = ArrayList<Int>(); weak[start] = false; stack.add(start)
            var x0 = w; var y0 = h; var x1 = -1; var y1 = -1
            while (stack.isNotEmpty()) {
                val i = stack.removeLast(); chain.add(i)
                val x = i % w; val y = i / w
                x0 = min(x0, x); x1 = max(x1, x); y0 = min(y0, y); y1 = max(y1, y)
                for (dy in -1..1) for (dx in -1..1) {
                    val qx = x + dx; val qy = y + dy
                    if (qx < 0 || qy < 0 || qx >= w || qy >= h) continue
                    val j = qy * w + qx
                    if (weak[j]) { weak[j] = false; stack.add(j) }
                }
            }
            if (max(x1 - x0, y1 - y0) + 1 >= minRun) for (i in chain) strong[i] = true
        }
        return Mask(w, h, strong)
    }

    companion object {
        fun of(lab: Array<Plane>): ColorGradient {
            val w = lab[0].width; val h = lab[0].height
            val mag = FloatArray(w * h); val nx = FloatArray(w * h); val ny = FloatArray(w * h)
            for (y in 1 until h - 1) for (x in 1 until w - 1) {
                var gxx = 0f; var gyy = 0f; var gxy = 0f
                for (c in 0..2) {
                    val v = lab[c].v
                    val i = y * w + x
                    val gx = (v[i - w + 1] + 2 * v[i + 1] + v[i + w + 1] - v[i - w - 1] - 2 * v[i - 1] - v[i + w - 1]) / 8
                    val gy = (v[i + w - 1] + 2 * v[i + w] + v[i + w + 1] - v[i - w - 1] - 2 * v[i - w] - v[i - w + 1]) / 8
                    gxx += gx * gx; gyy += gy * gy; gxy += gx * gy
                }
                val i = y * w + x
                val d = sqrt((gxx - gyy) * (gxx - gyy) + 4 * gxy * gxy)
                mag[i] = sqrt(0.5f * (gxx + gyy + d))
                val a = 0.5 * kotlin.math.atan2(2.0 * gxy, (gxx - gyy).toDouble())
                nx[i] = kotlin.math.cos(a).toFloat(); ny[i] = kotlin.math.sin(a).toFloat()
            }
            return ColorGradient(w, h, mag, nx, ny)
        }
    }
}

/** Mặt nạ nhị phân. */
class Mask(val width: Int, val height: Int, val on: BooleanArray = BooleanArray(width * height)) {
    operator fun get(x: Int, y: Int) = on[y * width + x]
    fun count() = on.count { it }

    /** Co / giãn theo ô vuông cạnh `size` (tách hai chiều, ngoài ảnh coi như tắt khi giãn, bật khi co — như OpenCV). */
    fun dilate(size: Int) = morph(size, true)
    fun erode(size: Int) = morph(size, false)
    fun close(size: Int) = dilate(size).erode(size)
    fun open(size: Int) = erode(size).dilate(size)

    private fun morph(size: Int, grow: Boolean): Mask {
        if (size <= 1) return this
        val r = size / 2
        val tmp = BooleanArray(on.size)
        for (y in 0 until height) {
            // tổng tiền tố từng hàng
            val pre = IntArray(width + 1)
            for (x in 0 until width) pre[x + 1] = pre[x] + if (on[y * width + x]) 1 else 0
            for (x in 0 until width) {
                val a = max(0, x - r); val b = min(width - 1, x + r)
                val n = pre[b + 1] - pre[a]
                tmp[y * width + x] = if (grow) n > 0 else n == (b - a + 1)
            }
        }
        val out = BooleanArray(on.size)
        for (x in 0 until width) {
            val pre = IntArray(height + 1)
            for (y in 0 until height) pre[y + 1] = pre[y] + if (tmp[y * width + x]) 1 else 0
            for (y in 0 until height) {
                val a = max(0, y - r); val b = min(height - 1, y + r)
                val n = pre[b + 1] - pre[a]
                out[y * width + x] = if (grow) n > 0 else n == (b - a + 1)
            }
        }
        return Mask(width, height, out)
    }

    /** Các vùng liên thông 8 hướng, lớn nhất trước. */
    fun components(): List<Component> {
        val label = IntArray(on.size) { -1 }
        val result = ArrayList<Component>()
        val stack = IntArray(on.size)
        for (start in on.indices) {
            if (!on[start] || label[start] >= 0) continue
            val id = result.size
            var top = 0; stack[top++] = start; label[start] = id
            var area = 0; var minX = width; var minY = height; var maxX = -1; var maxY = -1
            val boundary = ArrayList<Int>()
            while (top > 0) {
                val p = stack[--top]
                area++
                val x = p % width; val y = p / width
                if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y
                var edge = false
                for (dy in -1..1) for (dx in -1..1) {
                    if (dx == 0 && dy == 0) continue
                    val nx = x + dx; val ny = y + dy
                    if (nx < 0 || ny < 0 || nx >= width || ny >= height) { edge = true; continue }
                    val q = ny * width + nx
                    if (!on[q]) { edge = true; continue }
                    if (label[q] < 0) { label[q] = id; stack[top++] = q }
                }
                if (edge) boundary.add(p)
            }
            result.add(Component(area, minX, minY, maxX, maxY, boundary.map { Pt(it % width + 0.5, it / width + 0.5) }))
        }
        return result.sortedByDescending { it.area }
    }
}

data class Pt(val x: Double, val y: Double) {
    operator fun minus(o: Pt) = Pt(x - o.x, y - o.y)
    operator fun plus(o: Pt) = Pt(x + o.x, y + o.y)
    operator fun times(k: Double) = Pt(x * k, y * k)
    fun dist(o: Pt) = sqrt((x - o.x) * (x - o.x) + (y - o.y) * (y - o.y))
}

data class Component(val area: Int, val minX: Int, val minY: Int, val maxX: Int, val maxY: Int, val boundary: List<Pt>)

/** Hình học phẳng: bao lồi, Douglas–Peucker, diện tích, xếp góc. */
object Geometry {
    fun cross(o: Pt, a: Pt, b: Pt) = (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)

    /** Bao lồi (Andrew), ngược chiều kim đồng hồ trong hệ ảnh y xuống. */
    fun hull(points: List<Pt>): List<Pt> {
        val p = points.distinct().sortedWith(compareBy<Pt> { it.x }.thenBy { it.y })
        if (p.size < 3) return p
        val lower = ArrayList<Pt>()
        for (q in p) { while (lower.size >= 2 && cross(lower[lower.size - 2], lower.last(), q) <= 0) lower.removeAt(lower.size - 1); lower.add(q) }
        val upper = ArrayList<Pt>()
        for (q in p.asReversed()) { while (upper.size >= 2 && cross(upper[upper.size - 2], upper.last(), q) <= 0) upper.removeAt(upper.size - 1); upper.add(q) }
        lower.removeAt(lower.size - 1); upper.removeAt(upper.size - 1)
        return lower + upper
    }

    fun area(poly: List<Pt>): Double {
        var s = 0.0
        for (i in poly.indices) { val a = poly[i]; val b = poly[(i + 1) % poly.size]; s += a.x * b.y - b.x * a.y }
        return abs(s) / 2
    }

    fun perimeter(poly: List<Pt>) = poly.indices.sumOf { poly[it].dist(poly[(it + 1) % poly.size]) }

    private fun segDist(p: Pt, a: Pt, b: Pt): Double {
        val d = b - a
        val len2 = d.x * d.x + d.y * d.y
        if (len2 == 0.0) return p.dist(a)
        val t = (((p.x - a.x) * d.x + (p.y - a.y) * d.y) / len2).coerceIn(0.0, 1.0)
        return p.dist(a + d * t)
    }

    /** Douglas–Peucker trên đa giác khép (như `approxPolyDP(closed=true)`). */
    fun approxClosed(poly: List<Pt>, eps: Double): List<Pt> {
        if (poly.size <= 4) return poly
        // điểm khởi đầu: hai điểm xa nhau nhất (ước nhanh: điểm 0 và điểm xa nó nhất)
        val i0 = 0
        val i1 = poly.indices.maxBy { poly[it].dist(poly[i0]) }
        val a = poly.subList(i0, i1 + 1)
        val b = poly.subList(i1, poly.size) + poly[i0]
        val ra = dp(a, eps); val rb = dp(b, eps)
        return ra.dropLast(1) + rb.dropLast(1)
    }

    private fun dp(pts: List<Pt>, eps: Double): List<Pt> {
        if (pts.size < 3) return pts
        var idx = -1; var best = -1.0
        for (i in 1 until pts.size - 1) { val d = segDist(pts[i], pts.first(), pts.last()); if (d > best) { best = d; idx = i } }
        if (best <= eps) return listOf(pts.first(), pts.last())
        return dp(pts.subList(0, idx + 1), eps).dropLast(1) + dp(pts.subList(idx, pts.size), eps)
    }

    /** 4 góc → (trên-trái, trên-phải, dưới-phải, dưới-trái) theo góc quanh tâm, như `_xep_vong` của Bá Nin. */
    fun ordered(q: List<Pt>): List<Pt> {
        val cx = q.sumOf { it.x } / q.size; val cy = q.sumOf { it.y } / q.size
        val s = q.sortedBy { kotlin.math.atan2(it.y - cy, it.x - cx) }
        val start = s.indices.minBy { s[it].x + s[it].y }
        return List(s.size) { s[(start + it) % s.size] }
    }

    fun pointInConvex(p: Pt, poly: List<Pt>): Boolean {
        var sign = 0
        for (i in poly.indices) {
            val c = cross(poly[i], poly[(i + 1) % poly.size], p)
            val s = if (c > 0) 1 else if (c < 0) -1 else 0
            if (s != 0) { if (sign == 0) sign = s else if (s != sign) return false }
        }
        return true
    }

    /** Khoảng cách tới cạnh gần nhất của đa giác. */
    fun distanceToEdges(p: Pt, poly: List<Pt>) = poly.indices.minOf { segDist(p, poly[it], poly[(it + 1) % poly.size]) }
}

fun otsu(values: FloatArray): Float {
    val hist = IntArray(256)
    for (x in values) hist[x.roundToInt().coerceIn(0, 255)]++
    val total = values.size
    var sum = 0.0
    for (i in 0..255) sum += i.toDouble() * hist[i]
    var sumB = 0.0; var wB = 0; var best = 0.0; var t = 0
    for (i in 0..255) {
        wB += hist[i]; if (wB == 0) continue
        val wF = total - wB; if (wF == 0) break
        sumB += i.toDouble() * hist[i]
        val mB = sumB / wB; val mF = (sum - sumB) / wF
        val between = wB.toDouble() * wF * (mB - mF) * (mB - mF)
        if (between > best) { best = between; t = i }
    }
    return t.toFloat()
}
