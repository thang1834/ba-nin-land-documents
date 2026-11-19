package com.stephhoang.smartdoc.core.form

import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.CaseRecord
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.intOrNull
import java.text.Normalizer
import java.util.UUID

/** Khóa JSON của đơn trong manifest, như `Codable` của Swift (mọi trường không tùy chọn đều ghi, kể cả chuỗi rỗng). */
object LandFormJson {
    fun record(r: LandFormRecord): JsonObject = JsonObject(listOfNotNull(
        "form" to form(r.form),
        r.locality?.let { "locality" to locality(it) },
        "hamlet" to JsonPrimitive(r.hamlet),
        r.signature?.let { "signature" to JsonPrimitive(it) },
        r.sameParcelNumber?.let { "sameParcelNumber" to JsonPrimitive(it) },
    ).toMap())

    fun form(f: LandForm) = JsonObject(mapOf(
        "template" to JsonPrimitive(f.template.raw), "fullName" to JsonPrimitive(f.fullName), "idNumber" to JsonPrimitive(f.idNumber),
        "address" to JsonPrimitive(f.address), "phone" to JsonPrimitive(f.phone), "email" to JsonPrimitive(f.email),
        "attachments" to JsonArray(f.attachments.map(::JsonPrimitive)), "parcel" to parcel(f.parcel), "since" to JsonPrimitive(f.since),
        "parcels" to JsonArray(f.parcels.map(::parcel)), "recipient" to JsonPrimitive(f.recipient), "place" to JsonPrimitive(f.place),
        "day" to JsonPrimitive(f.day), "month" to JsonPrimitive(f.month), "year" to JsonPrimitive(f.year),
    ))

    fun parcel(p: LandParcel) = JsonObject(mapOf(
        "id" to JsonPrimitive(p.id.toString().uppercase()), "number" to JsonPrimitive(p.number), "sheet" to JsonPrimitive(p.sheet),
        "address" to JsonPrimitive(p.address), "area" to JsonPrimitive(p.area), "landUse" to JsonPrimitive(p.landUse),
        "term" to JsonPrimitive(p.term), "origin" to JsonPrimitive(p.origin),
    ))

    fun locality(l: LandLocality) = JsonObject(mapOf(
        "id" to JsonPrimitive(l.id.toString().uppercase()), "level" to JsonPrimitive(l.level.raw), "name" to JsonPrimitive(l.name),
        "province" to JsonPrimitive(l.province), "communeCode" to JsonPrimitive(l.communeCode),
        "hamlets" to JsonArray(l.hamlets.map(::JsonPrimitive)),
    ))

    private fun JsonObject.s(k: String) = (this[k] as? JsonPrimitive)?.contentOrNull
    private fun JsonObject.i(k: String) = (this[k] as? JsonPrimitive)?.intOrNull
    private fun JsonObject.strings(k: String) = (this[k] as? JsonArray)?.mapNotNull { (it as? JsonPrimitive)?.contentOrNull }
    private fun uuid(t: String?) = t?.let { runCatching { UUID.fromString(it) }.getOrNull() } ?: UUID.randomUUID()

    /** Thiếu khóa nào thì lấy mặc định, như bộ đọc của Swift. */
    fun readRecord(e: JsonElement): LandFormRecord {
        val o = e as JsonObject
        return LandFormRecord(
            form = (o["form"] as? JsonObject)?.let(::readForm) ?: LandForm(),
            locality = (o["locality"] as? JsonObject)?.let(::readLocality),
            hamlet = o.s("hamlet") ?: "",
            signature = o.s("signature"),
            sameParcelNumber = o.i("sameParcelNumber"),
        )
    }

    fun readForm(o: JsonObject): LandForm {
        val d = LandForm(template = LandFormTemplate.of(o.s("template")))
        return d.copy(
            fullName = o.s("fullName") ?: d.fullName, idNumber = o.s("idNumber") ?: d.idNumber, address = o.s("address") ?: d.address,
            phone = o.s("phone") ?: d.phone, email = o.s("email") ?: d.email, attachments = o.strings("attachments") ?: d.attachments,
            parcel = (o["parcel"] as? JsonObject)?.let(::readParcel) ?: d.parcel, since = o.s("since") ?: d.since,
            parcels = (o["parcels"] as? JsonArray)?.mapNotNull { (it as? JsonObject)?.let(::readParcel) } ?: d.parcels,
            recipient = o.s("recipient") ?: d.recipient, place = o.s("place") ?: d.place,
            day = o.i("day") ?: d.day, month = o.i("month") ?: d.month, year = o.i("year") ?: d.year,
        )
    }

    fun readParcel(o: JsonObject) = LandParcel(uuid(o.s("id")), o.s("number") ?: "", o.s("sheet") ?: "", o.s("address") ?: "",
        o.s("area") ?: "", o.s("landUse") ?: "", o.s("term") ?: "", o.s("origin") ?: "")

    fun readLocality(o: JsonObject) = LandLocality(uuid(o.s("id")), LandLocality.Level.of(o.s("level")), o.s("name") ?: "",
        o.s("province") ?: "", o.s("communeCode") ?: "", o.strings("hamlets") ?: emptyList())
}

/** Đánh số các đơn cùng thửa đầu trong lô (đất chia cho nhiều người), như `Batch.numberSameParcelForms` của Swift. */
fun Batch.numberSameParcelForms(): Batch {
    val cases = this.cases.toMutableList()
    val groups = LinkedHashMap<String, MutableList<Int>>()
    cases.forEachIndexed { i, c -> c.form?.parcelCode?.let { groups.getOrPut(it.lowercase()) { ArrayList() }.add(i) } }
    fun set(i: Int, n: Int?) { cases[i] = cases[i].copy(form = cases[i].form!!.copy(sameParcelNumber = n)) }
    cases.forEachIndexed { i, c ->
        if (c.form?.sameParcelNumber != null) {
            val shared = c.form.parcelCode?.let { (groups[it.lowercase()]?.size ?: 0) > 1 } ?: false
            if (!shared) set(i, null)
        }
    }
    for (members in groups.values) {
        if (members.size < 2) continue
        val ordered = members.sortedWith(compareBy({ cases[it].form?.sameParcelNumber ?: 1 }, { it }))
        set(ordered[0], null)
        val used = hashSetOf(1)
        val unnumbered = ArrayList<Int>()
        for (i in ordered.drop(1)) {
            val n = cases[i].form?.sameParcelNumber
            if (n != null && n >= 2 && used.add(n)) continue
            unnumbered += i
        }
        var next = 2
        for (i in unnumbered) {
            while (next in used) next++
            set(i, next); used += next
        }
    }
    return copy(cases = cases)
}

/** Gõ hoặc dán nhanh nhiều thửa: mỗi dòng một thửa (`ParcelQuickEntry` của lõi Swift). */
object ParcelQuickEntry {
    data class Row(val sheet: String, val number: String, val area: String, val note: String, val unsure: Boolean)

    private val delimiters = listOf('\t', ';', '|')
    private enum class Column { INDEX, SHEET, NUMBER, AREA, NOTE, OTHER }

    fun parse(text: String): List<Row> {
        val rows = ArrayList<Row>()
        var columns: List<Column>? = null
        val lines = ArrayList<List<String>>()
        for (raw in Normalizer.normalize(text, Normalizer.Form.NFC).split(Regex("\r\n|\r|\n| | "))) {
            if (LandForm.tidy(raw).isEmpty()) continue
            var fields = split(raw)
            if (isHeader(fields)) {
                columns = if (raw.any { it in delimiters }) fields.map(::column) else null
                continue
            }
            if (isColumnNumbers(fields)) continue
            val firstFilled = fields.firstOrNull { it.isNotEmpty() }
            if (firstFilled != null && isSummary(firstFilled)) continue
            val cols = columns
            if (cols != null) { row(fields, cols)?.let { rows += it }; continue }
            if (fields.isNotEmpty() && Regex("""^\d+[.),]$""").matches(fields.first())) fields = fields.drop(1)
            lines += fields
        }
        val numbered = hasIndexColumn(lines)
        for (f in lines) rows += row(f, numbered)
        return rows
    }

    private fun split(line: String): List<String> {
        val d = delimiters.firstOrNull { line.contains(it) } ?: return line.split(Regex("\\s+")).filter { it.isNotEmpty() }
        val fields = line.split(d).map { LandForm.tidy(it) }.toMutableList()
        if (d == '|' && fields.firstOrNull()?.isEmpty() == true) fields.removeAt(0)
        while (fields.lastOrNull()?.isEmpty() == true) fields.removeAt(fields.size - 1)
        return fields
    }

    private fun folded(t: String) = LandForm.tidy(t).lowercase()

    private fun isHeader(fields: List<String>): Boolean {
        val line = folded(fields.joinToString(" ")).replace("m2", "m").replace("m²", "m")
        if (line.any { it.isDigit() }) return false
        return listOf("stt", "số tờ", "tờ bản đồ", "số thửa", "thửa đất", "diện tích").any { line.contains(it) } ||
            fields.map(::folded).any { it == "tờ" || it == "thửa" }
    }

    private fun isColumnNumbers(fields: List<String>): Boolean {
        val filled = fields.filter { it.isNotEmpty() }
        return filled.isNotEmpty() && filled.all { Regex("""^\(\d+\)$""").matches(it) }
    }

    private fun isSummary(first: String) = folded(first).let { it.startsWith("tổng") || it.startsWith("cộng") }

    private fun column(heading: String): Column {
        val t = folded(heading)
        return when {
            t.contains("stt") || t.contains("thứ tự") || t == "tt" -> Column.INDEX
            t.contains("diện tích") || t.contains("m2") || t.contains("m²") || t == "dt" -> Column.AREA
            listOf("xứ đồng", "địa danh", "địa chỉ", "cánh đồng", "khu vực", "vị trí").any { t.contains(it) } -> Column.OTHER
            t.contains("ghi chú") -> Column.NOTE
            t.contains("thửa") -> Column.NUMBER
            t.contains("tờ") -> Column.SHEET
            else -> Column.OTHER
        }
    }

    private fun isIdentifier(t: String) = Regex("""^\d{1,5}[A-Za-z]?$""").matches(t)
    private fun isArea(t: String) = Regex("""^\d+(?:[.,]\d+)*(?:\s*m[2²])?$""", RegexOption.IGNORE_CASE).matches(t)

    private fun area(t: String): String {
        var v = LandForm.tidy(t).replace(Regex("""\s*m[2²]$""", RegexOption.IGNORE_CASE), "")
        if (!v.contains(',') && v.count { it == '.' } == 1) v = v.replace('.', ',')
        return v
    }

    private fun hasIndexColumn(lines: List<List<String>>): Boolean {
        if (lines.isEmpty()) return false
        val shaped = lines.all { f -> f.size >= 4 && f[0].isNotEmpty() && f[0].all { it.isDigit() } && isIdentifier(f[1]) && isIdentifier(f[2]) && f.drop(3).any(::isArea) }
        if (!shaped) return false
        if (lines.all { isArea(it[3]) }) return true
        val idx = lines.mapNotNull { it[0].toIntOrNull() }
        return idx.size >= 2 && idx.zipWithNext().all { (a, b) -> b == a + 1 }
    }

    private fun finished(sheet: String, number: String, area: String, note: String): Row {
        val missing = listOfNotNull("số tờ".takeIf { sheet.isEmpty() }, "số thửa".takeIf { number.isEmpty() }, "diện tích".takeIf { area.isEmpty() })
        val doubts = ArrayList<String>()
        if (missing.isNotEmpty()) doubts += "Thiếu " + missing.joinToString(", ")
        if ((sheet.isNotEmpty() && !isIdentifier(sheet)) || (number.isNotEmpty() && !isIdentifier(number))) doubts += "Số tờ hoặc số thửa không đúng dạng số"
        return Row(sheet, number, area, (listOf(note) + doubts).filter { it.isNotEmpty() }.joinToString(". "), doubts.isNotEmpty())
    }

    private fun row(input: List<String>, numbered: Boolean): Row {
        val f = (if (numbered) input.drop(1) else input).toMutableList()
        if (f.size == 2 && isArea(f[1]) && !isIdentifier(f[1])) f.add(0, "")
        if (f.size == 1) f.add(0, "")
        val sheet = f.firstOrNull() ?: ""; val number = f.getOrNull(1) ?: ""
        val rest = f.drop(2)
        val found = rest.firstOrNull()?.takeIf(::isArea) ?: rest.lastOrNull(::isArea) ?: ""
        return finished(LandForm.tidy(sheet), LandForm.tidy(number), area(found), "")
    }

    private fun row(fields: List<String>, columns: List<Column>): Row? {
        var sheet = ""; var number = ""; var found = ""; val notes = ArrayList<String>()
        for ((c, v) in columns.zip(fields)) {
            if (v.isEmpty()) continue
            when (c) { Column.SHEET -> sheet = v; Column.NUMBER -> number = v; Column.AREA -> found = v; Column.NOTE -> notes += v; else -> {} }
        }
        if (sheet.isEmpty() && number.isEmpty() && found.isEmpty()) return null
        return finished(sheet, number, area(found), notes.joinToString(". "))
    }
}

/** Mã QR của thẻ căn cước: "số|số cũ|họ tên|ddMMyyyy|giới tính|địa chỉ|ngày cấp" (`CitizenCard.parseQR`). */
object CitizenCardQr {
    data class Info(val number: String, val fullName: String, val birthDate: String, val sex: String, val address: String)

    fun parse(payload: String): Info? {
        val parts = Normalizer.normalize(payload, Normalizer.Form.NFC).split("|").map { it.trim().split(Regex("\\s+")).filter { w -> w.isNotEmpty() }.joinToString(" ") }
        if (parts.size < 3 || parts[0].length != 12 || !parts[0].all { it in '0'..'9' } || parts[2].isEmpty()) return null
        fun part(i: Int) = parts.getOrElse(i) { "" }
        val b = part(3)
        val birth = when {
            b.length == 8 && b.all { it in '0'..'9' } -> "${b.take(2)}/${b.substring(2, 4)}/${b.takeLast(4)}"
            Regex("""^\d{2}/\d{2}/\d{4}$""").matches(b) -> b
            else -> ""
        }
        return Info(parts[0], parts[2], birth, part(4), part(5))
    }
}

/** Tên file / thư mục của hồ sơ đơn (`LandFormCase`). */
object LandFormCase {
    fun fileName(code: String, kind: com.stephhoang.smartdoc.core.DocumentKind) = "${code}_${kind.raw}.pdf"

    /** NFC, bỏ khoảng trắng hai đầu; null khi trống, có "/" ":" hay ký tự điều khiển, hoặc bắt đầu bằng dấu chấm. */
    fun folderName(raw: String): String? {
        val name = Normalizer.normalize(raw, Normalizer.Form.NFC).trim()
        if (name.isEmpty() || name.startsWith(".") || name.contains('/') || name.contains(':') || name.any { Character.getType(it) == Character.CONTROL.toInt() }) return null
        return name
    }
}

/** Kiểm lô đơn trước khi xuất (`LandFormExport.check`). */
object LandFormExportCheck {
    data class Result(val blockers: List<String>, val warnings: List<String>) { val canExport get() = blockers.isEmpty() }

    fun filled(batch: Batch): List<CaseRecord> = batch.cases.filter { c -> c.form?.isBlank != true || c.gcnPages.isNotEmpty() || c.gtPages.isNotEmpty() }

    /** Đơn đủ mã + thôn (tên làm thư mục được): phần được tải lên Drive; đơn còn lại bỏ qua (từng đơn đã có dòng cam "cần sửa"). */
    fun ready(batch: Batch): List<CaseRecord> = filled(batch).filter { c ->
        val r = c.form ?: return@filter false
        r.isReady && LandFormCase.folderName(r.code!!) != null && LandFormCase.folderName(r.tidyHamlet) != null
    }

    /** Kiểm phần đơn đủ mã + thôn ([ready]): mã trùng, dấu {{ }} vẫn chặn; chưa đơn nào đủ thì như [check] cả lô (câu thiếu mã / thôn). */
    fun checkReady(batch: Batch): Result {
        val ready = ready(batch)
        return if (ready.isEmpty()) check(batch) else check(batch.copy(cases = ready))
    }

    fun check(batch: Batch): Result {
        val blockers = ArrayList<String>(); val warnings = ArrayList<String>()
        val cases = filled(batch)
        if (batch.cases.isEmpty()) blockers += "Lô chưa có hồ sơ."
        else if (cases.isEmpty()) blockers += "Lô chỉ có đơn trống. Hãy điền ít nhất một đơn rồi xuất lại."
        fun f(c: CaseRecord) = c.form ?: LandFormRecord()
        cases.count { f(it).code == null }.takeIf { it > 0 }?.let { blockers += "$it đơn chưa đủ mã: cần mã xã của địa bàn, số tờ, số thửa." }
        cases.count { f(it).tidyHamlet.isEmpty() }.takeIf { it > 0 }?.let { blockers += "$it đơn chưa chọn thôn." }
        cases.count { val r = f(it); (r.tidyHamlet.isNotEmpty() && LandFormCase.folderName(r.tidyHamlet) == null) || (r.code != null && LandFormCase.folderName(r.code!!) == null) }
            .takeIf { it > 0 }?.let { blockers += "$it đơn có tên thôn không làm tên thư mục được: bỏ dấu \"/\", \":\" và dấu chấm ở đầu tên thôn." }
        val repeated = cases.filter { f(it).code != null }.groupBy { f(it).code!!.lowercase() }.values.filter { it.size > 1 }
        if (repeated.isNotEmpty()) blockers += "Có mã đơn bị trùng: " + repeated.map { f(it[0]).code!! }.sorted().take(3).joinToString(", ") + ". Hai đơn không ghi chung một thư mục được."
        cases.count { it.gcnPages.isEmpty() && f(it).composed.containsBraces }.takeIf { it > 0 }
            ?.let { blockers += "$it đơn có \"{{\" hoặc \"}}\" trong chữ đã gõ (trùng ô giữ chỗ của mẫu Word). Hãy bỏ các dấu đó." }
        cases.count { it.gtPages.isEmpty() }.takeIf { it > 0 }?.let { warnings += "$it đơn chưa có GT." }
        cases.count { it.gcnPages.isEmpty() && f(it).signature == null }.takeIf { it > 0 }?.let { warnings += "$it đơn chưa ký và chưa có trang quét." }
        cases.count { it.gtPages.size > 1 && it.gtPages.size % 2 != 0 }.takeIf { it > 0 }?.let { warnings += "$it đơn có GT số trang lẻ." }
        return Result(blockers, warnings)
    }
}
