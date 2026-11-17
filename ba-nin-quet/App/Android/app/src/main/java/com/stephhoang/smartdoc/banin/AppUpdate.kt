package com.stephhoang.smartdoc.banin

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.security.MessageDigest
import java.util.Locale
import java.util.concurrent.TimeUnit

/**
 * Bản mới của app trên máy chủ trung tâm (`trung_tam/routers/ban_app.py`, nền `android-apk`). Các tuyến không cần đăng nhập:
 * `GET /api/v1/ban-app/android-apk?ban=0.0.0` trả bản đang phát `{version, notes, url, size, sha256}` (máy chủ từ 17/11/2026; máy chủ
 * cũ, hay chưa phát bản nào, trả 204); `GET …/bo-cai` chuyển (307) tới APK đang phát `…/tep/BaNinQuet_<bản>.apk` — máy chủ cũ thì số
 * bản đọc ở tên tệp đó, cỡ bằng `Range`; `GET …/tep/<tên>` là APK. Chưa phát bản nào → 404. Mọi lệnh chặn luồng: gọi từ luồng nền.
 */
class AppUpdate(private val baseUrl: String, timeoutSec: Long = 60) {
    /**
     * `size`: số byte của APK, null khi máy chủ không cho biết. `sha256` (hex chữ thường) và `notes` (ghi chú phát hành): chỉ máy chủ có
     * tuyến hỏi bản mới cho Android mới trả — máy chủ cũ thì null / rỗng, app không so băm.
     */
    data class Release(val version: String, val file: String, val size: Long?, val sha256: String? = null, val notes: String = "")

    // không tự theo chuyển hướng: chỉ lấy tên tệp, địa chỉ tải tự dựng từ địa chỉ máy chủ đang dùng (luôn HTTPS)
    private val http = OkHttpClient.Builder().connectTimeout(10, TimeUnit.SECONDS).readTimeout(timeoutSec, TimeUnit.SECONDS)
        .followRedirects(false).build()

    private fun fileUrl(name: String) = "$baseUrl/api/v1/ban-app/$PLATFORM/tep/$name"

    /** Bản máy chủ đang phát; null khi máy chủ chưa phát bản nào. Máy chủ không trả thông tin bản thì đọc qua `/bo-cai` như bản 0.2.0. */
    fun latest(): Release? {
        // hỏi như máy đang chạy bản thấp nhất: máy chủ có bản là trả, khỏi lẫn "không có gì mới" với "máy chủ cũ không trả" (cả hai 204)
        execute(Request.Builder().url("$baseUrl/api/v1/ban-app/$PLATFORM?ban=0.0.0").get().build()).use { r ->
            if (r.code == 200) return parseRelease(r.body.string()) ?: throw BaNinError(502, "Máy chủ trung tâm trả dữ liệu lạ")
            if (r.code != 204 && r.code != 404) throw BaNinError(r.code, "Máy chủ trung tâm báo lỗi ${r.code}")
        }
        return fromRedirect()
    }

    private fun fromRedirect(): Release? {
        val name = execute(Request.Builder().url("$baseUrl/api/v1/ban-app/$PLATFORM/bo-cai").get().build()).use { r ->
            if (r.code == 404) return null
            if (!r.isRedirect) throw BaNinError(r.code, "Máy chủ trung tâm báo lỗi ${r.code}")
            r.header("Location")?.substringBefore('?')?.substringAfterLast('/') ?: ""
        }
        val version = fileVersion(name) ?: throw BaNinError(502, "Máy chủ trung tâm trả dữ liệu lạ")
        // cỡ APK: xin một byte đầu, đọc tổng ở Content-Range (máy chủ không nhận Range thì trả cả tệp — chỉ đọc Content-Length rồi đóng)
        val size = runCatching {
            execute(Request.Builder().url(fileUrl(name)).header("Range", "bytes=0-0").get().build()).use { r ->
                if (r.code == 206) r.header("Content-Range")?.substringAfterLast('/')?.toLongOrNull()
                else if (r.isSuccessful) r.header("Content-Length")?.toLongOrNull() else null
            }
        }.getOrNull()
        return Release(version, name, size?.takeIf { it > 0 })
    }

    /**
     * Tải APK của `release` vào `dest` (qua tệp `.part`, đủ byte mới đổi tên). `progress` nhận số byte đã về. Thiếu byte so với
     * Content-Length (đứt mạng giữa chừng) → lỗi; máy chủ cho băm mà băm tệp vừa tải khác → lỗi mã [HASH_MISMATCH]. Lỗi thì không để
     * lại tệp dở, không đụng `dest` đã có.
     */
    fun download(release: Release, dest: File, progress: (Long) -> Unit = {}) {
        val part = File(dest.parentFile, dest.name + ".part")
        dest.parentFile?.mkdirs()
        try {
            execute(Request.Builder().url(fileUrl(release.file)).get().build()).use { r ->
                if (!r.isSuccessful) throw BaNinError(r.code, "Máy chủ trung tâm báo lỗi ${r.code}")
                val expected = r.header("Content-Length")?.toLongOrNull() ?: release.size
                var done = 0L
                part.outputStream().use { out ->
                    val input = r.body.byteStream()
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = input.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n); done += n; progress(done)
                    }
                }
                if (done == 0L || (expected != null && done != expected)) throw BaNinError(0, "Tải chưa đủ")
            }
            if (!matches(part, release.sha256)) throw BaNinError(0, "Tệp tải về khác tệp máy chủ phát", code = HASH_MISMATCH)
            dest.delete()
            if (!part.renameTo(dest)) throw BaNinError(0, "Không ghi được tệp vừa tải")
        } catch (e: IOException) {
            part.delete()
            throw e as? BaNinError ?: BaNinError(0, "Mất kết nối khi đang tải", e)
        }
    }

    private fun execute(r: Request): Response = try {
        http.newCall(r).execute()
    } catch (e: IOException) {
        throw BaNinError(0, "Không kết nối được máy chủ trung tâm — kiểm mạng (Wi-Fi / 4G)", e)
    }

    companion object {
        const val PLATFORM = "android-apk"
        /** `BaNinError.code` khi băm tệp vừa tải khác băm máy chủ cho. */
        const val HASH_MISMATCH = "sai_bam"
        private val FILE = Regex("""BaNinQuet_(\d+(?:\.\d+)*)\.apk""")
        private val HEX = Regex("[0-9a-f]{64}")
        private val json = Json { ignoreUnknownKeys = true }

        /** Số bản trong tên APK máy chủ phát (`BaNinQuet_0.3.0.apk` → `0.3.0`); tên khác → null. */
        fun fileVersion(name: String): String? = FILE.matchEntire(name)?.groupValues?.get(1)

        /**
         * Trả lời 200 của tuyến hỏi bản mới → bản đang phát; thiếu / sai `version`, tên tệp ở `url` không phải APK của app, hay băm sai
         * dạng → null (dữ liệu lạ). Chỉ lấy **tên tệp** ở `url` (như `Location` của `/bo-cai`): địa chỉ tải tự dựng từ máy chủ đang dùng.
         */
        fun parseRelease(body: String): Release? {
            val o = runCatching { json.parseToJsonElement(body) }.getOrNull() as? JsonObject ?: return null
            fun field(k: String) = o[k] as? JsonPrimitive
            val version = field("version")?.contentOrNull?.takeIf { parts(it).isNotEmpty() } ?: return null
            val file = field("url")?.contentOrNull?.substringBefore('?')?.substringAfterLast('/')?.takeIf { fileVersion(it) != null }
                ?: return null
            val sha = field("sha256")?.contentOrNull?.lowercase()
            if (sha != null && !HEX.matches(sha)) return null
            return Release(version, file, field("size")?.longOrNull?.takeIf { it > 0 }, sha, field("notes")?.contentOrNull?.trim().orEmpty())
        }

        /** Băm SHA-256 (hex chữ thường) của tệp. */
        fun sha256(file: File): String {
            val md = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val buf = ByteArray(64 * 1024)
                while (true) {
                    val n = input.read(buf)
                    if (n < 0) break
                    md.update(buf, 0, n)
                }
            }
            return md.digest().joinToString("") { "%02x".format(it) }
        }

        /** Tệp khớp băm máy chủ cho; máy chủ không cho băm (`expected` null) thì coi như khớp — kiểm như bản 0.2.0. */
        fun matches(file: File, expected: String?): Boolean = expected == null || sha256(file) == expected

        /** `0.2.0` / `v0.2.0` → [0, 2, 0]; không phải dãy số → rỗng (nhỏ hơn mọi bản) — như `so_ban` của máy chủ. */
        fun parts(version: String): List<Int> =
            version.trim().removePrefix("v").split(".").map { it.toIntOrNull() ?: return emptyList() }

        /** Bản `offered` mới hơn bản `running`? So từng số từ trái sang; bằng nhau tới hết thì dãy dài hơn là mới hơn. */
        fun isNewer(offered: String, running: String): Boolean {
            val a = parts(offered); val b = parts(running)
            for (i in 0 until minOf(a.size, b.size)) if (a[i] != b[i]) return a[i] > b[i]
            return a.size > b.size
        }

        /** Cỡ tệp để hiện: `23,4 MB` (dấu phẩy thập phân). */
        fun sizeText(bytes: Long): String = String.format(Locale.ROOT, "%.1f", bytes / 1_048_576.0).replace('.', ',') + " MB"
    }
}
