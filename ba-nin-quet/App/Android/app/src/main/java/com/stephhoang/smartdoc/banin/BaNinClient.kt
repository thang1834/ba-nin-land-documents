package com.stephhoang.smartdoc.banin

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.put
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import java.io.ByteArrayInputStream
import java.io.IOException
import java.security.KeyStore
import java.security.MessageDigest
import java.security.cert.CertificateFactory
import java.security.cert.X509Certificate
import java.util.concurrent.TimeUnit
import javax.net.ssl.SSLContext
import javax.net.ssl.TrustManagerFactory
import javax.net.ssl.X509TrustManager

/** Lỗi máy chủ trả về (`{"loi": "…"}`) kèm mã HTTP; 0 là lỗi mạng. */
class BaNinError(val status: Int, message: String, cause: Throwable? = null) : IOException(message, cause) {
    val needsPairing get() = status == 401
    val network get() = status == 0 || status >= 500
}

/**
 * CA máy chủ đưa chưa có gì để đối chiếu (gõ địa chỉ tay, mã QR của máy chủ bản cũ không kèm `fp`): chưa gửi PIN — hiện
 * `fingerprint` cho người dùng so với máy chủ, họ xác nhận thì ghép lại với đúng vân tay này.
 */
class BaNinUnverifiedCa(val fingerprint: String) : IOException("Chưa đối chiếu vân tay chứng chỉ máy chủ")

/**
 * Gọi API máy chủ tiếp nhận. Máy chủ dùng HTTPS chứng chỉ tự ký: app chỉ tin đúng CA nội bộ của máy chủ đó (tải ở `/ca.crt` lúc
 * ghép nối, so vân tay với mã QR / người dùng xác nhận TRƯỚC khi gửi PIN — `verifiedCa` —, rồi ghim), kiểm cả tên / IP trong chứng
 * chỉ. Máy chủ chạy HTTP (`--khong-https`) thì đi HTTP. Mọi lệnh gọi chặn luồng: gọi từ luồng nền.
 */
/** Phần API hàng gửi cần (để test bằng máy chủ giả). */
interface BaNinApi {
    /** `key`: khóa chống gửi trùng (máy chủ trung tâm nhận `Idempotency-Key`; máy chủ 8510 bỏ qua). */
    fun create(village: String, key: String? = null): BaNinProtocol.Case
    fun case(id: String): BaNinProtocol.Case
    fun upload(id: String, kind: String, jpeg: ByteArray, op: String, replace: String?): BaNinClient.Uploaded
    fun deletePage(id: String, pageId: String): Int
    fun setCode(id: String, code: String, rev: Int): JsonObject
    fun complete(id: String, rev: Int): JsonObject
    fun cancel(id: String): JsonObject
}

class BaNinClient(val baseUrl: String, caPem: String?, var cookie: String?, deviceTimeoutSec: Long = 30) : BaNinApi {
    val https = baseUrl.startsWith("https://")
    private val http: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(8, TimeUnit.SECONDS).readTimeout(deviceTimeoutSec, TimeUnit.SECONDS).writeTimeout(deviceTimeoutSec, TimeUnit.SECONDS)
        .followRedirects(false)
        .apply { if (https && caPem != null) pinned(caPem).let { (ctx, tm) -> sslSocketFactory(ctx.socketFactory, tm) } }
        .build()

    // ---- ghép nối

    fun health(): JsonObject = getJson("/api/suc-khoe", auth = false)

    /** `POST /api/ghep-noi`: PIN + tên điện thoại → cookie `gtdd_tb` (giữ lại để gửi mỗi lệnh). Trả về tên thiết bị máy chủ ghi. */
    fun pair(pin: String, name: String): String {
        val body = buildJsonObject { put("pin", pin); put("ten", name) }
        execute(post("/api/ghep-noi", body, auth = false)).use { r ->
            val json = check(r)
            cookie = r.headers("Set-Cookie").firstNotNullOfOrNull { h ->
                h.split(';').first().trim().takeIf { it.startsWith(BaNinProtocol.COOKIE + "=") }
            } ?: throw BaNinError(r.code, "Máy chủ không trả mã ghép nối")
            return json.jsonObject["thiet_bi"]?.jsonObject?.get("ten")?.let { (it as JsonPrimitive).content } ?: name
        }
    }

    fun me(): JsonObject = getJson("/api/toi")
    /** Cấu hình địa bàn đang chạy (`GET /api/dia-ban`, JSON nguyên văn để app lưu lại). */
    fun areaConfig(): String = getJson("/api/dia-ban").toString()

    fun villages(): List<String> = getJson("/api/thon")["thon"]?.let { a -> (a as kotlinx.serialization.json.JsonArray).map { (it as JsonPrimitive).content } } ?: emptyList()

    // ---- hồ sơ

    override fun create(village: String, key: String?) = BaNinProtocol.case(postJson("/api/ho-so", buildJsonObject { put("thon", village) }))
    override fun case(id: String) = BaNinProtocol.case(getJson("/api/ho-so/$id"))
    fun today() = BaNinProtocol.list(getJson("/api/ho-so?ngay=hom-nay"), "ho_so").map(BaNinProtocol::case)
    fun supplementList() = BaNinProtocol.list(getJson("/api/ho-so/bo-sung"), "ho_so").map(BaNinProtocol::other)
    fun reopen(id: String, rev: Int) = BaNinProtocol.case(postJson("/api/ho-so/$id/mo-lai", buildJsonObject { put("rev", rev) }))
    fun gtSources(id: String) = BaNinProtocol.list(getJson("/api/ho-so/$id/nguon-gt"), "ho_so").map(BaNinProtocol::other)
    fun useGt(id: String, source: String, rev: Int) = BaNinProtocol.case(postJson("/api/ho-so/$id/gt-tu/$source", buildJsonObject { put("rev", rev) }))
    override fun deletePage(id: String, pageId: String): Int = postLike("DELETE", "/api/ho-so/$id/trang/$pageId", null)["rev"]?.let { (it as JsonPrimitive).content.toInt() } ?: 0
    override fun setCode(id: String, code: String, rev: Int): JsonObject = postLike("PUT", "/api/ho-so/$id/ma", buildJsonObject { put("ma", code); put("rev", rev) })
    override fun complete(id: String, rev: Int): JsonObject = postJson("/api/ho-so/$id/hoan-tat", buildJsonObject { put("rev", rev) })
    override fun cancel(id: String): JsonObject = postLike("DELETE", "/api/ho-so/$id", null)

    data class Uploaded(val page: BaNinProtocol.Page, val rev: Int, val already: Boolean)

    /** Gửi một trang (JPEG). `op` chống trùng khi gửi lại; `replace` = id trang cũ khi chụp lại / đổi trang. */
    override fun upload(id: String, kind: String, jpeg: ByteArray, op: String, replace: String?): Uploaded {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("anh", "trang.jpg", jpeg.toRequestBody("image/jpeg".toMediaType()))
            .addFormDataPart("loai", kind)
            .addFormDataPart("op", op)
            .apply { if (replace != null) addFormDataPart("thay", replace) }
            .build()
        val o = sendJson(request("/api/ho-so/$id/trang").post(body))
        return Uploaded(BaNinProtocol.page(o["trang"]!!.jsonObject), (o["rev"] as JsonPrimitive).content.toInt(),
            (o["da_co"] as? JsonPrimitive)?.content == "true")
    }

    // ---- đơn đang mở trên máy tính (CCCD + chữ ký), ký bù

    fun formSession() = BaNinProtocol.formSession(getJson("/api/don"))

    /** `loai`: `truoc` / `sau` (ảnh JPEG mặt thẻ) hoặc `chu_ky` (PNG). */
    fun formPhoto(formId: String, type: String, bytes: ByteArray, png: Boolean): BaNinProtocol.FormSession {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("anh", if (png) "chu_ky.png" else "anh.jpg", bytes.toRequestBody((if (png) "image/png" else "image/jpeg").toMediaType()))
            .addFormDataPart("loai", type).build()
        return BaNinProtocol.formSession(sendJson(request("/api/don/$formId/anh").post(body)))
    }

    fun lateSignList() = BaNinProtocol.list(getJson("/api/ky-bu"), "ds").map(BaNinProtocol::lateSign)

    fun lateSign(id: String, png: ByteArray): JsonObject {
        val body = MultipartBody.Builder().setType(MultipartBody.FORM)
            .addFormDataPart("anh", "chu_ky.png", png.toRequestBody("image/png".toMediaType())).build()
        return sendJson(request("/api/ky-bu/$id").post(body))
    }

    // ---- nền

    private fun request(path: String, auth: Boolean = true) = Request.Builder().url(baseUrl + path)
        .header(BaNinProtocol.HEADER, "1")
        .apply { if (auth) cookie?.let { header("Cookie", it) } }

    private fun post(path: String, json: JsonObject, auth: Boolean = true) =
        request(path, auth).post(json.toString().toRequestBody("application/json".toMediaType())).build()

    private fun postJson(path: String, json: JsonObject) = check(execute(post(path, json))).jsonObject

    private fun postLike(method: String, path: String, json: JsonObject?): JsonObject {
        val body: RequestBody = (json?.toString() ?: "").toRequestBody(if (json != null) "application/json".toMediaType() else null)
        return sendJson(request(path).method(method, body))
    }

    private fun getJson(path: String, auth: Boolean = true) = check(execute(request(path, auth).get().build())).jsonObject

    private fun sendJson(b: Request.Builder) = check(execute(b.build())).jsonObject

    private fun execute(r: Request): Response = try {
        http.newCall(r).execute()
    } catch (e: javax.net.ssl.SSLPeerUnverifiedException) {
        throw BaNinError(495, "Chứng chỉ của máy chủ không khớp địa chỉ — ghép nối lại bằng mã QR mới")
    } catch (e: javax.net.ssl.SSLHandshakeException) {
        throw BaNinError(495, "Máy chủ không phải máy đã ghép nối (chứng chỉ khác) — ghép nối lại bằng mã QR mới")
    } catch (e: IOException) {
        // OkHttp có lúc bọc lỗi chứng chỉ trong lỗi khác (thử lại tuyến khác): xét cả chuỗi nguyên nhân.
        if (certificateProblem(e))
            throw BaNinError(495, "Máy chủ không phải máy đã ghép nối (chứng chỉ khác) — ghép nối lại bằng mã QR mới")
        throw BaNinError(0, "Không kết nối được máy chủ tiếp nhận — kiểm Wi-Fi và máy chủ đang chạy", e)
    }

    private fun check(r: Response): JsonElement = r.use { resp ->
        val text = resp.body.string()
        if (!resp.isSuccessful) throw BaNinError(resp.code, BaNinProtocol.errorText(text) ?: "Máy chủ báo lỗi ${resp.code}")
        runCatching { Json.parseToJsonElement(text) }.getOrElse { throw BaNinError(resp.code, "Máy chủ trả dữ liệu lạ") }
    }

    companion object {
        /** Lỗi chứng chỉ ở bất kỳ tuyến nào OkHttp đã thử (nguyên nhân hay lỗi bị gộp của tuyến trước). */
        fun certificateProblem(e: Throwable, depth: Int = 0): Boolean {
            if (depth > 8) return false
            if (e is javax.net.ssl.SSLException || e is java.security.cert.CertificateException) return true
            return (listOfNotNull(e.cause) + e.suppressed).any { certificateProblem(it, depth + 1) }
        }

        fun certificate(pem: String): X509Certificate =
            CertificateFactory.getInstance("X.509").generateCertificate(ByteArrayInputStream(pem.toByteArray())) as X509Certificate

        /** Vân tay SHA-256 của CA, dạng `AB:CD:…` (đối chiếu với máy chủ khi cần). */
        fun fingerprint(pem: String): String =
            MessageDigest.getInstance("SHA-256").digest(certificate(pem).encoded).joinToString(":") { "%02X".format(it) }

        fun pinned(caPem: String): Pair<SSLContext, X509TrustManager> {
            val ks = KeyStore.getInstance(KeyStore.getDefaultType()).apply { load(null, null); setCertificateEntry("ba-nin-ca", certificate(caPem)) }
            val tm = TrustManagerFactory.getInstance(TrustManagerFactory.getDefaultAlgorithm()).apply { init(ks) }
                .trustManagers.filterIsInstance<X509TrustManager>().first()
            return SSLContext.getInstance("TLS").apply { init(null, arrayOf(tm), null) } to tm
        }

        /**
         * CA của máy chủ để ghim, ĐÃ kiểm vân tay: `expected` là vân tay đọc từ mã QR (`fp=`) hoặc vân tay người dùng vừa xác nhận
         * trên màn hình. Thiếu → `BaNinUnverifiedCa` (kèm vân tay để hiện cho người dùng so); lệch → lỗi 495. Chỉ CA qua được hàm
         * này mới được dùng để gửi PIN: máy lạ đứng giữa trong Wi-Fi đưa CA của nó thì dừng ở đây. Máy chủ HTTP thì trả null.
         */
        fun verifiedCa(baseUrl: String, expected: String?): String? {
            val pem = fetchCa(baseUrl) ?: return null
            val actual = fingerprint(pem)
            if (BaNinProtocol.fingerprintKey(expected) == null) throw BaNinUnverifiedCa(actual)
            if (!BaNinProtocol.sameFingerprint(expected, actual))
                throw BaNinError(495, "Chứng chỉ máy chủ đưa không khớp vân tay đã đối chiếu — có thể máy khác trong Wi-Fi đang đóng giả " +
                    "máy chủ. Chưa gửi PIN. Quét lại mã QR ở trang Tiếp nhận")
            return pem
        }

        /**
         * Tải CA công khai của máy chủ qua kết nối CHƯA kiểm được (tin tạm chứng chỉ máy chủ đưa, chỉ cho lệnh này; không gửi gì bí
         * mật). Kết quả chưa đáng tin: chỉ dùng qua `verifiedCa`. Máy chủ HTTP thì trả null.
         */
        private fun fetchCa(baseUrl: String): String? {
            if (!baseUrl.startsWith("https://")) return null
            val trustAll = object : X509TrustManager {
                override fun checkClientTrusted(chain: Array<X509Certificate>, authType: String) {}
                override fun checkServerTrusted(chain: Array<X509Certificate>, authType: String) {}
                override fun getAcceptedIssuers(): Array<X509Certificate> = emptyArray()
            }
            val ctx = SSLContext.getInstance("TLS").apply { init(null, arrayOf(trustAll), null) }
            val c = OkHttpClient.Builder().connectTimeout(8, TimeUnit.SECONDS).readTimeout(15, TimeUnit.SECONDS)
                .sslSocketFactory(ctx.socketFactory, trustAll).hostnameVerifier { _, _ -> true }.build()
            val r = try {
                c.newCall(Request.Builder().url("$baseUrl/ca.crt").build()).execute()
            } catch (e: IOException) {
                throw BaNinError(0, "Không kết nối được máy chủ tiếp nhận — kiểm Wi-Fi và địa chỉ")
            }
            return r.use {
                val text = it.body.string()
                if (!it.isSuccessful || !text.contains("BEGIN CERTIFICATE")) throw BaNinError(it.code, BaNinProtocol.errorText(text) ?: "Máy chủ không có chứng chỉ CA")
                val cert = certificate(text)
                if (cert.basicConstraints < 0) throw BaNinError(495, "Chứng chỉ máy chủ đưa không phải CA")
                text
            }
        }
    }
}
