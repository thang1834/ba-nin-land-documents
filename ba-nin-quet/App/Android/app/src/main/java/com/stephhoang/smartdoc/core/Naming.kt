package com.stephhoang.smartdoc.core

import java.text.Normalizer
import java.time.LocalDate

/** Hai loại tài liệu của một hồ sơ. `raw` là hậu tố trong tên file (như `DocumentKind` của lõi Swift). */
enum class DocumentKind(val raw: String) {
    GCN("GCN"), GT("GT");

    val other: DocumentKind get() = if (this == GCN) GT else GCN

    companion object {
        fun of(raw: String): DocumentKind? = entries.firstOrNull { it.raw.equals(raw, ignoreCase = true) }
    }
}

/** Số seri GCN: 1–2 chữ cái (có thể là Đ) + 6–8 chữ số, dạng chuẩn `AB 123456`. */
data class Serial(val letters: String, val digits: String) {
    override fun toString(): String = "$letters $digits"
    val compact: String get() = letters + digits

    companion object {
        private val pattern = Regex("""^([A-ZĐ]{1,2})[ .\-:]*(\d{6,8})$""")

        /** Chuẩn hóa về chữ HOA; nhận `ab123456`, `AB 123456`, `AB-123456`. */
        fun parse(raw: String): Serial? {
            val text = Normalizer.normalize(raw, Normalizer.Form.NFC).trim().uppercase()
            val m = pattern.matchEntire(text) ?: return null
            return Serial(m.groupValues[1], m.groupValues[2])
        }
    }
}

object Naming {
    fun fileName(serial: Serial, kind: DocumentKind): String = "$serial-${kind.raw}.pdf"

    /** Lô tự động dùng chung một tên trong cả ngày, dạng `04.11.26`. */
    fun batchName(date: LocalDate): String =
        "%02d.%02d.%02d".format(date.dayOfMonth, date.monthValue, date.year % 100)

    private val batchDatePattern = Regex("""^([0-9]{1,2})\.([0-9]{1,2})\.([0-9]{2}|[0-9]{4})(am|pm)?(?:-[0-9]+)?$""", RegexOption.IGNORE_CASE)

    /** Đọc ngày ghi trong tên lô, kể cả lô sáng/chiều (`4.11.26am`) và lô đánh số (`04.11.26-2`) của bản cũ. */
    fun batchDate(name: String): LocalDate? {
        val m = batchDatePattern.matchEntire(name.trim()) ?: return null
        val day = m.groupValues[1].toInt()
        val month = m.groupValues[2].toInt()
        val yearText = m.groupValues[3]
        val year = if (yearText.length == 2) 2000 + yearText.toInt() else yearText.toInt()
        return runCatching { LocalDate.of(year, month, day) }.getOrNull()
    }

    /** Bỏ ký tự làm tên lô không dùng được làm tên thư mục. */
    fun sanitizedBatchName(raw: String): String {
        var s = Normalizer.normalize(raw, Normalizer.Form.NFC).trim().replace("/", "-").replace(":", "-")
        while (s.startsWith(".")) s = s.drop(1)
        return s.ifEmpty { "lo-chua-dat-ten" }
    }
}
