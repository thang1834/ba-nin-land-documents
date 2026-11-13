package com.stephhoang.smartdoc.core

import com.stephhoang.smartdoc.core.SerialScan.Box
import com.stephhoang.smartdoc.core.SerialScan.Candidate
import com.stephhoang.smartdoc.core.SerialScan.Line
import com.stephhoang.smartdoc.core.SerialScan.Pass
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SerialScanTest {
    private val ab = Serial("AB", "12345678")
    private val whole = Box(0f, 0f, 1f, 1f)

    @Test fun findsSerialsInText() {
        assertEquals(mapOf(ab to 0.98f), SerialScan.serialsIn("Số: AB 12345678", 0.98f))
        assertEquals(setOf(ab), SerialScan.serialsIn("ab-12345678.", 1f).keys)
        // dính số khác hai phía thì không phải seri
        assertTrue(SerialScan.serialsIn("XAB12345678", 1f).isEmpty())
        assertTrue(SerialScan.serialsIn("AB 123456789", 1f).isEmpty())
    }

    @Test fun zeroReadAsLetterIsFixedButCapped() {
        val found = SerialScan.serialsIn("CSO1234567", 1f)
        assertEquals(0.9f, found[Serial("CS", "01234567")])
    }

    @Test fun decideAutoOnlyWhenEverythingAgrees() {
        assertEquals(SerialStatus.AUTO, SerialScan.decide(listOf(Candidate(ab, 3, 1f))).first)
        // một phiếu
        assertEquals(SerialStatus.SUGGESTED, SerialScan.decide(listOf(Candidate(ab, 1, 1f))).first)
        // tin cậy thấp
        assertEquals(SerialStatus.SUGGESTED, SerialScan.decide(listOf(Candidate(ab, 5, 0.95f))).first)
        // tiền tố một chữ luôn cần xác nhận
        assertEquals(SerialStatus.SUGGESTED, SerialScan.decide(listOf(Candidate(Serial("A", "123456"), 5, 1f))).first)
        // hai ứng viên: không tự chọn
        val two = SerialScan.decide(listOf(Candidate(ab, 5, 1f), Candidate(Serial("AB", "12345679"), 1, 1f)))
        assertEquals(SerialStatus.SUGGESTED, two.first)
        assertEquals(ab, two.third)
        // biến thể lỗi: thiếu bằng chứng
        assertEquals(SerialStatus.SUGGESTED, SerialScan.decide(listOf(Candidate(ab, 3, 1f)), complete = false).first)
        // trang nội dung, không có gì
        assertEquals(SerialStatus.MISSING, SerialScan.decide(listOf(Candidate(ab, 3, 1f)), contentPage = true).first)
        assertEquals(SerialStatus.MISSING, SerialScan.decide(emptyList()).first)
    }

    private fun pass(rotation: Int, region: Box?, vararg lines: Line) = Pass(SerialScan.Variant(false, rotation, region), lines.toList())

    @Test fun combineVotesAcrossVariants() {
        val line = Line("AB 12345678", Box(0.6f, 0.8f, 0.9f, 0.85f), 1f)
        val r = SerialScan.combine(listOf(pass(0, null, line), pass(0, SerialScan.corner, line), pass(180, null)))
        assertEquals(SerialStatus.AUTO, r.status)
        assertEquals(ab, r.serial)
        assertEquals(2, r.candidates.single().votes)
    }

    @Test fun failedVariantBlocksAuto() {
        val line = Line("AB 12345678", Box(0.6f, 0.8f, 0.9f, 0.85f), 1f)
        val r = SerialScan.combine(listOf(pass(0, null, line), pass(0, SerialScan.corner, line), Pass(SerialScan.Variant(true, 0, null), null)))
        assertEquals(SerialStatus.SUGGESTED, r.status)
        assertEquals(1, r.variantsFailed)
    }

    @Test fun contentPageNeverNames() {
        val lines = arrayOf(Line("Thửa đất số 25, tờ bản đồ số 100", whole, 1f), Line("Diện tích: 120 m2", whole, 1f),
            Line("CS 01234567", Box(0.1f, 0.9f, 0.3f, 0.95f), 1f))
        val r = SerialScan.combine(listOf(pass(0, null, *lines), pass(180, null, *lines)))
        assertTrue(r.isContentPage)
        assertEquals(SerialStatus.MISSING, r.status)
        assertNull(r.suggestion)
    }

    @Test fun noticeBoxIsNotContent() {
        // Lời dặn "người được cấp giấy chứng nhận cần chú ý" nhắc diện tích, thửa đất — ở dưới tiêu đề khung, không tính.
        val lines = arrayOf(
            Line("NHỮNG ĐIỀU CẦN CHÚ Ý", Box(0.1f, 0.2f, 0.5f, 0.24f), 1f),
            Line("diện tích thửa đất phải đúng", Box(0.1f, 0.3f, 0.5f, 0.34f), 1f),
            Line("AB 12345678", Box(0.6f, 0.85f, 0.9f, 0.9f), 1f))
        val r = SerialScan.combine(listOf(pass(0, null, *lines), pass(0, SerialScan.corner, lines[2])))
        assertFalse(r.isContentPage)
        assertEquals(ab, r.serial)
    }

    @Test fun portraitCoverWithoutQrOnlySuggests() {
        // Bìa dọc: tiêu đề trên cùng, có chữ thửa đất / diện tích (giống trang nội dung), số 2 chữ 8 số ở chân trái.
        val lines = arrayOf(
            Line("GIẤY CHỨNG NHẬN", Box(0.2f, 0.1f, 0.8f, 0.15f), 1f),
            Line("Thửa đất số 25 tờ bản đồ số 100", Box(0.1f, 0.4f, 0.9f, 0.45f), 1f),
            Line("Diện tích 120 m2", Box(0.1f, 0.5f, 0.9f, 0.55f), 1f),
            Line("AB 12345678", Box(0.05f, 0.9f, 0.3f, 0.94f), 1f))
        val r = SerialScan.combine(listOf(pass(0, null, *lines), pass(0, SerialScan.foot, lines[3])))
        assertTrue(r.isPortraitCover)
        assertEquals(SerialStatus.SUGGESTED, r.status)
        assertEquals(ab, r.suggestion)
        val withQr = SerialScan.combine(listOf(pass(0, null, *lines), pass(0, SerialScan.foot, lines[3])), qrOnTop = { true })
        assertEquals(SerialStatus.AUTO, withQr.status)
    }

    @Test fun registerNumberInFootIsSkipped() {
        val lines = listOf(Line("Số vào sổ cấp GCN:", Box(0.05f, 0.85f, 0.4f, 0.88f), 1f),
            Line("CS 01234567", Box(0.05f, 0.9f, 0.3f, 0.94f), 1f))
        assertTrue(SerialScan.footSerials(lines).isEmpty())
    }
}
