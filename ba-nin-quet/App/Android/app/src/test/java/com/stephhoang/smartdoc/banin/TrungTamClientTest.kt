package com.stephhoang.smartdoc.banin

import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Máy chủ trung tâm: liên kết ghép trong mã QR, đường gọi + phiên Bearer + khóa gửi lặp, JSON hồ sơ đọc bằng BaNinProtocol. */
class TrungTamClientTest {
    private val server = MockWebServer()
    private val code = "abcdefghijklmnopqrstuvwxyz012345"

    @After fun tearDown() { server.close() }

    private fun base(): String { server.start(); return server.url("/").toString().trimEnd('/') }
    private fun json(s: String, code: Int = 200) = MockResponse.Builder().code(code).body(s).addHeader("Content-Type", "application/json").build()
    private val caseJson = """{"id": 7, "thon": "Thôn Một", "ma": null, "ma_goi_y": null, "can_kiem": false, "trang_thai": "dang_chup",
        "ten_trang_thai": "Đang chụp", "rev": 1, "mo_lai": false, "thieu": "thiếu GCN · thiếu GT", "trang": [], "gt_chep_tu": null}"""

    @Test fun readsCentralLink() {
        assertEquals(BaNinProtocol.CentralLink("https://129-221-140-229.sslip.io", code),
            BaNinProtocol.centralLink("https://129-221-140-229.sslip.io/?ghep=$code"))
        assertEquals(BaNinProtocol.CentralLink("http://127.0.0.1:8650", code), BaNinProtocol.centralLink(" http://127.0.0.1:8650/?ghep=$code "))
        assertNull(BaNinProtocol.centralLink("https://192.168.1.9:8510/?pin=1234"))           // mã của máy chủ 8510
        assertNull(BaNinProtocol.centralLink("https://may.chu/?ghep=ngan"))                   // mã quá ngắn
        assertNull(BaNinProtocol.centralLink("may.chu/?ghep=$code"))                          // không phải liên kết
        assertNull(BaNinProtocol.pairingFromQr("https://may.chu/?ghep=$code"))                // không bị nhận nhầm là mã 8510
    }

    @Test fun pairsWithCodeThenSendsCase() {
        server.enqueue(json("""{"phien": "tok123", "het_han_luc": "x", "thiet_bi_id": 5, "dia_ban_id": 3, "nguoi": {"email": "a@gmail.com"}}"""))
        val b = base()
        val s = TrungTamClient.pairWithCode(b, code, "Máy thử", null)
        assertEquals(TrungTamClient.Companion.Session("tok123", 3, 5, "a@gmail.com"), s)
        val pairReq = server.takeRequest()
        assertEquals("/api/v1/dang-nhap/ma-ghep", pairReq.url.encodedPath)
        val pairBody = Json.parseToJsonElement(pairReq.body!!.utf8()).jsonObject
        assertEquals(code, pairBody["ma"]!!.jsonPrimitive.content)
        assertEquals("android", pairBody["thiet_bi"]!!.jsonObject["loai"]!!.jsonPrimitive.content)

        val c = TrungTamClient(b, s.token, s.areaId!!)
        server.enqueue(json(caseJson, 201))
        val created = c.create("Thôn Một", "tn-tao-1")
        assertEquals("7", created.id)
        assertTrue(created.open)
        val r = server.takeRequest()
        assertEquals("/api/v1/dia-ban/3/tiep-nhan", r.url.encodedPath)
        assertEquals("Bearer tok123", r.headers["Authorization"])
        assertEquals("tn-tao-1", r.headers["Idempotency-Key"])

        server.enqueue(json("""{"trang": {"id": 11, "loai": "GCN", "stt": 1, "rong": 1600, "cao": 1200, "canh_bao": ["ảnh mờ"]}, "rev": 2, "da_co": false}"""))
        val up = c.upload("7", "GCN", byteArrayOf(1, 2, 3), "sd-op-000001", null)
        assertEquals("11", up.page.id); assertEquals(2, up.rev); assertEquals(listOf("ảnh mờ"), up.page.warnings)
        val u = server.takeRequest()
        assertEquals("/api/v1/tiep-nhan/7/trang", u.url.encodedPath)
        assertTrue(u.body!!.utf8().contains("sd-op-000001"))

        server.enqueue(json(caseJson.replace("\"rev\": 1", "\"rev\": 3")))
        c.setCode("7", "AB 12345678", 2)
        val m = server.takeRequest()
        assertEquals("PUT", m.method); assertEquals("/api/v1/tiep-nhan/7/ma", m.url.encodedPath)

        server.enqueue(json("""{"rev": 4}"""))
        assertEquals(4, c.deletePage("7", "11"))
        assertEquals("DELETE", server.takeRequest().method)
    }

    @Test fun errorsKeepServerSentence() {
        server.enqueue(json("""{"loi": "Phiên đăng nhập đã hết hạn", "ma": "chua_dang_nhap"}""", 401))
        val b = base()
        val e = runCatching { TrungTamClient(b, "t", 1).case("1") }.exceptionOrNull() as BaNinError
        assertTrue(e.needsPairing)
        assertEquals("Phiên đăng nhập đã hết hạn", e.message)
        server.enqueue(json("""[{"id": 1, "ten": "Thôn Một"}, {"id": 2, "ten": "Thôn Hai"}]"""))
        assertEquals(listOf("Thôn Một", "Thôn Hai"), TrungTamClient(b, "t", 1).villages())
    }

    @Test fun readsAreaConfigOfPairedArea() {
        val cfg = """{"phien_ban": 1, "tao_luc": "2026-11-16T09:00:00", "dang_lam": "tinh_t/xa_q", "dia_ban": [{"ma": "tinh_t/xa_q",
            "tinh": "Tỉnh T", "xa": "Xã Q", "cap_xa": "Xã", "ma_xa": "99999", "xa_moi": "Xã Q", "tinh_moi": "Tỉnh T", "xa_cu": [],
            "thon": ["Thôn Một"], "to_ban_do": {"Thôn Một": ["12"]}, "thon_cu": {}, "thon_doi": {}, "quy_doi_to": null}]}"""
        server.enqueue(json(cfg))
        val b = base()
        val out = TrungTamClient(b, "t", 3).areaConfig()
        assertEquals("/api/v1/dia-ban/3/cau-hinh-app", server.takeRequest().url.encodedPath)
        val read = com.stephhoang.smartdoc.core.form.AreaConfig.read(out)        // app đọc được đúng như bản của 8510
        assertEquals("tinh_t/xa_q", read.current)
        assertEquals(listOf("tinh_t/xa_q"), read.areas.map { it.code })
    }
}
