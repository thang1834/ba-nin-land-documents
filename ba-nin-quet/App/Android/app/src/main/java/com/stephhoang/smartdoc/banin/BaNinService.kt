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
            throw BaNinError(401, "Chưa đăng nhập máy chủ trung tâm — Cài đặt → Tài khoản → Đăng nhập")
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
                    BaNinSync.Outcome.NEEDS_PAIRING -> { wait = 0; sessionExpired() }
                }
            }
        }
    }

    /** Máy chủ báo phiên hết hạn (401): bỏ phiên, nhắc đăng nhập lại (hàng gửi hồ sơ và hàng gửi đơn cùng dùng). */
    fun sessionExpired() {
        store.save(store.settings().copy(token = null))
        publish("Máy chủ yêu cầu đăng nhập lại — Cài đặt → Tài khoản → Đăng nhập lại", busy = false)
    }

    // ---- ghép nối

    data class Paired(val area: String, val villages: List<String>)

    companion object {
        /** Địa chỉ máy chủ gõ tay → `https://host[:cổng]` (bỏ `/` cuối, thêm https khi thiếu); không phải địa chỉ máy chủ → null. */
        fun normalizeServer(raw: String): String? {
            var t = raw.trim().trimEnd('/')
            if (t.isEmpty()) return null
            if (!t.contains("://")) t = "https://$t"
            val u = runCatching { java.net.URI(t) }.getOrNull() ?: return null
            val scheme = u.scheme?.lowercase()?.takeIf { it == "https" || it == "http" } ?: return null
            val host = u.host?.takeIf { it.matches(Regex("""[A-Za-z0-9.\-]+""")) } ?: return null
            if (!u.rawPath.isNullOrEmpty() || u.rawQuery != null) return null
            return BaNinProtocol.currentServer("$scheme://$host" + (if (u.port > 0) ":${u.port}" else ""))
        }
    }

    /**
     * Ghép với máy chủ trung tâm bằng mã một lần (mã QR trang Tiếp nhận / Nhập đơn của app máy tính khi Nơi làm = Máy chủ trung tâm) —
     * đường dự phòng của đăng nhập Google: điện thoại nhận phiên của chính người tạo mã, địa bàn theo mã. `address`: liên kết
     * `https://<máy chủ>/?ghep=<mã>`.
     */
    suspend fun pair(address: String, deviceName: String): Paired = withContext(Dispatchers.IO) {
        val link = BaNinProtocol.centralLink(address)
            ?: throw BaNinError(400, "Không phải liên kết ghép của máy chủ trung tâm — quét mã QR ở trang Tiếp nhận / Nhập đơn của app máy tính")
        val old = store.settings()
        val name = deviceName.trim().ifEmpty { "Điện thoại Android" }
        val s = TrungTamClient.pairWithCode(link.baseUrl, link.code, name, old.deviceId.takeIf { old.baseUrl == link.baseUrl })
        val area = s.areaId ?: throw BaNinError(400, "Mã ghép không kèm địa bàn — chọn địa bàn trên app máy tính rồi tạo mã mới")
        finishPairing(link.baseUrl, s, area, name)
    }

    /** Phiên vừa đăng nhập Google, chờ chọn địa bàn (`areas` có ít nhất một). */
    data class GoogleLogin(val baseUrl: String, val session: TrungTamClient.Companion.Session, val deviceName: String,
                           val areas: List<TrungTamClient.Companion.Area>)

    /**
     * Đăng nhập máy chủ trung tâm bằng ID token Google rồi đọc các địa bàn Gmail đó được làm; chưa được cấp địa bàn nào → lỗi. Chưa
     * lưu gì: chọn địa bàn bằng [useGoogleLogin]. `server`: địa chỉ máy chủ (mặc định của bản dựng, sửa được trên màn đăng nhập).
     */
    suspend fun signInWithGoogle(server: String, idToken: String, deviceName: String): GoogleLogin = withContext(Dispatchers.IO) {
        val base = normalizeServer(server) ?: throw BaNinError(400, "Địa chỉ máy chủ không đúng — ví dụ https://app.banin.id.vn")
        val old = store.settings()
        val name = deviceName.trim().ifEmpty { "Điện thoại Android" }
        val s = TrungTamClient.signInWithGoogle(base, idToken, name, old.deviceId.takeIf { old.baseUrl == base })
        val areas = TrungTamClient.areas(base, s.token)
        if (areas.isEmpty()) throw BaNinError(403, "Gmail chưa được cấp địa bàn nào — nhờ quản trị cấp", code = "chua_co_dia_ban")
        GoogleLogin(base, s, name, areas)
    }

    suspend fun useGoogleLogin(g: GoogleLogin, area: TrungTamClient.Companion.Area): Paired = withContext(Dispatchers.IO) {
        finishPairing(g.baseUrl, g.session, area.id, g.deviceName, area.commune)
    }

    /** Địa bàn phiên đang dùng được làm (đổi địa bàn ở Cài đặt). */
    suspend fun areas(): List<TrungTamClient.Companion.Area> = withContext(Dispatchers.IO) {
        val s = store.settings()
        if (s.baseUrl == null || s.token == null) throw BaNinError(401, "Chưa ghép nối máy chủ trung tâm")
        TrungTamClient.areas(s.baseUrl, s.token)
    }

    /** Đổi địa bàn, giữ phiên: như ghép lại sang địa bàn đó (bỏ liên kết hồ sơ đã gửi lên địa bàn cũ). */
    suspend fun switchArea(area: TrungTamClient.Companion.Area): Paired = withContext(Dispatchers.IO) {
        val s = store.settings()
        if (s.baseUrl == null || s.token == null) throw BaNinError(401, "Chưa ghép nối máy chủ trung tâm")
        finishPairing(s.baseUrl, TrungTamClient.Companion.Session(s.token, area.id, s.deviceId, s.email), area.id, s.deviceName, area.commune)
    }

    /**
     * Lưu phiên vừa có (mã ghép / Google / đổi địa bàn). Đổi sang máy chủ hay địa bàn khác thì bỏ liên kết hồ sơ đã gửi lên chỗ cũ (id
     * hồ sơ không dùng được ở chỗ mới); hồ sơ chưa gửi vẫn gửi lên chỗ mới.
     */
    private fun finishPairing(baseUrl: String, s: TrungTamClient.Companion.Session, area: Long, name: String, knownAreaName: String? = null): Paired {
        val old = store.settings()
        val c = TrungTamClient(baseUrl, s.token, area)
        val villages = runCatching { c.villages() }.getOrDefault(emptyList())
        val areaName = knownAreaName ?: c.areaName()
        if (old.baseUrl != baseUrl || old.areaId != area)
            for (l in store.links().values) if (l.serverId != null) store.remove(l.caseId)
        store.save(BaNinStore.Settings(baseUrl, name, areaName, old.village?.takeIf { it in villages } ?: villages.firstOrNull(),
            old.autoSend, token = s.token, areaId = area, deviceId = s.deviceId, email = s.email))
        kick()
        return Paired(areaName, villages)
    }

    /** Đăng xuất: bỏ ghép nối trên máy, báo máy chủ kết thúc phiên ở nền (mất mạng thì thôi — quản trị thu hồi thiết bị được). */
    fun unpair() {
        val c = runCatching { central() }.getOrNull()
        store.save(BaNinStore.Settings()); publish("")
        if (c != null) scope.launch(Dispatchers.IO) { runCatching { c.signOut() } }
    }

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

    /** Đổi thôn của hồ sơ quét (ô Thôn ở thẻ Bá Nin, như ô Thôn của đơn): chưa lên máy chủ → đổi trên máy, lần gửi tạo hồ sơ ở thôn
     *  mới; đã lên → máy chủ đổi thôn (hồ sơ đã chuyển thì máy chủ báo lỗi). */
    suspend fun setCaseVillage(caseId: UUID, village: String) = withContext(Dispatchers.IO) {
        val l = store.link(caseId) ?: throw BaNinError(400, "Hồ sơ chưa gửi lên máy chủ")
        if (l.serverId == null) {
            store.update(caseId) { it.copy(village = village) }
        } else {
            val c = central()
            val s = withFreshRev(c, caseId) { c.setVillage(it.serverId!!, village, it.rev) }
            store.update(caseId) { BaNinSync.refreshed(it, s).copy(error = null) }
        }
        publish()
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
