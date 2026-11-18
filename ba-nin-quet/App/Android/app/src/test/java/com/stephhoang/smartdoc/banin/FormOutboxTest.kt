package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.form.LandForm
import com.stephhoang.smartdoc.core.form.LandFormRecord
import com.stephhoang.smartdoc.core.form.LandLocality
import com.stephhoang.smartdoc.core.form.LandParcel
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import mockwebserver3.MockResponse
import mockwebserver3.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files
import java.util.UUID

/**
 * Tự gửi đơn khi lưu: trạng thái từng đơn (chưa đủ / chưa ký / chờ gửi / đã gửi / lỗi), sửa đơn đã gửi thì chờ gửi lại, mất mạng giữ
 * chờ gửi, 401 chờ đăng nhập, lỗi 4xx ghi vào đơn rồi đi tiếp; gửi thật qua máy chủ giả: tệp thiếu → tải → lưu đơn theo ma_khach.
 */
class FormOutboxTest {
    private val dir: File = Files.createTempDirectory("gui-don").toFile()
    private val server = MockWebServer()
    private val place = LandLocality(name = "Cẩm Lý", province = "Tỉnh Bắc Ninh", communeCode = "07432", hamlets = listOf("Thôn Một", "Thôn Hai"))

    @After fun clean() { dir.deleteRecursively(); server.close() }

    private fun form(sheet: String = "5", number: String = "317", hamlet: String = "Thôn Một", name: String = "Nguyễn Văn Mẫu", signed: Boolean = true) =
        CaseRecord(form = LandFormRecord(LandForm(fullName = name, parcel = LandParcel(number = number, sheet = sheet)), place, hamlet,
            signature = if (signed) "KY.png" else null))

    private fun lot(vararg cases: CaseRecord) = Batch(name = "18.11.26", kind = "landForm", schemaVersion = Batch.LAND_FORM_SCHEMA, cases = cases.toList())

    private fun state(b: Batch, c: CaseRecord, o: FormOutbox) = FormOutbox.status(b, c, o.all()[c.id], o.since).state

    @Test fun statusFollowsSavedVersion() {
        val o = FormOutbox(File(dir, "gui_don.json"))
        val noCode = form(number = "")
        val noHamlet = form(number = "318", hamlet = "")
        val unsigned = form(number = "319", signed = false)
        val ready = form(number = "320")
        val b = lot(noCode, noHamlet, unsigned, ready, CaseRecord(form = LandFormRecord()))
        assertEquals(FormOutbox.State.NOT_READY, state(b, noCode, o))
        assertEquals("Thiếu tờ, thửa", FormOutbox.blocker(b, noCode))
        assertEquals("Chưa chọn thôn", FormOutbox.blocker(b, noHamlet))
        assertEquals(FormOutbox.State.UNSIGNED, state(b, unsigned, o))
        assertEquals(FormOutbox.State.PENDING, state(b, ready, o))
        assertEquals(1, FormOutbox.pending(listOf(b), o.all(), o.since))

        o.markSent(b.id, ready.id, FormOutbox.print(ready))
        assertEquals(FormOutbox.State.SENT, state(b, ready, o))
        // sửa đơn đã gửi → chờ gửi lại; giờ sửa (modifiedAt) không tính là đổi
        val edited = ready.copy(form = ready.form!!.copy(form = ready.form!!.form.copy(phone = "0912345678")))
        assertEquals(FormOutbox.State.PENDING, state(lot(edited), edited, o))
        assertEquals(FormOutbox.State.SENT, state(b, ready.copy(modifiedAt = java.time.Instant.now()), o))

        // máy chủ từ chối bản này → lỗi (không tự thử lại); sửa tiếp → chờ gửi
        o.markError(b.id, edited.id, FormOutbox.print(edited), "Mã đã có đơn khác")
        assertEquals(FormOutbox.Status(FormOutbox.State.ERROR, "Mã đã có đơn khác"), FormOutbox.status(lot(edited), edited, o.all()[edited.id], o.since))
        val again = edited.copy(form = edited.form!!.copy(form = edited.form!!.form.copy(phone = "0912345679")))
        assertEquals(FormOutbox.State.PENDING, state(lot(again), again, o))

        // lưu bền: đọc lại từ file (cả mốc bắt đầu tự gửi); bỏ đơn đã xóa khỏi máy
        val reread = FormOutbox(File(dir, "gui_don.json"))
        assertEquals(o.all(), reread.all())
        assertEquals(o.since, reread.since)
        reread.keepOnly(emptySet())
        assertTrue(reread.all().isEmpty())
    }

    @Test fun formsOlderThanOutboxWaitForSendAll() {
        // lô đơn có sẵn trên máy trước khi cài bản có tự gửi (lô thử, lô đã xuất): không tự gửi; sửa thì tự gửi; Gửi lại tất cả vẫn gửi
        val old = form(number = "7").copy(createdAt = java.time.Instant.parse("2026-11-14T01:00:00Z"))
        val oldEdited = form(number = "8").copy(createdAt = java.time.Instant.parse("2026-11-14T01:00:00Z"))
        val o = FormOutbox(File(dir, "gui_don.json"))
        val l = lot(old, oldEdited.copy(modifiedAt = java.time.Instant.now()))
        assertEquals(FormOutbox.State.OLD, state(l, old, o))
        assertEquals(FormOutbox.State.PENDING, state(l, l.cases[1], o))
        val sent = ArrayList<UUID>()
        assertEquals(FormOutbox.Outcome.DONE to 1, o.run(listOf(l), { _, x -> sent += x.id }))
        assertEquals(listOf(oldEdited.id), sent)
        assertEquals(FormOutbox.Outcome.DONE to 2, o.run(listOf(l), { _, x -> sent += x.id }, force = true))
        assertEquals(FormOutbox.State.SENT, state(l, old, o))
        // gửi rồi thì sửa là tự gửi lại như đơn mới
        val edited = old.copy(form = old.form!!.copy(form = old.form!!.form.copy(phone = "0912")))
        assertEquals(FormOutbox.State.PENDING, state(lot(edited), edited, o))
    }

    @Test fun duplicateCodeInLotBlocksBoth() {
        val a = form(); val b = form(name = "Trần Thị B")
        val l = lot(a, b)
        assertEquals("Trùng mã với đơn khác trong lô", FormOutbox.blocker(l, a))
        assertEquals(FormOutbox.State.NOT_READY, state(l, b, FormOutbox(File(dir, "x.json"))))
    }

    @Test fun runSendsPendingKeepsPendingOnNetworkAndRecordsErrors() {
        val o = FormOutbox(File(dir, "gui_don.json"))
        val a = form(number = "1"); val b = form(number = "2"); val c = form(number = "3"); val unsigned = form(number = "4", signed = false)
        val l = lot(a, b, c, unsigned)
        // b: máy chủ từ chối; c: mất mạng → dừng lượt, c còn chờ
        val sent = ArrayList<UUID>()
        val (outcome, n) = o.run(listOf(l), { _, x ->
            when (x.id) { b.id -> throw BaNinError(409, "Mã đã có đơn khác", code = "trung_ma"); c.id -> throw BaNinError(0, "mất mạng") }
            sent += x.id
        })
        assertEquals(FormOutbox.Outcome.NETWORK, outcome)
        assertEquals(1, n)
        assertEquals(listOf(a.id), sent)
        assertEquals(FormOutbox.State.SENT, state(l, a, o))
        assertEquals(FormOutbox.State.ERROR, state(l, b, o))
        assertEquals(FormOutbox.State.PENDING, state(l, c, o))
        assertEquals(FormOutbox.State.UNSIGNED, state(l, unsigned, o))     // tự gửi đợi ký

        // có mạng lại: chỉ gửi c (a đã gửi, b lỗi chờ sửa, đơn chưa ký đợi)
        sent.clear()
        assertEquals(FormOutbox.Outcome.DONE to 1, o.run(listOf(l), { _, x -> sent += x.id }))
        assertEquals(listOf(c.id), sent)
        assertEquals(0, FormOutbox.pending(listOf(l), o.all(), o.since))

        // phiên hết hạn: dừng, chưa ghi gì
        val d = form(number = "5")
        assertEquals(FormOutbox.Outcome.NEEDS_PAIRING to 0, o.run(listOf(lot(d)), { _, _ -> throw BaNinError(401, "hết phiên") }))
        assertEquals(FormOutbox.State.PENDING, state(lot(d), d, o))

        // Gửi lại tất cả: mọi đơn đủ mã + thôn, cả đơn đã gửi, đơn lỗi và đơn chưa ký
        sent.clear()
        assertEquals(FormOutbox.Outcome.DONE to 4, o.run(listOf(l), { _, x -> sent += x.id }, force = true))
        assertEquals(setOf(a.id, b.id, c.id, unsigned.id), sent.toSet())
        assertEquals(FormOutbox.State.SENT, state(l, unsigned, o))
    }

    @Test fun uploadSendsMissingFilesThenFormByClientId() {
        server.start()
        val base = server.url("/").toString().trimEnd('/')
        val json = { s: String, code: Int -> MockResponse.Builder().code(code).body(s).addHeader("Content-Type", "application/json").build() }
        val pdf = "%PDF-don".toByteArray(); val png = "PNG-ky".toByteArray()
        val shaPdf = TrungTamClient.sha256(pdf); val shaPng = TrungTamClient.sha256(png)
        server.enqueue(json("""{"thieu": ["$shaPdf"]}""", 200))
        server.enqueue(json("""{"sha256": "$shaPdf"}""", 200))
        server.enqueue(json("""{"id": 9, "ma": "CHUACOGIAY_07432_5_317"}""", 201))
        val c = form()
        TrungTamForms.upload(TrungTamClient(base, "tok", 3), c, mapOf("don" to pdf, "chu_ky" to png))

        val ask = server.takeRequest()
        assertEquals("/api/v1/dia-ban/3/tep/thieu", ask.url.encodedPath)
        assertEquals(setOf(shaPdf, shaPng), Json.parseToJsonElement(ask.body!!.utf8()).jsonObject["sha256"]!!.jsonArray.map { it.jsonPrimitive.content }.toSet())
        val put = server.takeRequest()                                       // chỉ tải tệp máy chủ báo thiếu
        assertEquals("PUT", put.method)
        assertEquals("/api/v1/dia-ban/3/tep/$shaPdf", put.url.encodedPath)
        val save = server.takeRequest()
        assertEquals("/api/v1/dia-ban/3/don", save.url.encodedPath)
        assertEquals("Bearer tok", save.headers["Authorization"])
        assertTrue(save.headers["Idempotency-Key"]!!.startsWith("don-"))
        val body = Json.parseToJsonElement(save.body!!.utf8()).jsonObject
        assertEquals(c.id.toString(), body["ma_khach"]!!.jsonPrimitive.content)    // gửi lại = cập nhật đơn này
        assertEquals("CHUACOGIAY_07432_5_317", body["ma"]!!.jsonPrimitive.content)
        assertEquals("Thôn Một", body["thon"]!!.jsonPrimitive.content)
        assertEquals("dien_thoai", body["nguon"]!!.jsonPrimitive.content)
        assertEquals(shaPng, body["tep"]!!.jsonObject["chu_ky"]!!.jsonPrimitive.content)
        assertNull(body["tep"]!!.jsonObject["cccd"])

        // máy chủ từ chối (mã trùng) → BaNinError 409 kèm câu của máy chủ — hộp gửi ghi vào đơn, không thử lại
        server.enqueue(json("""{"thieu": []}""", 200))
        server.enqueue(json("""{"loi": "Mã CHUACOGIAY_07432_5_317 đã có đơn khác", "ma": "trung_ma"}""", 409))
        val e = runCatching { TrungTamForms.upload(TrungTamClient(base, "tok", 3), c, mapOf("don" to pdf)) }.exceptionOrNull() as BaNinError
        assertEquals(409, e.status)
        assertEquals("trung_ma", e.code)
        assertEquals("Mã CHUACOGIAY_07432_5_317 đã có đơn khác", e.message)
    }
}
