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
 * Phần Android của việc gửi về máy chủ Bá Nin: giữ ghép nối, chạy hàng gửi ở nền (mỗi lần lô đổi, và định kỳ khi còn việc),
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

    /** Máy chủ tiếp nhận 8510 (trong Wi-Fi). */
    fun client(s: BaNinStore.Settings = store.settings()): BaNinClient {
        if (s.central) throw BaNinError(400, "Máy chủ trung tâm chưa có việc này — làm trên trang Tiếp nhận / Nhập đơn của app máy tính")
        return BaNinClient(s.baseUrl ?: error("Chưa ghép nối máy chủ Bá Nin"), s.caPem, s.cookie)
    }

    /** Việc cả hai máy chủ đều có (GT của hồ sơ khác, chụp bổ sung, đơn đang mở, ký bù): đi theo máy chủ đang ghép. */
    private fun <T> either(onCentral: (TrungTamClient) -> T, onLocal: (BaNinClient) -> T): T {
        val s = store.settings()
        return if (s.central) onCentral(central(s)) else onLocal(client(s))
    }

    /** Máy chủ trung tâm (Internet, theo địa bàn). */
    fun central(s: BaNinStore.Settings = store.settings()): TrungTamClient {
        if (!s.central || s.token == null || s.areaId == null || s.baseUrl == null)
            throw BaNinError(401, "Chưa ghép nối máy chủ trung tâm — quét mã QR ở trang Tiếp nhận của app máy tính")
        return TrungTamClient(s.baseUrl, s.token, s.areaId)
    }

    /** Hàng gửi hồ sơ: máy chủ đang ghép nối, 8510 hay trung tâm. */
    fun api(s: BaNinStore.Settings = store.settings()): BaNinApi = if (s.central) central(s) else client(s)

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
                val outcome = runCatching { sync.runAll(api(s)) }.getOrElse { BaNinSync.Outcome.NETWORK }
                when (outcome) {
                    BaNinSync.Outcome.DONE -> { wait = 0; publish("", busy = false) }
                    BaNinSync.Outcome.NETWORK -> {
                        wait = (if (wait == 0L) 5_000L else wait * 2).coerceAtMost(60_000L)
                        publish("Chưa gửi được (mất kết nối máy chủ) — tự thử lại sau ${wait / 1000} giây", busy = false)
                    }
                    BaNinSync.Outcome.NEEDS_PAIRING -> {
                        wait = 0
                        store.save(store.settings().copy(cookie = null, token = null))
                        publish("Máy chủ yêu cầu ghép nối lại — quét mã QR mới ở trang Tiếp nhận", busy = false)
                    }
                }
            }
        }
    }

    // ---- ghép nối

    data class Paired(val area: String, val villages: List<String>, val fingerprint: String?)

    /**
     * Ghép nối từ mã QR / địa chỉ gõ tay + PIN. Tải CA của máy chủ (HTTPS) và kiểm vân tay TRƯỚC khi gửi PIN: `fingerprint` là
     * vân tay từ mã QR đã quét (`fp=`) hoặc vân tay người dùng vừa xác nhận; địa chỉ dán nguyên liên kết có `fp=` thì lấy từ đó.
     * Chưa có vân tay nào → ném `BaNinUnverifiedCa` để màn hình hỏi người dùng. Rồi ghép, đọc danh sách thôn.
     */
    suspend fun pair(address: String, pin: String, deviceName: String, fingerprint: String? = null): Paired = withContext(Dispatchers.IO) {
        BaNinProtocol.centralLink(address)?.let { return@withContext pairCentral(it, deviceName) }
        val p = BaNinProtocol.parsePairing(address) ?: throw BaNinError(400, "Địa chỉ máy chủ không đúng — ví dụ 192.168.1.9:8510")
        val usePin = pin.trim().ifEmpty { p.pin ?: "" }
        if (!usePin.matches(Regex("""\d{4,6}"""))) throw BaNinError(400, "Nhập PIN 4 số đang hiện trên trang Tiếp nhận của máy chủ")
        val ca = BaNinClient.verifiedCa(p.baseUrl, p.fingerprint ?: fingerprint)
        val c = BaNinClient(p.baseUrl, ca, null)
        val name = c.pair(usePin, deviceName.trim().ifEmpty { "Điện thoại Android" })
        val me = runCatching { c.me() }.getOrNull()
        val area = (me?.get("ten") as? kotlinx.serialization.json.JsonPrimitive)?.content ?: ""
        val villages = runCatching { c.villages() }.getOrDefault(emptyList())
        val old = store.settings()
        store.save(BaNinStore.Settings(p.baseUrl, ca, c.cookie, name, area,
            old.village?.takeIf { it in villages } ?: villages.firstOrNull(), old.autoSend))
        kick()
        Paired(area, villages, ca?.let(BaNinClient::fingerprint))
    }

    /**
     * Ghép với máy chủ trung tâm bằng mã một lần (mã QR trang Tiếp nhận / Nhập đơn của app máy tính khi Nơi làm = Máy chủ trung tâm):
     * điện thoại nhận phiên của chính người tạo mã, địa bàn theo mã. Đổi sang máy chủ khác thì bỏ liên kết hồ sơ đã gửi lên máy chủ cũ
     * (id hồ sơ không dùng được ở máy mới); hồ sơ chưa gửi vẫn gửi lên máy mới.
     */
    private fun pairCentral(link: BaNinProtocol.CentralLink, deviceName: String): Paired {
        val old = store.settings()
        val name = deviceName.trim().ifEmpty { "Điện thoại Android" }
        val same = old.central && old.baseUrl == link.baseUrl
        val s = TrungTamClient.pairWithCode(link.baseUrl, link.code, name, old.deviceId.takeIf { same })
        val area = s.areaId ?: throw BaNinError(400, "Mã ghép không kèm địa bàn — chọn địa bàn trên app máy tính rồi tạo mã mới")
        val c = TrungTamClient(link.baseUrl, s.token, area)
        val villages = runCatching { c.villages() }.getOrDefault(emptyList())
        val areaName = c.areaName()
        if (old.baseUrl != link.baseUrl || old.areaId != area)
            for (l in store.links().values) if (l.serverId != null) store.remove(l.caseId)
        store.save(BaNinStore.Settings(link.baseUrl, null, null, name, areaName, old.village?.takeIf { it in villages } ?: villages.firstOrNull(),
            old.autoSend, central = true, token = s.token, areaId = area, deviceId = s.deviceId))
        kick()
        return Paired(areaName, villages, null)
    }

    fun unpair() { store.save(BaNinStore.Settings()); publish("") }

    fun setVillage(v: String) { store.save(store.settings().copy(village = v)); publish() }
    fun setAutoSend(on: Boolean) { store.save(store.settings().copy(autoSend = on)); kick() }

    suspend fun villages(): List<String> = withContext(Dispatchers.IO) {
        val s = store.settings()
        if (s.central) central(s).villages() else client(s).villages()
    }

    /** Cấu hình địa bàn của máy chủ đang ghép (8510 hay trung tâm) — thay bản đóng trong APK cho địa bàn đó. */
    suspend fun areaConfig(): String = withContext(Dispatchers.IO) {
        val s = store.settings()
        if (s.central) central(s).areaConfig() else client(s).areaConfig()
    }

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
    private fun <T> withFreshRev(c: BaNinApi, caseId: UUID, call: (BaNinStore.Link) -> T): T {
        val l = store.link(caseId) ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ")
        return try {
            call(l)
        } catch (e: BaNinError) {
            if (e.status != 409 || l.serverId == null) throw e
            call(store.update(caseId) { BaNinSync.refreshed(it, c.case(l.serverId)) }!!)
        }
    }

    suspend fun reopen(caseId: UUID) = withContext(Dispatchers.IO) {
        val st = store.settings()
        val c: BaNinApi = api(st)
        val s = withFreshRev(c, caseId) {
            val id = it.serverId ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ")
            if (c is TrungTamClient) c.reopen(id, it.rev) else (c as BaNinClient).reopen(id, it.rev)
        }
        store.update(caseId) { BaNinSync.refreshed(it, s).copy(error = null) }
        kick()
    }

    suspend fun gtSources(caseId: UUID) = withContext(Dispatchers.IO) {
        val id = store.link(caseId)?.serverId ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ")
        either({ it.gtSources(id) }, { it.gtSources(id) })
    }

    suspend fun useGt(caseId: UUID, sourceId: String) = withContext(Dispatchers.IO) {
        val c = api()
        val s = withFreshRev(c, caseId) {
            val id = it.serverId ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ")
            if (c is TrungTamClient) c.useGt(id, sourceId, it.rev) else (c as BaNinClient).useGt(id, sourceId, it.rev)
        }
        store.update(caseId) { BaNinSync.refreshed(it, s) }
        publish()
    }

    suspend fun supplementList() = withContext(Dispatchers.IO) { either({ it.supplementList() }, { it.supplementList() }) }

    /** Chụp bổ sung một hồ sơ đã Hoàn tất (của máy nào cũng được): mở lại trên máy chủ, gắn với hồ sơ mới trên máy. */
    suspend fun startSupplement(other: BaNinProtocol.Other, batchId: UUID, case: CaseRecord) = withContext(Dispatchers.IO) {
        val c = api()
        val current = c.case(other.id)
        val s = if (current.open) current
            else if (c is TrungTamClient) c.reopen(other.id, current.rev) else (c as BaNinClient).reopen(other.id, current.rev)
        store.put(BaNinSync.refreshed(BaNinStore.Link(case.id, batchId, s.village), s))
        kick()
    }

    // ---- đơn trên máy tính

    suspend fun formSession() = withContext(Dispatchers.IO) { either({ it.formSession() }, { it.formSession() }) }
    suspend fun formPhoto(formId: String, type: String, bytes: ByteArray, png: Boolean) =
        withContext(Dispatchers.IO) { either({ it.formPhoto(formId, type, bytes, png) }, { it.formPhoto(formId, type, bytes, png) }) }
    suspend fun lateSignList() = withContext(Dispatchers.IO) { either({ it.lateSignList() }, { it.lateSignList() }) }
    suspend fun lateSign(id: String, png: ByteArray) = withContext(Dispatchers.IO) { either({ it.lateSign(id, png) }, { it.lateSign(id, png) }) }
}
