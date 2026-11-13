package com.stephhoang.smartdoc.banin

import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import okhttp3.tls.HandshakeCertificates
import okhttp3.tls.HeldCertificate
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Test

class BaNinClientTest {
    private val server = MockWebServer()

    @After fun stop() { server.close() }

    private fun json(code: Int, body: String, vararg headers: Pair<String, String>) =
        MockResponse.Builder().code(code).body(body).addHeader("Content-Type", "application/json")
            .apply { headers.forEach { addHeader(it.first, it.second) } }.build()

    private val caseJson = """{"id":"hs1","thon":"An Đức","ma":null,"ma_goi_y":null,"can_kiem":false,"trang_thai":"dang_chup",
        "ten_trang_thai":"Đang chụp","rev":1,"mo_lai":false,"thieu":"","trang":[],"gt_chep_tu":null}"""

    @Test fun pairsKeepsCookieAndSendsMarkers() {
        server.enqueue(json(200, """{"thiet_bi":{"id":"tb1","ten":"Điện thoại A"}}""",
            "Set-Cookie" to "gtdd_tb=tb1.abcdef; HttpOnly; Max-Age=43200; Path=/; SameSite=lax"))
        server.enqueue(json(200, caseJson))
        server.enqueue(json(200, """{"trang":{"id":"t1","loai":"GCN","stt":1,"rong":10,"cao":10},"rev":2,"da_co":false}"""))
        server.start()
        val c = BaNinClient(server.url("/").toString().trimEnd('/'), null, null)
        assertEquals("Điện thoại A", c.pair("1234", "Điện thoại A"))
        assertEquals("gtdd_tb=tb1.abcdef", c.cookie)
        val pairReq = server.takeRequest()
        assertEquals("1", pairReq.headers["X-GTDD"])
        assertNull(pairReq.headers["Cookie"])
        assertTrue(pairReq.body!!.utf8().contains("\"pin\":\"1234\""))

        assertEquals("hs1", c.create("An Đức").id)
        val createReq = server.takeRequest()
        assertEquals("gtdd_tb=tb1.abcdef", createReq.headers["Cookie"])
        assertEquals("1", createReq.headers["X-GTDD"])

        val up = c.upload("hs1", "GCN", ByteArray(5000) { 1 }, "sd-12345678-abcdef", "t0")
        assertEquals("t1", up.page.id)
        val upReq = server.takeRequest()
        // máy chủ từ chối gửi kiểu chunked: phải có Content-Length
        assertTrue(upReq.headers["Content-Length"]!!.toInt() > 5000)
        assertNull(upReq.headers["Transfer-Encoding"])
        val body = upReq.body!!.utf8()
        assertTrue(body.contains("name=\"loai\"") && body.contains("name=\"op\"") && body.contains("name=\"thay\"") && body.contains("name=\"anh\""))
    }

    @Test fun errorsCarryServerSentence() {
        server.enqueue(json(401, """{"loi":"Điện thoại chưa ghép nối hoặc đã hết hạn"}"""))
        server.start()
        val c = BaNinClient(server.url("/").toString().trimEnd('/'), null, "gtdd_tb=x")
        try {
            c.villages(); fail()
        } catch (e: BaNinError) {
            assertTrue(e.needsPairing)
            assertEquals("Điện thoại chưa ghép nối hoặc đã hết hạn", e.message)
        }
    }

    @Test fun networkErrorIsRetryable() {
        val c = BaNinClient("http://127.0.0.1:1", null, null)
        try { c.health(); fail() } catch (e: BaNinError) { assertTrue(e.network) }
    }

    @Test fun httpsTrustsOnlyThePairedCa() {
        val ca = HeldCertificate.Builder().certificateAuthority(0).commonName("GTDD CA").build()
        val leaf = HeldCertificate.Builder().signedBy(ca).addSubjectAlternativeName("localhost").commonName("localhost").build()
        server.useHttps(HandshakeCertificates.Builder().heldCertificate(leaf, ca.certificate).build().sslSocketFactory())
        server.enqueue(MockResponse.Builder().code(200).body(ca.certificatePem()).build())
        server.enqueue(json(200, """{"ok":true,"phien_ban":"1.5"}"""))
        server.enqueue(json(200, """{"ok":true}"""))
        server.start()
        val base = "https://localhost:${server.port}"
        // lần đầu: tải CA (tin tạm), rồi chỉ tin CA đó
        val pem = BaNinClient.fetchCa(base)!!
        assertTrue(BaNinClient.fingerprint(pem).matches(Regex("([0-9A-F]{2}:){31}[0-9A-F]{2}")))
        assertEquals("1.5", (BaNinClient(base, pem, null).health()["phien_ban"] as kotlinx.serialization.json.JsonPrimitive).content)
        // CA khác (máy lạ đóng vai máy chủ) → từ chối
        val other = HeldCertificate.Builder().certificateAuthority(0).commonName("Khác").build()
        try {
            BaNinClient(base, other.certificatePem(), null).health(); fail()
        } catch (e: BaNinError) {
            assertEquals(generateSequence<Throwable>(e) { it.cause }.joinToString(" <- ") { it.toString() }, 495, e.status)
        }
    }
}
