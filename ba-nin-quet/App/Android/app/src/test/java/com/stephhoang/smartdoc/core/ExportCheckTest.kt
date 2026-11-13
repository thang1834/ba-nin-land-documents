package com.stephhoang.smartdoc.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class ExportCheckTest {
    private fun page() = PageRecord(file = "x.jpg", width = 1, height = 1)
    private fun named(s: String, gcn: Int = 2, gt: Int = 2) = CaseRecord(serial = Serial.parse(s), serialStatus = SerialStatus.CONFIRMED,
        gcnPages = List(gcn) { page() }, gtPages = List(gt) { page() })

    @Test fun cleanLotExports() {
        val r = ExportCheck.check(Batch(name = "x", cases = listOf(named("AB 123456"), named("AB 123457"))))
        assertTrue(r.canExport)
        assertTrue(r.warnings.isEmpty())
    }

    @Test fun blockersAndWarnings() {
        val pending = CaseRecord(gcnPages = listOf(page()))
        val suggested = CaseRecord(gcnPages = listOf(page()), serialStatus = SerialStatus.SUGGESTED, suggestion = Serial.parse("AB 1234567"))
        val gtOnly = CaseRecord(gtPages = listOf(page()))
        val dup1 = named("CD 123456"); val dup2 = named("CD 123456", gcn = 3, gt = 1)
        val empty = CaseRecord()
        val r = ExportCheck.check(Batch(name = "x", cases = listOf(pending, suggested, gtOnly, dup1, dup2, empty)))
        assertEquals(5, r.blockers.size)
        assertEquals(listOf("đang đọc số seri", "chưa xác nhận số seri AB 1234567", "chưa có GCN", "trùng số seri CD 123456", "trùng số seri CD 123456"),
            r.blockers.map { it.text })
        assertTrue(r.warnings.any { it.text.startsWith("GCN có 3 trang") })
        assertTrue(r.warnings.any { it.text.startsWith("GT lẻ trang") })
        assertTrue(r.warnings.any { it.text == "chưa có GT" })
    }
}
