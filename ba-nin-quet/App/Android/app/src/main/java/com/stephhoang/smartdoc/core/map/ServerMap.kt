package com.stephhoang.smartdoc.core.map

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import java.io.File

/**
 * Cách xem bản đồ trên máy chủ trung tâm (`trung_tam/`, tuyến `ban-do/dien-thoai`): [twoLevel] = **tờ 2 cấp** — mọi bộ thuộc xã cũ, số tờ
 * sau sáp nhập như trang Bản đồ trên máy tính; không thì một bộ [set] (kể cả bộ không thuộc xã cũ nào).
 */
data class ServerView(val twoLevel: Boolean, val set: String = "") {
    /** Tham số `cach` của tuyến. */
    val cach get() = if (twoLevel) "hai_cap" else ""

    /** Thư mục trên máy của cách xem này (trong thư mục địa bàn `tt_<id>`). */
    val dirName get() = if (twoLevel) "hai_cap" else "bo_" + MapSync.safeDirName(set)

    companion object { val TWO_LEVEL = ServerView(true) }
}

/** Gọi tuyến bản đồ của máy chủ trung tâm, trả JSON nguyên văn (TrungTamClient; test dùng bản giả). Gọi từ luồng nền. */
interface ServerMapApi {
    /** `GET …/ban-do/dien-thoai` — `view` null = cách xem mặc định của máy chủ (tờ 2 cấp nếu địa bàn có bảng xã cũ, không thì bộ chính). */
    fun mapList(view: ServerView?): String

    /** `GET …/ban-do/dien-thoai/to?so_to=…` — tối đa 40 tờ mỗi lần. */
    fun mapSheets(sheets: List<String>, view: ServerView): String
}

/** Danh sách của `ban-do/dien-thoai`: cách đang xem, các cách xem có, các tờ kèm nhãn + phiên bản. */
data class ServerMapList(
    val view: ServerView,
    val viewName: String,
    val hasTwoLevel: Boolean,
    val main: String?,
    val sets: List<SetInfo>,
    val sheets: List<SheetInfo>,
) {
    data class SetInfo(val code: String, val name: String, val sheets: Int, val oldCommune: String)
    data class SheetInfo(val sheet: String, val label: String, val version: String)

    companion object {
        private fun str(e: JsonElement?) = (e as? JsonPrimitive)?.takeIf { e !is JsonNull }?.content ?: ""

        fun read(text: String): ServerMapList {
            val o = Json.parseToJsonElement(text).jsonObject
            val xem = o["xem"] as? JsonObject
            val cach = str(xem?.get("cach"))
            return ServerMapList(
                ServerView(cach.isNotEmpty(), if (cach.isNotEmpty()) "" else str(xem?.get("bo"))), str(xem?.get("ten")),
                (o["hai_cap"] as? JsonPrimitive)?.booleanOrNull == true, str(o["chinh"]).ifEmpty { null },
                (o["bo"] as? JsonArray).orEmpty().mapNotNull { e ->
                    val b = e as? JsonObject ?: return@mapNotNull null
                    SetInfo(str(b["ma"]), str(b["ten"]), (b["so_to"] as? JsonPrimitive)?.intOrNull ?: 0, str(b["xa_cu"]))
                },
                (o["to"] as? JsonArray).orEmpty().mapNotNull { e ->
                    val t = e as? JsonObject ?: return@mapNotNull null
                    SheetInfo(str(t["to"]), str(t["nhan"]), str(t["phien_ban"]))
                },
            )
        }
    }
}

/**
 * Tải các tờ của một cách xem trên máy chủ trung tâm về `<thư mục>/<tờ>.json` (dạng tờ JSON Bá Nin mà [MapSheet.read] đọc, thêm `nhan` +
 * `chu_ban_do`): chỉ tờ có `phien_ban` khác lần trước, theo lô [BATCH] tờ; xóa tờ không còn; dựng lại chỉ mục tìm kiếm. Như [MapSync] của
 * Drive, nhưng tờ đã ghép chủ Bước 1 + quy chủ của máy chủ.
 */
class ServerMapSync(private val api: ServerMapApi) {
    companion object { const val BATCH = 20 }

    fun list(view: ServerView?): ServerMapList = ServerMapList.read(api.mapList(view))

    /** `progress(đã xong, tổng)`. Không tải được tờ nào mà có lỗi mạng / máy chủ → ném lỗi đó; tải được một phần → [MapSync.Result.failed]. */
    fun download(view: ServerView, dir: File, progress: (Int, Int) -> Unit = { _, _ -> }): MapSync.Result {
        dir.mkdirs()
        val list = list(view)
        val failed = ArrayList<String>()
        val want = list.sheets.filter { MapSync.safeSheetName("${it.sheet}.json").also { ok -> if (!ok) failed += it.sheet } }
        val known = readVersions(dir)
        val next = LinkedHashMap<String, String>()
        val todo = want.filter { s -> val f = "${s.sheet}.json"; (known[f] != s.version || !File(dir, f).exists()).also { if (!it) next[f] = s.version } }
        var done = want.size - todo.size
        var downloaded = 0
        var lastError: Exception? = null
        progress(done, want.size)
        for (chunk in todo.chunked(BATCH)) {
            val got = try {
                (Json.parseToJsonElement(api.mapSheets(chunk.map { it.sheet }, view)).jsonObject["to"] as? JsonArray).orEmpty()
                    .mapNotNull { it as? JsonObject }.associateBy { (it["to"] as? JsonPrimitive)?.content }
            } catch (e: Exception) { lastError = e; emptyMap() }
            for (s in chunk) {
                val f = "${s.sheet}.json"
                val o = got[s.sheet]
                if (o == null) { failed += s.sheet; known[f]?.let { next[f] = it }; continue }
                val tmp = File(dir, "$f.tai")
                tmp.writeText(o.toString())
                if (!tmp.renameTo(File(dir, f))) { File(dir, f).delete(); tmp.renameTo(File(dir, f)) }
                next[f] = (o["phien_ban"] as? JsonPrimitive)?.content ?: s.version
                downloaded++
            }
            done += chunk.size
            progress(done, want.size)
        }
        if (downloaded == 0 && lastError != null) throw lastError!!
        val names = want.map { "${it.sheet}.json" }.toSet()
        var removed = 0
        dir.listFiles { f -> f.isFile && f.name.endsWith(".json") && !f.name.startsWith("_") && f.name !in names }?.forEach { if (it.delete()) removed++ }
        writeVersions(dir, next)
        rebuildIndex(dir)
        return MapSync.Result(downloaded, removed, want.size, failed)
    }
}
