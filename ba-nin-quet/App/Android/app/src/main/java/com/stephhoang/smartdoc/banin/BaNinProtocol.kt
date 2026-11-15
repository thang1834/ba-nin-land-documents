package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.PageRecord
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.net.URI
import java.security.MessageDigest
import java.util.UUID

/**
 * Giao thức với máy chủ tiếp nhận hồ sơ của Bá Nin (`scripts/may_chu/ung_dung.py`, bản 1.5, cổng 8510): phần thuần, không
 * mạng — đọc mã QR ghép nối, đọc JSON trả về, và tính việc cần gửi cho một hồ sơ trên máy (lưu lô trước, gửi từng trang sau).
 */
object BaNinProtocol {
    /** Header bắt buộc với mọi lệnh không phải GET (máy chủ chặn 403 nếu thiếu). */
    const val HEADER = "X-GTDD"
    const val COOKIE = "gtdd_tb"
    const val DEFAULT_PORT = 8510

    /**
     * Mã QR của trang Tiếp nhận: `https://<ip>:8510/?pin=<PIN>&fp=<vân tay CA>` (trang Nhập đơn thêm `&don=1`). `fingerprint` là
     * vân tay SHA-256 của CA máy chủ (64 chữ số hex thường) — null khi địa chỉ gõ tay / máy chủ bản cũ không kèm `fp`.
     */
    data class Pairing(val baseUrl: String, val pin: String?, val forForm: Boolean, val fingerprint: String? = null)

    /** Vân tay SHA-256 về một dạng để so: bỏ `:` và khoảng trắng, chữ thường; không đủ 64 chữ số hex → null. */
    fun fingerprintKey(raw: String?): String? =
        raw?.filterNot { it == ':' || it.isWhitespace() }?.lowercase()?.takeIf { it.matches(Regex("[0-9a-f]{64}")) }

    fun sameFingerprint(a: String?, b: String?): Boolean = fingerprintKey(a).let { it != null && it == fingerprintKey(b) }

    /** Vân tay để người dùng so bằng mắt: 4 dòng, mỗi dòng 4 nhóm 4 chữ số (cùng chữ thường như đoạn `fp=` máy chủ hiện). */
    fun fingerprintLines(raw: String): String =
        (fingerprintKey(raw) ?: raw).chunked(16).joinToString("\n") { it.chunked(4).joinToString(" ") }

    /**
     * Đọc mã QR hay địa chỉ gõ tay. Nhận `https://192.168.1.9:8510/?pin=1234&fp=…`, `192.168.1.9:8510`, `192.168.1.9` (thêm https
     * và cổng 8510). Trả null khi không phải địa chỉ máy chủ (mã QR căn cước, chữ lạ).
     */
    /**
     * Mã QR quét bằng camera là mã ghép nối Bá Nin khi là liên kết `http(s)://…` có `pin=` (trang Tiếp nhận / Nhập đơn luôn kèm
     * PIN). Mã khác — QR căn cước, trang web bất kỳ — trả null để app báo "không phải mã của Bá Nin" thay vì đem PIN đi gửi.
     */
    fun pairingFromQr(raw: String): Pairing? {
        val t = raw.trim()
        if (!t.startsWith("http://", ignoreCase = true) && !t.startsWith("https://", ignoreCase = true)) return null
        return parsePairing(t)?.takeIf { it.pin != null }
    }

    fun parsePairing(raw: String): Pairing? {
        var text = raw.trim()
        if (text.isEmpty() || text.contains(' ') || text.contains('|')) return null
        if (!text.contains("://")) text = "https://$text"
        val uri = runCatching { URI(text) }.getOrNull() ?: return null
        val scheme = uri.scheme?.lowercase() ?: return null
        if (scheme != "http" && scheme != "https") return null
        val host = uri.host ?: return null
        if (!host.matches(Regex("""[A-Za-z0-9.\-]+"""))) return null
        val port = if (uri.port > 0) uri.port else DEFAULT_PORT
        val query = uri.rawQuery.orEmpty().split('&').mapNotNull { kv ->
            val i = kv.indexOf('=')
            if (i <= 0) null else kv.substring(0, i) to java.net.URLDecoder.decode(kv.substring(i + 1), "UTF-8")
        }.toMap()
        val pin = query["pin"]?.takeIf { it.matches(Regex("""\d{4,6}""")) }
        return Pairing("$scheme://$host:$port", pin, query["don"] == "1", fingerprintKey(query["fp"]))
    }

    /**
     * Liên kết ghép với MÁY CHỦ TRUNG TÂM (mã QR của trang Tiếp nhận / Nhập đơn khi Nơi làm = Máy chủ trung tâm):
     * `https://<máy chủ>/?ghep=<mã một lần>`. Không phải liên kết như vậy → null (để thử cách ghép máy chủ 8510).
     */
    data class CentralLink(val baseUrl: String, val code: String)

    fun centralLink(raw: String): CentralLink? {
        val t = raw.trim()
        if (!t.startsWith("http://", ignoreCase = true) && !t.startsWith("https://", ignoreCase = true)) return null
        val uri = runCatching { URI(t) }.getOrNull() ?: return null
        val host = uri.host?.takeIf { it.matches(Regex("""[A-Za-z0-9.\-]+""")) } ?: return null
        val code = uri.rawQuery.orEmpty().split('&').firstNotNullOfOrNull { kv ->
            kv.substringAfter("ghep=", "").takeIf { kv.startsWith("ghep=") }
        }?.takeIf { it.matches(Regex("""[A-Za-z0-9_\-]{20,100}""")) } ?: return null
        val port = if (uri.port > 0) ":${uri.port}" else ""
        return CentralLink("${uri.scheme.lowercase()}://$host$port", code)
    }

    // ---- JSON trả về

    data class Page(val id: String, val kind: String, val order: Int, val width: Int, val height: Int, val warnings: List<String>)

    data class Case(
        val id: String,
        val village: String,
        val code: String?,
        val suggestedCode: String?,
        val needsCheck: Boolean,
        val state: String,
        val stateName: String,
        val rev: Int,
        val reopened: Boolean,
        val missing: String,
        val pages: List<Page>,
        val gtCopiedFrom: String?,
    ) {
        /** Còn nhận trang: Đang chụp. */
        val open get() = state == "dang_chup"
        /** Đã Hoàn tất, chưa chuyển: mở lại được để chụp bổ sung. */
        val waiting get() = state in setOf("cho_chuyen", "trung", "loi_chuyen")
    }

    /** Hồ sơ của máy khác / của mình để chụp bổ sung hay lấy GT. */
    data class Other(val id: String, val code: String?, val village: String, val createdAt: String, val gtPages: Int,
                     val device: String, val mine: Boolean, val missing: String)

    data class FormSession(val id: String?, val rev: Int, val photos: Map<String, Pair<Boolean, List<String>>>, val idNumber: String,
                           val fullName: String)

    data class LateSign(val id: String, val name: String, val code: String, val village: String, val parcels: Int, val day: String)

    private fun JsonObject.s(k: String) = (this[k] as? JsonPrimitive)?.takeUnless { it is JsonNull }?.contentOrNull
    private fun JsonObject.i(k: String) = (this[k] as? JsonPrimitive)?.intOrNull
    private fun JsonObject.b(k: String) = (this[k] as? JsonPrimitive)?.booleanOrNull
    private fun JsonObject.strings(k: String) = (this[k] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull } ?: emptyList()

    fun page(o: JsonObject) = Page(o.s("id") ?: "", o.s("loai") ?: "", o.i("stt") ?: 0, o.i("rong") ?: 0, o.i("cao") ?: 0, o.strings("canh_bao"))

    fun case(o: JsonObject) = Case(
        id = o.s("id") ?: error("Thiếu id hồ sơ"), village = o.s("thon") ?: "", code = o.s("ma"), suggestedCode = o.s("ma_goi_y"),
        needsCheck = o.b("can_kiem") ?: false, state = o.s("trang_thai") ?: "", stateName = o.s("ten_trang_thai") ?: "",
        rev = o.i("rev") ?: 0, reopened = o.b("mo_lai") ?: false, missing = o.s("thieu") ?: "",
        pages = (o["trang"] as? JsonArray)?.map { page(it.jsonObject) } ?: emptyList(), gtCopiedFrom = o.s("gt_chep_tu"))

    fun other(o: JsonObject) = Other(o.s("id") ?: "", o.s("ma"), o.s("thon") ?: "", o.s("tao_luc") ?: "",
        o.i("so_gt") ?: (o["so_trang"] as? JsonObject)?.i("GT") ?: 0, o.s("thiet_bi") ?: "", o.b("cua_toi") ?: false, o.s("thieu") ?: "")

    fun formSession(o: JsonObject): FormSession {
        val photos = (o["anh"] as? JsonObject)?.mapValues { (_, v) ->
            val p = v.jsonObject
            (p.b("cat") ?: false) to p.strings("canh_bao")
        } ?: emptyMap()
        val c = o["cccd"] as? JsonObject
        return FormSession(o.s("id"), o.i("rev") ?: 0, photos, c?.s("so") ?: "", c?.s("ho_ten") ?: "")
    }

    fun lateSign(o: JsonObject) = LateSign(o.s("id") ?: "", o.s("ho_ten") ?: "", o.s("ma") ?: "", o.s("thon") ?: "",
        o.i("so_thua") ?: 0, o.s("ngay") ?: "")

    fun errorText(body: String?): String? = runCatching {
        (kotlinx.serialization.json.Json.parseToJsonElement(body ?: "") as JsonObject).s("loi")
    }.getOrNull()

    fun list(o: JsonElement, key: String): List<JsonObject> = (o.jsonObject[key] as? JsonArray)?.map { it.jsonObject } ?: emptyList()

    // ---- việc cần gửi

    /** Trang đã gửi: id trang trên máy chủ và dấu nội dung lúc gửi (đổi file / độ xoay / loại giấy thì gửi lại thay chỗ). */
    data class SentPage(val serverId: String, val signature: String)

    sealed interface Action {
        data class Create(val village: String) : Action
        data class Delete(val pageId: UUID, val serverId: String) : Action
        data class Upload(val page: PageRecord, val kind: DocumentKind, val op: String, val replace: String?, val signature: String) : Action
        data class SetCode(val code: String) : Action
        data object Complete : Action
    }

    fun signature(p: PageRecord, kind: DocumentKind) = "${kind.raw}|${p.file}|${p.rotation}"

    /** Khóa chống trùng `op` (12–80 ký tự): cùng trang cùng nội dung → cùng khóa, gửi lại sau mất mạng không tạo trang thứ hai. */
    fun op(p: PageRecord, signature: String): String {
        val h = MessageDigest.getInstance("SHA-256").digest(signature.toByteArray()).joinToString("") { "%02x".format(it) }
        return "sd-${p.id.toString().lowercase().take(8)}-${h.take(20)}"
    }

    /**
     * Việc cần làm để hồ sơ trên máy chủ giống hồ sơ trên máy: tạo hồ sơ (chưa có), xóa trang đã bỏ, gửi trang mới / trang đã đổi
     * (thay chỗ trang cũ), đặt mã khi seri đã có tên, Hoàn tất khi người dùng bấm. Thứ tự: xóa trước để trang bìa mới thành trang 1.
     * Máy chủ không có lệnh sắp lại trang từ điện thoại: đổi thứ tự trên máy không gửi đi.
     */
    fun plan(case: CaseRecord, serverId: String?, village: String, sent: Map<UUID, SentPage>, sentCode: String?, wantComplete: Boolean,
             completed: Boolean, serverHasGcn: Boolean = false): List<Action> {
        val out = ArrayList<Action>()
        if (serverId == null) out += Action.Create(village)
        val local = DocumentKind.entries.flatMap { k -> case.pages(k).map { it to k } }
        val ids = local.map { it.first.id }.toSet()
        for ((id, s) in sent) if (id !in ids) out += Action.Delete(id, s.serverId)
        for ((p, k) in local) {
            val sig = signature(p, k)
            val old = sent[p.id]
            if (old == null || old.signature != sig) out += Action.Upload(p, k, op(p, sig), old?.serverId, sig)
        }
        val code = case.serial?.takeIf { case.serialStatus.isNamed }?.toString()
        if (code != null && code != sentCode) out += Action.SetCode(code)
        // Hoàn tất cần ít nhất một trang GCN — trên máy, hoặc đã có trên máy chủ (chụp bổ sung: bìa do máy khác chụp).
        if (wantComplete && !completed && (case.gcnPages.isNotEmpty() || serverHasGcn)) out += Action.Complete
        return out
    }
}
