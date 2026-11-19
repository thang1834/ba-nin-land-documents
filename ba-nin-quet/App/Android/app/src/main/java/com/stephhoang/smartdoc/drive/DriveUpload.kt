package com.stephhoang.smartdoc.drive

import android.content.Context
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.Naming
import com.stephhoang.smartdoc.core.PageRecord
import com.stephhoang.smartdoc.core.drive.DriveError
import com.stephhoang.smartdoc.core.drive.DriveFile
import com.stephhoang.smartdoc.core.drive.DriveUploader
import com.stephhoang.smartdoc.core.drive.UploadCache
import com.stephhoang.smartdoc.core.drive.UploadItem
import com.stephhoang.smartdoc.core.drive.UploadReport
import com.stephhoang.smartdoc.core.form.LandFormCase
import com.stephhoang.smartdoc.core.form.LandFormExportCheck
import com.stephhoang.smartdoc.core.form.LandFormJson
import com.stephhoang.smartdoc.core.map.MapSearch
import com.stephhoang.smartdoc.form.FormService
import com.stephhoang.smartdoc.media.PdfExport
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import java.io.File
import java.util.UUID

/**
 * Tải PDF của một lô lên Drive: thư mục gốc người dùng chọn (nhớ theo Gmail). Gốc là thư mục một xã trong kho Bá Nin (có `dau_vao/`)
 * thì vào thẳng thư mục thôn, nơi Bước 4 đọc:
 * - lô quét: `<xã>/dau_vao/ho_so_quet/<thôn>/<seri>/<seri>-GCN.pdf`, `-GT.pdf` (hồ sơ đã có seri);
 * - lô đơn: `<xã>/dau_vao/bieu_mau_da_ky/<thôn>/<mã>/<mã>_GCN.pdf`, `_GT.pdf`.
 * Gốc khác giữ cách của app iPhone (`PhoneDrive.swift`): `<gốc>/<d/m>/<thôn>/…`, đơn `<gốc>/<d/m>/<thôn>_DKDD/<mã>/…` — máy Windows
 * lấy về bằng nút "Nhập dữ liệu cũ" trên thư mục Drive đã đồng bộ. Bấm tay từng lô; không ghi đè, không xóa trên Drive.
 */
class DriveUpload(
    context: Context,
    private val google: GoogleAccount,
    private val store: BatchStore,
    private val forms: FormService,
    private val cacheRoot: File,
    private val scope: CoroutineScope,
    /** Đánh dấu lô đã tải lên khi lô vẫn ở `revision` lúc bắt đầu; trả về false khi lô đã đổi. */
    private val markUploaded: suspend (UUID, Int) -> Boolean,
) {
    data class Root(val id: String, val name: String)

    data class Progress(val index: Int, val count: Int, val sent: Long, val total: Long)

    /** `skipped`: hồ sơ quét chưa có seri, hoặc (`forms`) đơn chưa đủ mã / thôn — chưa tải. */
    data class Result(val batchId: UUID, val place: String, val report: UploadReport, val skipped: Int, val stale: Boolean, val forms: Boolean = false)

    data class Ui(
        val batchId: UUID? = null,
        val busy: String? = null,
        val place: String? = null,
        val progress: Progress? = null,
        val result: Result? = null,
        val error: String? = null,
    )

    private val prefs = context.getSharedPreferences("drive_upload", Context.MODE_PRIVATE)
    private val _ui = MutableStateFlow(Ui())
    val ui: StateFlow<Ui> = _ui.asStateFlow()
    private var job: Job? = null
    @Volatile private var stop = false

    // ---- thư mục gốc (theo Gmail) và thư mục gần đây

    fun root(): Root? = google.email.value?.let { e ->
        runCatching { Json.parseToJsonElement(prefs.getString("root:$e", null)!!).jsonObject.let { Root(str(it["id"]), str(it["name"])) } }.getOrNull()
    }

    fun recent(): List<Root> = google.email.value?.let { e ->
        runCatching { Json.parseToJsonElement(prefs.getString("recent:$e", "[]")!!).jsonArray.map { o -> o.jsonObject.let { Root(str(it["id"]), str(it["name"])) } } }.getOrNull()
    } ?: emptyList()

    private fun str(e: Any?) = (e as JsonPrimitive).content
    private fun enc(r: Root) = JsonObject(mapOf("id" to JsonPrimitive(r.id), "name" to JsonPrimitive(r.name)))

    /** Thư mục con trong `parent`; `null` = hai mục gốc (Drive của tôi, Được chia sẻ với tôi) do màn chọn tự hiện. */
    suspend fun folders(parent: String): List<DriveFile> = withContext(Dispatchers.IO) {
        val d = google.client(GoogleAccount.WRITE)
        if (parent == SHARED) d.list("sharedWithMe = true and mimeType = 'application/vnd.google-apps.folder' and trashed = false")
        else d.children(parent, "mimeType = 'application/vnd.google-apps.folder'")
    }

    /** Chọn thư mục gốc: phải là thư mục, mình được thêm file vào. */
    suspend fun choose(id: String): Root = withContext(Dispatchers.IO) {
        val f = google.client(GoogleAccount.WRITE).get(id)
        if (!f.isFolder) throw DriveError("Đó không phải thư mục")
        if (!f.canAddChildren) throw DriveError("Gmail này không được thêm file vào thư mục \"${f.name}\" — nhờ chủ thư mục cấp quyền sửa")
        val r = Root(f.id, f.name)
        val e = google.email.value ?: throw DriveError("Chưa đăng nhập Google", auth = true)
        val recent = (listOf(r) + recent().filter { it.id != r.id }).take(8)
        prefs.edit().putString("root:$e", enc(r).toString()).putString("recent:$e", JsonArray(recent.map(::enc)).toString()).apply()
        r
    }

    // ---- thôn của lô quét

    fun lastHamlet(): String? = prefs.getString("lastHamlet", null)

    /** Thôn đã chọn cho lô, hoặc thôn dài nhất có trong tên lô (không kể hoa thường, dấu). */
    fun hamletFor(batch: Batch, choices: List<String>): String? {
        prefs.getString("lot:${batch.id}", null)?.let { return it }
        val name = MapSearch.fold(batch.name)
        return choices.filter { it.isNotBlank() && name.contains(MapSearch.fold(it)) }.maxByOrNull { it.length }
    }

    private fun rememberHamlet(batchId: UUID, hamlet: String) {
        prefs.edit().putString("lot:$batchId", hamlet).putString("lastHamlet", hamlet).apply()
    }

    // ---- tải lên

    fun dismiss() = _ui.update { if (it.busy == null) Ui() else it.copy(result = null, error = null) }

    fun cancel() { stop = true }

    /** Bắt đầu tải lô; `hamlet` bắt buộc với lô quét. */
    fun start(batchId: UUID, hamlet: String?) {
        if (job?.isActive == true) return
        val root = root() ?: run { _ui.value = Ui(error = "Chưa chọn thư mục Drive để tải lên"); return }
        stop = false
        _ui.value = Ui(batchId = batchId, busy = "Đang chuẩn bị file…")
        job = scope.launch(Dispatchers.IO) {
            try {
                val batch = store.load(batchId) ?: throw DriveError("Lô không còn")
                val revision = batch.revision
                val day = DriveUploader.dayFolder(batch.name, batch.createdAt)
                val uploader = DriveUploader(google.client(GoogleAccount.WRITE))
                val kho = uploader.isKhoArea(root.id)
                val (items, skipped) = if (batch.isLandForm) formItems(batch, day, kho) else {
                    val h = hamlet?.trim()?.takeIf { it.isNotEmpty() } ?: throw DriveError("Chưa chọn thôn cho lô")
                    rememberHamlet(batchId, h)
                    scanItems(batch, day, LandFormCase.folderName(h) ?: h, kho)
                }
                if (items.isEmpty()) throw DriveError(if (batch.isLandForm) "Lô chưa có đơn nào đủ mã" else "Lô chưa có hồ sơ nào có seri")
                val depth = if (kho) 3 else 2      // tới thư mục thôn
                val place = root.name + "/" + (items.map { it.folders.take(depth) }.distinct().singleOrNull() ?: items.first().folders.take(depth - 1)).joinToString("/")
                _ui.update { it.copy(busy = "Đang tải", place = place) }
                val report = uploader.upload(root.id, items, { stop }) { i, n, sent, total ->
                    _ui.update { it.copy(progress = Progress(i, n, sent, total)) }
                }
                val stale = report.complete && !markUploaded(batchId, revision)
                _ui.value = Ui(batchId = batchId, result = Result(batchId, place, report, skipped, stale, batch.isLandForm))
            } catch (e: Exception) {
                _ui.value = Ui(batchId = batchId, error = e.message ?: "Không tải lên được")
            }
        }
    }

    private fun cache(batch: Batch) = UploadCache(File(cacheRoot, batch.id.toString()))

    private fun pagesSource(batch: Batch, pages: List<PageRecord>) =
        pages.joinToString("\n") { p -> p.copy(id = UUID(0, 0)).toString() + "|" + UploadCache.sha256(store.pageFile(batch.id, p.file)) }

    private fun scanItems(batch: Batch, day: String, hamlet: String, kho: Boolean): Pair<List<UploadItem>, Int> {
        val cache = cache(batch)
        val items = ArrayList<UploadItem>()
        var skipped = 0
        for (c in batch.cases) {
            val serial = c.serial?.takeIf { c.serialStatus.isNamed }
            if (serial == null) { if (c.gcnPages.isNotEmpty() || c.gtPages.isNotEmpty()) skipped++; continue }
            for (kind in DocumentKind.entries) {
                val pages = c.pages(kind).ifEmpty { continue }
                val name = Naming.fileName(serial, kind)
                val folders = DriveUploader.scanFolders(kho, day, hamlet, serial.toString())
                val path = (folders + name).joinToString("/")
                val f = cache.file(path, UploadCache.fingerprint("quet", name, pagesSource(batch, pages))) { PdfExport.writePdf(store, batch, pages, it) }
                items += UploadItem(folders, name, f)
            }
        }
        cache.keepOnly(items.map { it.path }.toSet())
        return items to skipped
    }

    private fun formItems(batch: Batch, day: String, kho: Boolean): Pair<List<UploadItem>, Int> {
        val check = LandFormExportCheck.checkReady(batch)
        if (!check.canExport) throw DriveError(check.blockers.first())
        val cache = cache(batch)
        val items = ArrayList<UploadItem>()
        val hamlets = HashMap<String, String>()
        val ready = LandFormExportCheck.ready(batch)
        for (c in ready) {
            val r = c.form ?: continue
            val code = LandFormCase.folderName(r.code!!)!!
            val typed = LandFormCase.folderName(r.tidyHamlet)!!
            val folders = DriveUploader.formFolders(kho, day, hamlets.getOrPut(typed.lowercase()) { typed }, code)
            for (kind in DocumentKind.entries) {
                if (kind == DocumentKind.GT && c.gtPages.isEmpty()) continue
                val name = LandFormCase.fileName(code, kind)
                val pages = c.pages(kind)
                val path = (folders + name).joinToString("/")
                val source = if (pages.isNotEmpty()) UploadCache.fingerprint("don-quet", name, pagesSource(batch, pages))
                else UploadCache.fingerprint("don", name, LandFormJson.record(r).toString(), signatureSha(batch, c))
                val f = cache.file(path, source) { out ->
                    if (pages.isNotEmpty()) PdfExport.writePdf(store, batch, pages, out) else out.writeBytes(forms.formPdf(batch, c, withCards = false))
                }
                items += UploadItem(folders, name, f)
            }
        }
        cache.keepOnly(items.map { it.path }.toSet())
        return items to LandFormExportCheck.filled(batch).size - ready.size
    }

    private fun signatureSha(batch: Batch, c: CaseRecord) =
        c.form?.signature?.let { store.pageFile(batch.id, it) }?.takeIf { it.isFile }?.let(UploadCache::sha256) ?: ""

    companion object {
        /** Mục ảo "Được chia sẻ với tôi" ở màn chọn thư mục. */
        const val SHARED = "@shared"
    }
}
