package com.stephhoang.smartdoc.core.map

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

/** Tờ JSON hư cấu đúng dạng `xuat_ban_do.py` của Bá Nin (toạ độ VN-2000 quanh x 433 000, y 2 345 000 mét). */
object FakeSheets {
    fun square(x0: Double, y0: Double, side: Double) = "[[${x0 + side}, $y0], [${x0 + side}, ${y0 + side}], [$x0, ${y0 + side}], [$x0, $y0]]"

    fun sheet(to: String, vararg parcels: String) = """{"to": "$to", "level_ranh": "10", "xuat_luc": "2026-11-14T09:00:00", "kinh_tuyen_truc": 107.0,
        "thua": [${parcels.joinToString(",")}], "thong_ke": {"so_da_giac": ${parcels.size}}, "loi": "", "nguon": "To$to.dgn"}"""

    fun parcel(so: Int?, x0: Double, y0: Double, side: Double, chu: String = "", ld: String = "LUC", dt: Double? = side * side) =
        """{"so_thua": ${so ?: "null"}, "so_khac": null, "ma_loai_dat": "$ld", "dien_tich": ${dt ?: "null"}, "dien_tich_tinh": ${side * side},
           "chu": "$chu", "dia_chi": "Xứ đồng Mẫu", "ghi_chu": "", "canh_bao": "", "vn2000": ${square(x0, y0, side)},
           "wgs84": [[106.0, 21.0]], "tam": [106.0, 21.0]}"""
}

class MapDataTest {
    private val text = FakeSheets.sheet("7",
        FakeSheets.parcel(12, 433000.0, 2345000.0, 20.0, chu = "Nguyễn Văn Mẫu"),
        FakeSheets.parcel(13, 433000.0, 2345020.0, 30.0, chu = "Trần Thị Thử", dt = 850.0),
        FakeSheets.parcel(null, 433050.0, 2345000.0, 10.0, ld = "", dt = null))

    @Test fun readsSheet() {
        val s = MapSheet.read(text, "7")
        assertEquals("7", s.sheet)
        assertEquals(3, s.parcels.size)
        val p = s.parcels[0]
        assertEquals(12, p.number); assertEquals("LUC", p.landCode); assertEquals(400.0, p.area!!, 0.0); assertEquals("Nguyễn Văn Mẫu", p.owner)
        assertNull(s.parcels[2].number)
        assertEquals(MapBox(433000.0, 2345000.0, 433060.0, 2345050.0), s.box)
        assertFalse(p.areaDiffers)
        assertTrue(s.parcels[1].areaDiffers)   // nhãn 850, ranh 900
    }

    @Test fun hitTest() {
        val s = MapSheet.read(text, "7")
        assertEquals(12, s.parcelAt(433010.0, 2345010.0)?.number)
        assertEquals(13, s.parcelAt(433010.0, 2345030.0)?.number)
        assertNull(s.parcelAt(433100.0, 2345100.0))
    }

    @Test fun verticesStartNorthWestClockwise() {
        val v = MapSheet.read(text, "7").parcels[0].vertices()
        assertEquals(4, v.size)
        // Tây Bắc: x lớn (Bắc), y nhỏ (Tây); rồi theo chiều kim đồng hồ sang Đông Bắc
        assertEquals(433020.0, v[0].first, 0.0); assertEquals(2345000.0, v[0].second, 0.0)
        assertEquals(433020.0, v[1].first, 0.0); assertEquals(2345020.0, v[1].second, 0.0)
        assertEquals(20.0, v[0].third, 1e-9)
    }

    @Test fun sheetNameFromFileWhenMissing() {
        val s = MapSheet.read("""{"thua": []}""", "15a")
        assertEquals("15a", s.sheet)
        assertNull(s.box)
    }

    @Test fun parsesQueries() {
        assertEquals(MapSearch.Query.Parcel("100", 25), MapSearch.parse("100/25"))
        assertEquals(MapSearch.Query.Parcel("100", 25), MapSearch.parse("tờ 100 thửa 25"))
        assertEquals(MapSearch.Query.Parcel("7", 12), MapSearch.parse("007 12"))
        assertEquals(MapSearch.Query.Parcel("12a", 3), MapSearch.parse("12a/3"))
        assertEquals(MapSearch.Query.Parcel(null, 25), MapSearch.parse("25"))
        assertEquals(MapSearch.Query.Parcel(null, 25), MapSearch.parse("thửa 25"))
        // mã tờ_thửa như ô tìm của trang Bản đồ web
        assertEquals(MapSearch.Query.Parcel("3", 11), MapSearch.parse("3_11"))
        assertEquals(MapSearch.Query.Parcel("3", 11), MapSearch.parse("3 _ 11"))
        assertEquals(MapSearch.Query.Parcel("3", 11), MapSearch.parse("3-11"))
        assertEquals(MapSearch.Query.Parcel("3", 11), MapSearch.parse("Tờ 3, thửa 11"))
        assertEquals(MapSearch.Query.Parcel("145", 74), MapSearch.parse("t145_74"))
        assertEquals(MapSearch.Query.Name("tran thi"), MapSearch.parse("  Trần  Thị "))
        assertNull(MapSearch.parse("   "))
    }

    @Test fun searchesIndex() {
        val idx = listOf(SheetSummary.of(MapSheet.read(text, "7"), "7.json"),
            SheetSummary.of(MapSheet.read(FakeSheets.sheet("8", FakeSheets.parcel(12, 434000.0, 2346000.0, 10.0, chu = "Lê Văn Đức")), "8"), "8.json"))
        assertEquals(listOf("7"), MapSearch.search(idx, "7/12", null).map { it.sheet })
        assertEquals(listOf("7", "8"), MapSearch.search(idx, "12", null).map { it.sheet })
        assertEquals(listOf("8"), MapSearch.search(idx, "12", "08").map { it.sheet })
        assertEquals(listOf(13), MapSearch.search(idx, "tran thi thu", null).map { it.number })
        assertEquals(listOf("8"), MapSearch.search(idx, "duc", null).map { it.sheet })
        assertEquals(listOf(12), MapSearch.search(idx, "nguyen mau", null).map { it.number })
        assertEquals(listOf(12), MapSearch.search(idx, "Mẫu Nguy", null).map { it.number })
        assertTrue(MapSearch.search(idx, "uyen", null).isEmpty())
        // chỉ mục ghi rồi đọc lại
        assertEquals(idx, SheetSummary.read(SheetSummary.write(idx)))
    }

    @Test fun sheetOrderIsNatural() {
        assertEquals(listOf("2", "10", "12", "12a"), listOf("12a", "10", "2", "12").sortedWith(MapSearch.sheetOrder))
    }

    @Test fun setsFromConfigAndFolders() {
        val s = MapSets.read("""{"chinh": "vu_xa", "bo": {"cam_ly": {"ten": "Cẩm Lý", "mau": "#1"}, "vu_xa": {"ten": "Vũ Xá"}}}""", listOf("cam_ly", "moi", "raw", "_tam"))
        assertEquals("vu_xa", s.main)
        assertEquals(listOf("cam_ly", "vu_xa", "moi"), s.names.keys.toList())
        assertEquals("Cẩm Lý", s.name("cam_ly"))
        val none = MapSets.read(null, listOf("b", "a"))
        assertEquals("b", none.main)
    }

    @Test fun rebuildIndexSkipsBrokenFiles() {
        val dir = Files.createTempDirectory("bando").toFile()
        File(dir, "7.json").writeText(text)
        File(dir, "hong.json").writeText("{không phải json")
        val idx = rebuildIndex(dir)
        assertEquals(1, idx.size)
        assertNotNull(File(dir, MapSync.INDEX).takeIf { it.exists() })
        assertEquals(idx, readIndex(dir))
        dir.deleteRecursively()
    }

    @Test fun ownerLabelShortensOrSkips() {
        val w = { t: String -> t.length * 10f }          // mỗi ký tự 10 px
        assertEquals("Nguyễn Văn An", OwnerLabel.fit("  Nguyễn   Văn An ", 200f, w))
        assertEquals("N. V. An", OwnerLabel.fit("Nguyễn Văn An", 100f, w))
        assertEquals("An", OwnerLabel.fit("Nguyễn Văn An", 30f, w))
        assertNull(OwnerLabel.fit("Nguyễn Văn An", 15f, w))
        assertNull(OwnerLabel.fit("", 200f, w))
    }
}
