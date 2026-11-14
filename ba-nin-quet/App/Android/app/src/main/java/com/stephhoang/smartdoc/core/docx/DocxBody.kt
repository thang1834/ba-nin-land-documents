package com.stephhoang.smartdoc.core.docx

import org.w3c.dom.Element
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * Thân file Word đọc theo luật của bản in — chuyển từ `DocxBody.swift`: chỉ những gì ba mẫu đơn dùng (đoạn: canh lề,
 * khoảng cách, giãn dòng, thụt, nét kẻ dưới; run: đậm, nghiêng, gạch chân, cỡ chữ, xuống dòng, tab, ảnh; bảng: kẻ ô, gộp
 * cột, cột cố định, canh dọc), cỡ và khoảng cách mặc định của `word/styles.xml`. Chữ luôn đen; phần tử lạ bỏ qua.
 */
class DocxBody private constructor(val margins: Margins, val defaults: Defaults, val sheets: List<List<Block>>) {
    data class Margins(val top: Double, val right: Double, val bottom: Double, val left: Double)
    data class Style(val bold: Boolean = false, val italic: Boolean = false, val underline: Boolean = false, val size: Double? = null)
    class Picture(val data: ByteArray, val width: Double?, val height: Double?)

    sealed interface Piece {
        data class Text(val text: String, val style: Style) : Piece
        class Image(val picture: Picture) : Piece
    }

    enum class Alignment { LEFT, CENTER, RIGHT, JUSTIFIED }
    data class Rule(val width: Double, val space: Double)

    data class Paragraph(
        val pieces: List<Piece> = emptyList(),
        val alignment: Alignment = Alignment.LEFT,
        val before: Double = 0.0,
        val after: Double = 0.0,
        val lineFactor: Double = MIN_LINE_FACTOR,
        val left: Double = 0.0,
        val right: Double = 0.0,
        val firstLine: Double = 0.0,
        val baseSize: Double = BASE_SIZE,
        val bottomRule: Rule? = null,
    ) {
        val hasContent get() = pieces.any { it is Piece.Image || (it is Piece.Text && it.text.isNotBlank()) }
    }

    enum class Vertical { TOP, CENTER, BOTTOM }
    data class Cell(val span: Int, val blocks: List<Block>, val vertical: Vertical = Vertical.TOP)
    data class Table(val grid: Boolean, val fixedColumns: List<Double>?, val rows: List<List<Cell>>)

    sealed interface Block {
        data class Para(val paragraph: Paragraph) : Block
        data class Tbl(val table: Table) : Block
    }

    data class Spacing(var before: Double, var after: Double, var factor: Double)
    data class Defaults(val size: Double, val paragraph: Spacing, val grid: Spacing)

    companion object {
        const val BASE_SIZE = 11.0
        const val MIN_LINE_FACTOR = 1.2
        val DEFAULT_MARGIN = 20 / 25.4 * 72
        const val A4_WIDTH = 595.28
        const val A4_HEIGHT = 841.89
        val PRINT_SHEET = Defaults(BASE_SIZE, Spacing(0.0, 10.0, 1.15), Spacing(0.0, 0.0, 1.0))

        class Unreadable : Exception("Không đọc được file Word của đơn — tạo lại đơn rồi thử lại.")

        fun read(pkg: DocxPackage): DocxBody {
            val doc = pkg.xml("word/document.xml") ?: throw Unreadable()
            val root = doc.documentElement
            if (!root.isW("document")) throw Unreadable()
            val body = root.wChild("body") ?: throw Unreadable()
            val defaults = defaults(pkg.xml("word/styles.xml")?.documentElement)
            val reader = Reader(pkg, defaults)
            val sheets = arrayListOf(ArrayList<Block>())
            for (e in body.children()) {
                if (e.isW("p")) {
                    if (isOn(e.wChild("pPr"), "pageBreakBefore") && sheets.last().isNotEmpty()) sheets.add(ArrayList())
                    val parts = reader.paragraphs(e, inGrid = false)
                    parts.forEachIndexed { i, part ->
                        if (i > 0) sheets.add(ArrayList())
                        if (i > 0 || part.hasContent || parts.size == 1) sheets.last() += Block.Para(part)
                    }
                } else if (e.isW("tbl")) sheets.last() += Block.Tbl(reader.table(e))
            }
            return DocxBody(margins(body), defaults, sheets.filter { it.isNotEmpty() })
        }

        fun number(t: String?): Double? = t?.trim()?.toDoubleOrNull()?.takeIf { it.isFinite() }
        fun points(t: String?, fallback: Double = 0.0) = number(t)?.let { it / 20 } ?: fallback
        fun isOn(props: Element?, name: String): Boolean {
            val e = props?.wChild(name) ?: return false
            return (e.wAttr("val") ?: "true") !in setOf("0", "false", "off", "none")
        }

        private fun apply(e: Element?, spacing: Spacing) {
            e ?: return
            number(e.wAttr("before"))?.let { spacing.before = max(it / 20, 0.0) }
            number(e.wAttr("after"))?.let { spacing.after = max(it / 20, 0.0) }
            val line = number(e.wAttr("line"))
            if (line != null && line > 0 && (e.wAttr("lineRule") ?: "auto") == "auto") spacing.factor = line / 240
        }

        private fun defaults(root: Element?): Defaults {
            if (root == null || !root.isW("styles")) return PRINT_SHEET
            var size = 10.0
            val paragraph = Spacing(0.0, 0.0, 1.0)
            fun take(pPr: Element?, rPr: Element?) {
                number(rPr?.wChild("sz")?.wAttr("val"))?.let { if (it > 0) size = min(it / 2, 1638.0) }
                apply(pPr?.wChild("spacing"), paragraph)
            }
            val dd = root.wChild("docDefaults")
            take(dd?.wChild("pPrDefault")?.wChild("pPr"), dd?.wChild("rPrDefault")?.wChild("rPr"))
            val styles = root.wChildren("style")
            val normal = styles.firstOrNull { it.wAttr("type") == "paragraph" && it.wAttr("default") in setOf("1", "true", "on") }
                ?: styles.firstOrNull { it.wAttr("styleId") == "Normal" }
            take(normal?.wChild("pPr"), normal?.wChild("rPr"))
            val grid = paragraph.copy()
            apply(styles.firstOrNull { it.wAttr("styleId") == "TableGrid" }?.wChild("pPr")?.wChild("spacing"), grid)
            return Defaults(size, paragraph, grid)
        }

        private fun margins(body: Element): Margins {
            var section: Element? = null
            for (e in body.children()) {
                if (e.isW("sectPr")) section = e else if (e.isW("p")) section = e.wChild("pPr")?.wChild("sectPr")
                if (section != null) break
            }
            val page = section?.wChild("pgMar")
            fun margin(name: String, limit: Double): Double {
                val tw = number(page?.wAttr(name)) ?: return DEFAULT_MARGIN
                val mm = (tw / 20 / 72 * 25.4 * 10).roundToInt() / 10.0
                return min(max(mm / 25.4 * 72, 0.0), limit / 3)
            }
            return Margins(margin("top", A4_HEIGHT), margin("right", A4_WIDTH), margin("bottom", A4_HEIGHT), margin("left", A4_WIDTH))
        }
    }

    private class Reader(val pkg: DocxPackage, val defaults: Defaults) {
        val targets: Map<String, String> = run {
            val m = HashMap<String, String>()
            pkg.xml("word/_rels/document.xml.rels")?.documentElement?.children()?.forEach { r ->
                if (r.localName != "Relationship") return@forEach
                val id = r.getAttribute("Id"); val target = r.getAttribute("Target")
                if (id.isNotEmpty() && target.isNotEmpty() && r.getAttribute("TargetMode") != "External") m[id] = partName(target)
            }
            m
        }

        fun partName(target: String): String {
            val parts = if (target.startsWith("/")) ArrayList() else arrayListOf("word")
            for (p in target.split("/")) { if (p == "..") { if (parts.isNotEmpty()) parts.removeAt(parts.size - 1) } else if (p != "." && p.isNotEmpty()) parts += p }
            return parts.joinToString("/")
        }

        private sealed interface Fragment { data class P(val piece: Piece) : Fragment; data object Break : Fragment }

        private fun fragments(run: Element): List<Fragment> {
            val props = run.wChild("rPr")
            var style = Style(isOn(props, "b"), isOn(props, "i"), isOn(props, "u"))
            number(props?.wChild("sz")?.wAttr("val"))?.let { if (it > 0) style = style.copy(size = min(it / 2, 1638.0)) }
            val found = ArrayList<Fragment>()
            for (e in run.children()) {
                if (e.namespaceURI != Ns.W) continue
                when (e.localName) {
                    "t" -> found += Fragment.P(Piece.Text(e.textContent, style))
                    "br", "cr" -> found += if (e.wAttr("type") == "page") Fragment.Break else Fragment.P(Piece.Text("\n", style))
                    "tab" -> found += Fragment.P(Piece.Text("\t", style))
                    "noBreakHyphen" -> found += Fragment.P(Piece.Text("-", style))
                    "drawing" -> picture(e)?.let { found += Fragment.P(Piece.Image(it)) }
                }
            }
            return found
        }

        private fun picture(drawing: Element): Picture? {
            val blip = drawing.descendants(Ns.A, "blip").firstOrNull() ?: return null
            val id = blip.getAttributeNS(Ns.R, "embed").ifEmpty { return null }
            val data = targets[id]?.let { pkg[it] } ?: return null
            val ext = drawing.descendants(Ns.WP, "extent").firstOrNull()
            val w = number(ext?.getAttribute("cx")); val h = number(ext?.getAttribute("cy"))
            return if (w != null && h != null && w > 0 && h > 0) Picture(data, w / 12_700, h / 12_700) else Picture(data, null, null)
        }

        fun paragraphs(e: Element, inGrid: Boolean): List<Paragraph> {
            val props = e.wChild("pPr")
            val alignment = when (props?.wChild("jc")?.wAttr("val")) {
                "center" -> Alignment.CENTER; "right", "end" -> Alignment.RIGHT; "both", "distribute" -> Alignment.JUSTIFIED; else -> Alignment.LEFT
            }
            val spacing = (if (inGrid) defaults.grid else defaults.paragraph).copy()
            apply(props?.wChild("spacing"), spacing)
            var base = Paragraph(alignment = alignment, before = spacing.before, after = spacing.after,
                lineFactor = max(spacing.factor, MIN_LINE_FACTOR), baseSize = defaults.size)
            props?.wChild("ind")?.let { ind ->
                base = base.copy(left = points(ind.wAttr("left") ?: ind.wAttr("start")), right = points(ind.wAttr("right") ?: ind.wAttr("end")),
                    firstLine = points(ind.wAttr("firstLine")) - points(ind.wAttr("hanging")))
            }
            props?.wChild("pBdr")?.wChild("bottom")?.let { b ->
                if ((b.wAttr("val") ?: "none") !in setOf("nil", "none")) {
                    val eighths = (number(b.wAttr("sz")) ?: 4.0).coerceIn(2.0, 96.0)
                    val space = (number(b.wAttr("space")) ?: 0.0).coerceIn(0.0, 31.0)
                    base = base.copy(bottomRule = Rule(eighths / 8, space))
                }
            }
            val parts = arrayListOf(ArrayList<Piece>())
            for (run in e.descendants(Ns.W, "r")) for (f in fragments(run)) when (f) {
                Fragment.Break -> parts.add(ArrayList())
                is Fragment.P -> if (!(f.piece is Piece.Text && f.piece.text.isEmpty())) parts.last() += f.piece
            }
            return parts.map { base.copy(pieces = it) }
        }

        fun table(e: Element): Table {
            val props = e.wChild("tblPr")
            val borders = props?.wChild("tblBorders")?.children() ?: emptyList()
            val grid = props?.wChild("tblStyle")?.wAttr("val") == "TableGrid" || borders.any { b -> b.wAttr("val")?.let { it !in setOf("nil", "none") } ?: false }
            val widths = e.wChild("tblGrid")?.wChildren("gridCol")?.map { max(number(it.wAttr("w")) ?: 0.0, 0.0) } ?: emptyList()
            val fixed = props?.wChild("tblLayout")?.wAttr("type") == "fixed" && widths.sum() > 0
            val rows = e.wChildren("tr").map { row ->
                row.wChildren("tc").map { cell ->
                    val span = (number(cell.wChild("tcPr")?.wChild("gridSpan")?.wAttr("val")) ?: 1.0).coerceIn(1.0, 1000.0).toInt()
                    val vertical = when (cell.wChild("tcPr")?.wChild("vAlign")?.wAttr("val")) { "center" -> Vertical.CENTER; "bottom" -> Vertical.BOTTOM; else -> Vertical.TOP }
                    val blocks = ArrayList<Block>()
                    for (c in cell.children()) {
                        if (c.isW("p")) paragraphs(c, grid).forEach { blocks += Block.Para(it) } else if (c.isW("tbl")) blocks += Block.Tbl(table(c))
                    }
                    Cell(span, blocks, vertical)
                }
            }
            return Table(grid, if (fixed) widths else null, rows)
        }
    }
}
