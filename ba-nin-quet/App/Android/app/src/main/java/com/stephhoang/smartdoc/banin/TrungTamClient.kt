package com.stephhoang.smartdoc.banin

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.longOrNull
import kotlinx.serialization.json.put
import com.stephhoang.smartdoc.core.map.ServerMapApi
import com.stephhoang.smartdoc.core.map.ServerView
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.IOException
import java.security.MessageDigest
import java.util.concurrent.TimeUnit

/**
 * Gọi máy chủ trung tâm Bá Nin (`trung_tam/`, HTTPS chứng chỉ công khai — `https://<tên miền>`): đi Internet, phiên
 * `Authorization: Bearer`, hồ sơ thuộc một địa bàn (`areaId`). Gửi lặp an toàn: trang ảnh theo `op`, tạo hồ sơ theo `Idempotency-Key`,
 * tệp đơn theo sha256. Việc: hồ sơ quét ([BaNinSync]), Dùng GT của hồ sơ khác, Chụp bổ sung, đơn đang mở trên máy tính (CCCD + chữ
 * ký), Ký bù, lô đơn, chế độ tripod, tờ bản đồ để xem không cần mạng. Mọi lệnh chặn luồng: gọi từ luồng nền.
 */
class TrungTamClient(val baseUrl: String, private val token: String, val areaId: Long, timeoutSec: Long = 60) : BaNinApi, ServerMapApi {
    private val http: OkHttpClient = client(timeoutSec)

    // ---- hồ sơ quét

    override fun create(village: String, key: String?): BaNinProtocol.Case =
        BaNinProtocol.case(send("POST", "/api/v1/dia-ban/$areaId/tiep-nhan", buildJsonObject { put("thon", village) }, key))

    override fun case(id: String) = BaNinProtocol.case(get("/api/v1/tiep-nhan/$id"))

    override fun upload(id: String, kind: String, jpeg: ByteArray, op: String, replace: String?): BaNinApi.Uploaded {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("anh", "trang.jpg", jpeg.toRequestBody("image/jpeg".toMediaType()))
            .addFormDataPart("loai", kind).addFormDataPart("op", op)
            .apply { if (replace != null) addFormDataPart("thay", replace) }
            .build()
        val o = check(execute(request("/api/v1/tiep-nhan/$id/trang").post(body).build())).jsonObject
        return BaNinApi.Uploaded(BaNinProtocol.page(o["trang"]!!.jsonObject), (o["rev"] as JsonPrimitive).content.toInt(),
            (o["da_co"] as? JsonPrimitive)?.content == "true")
    }

    override fun deletePage(id: String, pageId: String): Int =
        (send("DELETE", "/api/v1/tiep-nhan/$id/trang/$pageId", null)["rev"] as JsonPrimitive).content.toInt()

    override fun setCode(id: String, code: String, rev: Int): JsonObject =
        send("PUT", "/api/v1/tiep-nhan/$id/ma", buildJsonObject { put("ma", code); put("rev", rev); put("boi", "dien_thoai") })

    override fun complete(id: String, rev: Int): JsonObject = send("POST", "/api/v1/tiep-nhan/$id/hoan-tat", buildJsonObject { put("rev", rev) })

    override fun cancel(id: String): JsonObject = send("DELETE", "/api/v1/tiep-nhan/$id", null)

    /** Đổi thôn của hồ sơ (`PUT /tiep-nhan/{id}/thon`) — hồ sơ đã chuyển máy chủ từ chối (409). */
    fun setVillage(id: String, village: String, rev: Int) =
        BaNinProtocol.case(send("PUT", "/api/v1/tiep-nhan/$id/thon", buildJsonObject { put("thon", village); put("rev", rev) }))

    fun reopen(id: String, rev: Int) = BaNinProtocol.case(send("POST", "/api/v1/tiep-nhan/$id/mo-lai", buildJsonObject { put("rev", rev) }))

    /** Chụp bổ sung: hồ sơ hôm nay đã Hoàn tất chưa chuyển của mọi máy. */
    fun supplementList() = BaNinProtocol.list(get("/api/v1/dia-ban/$areaId/tiep-nhan/bo-sung"), "ho_so").map(BaNinProtocol::other)

    /** Dùng GT của hồ sơ khác: hồ sơ cùng ngày có GT, rồi chép GT của hồ sơ được chọn. */
    fun gtSources(id: String) = BaNinProtocol.list(get("/api/v1/tiep-nhan/$id/nguon-gt"), "ho_so").map(BaNinProtocol::other)
    fun useGt(id: String, source: String, rev: Int) =
        BaNinProtocol.case(send("POST", "/api/v1/tiep-nhan/$id/gt-tu/$source", buildJsonObject { put("rev", rev) }))

    // ---- địa bàn

    fun villages(): List<String> = (getAny("/api/v1/dia-ban/$areaId/thon") as? JsonArray)
        ?.mapNotNull { ((it as? JsonObject)?.get("ten") as? JsonPrimitive)?.contentOrNull } ?: emptyList()

    /** Tên xã của địa bàn (để hiện), '' khi không đọc được. */
    fun areaName(): String = runCatching { areas(baseUrl, token).firstOrNull { it.id == areaId }?.commune ?: "" }.getOrDefault("")

    /** Kết thúc phiên đang dùng trên máy chủ (đăng xuất). */
    fun signOut() { send("POST", "/api/v1/dang-xuat", null) }

    /** Cấu hình địa bàn cho đơn (JSON nguyên văn để app lưu lại, đọc bằng `AreaConfig`). */
    fun areaConfig(): String = get("/api/v1/dia-ban/$areaId/cau-hinh-app").toString()

    // ---- đơn đang mở trên app máy tính (CCCD + chữ ký), ký bù

    /** Đơn đang mở trên trang Nhập đơn của app máy tính (cùng người dùng); không có → id null. */
    fun formSession() = BaNinProtocol.formSession(get("/api/v1/dia-ban/$areaId/don-mo"))

    /** `loai`: `truoc` / `sau` (JPEG mặt thẻ) hoặc `chu_ky` (PNG). Máy chủ giữ ảnh gốc, app máy tính cắt thẻ / đọc QR rồi báo lại. */
    fun formPhoto(formId: String, type: String, bytes: ByteArray, png: Boolean): BaNinProtocol.FormSession {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("anh", if (png) "chu_ky.png" else "anh.jpg", bytes.toRequestBody((if (png) "image/png" else "image/jpeg").toMediaType()))
            .addFormDataPart("loai", type).build()
        return BaNinProtocol.formSession(check(execute(request("/api/v1/don-mo/$formId/anh").post(body).build())).jsonObject)
    }

    /** Ký bù: đơn làm trên máy tính chưa ký. */
    fun lateSignList() = BaNinProtocol.list(get("/api/v1/dia-ban/$areaId/don/chua-ky"), "ds").map(BaNinProtocol::lateSign)

    /** Chữ ký chờ ghép: app máy tính dựng lại đơn kèm chữ ký khi mở trang Nhập đơn. */
    fun lateSign(id: String, png: ByteArray): JsonObject {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("anh", "chu_ky.png", png.toRequestBody("image/png".toMediaType())).build()
        return check(execute(request("/api/v1/don/$id/chu-ky-cho").post(body).build())).jsonObject
    }

    // ---- đơn ĐKĐĐ

    /** Tệp kho chưa có (chỉ tải những tệp đó). */
    fun missing(shas: Collection<String>): Set<String> {
        val o = send("POST", "/api/v1/dia-ban/$areaId/tep/thieu", JsonObject(mapOf("sha256" to JsonArray(shas.map(::JsonPrimitive)))))
        return (o["thieu"] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }?.toSet() ?: emptySet()
    }

    fun putFile(sha: String, bytes: ByteArray) {
        check(execute(request("/api/v1/dia-ban/$areaId/tep/$sha").put(bytes.toRequestBody("application/octet-stream".toMediaType())).build()))
    }

    /** Lưu đơn (ma_khach đã có → cập nhật đơn đó). */
    fun saveForm(body: JsonObject, key: String): JsonObject = send("POST", "/api/v1/dia-ban/$areaId/don", body, key)

    // ---- chế độ tripod: điện thoại trên giá, máy tính bấm Chụp, điện thoại tự chụp và gửi ảnh vào đích máy tính đã chọn

    /** Lệnh chụp: `kind` = `ho_so` / `don`, `label` để hiện (vd "AB 12345678 · GCN trang 2"). */
    data class TripodCommand(val id: String, val kind: String, val label: String)

    /** Bật chế độ tripod cho máy này, báo cỡ ảnh sẽ chụp → tên máy tripod bị thay ('' nếu không có). */
    fun tripodOn(width: Int, height: Int): String =
        (send("POST", "/api/v1/dia-ban/$areaId/tripod/bat", buildJsonObject { put("rong", width); put("cao", height); put("kieu", "anh") })
            ["thay"] as? JsonPrimitive)?.contentOrNull ?: ""

    /**
     * Hỏi lệnh (long-poll: máy chủ giữ tối đa 25 giây) → lệnh, hoặc null khi hết lượt chờ. Máy khác đã bật tripod → [BaNinError] 409
     * `ma = "bi_thay"`.
     */
    fun tripodNext(): TripodCommand? {
        val l = get("/api/v1/dia-ban/$areaId/tripod/lenh")["lenh"] as? JsonObject ?: return null
        return TripodCommand((l["id"] as JsonPrimitive).content, (l["kieu"] as? JsonPrimitive)?.contentOrNull ?: "",
            (l["nhan"] as? JsonPrimitive)?.contentOrNull ?: "")
    }

    /** Ảnh (JPEG gốc của máy ảnh) của một lệnh → nhãn đích máy chủ đã ghi. Lệnh hết hạn → [BaNinError] 409 `ma = "het_han"`. */
    fun tripodPhoto(id: String, jpeg: ByteArray): String {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("anh", "tripod.jpg", jpeg.toRequestBody("image/jpeg".toMediaType()))
            .addFormDataPart("kieu", "anh").build()
        val o = check(execute(request("/api/v1/tripod/lenh/$id/anh").post(body).build())).jsonObject
        return (o["nhan"] as? JsonPrimitive)?.contentOrNull ?: ""
    }

    /** Máy không chụp được: báo cho máy tính đang chờ. */
    fun tripodError(id: String, message: String) { send("POST", "/api/v1/tripod/lenh/$id/loi", buildJsonObject { put("loi", message) }) }

    fun tripodOff() { send("POST", "/api/v1/dia-ban/$areaId/tripod/tat", null) }

    /** Cắt mọi lệnh đang chạy (lượt hỏi lệnh đang chờ) — thoát màn tripod không phải đợi hết 25 giây. Lệnh gọi sau vẫn chạy được. */
    fun cancelCalls() = http.dispatcher.cancelAll()

    // ---- bản đồ (tab Bản đồ tải tờ về máy): tờ 2 cấp hay một bộ, tọa độ VN-2000, chủ đã ghép Bước 1 + quy chủ

    override fun mapList(view: ServerView?): String = getText(mapUrl("dien-thoai", view))

    override fun mapSheets(sheets: List<String>, view: ServerView): String =
        getText(mapUrl("dien-thoai/to", view).newBuilder().addQueryParameter("so_to", sheets.joinToString(",")).build())

    /** `view` null: không gửi `cach` (máy chủ chọn mặc định); một bộ: `cach=` rỗng + `bo`. */
    private fun mapUrl(path: String, view: ServerView?) = "$baseUrl/api/v1/dia-ban/$areaId/ban-do/$path".toHttpUrl().newBuilder().apply {
        if (view != null) {
            addQueryParameter("cach", view.cach)
            if (!view.twoLevel && view.set.isNotEmpty()) addQueryParameter("bo", view.set)
        }
    }.build()

    /** GET trả thân nguyên văn (tờ bản đồ vài MB: khỏi dựng cây JSON hai lần). */
    private fun getText(url: okhttp3.HttpUrl): String =
        execute(Request.Builder().url(url).header("Authorization", "Bearer $token").get().build()).use { r ->
            val text = r.body.string()
            if (!r.isSuccessful) throw BaNinError(r.code, BaNinProtocol.errorText(text) ?: "Máy chủ trung tâm báo lỗi ${r.code}",
                code = BaNinProtocol.errorCode(text))
            text
        }

    // ---- nền

    private fun request(path: String) = Request.Builder().url(baseUrl + path).header("Authorization", "Bearer $token")

    private fun send(method: String, path: String, json: JsonObject?, key: String? = null): JsonObject {
        val body: RequestBody? = json?.toString()?.toRequestBody("application/json".toMediaType())
        val b = request(path).method(method, body ?: if (method == "DELETE") null else "".toRequestBody(null))
        if (key != null) b.header("Idempotency-Key", key)
        return check(execute(b.build())).jsonObject
    }

    private fun get(path: String) = getAny(path).jsonObject
    private fun getAny(path: String) = check(execute(request(path).get().build()))

    private fun execute(r: Request): Response = execute(http, r)

    companion object {
        private fun client(timeoutSec: Long) = OkHttpClient.Builder().connectTimeout(10, TimeUnit.SECONDS)
            .readTimeout(timeoutSec, TimeUnit.SECONDS).writeTimeout(timeoutSec, TimeUnit.SECONDS).followRedirects(false).build()

        private fun execute(http: OkHttpClient, r: Request): Response = try {
            http.newCall(r).execute()
        } catch (e: IOException) {
            throw BaNinError(0, "Không kết nối được máy chủ trung tâm — kiểm mạng (Wi-Fi / 4G)", e)
        }

        private fun check(r: Response): JsonElement = r.use { resp ->
            val text = resp.body.string()
            if (!resp.isSuccessful) throw BaNinError(resp.code, BaNinProtocol.errorText(text) ?: "Máy chủ trung tâm báo lỗi ${resp.code}",
                code = BaNinProtocol.errorCode(text))
            runCatching { Json.parseToJsonElement(text) }.getOrElse { throw BaNinError(resp.code, "Máy chủ trung tâm trả dữ liệu lạ") }
        }

        data class Session(val token: String, val areaId: Long?, val deviceId: Long?, val email: String)

        /** Đổi mã ghép một lần (mã QR trên trang Tiếp nhận / Nhập đơn của app máy tính) lấy phiên của máy chủ. */
        fun pairWithCode(baseUrl: String, code: String, deviceName: String, deviceId: Long?): Session =
            login("$baseUrl/api/v1/dang-nhap/ma-ghep", "ma", code, deviceName, deviceId)

        /**
         * Đăng nhập bằng ID token Google (Credential Manager, audience = client Web của máy chủ) lấy phiên. Không kèm địa bàn
         * (`areaId` null): đọc [areas] rồi chọn. Gmail chưa được cấp quyền → [BaNinError] 403 `ma = "chua_duoc_cap"`.
         */
        fun signInWithGoogle(baseUrl: String, idToken: String, deviceName: String, deviceId: Long?): Session =
            login("$baseUrl/api/v1/dang-nhap/google", "id_token", idToken, deviceName, deviceId)

        /** Địa bàn trên máy chủ trung tâm: `code` = mã thư mục (`tinh/xa`), `commune` = tên xã để hiện. */
        data class Area(val id: Long, val code: String, val province: String, val commune: String)

        /** Các địa bàn người có phiên `token` được làm (`GET /api/v1/dia-ban`). */
        fun areas(baseUrl: String, token: String): List<Area> {
            val r = Request.Builder().url("$baseUrl/api/v1/dia-ban").header("Authorization", "Bearer $token").get().build()
            return (check(execute(client(30), r)) as? JsonArray)?.mapNotNull { e ->
                val o = e as? JsonObject ?: return@mapNotNull null
                fun s(k: String) = (o[k] as? JsonPrimitive)?.contentOrNull ?: ""
                Area((o["id"] as? JsonPrimitive)?.longOrNull ?: return@mapNotNull null, s("ma"), s("ten_tinh"), s("ten_xa"))
            } ?: emptyList()
        }

        private fun login(url: String, key: String, value: String, deviceName: String, deviceId: Long?): Session {
            val body = buildJsonObject {
                put(key, value)
                put("thiet_bi", buildJsonObject { put("ten", deviceName); put("loai", "android") })
                if (deviceId != null) put("thiet_bi_id", deviceId)
            }
            val r = Request.Builder().url(url).post(body.toString().toRequestBody("application/json".toMediaType())).build()
            val o = check(execute(client(30), r)).jsonObject
            return Session((o["phien"] as JsonPrimitive).content, (o["dia_ban_id"] as? JsonPrimitive)?.longOrNull,
                (o["thiet_bi_id"] as? JsonPrimitive)?.longOrNull,
                ((o["nguoi"] as? JsonObject)?.get("email") as? JsonPrimitive)?.contentOrNull ?: "")
        }

        fun sha256(bytes: ByteArray): String = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
    }
}
