package com.stephhoang.smartdoc.map

import android.content.Context
import com.stephhoang.smartdoc.core.map.MapArea
import com.stephhoang.smartdoc.drive.GoogleAccount
import com.stephhoang.smartdoc.core.map.MapSet
import com.stephhoang.smartdoc.core.map.MapSheet
import com.stephhoang.smartdoc.core.map.MapSync
import com.stephhoang.smartdoc.core.map.SheetSummary
import com.stephhoang.smartdoc.core.map.readIndex
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import java.io.File

/**
 * Bộ bản đồ trên kho Drive (đọc bằng [GoogleAccount], quyền chỉ đọc) và bản đã tải về máy `<gốc>/<ID thư mục địa bàn>/<mã bộ>/`.
 */
class MapService(context: Context, private val google: GoogleAccount, private val root: File, private val scope: CoroutineScope) {

    data class Chosen(val area: MapArea, val set: MapSet)

    data class Ui(
        val chosen: Chosen? = null,
        val index: List<SheetSummary> = emptyList(),
        val busy: String? = null,
        val progress: Pair<Int, Int>? = null,
        val error: String? = null,
        val lastSync: String? = null,
    )

    private val prefs = context.getSharedPreferences("maps", Context.MODE_PRIVATE)
    private val _ui = MutableStateFlow(Ui())
    val ui: StateFlow<Ui> = _ui.asStateFlow()

    init {
        val chosen = readChosen()
        _ui.value = Ui(chosen = chosen, lastSync = prefs.getString("lastSync", null))
        if (chosen != null) scope.launch(Dispatchers.IO) { _ui.update { it.copy(index = readIndex(dir(chosen))) } }
    }

    fun dir(c: Chosen) = File(File(root, MapSync.safeDirName(c.area.folderId)), MapSync.safeDirName(c.set.code))

    private fun drive() = google.client(GoogleAccount.READ)

    // ---- chọn địa bàn / bộ, tải

    suspend fun areas(): List<MapArea> = withContext(Dispatchers.IO) { MapSync(drive()).areas() }

    suspend fun sets(area: MapArea): Pair<String?, List<MapSet>> = withContext(Dispatchers.IO) {
        MapSync(drive()).sets(area).let { (cfg, list) -> cfg.main to list }
    }

    /** Chọn bộ rồi tải về (tờ đã có và không đổi thì không tải lại). */
    fun choose(area: MapArea, set: MapSet) {
        val c = Chosen(area, set)
        saveChosen(c)
        _ui.update { it.copy(chosen = c, index = readIndex(dir(c))) }
        sync()
    }

    fun sync() {
        val c = _ui.value.chosen ?: return
        if (_ui.value.busy != null) return
        _ui.update { it.copy(busy = "Đang tải tờ bản đồ…", progress = null, error = null) }
        scope.launch(Dispatchers.IO) {
            runCatching { MapSync(drive()).download(c.set, dir(c)) { done, total -> _ui.update { it.copy(progress = done to total) } } }
                .onSuccess { r ->
                    val stamp = java.time.LocalDateTime.now().withNano(0).toString().replace('T', ' ')
                    prefs.edit().putString("lastSync", stamp).apply()
                    _ui.update { it.copy(busy = null, progress = null, index = readIndex(dir(c)), lastSync = stamp,
                        error = if (r.failed.isEmpty()) null else "Chưa tải được ${r.failed.size} tờ: ${r.failed.take(5).joinToString(", ")} — bấm Tải lại") }
                }
                .onFailure { e -> _ui.update { it.copy(busy = null, progress = null, error = e.message ?: "Không tải được bản đồ") } }
        }
    }

    fun forget() {
        _ui.value.chosen?.let { dir(it).parentFile?.deleteRecursively() }
        prefs.edit().remove("chosen").remove("lastSync").apply()
        _ui.update { it.copy(chosen = null, index = emptyList(), lastSync = null) }
    }

    fun dismissError() = _ui.update { it.copy(error = null) }

    suspend fun sheet(file: String): MapSheet? = withContext(Dispatchers.IO) {
        val c = _ui.value.chosen ?: return@withContext null
        val f = File(dir(c), file)
        runCatching { MapSheet.read(f.readText(), f.nameWithoutExtension) }.getOrNull()
    }

    private fun saveChosen(c: Chosen) = prefs.edit().putString("chosen", JsonObject(mapOf(
        "areaId" to JsonPrimitive(c.area.folderId), "banDoId" to JsonPrimitive(c.area.banDoId), "areaName" to JsonPrimitive(c.area.name),
        "path" to JsonPrimitive(c.area.path ?: ""), "setCode" to JsonPrimitive(c.set.code), "setName" to JsonPrimitive(c.set.name),
        "setId" to JsonPrimitive(c.set.folderId))).toString()).apply()

    private fun readChosen(): Chosen? = runCatching {
        val o = Json.parseToJsonElement(prefs.getString("chosen", null)!!).jsonObject
        fun s(k: String) = (o[k] as JsonPrimitive).content
        Chosen(MapArea(s("areaId"), s("banDoId"), s("areaName"), s("path").ifEmpty { null }), MapSet(s("setCode"), s("setName"), s("setId")))
    }.getOrNull()
}
