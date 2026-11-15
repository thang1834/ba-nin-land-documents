package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.PageRecord
import java.util.UUID

/**
 * Hàng gửi hồ sơ về máy chủ Bá Nin: ảnh luôn lưu vào lô trên máy trước, rồi từng hồ sơ có liên kết được làm cho giống trên máy
 * chủ theo [BaNinProtocol.plan]. Không giữ hàng đợi riêng — việc cần gửi tính lại từ lô + liên kết mỗi lần chạy, nên tắt app,
 * mất mạng giữa chừng hay gửi lại đều an toàn (khóa `op` chống trùng).
 */
class BaNinSync(
    private val store: BaNinStore,
    private val batches: BatchStore,
    /** JPEG của trang, đã xoay theo `rotation` (máy chủ không có độ xoay). */
    private val pageJpeg: (UUID, PageRecord) -> ByteArray?,
) {
    enum class Outcome { DONE, NETWORK, NEEDS_PAIRING }

    /** Liên kết một hồ sơ trên máy với máy chủ (gửi lần chạy sau). */
    fun link(batchId: UUID, caseId: UUID, village: String) {
        if (store.link(caseId) == null) store.put(BaNinStore.Link(caseId, batchId, village))
    }

    /** Hồ sơ trên máy còn việc cần gửi. */
    fun pending(caseId: UUID): Int {
        val l = store.link(caseId) ?: return 0
        val c = batches.load(l.batchId)?.cases?.firstOrNull { it.id == caseId } ?: return 0
        // Đã bấm Hoàn tất thì luôn còn một việc cho tới khi máy chủ báo đã Hoàn tất.
        return plan(c, l).size.let { if (it == 0 && l.wantComplete && !l.completed) 1 else it }
    }

    fun plan(c: CaseRecord, l: BaNinStore.Link) =
        BaNinProtocol.plan(c, l.serverId, l.village, l.pages, l.sentCode, l.wantComplete, l.completed, l.serverGcn > 0)

    /** Chạy hết các liên kết. Lỗi mạng dừng cả lượt (thử lại sau); 401 dừng và chờ ghép nối lại. */
    fun runAll(api: BaNinApi): Outcome {
        for (l in store.links().values.sortedBy { it.caseId.toString() }) {
            if (l.cancelled) continue
            try {
                runOne(api, l.caseId)
            } catch (e: BaNinError) {
                if (e.needsPairing) return Outcome.NEEDS_PAIRING
                if (e.network) return Outcome.NETWORK
                store.update(l.caseId) { it.copy(error = e.message) }
            }
        }
        return Outcome.DONE
    }

    /** Làm một hồ sơ giống trên máy chủ. Ném [BaNinError] khi mạng / ghép nối hỏng; lỗi 4xx ghi vào liên kết. */
    fun runOne(api: BaNinApi, caseId: UUID) {
        var l = store.link(caseId) ?: return
        val c = batches.load(l.batchId)?.cases?.firstOrNull { it.id == caseId }
        if (c == null) {
            // Hồ sơ đã xóa trên máy: hủy hồ sơ còn đang chụp trên máy chủ, bỏ liên kết.
            if (l.serverId != null && !l.completed && !l.cancelled) runCatching { api.cancel(l.serverId!!) }
            store.remove(caseId)
            return
        }
        var actions = plan(c, l)
        if (actions.isEmpty() && l.wantComplete && l.serverId != null) {
            // Bấm Hoàn tất mà chưa thấy việc: đọc lại máy chủ (bìa GCN có thể do máy khác chụp) rồi tính lại.
            l = store.update(caseId) { refreshed(it, api.case(l.serverId!!)) }!!
            actions = plan(c, l)
        }
        if (actions.isEmpty()) return
        val changes = actions.any { it !is BaNinProtocol.Action.Complete }
        if (l.completed && changes) {
            store.update(caseId) { it.copy(error = "Hồ sơ đã Hoàn tất trên máy chủ — bấm Mở lại để gửi phần sửa") }
            return
        }
        for (a in actions) {
            l = store.link(caseId) ?: return
            when (a) {
                is BaNinProtocol.Action.Create -> {
                    val s = api.create(a.village, "tn-tao-$caseId")
                    l = store.update(caseId) { refreshed(it.copy(serverId = s.id), s) }!!
                }
                is BaNinProtocol.Action.Delete -> {
                    val rev = try {
                        api.deletePage(l.serverId!!, a.serverId)
                    } catch (e: BaNinError) {
                        if (e.status != 404) throw e
                        l.rev            // trang đã không còn trên máy chủ
                    }
                    store.update(caseId) { it.copy(rev = rev, pages = it.pages - a.pageId, warnings = it.warnings - a.pageId) }
                }
                is BaNinProtocol.Action.Upload -> {
                    val jpeg = pageJpeg(l.batchId, a.page) ?: continue
                    val r = withRev(api, caseId) { api.upload(it.serverId!!, a.kind.raw, jpeg, a.op, a.replace) }
                    store.update(caseId) {
                        it.copy(rev = r.rev, pages = it.pages + (a.page.id to BaNinProtocol.SentPage(r.page.id, a.signature)),
                            warnings = if (r.page.warnings.isEmpty()) it.warnings - a.page.id else it.warnings + (a.page.id to r.page.warnings))
                    }
                }
                is BaNinProtocol.Action.SetCode -> {
                    val o = withRev(api, caseId) { api.setCode(it.serverId!!, a.code, it.rev) }
                    store.update(caseId) { it.copy(sentCode = a.code, code = a.code, rev = o.int("rev") ?: it.rev) }
                }
                BaNinProtocol.Action.Complete -> {
                    withRev(api, caseId) { api.complete(it.serverId!!, it.rev) }
                }
            }
        }
        // Đọc lại trạng thái, mã máy chủ đọc được, phần còn thiếu.
        val s = api.case(store.link(caseId)!!.serverId!!)
        store.update(caseId) { refreshed(it, s).copy(error = null) }
    }

    /** Gọi một lệnh cần `rev`; máy chủ báo rev cũ (409) thì đọc lại hồ sơ rồi thử một lần nữa. */
    private fun <T> withRev(api: BaNinApi, caseId: UUID, call: (BaNinStore.Link) -> T): T = try {
        call(store.link(caseId)!!)
    } catch (e: BaNinError) {
        if (e.status != 409) throw e
        val s = api.case(store.link(caseId)!!.serverId!!)
        val l = store.update(caseId) { refreshed(it, s) }!!
        if (!s.open && !l.wantComplete) throw e
        call(l)
    }

    companion object {
        fun refreshed(l: BaNinStore.Link, s: BaNinProtocol.Case) = l.copy(
            serverId = s.id, rev = s.rev, state = s.state, stateName = s.stateName, code = s.code, suggestedCode = s.suggestedCode,
            needsCheck = s.needsCheck, missing = s.missing, gtCopiedFrom = s.gtCopiedFrom, village = s.village.ifEmpty { l.village },
            serverGcn = s.pages.count { it.kind == "GCN" },
            wantComplete = if (s.open) l.wantComplete else false)

        private fun kotlinx.serialization.json.JsonObject.int(k: String) =
            (this[k] as? kotlinx.serialization.json.JsonPrimitive)?.content?.toIntOrNull()
    }
}
