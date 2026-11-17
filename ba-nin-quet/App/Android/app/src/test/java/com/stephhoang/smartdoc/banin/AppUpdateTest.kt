package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.BuildConfig
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import mockwebserver3.SocketEffect
import okio.Buffer
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** Tự cập nhật: so số bản, đọc trả lời của máy chủ trung tâm (`ban-app/android-apk`), tải APK; số bản của bản dựng ghi một nơi. */
class AppUpdateTest {
    private val server = MockWebServer()
    private val dir: File = Files.createTempDirectory("banin-update").toFile()

    @After fun tearDown() { server.close(); dir.deleteRecursively() }

    private fun base(): String { server.start(); return server.url("/").toString().trimEnd('/') }
    private fun redirect(to: String) = MockResponse.Builder().code(307).addHeader("Location", to).build()
    /** Máy chủ cũ (trước 17/11/2026): tuyến hỏi bản mới luôn 204 cho Android. */
    private fun oldServer() = server.enqueue(MockResponse.Builder().code(204).build())
    private fun info(body: String) = server.enqueue(MockResponse.Builder().addHeader("Content-Type", "application/json").body(body).build())
    private fun sha(bytes: ByteArray) = java.security.MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

    @Test fun comparesVersionsLikeServer() {
        assertEquals(listOf(0, 2, 0), AppUpdate.parts("0.2.0"))
        assertEquals(listOf(1, 10), AppUpdate.parts(" v1.10 "))
        assertEquals(emptyList<Int>(), AppUpdate.parts("0.2.0-beta"))
        assertEquals(emptyList<Int>(), AppUpdate.parts(""))
        assertTrue(AppUpdate.isNewer("0.2.1", "0.2.0"))
        assertTrue(AppUpdate.isNewer("0.10.0", "0.9.9"))          // so theo số, không theo chữ
        assertTrue(AppUpdate.isNewer("1.0.0", "0.99.99"))
        assertTrue(AppUpdate.isNewer("0.2.0.1", "0.2.0"))
        assertFalse(AppUpdate.isNewer("0.2.0", "0.2.0"))
        assertFalse(AppUpdate.isNewer("0.1.9", "0.2.0"))          // máy chủ phát bản cũ hơn: không mời hạ bản
        assertFalse(AppUpdate.isNewer("la", "0.2.0"))             // số bản lạ nhỏ hơn mọi bản
        assertTrue(AppUpdate.isNewer("0.2.0", "la"))
    }

    @Test fun readsVersionFromApkName() {
        assertEquals("0.3.0", AppUpdate.fileVersion("BaNinQuet_0.3.0.apk"))
        assertEquals("1.12", AppUpdate.fileVersion("BaNinQuet_1.12.apk"))
        assertNull(AppUpdate.fileVersion("BaNin_0.7.0_x64-setup.exe"))
        assertNull(AppUpdate.fileVersion("BaNinQuet_.apk"))
        assertNull(AppUpdate.fileVersion("BaNinQuet_0.3.0.apk.part"))
    }

    @Test fun sizeTextUsesComma() {
        assertEquals("23,4 MB", AppUpdate.sizeText(24_536_678))
        assertEquals("0,5 MB", AppUpdate.sizeText(524_288))
    }

    @Test fun latestReadsServerInfo() {
        val hash = "AB".repeat(32)
        // url sau proxy có thể là http://127.0.0.1…: app chỉ lấy tên tệp như với Location của /bo-cai
        info("""{"version": "0.3.0", "notes": " Sửa lỗi gửi ảnh ", "pub_date": "2026-11-17T09:00:00+07:00", "size": 24536678,
            "sha256": "$hash", "url": "http://127.0.0.1:8600/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk", "moi": 1}""")
        val r = AppUpdate(base()).latest()
        assertEquals(AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", 24_536_678, hash.lowercase(), "Sửa lỗi gửi ảnh"), r)
        val req = server.takeRequest()
        assertEquals("/api/v1/ban-app/android-apk", req.url.encodedPath)
        assertEquals("0.0.0", req.url.queryParameter("ban"))          // hỏi như bản thấp nhất: máy chủ có bản là trả
        assertNull(req.headers["Authorization"])
        assertEquals(1, server.requestCount)                          // có thông tin thì không hỏi /bo-cai, không xin Range
    }

    @Test fun serverInfoWithoutHashOrSizeStillOffersRelease() {
        // ban.json phát trước khi script ghi băm: máy chủ mới vẫn trả bản + cỡ, không sha256
        info("""{"version": "0.3.0", "notes": "", "url": "/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk"}""")
        assertEquals(AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", null), AppUpdate(base()).latest())
    }

    @Test fun parseReleaseRejectsStrangeData() {
        val url = "/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk"
        assertNull(AppUpdate.parseRelease("không phải json"))
        assertNull(AppUpdate.parseRelease("[]"))
        assertNull(AppUpdate.parseRelease("""{"url": "$url"}"""))                                       // thiếu số bản
        assertNull(AppUpdate.parseRelease("""{"version": "0.3.0-beta", "url": "$url"}"""))
        assertNull(AppUpdate.parseRelease("""{"version": "0.3.0", "url": "/tep/../khac.apk"}"""))     // tên tệp lạ
        assertNull(AppUpdate.parseRelease("""{"version": "0.3.0", "url": "$url", "sha256": "abc"}"""))  // băm sai dạng
        assertNull(AppUpdate.parseRelease("""{"version": "0.3.0", "url": "$url", "size": "x"}""")!!.size)   // cỡ lạ: chỉ bỏ cỡ
    }

    @Test fun latestFailsOnStrangeServerInfo() {
        info("""{"version": "0.3.0"}""")
        try { AppUpdate(base()).latest(); fail("thiếu url phải là lỗi") } catch (e: BaNinError) { assertEquals(502, e.status) }
    }

    @Test fun latestReadsRedirectAndSize() {
        // máy chủ cũ: đọc như bản 0.2.0 — số bản ở tên tệp của Location, cỡ bằng Range, không băm, không ghi chú
        // máy chủ sau proxy có thể trả Location http://127.0.0.1…: app chỉ lấy tên tệp, tự dựng địa chỉ tải từ máy chủ đang dùng
        oldServer()
        server.enqueue(redirect("http://127.0.0.1:8600/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk"))
        server.enqueue(MockResponse.Builder().code(206).addHeader("Content-Range", "bytes 0-0/24536678").body("P").build())
        val r = AppUpdate(base()).latest()
        assertEquals(AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", 24_536_678), r)
        assertEquals("/api/v1/ban-app/android-apk", server.takeRequest().url.encodedPath)
        assertEquals("/api/v1/ban-app/android-apk/bo-cai", server.takeRequest().url.encodedPath)
        val sizeReq = server.takeRequest()
        assertEquals("/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk", sizeReq.url.encodedPath)
        assertEquals("bytes=0-0", sizeReq.headers["Range"])
        assertNull(sizeReq.headers["Authorization"])              // tuyến không cần đăng nhập: không gửi phiên
    }

    @Test fun latestWithoutRangeSupportUsesContentLength() {
        oldServer()
        server.enqueue(redirect("/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk"))
        server.enqueue(MockResponse.Builder().body("12345").build())
        assertEquals(5L, AppUpdate(base()).latest()?.size)
    }

    @Test fun latestSizeUnknownStillOffersRelease() {
        oldServer()
        server.enqueue(redirect("/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk"))
        server.enqueue(MockResponse.Builder().code(500).build())
        assertEquals(AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", null), AppUpdate(base()).latest())
    }

    @Test fun latestNullWhenNothingPublished() {
        oldServer()                                                    // máy chủ mới chưa phát gì cũng trả 204
        server.enqueue(MockResponse.Builder().code(404).body("""{"loi": "Máy chủ chưa phát hành bản app nào.", "ma": "khong_co"}""").build())
        assertNull(AppUpdate(base()).latest())
    }

    @Test fun latestFailsOnServerErrorOrStrangeName() {
        server.enqueue(MockResponse.Builder().code(502).build())
        oldServer()
        server.enqueue(redirect("/api/v1/ban-app/android-apk/tep/khac.apk"))
        val u = AppUpdate(base())
        try { u.latest(); fail("502 phải là lỗi") } catch (e: BaNinError) { assertEquals(502, e.status) }
        try { u.latest(); fail("tên tệp lạ phải là lỗi") } catch (e: BaNinError) { assertTrue(e.network) }
    }

    @Test fun latestFailsWhenServerUnreachable() {
        val b = base(); server.close()
        try { AppUpdate(b, timeoutSec = 2).latest(); fail("mất mạng phải là lỗi") } catch (e: BaNinError) { assertEquals(0, e.status) }
    }

    @Test fun downloadsApkThroughPartFile() {
        val bytes = ByteArray(200_000) { (it % 251).toByte() }
        server.enqueue(MockResponse.Builder().body(Buffer().write(bytes)).build())
        val dest = File(dir, "update/BaNinQuet_0.3.0.apk")
        var seen = 0L
        AppUpdate(base()).download(AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", bytes.size.toLong()), dest) { seen = it }
        assertArrayEquals(bytes, dest.readBytes())
        assertEquals(bytes.size.toLong(), seen)
        assertFalse(File(dir, "update/BaNinQuet_0.3.0.apk.part").exists())
        assertEquals("/api/v1/ban-app/android-apk/tep/BaNinQuet_0.3.0.apk", server.takeRequest().url.encodedPath)
    }

    @Test fun downloadChecksHashWhenServerGivesOne() {
        val bytes = ByteArray(200_000) { (it % 251).toByte() }
        server.enqueue(MockResponse.Builder().body(Buffer().write(bytes)).build())
        val dest = File(dir, "update/BaNinQuet_0.3.0.apk")
        AppUpdate(base()).download(AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", bytes.size.toLong(), sha(bytes)), dest)
        assertArrayEquals(bytes, dest.readBytes())
        assertTrue(AppUpdate.matches(dest, sha(bytes)))
        assertTrue(AppUpdate.matches(dest, null))                       // máy chủ cũ không cho băm: coi như khớp
        assertFalse(AppUpdate.matches(dest, "0".repeat(64)))
    }

    @Test fun downloadHashMismatchLeavesNoFile() {
        // đủ byte nhưng khác tệp máy chủ ghi băm (hỏng dọc đường, proxy thay): lỗi riêng, không để lại tệp, không đụng tệp đã có
        server.enqueue(MockResponse.Builder().body(Buffer().write(ByteArray(1000) { 1 })).build())
        val dest = File(dir, "BaNinQuet_0.3.0.apk").apply { writeText("bản tải lần trước") }
        try {
            AppUpdate(base()).download(AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", 1000, sha(ByteArray(1000))), dest)
            fail("sai băm phải là lỗi")
        } catch (e: BaNinError) { assertEquals(AppUpdate.HASH_MISMATCH, e.code) }
        assertFalse(File(dir, "BaNinQuet_0.3.0.apk.part").exists())
        assertEquals("bản tải lần trước", dest.readText())
    }

    @Test fun downloadCutShortLeavesNoFile() {
        server.enqueue(MockResponse.Builder().body(Buffer().write(ByteArray(300_000))).onResponseBody(SocketEffect.ShutdownConnection).build())
        server.enqueue(MockResponse.Builder().code(404).build())
        val dest = File(dir, "BaNinQuet_0.3.0.apk").apply { writeText("bản tải lần trước") }
        val u = AppUpdate(base())
        val r = AppUpdate.Release("0.3.0", "BaNinQuet_0.3.0.apk", 300_000)
        try { u.download(r, dest); fail("đứt giữa chừng phải là lỗi") } catch (e: BaNinError) { assertEquals(0, e.status) }
        try { u.download(r, dest); fail("404 phải là lỗi") } catch (e: BaNinError) { assertEquals(404, e.status) }
        assertFalse(File(dir, "BaNinQuet_0.3.0.apk.part").exists())
        assertEquals("bản tải lần trước", dest.readText())          // tải hỏng không đụng tệp đã có
    }

    /** Số bản ghi một nơi: dòng `versionName` mà script phát hành của máy chủ đọc; mã bản tính từ đó nên bản sau cài đè được bản trước. */
    @Test fun buildVersionHasOneSource() {
        val gradle = File("build.gradle.kts").readText()
        // đúng biểu thức của trung_tam/trien_khai/phat_hanh_android.py (lấy chỗ khớp đầu tiên)
        val name = Regex("""versionName\s*=\s*"([^"]+)"""").find(gradle)!!.groupValues[1]
        assertEquals(BuildConfig.VERSION_NAME, name)
        assertFalse("mã bản không được ghi số cứng", Regex("""versionCode\s*=\s*\d""").containsMatchIn(gradle))
        val (major, minor, patch) = AppUpdate.parts(name)
        assertEquals(major * 10000 + minor * 100 + patch, BuildConfig.VERSION_CODE)
        assertTrue("bản đã phát 0.1.0 mang mã 1: bản này phải lớn hơn để cài đè", BuildConfig.VERSION_CODE > 1)
        assertEquals("BaNinQuet_$name.apk".let(AppUpdate::fileVersion), name)       // tên tệp script đặt đọc lại ra đúng số bản
    }
}
