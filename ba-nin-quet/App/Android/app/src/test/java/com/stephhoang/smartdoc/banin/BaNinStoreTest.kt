package com.stephhoang.smartdoc.banin

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** Ghép nối lưu trên máy: chỉ còn máy chủ trung tâm; ghép nối cũ của máy chủ 8510 (đã bỏ) đọc ra như chưa ghép, không lỗi. */
class BaNinStoreTest {
    private val dir: File = Files.createTempDirectory("banin-store").toFile()

    @After fun clean() { dir.deleteRecursively() }

    @Test fun oldEightFiveTenPairingReadsAsUnpaired() {
        File(dir, "ghep_noi.json").writeText("""{"baseUrl": "https://192.168.1.9:8510", "caPem": "-----BEGIN CERTIFICATE-----", "cookie": "gtdd_tb=x",
            "deviceName": "Máy thử", "area": "Xã Q", "village": "Thôn Một", "autoSend": true, "central": false}""")
        val s = BaNinStore(dir).settings()
        assertFalse(s.paired)
        assertNull(s.baseUrl)
        assertEquals(BaNinStore.Settings(), s)
        // bản lưu không có trường central (app trước khi có máy chủ trung tâm) cũng vậy
        File(dir, "ghep_noi.json").writeText("""{"baseUrl": "https://192.168.1.9:8510", "cookie": "gtdd_tb=x"}""")
        assertFalse(BaNinStore(dir).settings().paired)
        // file hỏng: chưa ghép
        File(dir, "ghep_noi.json").writeText("{")
        assertFalse(BaNinStore(dir).settings().paired)
    }

    @Test fun oldServerNameReadsAsNewKeepingSession() {
        // máy đã đăng nhập bằng tên sslip.io: đọc ra app.banin.id.vn, giữ phiên / địa bàn — không phải đăng nhập lại
        val store = BaNinStore(dir)
        store.save(BaNinStore.Settings("https://129-221-140-229.sslip.io", "Máy thử", "Xã Q", null, false, token = "tok", areaId = 3, deviceId = 5))
        val s = store.settings()
        assertEquals("https://app.banin.id.vn", s.baseUrl)
        assertEquals("tok", s.token)
        assertTrue(s.paired)
        assertEquals("https://may.chu", BaNinProtocol.currentServer("https://may.chu"))   // máy chủ khác giữ nguyên
    }

    @Test fun centralPairingRoundTrips() {
        val store = BaNinStore(dir)
        val s = BaNinStore.Settings("https://may.chu", "Máy thử", "Xã Q", "Thôn Một", true, token = "tok", areaId = 3, deviceId = 5,
            email = "a@gmail.com")
        store.save(s)
        assertEquals(s, store.settings())
        assertTrue(store.settings().paired)
        // phiên hết hạn: còn địa chỉ (hiện "Cần ghép nối lại") nhưng chưa ghép
        store.save(s.copy(token = null))
        assertFalse(store.settings().paired)
        assertEquals("https://may.chu", store.settings().baseUrl)
    }

    @Test fun autoSendOnByDefaultOnceThenKeepsChoice() {
        // chưa ghép / file của bản cũ có "Tự gửi" tắt (tắt sẵn ngày trước): lên bản này thì bật
        assertTrue(BaNinStore(dir).settings().autoSend)
        File(dir, "ghep_noi.json").writeText("""{"baseUrl": "https://may.chu", "deviceName": "Máy thử", "area": "Xã Q", "village": "Thôn Một",
            "autoSend": false, "central": true, "token": "tok", "areaId": "3"}""")
        assertTrue(BaNinStore(dir).settings().autoSend)
        // người dùng tắt lại sau đó: giữ tắt
        val store = BaNinStore(dir)
        store.save(store.settings().copy(autoSend = false))
        assertFalse(BaNinStore(dir).settings().autoSend)
        assertTrue(BaNinStore(dir).settings().paired)
    }
}
