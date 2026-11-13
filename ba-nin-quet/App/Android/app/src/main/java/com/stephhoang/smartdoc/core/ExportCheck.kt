package com.stephhoang.smartdoc.core

/**
 * Kiểm lô trước khi xuất, như `BatchExporter.swift`: lý do chặn (hồ sơ chưa có tên / chưa xác nhận / đang đọc / trùng seri)
 * và cảnh báo mềm (thiếu GT, GCN không đúng 2 trang, GT lẻ trang). Hồ sơ không có trang nào bị bỏ qua.
 */
object ExportCheck {
    data class Issue(val caseId: java.util.UUID, val text: String)
    data class Result(val blockers: List<Issue>, val warnings: List<Issue>) {
        val canExport get() = blockers.isEmpty()
    }

    fun check(batch: Batch): Result {
        val blockers = ArrayList<Issue>()
        val warnings = ArrayList<Issue>()
        val cases = batch.cases.filter { it.gcnPages.isNotEmpty() || it.gtPages.isNotEmpty() }
        val counts = cases.mapNotNull { c -> c.serial.takeIf { c.serialStatus.isNamed } }.groupingBy { it }.eachCount()
        for (c in cases) {
            when {
                c.serialStatus == SerialStatus.PENDING && c.gcnPages.isNotEmpty() -> blockers += Issue(c.id, "đang đọc số seri")
                c.gcnPages.isEmpty() -> blockers += Issue(c.id, "chưa có GCN")
                c.serialStatus == SerialStatus.SUGGESTED -> blockers += Issue(c.id, "chưa xác nhận số seri ${c.suggestion ?: ""}".trim())
                !c.serialStatus.isNamed || c.serial == null -> blockers += Issue(c.id, "chưa có số seri")
                (counts[c.serial] ?: 0) > 1 -> blockers += Issue(c.id, "trùng số seri ${c.serial}")
            }
            if (c.gtPages.isEmpty()) warnings += Issue(c.id, "chưa có GT")
            if (c.gcnPages.isNotEmpty() && c.gcnPages.size != 2) warnings += Issue(c.id, "GCN có ${c.gcnPages.size} trang (thường 2)")
            if (c.gtPages.size % 2 == 1) warnings += Issue(c.id, "GT lẻ trang (${c.gtPages.size})")
        }
        return Result(blockers, warnings)
    }
}
