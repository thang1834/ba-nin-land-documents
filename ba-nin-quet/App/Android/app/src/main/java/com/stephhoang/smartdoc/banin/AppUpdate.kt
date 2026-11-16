package com.stephhoang.smartdoc.banin

import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.File
import java.io.IOException
import java.util.Locale
import java.util.concurrent.TimeUnit

/**
 * Bản mới của app trên máy chủ trung tâm (`trung_tam/routers/ban_app.py`, nền `android-apk`). Hai tuyến không cần đăng nhập:
 * `GET /api/v1/ban-app/android-apk/bo-cai` chuyển (307) tới APK đang phát `…/tep/BaNinQuet_<bản>.apk` — số bản đọc ở tên tệp (máy chủ
 * không có tuyến trả số bản / băm cho Android); `GET …/tep/<tên>` là APK. Chưa phát bản nào → 404. Mọi lệnh chặn luồng: gọi từ luồng nền.
 */
class AppUpdate(private val baseUrl: String, timeoutSec: Long = 60) {
    /** `size`: số byte của APK, null khi máy chủ không cho biết. */
    data class Release(val version: String, val file: String, val size: Long?)

    // không tự theo chuyển hướng: chỉ lấy tên tệp, địa chỉ tải tự dựng từ địa chỉ máy chủ đang dùng (luôn HTTPS)
    private val http = OkHttpClient.Builder().connectTimeout(10, TimeUnit.SECONDS).readTimeout(timeoutSec, TimeUnit.SECONDS)
        .followRedirects(false).build()

    private fun fileUrl(name: String) = "$baseUrl/api/v1/ban-app/$PLATFORM/tep/$name"

    /** Bản máy chủ đang phát; null khi máy chủ chưa phát bản nào. */
    fun latest(): Release? {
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
     * Content-Length (đứt mạng giữa chừng) → lỗi, không để lại tệp dở.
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
        private val FILE = Regex("""BaNinQuet_(\d+(?:\.\d+)*)\.apk""")

        /** Số bản trong tên APK máy chủ phát (`BaNinQuet_0.3.0.apk` → `0.3.0`); tên khác → null. */
        fun fileVersion(name: String): String? = FILE.matchEntire(name)?.groupValues?.get(1)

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
