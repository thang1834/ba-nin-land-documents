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
        // cả hai tên của máy chủ: tên cũ sslip.io đọc ra tên mới (cùng máy, cùng phiên)
        assertEquals(BaNinProtocol.CentralLink("https://app.banin.id.vn", code), BaNinProtocol.centralLink("https://app.banin.id.vn/?ghep=$code"))
        assertEquals(BaNinProtocol.CentralLink("https://app.banin.id.vn", code),
            BaNinProtocol.centralLink("https://129-221-140-229.sslip.io/?ghep=$code"))
        assertEquals(BaNinProtocol.CentralLink("http://127.0.0.1:8650", code), BaNinProtocol.centralLink(" http://127.0.0.1:8650/?ghep=$code "))
        assertNull(BaNinProtocol.centralLink("https://192.168.1.9:8510/?pin=1234"))           // mã của máy chủ 8510
        assertNull(BaNinProtocol.centralLink("https://may.chu/?ghep=ngan"))                   // mã quá ngắn
        assertNull(BaNinProtocol.centralLink("may.chu/?ghep=$code"))                          // không phải liên kết
        assertNull(BaNinProtocol.centralLink("001099000001|123456789|Nguyễn Văn Mẫu|01011990"))  // QR căn cước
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

    @Test fun caseAndFormJobs() {
        val b = base()
        val c = TrungTamClient(b, "t", 3)
        server.enqueue(json("""{"ngay": "2026-11-16", "ho_so": [{"id": 9, "ma": "AB 1", "thon": "Thôn Một", "tao_luc": "x", "so_gt": 2,
            "thiet_bi": "Máy B", "cua_toi": false, "thieu": ""}]}"""))
        val bs = c.supplementList()
        assertEquals("/api/v1/dia-ban/3/tiep-nhan/bo-sung", server.takeRequest().url.encodedPath)
        assertEquals(BaNinProtocol.Other("9", "AB 1", "Thôn Một", "x", 2, "Máy B", false, ""), bs.single())
        server.enqueue(json("""{"ho_so": []}"""))
        assertTrue(c.gtSources("7").isEmpty())
        assertEquals("/api/v1/tiep-nhan/7/nguon-gt", server.takeRequest().url.encodedPath)
        server.enqueue(json(caseJson))
        c.useGt("7", "9", 4)
        val g = server.takeRequest()
        assertEquals("POST", g.method); assertEquals("/api/v1/tiep-nhan/7/gt-tu/9", g.url.encodedPath)
        server.enqueue(json("""{"id": 5, "rev": 2, "anh": {"truoc": {"cat": true}}, "cccd": {"so": "0", "ho_ten": "A", "nguon": "qr"}}"""))
        val f = c.formSession()
        assertEquals("/api/v1/dia-ban/3/don-mo", server.takeRequest().url.encodedPath)
        assertEquals("5", f.id); assertEquals(true to emptyList<String>(), f.photos["truoc"])
        server.enqueue(json("""{"id": 5, "rev": 3, "anh": {}, "cccd": {"so": "", "ho_ten": "", "nguon": ""}}"""))
        c.formPhoto("5", "chu_ky", byteArrayOf(1), png = true)
        val p = server.takeRequest()
        assertEquals("/api/v1/don-mo/5/anh", p.url.encodedPath); assertTrue(p.body!!.utf8().contains("chu_ky"))
        server.enqueue(json("""{"ds": [{"id": 8, "ho_ten": "B", "ma": "1.2.3", "thon": "Thôn Hai", "so_thua": 1, "ngay": "16/11/2026"}]}"""))
        assertEquals(BaNinProtocol.LateSign("8", "B", "1.2.3", "Thôn Hai", 1, "16/11/2026"), c.lateSignList().single())
        assertEquals("/api/v1/dia-ban/3/don/chua-ky", server.takeRequest().url.encodedPath)
        server.enqueue(json("""{"ma": "1.2.3", "cho_ghep": true}"""))
        c.lateSign("8", byteArrayOf(2))
        assertEquals("/api/v1/don/8/chu-ky-cho", server.takeRequest().url.encodedPath)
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

    @Test fun tripodCalls() {
        val b = base()
        val c = TrungTamClient(b, "t", 3)
        server.enqueue(json("""{"ok": true, "thay": "Máy cũ"}"""))
        assertEquals("Máy cũ", c.tripodOn(4000, 3000))
        val on = server.takeRequest()
        assertEquals("POST", on.method); assertEquals("/api/v1/dia-ban/3/tripod/bat", on.url.encodedPath)
        assertEquals("Bearer t", on.headers["Authorization"])
        val onBody = Json.parseToJsonElement(on.body!!.utf8()).jsonObject
        assertEquals(4000, onBody["rong"]!!.jsonPrimitive.content.toInt()); assertEquals(3000, onBody["cao"]!!.jsonPrimitive.content.toInt())
        assertEquals("anh", onBody["kieu"]!!.jsonPrimitive.content)
        server.enqueue(json("""{"ok": true, "thay": ""}"""))
        assertEquals("", c.tripodOn(1, 1)); server.takeRequest()

        server.enqueue(json("""{"lenh": null}"""))
        assertNull(c.tripodNext())
        val poll = server.takeRequest()
        assertEquals("GET", poll.method); assertEquals("/api/v1/dia-ban/3/tripod/lenh", poll.url.encodedPath)
        server.enqueue(json("""{"lenh": {"id": "a1b2", "kieu": "ho_so", "nhan": "AB 12345678 · GCN trang 2"}}"""))
        assertEquals(TrungTamClient.TripodCommand("a1b2", "ho_so", "AB 12345678 · GCN trang 2"), c.tripodNext())
        server.takeRequest()

        server.enqueue(json("""{"ok": true, "nhan": "AB 12345678 · GCN trang 2", "anh_goc": {"rong": 4000, "cao": 3000, "kieu": "anh", "kb": 1}}"""))
        assertEquals("AB 12345678 · GCN trang 2", c.tripodPhoto("a1b2", byteArrayOf(1, 2, 3)))
        val photo = server.takeRequest()
        assertEquals("/api/v1/tripod/lenh/a1b2/anh", photo.url.encodedPath)
        assertTrue(photo.headers["Content-Type"]!!.startsWith("multipart/form-data"))
        val parts = photo.body!!.utf8()
        assertTrue(parts.contains("name=\"anh\"") && parts.contains("image/jpeg"))
        assertTrue(Regex("name=\"kieu\"[^-]*?\r\n\r\nanh\r\n").containsMatchIn(parts))     // trường kieu=anh

        server.enqueue(json("""{"ok": true}"""))
        c.tripodError("a1b2", "Điện thoại không chụp được")
        val err = server.takeRequest()
        assertEquals("/api/v1/tripod/lenh/a1b2/loi", err.url.encodedPath)
        assertEquals("Điện thoại không chụp được", Json.parseToJsonElement(err.body!!.utf8()).jsonObject["loi"]!!.jsonPrimitive.content)

        server.enqueue(json("""{"ok": true}"""))
        c.tripodOff()
        val off = server.takeRequest()
        assertEquals("POST", off.method); assertEquals("/api/v1/dia-ban/3/tripod/tat", off.url.encodedPath)
    }

    @Test fun tripodErrorsCarryCode() {
        val b = base()
        val c = TrungTamClient(b, "t", 3)
        server.enqueue(json("""{"loi": "Điện thoại khác vừa bật chế độ tripod", "ma": "bi_thay"}""", 409))
        val e = runCatching { c.tripodNext() }.exceptionOrNull() as BaNinError
        assertEquals(409, e.status); assertEquals("bi_thay", e.code); assertEquals("Điện thoại khác vừa bật chế độ tripod", e.message)
        server.enqueue(json("""{"loi": "Lệnh chụp này đã hết hạn", "ma": "het_han"}""", 409))
        val h = runCatching { c.tripodPhoto("x", byteArrayOf(1)) }.exceptionOrNull() as BaNinError
        assertEquals("het_han", h.code)
    }

    @Test fun signsInWithGoogleThenListsAreas() {
        server.enqueue(json("""{"phien": "tokG", "het_han_luc": "x", "thiet_bi_id": 8, "nguoi": {"id": 2, "email": "a@gmail.com",
            "ho_ten": "A", "vai": "nhan_vien"}}"""))
        val b = base()
        val s = TrungTamClient.signInWithGoogle(b, "id.token.gia", "Máy thử", 5)
        assertEquals(TrungTamClient.Companion.Session("tokG", null, 8, "a@gmail.com"), s)        // không kèm địa bàn
        val r = server.takeRequest()
        assertEquals("POST", r.method); assertEquals("/api/v1/dang-nhap/google", r.url.encodedPath)
        val body = Json.parseToJsonElement(r.body!!.utf8()).jsonObject
        assertEquals("id.token.gia", body["id_token"]!!.jsonPrimitive.content)
        assertEquals("android", body["thiet_bi"]!!.jsonObject["loai"]!!.jsonPrimitive.content)
        assertEquals("Máy thử", body["thiet_bi"]!!.jsonObject["ten"]!!.jsonPrimitive.content)
        assertEquals(5, body["thiet_bi_id"]!!.jsonPrimitive.content.toInt())

        server.enqueue(json("""[{"id": 3, "ma": "tinh_t/xa_q", "ten_tinh": "Tỉnh T", "ten_xa": "Xã Q", "ma_xa": "1", "phien_ban": 1, "so_thon": 2},
            {"id": 4, "ma": "tinh_t/xa_p", "ten_tinh": "Tỉnh T", "ten_xa": "Xã P", "ma_xa": "2", "phien_ban": 1, "so_thon": 0}]"""))
        assertEquals(listOf(TrungTamClient.Companion.Area(3, "tinh_t/xa_q", "Tỉnh T", "Xã Q"), TrungTamClient.Companion.Area(4, "tinh_t/xa_p", "Tỉnh T", "Xã P")),
            TrungTamClient.areas(b, s.token))
        val a = server.takeRequest()
        assertEquals("/api/v1/dia-ban", a.url.encodedPath); assertEquals("Bearer tokG", a.headers["Authorization"])
        server.enqueue(json("[]"))
        assertTrue(TrungTamClient.areas(b, s.token).isEmpty())
    }

    @Test fun googleSignInNotGrantedKeepsServerSentence() {
        server.enqueue(json("""{"loi": "Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.", "ma": "chua_duoc_cap"}""", 403))
        val b = base()
        val e = runCatching { TrungTamClient.signInWithGoogle(b, "id.token.gia", "Máy thử", null) }.exceptionOrNull() as BaNinError
        assertEquals(403, e.status); assertEquals("chua_duoc_cap", e.code)
        assertEquals("Gmail này chưa được cấp quyền dùng hệ thống — nhờ quản trị thêm.", e.message)
        val body = Json.parseToJsonElement(server.takeRequest().body!!.utf8()).jsonObject
        assertNull(body["thiet_bi_id"])                                                                  // máy chưa có thiết bị: không gửi
    }

    @Test fun signOutEndsSession() {
        server.enqueue(json("""{"ok": true}"""))
        val b = base()
        TrungTamClient(b, "t", 3).signOut()
        val r = server.takeRequest()
        assertEquals("POST", r.method); assertEquals("/api/v1/dang-xuat", r.url.encodedPath); assertEquals("Bearer t", r.headers["Authorization"])
    }

    @Test fun normalizesServerAddress() {
        assertEquals("https://app.banin.id.vn", BaNinService.normalizeServer(" https://129-221-140-229.sslip.io/ "))
        assertEquals("https://app.banin.id.vn", BaNinService.normalizeServer("app.banin.id.vn"))
        assertEquals("https://may.chu", BaNinService.normalizeServer("may.chu"))
        assertEquals("http://127.0.0.1:8650", BaNinService.normalizeServer("http://127.0.0.1:8650"))
        assertNull(BaNinService.normalizeServer(""))
        assertNull(BaNinService.normalizeServer("https://may.chu/?ghep=abc"))
        assertNull(BaNinService.normalizeServer("ftp://may.chu"))
    }

    @Test fun mapCallsAskViewAndKeepRawJson() {
        val b = base()
        val c = TrungTamClient(b, "t", 3)
        server.enqueue(json("""{"xem": {"cach": "hai_cap", "bo": "", "ten": "Tờ 2 cấp"}, "to": []}"""))
        assertTrue(c.mapList(null).contains("Tờ 2 cấp"))
        val a = server.takeRequest()
        assertEquals("/api/v1/dia-ban/3/ban-do/dien-thoai", a.url.encodedPath)
        assertNull(a.url.queryParameter("cach"))                     // mặc định của máy chủ: tờ 2 cấp nếu có
        assertEquals("Bearer t", a.headers["Authorization"])
        server.enqueue(json("""{"to": []}"""))
        c.mapList(com.stephhoang.smartdoc.core.map.ServerView(false, "bac_gia"))
        val one = server.takeRequest()
        assertEquals("", one.url.queryParameter("cach"))
        assertEquals("bac_gia", one.url.queryParameter("bo"))
        server.enqueue(json("""{"to": [{"to": "25"}]}"""))
        assertEquals("""{"to": [{"to": "25"}]}""", c.mapSheets(listOf("1", "25"), com.stephhoang.smartdoc.core.map.ServerView.TWO_LEVEL))
        val sh = server.takeRequest()
        assertEquals("/api/v1/dia-ban/3/ban-do/dien-thoai/to", sh.url.encodedPath)
        assertEquals("1,25", sh.url.queryParameter("so_to"))
        assertEquals("hai_cap", sh.url.queryParameter("cach"))
        assertNull(sh.url.queryParameter("bo"))
        server.enqueue(json("""{"chi_tiet": "Không có tờ này — tải lại danh sách tờ.", "ma": "du_lieu_sai"}""", 422))
        val e = runCatching { c.mapSheets(listOf("99"), com.stephhoang.smartdoc.core.map.ServerView.TWO_LEVEL) }.exceptionOrNull() as BaNinError
        assertEquals(422, e.status)
    }
}
