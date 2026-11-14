package com.stephhoang.smartdoc.core.map

import com.stephhoang.smartdoc.core.drive.DriveClient
import com.stephhoang.smartdoc.core.drive.DriveFile
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import java.io.File

/** Một địa bàn trên kho Drive có thư mục `ban_do/`. `path` là đường dẫn logic (`bac_ninh/cam_ly`) khi Drive cho đọc thuộc tính. */
data class MapArea(val folderId: String, val banDoId: String, val name: String, val path: String?)

/** Một bộ bản đồ trong `ban_do/` của địa bàn. */
data class MapSet(val code: String, val name: String, val folderId: String)

/**
 * Tờ bản đồ JSON trên kho Drive của Bá Nin (`<tỉnh>/<xã>/ban_do/<bộ>/<tờ>.json`, `ban_do/bo_ban_do.json`) → máy:
 * tìm địa bàn, liệt kê bộ, tải các tờ của một bộ về `<thư mục>/` (chỉ tờ đổi theo md5 của Drive, xóa tờ không còn trên kho),
 * ghi chỉ mục tìm kiếm `_chi_muc.json`.
 *
 * Người trong nhóm chỉ được chia thư mục địa bàn (không thấy gốc `GTDD` hay thư mục tỉnh), nên tìm theo thư mục tên `ban_do`
 * rồi lấy thư mục cha. Bỏ `dau_vao/ban_do/` (file .dgn nguồn).
 */
class MapSync(private val drive: DriveClient) {
    companion object {
        const val VERSIONS = "_tai.json"
        const val INDEX = "_chi_muc.json"
        private val SKIP_PARENTS = setOf("dau_vao", "raw", "sao_luu")
        private val SHEET_NAME = Regex("""^[\p{L}\p{N}][\p{L}\p{N} ._()-]*\.json$""")

        /** Tên tờ trên Drive dùng được làm tên file trên máy: không `/`, `\`, `..`, không bắt đầu bằng `.` / `_`. */
        fun safeSheetName(name: String) = SHEET_NAME.matches(name) && ".." !in name

        /** Tên thư mục trên máy cho ID thư mục / mã bộ đến từ Drive: chỉ chữ số Latin, `-`, `_`. */
        fun safeDirName(s: String) = s.replace(Regex("[^A-Za-z0-9_-]"), "_").take(80).ifEmpty { "_" }
    }

    fun areas(): List<MapArea> {
        val banDo = drive.list("name = 'ban_do' and mimeType = '${DriveClient.FOLDER}' and trashed = false")
        val parents = HashMap<String, DriveFile?>()
        return banDo.mapNotNull { f ->
            val pid = f.parents.firstOrNull() ?: return@mapNotNull null
            val p = parents.getOrPut(pid) { runCatching { drive.get(pid) }.getOrNull() } ?: return@mapNotNull null
            if (p.name in SKIP_PARENTS) return@mapNotNull null
            MapArea(p.id, f.id, p.name, p.appProperties["gv"])
        }.distinctBy { it.folderId }.sortedBy { MapSearch.fold(it.path ?: it.name) }
    }

    fun sets(area: MapArea): Pair<MapSets, List<MapSet>> {
        val kids = drive.children(area.banDoId)
        val folders = kids.filter { it.isFolder }
        val cfg = kids.firstOrNull { it.name == "bo_ban_do.json" }?.let { runCatching { drive.downloadText(it.id) }.getOrNull() }
        val sets = MapSets.read(cfg, folders.map { it.name })
        return sets to sets.names.mapNotNull { (code, name) -> folders.firstOrNull { it.name == code }?.let { MapSet(code, name, it.id) } }
    }

    data class Result(val downloaded: Int, val removed: Int, val total: Int, val failed: List<String>)

    /** Tải bộ `set` về `dir`. `progress(đã xong, tổng)`. */
    fun download(set: MapSet, dir: File, progress: (Int, Int) -> Unit = { _, _ -> }): Result {
        dir.mkdirs()
        // tên file do người khác đặt trên Drive: bỏ tên có thể trỏ ra ngoài thư mục bộ
        val remote = drive.children(set.folderId).filter { !it.isFolder && safeSheetName(it.name) }
        val known = readVersions(dir)
        val next = LinkedHashMap<String, String>()
        val failed = ArrayList<String>()
        var downloaded = 0
        remote.forEachIndexed { i, f ->
            val version = f.md5 ?: f.modifiedTime ?: f.id
            val local = File(dir, f.name)
            if (local.canonicalFile.parentFile != dir.canonicalFile) { failed += f.name; return@forEachIndexed }
            if (known[f.name] != version || !local.exists()) {
                try { drive.download(f.id, local); downloaded++; next[f.name] = version }
                catch (e: Exception) { failed += f.name; known[f.name]?.let { next[f.name] = it } }
            } else next[f.name] = version
            progress(i + 1, remote.size)
        }
        val names = remote.map { it.name }.toSet()
        var removed = 0
        dir.listFiles { f -> f.isFile && f.name.endsWith(".json") && !f.name.startsWith("_") && f.name !in names }?.forEach { if (it.delete()) removed++ }
        writeVersions(dir, next)
        rebuildIndex(dir)
        return Result(downloaded, removed, remote.size, failed)
    }

    private fun readVersions(dir: File): Map<String, String> = runCatching {
        Json.parseToJsonElement(File(dir, VERSIONS).readText()).jsonObject.mapValues { (it.value as JsonPrimitive).content }
    }.getOrDefault(emptyMap())

    private fun writeVersions(dir: File, v: Map<String, String>) =
        File(dir, VERSIONS).writeText(JsonObject(v.mapValues { JsonPrimitive(it.value) }).toString())
}

/** Dựng lại `_chi_muc.json` từ các tờ trong `dir`; tờ đọc không được thì bỏ qua. */
fun rebuildIndex(dir: File): List<SheetSummary> {
    val list = dir.listFiles { f -> f.isFile && f.name.endsWith(".json") && !f.name.startsWith("_") }.orEmpty().mapNotNull { f ->
        runCatching { SheetSummary.of(MapSheet.read(f.readText(), f.nameWithoutExtension), f.name) }.getOrNull()
    }.sortedWith(compareBy(MapSearch.sheetOrder) { it.sheet })
    File(dir, MapSync.INDEX).writeText(SheetSummary.write(list))
    return list
}

fun readIndex(dir: File): List<SheetSummary> =
    runCatching { SheetSummary.read(File(dir, MapSync.INDEX).readText()) }.getOrNull() ?: if (dir.exists()) rebuildIndex(dir) else emptyList()
