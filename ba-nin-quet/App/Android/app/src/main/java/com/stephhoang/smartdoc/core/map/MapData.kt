package com.stephhoang.smartdoc.core.map

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.doubleOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import java.text.Normalizer
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min

/** Khung chữ nhật theo toạ độ VN-2000 (x Bắc, y Đông, mét). */
data class MapBox(val minX: Double, val minY: Double, val maxX: Double, val maxY: Double) {
    val width get() = maxY - minY
    val height get() = maxX - minX
    fun union(o: MapBox) = MapBox(min(minX, o.minX), min(minY, o.minY), max(maxX, o.maxX), max(maxY, o.maxY))
    fun contains(x: Double, y: Double) = x in minX..maxX && y in minY..maxY

    companion object {
        fun of(ring: DoubleArray): MapBox? {
            if (ring.size < 2) return null
            var a = Double.MAX_VALUE; var b = Double.MAX_VALUE; var c = -Double.MAX_VALUE; var d = -Double.MAX_VALUE
            var i = 0
            while (i + 1 < ring.size) { a = min(a, ring[i]); c = max(c, ring[i]); b = min(b, ring[i + 1]); d = max(d, ring[i + 1]); i += 2 }
            return MapBox(a, b, c, d)
        }
    }
}

/**
 * Một thửa của tờ bản đồ JSON Bá Nin (`xuat_ban_do.py` → `ban_do/<bộ>/<tờ>.json`, mục `thua`). `ring` là ranh VN-2000 xếp
 * phẳng `x0, y0, x1, y1, …` (x Bắc, y Đông như `vn2000` của Bá Nin). Số thửa có thể trống (đa giác không nhãn).
 * Tờ tải từ máy chủ trung tâm (`dien-thoai/to`): `owner` là chủ đã ghép (xác minh → Bước 1 + quy chủ → bản vẽ), `mapOwner` là chủ ghi
 * trên bản vẽ; tờ tải từ Drive: `mapOwner` null, `owner` là chủ trên bản vẽ. `wgs`: ranh WGS84 xếp phẳng `lon0, lat0, …` (vẽ chồng lên ảnh
 * nền), null khi tờ không có. `color` (`#rrggbb`) + `status`: màu / trạng thái Bước 1 của máy chủ (tô thửa như trang trên máy tính), ''
 * khi tờ của Drive.
 */
data class MapParcel(
    val number: Int?,
    val otherNumber: String,
    val landCode: String,
    val area: Double?,
    val computedArea: Double,
    val owner: String,
    val address: String,
    val note: String,
    val warning: String,
    val ring: DoubleArray,
    val mapOwner: String? = null,
    val wgs: DoubleArray? = null,
    val color: String = "",
    val status: String = "",
) {
    val box: MapBox? by lazy { MapBox.of(ring) }
    val vertexCount get() = ring.size / 2

    /** Tâm hình (trung bình đỉnh) — chỗ đặt nhãn số thửa. */
    val center: Pair<Double, Double> by lazy {
        var sx = 0.0; var sy = 0.0; val n = vertexCount.coerceAtLeast(1)
        for (i in 0 until vertexCount) { sx += ring[2 * i]; sy += ring[2 * i + 1] }
        sx / n to sy / n
    }

    /** Diện tích theo ranh lệch nhãn quá 5 % (như iPhone / Mac hiện cả hai số). */
    val areaDiffers get() = area != null && area > 0 && abs(computedArea - area) > max(1.0, 0.05 * area)

    fun contains(x: Double, y: Double): Boolean {
        if (box?.contains(x, y) != true) return false
        var inside = false
        var j = vertexCount - 1
        for (i in 0 until vertexCount) {
            val xi = ring[2 * i]; val yi = ring[2 * i + 1]; val xj = ring[2 * j]; val yj = ring[2 * j + 1]
            if ((yi > y) != (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside
            j = i
        }
        return inside
    }

    /** Đỉnh theo chiều kim đồng hồ bắt đầu từ đỉnh Tây Bắc, kèm độ dài cạnh tới đỉnh kế (như bảng toạ độ của Mac). */
    fun vertices(): List<Triple<Double, Double, Double>> {
        val n = vertexCount
        if (n < 3) return emptyList()
        val pts = (0 until n).map { ring[2 * it] to ring[2 * it + 1] }.let { if (it.first() == it.last()) it.dropLast(1) else it }
        // diện tích có dấu trong hệ (Đông, Bắc): > 0 là ngược chiều kim đồng hồ
        var s = 0.0
        for (i in pts.indices) { val (x1, y1) = pts[i]; val (x2, y2) = pts[(i + 1) % pts.size]; s += y1 * x2 - y2 * x1 }
        val cw = if (s > 0) pts.reversed() else pts
        val start = cw.indices.maxByOrNull { cw[it].first - cw[it].second } ?: 0
        val ordered = cw.drop(start) + cw.take(start)
        return ordered.mapIndexed { i, (x, y) ->
            val (nx, ny) = ordered[(i + 1) % ordered.size]
            Triple(x, y, kotlin.math.hypot(nx - x, ny - y))
        }
    }
}

/** Một tờ bản đồ đã đọc. `label`: nhãn tờ của máy chủ trung tâm (tờ 2 cấp: `25 · Nam Giả 5` — tờ cũ của xã cũ), '' khi không có. */
data class MapSheet(val sheet: String, val parcels: List<MapParcel>, val error: String, val label: String = "") {
    val box: MapBox? by lazy { parcels.mapNotNull { it.box }.reduceOrNull(MapBox::union) }

    fun parcelAt(x: Double, y: Double): MapParcel? = parcels.filter { it.contains(x, y) }.minByOrNull { it.computedArea }

    companion object {
        private fun str(e: JsonElement?) = (e as? JsonPrimitive)?.takeIf { e !is JsonNull }?.content?.trim() ?: ""

        /** Đọc tờ JSON Bá Nin. `name` (tên file không đuôi) là số tờ khi file không ghi `to`. */
        fun read(text: String, name: String): MapSheet {
            val o = Json.parseToJsonElement(text).jsonObject
            val parcels = (o["thua"] as? JsonArray).orEmpty().mapNotNull { e ->
                val t = e as? JsonObject ?: return@mapNotNull null
                val pts = (t["vn2000"] as? JsonArray).orEmpty()
                val ring = DoubleArray(pts.size * 2)
                pts.forEachIndexed { i, p ->
                    val a = p.jsonArray
                    ring[2 * i] = (a[0] as JsonPrimitive).doubleOrNull ?: 0.0
                    ring[2 * i + 1] = (a[1] as JsonPrimitive).doubleOrNull ?: 0.0
                }
                if (pts.size < 3) return@mapNotNull null
                val w = (t["wgs84"] as? JsonArray).orEmpty()
                val wgs = if (w.size < 3) null else DoubleArray(w.size * 2).also { out ->
                    w.forEachIndexed { i, p -> val a = p.jsonArray
                        out[2 * i] = (a[0] as JsonPrimitive).doubleOrNull ?: 0.0; out[2 * i + 1] = (a[1] as JsonPrimitive).doubleOrNull ?: 0.0 }
                }
                MapParcel(
                    number = (t["so_thua"] as? JsonPrimitive)?.let { it.intOrNull ?: it.doubleOrNull?.toInt() },
                    otherNumber = str(t["so_khac"]), landCode = str(t["ma_loai_dat"]),
                    area = (t["dien_tich"] as? JsonPrimitive)?.doubleOrNull,
                    computedArea = (t["dien_tich_tinh"] as? JsonPrimitive)?.doubleOrNull ?: 0.0,
                    owner = str(t["chu"]), address = str(t["dia_chi"]), note = str(t["ghi_chu"]), warning = str(t["canh_bao"]),
                    ring = ring, mapOwner = if (t.containsKey("chu_ban_do")) str(t["chu_ban_do"]) else null,
                    wgs = wgs, color = str(t["mau"]), status = str(t["trang_thai"]),
                )
            }
            val sheet = str(o["to"]).ifEmpty { name }
            return MapSheet(sheet, parcels, str(o["loi"]), str(o["nhan"]))
        }
    }
}

/** `ban_do/bo_ban_do.json`: `{"chinh": mã, "bo": {mã: {"ten", "mau"}}}` (như `config.bo_ban_do_tu` của Bá Nin). */
data class MapSets(val main: String?, val names: Map<String, String>) {
    fun name(code: String) = names[code] ?: code

    companion object {
        fun read(text: String?, folders: List<String>): MapSets {
            val o = text?.let { runCatching { Json.parseToJsonElement(it).jsonObject }.getOrNull() }
            val names = LinkedHashMap<String, String>()
            (o?.get("bo") as? JsonObject)?.forEach { (k, v) -> names[k] = ((v as? JsonObject)?.get("ten") as? JsonPrimitive)?.content ?: k }
            for (f in folders) if (f != "raw" && f != "sao_luu" && !f.startsWith("_")) names.putIfAbsent(f, f)
            val main = (o?.get("chinh") as? JsonPrimitive)?.content?.takeIf { it in names } ?: names.keys.firstOrNull()
            return MapSets(main, names)
        }
    }
}

/**
 * Tên chủ ghi ngay trên thửa (công tắc Tên chủ của màn xem tờ): vừa `maxWidth` thì cả tên, chật thì viết tắt họ + đệm (`N. V. An`), chật nữa
 * thì chỉ tên gọi, vẫn không vừa thì không ghi (null) — khỏi chồng chữ lên thửa bên cạnh. `measure`: bề rộng chữ (Paint.measureText).
 */
object OwnerLabel {
    fun fit(name: String, maxWidth: Float, measure: (String) -> Float): String? {
        val n = name.trim().replace(Regex("\\s+"), " ")
        if (n.isEmpty() || maxWidth <= 0f) return null
        val w = n.split(' ')
        val short = if (w.size > 1) w.dropLast(1).joinToString(" ") { it.take(1) + "." } + " " + w.last() else null
        return listOfNotNull(n, short, w.last()).firstOrNull { measure(it) <= maxWidth }
    }
}

/** Tóm tắt một tờ để tìm trên mọi tờ mà không đọc lại cả file: số tờ, khung, mỗi thửa số + chủ, nhãn tờ (máy chủ trung tâm). */
data class SheetSummary(val sheet: String, val file: String, val box: MapBox?, val parcels: List<Pair<Int?, String>>, val label: String = "") {
    /** Phần nhãn sau số tờ (`Nam Giả 5` của `25 · Nam Giả 5`) để hiện dưới "Tờ 25"; '' khi nhãn chỉ là số tờ. */
    val source get() = label.removePrefix(sheet).removePrefix(" · ").trim()

    companion object {
        fun of(s: MapSheet, file: String) = SheetSummary(s.sheet, file, s.box, s.parcels.map { it.number to it.owner }, s.label)

        fun write(list: List<SheetSummary>): String = buildJsonArray {
            for (s in list) add(buildJsonObject {
                put("to", s.sheet); put("file", s.file)
                if (s.label.isNotEmpty()) put("nhan", s.label)
                s.box?.let { b -> put("khung", buildJsonArray { add(JsonPrimitive(b.minX)); add(JsonPrimitive(b.minY)); add(JsonPrimitive(b.maxX)); add(JsonPrimitive(b.maxY)) }) }
                put("thua", buildJsonArray { for ((n, c) in s.parcels) add(buildJsonArray { add(n?.let(::JsonPrimitive) ?: JsonNull); add(JsonPrimitive(c)) }) })
            })
        }.toString()

        fun read(text: String): List<SheetSummary> = Json.parseToJsonElement(text).jsonArray.map { e ->
            val o = e.jsonObject
            val k = (o["khung"] as? JsonArray)?.map { (it as JsonPrimitive).doubleOrNull ?: 0.0 }
            SheetSummary(str(o["to"]), str(o["file"]), k?.takeIf { it.size == 4 }?.let { MapBox(it[0], it[1], it[2], it[3]) },
                (o["thua"] as? JsonArray).orEmpty().map { p -> val a = p.jsonArray; (a[0] as? JsonPrimitive)?.intOrNull to str(a[1]) }, str(o["nhan"]))
        }

        private fun str(e: JsonElement?) = (e as? JsonPrimitive)?.takeIf { e !is JsonNull }?.content ?: ""
    }
}

/** Tìm trên bản đồ: `100/25`, `100_25` (mã tờ_thửa như web), `tờ 100 thửa 25`, `100 25`, số thửa trần (trong tờ đang xem), tên chủ có dấu hay không dấu (mỗi chữ là đầu một chữ của tên). */
object MapSearch {
    data class Hit(val sheet: String, val number: Int?, val owner: String)

    sealed interface Query {
        data class Parcel(val sheet: String?, val number: Int) : Query
        data class Name(val folded: String) : Query
    }

    /** Bỏ dấu, chữ thường, gọn khoảng trắng; `đ` → `d`. */
    fun fold(s: String): String = Normalizer.normalize(s, Normalizer.Form.NFD).replace(Regex("\\p{M}+"), "")
        .replace('đ', 'd').replace('Đ', 'D').lowercase().replace(Regex("\\s+"), " ").trim()

    private val sheetParcel = Regex("""^(?:t[oờ]?\s*)?(\d+[a-z]?)\s*(?:[/_,-]\s*(?:th[uử]a\s*)?|\s+(?:th[uử]a\s*)?)\s*(\d+)$""")
    private val bare = Regex("""^(?:th[uử]a\s*)?(\d+)$""")

    fun parse(text: String): Query? {
        val t = fold(text)
        if (t.isEmpty()) return null
        sheetParcel.find(t)?.let { return Query.Parcel(it.groupValues[1].trimStart('0').ifEmpty { "0" }, it.groupValues[2].toInt()) }
        bare.find(t)?.let { return Query.Parcel(null, it.groupValues[1].toInt()) }
        return if (t.any { it.isLetter() }) Query.Name(t) else null
    }

    /** Số tờ so sánh không kể số 0 đầu (`007` = `7`). */
    fun sameSheet(a: String, b: String) = a.trimStart('0').ifEmpty { "0" }.equals(b.trimStart('0').ifEmpty { "0" }, ignoreCase = true)

    fun search(index: List<SheetSummary>, text: String, currentSheet: String?, limit: Int = 200): List<Hit> {
        val q = parse(text) ?: return emptyList()
        val out = ArrayList<Hit>()
        when (q) {
            is Query.Parcel -> {
                val sheet = q.sheet ?: currentSheet
                for (s in index) if (sheet == null || sameSheet(s.sheet, sheet))
                    for ((n, c) in s.parcels) if (n == q.number) out += Hit(s.sheet, n, c)
            }
            // mọi chữ gõ đều có trong tên (bất kể thứ tự, bỏ chữ lót): "hoang gia" thấy "Hoàng Văn Giả"
            is Query.Name -> { val words = q.folded.split(' ')
                for (s in index) for ((n, c) in s.parcels) if (c.isNotEmpty() && fold(c).split(' ').let { w -> words.all { q1 -> w.any { it.startsWith(q1) } } }) {
                out += Hit(s.sheet, n, c); if (out.size >= limit) return out
            } }
        }
        return out.take(limit)
    }

    /** Thứ tự tờ tự nhiên: 2 trước 10, `12a` sau `12`. */
    val sheetOrder: Comparator<String> = Comparator { a, b ->
        val na = a.takeWhile(Char::isDigit).toIntOrNull(); val nb = b.takeWhile(Char::isDigit).toIntOrNull()
        if (na != null && nb != null && na != nb) na.compareTo(nb) else a.compareTo(b)
    }
}
