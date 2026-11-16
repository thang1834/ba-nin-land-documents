package com.stephhoang.smartdoc.core.map

import com.stephhoang.smartdoc.core.drive.DriveClient
import com.stephhoang.smartdoc.core.drive.DriveFile
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import java.io.File

/**
 * Một địa bàn trên kho Drive có thư mục `ban_do/`. `path` là đường dẫn logic (`bac_ninh/cam_ly`) khi Drive cho đọc thuộc tính.
 * Địa bàn của máy chủ trung tâm: `serverId` = id địa bàn, `folderId` = `tt_<id>` (tên thư mục trên máy), `banDoId` rỗng.
 */
data class MapArea(val folderId: String, val banDoId: String, val name: String, val path: String?, val serverId: Long? = null)

/** Một bộ bản đồ trong `ban_do/` của địa bàn; hay một cách xem của máy chủ trung tâm (`server`, `code` = [ServerView.dirName]). */
data class MapSet(val code: String, val name: String, val folderId: String, val server: ServerView? = null)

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
        /** Thư mục con tối đa xem thêm trong một thư mục được chia sẻ (chia sẻ cả tỉnh) — đỡ gọi Drive quá nhiều. */
        private const val MAX_SHARED_CHILDREN = 200
        private const val PARENTS_PER_QUERY = 30
        private val SHEET_NAME = Regex("""^[\p{L}\p{N}][\p{L}\p{N} ._()-]*\.json$""")

        /** Tên tờ trên Drive dùng được làm tên file trên máy: không `/`, `\`, `..`, không bắt đầu bằng `.` / `_`. */
        fun safeSheetName(name: String) = SHEET_NAME.matches(name) && ".." !in name

        /** Tên thư mục trên máy cho ID thư mục / mã bộ đến từ Drive: chỉ chữ số Latin, `-`, `_`. */
        fun safeDirName(s: String) = s.replace(Regex("[^A-Za-z0-9_-]"), "_").take(80).ifEmpty { "_" }
    }

    /**
     * Địa bàn có `ban_do/` mà Gmail này thấy được. Tìm theo tên trên cả Drive chỉ ra thư mục của mình hay được chia sẻ **thẳng**
     * cho mình — `ban_do` nằm trong thư mục địa bàn được chia sẻ thì không có trong kết quả (Drive: corpus "user"). Nên còn đi
     * từ các thư mục "Được chia sẻ với tôi": `ban_do` ngay trong đó, hay sâu thêm một cấp (chia sẻ cả thư mục tỉnh).
     */
    fun areas(): List<MapArea> {
        val folder = "mimeType = '${DriveClient.FOLDER}' and trashed = false"
        val found = LinkedHashMap<String, MapArea>()
        fun add(parent: DriveFile, banDo: DriveFile) {
            if (parent.name !in SKIP_PARENTS) found.putIfAbsent(parent.id, MapArea(parent.id, banDo.id, parent.name, parent.appProperties["gv"]))
        }
        val parents = HashMap<String, DriveFile?>()
        for (f in drive.list("name = 'ban_do' and $folder")) {
            val pid = f.parents.firstOrNull() ?: continue
            parents.getOrPut(pid) { runCatching { drive.get(pid) }.getOrNull() }?.let { add(it, f) }
        }
        val shared = drive.list("sharedWithMe = true and $folder").filter { it.name != "ban_do" }.associateBy { it.id }
        // một câu hỏi cho nhiều thư mục cha: thư mục con của các thư mục được chia sẻ, rồi ban_do trong chúng
        val level1 = childFolders(shared.keys)
        for (k in level1) if (k.name == "ban_do") k.parents.firstNotNullOfOrNull { shared[it] }?.let { add(it, k) }
        val withBanDo = found.keys
        val deeper = level1.filter { it.name != "ban_do" && it.name !in SKIP_PARENTS && !it.name.startsWith("_") && it.parents.none { p -> p in withBanDo } }
            .take(MAX_SHARED_CHILDREN).associateBy { it.id }
        for (b in childFolders(deeper.keys, "name = 'ban_do'")) b.parents.firstNotNullOfOrNull { deeper[it] }?.let { add(it, b) }
        return found.values.sortedBy { MapSearch.fold(it.path ?: it.name) }
    }

    /** Thư mục con của nhiều thư mục cha, gộp `'a' in parents or 'b' in parents …` mỗi lượt [PARENTS_PER_QUERY] cha. */
    private fun childFolders(parentIds: Collection<String>, extra: String = ""): List<DriveFile> =
        parentIds.chunked(PARENTS_PER_QUERY).flatMap { ids ->
            drive.list("(" + ids.joinToString(" or ") { "${DriveClient.quote(it)} in parents" } + ") and mimeType = '${DriveClient.FOLDER}' and trashed = false" +
                (if (extra.isNotEmpty()) " and $extra" else ""))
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

}

/** `_tai.json`: tên file tờ → phiên bản đã tải (md5 của Drive / `phien_ban` của máy chủ trung tâm). */
internal fun readVersions(dir: File): Map<String, String> = runCatching {
    Json.parseToJsonElement(File(dir, MapSync.VERSIONS).readText()).jsonObject.mapValues { (it.value as JsonPrimitive).content }
}.getOrDefault(emptyMap())

internal fun writeVersions(dir: File, v: Map<String, String>) =
    File(dir, MapSync.VERSIONS).writeText(JsonObject(v.mapValues { JsonPrimitive(it.value) }).toString())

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
