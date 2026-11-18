package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.ManifestCodec
import com.stephhoang.smartdoc.core.SwiftJson
import com.stephhoang.smartdoc.core.form.LandFormCase
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import java.io.File
import java.time.Instant
import java.util.UUID

/**
 * Hộp gửi đơn ĐKĐĐ lên máy chủ trung tâm: lưu đơn trong lô đơn là đơn tự lên máy chủ (không cần máy tính). Mỗi đơn nhớ dấu của bản đã
 * gửi (băm nội dung hồ sơ) — bản trên máy khác dấu đó là "chờ gửi"; sửa đơn đã gửi thì dấu đổi nên tự gửi lại (máy chủ cập nhật đơn cũ
 * theo `ma_khach`, không tạo đơn thứ hai). Lưu riêng ở `<BaNin>/gui_don.json` (không ghi vào `manifest.json`), ghi qua file tạm như kho
 * lô; tắt app, mất mạng giữa chừng đều an toàn vì việc cần gửi tính lại từ lô mỗi lượt. Đơn đã có trên máy trước lúc hộp gửi ra đời
 * ([since], ghi lần đầu mở bản có tự gửi) và chưa sửa từ đó không tự gửi (lô thử, lô đã xuất ZIP / Drive): "Gửi lại tất cả" mới gửi.
 */
class FormOutbox(private val file: File) {
    /** `sent`: dấu bản đã lên máy chủ; `error` + `errorPrint`: máy chủ từ chối bản có dấu đó (không tự thử lại tới khi đơn đổi). */
    data class Entry(val batchId: UUID, val sent: String? = null, val sentAt: Instant? = null, val error: String? = null, val errorPrint: String? = null)

    enum class State { NOT_READY, OLD, UNSIGNED, PENDING, SENT, ERROR }

    /** Trạng thái gửi của một đơn để hiện; `text` là lý do khi NOT_READY / lỗi máy chủ khi ERROR. */
    data class Status(val state: State, val text: String? = null)

    enum class Outcome { DONE, NETWORK, NEEDS_PAIRING }

    /** Lúc bắt đầu tự gửi trên máy này: đơn tạo / sửa trước mốc này (và chưa gửi bao giờ) là đơn cũ, không tự gửi. */
    val since: Instant

    init {
        file.parentFile?.mkdirs()
        val saved = runCatching { (Json.parseToJsonElement(file.readText()).jsonObject["tuGuiTu"] as JsonPrimitive).content.let(Instant::parse) }.getOrNull()
        since = saved ?: Instant.now()
        if (saved == null) write(emptyMap())
    }

    @Synchronized fun all(): Map<UUID, Entry> = runCatching {
        Json.parseToJsonElement(file.readText()).jsonObject["don"]!!.jsonArray.mapNotNull { e ->
            val o = e.jsonObject
            fun s(k: String) = (o[k] as? JsonPrimitive)?.contentOrNull
            val id = s("caseId")?.let(UUID::fromString) ?: return@mapNotNull null
            id to Entry(UUID.fromString(s("batchId")), s("sent"), s("sentAt")?.let(Instant::parse), s("error"), s("errorPrint"))
        }.toMap()
    }.getOrDefault(emptyMap())

    @Synchronized fun markSent(batchId: UUID, caseId: UUID, print: String, at: Instant = Instant.now()) =
        write(all() + (caseId to Entry(batchId, print, at)))

    @Synchronized fun markError(batchId: UUID, caseId: UUID, print: String, message: String) {
        val all = all()
        val old = all[caseId]
        write(all + (caseId to Entry(batchId, old?.sent, old?.sentAt, message, print)))
    }

    /** Bỏ đơn không còn trên máy (đã xóa đơn / xóa lô). */
    @Synchronized fun keepOnly(caseIds: Set<UUID>) {
        val all = all()
        if (all.keys.any { it !in caseIds }) write(all.filterKeys { it in caseIds })
    }

    private fun write(all: Map<UUID, Entry>) {
        val arr = JsonArray(all.entries.sortedBy { it.key.toString() }.map { (id, e) ->
            JsonObject(listOfNotNull("caseId" to JsonPrimitive(id.toString()), "batchId" to JsonPrimitive(e.batchId.toString()),
                e.sent?.let { "sent" to JsonPrimitive(it) }, e.sentAt?.let { "sentAt" to JsonPrimitive(it.toString()) },
                e.error?.let { "error" to JsonPrimitive(it) }, e.errorPrint?.let { "errorPrint" to JsonPrimitive(it) }).toMap())
        })
        val o = JsonObject(mapOf("tuGuiTu" to JsonPrimitive(since.toString()), "don" to arr))
        BatchStore.writeAtomically(file, SwiftJson.encode(o, pretty = true).toByteArray())
    }

    /**
     * Gửi mọi đơn chờ gửi của các lô đơn (`force`: gửi lại cả đơn đã gửi — nút "Gửi lại tất cả"; `only`: chỉ một lô). Lỗi mạng / máy
     * chủ 5xx dừng lượt (thử lại sau), 401 dừng chờ đăng nhập lại, lỗi khác (4xx, dựng PDF hỏng) ghi vào đơn đó rồi đi tiếp.
     * → kết quả + số đơn đã gửi.
     */
    fun run(batches: List<Batch>, send: (Batch, CaseRecord) -> Unit, force: Boolean = false, only: UUID? = null,
            progress: (CaseRecord) -> Unit = {}): Pair<Outcome, Int> {
        val entries = all()
        var sent = 0
        for (b in batches) {
            if (!b.isLandForm || (only != null && b.id != only)) continue
            for (c in b.cases) {
                val ready = if (force) blocker(b, c) == null else status(b, c, entries[c.id], since).state == State.PENDING
                if (!ready) continue
                val p = print(c)
                progress(c)
                try {
                    send(b, c)
                    markSent(b.id, c.id, p)
                    sent++
                } catch (e: BaNinError) {
                    if (e.needsPairing) return Outcome.NEEDS_PAIRING to sent
                    if (e.network) return Outcome.NETWORK to sent
                    markError(b.id, c.id, p, e.message ?: "Máy chủ báo lỗi ${e.status}")
                } catch (e: Exception) {
                    markError(b.id, c.id, p, e.message ?: "Không dựng được đơn để gửi")
                }
            }
        }
        return Outcome.DONE to sent
    }

    companion object {
        /** Dấu nội dung đơn (mọi trường của hồ sơ trừ giờ sửa): đổi gì trong đơn, trang, chữ ký là đổi dấu. */
        fun print(c: CaseRecord): String =
            TrungTamClient.sha256(SwiftJson.encode(JsonObject(ManifestCodec.caseJson(c) - "modifiedAt"), pretty = false).toByteArray())

        /** Lý do đơn chưa gửi được (như lỗi chặn xuất lô, xét riêng từng đơn), null khi đủ: mã, thôn, tên thư mục, không trùng mã trong lô. */
        fun blocker(batch: Batch, c: CaseRecord): String? {
            val r = c.form ?: return "Không phải đơn"
            if (c.isBlankForm) return "Đơn trống"
            val code = r.code ?: return if (r.locality == null) "Chưa chọn địa bàn" else "Thiếu tờ, thửa"
            if (r.tidyHamlet.isEmpty()) return "Chưa chọn thôn"
            if (LandFormCase.folderName(code) == null || LandFormCase.folderName(r.tidyHamlet) == null) return "Tên thôn có dấu \"/\", \":\""
            if (batch.cases.any { it.id != c.id && !it.isBlankForm && it.form?.code?.equals(code, ignoreCase = true) == true }) return "Trùng mã với đơn khác trong lô"
            if (c.gcnPages.isEmpty() && r.composed.containsBraces) return "Có dấu {{ }} trong chữ đã gõ"
            return null
        }

        /**
         * Trạng thái gửi của đơn: chưa đủ (NOT_READY) → bản này đã lên (SENT) / máy chủ từ chối bản này (ERROR) → đơn cũ chưa gửi bao giờ
         * (OLD: có trước `since`, chưa sửa từ đó) → chưa ký và chưa có trang quét (UNSIGNED: tự gửi đợi ký xong) → còn lại chờ gửi
         * (PENDING). OLD và UNSIGNED không tự gửi, "Gửi lại tất cả" vẫn gửi.
         */
        fun status(batch: Batch, c: CaseRecord, e: Entry?, since: Instant): Status {
            blocker(batch, c)?.let { return Status(State.NOT_READY, it) }
            val p = print(c)
            if (e?.sent == p) return Status(State.SENT)
            if (e?.error != null && e.errorPrint == p) return Status(State.ERROR, e.error)
            if (e == null && (c.modifiedAt ?: c.createdAt) < since) return Status(State.OLD)
            if (c.form?.signature == null && c.gcnPages.isEmpty()) return Status(State.UNSIGNED)
            return Status(State.PENDING)
        }

        /** Số đơn còn chờ gửi trong các lô. */
        fun pending(batches: List<Batch>, entries: Map<UUID, Entry>, since: Instant): Int =
            batches.filter { it.isLandForm }.sumOf { b -> b.cases.count { status(b, it, entries[it.id], since).state == State.PENDING } }
    }
}
