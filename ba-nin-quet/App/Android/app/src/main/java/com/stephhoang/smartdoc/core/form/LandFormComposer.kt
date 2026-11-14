package com.stephhoang.smartdoc.core.form

import com.stephhoang.smartdoc.core.docx.DocxBody
import com.stephhoang.smartdoc.core.docx.DocxFiller
import com.stephhoang.smartdoc.core.docx.DocxFonts
import com.stephhoang.smartdoc.core.docx.DocxPackage
import com.stephhoang.smartdoc.core.docx.DocxPlanner

/**
 * Điền mẫu rồi dàn trang (`LandFormComposer.swift`). Trang căn cước là tờ cuối (sau chỗ ngắt trang bộ điền thêm), nên
 * tách được: `formPlan` cho file `<mã>_GCN.pdf`, `cardPlan` cho trang thẻ.
 */
object LandFormComposer {
    class Output(val docx: DocxPackage, val plan: DocxPlanner.Plan, val formSheetCount: Int) {
        val pageCount get() = plan.pageCount
        val formPageCount get() = plan.sheets.take(formSheetCount).sumOf { it.size }
        val formPlan get() = plan.copy(sheets = plan.sheets.take(formSheetCount))
        val cardPlan get() = if (formSheetCount < plan.sheets.size) plan.copy(sheets = plan.sheets.drop(formSheetCount)) else null
    }

    /** `templates`: đọc mẫu docx theo `resourceName` của mẫu (từ assets trên Android, từ thư mục lõi trong test). */
    fun compose(form: LandForm, signature: ByteArray?, cards: List<ByteArray>, templates: (String) -> ByteArray, fonts: DocxFonts): Output {
        val name = form.template.resourceName + ".docx"
        val filler = DocxFiller(templates(form.template.resourceName), name) { fonts.width(it, DocxFiller.BODY_SIZE, false, false) }
        val pkg = filler.fill(form, signature, cards)
        val plan = DocxPlanner.plan(DocxBody.read(pkg), fonts)
        val cardSheets = if (cards.any { it.isNotEmpty() } && plan.sheets.size > 1) 1 else 0
        return Output(pkg, plan, plan.sheets.size - cardSheets)
    }

    fun compose(record: LandFormRecord, signature: ByteArray?, cards: List<ByteArray>, templates: (String) -> ByteArray, fonts: DocxFonts) =
        compose(record.composed, signature, cards, templates, fonts)
}
