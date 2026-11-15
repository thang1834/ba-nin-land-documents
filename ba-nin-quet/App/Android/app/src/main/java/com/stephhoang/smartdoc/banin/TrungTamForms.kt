package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.form.LandForm
import com.stephhoang.smartdoc.core.form.LandFormCase
import com.stephhoang.smartdoc.core.form.LandFormExportCheck
import com.stephhoang.smartdoc.core.form.LandFormJson
import com.stephhoang.smartdoc.form.FormService
import com.stephhoang.smartdoc.media.PdfExport
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.io.File
import java.util.UUID

/**
 * Gửi một lô Đơn đăng ký đất đai lên máy chủ trung tâm (trang Nhập đơn của app máy tính thấy ngay): mỗi đơn đủ mã + thôn → PDF đơn
 * ("<Mã> - GCN.pdf": trang đã chụp của đơn, hoặc đơn dựng từ mẫu kèm chữ ký), PDF CCCD ("<Mã> - GT.pdf", khi có) và ảnh chữ ký; tệp
 * tải theo sha256 (hỏi máy chủ thiếu tệp nào rồi chỉ tải phần đó), rồi lưu bản ghi đơn theo `ma_khach` = id hồ sơ trên máy. Gửi lại
 * (mất mạng giữa chừng, sửa đơn rồi gửi) không tạo đơn thứ hai — đơn trên máy chủ được cập nhật.
 */
class TrungTamForms(private val banin: BaNinService, private val store: BatchStore, private val forms: FormService,
                    private val tmp: File, private val scope: CoroutineScope) {
    data class Ui(val batchId: UUID? = null, val busy: String? = null, val done: String? = null, val error: String? = null)

    private val _ui = MutableStateFlow(Ui())
    val ui: StateFlow<Ui> = _ui.asStateFlow()
    private var job: Job? = null

    fun dismiss() { if (_ui.value.busy == null) _ui.value = Ui() }

    fun send(batchId: UUID) {
        if (job?.isActive == true) return
        _ui.value = Ui(batchId, busy = "Đang chuẩn bị đơn…")
        job = scope.launch(Dispatchers.IO) {
            _ui.value = try {
                val n = sendNow(batchId) { i, total -> _ui.value = Ui(batchId, busy = "Đang gửi đơn $i/$total lên máy chủ trung tâm…") }
                Ui(batchId, done = "Đã gửi $n đơn lên máy chủ trung tâm")
            } catch (e: Exception) {
                Ui(batchId, error = e.message ?: "Không gửi được đơn")
            }
        }
    }

    /** → số đơn đã gửi. Lỗi của một đơn dừng cả lượt (gửi lại thì đơn đã lên chỉ được cập nhật). */
    fun sendNow(batchId: UUID, progress: (Int, Int) -> Unit = { _, _ -> }): Int {
        val c = banin.central()
        val batch = store.load(batchId) ?: throw BaNinError(400, "Lô không còn")
        val check = LandFormExportCheck.check(batch)
        if (!check.canExport) throw BaNinError(400, check.blockers.first())
        val cases = LandFormExportCheck.filled(batch)
        if (cases.isEmpty()) throw BaNinError(400, "Lô chưa có đơn nào đủ mã")
        cases.forEachIndexed { i, case ->
            progress(i + 1, cases.size)
            sendOne(c, batch, case)
        }
        return cases.size
    }

    private fun pdf(batch: Batch, case: CaseRecord, gt: Boolean): ByteArray? {
        val pages = if (gt) case.gtPages else case.gcnPages
        if (pages.isEmpty()) return if (gt) null else forms.formPdf(batch, case, withCards = false)
        tmp.mkdirs()
        val f = File.createTempFile("don_", ".pdf", tmp)
        try {
            PdfExport.writePdf(store, batch, pages, f)
            return f.readBytes()
        } finally {
            f.delete()
        }
    }

    private fun sendOne(c: TrungTamClient, batch: Batch, case: CaseRecord) {
        val r = case.form ?: return
        val code = LandFormCase.folderName(r.code ?: return) ?: return
        val files = LinkedHashMap<String, ByteArray>()
        pdf(batch, case, gt = false)?.let { files["don"] = it }
        pdf(batch, case, gt = true)?.let { files["cccd"] = it }
        r.signature?.let { store.pageFile(batch.id, it) }?.takeIf { it.isFile }?.let { files["chu_ky"] = it.readBytes() }
        val shas = files.mapValues { TrungTamClient.sha256(it.value) }
        val missing = c.missing(shas.values)
        for ((k, bytes) in files) if (shas[k] in missing) c.putFile(shas.getValue(k), bytes)
        val body = JsonObject(mapOf(
            "ma_khach" to JsonPrimitive(case.id.toString()), "ma" to JsonPrimitive(code), "thon" to JsonPrimitive(r.tidyHamlet),
            "ho_ten" to JsonPrimitive(LandForm.tidy(r.form.fullName)), "mau" to JsonPrimitive(r.form.template.raw),
            "form" to LandFormJson.record(r), "so_thua" to JsonPrimitive(maxOf(1, r.form.parcels.size)),
            "nguon" to JsonPrimitive("dien_thoai"), "tep" to JsonObject(shas.mapValues { JsonPrimitive(it.value) })))
        // khóa gửi lặp theo nội dung: gửi lại đúng bản này → phản hồi cũ; sửa đơn rồi gửi → khóa mới, máy chủ cập nhật đơn
        c.saveForm(body, "don-" + TrungTamClient.sha256(body.toString().toByteArray()).take(40))
    }
}
