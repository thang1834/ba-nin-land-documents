package com.stephhoang.smartdoc.core.docx

import com.stephhoang.smartdoc.core.form.LandForm
import org.w3c.dom.Document
import org.w3c.dom.Element
import org.w3c.dom.Node
import java.text.Normalizer
import kotlin.math.max
import kotlin.math.roundToInt

/** Lỗi khi điền mẫu, cùng câu với `LandFormError` của lõi Swift. */
class LandFormError(message: String) : Exception(message) {
    companion object {
        fun brokenTemplate(name: String) = LandFormError("Mẫu Word \"$name\" bị hỏng nên không điền được — cài lại Bá Nin Quét rồi thử lại.")
        fun leftover(names: List<String>) = LandFormError("Mẫu Word còn ô chưa điền được: ${names.joinToString(", ")} — dùng lại mẫu gốc của ứng dụng.")
        val braces = LandFormError("Chữ gõ không được có \"{{\" hoặc \"}}\" (trùng ô giữ chỗ của mẫu Word) — sửa lại ô đó.")
        fun brokenImage(what: String) = LandFormError("Ảnh $what không đọc được — chụp hoặc ký lại trên điện thoại rồi thử lại.")
    }
}

/**
 * Điền mẫu Word của Đơn đăng ký đất đai — chuyển từ `LandFormDocx.swift`: thay ô `{{…}}`, nơi nhận, giấy tờ nộp kèm, dòng
 * liên hệ, bảng thửa của mẫu nhiều thửa, chữ ký và họ tên, trang thẻ căn cước. Làm thẳng trên cây XML, giữ nguyên mọi thứ
 * khác của mẫu.
 *
 * `measure` đo bề rộng (pt) một dòng chữ ở cỡ chữ nội dung (13 pt, Times) như bộ dựng PDF — để biết dòng liên hệ có vừa
 * một dòng không.
 */
class DocxFiller(template: ByteArray, private val name: String, private val measure: (String) -> Double) {
    val pkg: DocxPackage = DocxPackage.read(template) ?: throw LandFormError.brokenTemplate(name)
    private val document: Document = pkg.xml(DOCUMENT) ?: throw LandFormError.brokenTemplate(name)
    private val body: Element = document.documentElement.takeIf { it.isW("document") }?.wChild("body") ?: throw LandFormError.brokenTemplate(name)
    private val pictures = HashMap<String, Picture>()
    private var lastShapeId: Int? = null

    private data class Picture(val relationshipId: String, val fileName: String, val width: Int, val height: Int)

    fun fill(form: LandForm, signature: ByteArray?, cards: List<ByteArray>): DocxPackage {
        if (form.containsBraces) throw LandFormError.braces
        val values = form.placeholders()
        val recipient = LandForm.tidy(form.recipient)
        setRecipient(recipient.ifEmpty { LandForm.LONG_BLANK })
        setAttachments(form.attachments)
        replacePlaceholders(values)
        fitContactLine()
        if (form.template.hasParcelTable) appendParcelTable(form, values)
        val leftovers = leftoverPlaceholders()
        if (leftovers.isNotEmpty()) throw LandFormError.leftover(leftovers)
        placeSignature(signature?.takeIf { it.isNotEmpty() }, LandForm.personName(form.fullName))
        appendCardPage(cards.filter { it.isNotEmpty() })
        return pkg
    }

    // ---- dựng phần tử

    private fun nsOf(prefix: String) = when (prefix) {
        "w" -> Ns.W; "wp" -> Ns.WP; "a" -> Ns.A; "pic" -> Ns.PIC; "r" -> Ns.R; "xml" -> "http://www.w3.org/XML/1998/namespace"; else -> null
    }

    private fun el(qname: String, attrs: List<Pair<String, String>> = emptyList(), kids: List<Element> = emptyList()): Element {
        val prefix = qname.substringBefore(':', "")
        val e = document.createElementNS(nsOf(prefix), qname)
        for ((k, v) in attrs) {
            val p = k.substringBefore(':', "")
            if (p.isEmpty()) e.setAttribute(k, v) else e.setAttributeNS(nsOf(p), k, v)
        }
        kids.forEach { e.appendChild(it) }
        return e
    }

    private fun runText(run: Element): String {
        val sb = StringBuilder()
        for (c in run.children()) {
            if (c.namespaceURI != Ns.W) continue
            when (c.localName) {
                "t" -> sb.append(c.textContent)
                "tab", "ptab" -> sb.append('\t')
                "cr" -> sb.append('\n')
                "noBreakHyphen" -> sb.append('-')
                "br" -> { val t = c.wAttr("type"); if (t == null || t == "textWrapping") sb.append('\n') }
            }
        }
        return sb.toString()
    }

    private fun paragraphText(p: Element) = p.wChildren("r").joinToString("") { runText(it) }

    private fun removeContent(e: Element, keeping: String) {
        var n: Node? = e.firstChild
        while (n != null) {
            val next = n.nextSibling
            if (!(n is Element && n.isW(keeping))) e.removeChild(n)
            n = next
        }
    }

    /** Thêm chữ vào run; "\n" thành `w:br`, "\t" thành `w:tab`; chữ có khoảng trắng hai đầu giữ bằng xml:space. */
    private fun appendText(text: String, run: Element) {
        val pending = StringBuilder()
        fun flush() {
            if (pending.isEmpty()) return
            val chunk = pending.toString()
            val t = el("w:t")
            t.appendChild(document.createTextNode(chunk))
            if (chunk.first().isWhitespace() || chunk.last().isWhitespace()) t.setAttributeNS("http://www.w3.org/XML/1998/namespace", "xml:space", "preserve")
            run.appendChild(t)
            pending.setLength(0)
        }
        for (c in text) when (c) {
            '\n', '\r' -> { flush(); run.appendChild(el("w:br")) }
            '\t' -> { flush(); run.appendChild(el("w:tab")) }
            else -> pending.append(c)
        }
        flush()
    }

    private fun setRunText(text: String, run: Element) { removeContent(run, "rPr"); appendText(text, run) }

    private fun newRun(text: String = "", bold: Boolean = false, italic: Boolean = false, halfPoints: Int? = null): Element {
        val fmt = ArrayList<Element>()
        if (bold) fmt += el("w:b")
        if (italic) fmt += el("w:i")
        if (halfPoints != null) fmt += el("w:sz", listOf("w:val" to "$halfPoints"))
        val run = el("w:r", kids = if (fmt.isEmpty()) emptyList() else listOf(el("w:rPr", kids = fmt)))
        appendText(text, run)
        return run
    }

    private fun newParagraph(alignment: String? = null, before: Int? = null, after: Int? = null, runs: List<Element>): Element {
        val fmt = ArrayList<Element>()
        val spacing = listOfNotNull(before?.let { "w:before" to "$it" }, after?.let { "w:after" to "$it" })
        if (spacing.isNotEmpty()) fmt += el("w:spacing", spacing)
        if (alignment != null) fmt += el("w:jc", listOf("w:val" to alignment))
        return el("w:p", kids = (if (fmt.isEmpty()) emptyList() else listOf(el("w:pPr", kids = fmt))) + runs)
    }

    // ---- chữ

    private val bodyParagraphs get() = body.wChildren("p")
    private fun trimmed(t: String) = Normalizer.normalize(t, Normalizer.Form.NFC).trim()

    private fun setText(text: String, p: Element) {
        val runs = p.wChildren("r")
        val first = runs.firstOrNull() ?: run { p.appendChild(newRun(text)); return }
        setRunText(text, first)
        runs.drop(1).forEach { setRunText("", it) }
    }

    private fun setRecipient(recipient: String) {
        val p = bodyParagraphs.firstOrNull { trimmed(paragraphText(it)).startsWith("Kính gửi") } ?: return
        setText("Kính gửi: ", p)
        val name = newRun(recipient, bold = true)
        val format = p.wChildren("r").firstOrNull()?.wChild("rPr")?.cloneNode(true) as? Element
        if (format != null) {
            if (format.wChild("b") == null) {
                val kids = format.children()
                val at = kids.takeWhile { it.isW("rStyle") || it.isW("rFonts") }.size
                val b = el("w:b")
                if (at < kids.size) format.insertBefore(b, kids[at]) else format.appendChild(b)
            }
            name.wChild("rPr")?.let { name.removeChild(it) }
            name.insertBefore(format, name.firstChild)
        }
        p.appendChild(name)
    }

    private fun lineNumber(text: String): Int? {
        val rest = text.trimStart()
        if (rest.length < 3 || rest[0] != '(' || !rest[1].isDigit() || rest[2] != ')') return null
        return rest[1].digitToInt()
    }

    private fun setAttachments(attachments: List<String>) {
        val ps = bodyParagraphs
        val heading = ps.indexOfFirst { trimmed(paragraphText(it)).startsWith("3. Những giấy tờ") }
        if (heading < 0) return
        for (p in ps.drop(heading + 1)) {
            val n = lineNumber(paragraphText(p)) ?: break
            val text = if (n in 1..attachments.size) LandForm.tidy(attachments[n - 1]) else ""
            setText(if (text.isEmpty()) "($n)${LandForm.DOT_LINE}" else "($n) $text", p)
        }
    }

    /** Dòng "d) Điện thoại liên hệ… Hộp thư điện tử…": không vừa một dòng thì bớt dấu "…" của hộp thư trống, hay xuống dòng. */
    private fun fitContactLine() {
        val label = "Hộp thư điện tử"
        val p = bodyParagraphs.firstOrNull { trimmed(paragraphText(it)).startsWith("d) Điện thoại liên hệ") } ?: return
        var text = Normalizer.normalize(paragraphText(p), Normalizer.Form.NFC)
        if (text.contains('\n') || !text.contains(" $label")) return
        val indent = p.wChild("pPr")?.wChild("ind")?.wAttr("firstLine")?.toIntOrNull() ?: 0
        val room = (textWidth - indent) / 20.0 - LINE_SLACK
        if (measure(text) <= room) return
        if (text.endsWith(": " + LandForm.CONTACT_BLANK)) {
            var shorter = text
            while (shorter.endsWith("…".repeat(4)) && measure(shorter) > room) shorter = shorter.dropLast(1)
            if (measure(shorter) <= room) { setText(shorter, p); return }
        }
        val at = text.indexOf(" $label")
        text = text.substring(0, at) + "\n" + label + text.substring(at + 1 + label.length)
        setText(text, p)
        setAlignment("left", p)
    }

    private fun setAlignment(value: String, p: Element) {
        val jc = el("w:jc", listOf("w:val" to value))
        val format = p.wChild("pPr") ?: el("w:pPr").also { p.insertBefore(it, p.firstChild) }
        format.wChild("jc")?.let { format.replaceChild(jc, it); return }
        val after = setOf("textDirection", "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange")
        val next = format.children().firstOrNull { it.namespaceURI == Ns.W && it.localName in after }
        if (next != null) format.insertBefore(jc, next) else format.appendChild(jc)
    }

    private fun substituted(text: String, values: Map<String, String>): String? {
        var changed = false
        val out = TOKEN.replace(text) { m -> values[m.value]?.also { changed = true } ?: m.value }
        return if (changed) out else null
    }

    private fun replacePlaceholders(values: Map<String, String>) {
        for (p in body.descendants(Ns.W, "p")) {
            val runs = p.wChildren("r")
            val text = runs.joinToString("") { runText(it) }
            if (text.contains(TABLE_TOKEN) || substituted(text, values) == null) continue
            for (r in runs) substituted(runText(r), values)?.let { setRunText(it, r) }
            val first = runs.firstOrNull() ?: continue
            val whole = substituted(runs.joinToString("") { runText(it) }, values) ?: continue
            setRunText(whole, first)
            runs.drop(1).forEach { setRunText("", it) }
        }
    }

    private fun leftoverPlaceholders(): List<String> {
        val names = sortedSetOf<String>()
        for (p in body.descendants(Ns.W, "p")) {
            val text = p.descendants(Ns.W, "t").joinToString("") { it.textContent }
            TOKEN.findAll(text).forEach { names += it.value }
        }
        return names.toList()
    }

    // ---- bảng thửa

    private fun appendBlock(block: Element) {
        val section = body.wChildren("sectPr").lastOrNull()
        if (section != null) body.insertBefore(block, section) else body.appendChild(block)
    }

    /** Bề rộng vùng chữ (twip); thiếu thì 9354 (A4, lề trái 30, phải 15 mm). */
    private val textWidth: Int
        get() {
            val s = body.wChildren("sectPr").lastOrNull()
            val m = s?.wChild("pgMar")
            val page = s?.wChild("pgSz")?.wAttr("w")?.toIntOrNull()
            val left = m?.wAttr("left")?.toIntOrNull(); val right = m?.wAttr("right")?.toIntOrNull()
            return if (page != null && left != null && right != null && page - left - right > 0) page - left - right else 9354
        }

    private fun parcelColumnWidths(): List<Int> {
        val total = textWidth; val sum = PARCEL_SHARES.sum()
        val widths = PARCEL_SHARES.dropLast(1).map { (total * it / sum).roundToInt() }.toMutableList()
        widths += total - widths.sum()
        return widths
    }

    private fun appendParcelTable(form: LandForm, values: Map<String, String>) {
        for (p in body.descendants(Ns.W, "p")) if (paragraphText(p).contains(TABLE_TOKEN)) removeContent(p, "pPr")
        val widths = parcelColumnWidths()
        fun cell(column: Int, alignment: String?, runs: List<Element>) = el("w:tc", kids = listOf(
            el("w:tcPr", kids = listOf(el("w:tcW", listOf("w:type" to "dxa", "w:w" to "${widths[column]}")), el("w:vAlign", listOf("w:val" to "center")))),
            newParagraph(alignment, 0, 0, runs)))
        val rows = arrayListOf(
            el("w:tr", kids = PARCEL_HEADINGS.mapIndexed { i, h -> cell(i, "center", listOf(newRun(h, bold = true, halfPoints = TABLE_SIZE))) }),
            el("w:tr", kids = PARCEL_HEADINGS.indices.map { cell(it, "center", listOf(newRun("(${it + 1})", italic = true, halfPoints = TABLE_SIZE - 2))) }),
        )
        form.filledParcels.forEachIndexed { index, p ->
            val texts = listOf("${index + 1}", LandForm.tidy(p.number), LandForm.tidy(p.sheet), LandForm.tidy(p.address),
                LandForm.areaText(p.area), LandForm.landCode(p.landUse), LandForm.tidy(p.term), LandForm.tidy(p.origin))
            rows += el("w:tr", kids = texts.mapIndexed { c, t -> cell(c, if (c == 3 || c == 7) null else "center", listOf(newRun(t, halfPoints = TABLE_SIZE))) })
        }
        val look = listOf("w:firstColumn" to "1", "w:firstRow" to "1", "w:lastColumn" to "0", "w:lastRow" to "0", "w:noHBand" to "0", "w:noVBand" to "1", "w:val" to "04A0")
        val props = el("w:tblPr", kids = listOf(el("w:tblStyle", listOf("w:val" to "TableGrid")), el("w:tblW", listOf("w:type" to "auto", "w:w" to "0")), el("w:tblLook", look)))
        val grid = el("w:tblGrid", kids = widths.map { el("w:gridCol", listOf("w:w" to "$it")) })
        appendBlock(el("w:tbl", kids = listOf(props, grid) + rows))
        appendBlock(newParagraph(after = 0, runs = emptyList()))
        appendBlock(signingBlock(listOf(
            newRun(values["{{DIA_DANH}}"] ?: LandForm.SHORT_BLANK, italic = true), newRun(", ngày ", italic = true),
            newRun(values["{{NGAY}}"] ?: "", italic = true), newRun(" tháng ", italic = true),
            newRun(values["{{THANG}}"] ?: "", italic = true), newRun(" năm ", italic = true),
            newRun(values["{{NAM}}"] ?: "", italic = true), newRun("\n"),
            newRun("Người kê khai", bold = true), newRun("\n"),
            newRun("(Người sử dụng đất/Người quản lý đất)", italic = true), newRun("\n"),
            newRun("(Ký và ghi rõ họ tên)", italic = true),
        )))
    }

    private fun signingBlock(runs: List<Element>): Element {
        val total = textWidth
        val left = (total * SIGNING_LEFT_SHARE).roundToInt(); val right = total - left
        fun cell(w: Int, p: Element) = el("w:tc", kids = listOf(el("w:tcPr", kids = listOf(el("w:tcW", listOf("w:w" to "$w", "w:type" to "dxa")))), p))
        val none = listOf("top", "left", "bottom", "right", "insideH", "insideV").map { el("w:$it", listOf("w:val" to "nil")) }
        val margins = listOf("top" to 0, "left" to 108, "bottom" to 0, "right" to 108).map { el("w:${it.first}", listOf("w:w" to "${it.second}", "w:type" to "dxa")) }
        val props = el("w:tblPr", kids = listOf(
            el("w:tblW", listOf("w:w" to "$total", "w:type" to "dxa")), el("w:tblInd", listOf("w:w" to "0", "w:type" to "dxa")),
            el("w:tblBorders", kids = none), el("w:tblLayout", listOf("w:type" to "fixed")), el("w:tblCellMar", kids = margins),
            el("w:tblLook", listOf("w:val" to "0000"))))
        val grid = el("w:tblGrid", kids = listOf(el("w:gridCol", listOf("w:w" to "$left")), el("w:gridCol", listOf("w:w" to "$right"))))
        val row = el("w:tr", kids = listOf(el("w:trPr", kids = listOf(el("w:cantSplit"))),
            cell(left, newParagraph(after = 0, runs = emptyList())), cell(right, newParagraph("center", 120, 0, runs))))
        return el("w:tbl", kids = listOf(props, grid, row))
    }

    // ---- ảnh

    private fun picture(data: ByteArray, what: String): Picture {
        val key = data.contentHashCode().toString() + ":" + data.size
        pictures[key]?.let { return it }
        val info = ImageInfo.of(data) ?: throw LandFormError.brokenImage(what)
        val rels = pkg.xml(RELS) ?: throw LandFormError.brokenTemplate(name)
        val types = pkg.xml(TYPES) ?: throw LandFormError.brokenTemplate(name)
        val taken = pkg.names.mapNotNull { n -> if (n.startsWith("word/media/image")) n.removePrefix("word/media/image").substringBefore('.').toIntOrNull() else null }.toSet()
        val number = generateSequence(1) { it + 1 }.first { it !in taken }
        val target = "media/image$number.${info.ext}"
        pkg["word/$target"] = data
        val links = rels.documentElement
        val ids = links.children().mapNotNull { it.getAttribute("Id").ifEmpty { null } }.toSet()
        val id = generateSequence(1) { it + 1 }.map { "rId$it" }.first { it !in ids }
        val rel = rels.createElementNS(links.namespaceURI, qualified("Relationship", links))
        rel.setAttribute("Id", id); rel.setAttribute("Type", Ns.IMAGE); rel.setAttribute("Target", target)
        links.appendChild(rel)
        val typeRoot = types.documentElement
        if (typeRoot.children().none { it.localName == "Default" && it.getAttribute("Extension").lowercase() == info.ext }) {
            val d = types.createElementNS(typeRoot.namespaceURI, qualified("Default", typeRoot))
            d.setAttribute("Extension", info.ext); d.setAttribute("ContentType", info.mime)
            typeRoot.insertBefore(d, typeRoot.firstChild)
        }
        return Picture(id, "image.${info.ext}", info.width, info.height).also { pictures[key] = it }
    }

    private fun qualified(local: String, parent: Element) = parent.prefix?.takeIf { it.isNotEmpty() }?.let { "$it:$local" } ?: local

    private fun nextShapeId(): Int {
        if (lastShapeId == null) {
            var highest = 0
            fun walk(e: Element) {
                val id = e.getAttribute("id")
                if (id.isNotEmpty() && id.all { it.isDigit() }) id.toIntOrNull()?.let { highest = max(highest, it) }
                e.children().forEach(::walk)
            }
            walk(document.documentElement)
            lastShapeId = highest
        }
        lastShapeId = lastShapeId!! + 1
        return lastShapeId!!
    }

    private fun pictureRun(p: Picture, width: Int, height: Int): Element {
        val id = nextShapeId()
        val size = listOf("cx" to "$width", "cy" to "$height")
        val shape = el("pic:pic", kids = listOf(
            el("pic:nvPicPr", kids = listOf(el("pic:cNvPr", listOf("id" to "0", "name" to p.fileName)), el("pic:cNvPicPr"))),
            el("pic:blipFill", kids = listOf(el("a:blip", listOf("r:embed" to p.relationshipId)), el("a:stretch", kids = listOf(el("a:fillRect"))))),
            el("pic:spPr", kids = listOf(el("a:xfrm", kids = listOf(el("a:off", listOf("x" to "0", "y" to "0")), el("a:ext", size))), el("a:prstGeom", listOf("prst" to "rect")))),
        ))
        val inline = el("wp:inline", kids = listOf(
            el("wp:extent", size), el("wp:docPr", listOf("id" to "$id", "name" to "Picture $id")),
            el("wp:cNvGraphicFramePr", kids = listOf(el("a:graphicFrameLocks", listOf("noChangeAspect" to "1")))),
            el("a:graphic", kids = listOf(el("a:graphicData", listOf("uri" to Ns.PIC), listOf(shape)))),
        ))
        return el("w:r", kids = listOf(el("w:drawing", kids = listOf(inline))))
    }

    /** Ô ký: ảnh chữ ký (cao 15 mm, rộng tối đa 70 mm) và họ tên đậm; chưa ký thì chừa khoảng trống cao như ảnh. */
    private fun placeSignature(data: ByteArray?, name: String) {
        val cells = body.wChildren("tbl").map { table ->
            table.wChildren("tr").flatMap { it.wChildren("tc") }.firstOrNull { cell ->
                val text = cell.wChildren("p").joinToString("\n") { paragraphText(it) }
                Normalizer.normalize(text, Normalizer.Form.NFC).contains("ghi rõ họ tên") && cell.descendants(Ns.W, "drawing").isEmpty()
            }
        }
        if (cells.none { it != null }) return
        if (data == null) {
            if (name.isEmpty()) return
            val gap = twips(1 + SIGNATURE_HEIGHT.toDouble() / EMU_PER_MM)
            cells.filterNotNull().forEach { it.appendChild(newParagraph("center", gap, 0, listOf(newRun(name, bold = true)))) }
            return
        }
        val p = picture(data, "chữ ký")
        var height = SIGNATURE_HEIGHT
        var width = scaled(height, p.width, p.height)
        if (width > SIGNATURE_MAX_WIDTH) { width = SIGNATURE_MAX_WIDTH; height = scaled(width, p.height, p.width) }
        for (cell in cells.filterNotNull()) {
            cell.appendChild(newParagraph("center", twips(1.0), 0, listOf(pictureRun(p, width, height))))
            if (name.isNotEmpty()) cell.appendChild(newParagraph("center", after = 0, runs = listOf(newRun(name, bold = true))))
        }
    }

    /** Trang cuối: các mặt thẻ đúng cỡ thật (rộng 85,6 mm), giữa trang, cách nhau 12 mm. */
    private fun appendCardPage(cards: List<ByteArray>) {
        if (cards.isEmpty()) return
        val paragraphs = arrayListOf(el("w:p", kids = listOf(el("w:r", kids = listOf(el("w:br", listOf("w:type" to "page")))))))
        cards.forEachIndexed { i, card ->
            val p = picture(card, "thẻ căn cước (ảnh ${i + 1})")
            val height = scaled(CARD_WIDTH, p.height, p.width)
            paragraphs += newParagraph("center", twips(if (i == 0) 6.0 else 12.0), 0, listOf(pictureRun(p, CARD_WIDTH, height)))
        }
        paragraphs.forEach(::appendBlock)
    }

    companion object {
        const val DOCUMENT = "word/document.xml"
        const val RELS = "word/_rels/document.xml.rels"
        const val TYPES = "[Content_Types].xml"
        const val TABLE_TOKEN = "{{TABLE_DANH_SACH}}"
        val TOKEN = Regex("""\{\{[A-Z0-9_]+\}\}""")
        const val EMU_PER_MM = 36_000
        const val EMU_PER_TWIP = 635
        const val SIGNATURE_HEIGHT = 15 * EMU_PER_MM
        const val SIGNATURE_MAX_WIDTH = 70 * EMU_PER_MM
        const val SIGNING_LEFT_SHARE = 0.4
        const val CARD_WIDTH = 3_081_600
        const val BODY_SIZE = 13.0
        const val LINE_SLACK = 8.0
        const val TABLE_SIZE = 24
        val PARCEL_SHARES = listOf(6.1, 9.6, 8.9, 23.8, 9.8, 8.1, 12.7, 21.0)
        val PARCEL_HEADINGS = listOf("Số\nthứ\ntự", "Thửa\nđất số\n(nếu có)", "Tờ bản\nđồ số\n(nếu có)", "Địa chỉ thửa đất", "Diện tích\n(m²)",
            "Sử\ndụng\nvào\nmục\nđích", "Thời hạn\nđề nghị được sử\ndụng đất", "Nguồn gốc sử\ndụng đất")

        fun twips(mm: Double) = (mm * EMU_PER_MM / EMU_PER_TWIP).roundToInt()
        fun scaled(length: Int, other: Int, over: Int) = max(1, (length.toDouble() * other / over).roundToInt())
    }
}

/** Kiểu và cỡ điểm ảnh của PNG / JPEG đọc từ phần đầu file; phải thấy dấu kết thúc (ảnh truyền dở thì từ chối). */
data class ImageInfo(val ext: String, val mime: String, val width: Int, val height: Int) {
    companion object {
        fun of(d: ByteArray): ImageInfo? {
            fun u16(i: Int) = ((d[i].toInt() and 0xFF) shl 8) or (d[i + 1].toInt() and 0xFF)
            fun u32(i: Int) = (u16(i) shl 16) or u16(i + 2)
            if (d.size > 33 && d[0] == 0x89.toByte() && d[1] == 'P'.code.toByte() && d[2] == 'N'.code.toByte()) {
                val end = d.size >= 12 && String(d, d.size - 8, 4, Charsets.ISO_8859_1) == "IEND"
                val w = u32(16); val h = u32(20)
                return if (end && w > 0 && h > 0) ImageInfo("png", "image/png", w, h) else null
            }
            if (d.size > 4 && d[0] == 0xFF.toByte() && d[1] == 0xD8.toByte()) {
                var tail = d.size - 1
                while (tail > 1 && d[tail] == 0.toByte()) tail--
                if (!(d[tail - 1] == 0xFF.toByte() && d[tail] == 0xD9.toByte())) return null
                var i = 2
                while (i + 9 < d.size) {
                    if (d[i] != 0xFF.toByte()) { i++; continue }
                    val marker = d[i + 1].toInt() and 0xFF
                    if (marker == 0xD8 || marker in 0xD0..0xD7 || marker == 0x01 || marker == 0xFF) { i += if (marker == 0xFF) 1 else 2; continue }
                    val len = u16(i + 2)
                    if (marker in 0xC0..0xCF && marker != 0xC4 && marker != 0xC8 && marker != 0xCC) {
                        val h = u16(i + 5); val w = u16(i + 7)
                        return if (w > 0 && h > 0) ImageInfo("jpg", "image/jpeg", w, h) else null
                    }
                    i += 2 + len
                }
            }
            return null
        }
    }
}
