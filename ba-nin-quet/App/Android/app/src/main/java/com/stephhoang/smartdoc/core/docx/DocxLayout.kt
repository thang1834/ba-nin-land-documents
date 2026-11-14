package com.stephhoang.smartdoc.core.docx

import kotlin.math.max
import kotlin.math.min

/**
 * Đo chữ của bản in: Times New Roman (app đóng kèm Liberation Serif, cùng kích thước chữ). Android đo bằng `Paint`, test
 * JVM đo bằng AWT trên cùng file phông.
 */
interface DocxFonts {
    fun width(text: String, size: Double, bold: Boolean, italic: Boolean): Double
    /** Phần trên / dưới đường chân dòng (dương). */
    fun ascent(size: Double, bold: Boolean, italic: Boolean): Double
    fun descent(size: Double, bold: Boolean, italic: Boolean): Double
    /** Vị trí (dương: dưới đường chân) và bề dày nét gạch chân. */
    fun underline(size: Double, bold: Boolean, italic: Boolean): Pair<Double, Double> = size * 0.1 to size * 0.05
}

/** Một thứ vẽ lên trang; toạ độ tính từ góc trên trái vùng chữ của tờ, y hướng xuống, đơn vị pt. */
sealed interface DocxMark {
    /** Một khúc chữ cùng kiểu; (x, y) là đầu đường chân dòng. */
    data class Text(val x: Double, val y: Double, val text: String, val size: Double, val bold: Boolean, val italic: Boolean) : DocxMark
    class Image(val data: ByteArray, val x: Double, val y: Double, val width: Double, val height: Double) : DocxMark
    data class Bar(val x: Double, val y: Double, val width: Double, val height: Double) : DocxMark
    data class Frame(val x: Double, val y: Double, val width: Double, val height: Double) : DocxMark
}

/** Mảnh không cắt được khi sang trang: một nhóm dòng của đoạn hoặc trọn một hàng bảng. */
data class DocxFragment(val row: Boolean, val top: Double, val height: Double, val marks: List<DocxMark>) {
    val bottom get() = top + height
}

object DocxLayoutConst {
    const val CELL_PADDING = 5.4
    const val RULE_WIDTH = 0.5
    const val TAB_SPACES = 8.0
}

/**
 * Một đoạn đã chuẩn bị để dàn — như `DocxParagraphSetter`: chiều cao dòng = hệ số × cỡ chữ lớn nhất (như `line-height`
 * của CSS), phần dư chia đều trên dưới; ảnh nằm trên dòng, đáy ảnh trùng đáy dòng; căn đều chỉ giãn dấu cách; tab mỗi
 * tám dấu cách; ngắt dòng ở dấu cách, sau dấu gạch, và cắt ngang từ khi một từ dài hơn cả dòng.
 */
class DocxParagraphSetter(val paragraph: DocxBody.Paragraph, private val fonts: DocxFonts) {
    data class Line(val top: Double, val height: Double, val marks: List<DocxMark>)

    private class Span(val start: Int, val end: Int, val style: DocxBody.Style?, val picture: DocxBody.Picture?, val above: Double, val below: Double)

    private val text: String
    private val spans = ArrayList<Span>()
    private val styleAt: IntArray
    private val strutAbove: Double
    private val strutBelow: Double
    private val tabInterval: Double

    init {
        val factor = paragraph.lineFactor
        val (sa, sb) = extent(paragraph.baseSize, false, false, factor)
        strutAbove = sa; strutBelow = sb
        val sb2 = StringBuilder()
        for (piece in paragraph.pieces) when (piece) {
            is DocxBody.Piece.Text -> {
                val size = piece.style.size ?: paragraph.baseSize
                val (a, b) = extent(size, piece.style.bold, piece.style.italic, factor)
                val start = sb2.length
                sb2.append(piece.text)
                spans += Span(start, sb2.length, piece.style.copy(size = size), null, a, b)
            }
            is DocxBody.Piece.Image -> {
                if (piece.picture.width == null && ImageInfo.of(piece.picture.data) == null) continue
                spans += Span(sb2.length, sb2.length + 1, null, piece.picture, strutAbove, strutBelow)
                sb2.append('￼')
            }
        }
        text = sb2.toString()
        styleAt = IntArray(text.length)
        spans.forEachIndexed { i, s -> for (k in s.start until s.end) styleAt[k] = i }
        tabInterval = DocxLayoutConst.TAB_SPACES * fonts.width(" ", paragraph.baseSize, false, false)
    }

    private fun extent(size: Double, bold: Boolean, italic: Boolean, factor: Double): Pair<Double, Double> {
        val a = fonts.ascent(size, bold, italic); val d = fonts.descent(size, bold, italic)
        val half = (factor * size - a - d) / 2
        return (a + half) to (d + half)
    }

    private fun pictureSize(p: DocxBody.Picture): Pair<Double, Double> {
        if (p.width != null && p.height != null) return p.width to p.height
        val info = ImageInfo.of(p.data) ?: return 0.0 to 0.0
        return info.width * 0.75 to info.height * 0.75
    }

    /** Đặt khoảng chữ [start, end) trên một dòng bắt đầu ở `offset` (đã gồm thụt đầu dòng): các khúc vẽ và bề rộng. */
    private fun place(start: Int, end: Int, offset: Double, spaceExtra: Double = 0.0): Pair<List<Triple<Double, Int, Int>>, Double> {
        val out = ArrayList<Triple<Double, Int, Int>>()   // (x tương đối đầu đoạn, từ, tới)
        var x = offset
        var i = start
        while (i < end) {
            val span = spans[styleAt[i]]
            if (span.picture != null) { out += Triple(x, i, i + 1); x += pictureSize(span.picture).first; i++; continue }
            val c = text[i]
            if (c == '\t') { x = (Math.floor(x / tabInterval + 1e-9) + 1) * tabInterval; i++; continue }
            if (c == '\n' || c == '\r') { i++; continue }
            var j = i
            while (j < end && styleAt[j] == styleAt[i] && text[j] != '\t' && text[j] != '\n' && text[j] != '\r' && !(spaceExtra > 0 && text[j] == ' ' && j > i)) j++
            if (spaceExtra > 0 && text[i] == ' ' && j == i) j = i + 1
            if (spaceExtra > 0 && text[i] == ' ') {
                // một dấu cách được giãn
                val st = span.style!!
                x += fonts.width(" ", st.size!!, st.bold, st.italic) + spaceExtra
                i++
                continue
            }
            val st = span.style!!
            out += Triple(x, i, j)
            x += fonts.width(text.substring(i, j), st.size!!, st.bold, st.italic)
            i = j
        }
        return out to x - offset
    }

    private fun widthOf(start: Int, end: Int, offset: Double) = place(start, end, offset).second

    private fun isLineEnd(c: Char) = c == '\n' || c == '\r' || c == ' ' || c == ' ' || c == '\u000B' || c == '\u000C'
    private fun isSpace(c: Char) = c == ' ' || c == '\t'

    /** Bề rộng nhìn thấy (bỏ khoảng trắng cuối). */
    private fun shownWidth(start: Int, end: Int, offset: Double): Double {
        var e = end
        while (e > start && (isSpace(text[e - 1]) || isLineEnd(text[e - 1]))) e--
        return widthOf(start, e, offset)
    }

    /** Chỗ ngắt dòng gợi ý từ `start` trong bề rộng `available`; trả về chỉ số kết thúc (gồm khoảng trắng / dấu xuống dòng). */
    private fun suggestBreak(start: Int, available: Double, offset: Double): Int {
        var best = -1
        var i = start
        while (i < text.length) {
            val c = text[i]
            if (isLineEnd(c)) {
                return if (shownWidth(start, i, offset) <= available || best < 0) i + 1 else best
            }
            // chỗ ngắt sau khoảng trắng (gồm cả chuỗi khoảng trắng), hoặc sau dấu gạch
            val candidate = when {
                isSpace(c) -> { var j = i; while (j < text.length && isSpace(text[j])) j++; j }
                c == '-' && i + 1 < text.length && !isSpace(text[i + 1]) && i > start -> i + 1
                else -> -1
            }
            if (candidate > 0) {
                if (shownWidth(start, candidate, offset) <= available) best = candidate
                else return if (best > 0) best else emergency(start, available, offset)
                i = candidate
                continue
            }
            i++
        }
        return if (shownWidth(start, text.length, offset) <= available) text.length else if (best > 0) best else emergency(start, available, offset)
    }

    private fun emergency(start: Int, available: Double, offset: Double): Int {
        var e = start + 1
        while (e < text.length && !isLineEnd(text[e]) && !isSpace(text[e]) && widthOf(start, e + 1, offset) <= available) e++
        return e
    }

    fun lines(x: Double, y: Double, width: Double): List<Line> {
        val lines = textLines(x, y, width).toMutableList()
        paragraph.bottomRule?.let { rule ->
            val top = lines.lastOrNull()?.let { it.top + it.height } ?: y
            val bar = DocxMark.Bar(x + paragraph.left, top + rule.space, max(width - paragraph.left - paragraph.right, 0.0), rule.width)
            lines += Line(top, rule.space + rule.width, listOf(bar))
        }
        return lines
    }

    private fun textLines(x: Double, y: Double, width: Double): List<Line> {
        if (text.isEmpty()) return listOf(Line(y, strutAbove + strutBelow, emptyList()))
        val room = width - paragraph.left - paragraph.right
        val lines = ArrayList<Line>()
        var start = 0
        var top = y
        while (start < text.length) {
            val indent = if (start == 0) paragraph.firstLine else 0.0
            val available = max(room - indent, 1.0)
            val end = min(max(suggestBreak(start, available, indent), start + 1), text.length)
            val hard = isLineEnd(text[end - 1])
            var drawnEnd = if (hard) end - 1 else end
            if (paragraph.alignment == DocxBody.Alignment.JUSTIFIED && !hard && end < text.length) {
                while (drawnEnd > start && isSpace(text[drawnEnd - 1])) drawnEnd--
            }
            var above = strutAbove; var below = strutBelow; var tallest = 0.0
            for (s in spans) if (s.start < end && s.end > start) {
                above = max(above, s.above); below = max(below, s.below)
                s.picture?.let { tallest = max(tallest, pictureSize(it).second) }
            }
            val height = max(above + below, tallest)
            val marks = ArrayList<DocxMark>()
            if (drawnEnd > start) {
                val shown = shownWidth(start, drawnEnd, indent)
                var shift = 0.0
                var extra = 0.0
                when (paragraph.alignment) {
                    DocxBody.Alignment.LEFT -> {}
                    DocxBody.Alignment.CENTER -> shift = max((available - shown) / 2, 0.0)
                    DocxBody.Alignment.RIGHT -> shift = max(available - shown, 0.0)
                    DocxBody.Alignment.JUSTIFIED -> if (!hard && end < text.length) {
                        val spaces = (start until drawnEnd).count { text[it] == ' ' }
                        if (spaces > 0 && available - shown > 0.01) extra = (available - shown) / spaces
                    }
                }
                val baseline = top + height - below
                val origin = x + paragraph.left + shift
                val (pieces, _) = place(start, drawnEnd, indent, extra)
                for ((px, a, b) in pieces) {
                    val span = spans[styleAt[a]]
                    if (span.picture != null) {
                        val (w, h) = pictureSize(span.picture)
                        marks += DocxMark.Image(span.picture.data, origin + px, top + height - h, w, h)
                    } else {
                        val st = span.style!!
                        val t = text.substring(a, b)
                        if (t.isBlank() && !st.underline) continue
                        marks += DocxMark.Text(origin + px, baseline, t, st.size!!, st.bold, st.italic)
                        if (st.underline) {
                            val (off, thick) = fonts.underline(st.size, st.bold, st.italic)
                            marks += DocxMark.Bar(origin + px, baseline + off - thick / 2, fonts.width(t, st.size, st.bold, st.italic), thick)
                        }
                    }
                }
            }
            lines += Line(top, height, marks)
            top += height
            start = end
        }
        return lines
    }

    /** Bề rộng hẹp nhất mà không từ nào phải gãy. */
    val minimumWidth: Double by lazy {
        var widest = 0.0
        var i = 0
        while (i < text.length) {
            while (i < text.length && (isSpace(text[i]) || isLineEnd(text[i]))) i++
            val s = i
            while (i < text.length && !isSpace(text[i]) && !isLineEnd(text[i])) i++
            if (i > s) widest = max(widest, widthOf(s, i, 0.0) + if (s == 0) paragraph.firstLine else 0.0)
        }
        max(widest + paragraph.left + paragraph.right, 0.0)
    }

    /** Bề rộng để không dòng nào phải xuống: dòng dài nhất giữa các chỗ xuống dòng cứng. */
    val preferredWidth: Double by lazy {
        var widest = 0.0
        var start = 0
        for (i in 0..text.length) {
            if (i == text.length || isLineEnd(text[i])) {
                val indent = if (start == 0) paragraph.firstLine else 0.0
                widest = max(widest, shownWidth(start, i, indent) + indent)
                start = i + 1
            }
        }
        max(widest + paragraph.left + paragraph.right, minimumWidth)
    }
}

/** Dãy khối xếp dọc (cả tờ, hay một ô bảng); lề dưới khối trên và lề trên khối dưới gộp lại như CSS. */
class DocxFlow(blocks: List<DocxBody.Block>, fonts: DocxFonts) {
    private sealed interface Item { class P(val s: DocxParagraphSetter) : Item; class T(val s: DocxTableSetter) : Item }

    private val items: List<Item> = blocks.map {
        when (it) { is DocxBody.Block.Para -> Item.P(DocxParagraphSetter(it.paragraph, fonts)); is DocxBody.Block.Tbl -> Item.T(DocxTableSetter(it.table, fonts)) }
    }

    val minimumWidth by lazy { items.maxOfOrNull { when (it) { is Item.P -> it.s.minimumWidth; is Item.T -> it.s.minimumWidth } } ?: 0.0 }
    val preferredWidth by lazy { items.maxOfOrNull { when (it) { is Item.P -> it.s.preferredWidth; is Item.T -> it.s.preferredWidth } } ?: 0.0 }

    fun layout(x: Double, y: Double, width: Double, closed: Boolean): Pair<List<DocxFragment>, Double> {
        val fragments = ArrayList<DocxFragment>()
        var cursor = y
        var pending: Double? = null
        for (item in items) when (item) {
            is Item.P -> {
                cursor += pending?.let { max(it, item.s.paragraph.before) } ?: item.s.paragraph.before
                val lines = item.s.lines(x, cursor, width)
                fragments += groups(lines)
                cursor = lines.lastOrNull()?.let { it.top + it.height } ?: cursor
                pending = item.s.paragraph.after
            }
            is Item.T -> {
                cursor += pending ?: 0.0
                val rows = item.s.rows(x, cursor, width)
                fragments += rows
                cursor = rows.lastOrNull()?.bottom ?: cursor
                pending = 0.0
            }
        }
        return fragments to (cursor - y + if (closed) (pending ?: 0.0) else 0.0)
    }

    /** Không để một dòng lẻ ở cuối / đầu trang: hai dòng đầu và hai dòng cuối đi liền; đoạn tới ba dòng đi một khối. */
    private fun groups(lines: List<DocxParagraphSetter.Line>): List<DocxFragment> {
        fun group(a: Int, b: Int) = DocxFragment(false, lines[a].top, lines.subList(a, b).sumOf { it.height }, lines.subList(a, b).flatMap { it.marks })
        val n = lines.size
        if (n == 0) return emptyList()
        if (n <= 3) return listOf(group(0, n))
        return listOf(group(0, 2)) + (2 until n - 2).map { group(it, it + 1) } + listOf(group(n - 2, n))
    }
}

/** Bảng: ô đệm ngang 5,4 pt; cột cố định chia theo lưới, không thì co theo nội dung như trình duyệt. */
class DocxTableSetter(table: DocxBody.Table, fonts: DocxFonts) {
    private class Cell(val span: Int, val flow: DocxFlow, val vertical: DocxBody.Vertical)

    private val grid = table.grid
    private val rows: List<List<Cell>> = table.rows.map { r -> r.map { Cell(it.span, DocxFlow(it.blocks, fonts), it.vertical) } }
    private val fixed: List<Double>?
    private val columnCount: Int

    init {
        val used = rows.maxOfOrNull { r -> r.sumOf { it.span } } ?: 0
        val cols = table.fixedColumns
        if (!cols.isNullOrEmpty()) {
            val avg = cols.sum() / cols.size
            fixed = cols + List(max(used - cols.size, 0)) { avg }
            columnCount = max(used, cols.size)
        } else { fixed = null; columnCount = used }
    }

    private val border get() = if (grid) DocxLayoutConst.RULE_WIDTH else 0.0
    private val inset get() = DocxLayoutConst.CELL_PADDING + border / 2

    private val limits: Pair<DoubleArray, DoubleArray> by lazy {
        val minimum = DoubleArray(columnCount); val preferred = DoubleArray(columnCount)
        for (row in rows) {
            var c = 0
            for (cell in row) {
                if (c >= columnCount) break
                if (cell.span == 1) {
                    minimum[c] = max(minimum[c], cell.flow.minimumWidth + 2 * inset)
                    preferred[c] = max(preferred[c], cell.flow.preferredWidth + 2 * inset)
                }
                c += cell.span
            }
        }
        fun widen(w: DoubleArray, a: Int, b: Int, need: Double, weights: DoubleArray) {
            val have = (a until b).sumOf { w[it] }
            if (need <= have || a >= b) return
            val total = (a until b).sumOf { weights[it] }
            for (k in a until b) w[k] += (need - have) * (if (total > 0) weights[k] / total else 1.0 / (b - a))
        }
        for (row in rows) {
            var c = 0
            for (cell in row) {
                if (c >= columnCount) break
                val e = min(c + cell.span, columnCount)
                if (cell.span > 1) {
                    val weights = preferred.copyOf()
                    widen(minimum, c, e, cell.flow.minimumWidth + 2 * inset, weights)
                    widen(preferred, c, e, cell.flow.preferredWidth + 2 * inset, weights)
                }
                c = e
            }
        }
        for (k in 0 until columnCount) preferred[k] = max(preferred[k], minimum[k])
        minimum to preferred
    }

    val minimumWidth get() = limits.first.sum()
    val preferredWidth get() = limits.second.sum()

    fun columnWidths(width: Double): List<Double> {
        if (columnCount == 0) return emptyList()
        val even = List(columnCount) { width / columnCount }
        fixed?.let { f -> val t = f.sum(); return if (t > 0) f.map { width * it / t } else even }
        val (minimum, preferred) = limits
        val low = minimum.sum(); val high = preferred.sum()
        if (width <= low) return if (low > 0) minimum.map { it * width / low } else even
        if (width < high) { val share = (width - low) / (high - low); return minimum.indices.map { minimum[it] + (preferred[it] - minimum[it]) * share } }
        return if (high > 0) preferred.map { it * width / high } else even
    }

    fun rows(x: Double, y: Double, width: Double): List<DocxFragment> {
        val edges = arrayListOf(x)
        for (c in columnWidths(width)) edges += edges.last() + c
        val out = ArrayList<DocxFragment>()
        var top = y
        for (row in rows) {
            val marks = ArrayList<DocxMark>()
            val frames = ArrayList<Pair<Double, Double>>()
            class Placed(val cell: Cell, val x: Double, val width: Double, val height: Double, val marks: List<DocxMark>)
            val placed = ArrayList<Placed>()
            var tallest = 0.0
            var c = 0
            for (cell in row) {
                if (c >= columnCount) break
                val next = min(c + cell.span, columnCount)
                val left = edges[c]; val span = edges[next] - left
                val w = max(span - 2 * inset, 1.0)
                val (frags, h) = cell.flow.layout(left + inset, top + border / 2, w, true)
                placed += Placed(cell, left + inset, w, h, frags.flatMap { it.marks })
                tallest = max(tallest, h)
                frames += left to span
                c = next
            }
            for (p in placed) {
                val spare = tallest - p.height
                if (p.cell.vertical == DocxBody.Vertical.TOP || spare <= 0.001) { marks += p.marks; continue }
                val drop = if (p.cell.vertical == DocxBody.Vertical.CENTER) spare / 2 else spare
                marks += p.cell.flow.layout(p.x, top + border / 2 + drop, p.width, true).first.flatMap { it.marks }
            }
            val height = tallest + border
            if (grid) frames.forEach { (fx, fw) -> marks += DocxMark.Frame(fx, top, fw, height) }
            out += DocxFragment(true, top, height, marks)
            top += height
        }
        return out
    }
}

/**
 * Dàn trang — như `DocxRenderer.plan`: mỗi tờ (phần giữa hai chỗ ngắt trang) vừa một trang thì một trang; dư không quá
 * 18 % thì thu nhỏ cả tờ cho vừa; dư nhiều (bảng thửa dài) thì sang trang giữa các mảnh.
 */
object DocxPlanner {
    const val FIT_ALLOWANCE = 0.18
    const val FIT_SLACK = 1.5

    data class Page(val scale: Double, val offset: Double, val fragments: List<DocxFragment>)
    data class Plan(val margins: DocxBody.Margins, val sheets: List<List<Page>>) {
        val pageCount get() = sheets.sumOf { it.size }
        val sheetPageCounts get() = sheets.map { it.size }
    }

    fun textArea(m: DocxBody.Margins) = max(DocxBody.A4_WIDTH - m.left - m.right, 1.0) to max(DocxBody.A4_HEIGHT - m.top - m.bottom, 1.0)

    fun plan(body: DocxBody, fonts: DocxFonts): Plan {
        val (aw, ah) = textArea(body.margins)
        val sheets = ArrayList<List<Page>>()
        for (blocks in body.sheets) {
            val flow = DocxFlow(blocks, fonts)
            val (frags, height) = flow.layout(0.0, 0.0, aw, false)
            val room = ah - FIT_SLACK
            if (height <= room) sheets += listOf(Page(1.0, 0.0, frags))
            else if (height < room * (1 + FIT_ALLOWANCE)) {
                var scale = room / height
                val (fitted, fh) = flow.layout(0.0, 0.0, aw / scale, false)
                if (fh * scale > room) scale = room / fh
                sheets += listOf(Page(scale, 0.0, fitted))
            } else sheets += pages(frags, ah)
        }
        if (sheets.isEmpty()) sheets += listOf(Page(1.0, 0.0, emptyList()))
        return Plan(body.margins, sheets)
    }

    fun pages(fragments: List<DocxFragment>, height: Double): List<Page> {
        val pages = arrayListOf(Page(1.0, 0.0, emptyList()))
        for (f in fragments) {
            val p = pages.last()
            if (p.fragments.isNotEmpty() && f.bottom - p.offset > height + 0.01) pages += Page(1.0, f.top, listOf(f))
            else pages[pages.size - 1] = p.copy(fragments = p.fragments + f)
        }
        return pages
    }
}
