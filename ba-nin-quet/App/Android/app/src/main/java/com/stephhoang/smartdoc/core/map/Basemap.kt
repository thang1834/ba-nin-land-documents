package com.stephhoang.smartdoc.core.map

import kotlin.math.PI
import kotlin.math.atan
import kotlin.math.cos
import kotlin.math.exp
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.log2
import kotlin.math.pow
import kotlin.math.tan

/**
 * Lớp nền của tab Bản đồ — cùng năm lựa chọn, cùng nguồn ảnh với trang Bản đồ của app máy tính (`NEN` trong
 * `ui/web/src/components/chung/ban-do/ban-do-leaflet.ts`). `native`: mức phóng lớn nhất nguồn có ảnh (phóng hơn thì phóng to ảnh mức đó).
 */
data class Basemap(val name: String, val url: String, val native: Int, val satellite: Boolean, val credit: String) {
    fun tileUrl(z: Int, x: Int, y: Int) = url.replace("{z}", "$z").replace("{x}", "$x").replace("{y}", "$y")

    companion object {
        val ALL = listOf(
            Basemap("Vệ tinh (Google)", "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}", 20, true, "© Google"),
            Basemap("Vệ tinh (Esri)", "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}", 18, true, "© Esri"),
            Basemap("Đường phố (Google)", "https://mt1.google.com/vt/lyrs=m&x={x}&y={y}&z={z}", 20, false, "© Google"),
            Basemap("Đường phố (OpenStreetMap)", "https://tile.openstreetmap.org/{z}/{x}/{y}.png", 19, false, "© OpenStreetMap"),
            Basemap("Không nền", "", 19, false, ""),
        )

        /** Lựa chọn đã lưu theo tên; tên lạ / chưa chọn → Vệ tinh (Google) như mặc định của app máy tính. */
        fun named(name: String?) = ALL.firstOrNull { it.name == name } ?: ALL.first()
    }
}

/** Web Mercator (EPSG:3857) của ảnh nền: tọa độ mặt phẳng (bắc, đông) mét Mercator, ô ảnh 256 px theo `z/x/y` như Leaflet. */
object WebMercator {
    const val R = 6378137.0
    const val HALF = PI * R
    const val TILE = 256

    fun east(lon: Double) = R * lon * PI / 180
    fun north(lat: Double) = R * ln(tan(PI / 4 + lat * PI / 360))
    fun lat(north: Double) = (2 * atan(exp(north / R)) - PI / 2) * 180 / PI

    /** Vòng WGS84 xếp phẳng `lon0, lat0, lon1, lat1, …` → vòng mặt phẳng `bắc0, đông0, …` (cùng thứ tự như vòng VN-2000 `x, y`). */
    fun ring(wgs: DoubleArray): DoubleArray {
        val out = DoubleArray(wgs.size)
        var i = 0
        while (i + 1 < wgs.size) { out[i] = north(wgs[i + 1]); out[i + 1] = east(wgs[i]); i += 2 }
        return out
    }

    data class Tile(val z: Int, val x: Int, val y: Int) {
        /** Khung ô ảnh trên mặt phẳng (bắc, đông). */
        val box: MapBox get() {
            val size = 2 * HALF / 2.0.pow(z)
            val e0 = -HALF + x * size; val n1 = HALF - y * size
            return MapBox(n1 - size, e0, n1, e0 + size)
        }
        val parent get() = Tile(z - 1, x / 2, y / 2)
    }

    /**
     * Mức ô ảnh cho `pxPerUnit` điểm ảnh màn hình trên một mét Mercator: ô 256 px hiện cỡ khoảng 256 dp như Leaflet (mật độ `density`),
     * trong [0, native] — phóng hơn mức `native` thì phóng to ảnh mức đó.
     */
    fun zoom(pxPerUnit: Double, density: Float, native: Int): Int {
        val z = log2(pxPerUnit * 2 * HALF / (TILE * density.coerceAtLeast(1f)))
        return floor(z + 0.6).toInt().coerceIn(0, native)
    }

    /** Ô ảnh phủ khung `view` ở mức `z`; quá `limit` ô thì không vẽ nền (trả rỗng) — thu nhỏ quá xa so với mức đã chọn. */
    fun tiles(view: MapBox, z: Int, limit: Int = 300): List<Tile> {
        val n = 1 shl z
        val size = 2 * HALF / n
        val x0 = floor((view.minY + HALF) / size).toInt().coerceIn(0, n - 1)
        val x1 = floor((view.maxY + HALF) / size).toInt().coerceIn(0, n - 1)
        val y0 = floor((HALF - view.maxX) / size).toInt().coerceIn(0, n - 1)
        val y1 = floor((HALF - view.minX) / size).toInt().coerceIn(0, n - 1)
        if ((x1 - x0 + 1).toLong() * (y1 - y0 + 1) > limit) return emptyList()
        return (y0..y1).flatMap { y -> (x0..x1).map { x -> Tile(z, x, y) } }
    }
}

/**
 * Mặt phẳng vẽ một tờ: tọa độ (bắc, đông). Mọi thửa có WGS84 → Web Mercator (thửa chồng khớp ảnh nền); thiếu → VN-2000 như trước (không
 * vẽ được ảnh nền). `ringOf(i)` cùng thứ tự với `sheet.parcels`.
 */
class MapPlane(val sheet: MapSheet) {
    val mercator = sheet.parcels.isNotEmpty() && sheet.parcels.all { (it.wgs?.size ?: 0) >= 6 }
    private val rings: List<DoubleArray> = if (mercator) sheet.parcels.map { WebMercator.ring(it.wgs!!) } else sheet.parcels.map { it.ring }
    private val boxes = rings.map { MapBox.of(it) }
    val box: MapBox? = boxes.filterNotNull().reduceOrNull(MapBox::union)

    /** Mét thật trên một đơn vị mặt phẳng (Mercator phóng 1/cos(vĩ độ); VN-2000 là mét). */
    val metersPerUnit = if (mercator && box != null) cos(WebMercator.lat((box.minX + box.maxX) / 2) * PI / 180) else 1.0

    fun ringOf(i: Int) = rings[i]
    fun boxOf(i: Int) = boxes[i]

    fun centerOf(i: Int): Pair<Double, Double> {
        val r = rings[i]; val n = (r.size / 2).coerceAtLeast(1)
        var sx = 0.0; var sy = 0.0
        for (k in 0 until r.size / 2) { sx += r[2 * k]; sy += r[2 * k + 1] }
        return sx / n to sy / n
    }

    /** Thửa nhỏ nhất chứa điểm (bắc, đông) — chạm thửa. */
    fun parcelAt(x: Double, y: Double): MapParcel? = sheet.parcels.indices
        .filter { boxes[it]?.contains(x, y) == true && inRing(rings[it], x, y) }
        .minByOrNull { sheet.parcels[it].computedArea }?.let { sheet.parcels[it] }

    companion object {
        fun inRing(ring: DoubleArray, x: Double, y: Double): Boolean {
            val n = ring.size / 2
            var inside = false
            var j = n - 1
            for (i in 0 until n) {
                val xi = ring[2 * i]; val yi = ring[2 * i + 1]; val xj = ring[2 * j]; val yj = ring[2 * j + 1]
                if ((yi > y) != (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside
                j = i
            }
            return inside
        }
    }
}
