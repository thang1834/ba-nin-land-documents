package com.stephhoang.smartdoc

import android.app.Application
import android.content.Context
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.ExportCheck
import com.stephhoang.smartdoc.core.PageRecord
import com.stephhoang.smartdoc.core.Serial
import com.stephhoang.smartdoc.core.SerialStatus
import com.stephhoang.smartdoc.media.Images
import com.stephhoang.smartdoc.media.PageProcessor
import com.stephhoang.smartdoc.media.PdfExport
import com.stephhoang.smartdoc.media.SerialOcr
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File
import java.time.Instant
import java.time.LocalDate
import java.util.UUID

/** Đích của một lượt chụp, chốt lúc mở camera (như "Đích quét chốt lúc bắt đầu" của app Mac / iPhone). */
data class CaptureTarget(val batchId: UUID?, val caseId: UUID?, val kind: DocumentKind)

data class Shot(val batchId: UUID, val caseId: UUID, val page: PageRecord, val warnings: List<String>, val keptReason: String?)

class AppModel(app: Application) : AndroidViewModel(app) {
    val store = BatchStore(File(app.filesDir, "SmartDoc/Batches"))
    private val prefs = app.getSharedPreferences("smartdoc", Context.MODE_PRIVATE)
    private val lock = Mutex()
    /** Gửi hồ sơ lên máy chủ trung tâm Bá Nin. */
    val banin = com.stephhoang.smartdoc.banin.BaNinService(File(app.filesDir, "SmartDoc/BaNin"), store, viewModelScope)
    /** Đơn đăng ký đất đai (giai đoạn 3). */
    val forms = com.stephhoang.smartdoc.form.FormService(app, store)
    /** Gửi đơn lên máy chủ trung tâm: tự gửi đơn vừa lưu, "Gửi lại tất cả" của lô (khi đã đăng nhập máy chủ trung tâm). */
    val centralForms = com.stephhoang.smartdoc.banin.TrungTamForms(banin, store, forms, File(app.filesDir, "SmartDoc/BaNin"),
        File(app.cacheDir, "TrungTam"), viewModelScope)
    val google = com.stephhoang.smartdoc.drive.GoogleAccount(app)
    val maps = com.stephhoang.smartdoc.map.MapService(app, google, banin, File(app.filesDir, "SmartDoc/Maps"), viewModelScope)
    val upload = com.stephhoang.smartdoc.drive.DriveUpload(app, google, store, forms, File(app.filesDir, "SmartDoc/DriveCache"), viewModelScope) { id, rev ->
        mutate(id) { b -> if (b.revision == rev) b.copy(driveUploadedAt = Instant.now(), uploadedRevision = b.revision + 1) else b }?.isUploaded == true
    }
    /** Tự cập nhật app từ máy chủ trung tâm. */
    val updates = com.stephhoang.smartdoc.banin.AppUpdateService(app, banin, viewModelScope)

    private val _batches = MutableStateFlow<List<Batch>>(emptyList())
    val batches: StateFlow<List<Batch>> = _batches.asStateFlow()

    /** Lời nhắc chất lượng theo trang, chỉ trong phiên chạy (không ghi manifest để lô giữ nguyên định dạng của lõi Swift). */
    private val _warnings = MutableStateFlow<Map<UUID, List<String>>>(emptyMap())
    val warnings: StateFlow<Map<UUID, List<String>>> = _warnings.asStateFlow()

    private val _message = MutableStateFlow<String?>(null)
    val message: StateFlow<String?> = _message.asStateFlow()

    var cropOn: Boolean
        get() = prefs.getBoolean("cropOn", true)
        set(v) { prefs.edit().putBoolean("cropOn", v).apply() }

    init {
        reload(); banin.start(); centralForms.start()
        // đã ghép nối thì lấy cấu hình địa bàn mới của máy chủ (không được thì dùng bản đã có)
        if (banin.ui.value.settings.paired) {
            viewModelScope.launch { refreshAreas() }
            updates.check(manual = false)          // mở app khi đã đăng nhập: hỏi máy chủ có bản app mới không (mất mạng thì im lặng)
        }
    }

    /** Cấu hình địa bàn của máy chủ trung tâm Bá Nin (thay bản đóng trong APK cho địa bàn đó). */
    suspend fun refreshAreas(): Result<com.stephhoang.smartdoc.core.form.AreaConfig> =
        runCatching { withContext(Dispatchers.IO) { forms.saveServerAreas(banin.areaConfig()) } }

    fun say(text: String?) { _message.value = text }

    fun reload() {
        viewModelScope.launch(Dispatchers.IO) { _batches.value = store.list() }
    }

    fun batch(id: UUID?) = _batches.value.firstOrNull { it.id == id }

    /** Sửa một lô dưới khóa, ghi ngay. Trả về bản đã ghi (hoặc null nếu lô không còn). */
    private suspend fun mutate(batchId: UUID, change: (Batch) -> Batch): Batch? = withContext(Dispatchers.IO) {
        lock.withLock {
            val current = store.load(batchId) ?: return@withLock null
            val next = change(current)
            val saved = if (next == current) current else if (next.isLandForm) forms.commitFormBatch(current, next) else store.commit(next)
            _batches.value = store.list()
            banin.kick()
            if (saved.isLandForm) centralForms.kick()
            saved
        }
    }

    private suspend fun mutateCase(batchId: UUID, caseId: UUID, change: (CaseRecord) -> CaseRecord?) =
        mutate(batchId) { b ->
            b.copy(cases = b.cases.mapNotNull { if (it.id == caseId) change(it) else it })
        }

    // ---- chụp

    /** Xử lý + lưu một ảnh chụp vào đích. Lưu xong mới trả về; ảnh bìa GCN mới thì đọc seri ở nền. */
    suspend fun saveShot(target: CaptureTarget, bytes: ByteArray): Shot? = withContext(Dispatchers.Default) {
        val processed = PageProcessor.process(bytes, target.kind, cropOn) ?: run { say("Ảnh hỏng, không đọc được — chụp lại"); return@withContext null }
        lock.withLock {
            val batch = target.batchId?.let { store.load(it) } ?: store.scanBatchCreating(LocalDate.now())
            val pageId = UUID.randomUUID()
            val file = "${pageId.toString().uppercase()}.jpg"
            val original = processed.original?.let { "${UUID.randomUUID().toString().uppercase()}.jpg" }
            store.writePage(batch.id, file, processed.page)
            if (original != null) store.writePage(batch.id, original, processed.original)
            val page = PageRecord(id = pageId, file = file, width = processed.width, height = processed.height,
                originalFile = original, enhancement = null)
            val existing = target.caseId?.let { id -> batch.cases.firstOrNull { it.id == id } }
            val case = existing ?: CaseRecord(id = target.caseId ?: UUID.randomUUID())
            var updated = case.withPages(target.kind, case.pages(target.kind) + page)
            val newCover = target.kind == DocumentKind.GCN && case.gcnPages.isEmpty()
            if (newCover) updated = updated.copy(gcnVersion = case.gcnVersion + 1, serialStatus = if (case.serialStatus == SerialStatus.CONFIRMED) case.serialStatus else SerialStatus.PENDING)
            val cases = if (existing != null) batch.cases.map { if (it.id == case.id) updated else it } else batch.cases + updated
            val saved = if (batch.isLandForm) forms.commitFormBatch(batch, batch.copy(cases = cases)) else store.commit(batch.copy(cases = cases))
            if (batch.isLandForm && target.kind == DocumentKind.GT) fillFromCard(saved.id, updated.id)
            _batches.value = store.list()
            _warnings.value = _warnings.value + (pageId to processed.warnings)
            if (existing == null && !batch.isLandForm) banin.autoLink(saved.id, updated.id)
            banin.kick()
            if (batch.isLandForm) centralForms.kick()
            if (newCover && updated.serialStatus != SerialStatus.CONFIRMED) readSerial(saved.id, updated.id)
            Shot(saved.id, updated.id, page, processed.warnings, processed.keptReason)
        }
    }

    /** Nhập ảnh có sẵn (thư viện ảnh / tệp) vào đích như ảnh chụp, theo thứ tự chọn. Trả về đích cuối (hồ sơ đã tạo). */
    suspend fun importImages(target: CaptureTarget, uris: List<android.net.Uri>): CaptureTarget {
        var t = target
        var failed = 0
        for (uri in uris) {
            val bytes = withContext(Dispatchers.IO) {
                runCatching { getApplication<Application>().contentResolver.openInputStream(uri)?.use { it.readBytes() } }.getOrNull()
            }
            val shot = bytes?.let { saveShot(t, it) }
            if (shot == null) failed++ else t = t.copy(batchId = shot.batchId, caseId = shot.caseId)
        }
        if (failed > 0) say("$failed ảnh không đọc được, đã bỏ qua")
        return t
    }

    /** Đọc seri trang bìa ở nền; bỏ kết quả nếu bìa hay tên đã đổi trong lúc đọc. */
    fun readSerial(batchId: UUID, caseId: UUID) {
        viewModelScope.launch(Dispatchers.Default) {
            val b = store.load(batchId) ?: return@launch
            val c = b.cases.firstOrNull { it.id == caseId } ?: return@launch
            val cover = c.gcnPages.firstOrNull() ?: return@launch
            val gv = c.gcnVersion; val sv = c.serialVersion
            val bmp = Images.decodeFile(store.pageFile(batchId, cover.file), 3400)?.let { Images.rotate(it, cover.rotation) }
            val reading = bmp?.let { runCatching { SerialOcr.read(it) }.getOrNull() }
            mutateCase(batchId, caseId) { now ->
                if (now.gcnVersion != gv || now.serialVersion != sv || now.serialStatus == SerialStatus.CONFIRMED) now
                else if (reading == null) now.copy(serialStatus = SerialStatus.MISSING, serial = null, suggestion = null)
                else now.copy(serialStatus = reading.status, serial = reading.serial, suggestion = reading.suggestion)
            }
        }
    }

    fun rereadSerial(batchId: UUID, caseId: UUID) {
        viewModelScope.launch {
            mutateCase(batchId, caseId) { it.copy(serialStatus = SerialStatus.PENDING, gcnVersion = it.gcnVersion + 1) }
            readSerial(batchId, caseId)
        }
    }

    /** Người dùng xác nhận / gõ seri. Trả về lỗi để hiện, null khi đã lưu. */
    fun confirmSerial(batchId: UUID, caseId: UUID, text: String): String? {
        val serial = Serial.parse(text) ?: return "Số seri phải là 1–2 chữ cái và 6–8 chữ số, ví dụ AB 12345678"
        val dup = batch(batchId)?.cases?.any { it.id != caseId && it.serial == serial && it.serialStatus.isNamed } == true
        viewModelScope.launch {
            mutateCase(batchId, caseId) {
                it.copy(serial = serial, serialStatus = SerialStatus.CONFIRMED, suggestion = null, serialVersion = it.serialVersion + 1)
            }
        }
        return if (dup) "Đã lưu — lưu ý: lô đã có hồ sơ khác cùng số $serial" else null
    }

    // ---- sửa trang

    private fun editPages(batchId: UUID, caseId: UUID, kind: DocumentKind, change: (MutableList<PageRecord>) -> Unit) {
        viewModelScope.launch {
            var coverChanged = false
            mutateCase(batchId, caseId) { c ->
                val list = c.pages(kind).toMutableList()
                val before = list.firstOrNull()?.let { it.id to it.file to it.rotation }
                change(list)
                val after = list.firstOrNull()?.let { it.id to it.file to it.rotation }
                var next = c.withPages(kind, list)
                if (kind == DocumentKind.GCN && before != after) {
                    coverChanged = true
                    // Bìa đổi thì bỏ tên đọc từ bìa cũ, giữ tên đã xác nhận (quyết định của app Mac).
                    val keep = c.serialStatus == SerialStatus.CONFIRMED
                    next = next.copy(gcnVersion = c.gcnVersion + 1, suggestion = null,
                        serialStatus = if (keep) SerialStatus.CONFIRMED else SerialStatus.PENDING, serial = if (keep) c.serial else null)
                }
                if (kind == DocumentKind.GT) next = next.copy(gtOrderedByUser = true)
                next
            }
            if (coverChanged) batch(batchId)?.cases?.firstOrNull { it.id == caseId }?.let { if (it.gcnPages.isNotEmpty() && it.serialStatus != SerialStatus.CONFIRMED) readSerial(batchId, caseId) }
        }
    }

    fun rotate(batchId: UUID, caseId: UUID, kind: DocumentKind, pageId: UUID) =
        editPages(batchId, caseId, kind) { l -> l.replaceAll { if (it.id == pageId) it.copy(rotation = (it.rotation + 90) % 360) else it } }

    fun move(batchId: UUID, caseId: UUID, kind: DocumentKind, pageId: UUID, by: Int) = editPages(batchId, caseId, kind) { l ->
        val i = l.indexOfFirst { it.id == pageId }
        val j = i + by
        if (i >= 0 && j in l.indices) { val p = l.removeAt(i); l.add(j, p) }
    }

    /** Bỏ cắt (dùng ảnh gốc toàn khung) hoặc cắt lại: đổi chỗ file trang và file gốc, không mất gì. */
    fun toggleCrop(batchId: UUID, caseId: UUID, kind: DocumentKind, pageId: UUID) = editPages(batchId, caseId, kind) { l ->
        l.replaceAll { p ->
            if (p.id != pageId || p.originalFile == null) p else {
                val opts = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
                android.graphics.BitmapFactory.decodeFile(store.pageFile(batchId, p.originalFile).path, opts)
                p.copy(file = p.originalFile, originalFile = p.file, width = opts.outWidth, height = opts.outHeight)
            }
        }
    }

    fun deletePage(batchId: UUID, caseId: UUID, kind: DocumentKind, pageId: UUID) {
        val page = batch(batchId)?.cases?.firstOrNull { it.id == caseId }?.pages(kind)?.firstOrNull { it.id == pageId }
        editPages(batchId, caseId, kind) { l -> l.removeAll { it.id == pageId } }
        viewModelScope.launch(Dispatchers.IO) { page?.let { store.deleteFiles(batchId, it.allFiles) } }
    }

    /** Chuyển trang sang loại giấy kia (GCN ↔ GT) của cùng hồ sơ, đặt cuối. */
    fun moveToOtherKind(batchId: UUID, caseId: UUID, kind: DocumentKind, pageId: UUID) {
        viewModelScope.launch {
            mutateCase(batchId, caseId) { c ->
                val p = c.pages(kind).firstOrNull { it.id == pageId } ?: return@mutateCase c
                val wasCover = kind == DocumentKind.GCN && c.gcnPages.firstOrNull()?.id == pageId
                var next = c.withPages(kind, c.pages(kind) - p).let { it.withPages(kind.other, it.pages(kind.other) + p) }
                if (wasCover && c.serialStatus != SerialStatus.CONFIRMED) next = next.copy(gcnVersion = c.gcnVersion + 1, serialStatus = SerialStatus.PENDING, serial = null, suggestion = null)
                next
            }
            batch(batchId)?.cases?.firstOrNull { it.id == caseId }?.let {
                if (it.serialStatus == SerialStatus.PENDING && it.gcnPages.isNotEmpty()) readSerial(batchId, caseId)
            }
        }
    }

    fun deleteCase(batchId: UUID, caseId: UUID) {
        val files = batch(batchId)?.cases?.firstOrNull { it.id == caseId }?.allFiles.orEmpty()
        viewModelScope.launch {
            mutate(batchId) { b -> b.copy(cases = b.cases.filterNot { it.id == caseId }) }
            withContext(Dispatchers.IO) { store.deleteFiles(batchId, files) }
        }
    }

    // ---- đơn đăng ký đất đai

    /** Đơn mới trong lô đơn hôm nay (tạo lô nếu chưa có), hay vào lô `into` (menu "Đơn mới vào lô này"). Trả về (lô, hồ sơ). */
    suspend fun newForm(into: UUID? = null): Pair<UUID, UUID> = withContext(Dispatchers.IO) {
        lock.withLock {
            val today = LocalDate.now()
            val batch = into?.let { store.load(it) }?.takeIf { it.isLandForm } ?: forms.formBatch(today) ?: store.commit(com.stephhoang.smartdoc.core.Batch(name = com.stephhoang.smartdoc.core.Naming.batchName(today), kind = "landForm",
                schemaVersion = com.stephhoang.smartdoc.core.Batch.LAND_FORM_SCHEMA, revision = -1))
            val case = CaseRecord(form = forms.newRecord())
            val saved = forms.commitFormBatch(batch, batch.copy(cases = batch.cases + case))
            _batches.value = store.list()
            saved.id to case.id
        }
    }

    /** Ghi đơn đang sửa; nhớ mẫu, thôn và mặc định thửa cho đơn sau. */
    fun saveForm(batchId: UUID, caseId: UUID, record: com.stephhoang.smartdoc.core.form.LandFormRecord) {
        forms.lastTemplate = record.form.template
        record.locality?.let { if (record.tidyHamlet.isNotEmpty()) forms.rememberHamlet(it, record.hamlet) }
        val p = if (record.form.template.hasParcelTable) record.form.parcels.firstOrNull { !it.isBlank } else record.form.parcel
        if (p != null && record.form.template.fixedLandCode == null) forms.parcelDefaults = p
        viewModelScope.launch { mutateCase(batchId, caseId) { it.copy(form = record) } }
    }

    fun saveSignature(batchId: UUID, caseId: UUID, png: ByteArray) {
        viewModelScope.launch {
            val name = "${UUID.randomUUID().toString().uppercase()}.png"
            withContext(Dispatchers.IO) { store.writePage(batchId, name, png) }
            var old: String? = null
            mutateCase(batchId, caseId) { c -> old = c.form?.signature; c.copy(form = c.form?.copy(signature = name)) }
            old?.let { withContext(Dispatchers.IO) { store.deleteFiles(batchId, listOf(it)) } }
        }
    }

    /** Ảnh mặt thẻ vừa lưu vào hồ sơ đơn: đọc mã QR, điền họ tên + số khi ô còn trống. */
    private fun fillFromCard(batchId: UUID, caseId: UUID) {
        viewModelScope.launch(Dispatchers.Default) {
            val c = store.load(batchId)?.cases?.firstOrNull { it.id == caseId } ?: return@launch
            val files = c.gtPages.flatMap { listOfNotNull(it.originalFile, it.file) }.map { store.pageFile(batchId, it) }
            val info = forms.readCard(files) ?: return@launch
            mutateCase(batchId, caseId) { now ->
                val f = now.form ?: return@mutateCase now
                val form = f.form.copy(
                    fullName = f.form.fullName.ifBlank { com.stephhoang.smartdoc.core.form.LandForm.personName(info.fullName) },
                    idNumber = f.form.idNumber.ifBlank { info.number })
                now.copy(form = f.copy(form = form))
            }
            say("Đã đọc mã QR căn cước: ${info.fullName} · ${info.number}")
        }
    }

    suspend fun formPdf(batchId: UUID, caseId: UUID, withCards: Boolean): File? = withContext(Dispatchers.IO) {
        val b = store.load(batchId) ?: return@withContext null
        val c = b.cases.firstOrNull { it.id == caseId } ?: return@withContext null
        val name = (c.form?.code ?: c.form?.form?.let { com.stephhoang.smartdoc.core.form.LandForm.tidy(it.fullName) }?.ifEmpty { null } ?: "Don").replace(Regex("[\\/:*?\"<>|]"), "_")
        val file = File(shareDir, "don/$name.pdf").apply { parentFile?.mkdirs() }
        file.writeBytes(forms.formPdf(b, c, withCards))
        file
    }

    suspend fun exportFormLot(batchId: UUID): Result<File> = withContext(Dispatchers.IO) {
        val b = store.load(batchId) ?: return@withContext Result.failure(IllegalStateException("Lô không còn"))
        forms.exportZip(b, File(shareDir, b.id.toString())).onSuccess {
            mutate(batchId) { it.copy(exportedAt = Instant.now(), exportedRevision = it.revision + 1) }
        }
    }

    /** Chụp bổ sung một hồ sơ trên máy chủ: hồ sơ trống mới trong lô hôm nay, gắn với hồ sơ đó. Trả về đích để mở camera. */
    suspend fun startSupplement(other: com.stephhoang.smartdoc.banin.BaNinProtocol.Other, kind: DocumentKind): CaptureTarget =
        withContext(Dispatchers.IO) {
            val case = CaseRecord()
            val batch = lock.withLock {
                val b = store.scanBatchCreating(LocalDate.now())
                store.commit(b.copy(cases = b.cases + case)).also { _batches.value = store.list() }
            }
            banin.startSupplement(other, batch.id, case)
            CaptureTarget(batch.id, case.id, kind)
        }

    fun deleteBatch(batchId: UUID) {
        viewModelScope.launch(Dispatchers.IO) {
            lock.withLock { store.delete(batchId); _batches.value = store.list() }
            banin.kick()
        }
    }

    fun pageFile(batchId: UUID, name: String) = store.pageFile(batchId, name)

    // ---- xuất

    private val shareDir get() = File(getApplication<Application>().cacheDir, "share")

    /** ZIP cả lô vào bộ nhớ đệm chia sẻ. Trả về file, hoặc chuỗi lý do chặn. */
    suspend fun exportLot(batchId: UUID): Result<File> = withContext(Dispatchers.IO) {
        val b = store.load(batchId) ?: return@withContext Result.failure(IllegalStateException("Lô không còn"))
        val check = ExportCheck.check(b)
        if (!check.canExport) {
            val first = check.blockers.first()
            val name = b.cases.firstOrNull { it.id == first.caseId }?.displayName ?: ""
            return@withContext Result.failure(IllegalStateException("Chưa xuất được: $name — ${first.text}" +
                if (check.blockers.size > 1) " (và ${check.blockers.size - 1} hồ sơ khác)" else ""))
        }
        runCatching {
            val zip = PdfExport.lotZip(store, b, File(shareDir, b.id.toString()))
            mutate(batchId) { it.copy(exportedAt = Instant.now(), exportedRevision = it.revision + 1) }
            zip
        }
    }

    suspend fun casePdf(batchId: UUID, caseId: UUID, kind: DocumentKind): File? = withContext(Dispatchers.IO) {
        val b = store.load(batchId) ?: return@withContext null
        val c = b.cases.firstOrNull { it.id == caseId } ?: return@withContext null
        PdfExport.casePdf(store, b, c, kind, File(shareDir, "case").apply { mkdirs() })
    }
}
