package com.stephhoang.smartdoc.core.form

import java.text.Normalizer
import java.time.LocalDate
import java.util.Locale
import java.util.UUID

/**
 * Đơn đăng ký đất đai — chuyển từ `LandForm.swift`, `LandFormRecord.swift`, `LandFormNumbers.swift` của lõi Swift, cùng tên
 * trường (khóa JSON trong manifest) và cùng quy tắc điền, để đơn làm trên Android mở được ở app iPhone / Mac và ngược lại.
 */
enum class LandFormTemplate(val raw: String, val title: String, val resourceName: String) {
    RESIDENTIAL("dat_o", "Đất ở", "dat-o"),
    FARM_SINGLE("nn1", "Nông nghiệp 1 thửa", "nn-1-thua"),
    FARM_MULTI("nnN", "Nông nghiệp nhiều thửa", "nn-nhieu-thua");

    /** Mẫu nhiều thửa không có ô của từng thửa mà kèm trang Danh sách các thửa đất. */
    val hasParcelTable get() = this == FARM_MULTI

    /** Đơn đất ở luôn là "Đất ở (ONT)". */
    val fixedLandCode: String? get() = if (this == RESIDENTIAL) "ONT" else null

    companion object {
        fun of(raw: String?) = entries.firstOrNull { it.raw == raw } ?: RESIDENTIAL
    }
}

/** Một thửa đất trên đơn; mọi ô là chữ người dùng gõ. */
data class LandParcel(
    val id: UUID = UUID.randomUUID(),
    val number: String = "",
    val sheet: String = "",
    val address: String = "",
    val area: String = "",
    /** Mã loại đất, mã ghép "ODT+CLN" hoặc chữ gõ tay. */
    val landUse: String = "",
    val term: String = "",
    val origin: String = "",
) {
    internal val texts get() = listOf(number, sheet, address, area, landUse, term, origin)
    val isBlank get() = texts.all { LandForm.tidy(it).isEmpty() }
}

data class LandForm(
    val template: LandFormTemplate = LandFormTemplate.RESIDENTIAL,
    val fullName: String = "",
    val idNumber: String = "",
    val address: String = "",
    val phone: String = "",
    val email: String = "",
    /** Chữ của dòng (1), (2), (3) mục "Những giấy tờ nộp kèm theo". */
    val attachments: List<String> = DEFAULT_ATTACHMENTS,
    val parcel: LandParcel = LandParcel(),
    /** "Sử dụng từ thời điểm": chữ tự do. */
    val since: String = "",
    val parcels: List<LandParcel> = emptyList(),
    /** Chữ sau "Kính gửi:"; lấy từ địa bàn lúc dựng. */
    val recipient: String = "",
    /** Địa danh dòng ký. */
    val place: String = "",
    val day: Int = LocalDate.now().dayOfMonth,
    val month: Int = LocalDate.now().monthValue,
    val year: Int = LocalDate.now().year,
) {
    val filledParcels get() = parcels.filter { !it.isBlank }

    /** Địa chỉ thửa quyết định thôn của đơn: mẫu một thửa là ô Địa chỉ thửa đất, mẫu nhiều thửa là dòng thửa đầu có dữ liệu. */
    val siteAddress get() = if (template.hasParcelTable) filledParcels.firstOrNull()?.address ?: "" else parcel.address

    /** Bảng thay ô `{{…}}` của mẫu đang chọn; họ tên in hoa, ô trống thành dòng chấm. */
    fun placeholders(): Map<String, String> {
        val values = linkedMapOf(
            "{{HO_TEN}}" to filled(fullName).uppercase(Locale.ROOT),
            "{{SO_CCCD}}" to filled(idNumber, ID_BLANK),
            "{{DIA_CHI_CHU}}" to filled(address),
            "{{DIEN_THOAI}}" to filled(phoneText(phone), CONTACT_BLANK),
            "{{EMAIL}}" to filled(email, CONTACT_BLANK),
            "{{DIA_DANH}}" to filled(place, SHORT_BLANK),
            // Ngày nhỏ hơn 10 và tháng 1, 2 ghi thêm số 0 phía trước, như ngày tháng của văn bản hành chính.
            "{{NGAY}}" to if (day < 10) "0$day" else "$day",
            "{{THANG}}" to if (month < 3) "0$month" else "$month",
            "{{NAM}}" to "$year",
        )
        if (template.hasParcelTable) {
            val count = filledParcels.size
            values["{{SO_LUONG_THUA}}"] = if (count > 0) "$count" else SHORT_BLANK
        } else {
            val code = template.fixedLandCode ?: landCode(parcel.landUse)
            values["{{SO_THUA}}"] = filled(parcel.number, SHORT_BLANK)
            values["{{SO_TO}}"] = filled(parcel.sheet, SHORT_BLANK)
            values["{{DIA_CHI_THUA}}"] = filled(parcel.address)
            values["{{DIEN_TICH}}"] = filled(areaText(parcel.area), NARROW_BLANK)
            values["{{LOAI_DAT}}"] = code.ifEmpty { NARROW_BLANK }
            values["{{THOI_DIEM}}"] = filled(since, NARROW_BLANK)
            values["{{THOI_HAN}}"] = filled(parcel.term, SHORT_BLANK)
            values["{{NGUON_GOC}}"] = filled(parcel.origin)
        }
        return values
    }

    /** Mã hồ sơ "CHUACOGIAY_<mã xã>_<tờ>_<thửa>"; mẫu nhiều thửa lấy thửa đầu không trống. Null khi thiếu hay sai dạng. */
    fun caseCode(communeCode: String): String? {
        val first = if (template.hasParcelTable) filledParcels.firstOrNull() else parcel
        val commune = tidy(communeCode)
        val sheet = tidy(first?.sheet ?: ""); val number = tidy(first?.number ?: "")
        if (commune.isEmpty() || sheet.isEmpty() || number.isEmpty()) return null
        val code = "CHUACOGIAY_${commune}_${sheet}_$number"
        return if (isCaseCode(code)) code else null
    }

    /** Chưa gõ gì (những thứ app tự đặt cho đơn mới không tính). */
    val isBlank: Boolean
        get() {
            if (!listOf(fullName, idNumber, address, phone, email, since).all { tidy(it).isEmpty() }) return false
            val lines = attachments.map(::tidy).filter { it.isNotEmpty() }
            if (!(lines.isEmpty() || lines == DEFAULT_ATTACHMENTS.filter { it.isNotEmpty() })) return false
            fun untyped(p: LandParcel) = p.copy(landUse = "").isBlank
            return if (template.hasParcelTable) parcels.all(::untyped) else untyped(parcel)
        }

    /** Có "{{" hay "}}" ở ô nào: trùng dấu ô giữ chỗ của mẫu Word. */
    val containsBraces: Boolean
        get() = (listOf(fullName, idNumber, address, phone, email, since, recipient, place) + attachments + parcel.texts +
            parcels.flatMap { it.texts }).any { it.contains("{{") || it.contains("}}") }

    companion object {
        val DEFAULT_ATTACHMENTS = listOf("CCCD", "", "")
        val LONG_BLANK = "…".repeat(20)
        val SHORT_BLANK = "…".repeat(8)
        val ID_BLANK = "…".repeat(15)
        val CONTACT_BLANK = "…".repeat(5)
        val NARROW_BLANK = "…".repeat(3)
        val DOT_LINE = ".".repeat(120)

        private fun filled(text: String, blank: String = LONG_BLANK) = tidy(text).ifEmpty { blank }

        /** NFC, gộp khoảng trắng; ký tự điều khiển (Word không nhận) thành dấu cách. */
        fun tidy(text: String): String {
            val words = ArrayList<String>()
            val word = StringBuilder()
            val nfc = Normalizer.normalize(text, Normalizer.Form.NFC)
            var i = 0
            while (i < nfc.length) {
                val cp = nfc.codePointAt(i)
                i += Character.charCount(cp)
                val breaks = Character.isWhitespace(cp) || Character.isSpaceChar(cp) || Character.getType(cp) == Character.CONTROL.toInt() ||
                    cp == 0xFFFE || cp == 0xFFFF || cp == 0x85
                if (!breaks) word.appendCodePoint(cp)
                else if (word.isNotEmpty()) { words += word.toString(); word.setLength(0) }
            }
            if (word.isNotEmpty()) words += word.toString()
            return words.joinToString(" ")
        }

        /** "odt + cln" → "ODT+CLN"; chữ không phải mã giữ nguyên. */
        fun landCode(text: String): String {
            val tidied = tidy(text)
            val parts = tidied.split("+").map { it.trim() }
            val isCode = parts.all { p -> p.length in 2..4 && p.all { it in 'a'..'z' || it in 'A'..'Z' } }
            return if (isCode) parts.joinToString("+").uppercase(Locale.ROOT) else tidied
        }

        private val caseCodePattern = Regex("""^CHUACOGIAY_([0-9]{5})_([0-9]{1,5}[a-zA-Z]?)_([0-9]{1,5}[a-zA-Z]?)(?: \([0-9]{1,3}\))?$""")
        fun isCaseCode(text: String) = caseCodePattern.matches(text)

        // ---- số theo cách viết của văn bản hành chính

        /** "670.1" → "670,1", "1250.5" → "1.250,5", "1500" → "1.500"; bỏ "m2"; chữ không phải một số thì chỉ gọn. */
        fun areaText(text: String): String {
            val tidied = tidy(text)
            val plain = tidied.replace(Regex("""\s*m\s*[2²]$""", RegexOption.IGNORE_CASE), "")
            val (whole, fraction) = areaParts(plain) ?: return tidied
            val significant = whole.trimStart('0').ifEmpty { "0" }
            val grouped = StringBuilder()
            significant.forEachIndexed { index, c ->
                if (index > 0 && (significant.length - index) % 3 == 0) grouped.append('.')
                grouped.append(c)
            }
            return if (fraction.isEmpty()) grouped.toString() else "$grouped,$fraction"
        }

        private fun isDigit(c: Char) = c in '0'..'9'

        private fun areaParts(text: String): Pair<String, String>? {
            if (text.isEmpty() || !isDigit(text.first()) || !isDigit(text.last()) || !text.all { isDigit(it) || it == '.' || it == ',' }) return null
            val dots = text.count { it == '.' }; val commas = text.count { it == ',' }
            return when {
                dots == 0 && commas == 0 -> text to ""
                commas == 0 && isGrouped(text, '.', false) -> text.replace(".", "") to ""
                dots == 1 && commas == 0 -> split(text, '.', null)
                dots == 0 && commas == 1 -> split(text, ',', null)
                dots == 0 && isGrouped(text, ',', false) -> text.replace(",", "") to ""
                dots >= 1 && commas >= 1 -> if (text.lastIndexOf(',') > text.lastIndexOf('.')) split(text, ',', '.') else split(text, '.', ',')
                else -> null
            }
        }

        private fun split(text: String, mark: Char, grouping: Char?): Pair<String, String>? {
            val pieces = text.split(mark)
            if (pieces.size != 2 || pieces[0].isEmpty() || pieces[1].isEmpty() || !pieces[1].all(::isDigit)) return null
            val whole = pieces[0]
            if (grouping == null) return if (whole.all(::isDigit)) whole to pieces[1] else null
            if (!isGrouped(whole, grouping, true)) return null
            return whole.replace("$grouping", "") to pieces[1]
        }

        private fun isGrouped(text: String, mark: Char, leadingZero: Boolean): Boolean {
            val groups = text.split(mark)
            if (groups.size < 2) return false
            val head = groups.first()
            if (head.length !in 1..3 || !head.all(::isDigit) || (!leadingZero && head.first() == '0')) return false
            return groups.drop(1).all { it.length == 3 && it.all(::isDigit) }
        }

        /** "0912.345.678" (di động 10 số), "024.3825.1234" (máy bàn 11 số), "+84"/"84" thành "0"; khác thì chỉ gọn. */
        fun phoneText(text: String): String {
            val tidied = tidy(text)
            val body = if (tidied.startsWith("+")) tidied.drop(1) else tidied
            if (body.isEmpty() || !body.all { isDigit(it) || it in " .-()" }) return tidied
            var digits = body.filter(::isDigit)
            if (digits.startsWith("84") && (digits.length == 11 || digits.length == 12)) digits = "0" + digits.drop(2)
            else if (tidied.startsWith("+")) return tidied
            if (!digits.startsWith("0")) return tidied
            val sizes = when {
                digits.length == 10 && !digits.startsWith("02") -> listOf(4, 3, 3)
                digits.length == 11 && digits.startsWith("02") -> listOf(3, 4, 4)
                else -> return tidied
            }
            var rest = digits
            return sizes.joinToString(".") { n -> rest.take(n).also { rest = rest.drop(n) } }
        }

        /** Họ tên dưới chữ ký: viết hoa chữ cái đầu mỗi tiếng. */
        fun personName(text: String): String {
            val vi = Locale.forLanguageTag("vi-VN")
            return tidy(text).split(" ").filter { it.isNotEmpty() }.joinToString(" ") { word ->
                val lower = word.lowercase(vi)
                val first = lower.indexOfFirst { it.isLetter() }
                if (first < 0) lower else lower.substring(0, first) + lower.substring(first, first + 1).uppercase(vi) + lower.substring(first + 1)
            }
        }
    }
}

/** Địa bàn đang làm: "Kính gửi", địa danh dòng ký, địa chỉ theo thôn và mã xã. */
data class LandLocality(
    val id: UUID = UUID.randomUUID(),
    val level: Level = Level.COMMUNE,
    val name: String = "",
    /** Gõ cả chữ Tỉnh / Thành phố: "Tỉnh Bắc Ninh". */
    val province: String = "",
    /** Mã đơn vị hành chính cấp xã, 5 chữ số; có thể trống. */
    val communeCode: String = "",
    val hamlets: List<String> = emptyList(),
) {
    enum class Level(val raw: String) {
        COMMUNE("Xã"), WARD("Phường"), SPECIAL("Đặc khu");
        companion object { fun of(raw: String?) = entries.firstOrNull { it.raw == raw } ?: COMMUNE }
    }

    val title get() = LandForm.tidy(name).let { if (it.isEmpty()) "" else "${level.raw} $it" }
    val recipient get() = LandForm.tidy(name).let { if (it.isEmpty()) "" else "Ủy ban nhân dân ${level.raw.lowercase(Locale.forLanguageTag("vi"))} $it" }
    val place get() = LandForm.tidy(name)
    val hamletPrefix get() = if (level == Level.WARD) "Tổ dân phố" else "Thôn"

    /** "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"; phần nào trống thì bỏ. */
    fun address(hamlet: String): String {
        var h = LandForm.tidy(hamlet)
        if (h.isNotEmpty() && !hasHamletWord(h)) h = "$hamletPrefix $h"
        return listOf(h, title, LandForm.tidy(province)).filter { it.isNotEmpty() }.joinToString(", ")
    }

    /** Thôn có địa chỉ đúng bằng `text` (không kể khoảng trắng thừa); null khi không khớp thôn nào. */
    fun hamletAt(text: String): String? = LandForm.tidy(text).let { typed -> hamlets.firstOrNull { address(it) == typed } }

    companion object {
        private val hamletWords = listOf("thôn", "xóm", "làng", "ấp", "bản", "buôn", "tổ dân phố", "tdp", "tổ", "khu phố", "khu", "khối", "khóm", "tiểu khu")

        private fun hasHamletWord(hamlet: String): Boolean {
            val lowered = hamlet.lowercase(Locale.forLanguageTag("vi"))
            if (lowered.startsWith("tdp") && lowered.length > 3 && (lowered[3].isDigit() || lowered[3] == '.')) return true
            return hamletWords.any { lowered == it || lowered.startsWith("$it ") }
        }
    }
}

/** Phần "đơn" của một hồ sơ trong lô Đơn đăng ký đất đai. */
data class LandFormRecord(
    val form: LandForm = LandForm(),
    /** Bản chụp địa bàn lúc làm đơn. */
    val locality: LandLocality? = null,
    /** Thôn của hồ sơ: thư mục con khi xuất. */
    val hamlet: String = "",
    /** Tên file PNG chữ ký trong thư mục trang của lô. */
    val signature: String? = null,
    /** Đơn thứ 2, 3… của cùng thửa đầu (đất chia nhiều người): mã thêm " (2)"… Kho tự đánh. */
    val sameParcelNumber: Int? = null,
) {
    val parcelCode get() = locality?.let { form.caseCode(it.communeCode) }
    val code: String? get() { val p = parcelCode ?: return null; val n = sameParcelNumber; return if (n != null && n >= 2) "$p ($n)" else p }
    val title get() = code ?: LandForm.tidy(form.fullName).let { if (it.isEmpty()) "Đơn chưa có tên" else "Đơn · $it" }
    val tidyHamlet get() = LandForm.tidy(hamlet)
    val isReady get() = code != null && tidyHamlet.isNotEmpty()

    /** Chưa có gì của người dùng (địa chỉ còn đúng địa chỉ thôn app tự điền thì không tính). */
    val isBlank: Boolean
        get() {
            if (signature != null) return false
            val loc = locality
            if (loc == null || tidyHamlet.isEmpty()) return form.isBlank
            val filled = loc.address(hamlet)
            fun typed(a: String) = if (LandForm.tidy(a) == filled) "" else a
            val own = form.copy(address = typed(form.address), parcel = form.parcel.copy(address = typed(form.parcel.address)),
                parcels = form.parcels.map { it.copy(address = typed(it.address)) })
            return own.isBlank
        }

    /**
     * Người dùng sửa ô của đơn: địa chỉ thửa (`LandForm.siteAddress`) vừa đổi thành đúng địa chỉ một thôn của địa bàn `area` thì thôn
     * của đơn đổi theo; địa chỉ gõ tay không khớp thôn nào thì giữ thôn đang chọn. Địa chỉ của chủ không quyết định thôn. Chỉ xét khi
     * địa chỉ thửa vừa đổi: thôn tự chọn ở ô Thôn không bị kéo lại khi sửa ô khác.
     */
    fun edited(next: LandForm, area: LandLocality?): LandFormRecord {
        val found = if (next.siteAddress == form.siteAddress) null else area?.hamletAt(next.siteAddress)
        return if (found == null || found == hamlet) copy(form = next) else copy(form = next, locality = area, hamlet = found)
    }

    /** Đơn như sẽ in: thêm "Kính gửi" và địa danh dòng ký theo địa bàn. */
    val composed get() = form.copy(recipient = locality?.recipient ?: "", place = locality?.place ?: "")
}

/** Gợi ý cho ô Mục đích sử dụng, Thời hạn, Nguồn gốc. */
object LandUseCatalog {
    data class Code(val code: String, val name: String)

    val terms = listOf("Lâu dài", "50 năm")
    val origins = listOf(
        "Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
        "Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất không thu tiền sử dụng đất",
        "Nhà nước công nhận quyền sử dụng đất như Nhà nước giao đất có thu tiền sử dụng đất",
        "Nhà nước giao đất không thu tiền sử dụng đất",
        "Nhà nước giao đất có thu tiền sử dụng đất",
        "Nhà nước giao đất để quản lý",
        "Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Nhận chuyển nhượng đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
        "Được tặng cho đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Được tặng cho đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
        "Nhận thừa kế đất được Công nhận QSDĐ như giao đất có thu tiền sử dụng đất",
        "Nhận thừa kế đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất",
    )

    /** Đọc bảng mã (`land-classification-codes.json`): nhóm NNP cho mẫu nông nghiệp, ONT cho mẫu đất ở, đúng thứ tự file. */
    fun groups(json: String): Pair<List<Code>, List<Code>> = runCatching {
        val root = kotlinx.serialization.json.Json.parseToJsonElement(json) as kotlinx.serialization.json.JsonObject
        val cats = ((root["landClassificationCodes"] as kotlinx.serialization.json.JsonObject)["A"] as kotlinx.serialization.json.JsonObject)["categories"]
            as kotlinx.serialization.json.JsonObject
        fun s(o: kotlinx.serialization.json.JsonObject, k: String) = (o[k] as? kotlinx.serialization.json.JsonPrimitive)?.content
        fun group(code: String): List<Code> {
            val found = ArrayList<Code>()
            fun visit(node: kotlinx.serialization.json.JsonObject) {
                val c = s(node, "code"); val n = s(node, "name")
                if (c != null && n != null) found += Code(c, n)
                (node["subitems"] as? kotlinx.serialization.json.JsonObject)?.values?.forEach { visit(it as kotlinx.serialization.json.JsonObject) }
            }
            for (cat in cats.values) {
                val o = cat as kotlinx.serialization.json.JsonObject
                if (s(o, "code") == code) (o["items"] as? kotlinx.serialization.json.JsonObject)?.values?.forEach { visit(it as kotlinx.serialization.json.JsonObject) }
            }
            return found
        }
        group("NNP") to group("PNN").filter { it.code == "ONT" }
    }.getOrDefault(emptyList<Code>() to emptyList())
}
