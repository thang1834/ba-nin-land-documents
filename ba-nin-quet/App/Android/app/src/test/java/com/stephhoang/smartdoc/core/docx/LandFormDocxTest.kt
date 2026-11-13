package com.stephhoang.smartdoc.core.docx

import com.stephhoang.smartdoc.core.form.LandForm
import com.stephhoang.smartdoc.core.form.LandFormComposer
import com.stephhoang.smartdoc.core.form.LandFormTemplate
import com.stephhoang.smartdoc.core.form.LandParcel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.awt.Font
import java.awt.font.FontRenderContext
import java.io.File

/** Đo chữ bằng AWT trên đúng file phông app đóng kèm. */
object AwtFonts : DocxFonts {
    private val faces = arrayOf("Regular", "Bold", "Italic", "BoldItalic").map { Font.createFont(Font.TRUETYPE_FONT, File("src/main/assets/fonts/LiberationSerif-$it.ttf")) }
    private val frc = FontRenderContext(null, true, true)
    private fun font(size: Double, b: Boolean, i: Boolean) = faces[(if (b) 1 else 0) + (if (i) 2 else 0)].deriveFont(size.toFloat())
    override fun width(text: String, size: Double, bold: Boolean, italic: Boolean) = font(size, bold, italic).getStringBounds(text, frc).width
    override fun ascent(size: Double, bold: Boolean, italic: Boolean) = font(size, bold, italic).getLineMetrics("Ắg", frc).ascent.toDouble()
    override fun descent(size: Double, bold: Boolean, italic: Boolean) = font(size, bold, italic).getLineMetrics("Ắg", frc).descent.toDouble()
}

/** Dựng ba mẫu đơn của lõi bằng bộ điền + bộ dàn trang Kotlin, với dữ liệu hư cấu như test của lõi Swift. */
class LandFormDocxTest {
    private val resources = File("../../../Packages/SmartDocCore/Sources/SmartDocCore/Resources/LandForms")
    private val fixtures = File("../../../Packages/SmartDocCore/Tests/SmartDocCoreTests/Fixtures/LandForms")
    private fun template(name: String) = File(resources, "$name.docx").readBytes()

    private val address = "Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh"

    private fun sample(t: LandFormTemplate) = LandForm(
        template = t, fullName = "Nguyễn Văn Mẫu", idNumber = "001099000001", address = address, phone = "0900000000",
        attachments = listOf("CCCD", "Giấy viết tay năm 1993", ""), recipient = "Ủy ban nhân dân xã Cẩm Lý", place = "Cẩm Lý",
        day = 11, month = 11, year = 2026,
        parcels = if (t.hasParcelTable) (0 until 5).map { LandParcel(number = "${10 + it}", sheet = "7", address = address, area = "30$it,0",
            landUse = "LUC", term = "50 năm", origin = "Nhà nước giao đất không thu tiền") } else emptyList(),
        parcel = if (t.hasParcelTable) LandParcel() else LandParcel(number = "123", sheet = "45", address = address, area = "250,5",
            landUse = if (t == LandFormTemplate.RESIDENTIAL) "ONT" else "ONT+CLN", term = "Lâu dài", origin = "Nhận chuyển nhượng"),
        since = if (t.hasParcelTable) "" else "1993",
    )

    /** Chữ ký PNG và hai mặt thẻ JPEG hư cấu, lấy từ fixture của lõi. */
    private fun images(): Pair<ByteArray, List<ByteArray>> {
        val pkg = DocxPackage.read(File(fixtures, "dat_o_ky.docx").readBytes())!!
        return pkg["word/media/image1.png"]!! to listOf(pkg["word/media/image2.jpg"]!!, pkg["word/media/image3.jpg"]!!)
    }

    private fun texts(out: LandFormComposer.Output): List<String> {
        val body = out.docx.xml("word/document.xml")!!.documentElement
        return body.descendants(Ns.W, "p").map { p -> p.descendants(Ns.W, "t").joinToString("") { it.textContent } }
    }

    private fun compose(form: LandForm, signature: ByteArray? = null, cards: List<ByteArray> = emptyList()) =
        LandFormComposer.compose(form, signature, cards, ::template, AwtFonts)

    @Test fun residentialFillsOnePage() {
        val out = compose(sample(LandFormTemplate.RESIDENTIAL))
        val t = texts(out)
        assertTrue(t.any { it.contains("NGUYỄN VĂN MẪU") })
        assertTrue(t.any { it == "Kính gửi: Ủy ban nhân dân xã Cẩm Lý" })
        assertTrue(t.any { it.contains("0900.000.000") })
        assertTrue(t.any { it.contains("Đất ở (ONT)") })
        assertTrue(t.any { it.contains("250,5") })
        assertTrue(t.any { it.startsWith("(2) Giấy viết tay năm 1993") })
        assertTrue(t.any { it.startsWith("(3)" + LandForm.DOT_LINE) })
        assertTrue(t.none { it.contains("{{") })
        assertEquals(listOf(1), out.plan.sheetPageCounts)
        // Chưa ký: họ tên đậm in sẵn dưới dòng ký
        assertTrue(t.any { it == "Nguyễn Văn Mẫu" })
    }

    @Test fun signedWithCardsAddsCardSheet() {
        val (sig, cards) = images()
        val out = compose(sample(LandFormTemplate.FARM_SINGLE), sig, cards)
        assertEquals(listOf(1, 1), out.plan.sheetPageCounts)
        assertEquals(1, out.formSheetCount)
        assertEquals(1, out.formPageCount)
        val rels = String(out.docx["word/_rels/document.xml.rels"]!!)
        assertTrue(rels.contains("media/image1.png") && rels.contains("media/image2.jpg") && rels.contains("media/image3.jpg"))
        val types = String(out.docx["[Content_Types].xml"]!!)
        assertTrue(types.contains("Extension=\"png\"") && types.contains("Extension=\"jpg\""))
        // gói Word ghi ra rồi đọc lại được
        val again = DocxPackage.read(out.docx.toDocx())!!
        assertEquals(listOf(1, 1), DocxPlanner.plan(DocxBody.read(again), AwtFonts).sheetPageCounts)
    }

    @Test fun multiParcelTable() {
        val (sig, cards) = images()
        val out = compose(sample(LandFormTemplate.FARM_MULTI), sig, cards)
        assertEquals(listOf(1, 1, 1), out.plan.sheetPageCounts)
        val doc = out.docx.xml("word/document.xml")!!.documentElement
        val table = doc.descendants(Ns.W, "tbl").first { t -> t.descendants(Ns.W, "tblStyle").any { it.getAttributeNS(Ns.W, "val") == "TableGrid" } }
        val widths = table.wChild("tblGrid")!!.wChildren("gridCol").map { it.getAttributeNS(Ns.W, "w").toInt() }
        assertEquals(listOf(571, 898, 833, 2226, 917, 758, 1188, 1963), widths)
        val rows = table.wChildren("tr")
        assertEquals(7, rows.size)
        val first = rows[2].wChildren("tc").map { c -> c.descendants(Ns.W, "t").joinToString("") { it.textContent } }
        assertEquals(listOf("1", "10", "7", address, "300,0", "LUC", "50 năm", "Nhà nước giao đất không thu tiền"), first)
        val t = texts(out)
        assertTrue(t.any { it.contains("Cẩm Lý, ngày 11 tháng 11 năm 2026") })
        assertTrue(t.any { it.contains("5") })
    }

    @Test fun blankFormPrintsDotLinesOnOnePage() {
        for (tpl in LandFormTemplate.entries) {
            val out = compose(LandForm(template = tpl, day = 11, month = 11, year = 2026))
            val t = texts(out)
            assertTrue(t.any { it.contains(LandForm.LONG_BLANK) })
            assertFalse(t.any { it.contains("{{") })
            assertEquals(1, out.plan.sheetPageCounts.first())
        }
    }

    @Test fun longEmailMovesToItsOwnLine() {
        val form = sample(LandFormTemplate.RESIDENTIAL).copy(phone = "0912345678", email = "nguyen.van.mau.rat.dai.hop.thu@example-mail-rat-dai.com.vn")
        val t = texts(compose(form))
        val contact = t.first { it.startsWith("d) Điện thoại liên hệ") }
        assertTrue(contact.contains("Hộp thư điện tử") && !contact.contains(" Hộp thư điện tử"))
    }

    @Test fun bracesAreRefused() {
        val e = runCatching { compose(sample(LandFormTemplate.RESIDENTIAL).copy(fullName = "{{HO_TEN}}")) }.exceptionOrNull()
        assertTrue(e is LandFormError)
    }

    @Test fun layoutKeepsTextInsideMargins() {
        val out = compose(sample(LandFormTemplate.RESIDENTIAL))
        val (width, _) = DocxPlanner.textArea(out.plan.margins)
        val marks = out.plan.sheets.flatten().flatMap { p -> p.fragments.flatMap { it.marks } }
        val texts = marks.filterIsInstance<DocxMark.Text>()
        assertTrue(texts.size > 30)
        for (m in texts) {
            val right = m.x + AwtFonts.width(m.text, m.size, m.bold, m.italic)
            assertTrue("chữ tràn lề: ${m.text}", right <= width + 1.0 && m.x >= -0.01)
        }
    }

    /** Ảnh xem thử ở build/xem-thu-don/ (chạy với -Dxem.don=1). */
    @Test fun previewImages() {
        if (System.getProperty("xem.don") == null && System.getenv("XEM_DON") == null) return
        val (sig, cards) = images()
        val dir = File("build/xem-thu-don")
        PreviewPng.write(compose(sample(LandFormTemplate.RESIDENTIAL), sig, cards).plan, dir, "dat-o")
        PreviewPng.write(compose(sample(LandFormTemplate.FARM_MULTI), sig, cards).plan, dir, "nn-nhieu")
        PreviewPng.write(compose(LandForm(template = LandFormTemplate.FARM_SINGLE, day = 11, month = 11, year = 2026)).plan, dir, "nn1-trong")
    }
}
