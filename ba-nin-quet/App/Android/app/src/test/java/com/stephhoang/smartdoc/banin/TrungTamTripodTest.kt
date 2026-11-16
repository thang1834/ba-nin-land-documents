package com.stephhoang.smartdoc.banin

import kotlinx.coroutines.runBlocking
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Vòng chế độ tripod với máy chủ giả: bật → hỏi lệnh → chụp + gửi; mất mạng thì hỏi lại; máy khác bật tripod thì dừng. */
class TrungTamTripodTest {
    private val server = MockWebServer()

    @After fun tearDown() { server.close() }

    private fun client(): TrungTamClient { server.start(); return TrungTamClient(server.url("/").toString().trimEnd('/'), "t", 3) }
    private fun json(s: String, code: Int = 200) = MockResponse.Builder().code(code).body(s).addHeader("Content-Type", "application/json").build()
    private val replaced = json("""{"loi": "Điện thoại khác vừa bật chế độ tripod — máy này đã thoát chế độ tripod.", "ma": "bi_thay"}""", 409)

    @Test fun shootsOnCommandUntilReplaced() = runBlocking {
        val c = client()
        server.enqueue(json("""{"ok": true, "thay": "Máy cũ"}"""))
        server.enqueue(json("""{"lenh": null}"""))                                   // hết lượt chờ → hỏi lại
        server.enqueue(json("""{"lenh": {"id": "l1", "kieu": "ho_so", "nhan": "AB 12345678 · GCN trang 2"}}"""))
        server.enqueue(json("""{"ok": true, "nhan": "AB 12345678 · GCN trang 2", "anh_goc": {"rong": 4, "cao": 3}}"""))
        server.enqueue(json("""{"lenh": {"id": "l2", "kieu": "don", "nhan": "Đơn 1.2.3 · mặt trước"}}"""))
        server.enqueue(json("""{"loi": "Lệnh chụp này đã hết hạn — ảnh không được nhận", "ma": "het_han"}""", 409))
        server.enqueue(replaced)
        val shot = mutableListOf<String>()
        val seen = mutableListOf<TrungTamTripod.Ui>()
        val why = TrungTamTripod(c, retryMs = 0).run(4000, 3000, { shot += it.id; byteArrayOf(9, 9) }) { seen += it }
        assertEquals("Điện thoại khác vừa bật chế độ tripod — máy này đã thoát chế độ tripod.", why)
        assertEquals(listOf("l1", "l2"), shot)
        val paths = (1..7).map { server.takeRequest().url.encodedPath }
        assertEquals(listOf("/api/v1/dia-ban/3/tripod/bat", "/api/v1/dia-ban/3/tripod/lenh", "/api/v1/dia-ban/3/tripod/lenh",
            "/api/v1/tripod/lenh/l1/anh", "/api/v1/dia-ban/3/tripod/lenh", "/api/v1/tripod/lenh/l2/anh", "/api/v1/dia-ban/3/tripod/lenh"), paths)
        assertTrue(seen.any { it.last == "Đã thay máy tripod trước (Máy cũ)" })
        assertTrue(seen.any { it.label == "AB 12345678 · GCN trang 2" && it.line == "Đang chụp…" })
        assertTrue(seen.any { it.last == "Đã gửi: AB 12345678 · GCN trang 2" && !it.warn })
        assertTrue(seen.any { it.warn && it.last!!.startsWith("Đơn 1.2.3 · mặt trước: lệnh đã hết hạn") })     // het_han: bỏ qua, hỏi tiếp
    }

    @Test fun networkErrorRetriesAndShowsOffline() = runBlocking {
        val c = client()
        server.enqueue(json("""{"ok": true, "thay": ""}"""))
        server.enqueue(json("""{"loi": "Máy chủ bận"}""", 503))                      // lỗi mạng / máy chủ: chờ rồi hỏi lại
        server.enqueue(json("""{"lenh": null}"""))
        server.enqueue(replaced)
        val seen = mutableListOf<TrungTamTripod.Ui>()
        TrungTamTripod(c, retryMs = 0).run(1, 1, { error("không được gọi") }) { seen += it }
        assertEquals(4, server.requestCount)
        val offline = seen.indexOfFirst { it.offline && it.line == TrungTamTripod.OFFLINE }
        assertTrue(offline >= 0)
        assertTrue(seen.drop(offline + 1).any { !it.offline && it.line == TrungTamTripod.WAITING })          // có lại mạng
    }

    @Test fun captureFailureIsReportedToComputer() = runBlocking {
        val c = client()
        server.enqueue(json("""{"ok": true, "thay": ""}"""))
        server.enqueue(json("""{"lenh": {"id": "l9", "kieu": "ho_so", "nhan": "AB 1 · GT trang 1"}}"""))
        server.enqueue(json("""{"ok": true}"""))
        server.enqueue(replaced)
        val seen = mutableListOf<TrungTamTripod.Ui>()
        TrungTamTripod(c, retryMs = 0).run(1, 1, { throw IllegalStateException("máy ảnh báo lỗi 2") }) { seen += it }
        server.takeRequest(); server.takeRequest()
        val err = server.takeRequest()
        assertEquals("/api/v1/tripod/lenh/l9/loi", err.url.encodedPath)
        assertTrue(err.body!!.utf8().contains("Điện thoại không chụp được (máy ảnh báo lỗi 2)"))
        assertTrue(seen.any { it.warn && it.last == "AB 1 · GT trang 1: Điện thoại không chụp được (máy ảnh báo lỗi 2)" })
    }

    @Test fun expiredSessionStopsAtStart() = runBlocking {
        val c = client()
        server.enqueue(json("""{"loi": "Phiên đăng nhập đã hết hạn", "ma": "chua_dang_nhap"}""", 401))
        assertEquals("Phiên đăng nhập đã hết hạn", TrungTamTripod(c, retryMs = 0).run(1, 1, { byteArrayOf() }) {})
        assertEquals(1, server.requestCount)
    }

    @Test fun offCancelsPendingPollThenTurnsOff() {
        val c = client()
        server.enqueue(json("""{"ok": true}"""))
        TrungTamTripod(c).off()
        assertEquals("/api/v1/dia-ban/3/tripod/tat", server.takeRequest().url.encodedPath)
    }
}
