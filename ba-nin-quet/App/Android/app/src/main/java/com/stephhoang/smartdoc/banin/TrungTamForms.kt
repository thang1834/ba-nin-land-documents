package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.form.LandForm
import com.stephhoang.smartdoc.core.form.LandFormCase
import com.stephhoang.smartdoc.core.form.LandFormJson
import com.stephhoang.smartdoc.form.FormService
import com.stephhoang.smartdoc.media.PdfExport
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import java.io.File
import java.util.UUID

/**
 * Gửi Đơn đăng ký đất đai lên máy chủ trung tâm (trang Nhập đơn thấy ngay, không cần máy tính): mỗi đơn đủ mã + thôn → PDF đơn
 * ("<Mã> - GCN.pdf": trang đã chụp của đơn, hoặc đơn dựng từ mẫu kèm chữ ký), PDF CCCD ("<Mã> - GT.pdf", khi có) và ảnh chữ ký; tệp
 * tải theo sha256 (hỏi máy chủ thiếu tệp nào rồi chỉ tải phần đó), rồi lưu bản ghi đơn theo `ma_khach` = id hồ sơ trên máy. Gửi lại
 * (mất mạng giữa chừng, sửa đơn rồi gửi) không tạo đơn thứ hai — đơn trên máy chủ được cập nhật.
 *
 * Tự gửi: lưu đơn (màn đơn tự lưu khi ngừng gõ) là đơn vào hàng gửi; đợi yên [QUIET_MS] rồi gửi các đơn chờ gửi ([FormOutbox]) — đơn
 * chưa ký và chưa có trang quét đợi ký xong. Mất mạng thì lùi dần (5 giây → 1 phút) như hàng gửi hồ sơ quét; chưa đăng nhập thì giữ
 * "chờ gửi", đăng nhập xong tự gửi; mở lại app là gửi tiếp phần còn dở. Nút máy chủ của lô = "Gửi lại tất cả" (cả đơn đã gửi, đơn chưa ký).
 */
class TrungTamForms(private val banin: BaNinService, private val store: BatchStore, private val forms: FormService,
                    outboxDir: File, private val tmp: File, private val scope: CoroutineScope) {
    data class Ui(val batchId: UUID? = null, val busy: String? = null, val done: String? = null, val error: String? = null)

    /** Hàng tự gửi để hiện trên từng đơn: bản ghi gửi, đơn đang gửi, mất kết nối máy chủ (đơn chờ gửi nói "tự thử lại"). */
    data class Queue(val entries: Map<UUID, FormOutbox.Entry>, val since: java.time.Instant, val sending: UUID? = null, val offline: Boolean = false) {
        fun status(batch: Batch, c: CaseRecord) = FormOutbox.status(batch, c, entries[c.id], since)
    }

    val outbox = FormOutbox(File(outboxDir, "gui_don.json"))
    private val _ui = MutableStateFlow(Ui())
    val ui: StateFlow<Ui> = _ui.asStateFlow()
    private val _queue = MutableStateFlow(Queue(outbox.all(), outbox.since))
    val queue: StateFlow<Queue> = _queue.asStateFlow()
    private val kicks = Channel<Unit>(Channel.CONFLATED)
    private val sending = Mutex()
    private var job: Job? = null

    fun dismiss() { if (_ui.value.busy == null) _ui.value = Ui() }

    /** Lô đơn vừa đổi (lưu đơn, chụp CCCD, ký): hàng gửi chạy sau khi yên [QUIET_MS]. */
    fun kick() { kicks.trySend(Unit) }

    private fun publish(sending: UUID? = null, offline: Boolean = _queue.value.offline) { _queue.value = Queue(outbox.all(), outbox.since, sending, offline) }

    fun start() {
        kicks.trySend(Unit)                  // mở app: gửi tiếp đơn còn chờ
        scope.launch { banin.ui.map { it.settings.paired }.distinctUntilChanged().collect { if (it) kick() } }   // vừa đăng nhập
        scope.launch(Dispatchers.IO) {
            var wait = 0L
            while (true) {
                withTimeoutOrNull(if (wait > 0) wait else 60_000L) { kicks.receive() }
                while (withTimeoutOrNull(QUIET_MS) { kicks.receive() } != null) Unit      // còn đang gõ / chụp: đợi yên
                val batches = store.list()
                outbox.keepOnly(batches.flatMap { b -> b.cases.map { it.id } }.toSet())
                if (!banin.ui.value.settings.paired || FormOutbox.pending(batches, outbox.all(), outbox.since) == 0) { wait = 0; publish(offline = false); continue }
                val outcome = sending.withLock { runCatching { runQueue(batches, force = false, only = null) }.getOrElse { FormOutbox.Outcome.NETWORK to 0 } }.first
                when (outcome) {
                    FormOutbox.Outcome.DONE -> { wait = 0; publish(offline = false) }
                    FormOutbox.Outcome.NETWORK -> { wait = (if (wait == 0L) 5_000L else wait * 2).coerceAtMost(60_000L); publish(offline = true) }
                    FormOutbox.Outcome.NEEDS_PAIRING -> { wait = 0; banin.sessionExpired(); publish(offline = false) }
                }
            }
        }
    }

    private fun runQueue(batches: List<Batch>, force: Boolean, only: UUID?, progress: (CaseRecord) -> Unit = {}): Pair<FormOutbox.Outcome, Int> {
        val c = banin.central()
        return try {
            outbox.run(batches, { b, case -> sendOne(c, b, case) }, force, only) { case -> publish(sending = case.id); progress(case) }
        } finally {
            publish()
        }
    }

    /** "Gửi lại tất cả" của một lô: mọi đơn đủ mã + thôn, cả đơn đã gửi và đơn chưa ký. */
    fun send(batchId: UUID) {
        if (job?.isActive == true) return
        _ui.value = Ui(batchId, busy = "Đang chuẩn bị đơn…")
        job = scope.launch(Dispatchers.IO) {
            _ui.value = try {
                val b = store.load(batchId) ?: throw BaNinError(400, "Lô không còn")
                val ready = b.cases.count { FormOutbox.blocker(b, it) == null }
                val notReady = b.cases.count { !it.isBlankForm && FormOutbox.blocker(b, it) != null }
                if (ready == 0) throw BaNinError(400, "Lô chưa có đơn nào đủ mã và thôn")
                var i = 0
                val (outcome, n) = sending.withLock {
                    runQueue(listOf(b), force = true, only = batchId) { _ -> i++; _ui.value = Ui(batchId, busy = "Đang gửi đơn $i/$ready lên máy chủ…") }
                }
                when (outcome) {
                    FormOutbox.Outcome.NETWORK -> Ui(batchId, error = "Không kết nối được máy chủ trung tâm — đơn chưa gửi sẽ tự gửi khi có mạng")
                    FormOutbox.Outcome.NEEDS_PAIRING -> { banin.sessionExpired(); Ui(batchId, error = "Máy chủ yêu cầu đăng nhập lại — Cài đặt → Tài khoản") }
                    FormOutbox.Outcome.DONE -> {
                        val failed = ready - n
                        Ui(batchId, done = "Đã gửi $n đơn" + (if (failed > 0) " · $failed đơn lỗi" else "") +
                            (if (notReady > 0) " · $notReady đơn chưa đủ mã / thôn" else ""))
                    }
                }
            } catch (e: Exception) {
                Ui(batchId, error = e.message ?: "Không gửi được đơn")
            }
        }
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
        val files = LinkedHashMap<String, ByteArray>()
        pdf(batch, case, gt = false)?.let { files["don"] = it }
        pdf(batch, case, gt = true)?.let { files["cccd"] = it }
        r.signature?.let { store.pageFile(batch.id, it) }?.takeIf { it.isFile }?.let { files["chu_ky"] = it.readBytes() }
        upload(c, case, files)
    }

    companion object {
        /** Đợi yên chừng này sau lần lưu cuối mới gửi (màn đơn tự lưu 0,7 giây sau khi ngừng gõ). */
        const val QUIET_MS = 3_000L

        /** Tải tệp máy chủ còn thiếu (`don` / `cccd` PDF, `chu_ky` PNG) rồi lưu bản ghi đơn vào sổ đơn của máy chủ (`don_dkdd`). */
        fun upload(c: TrungTamClient, case: CaseRecord, files: Map<String, ByteArray>) {
            val r = case.form ?: return
            val code = LandFormCase.folderName(r.code ?: return) ?: return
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
}
