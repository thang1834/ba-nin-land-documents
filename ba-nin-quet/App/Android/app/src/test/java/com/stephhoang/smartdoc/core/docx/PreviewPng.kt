package com.stephhoang.smartdoc.core.docx

import java.awt.BasicStroke
import java.awt.Color
import java.awt.Font
import java.awt.RenderingHints
import java.awt.geom.Rectangle2D
import java.awt.image.BufferedImage
import java.io.ByteArrayInputStream
import java.io.File
import javax.imageio.ImageIO

/** Vẽ bản dàn trang ra PNG bằng AWT để soi bằng mắt khi phát triển (không dùng trong app). */
object PreviewPng {
    private val faces = arrayOf("Regular", "Bold", "Italic", "BoldItalic").map { Font.createFont(Font.TRUETYPE_FONT, File("src/main/assets/fonts/LiberationSerif-$it.ttf")) }

    fun write(plan: DocxPlanner.Plan, dir: File, stem: String, dpi: Double = 110.0): List<File> {
        dir.mkdirs()
        val k = dpi / 72
        return plan.sheets.flatten().mapIndexed { index, page ->
            val img = BufferedImage((DocxBody.A4_WIDTH * k).toInt(), (DocxBody.A4_HEIGHT * k).toInt(), BufferedImage.TYPE_INT_RGB)
            val g = img.createGraphics()
            g.color = Color.WHITE; g.fillRect(0, 0, img.width, img.height)
            g.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
            g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING, RenderingHints.VALUE_TEXT_ANTIALIAS_ON)
            g.scale(k, k)
            g.translate(plan.margins.left, plan.margins.top)
            g.scale(page.scale, page.scale)
            g.translate(0.0, -page.offset)
            g.color = Color.BLACK
            g.stroke = BasicStroke(DocxLayoutConst.RULE_WIDTH.toFloat())
            for (m in page.fragments.flatMap { it.marks }) when (m) {
                is DocxMark.Text -> { g.font = faces[(if (m.bold) 1 else 0) + (if (m.italic) 2 else 0)].deriveFont(m.size.toFloat()); g.drawString(m.text, m.x.toFloat(), m.y.toFloat()) }
                is DocxMark.Image -> ImageIO.read(ByteArrayInputStream(m.data))?.let { g.drawImage(it, m.x.toInt(), m.y.toInt(), m.width.toInt(), m.height.toInt(), null) }
                is DocxMark.Bar -> g.fill(Rectangle2D.Double(m.x, m.y, m.width, m.height))
                is DocxMark.Frame -> g.draw(Rectangle2D.Double(m.x, m.y, m.width, m.height))
            }
            g.dispose()
            File(dir, "$stem-${index + 1}.png").also { ImageIO.write(img, "png", it) }
        }
    }
}
