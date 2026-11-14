package com.stephhoang.smartdoc.banin

import com.stephhoang.smartdoc.banin.BaNinProtocol.Action
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.DocumentKind
import com.stephhoang.smartdoc.core.PageRecord
import com.stephhoang.smartdoc.core.Serial
import com.stephhoang.smartdoc.core.SerialStatus
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class BaNinProtocolTest {
    @Test fun readsPairingQr() {
        assertEquals(BaNinProtocol.Pairing("https://192.168.1.9:8510", "1234", false), BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234"))
        // mã QR quét bằng camera: chỉ nhận liên kết có PIN của Bá Nin
        val fp = "ab".repeat(32)
        assertEquals(BaNinProtocol.Pairing("https://192.168.1.9:8510", "1234", false, fp),
            BaNinProtocol.pairingFromQr("https://192.168.1.9:8510/?pin=1234&fp=$fp"))
        assertEquals("1234", BaNinProtocol.pairingFromQr("https://192.168.1.9:8510/?pin=1234&don=1")?.pin)
        assertEquals(null, BaNinProtocol.pairingFromQr("https://shopee.vn/abc"))                 // trang web khác
        assertEquals(null, BaNinProtocol.pairingFromQr("001099000001|123456789|Nguyễn Văn Mẫu|01011990|Nam|Thôn Mẫu|01012021"))   // QR căn cước
        assertEquals(null, BaNinProtocol.pairingFromQr("192.168.1.9:8510"))                       // không phải liên kết, không PIN
        assertEquals(BaNinProtocol.Pairing("https://192.168.1.9:8510", "1234", true), BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234&don=1"))
        assertEquals(BaNinProtocol.Pairing("http://10.0.0.5:8510", null, false), BaNinProtocol.parsePairing("http://10.0.0.5:8510/"))
        // gõ tay: thêm https và cổng 8510
        assertEquals(BaNinProtocol.Pairing("https://192.168.1.9:8510", null, false), BaNinProtocol.parsePairing(" 192.168.1.9 "))
        assertEquals(BaNinProtocol.Pairing("https://192.168.1.9:9000", null, false), BaNinProtocol.parsePairing("192.168.1.9:9000"))
        // mã QR căn cước (ngăn bằng |), chữ lạ, giao thức khác
        assertNull(BaNinProtocol.parsePairing("001090000000|123456789|NGUYEN VAN MAU|01011990"))
        assertNull(BaNinProtocol.parsePairing("smartdoc-sync://pair?d=x"))
        assertNull(BaNinProtocol.parsePairing(""))
        // PIN lạ bị bỏ, địa chỉ vẫn nhận
        assertNull(BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=ab")!!.pin)
    }

    @Test fun readsCaFingerprintFromQr() {
        val fp = "0123456789abcdef".repeat(4)
        // máy chủ ghi ?pin=…&fp=…(&don=1): vân tay CA để kiểm trước khi gửi PIN
        assertEquals(BaNinProtocol.Pairing("https://192.168.1.9:8510", "1234", false, fp), BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234&fp=$fp"))
        assertEquals(BaNinProtocol.Pairing("https://192.168.1.9:8510", "1234", true, fp), BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234&fp=$fp&don=1"))
        // mã QR in ở cửa sổ lệnh: không PIN, vẫn có vân tay; chữ hoa / có dấu : cũng nhận về một dạng
        assertEquals(fp, BaNinProtocol.parsePairing("https://192.168.1.9:8510/?fp=${fp.uppercase()}")!!.fingerprint)
        assertEquals(fp, BaNinProtocol.fingerprintKey(fp.uppercase().chunked(2).joinToString(":")))
        // thiếu (gõ tay, máy chủ bản cũ) hoặc hỏng (cụt, không phải hex) → không có vân tay: app phải hỏi người dùng
        assertNull(BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234")!!.fingerprint)
        assertNull(BaNinProtocol.parsePairing("192.168.1.9")!!.fingerprint)
        assertNull(BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234&fp=${fp.dropLast(1)}")!!.fingerprint)
        assertNull(BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234&fp=${"g".repeat(64)}")!!.fingerprint)
        assertNull(BaNinProtocol.parsePairing("https://192.168.1.9:8510/?pin=1234&fp=")!!.fingerprint)
    }

    @Test fun comparesFingerprints() {
        val fp = "0123456789abcdef".repeat(4)
        assertTrue(BaNinProtocol.sameFingerprint(fp, fp.uppercase().chunked(2).joinToString(":")))
        assertTrue(!BaNinProtocol.sameFingerprint(fp, fp.dropLast(1) + "0"))
        // thiếu hay hỏng ở bất kỳ bên nào: không bao giờ coi là khớp
        assertTrue(!BaNinProtocol.sameFingerprint(null, fp) && !BaNinProtocol.sameFingerprint(fp, null) && !BaNinProtocol.sameFingerprint(null, null))
        assertTrue(!BaNinProtocol.sameFingerprint("", "") && !BaNinProtocol.sameFingerprint("abc", "abc"))
        assertEquals("0123 4567 89ab cdef\n0123 4567 89ab cdef\n0123 4567 89ab cdef\n0123 4567 89ab cdef",
            BaNinProtocol.fingerprintLines(fp.uppercase().chunked(2).joinToString(":")))
    }

    @Test fun readsCaseJson() {
        val o = Json.parseToJsonElement("""{"id":"20261113-0001","thon":"An Đức","ma":null,"ma_goi_y":"AA 00305474","can_kiem":true,
            "trang_thai":"dang_chup","ten_trang_thai":"Đang chụp","rev":3,"mo_lai":false,"thieu":"thiếu GT",
            "trang":[{"id":"tab12cd","loai":"GCN","stt":1,"rong":2000,"cao":1500,"canh_bao":["ảnh mờ"]}],"gt_chep_tu":null}""").jsonObject
        val c = BaNinProtocol.case(o)
        assertEquals("AA 00305474", c.suggestedCode)
        assertTrue(c.open && c.needsCheck)
        assertEquals(listOf("ảnh mờ"), c.pages.single().warnings)
        assertEquals("Ảnh quá lớn", BaNinProtocol.errorText("""{"loi":"Ảnh quá lớn"}"""))
        assertNull(BaNinProtocol.errorText("<html>"))
    }

    private fun page(file: String, rotation: Int = 0) = PageRecord(file = file, width = 10, height = 10, rotation = rotation)

    @Test fun planCreatesUploadsCodesAndCompletes() {
        val g1 = page("g1.jpg"); val g2 = page("g2.jpg"); val t1 = page("t1.jpg")
        val c = CaseRecord(gcnPages = listOf(g1, g2), gtPages = listOf(t1), serial = Serial.parse("AA 00305474"), serialStatus = SerialStatus.CONFIRMED)
        val first = BaNinProtocol.plan(c, null, "An Đức", emptyMap(), null, wantComplete = true, completed = false)
        assertEquals(Action.Create("An Đức"), first[0])
        assertEquals(listOf("GCN", "GCN", "GT"), first.filterIsInstance<Action.Upload>().map { it.kind.raw })
        assertEquals(Action.SetCode("AA 00305474"), first[4])
        assertEquals(Action.Complete, first.last())
        // khóa op ổn định, 12–80 ký tự
        val up = first.filterIsInstance<Action.Upload>()
        assertTrue(up.all { it.op.length in 12..80 })
        assertEquals(up[0].op, BaNinProtocol.op(g1, BaNinProtocol.signature(g1, DocumentKind.GCN)))
    }

    @Test fun planSendsOnlyWhatChanged() {
        val g1 = page("g1.jpg"); val t1 = page("t1.jpg"); val gone = page("x.jpg")
        val sent = mapOf(
            g1.id to BaNinProtocol.SentPage("ta", BaNinProtocol.signature(g1, DocumentKind.GCN)),
            t1.id to BaNinProtocol.SentPage("tb", BaNinProtocol.signature(t1, DocumentKind.GT)),
            gone.id to BaNinProtocol.SentPage("tc", "GCN|x.jpg|0"))
        // xoay trang GT → gửi lại thay chỗ; trang x đã xóa trên máy → xóa trên máy chủ; chưa có tên → không đặt mã
        val c = CaseRecord(gcnPages = listOf(g1), gtPages = listOf(t1.copy(rotation = 90)))
        val p = BaNinProtocol.plan(c, "hs1", "An Đức", sent, null, wantComplete = false, completed = false)
        assertEquals(Action.Delete(gone.id, "tc"), p[0])
        val u = p[1] as Action.Upload
        assertEquals("tb", u.replace)
        assertEquals(2, p.size)
        // chuyển trang GT sang GCN cũng là gửi lại thay chỗ (máy chủ đổi loại khi thay)
        val moved = CaseRecord(gcnPages = listOf(g1, t1))
        assertEquals("tb", (BaNinProtocol.plan(moved, "hs1", "", sent - gone.id, null, false, false).single() as Action.Upload).replace)
    }

    @Test fun noCompleteWithoutGcnOrWhenDone() {
        val c = CaseRecord(gtPages = listOf(page("t.jpg")))
        assertTrue(BaNinProtocol.plan(c, "hs", "", emptyMap(), null, true, false).none { it is Action.Complete })
        // chụp bổ sung: bìa GCN đã có trên máy chủ (máy khác chụp) → Hoàn tất được
        val sentT = mapOf(c.gtPages[0].id to BaNinProtocol.SentPage("t", BaNinProtocol.signature(c.gtPages[0], DocumentKind.GT)))
        assertEquals(listOf(Action.Complete), BaNinProtocol.plan(c, "hs", "", sentT, null, true, false, serverHasGcn = true))
        val d = CaseRecord(gcnPages = listOf(page("g.jpg")))
        val sent = mapOf(d.gcnPages[0].id to BaNinProtocol.SentPage("t", BaNinProtocol.signature(d.gcnPages[0], DocumentKind.GCN)))
        assertTrue(BaNinProtocol.plan(d, "hs", "", sent, null, true, completed = true).isEmpty())
    }
}
