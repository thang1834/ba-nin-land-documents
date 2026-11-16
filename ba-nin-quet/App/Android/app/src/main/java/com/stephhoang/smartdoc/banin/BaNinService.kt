package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.media.Images
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.File
import java.util.UUID

/**
 * Phần Android của việc gửi lên máy chủ trung tâm Bá Nin: giữ ghép nối, chạy hàng gửi ở nền (mỗi lần lô đổi, và định kỳ khi còn việc),
 * lùi dần khi mất mạng, dừng khi phải ghép nối lại. Mọi lệnh mạng chạy trên Dispatchers.IO.
 */
class BaNinService(root: File, private val batches: BatchStore, private val scope: CoroutineScope) {
    val store = BaNinStore(root)
    private val sync = BaNinSync(store, batches) { batchId, page ->
        val f = batches.pageFile(batchId, page.file)
        if (!f.exists()) null else if (page.rotation % 360 == 0) f.readBytes()
        else Images.decodeFile(f, 4000)?.let { Images.jpeg(Images.rotate(it, page.rotation), 90) }
    }

    data class Ui(
        val settings: BaNinStore.Settings = BaNinStore.Settings(),
        val links: Map<UUID, BaNinStore.Link> = emptyMap(),
        /** Dòng trạng thái của hàng gửi: rỗng khi không có gì đáng nói. */
        val status: String = "",
        val busy: Boolean = false,
    )

    private val _ui = MutableStateFlow(Ui(store.settings(), store.links()))
    val ui: StateFlow<Ui> = _ui.asStateFlow()
    private val kicks = Channel<Unit>(Channel.CONFLATED)

    /** Máy chủ trung tâm (Internet, theo địa bàn). */
    fun central(s: BaNinStore.Settings = store.settings()): TrungTamClient {
        if (s.token == null || s.areaId == null || s.baseUrl == null)
            throw BaNinError(401, "Chưa ghép nối máy chủ trung tâm — quét mã QR ở trang Tiếp nhận của app máy tính")
        return TrungTamClient(s.baseUrl, s.token, s.areaId)
    }

    private fun publish(status: String? = null, busy: Boolean? = null) {
        _ui.value = _ui.value.copy(settings = store.settings(), links = store.links(), status = status ?: _ui.value.status,
            busy = busy ?: _ui.value.busy)
    }

    /** Báo có thay đổi: hàng gửi chạy ngay khi rảnh. */
    fun kick() { kicks.trySend(Unit); publish() }

    fun start() {
        kicks.trySend(Unit)          // mở app: gửi tiếp phần còn dở ngay
        scope.launch(Dispatchers.IO) {
            var wait = 0L
            while (true) {
                withTimeoutOrNull(if (wait > 0) wait else 60_000L) { kicks.receive() }
                val s = store.settings()
                if (!s.paired || store.links().values.none { !it.cancelled }) { wait = 0; publish(""); continue }
                val pending = store.links().keys.sumOf { sync.pending(it) }
                if (pending == 0) { wait = 0; publish(""); continue }
                publish("Đang gửi $pending việc về máy chủ…", busy = true)
                val outcome = runCatching { sync.runAll(central(s)) }.getOrElse { BaNinSync.Outcome.NETWORK }
                when (outcome) {
                    BaNinSync.Outcome.DONE -> { wait = 0; publish("", busy = false) }
                    BaNinSync.Outcome.NETWORK -> {
                        wait = (if (wait == 0L) 5_000L else wait * 2).coerceAtMost(60_000L)
                        publish("Chưa gửi được (mất kết nối máy chủ) — tự thử lại sau ${wait / 1000} giây", busy = false)
                    }
                    BaNinSync.Outcome.NEEDS_PAIRING -> {
                        wait = 0
                        store.save(store.settings().copy(token = null))
                        publish("Máy chủ yêu cầu ghép nối lại — quét mã QR mới ở trang Tiếp nhận", busy = false)
                    }
                }
            }
        }
    }

    // ---- ghép nối

    data class Paired(val area: String, val villages: List<String>)

    /**
     * Ghép với máy chủ trung tâm bằng mã một lần (mã QR trang Tiếp nhận / Nhập đơn của app máy tính khi Nơi làm = Máy chủ trung tâm):
     * điện thoại nhận phiên của chính người tạo mã, địa bàn theo mã. Đổi sang máy chủ khác thì bỏ liên kết hồ sơ đã gửi lên máy chủ cũ
     * (id hồ sơ không dùng được ở máy mới); hồ sơ chưa gửi vẫn gửi lên máy mới. `address`: liên kết `https://<máy chủ>/?ghep=<mã>`.
     */
    suspend fun pair(address: String, deviceName: String): Paired = withContext(Dispatchers.IO) {
        val link = BaNinProtocol.centralLink(address)
            ?: throw BaNinError(400, "Không phải liên kết ghép của máy chủ trung tâm — quét mã QR ở trang Tiếp nhận / Nhập đơn của app máy tính")
        val old = store.settings()
        val name = deviceName.trim().ifEmpty { "Điện thoại Android" }
        val same = old.baseUrl == link.baseUrl
        val s = TrungTamClient.pairWithCode(link.baseUrl, link.code, name, old.deviceId.takeIf { same })
        val area = s.areaId ?: throw BaNinError(400, "Mã ghép không kèm địa bàn — chọn địa bàn trên app máy tính rồi tạo mã mới")
        val c = TrungTamClient(link.baseUrl, s.token, area)
        val villages = runCatching { c.villages() }.getOrDefault(emptyList())
        val areaName = c.areaName()
        if (old.baseUrl != link.baseUrl || old.areaId != area)
            for (l in store.links().values) if (l.serverId != null) store.remove(l.caseId)
        store.save(BaNinStore.Settings(link.baseUrl, name, areaName, old.village?.takeIf { it in villages } ?: villages.firstOrNull(),
            old.autoSend, token = s.token, areaId = area, deviceId = s.deviceId))
        kick()
        Paired(areaName, villages)
    }

    fun unpair() { store.save(BaNinStore.Settings()); publish("") }

    fun setVillage(v: String) { store.save(store.settings().copy(village = v)); publish() }
    fun setAutoSend(on: Boolean) { store.save(store.settings().copy(autoSend = on)); kick() }

    suspend fun villages(): List<String> = withContext(Dispatchers.IO) { central().villages() }

    /** Cấu hình địa bàn của máy chủ đang ghép — thay bản đóng trong APK cho địa bàn đó. */
    suspend fun areaConfig(): String = withContext(Dispatchers.IO) { central().areaConfig() }

    // ---- hồ sơ

    /** Hồ sơ mới chụp khi đang bật tự gửi: liên kết với thôn đang chọn. */
    fun autoLink(batchId: UUID, caseId: UUID) {
        val s = store.settings()
        if (s.paired && s.autoSend && s.village != null) { sync.link(batchId, caseId, s.village); kick() }
    }

    fun link(batchId: UUID, caseId: UUID, village: String) { sync.link(batchId, caseId, village); kick() }

    fun pending(caseId: UUID) = sync.pending(caseId)

    fun requestComplete(caseId: UUID) { store.update(caseId) { it.copy(wantComplete = true, error = null) }; kick() }

    /** Lệnh cần `rev`: máy chủ có thể vừa tăng rev (đọc mã ở nền) — báo rev cũ (409) thì đọc lại hồ sơ rồi thử một lần nữa. */
    private fun <T> withFreshRev(c: TrungTamClient, caseId: UUID, call: (BaNinStore.Link) -> T): T {
        val l = store.link(caseId) ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ")
        return try {
            call(l)
        } catch (e: BaNinError) {
            if (e.status != 409 || l.serverId == null) throw e
            call(store.update(caseId) { BaNinSync.refreshed(it, c.case(l.serverId)) }!!)
        }
    }

    suspend fun reopen(caseId: UUID) = withContext(Dispatchers.IO) {
        val c = central()
        val s = withFreshRev(c, caseId) { c.reopen(it.serverId ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ"), it.rev) }
        store.update(caseId) { BaNinSync.refreshed(it, s).copy(error = null) }
        kick()
    }

    suspend fun gtSources(caseId: UUID) = withContext(Dispatchers.IO) {
        val id = store.link(caseId)?.serverId ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ")
        central().gtSources(id)
    }

    suspend fun useGt(caseId: UUID, sourceId: String) = withContext(Dispatchers.IO) {
        val c = central()
        val s = withFreshRev(c, caseId) { c.useGt(it.serverId ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ"), sourceId, it.rev) }
        store.update(caseId) { BaNinSync.refreshed(it, s) }
        publish()
    }

    suspend fun supplementList() = withContext(Dispatchers.IO) { central().supplementList() }

    /** Chụp bổ sung một hồ sơ đã Hoàn tất (của máy nào cũng được): mở lại trên máy chủ, gắn với hồ sơ mới trên máy. */
    suspend fun startSupplement(other: BaNinProtocol.Other, batchId: UUID, case: CaseRecord) = withContext(Dispatchers.IO) {
        val c = central()
        val current = c.case(other.id)
        val s = if (current.open) current else c.reopen(other.id, current.rev)
        store.put(BaNinSync.refreshed(BaNinStore.Link(case.id, batchId, s.village), s))
        kick()
    }

    // ---- đơn trên máy tính

    suspend fun formSession() = withContext(Dispatchers.IO) { central().formSession() }
    suspend fun formPhoto(formId: String, type: String, bytes: ByteArray, png: Boolean) =
        withContext(Dispatchers.IO) { central().formPhoto(formId, type, bytes, png) }
    suspend fun lateSignList() = withContext(Dispatchers.IO) { central().lateSignList() }
    suspend fun lateSign(id: String, png: ByteArray) = withContext(Dispatchers.IO) { central().lateSign(id, png) }

    // ---- chế độ tripod

    /** Vòng tripod với một client riêng (thoát màn thì cắt được lượt hỏi lệnh đang chờ mà không đụng hàng gửi). */
    fun tripod() = TrungTamTripod(central())

    /** Thoát màn tripod: chạy ở nền của app (màn đã đóng thì phạm vi của màn không còn). */
    fun tripodOff(t: TrungTamTripod) { scope.launch(Dispatchers.IO) { t.off() } }
}
