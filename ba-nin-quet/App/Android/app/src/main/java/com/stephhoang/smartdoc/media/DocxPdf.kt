package com.stephhoang.smartdoc.media

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Paint
import android.graphics.RectF
import android.graphics.Typeface
import android.graphics.pdf.PdfDocument
import com.stephhoang.smartdoc.core.docx.DocxBody
import com.stephhoang.smartdoc.core.docx.DocxFonts
import com.stephhoang.smartdoc.core.docx.DocxLayoutConst
import com.stephhoang.smartdoc.core.docx.DocxMark
import com.stephhoang.smartdoc.core.docx.DocxPlanner
import java.io.ByteArrayOutputStream

/** Phông bản in đơn: Liberation Serif (cùng kích thước chữ với Times New Roman) đóng kèm trong `assets/fonts`. */
class AndroidDocxFonts(context: Context) : DocxFonts {
    private val faces: Array<Typeface> = arrayOf("Regular", "Bold", "Italic", "BoldItalic").map {
        Typeface.createFromAsset(context.assets, "fonts/LiberationSerif-$it.ttf")
    }.toTypedArray()
    private val paints = HashMap<String, Paint>()

    fun paint(size: Double, bold: Boolean, italic: Boolean): Paint = paints.getOrPut("$size$bold$italic") {
        Paint(Paint.ANTI_ALIAS_FLAG).apply {
            typeface = faces[(if (bold) 1 else 0) + (if (italic) 2 else 0)]
            textSize = size.toFloat()
            color = android.graphics.Color.BLACK
        }
    }

    override fun width(text: String, size: Double, bold: Boolean, italic: Boolean) = paint(size, bold, italic).measureText(text).toDouble()
    override fun ascent(size: Double, bold: Boolean, italic: Boolean) = -paint(size, bold, italic).fontMetrics.ascent.toDouble()
    override fun descent(size: Double, bold: Boolean, italic: Boolean) = paint(size, bold, italic).fontMetrics.descent.toDouble()
    override fun underline(size: Double, bold: Boolean, italic: Boolean): Pair<Double, Double> {
        val p = paint(size, bold, italic)
        return if (android.os.Build.VERSION.SDK_INT >= 29) p.underlinePosition.toDouble() to p.underlineThickness.toDouble() else size * 0.1 to size * 0.05
    }
}

/** Vẽ bản dàn trang thành PDF khổ A4, chữ thật (chọn và tìm được). */
object DocxPdf {
    fun write(plan: DocxPlanner.Plan, fonts: AndroidDocxFonts): ByteArray {
        val doc = PdfDocument()
        val images = HashMap<Int, Bitmap?>()
        val fill = Paint().apply { color = android.graphics.Color.BLACK; style = Paint.Style.FILL }
        val stroke = Paint().apply { color = android.graphics.Color.BLACK; style = Paint.Style.STROKE; strokeWidth = DocxLayoutConst.RULE_WIDTH.toFloat() }
        val bitmapPaint = Paint(Paint.FILTER_BITMAP_FLAG or Paint.ANTI_ALIAS_FLAG)
        try {
            var number = 1
            for (page in plan.sheets.flatten()) {
                val info = PdfDocument.PageInfo.Builder(Math.round(DocxBody.A4_WIDTH).toInt(), Math.round(DocxBody.A4_HEIGHT).toInt(), number++).create()
                val p = doc.startPage(info)
                val c = p.canvas
                c.save()
                c.translate(plan.margins.left.toFloat(), plan.margins.top.toFloat())
                c.scale(page.scale.toFloat(), page.scale.toFloat())
                c.translate(0f, (-page.offset).toFloat())
                for (mark in page.fragments.flatMap { it.marks }) when (mark) {
                    is DocxMark.Text -> c.drawText(mark.text, mark.x.toFloat(), mark.y.toFloat(), fonts.paint(mark.size, mark.bold, mark.italic))
                    is DocxMark.Image -> {
                        val key = System.identityHashCode(mark.data)
                        val bmp = images.getOrPut(key) { BitmapFactory.decodeByteArray(mark.data, 0, mark.data.size) }
                        if (bmp != null) c.drawBitmap(bmp, null, RectF(mark.x.toFloat(), mark.y.toFloat(), (mark.x + mark.width).toFloat(), (mark.y + mark.height).toFloat()), bitmapPaint)
                    }
                    is DocxMark.Bar -> c.drawRect(mark.x.toFloat(), mark.y.toFloat(), (mark.x + mark.width).toFloat(), (mark.y + mark.height).toFloat(), fill)
                    is DocxMark.Frame -> c.drawRect(mark.x.toFloat(), mark.y.toFloat(), (mark.x + mark.width).toFloat(), (mark.y + mark.height).toFloat(), stroke)
                }
                c.restore()
                doc.finishPage(p)
            }
            return ByteArrayOutputStream().also { doc.writeTo(it) }.toByteArray()
        } finally {
            doc.close()
        }
    }
}
