package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.BatchStore
import com.stephhoang.smartdoc.core.SwiftJson
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import java.io.File
import java.util.UUID

/**
 * Ghép nối với máy chủ trung tâm Bá Nin và liên kết hồ sơ trên máy ↔ hồ sơ trên máy chủ, lưu riêng ở `<gốc>/BaNin/` (không ghi vào
 * `manifest.json` để lô giữ đúng định dạng của lõi Swift). Ghi qua file tạm + đổi tên như kho lô. Ghép nối cũ của máy chủ tiếp nhận
 * 8510 (đã bỏ; file không có `"central": true`) đọc ra như chưa ghép.
 */
class BaNinStore(private val dir: File) {
    data class Settings(
        val baseUrl: String? = null,
        /** Tên điện thoại đã gửi lúc ghép nối (hiện ở trang Tiếp nhận). */
        val deviceName: String = "",
        /** Tên địa bàn máy chủ đang làm (chỉ để hiện). */
        val area: String = "",
        val village: String? = null,
        /** Tự gửi hồ sơ mới chụp về máy chủ — mặc định bật (19/11/2026, người dùng: "hồ sơ scan thì lưu ở máy, có mạng thì upload
         *  lên"); tắt được ở Cài đặt → Tài khoản. */
        val autoSend: Boolean = true,
        /** Phiên của máy chủ trung tâm (`Authorization: Bearer`). */
        val token: String? = null,
        /** Địa bàn trên máy chủ trung tâm (id). */
        val areaId: Long? = null,
        /** Thiết bị máy chủ trung tâm đã cấp (ghép lại thì dùng lại). */
        val deviceId: Long? = null,
        /** Gmail của phiên (đăng nhập Google hay người tạo mã ghép), '' khi máy chủ không báo. */
        val email: String = "",
    ) {
        val paired get() = baseUrl != null && token != null && areaId != null
    }

    data class Link(
        val caseId: UUID,
        val batchId: UUID,
        val village: String,
        val serverId: String? = null,
        val rev: Int = 0,
        val state: String = "",
        val stateName: String = "",
        val code: String? = null,
        val suggestedCode: String? = null,
        val needsCheck: Boolean = false,
        val missing: String = "",
        val pages: Map<UUID, BaNinProtocol.SentPage> = emptyMap(),
        /** Lời nhắc chụp lại máy chủ trả cho từng trang. */
        val warnings: Map<UUID, List<String>> = emptyMap(),
        val sentCode: String? = null,
        val wantComplete: Boolean = false,
        val gtCopiedFrom: String? = null,
        /** Số trang GCN máy chủ đang có (hồ sơ bổ sung có bìa do máy khác chụp). */
        val serverGcn: Int = 0,
        /** Lỗi gần nhất không tự thử lại được (4xx); null khi ổn. */
        val error: String? = null,
    ) {
        val completed get() = state in setOf("cho_chuyen", "trung", "loi_chuyen", "da_chuyen")
        val cancelled get() = state == "huy"
    }

    companion object {
        /** Đánh dấu file ghép nối ghi từ bản có Tự gửi bật sẵn: file cũ hơn (Tự gửi tắt sẵn) đọc ra Tự gửi bật — bật một lần khi lên
         *  bản này; tắt lại sau đó thì giữ tắt. */
        private const val AUTO_SEND_ON_BY_DEFAULT = "autoSendOnByDefault"
    }

    private val settingsFile = File(dir, "ghep_noi.json")
    private val linksFile = File(dir, "lien_ket.json")

    init { dir.mkdirs() }

    @Synchronized fun settings(): Settings = runCatching {
        val o = Json.parseToJsonElement(settingsFile.readText()).jsonObject
        if (o.b("central") != true) return@runCatching Settings()
        Settings(BaNinProtocol.currentServer(o.s("baseUrl")), o.s("deviceName") ?: "", o.s("area") ?: "", o.s("village"),
            if (o.b(AUTO_SEND_ON_BY_DEFAULT) == true) o.b("autoSend") ?: true else true, o.s("token"), o.s("areaId")?.toLongOrNull(), o.s("deviceId")?.toLongOrNull(), o.s("email") ?: "")
    }.getOrDefault(Settings())

    @Synchronized fun save(s: Settings) {
        val o = JsonObject(listOfNotNull(
            s.baseUrl?.let { "baseUrl" to JsonPrimitive(it) }, "deviceName" to JsonPrimitive(s.deviceName), "area" to JsonPrimitive(s.area),
            s.village?.let { "village" to JsonPrimitive(it) }, "autoSend" to JsonPrimitive(s.autoSend),
            AUTO_SEND_ON_BY_DEFAULT to JsonPrimitive(true),
            "central" to JsonPrimitive(true), s.token?.let { "token" to JsonPrimitive(it) },
            s.areaId?.let { "areaId" to JsonPrimitive(it.toString()) }, s.deviceId?.let { "deviceId" to JsonPrimitive(it.toString()) },
            "email" to JsonPrimitive(s.email)).toMap())
        BatchStore.writeAtomically(settingsFile, SwiftJson.encode(o, pretty = true).toByteArray())
    }

    @Synchronized fun links(): Map<UUID, Link> = runCatching {
        Json.parseToJsonElement(linksFile.readText()).jsonArray.map { link(it.jsonObject) }.associateBy { it.caseId }
    }.getOrDefault(emptyMap())

    @Synchronized fun link(caseId: UUID): Link? = links()[caseId]

    @Synchronized fun put(l: Link) = write(links() + (l.caseId to l))

    @Synchronized fun update(caseId: UUID, change: (Link) -> Link): Link? {
        val all = links()
        val l = all[caseId] ?: return null
        val n = change(l)
        write(all + (caseId to n))
        return n
    }

    @Synchronized fun remove(caseId: UUID) = write(links() - caseId)

    private fun write(all: Map<UUID, Link>) {
        val arr = JsonArray(all.values.sortedBy { it.caseId.toString() }.map(::json))
        BatchStore.writeAtomically(linksFile, SwiftJson.encode(arr, pretty = true).toByteArray())
    }

    private fun JsonObject.s(k: String) = (this[k] as? JsonPrimitive)?.contentOrNull
    private fun JsonObject.b(k: String) = (this[k] as? JsonPrimitive)?.booleanOrNull
    private fun JsonObject.i(k: String) = (this[k] as? JsonPrimitive)?.intOrNull

    private fun json(l: Link) = JsonObject(listOfNotNull(
        "caseId" to JsonPrimitive(l.caseId.toString()), "batchId" to JsonPrimitive(l.batchId.toString()), "village" to JsonPrimitive(l.village),
        l.serverId?.let { "serverId" to JsonPrimitive(it) }, "rev" to JsonPrimitive(l.rev), "state" to JsonPrimitive(l.state),
        "stateName" to JsonPrimitive(l.stateName), l.code?.let { "code" to JsonPrimitive(it) },
        l.suggestedCode?.let { "suggestedCode" to JsonPrimitive(it) }, "needsCheck" to JsonPrimitive(l.needsCheck),
        "missing" to JsonPrimitive(l.missing),
        "pages" to JsonObject(l.pages.entries.associate { (k, v) ->
            k.toString() to JsonObject(mapOf("serverId" to JsonPrimitive(v.serverId), "signature" to JsonPrimitive(v.signature)))
        }),
        "warnings" to JsonObject(l.warnings.entries.associate { (k, v) -> k.toString() to JsonArray(v.map(::JsonPrimitive)) }),
        l.sentCode?.let { "sentCode" to JsonPrimitive(it) }, "wantComplete" to JsonPrimitive(l.wantComplete),
        l.gtCopiedFrom?.let { "gtCopiedFrom" to JsonPrimitive(it) }, "serverGcn" to JsonPrimitive(l.serverGcn), l.error?.let { "error" to JsonPrimitive(it) },
    ).toMap())

    private fun link(o: JsonObject) = Link(
        caseId = UUID.fromString(o.s("caseId")), batchId = UUID.fromString(o.s("batchId")), village = o.s("village") ?: "",
        serverId = o.s("serverId"), rev = o.i("rev") ?: 0, state = o.s("state") ?: "", stateName = o.s("stateName") ?: "",
        code = o.s("code"), suggestedCode = o.s("suggestedCode"), needsCheck = o.b("needsCheck") ?: false, missing = o.s("missing") ?: "",
        pages = (o["pages"] as? JsonObject)?.entries?.associate { (k, v) ->
            val p = v.jsonObject
            UUID.fromString(k) to BaNinProtocol.SentPage(p.s("serverId") ?: "", p.s("signature") ?: "")
        } ?: emptyMap(),
        warnings = (o["warnings"] as? JsonObject)?.entries?.associate { (k, v) ->
            UUID.fromString(k) to v.jsonArray.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
        } ?: emptyMap(),
        sentCode = o.s("sentCode"), wantComplete = o.b("wantComplete") ?: false, gtCopiedFrom = o.s("gtCopiedFrom"), serverGcn = o.i("serverGcn") ?: 0, error = o.s("error"),
    )
}
