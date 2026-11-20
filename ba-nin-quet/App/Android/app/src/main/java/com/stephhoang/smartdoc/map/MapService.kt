package com.stephhoang.smartdoc.map

import android.content.Context
import com.stephhoang.smartdoc.banin.BaNinError
import com.stephhoang.smartdoc.banin.BaNinService
import com.stephhoang.smartdoc.banin.TrungTamClient
import com.stephhoang.smartdoc.core.map.Basemap
import com.stephhoang.smartdoc.core.map.MapArea
import com.stephhoang.smartdoc.core.map.ServerMapList
import com.stephhoang.smartdoc.core.map.ServerMapSync
import com.stephhoang.smartdoc.core.map.ServerView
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
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonObject
import java.io.File

/**
 * Tờ bản đồ tải về máy để xem không cần mạng, từ một trong hai nguồn:
 * - **máy chủ trung tâm** (đã đăng nhập máy chủ Bá Nin — [BaNinService]): cách xem **tờ 2 cấp** (mọi bộ thuộc xã cũ, mặc định) hay một bộ,
 *   chủ đã ghép Bước 1 + quy chủ; `<gốc>/tt_<id địa bàn>/<cách xem>/`;
 * - kho Drive (đọc bằng [GoogleAccount], quyền chỉ đọc), theo bộ: `<gốc>/<ID thư mục địa bàn>/<mã bộ>/`.
 */
class MapService(context: Context, private val google: GoogleAccount, private val banin: BaNinService, private val root: File,
                 private val scope: CoroutineScope) {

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

    /** Ô ảnh nền của màn xem tờ. */
    val tiles = TileLoader(context, scope)
    private val _basemap = MutableStateFlow(Basemap.named(prefs.getString("basemap", null)))
    /** Lớp nền đang chọn (nhớ trên máy; mặc định Vệ tinh (Google) như app máy tính). */
    val basemap: StateFlow<Basemap> = _basemap.asStateFlow()

    fun setBasemap(b: Basemap) { prefs.edit().putString("basemap", b.name).apply(); _basemap.value = b }

    private val _showOwner = MutableStateFlow(prefs.getBoolean("showOwner", false))
    /** Ghi tên chủ ngay trên thửa ở màn xem tờ (nhớ trên máy; mặc định tắt như web). */
    val showOwner: StateFlow<Boolean> = _showOwner.asStateFlow()

    fun setShowOwner(on: Boolean) { prefs.edit().putBoolean("showOwner", on).apply(); _showOwner.value = on }

    init {
        val chosen = readChosen()
        _ui.value = Ui(chosen = chosen, lastSync = prefs.getString("lastSync", null))
        if (chosen != null) scope.launch(Dispatchers.IO) { _ui.update { it.copy(index = readIndex(dir(chosen))) } }
        // mở app khi đã đăng nhập, vừa đăng nhập hay đổi địa bàn: tự tải bản đồ của địa bàn (autoSync)
        scope.launch { banin.ui.map { it.settings.run { if (paired) areaId else null } }.distinctUntilChanged().collect { if (it != null) autoSync() } }
    }

    fun dir(c: Chosen) = File(File(root, MapSync.safeDirName(c.area.folderId)), MapSync.safeDirName(c.set.code))

    private fun drive() = google.client(GoogleAccount.READ)

    // ---- máy chủ trung tâm

    /** Phiên máy chủ Bá Nin cho địa bàn `areaId` (mặc định: địa bàn đang đăng nhập). Tờ vài MB một lô: chờ lâu hơn lệnh thường. */
    private fun central(areaId: Long? = null): TrungTamClient {
        val s = banin.store.settings()
        val id = areaId ?: s.areaId
        if (s.baseUrl == null || s.token == null || id == null)
            throw BaNinError(401, "Chưa đăng nhập máy chủ Bá Nin — Cài đặt → Tài khoản → Đăng nhập")
        return TrungTamClient(s.baseUrl, s.token, id, timeoutSec = 180)
    }

    /** Các cách xem + tờ của địa bàn đang đăng nhập trên máy chủ (`view` null = mặc định: tờ 2 cấp nếu có). */
    suspend fun serverList(view: ServerView? = null): ServerMapList = withContext(Dispatchers.IO) { ServerMapSync(central()).list(view) }

    /** Chọn một cách xem trên máy chủ (địa bàn đang đăng nhập) rồi tải về. */
    fun chooseServer(list: ServerMapList, quiet: Boolean = false) {
        val s = banin.store.settings()
        val id = s.areaId ?: return
        choose(MapArea("tt_$id", "", s.area.ifBlank { "Địa bàn #$id" }, null, id), MapSet(list.view.dirName, list.viewName, "", list.view), quiet)
    }

    @Volatile private var autoListing = false

    /**
     * Tự tải bản đồ của máy chủ trung tâm về máy để tra không cần mạng (19/11/2026, người dùng: "các tờ bản đồ được tải sẵn về … Mặc
     * định luôn nhé để có thể tra offline"). Gọi lúc mở app khi đã đăng nhập, lúc vừa đăng nhập và lúc đổi địa bàn:
     * - chưa chọn bản đồ, hay đang xem bản đồ máy chủ của địa bàn khác → chọn cách xem mặc định của máy chủ (tờ 2 cấp) rồi tải;
     * - đang xem bản đồ máy chủ của địa bàn này → tải tờ đã đổi (theo phien_ban, tờ không đổi không tải lại);
     * - đang xem một bộ của kho Drive (người dùng tự chọn) → để yên.
     * Mất mạng thì im lặng: tờ đã tải vẫn xem được, lần mở app sau tải tiếp.
     */
    fun autoSync() {
        val s = banin.store.settings()
        val id = s.areaId ?: return
        if (!s.paired) return
        val c = _ui.value.chosen
        when {
            c != null && c.set.server == null -> return
            c != null && c.area.serverId == id -> sync(quiet = true)
            !autoListing && _ui.value.busy == null -> {
                autoListing = true
                scope.launch {
                    try { runCatching { serverList(null) }.onSuccess { chooseServer(it, quiet = true) } } finally { autoListing = false }
                }
            }
        }
    }

    // ---- chọn địa bàn / bộ, tải

    suspend fun areas(): List<MapArea> = withContext(Dispatchers.IO) { MapSync(drive()).areas() }

    suspend fun sets(area: MapArea): Pair<String?, List<MapSet>> = withContext(Dispatchers.IO) {
        MapSync(drive()).sets(area).let { (cfg, list) -> cfg.main to list }
    }

    /** Chọn bộ rồi tải về (tờ đã có và không đổi thì không tải lại). `quiet`: như [sync]. */
    fun choose(area: MapArea, set: MapSet, quiet: Boolean = false) {
        val c = Chosen(area, set)
        saveChosen(c)
        _ui.update { it.copy(chosen = c, index = readIndex(dir(c))) }
        sync(quiet)
    }

    /** Tải tờ đã đổi của bản đồ đang chọn. `quiet` (tự tải — [autoSync]): không tải được thì không báo lỗi. */
    fun sync(quiet: Boolean = false) {
        val c = _ui.value.chosen ?: return
        if (_ui.value.busy != null) return
        _ui.update { it.copy(busy = "Đang tải tờ bản đồ…", progress = null, error = null) }
        scope.launch(Dispatchers.IO) {
            val progress = { done: Int, total: Int -> _ui.update { it.copy(progress = done to total) } }
            runCatching {
                val view = c.set.server
                if (view != null) ServerMapSync(central(c.area.serverId)).download(view, dir(c), progress) else MapSync(drive()).download(c.set, dir(c), progress)
            }
                .onSuccess { r ->
                    val stamp = java.time.LocalDateTime.now().withNano(0).toString().replace('T', ' ')
                    prefs.edit().putString("lastSync", stamp).apply()
                    _ui.update { it.copy(busy = null, progress = null, index = readIndex(dir(c)), lastSync = stamp,
                        error = if (r.failed.isEmpty()) null else "Chưa tải được ${r.failed.size} tờ: ${r.failed.take(5).joinToString(", ")} — bấm Tải lại") }
                }
                .onFailure { e -> _ui.update { it.copy(busy = null, progress = null, error = if (quiet) null else e.message ?: "Không tải được bản đồ") } }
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
        "setId" to JsonPrimitive(c.set.folderId)) + (c.set.server?.let { v -> mapOf("serverId" to JsonPrimitive(c.area.serverId),
        "twoLevel" to JsonPrimitive(v.twoLevel), "serverSet" to JsonPrimitive(v.set)) } ?: emptyMap())).toString()).apply()

    private fun readChosen(): Chosen? = runCatching {
        val o = Json.parseToJsonElement(prefs.getString("chosen", null)!!).jsonObject
        fun s(k: String) = (o[k] as JsonPrimitive).content
        val view = o["twoLevel"]?.let { ServerView(s("twoLevel") == "true", s("serverSet")) }
        Chosen(MapArea(s("areaId"), s("banDoId"), s("areaName"), s("path").ifEmpty { null }, if (view != null) s("serverId").toLong() else null),
            MapSet(s("setCode"), s("setName"), s("setId"), view))
    }.getOrNull()
}
