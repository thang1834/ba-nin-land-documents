package com.stephhoang.smartdoc.core.map

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.io.IOException
import java.nio.file.Files

/** Bản đồ từ máy chủ trung tâm (`ban-do/dien-thoai`): danh sách cách xem, tải tờ 2 cấp theo phiên bản, nhãn tờ, chủ đã ghép. Dữ liệu giả. */
class ServerMapTest {
    private lateinit var dir: File

    @Before fun setUp() { dir = Files.createTempDirectory("tt-ban-do").toFile() }
    @After fun tearDown() { dir.deleteRecursively() }

    /** Máy chủ giả: địa bàn có bảng xã cũ, tờ 2 cấp 1 / 11 / 25 (25 = tờ 5 của Nam Giả). */
    private class FakeApi : ServerMapApi {
        val versions = linkedMapOf("1" to "v1", "11" to "v11", "25" to "v25")
        val lists = mutableListOf<ServerView?>()
        val asked = mutableListOf<List<String>>()
        var fail = false

        private fun label(t: String) = when (t) { "11" -> "11 · Bắc Giả 1"; "25" -> "25 · Nam Giả 5"; else -> "$t · Xã Mới" }

        override fun mapList(view: ServerView?): String {
            lists += view
            val v = view ?: ServerView.TWO_LEVEL
            return """{"xem": {"cach": "${v.cach}", "bo": "${v.set}", "ten": "${if (v.twoLevel) "Tờ 2 cấp" else "Bắc Giả"}"}, "hai_cap": true,
                "chinh": "xa_moi", "bo": [{"ma": "nam_gia_o", "ten": "Nam Giả-Ở", "so_to": 1, "xa_cu": "Nam Giả"},
                {"ma": "xa_moi", "ten": "Xã Mới", "so_to": 2, "xa_cu": "Xã Mới"}, {"ma": "sau_qh", "ten": "Sau quy hoạch", "so_to": 0, "xa_cu": ""}],
                "to": [${versions.entries.joinToString(",") { (t, pb) -> """{"to": "$t", "nhan": "${label(t)}", "phien_ban": "$pb"}""" }}]}"""
        }

        override fun mapSheets(sheets: List<String>, view: ServerView): String {
            asked += sheets
            if (fail) throw IOException("Không kết nối được máy chủ trung tâm")
            return """{"to": [${sheets.joinToString(",") { t ->
                """{"to": "$t", "nhan": "${label(t)}", "bo": "x", "to_cu": "x", "loi": "", "phien_ban": "${versions[t]}", "thua": [
                {"so_thua": 3, "so_khac": "3a", "ma_loai_dat": "ODT", "dien_tich": 100.0, "dien_tich_tinh": 100.0, "chu": "Đồng Thêm Giả",
                 "chu_ban_do": "${if (t == "25") "" else "Chủ Bản Vẽ"}", "dia_chi": "", "ghi_chu": "", "canh_bao": "",
                 "vn2000": [[40, 0], [50, 0], [50, 10], [40, 10]]}]}""" }}]}"""
        }
    }

    @Test fun readsListOfViews() {
        val l = ServerMapList.read(FakeApi().mapList(null))
        assertEquals(ServerView.TWO_LEVEL, l.view)
        assertEquals("Tờ 2 cấp", l.viewName)
        assertTrue(l.hasTwoLevel)
        assertEquals("xa_moi", l.main)
        assertEquals(listOf("nam_gia_o", "xa_moi", "sau_qh"), l.sets.map { it.code })
        assertEquals("Nam Giả", l.sets[0].oldCommune)
        assertEquals(listOf("1", "11", "25"), l.sheets.map { it.sheet })
        assertEquals(ServerView(false, "bac_gia"), ServerMapList.read(FakeApi().mapList(ServerView(false, "bac_gia"))).view)
        assertEquals("hai_cap", ServerView.TWO_LEVEL.dirName)
        assertEquals("bo_bac_gia", ServerView(false, "bac_gia").dirName)
    }

    @Test fun downloadsChangedSheetsOnlyWithLabelsAndMergedOwner() {
        val api = FakeApi()
        val r = ServerMapSync(api).download(ServerView.TWO_LEVEL, dir)
        assertEquals(3, r.downloaded)
        assertEquals(listOf(listOf("1", "11", "25")), api.asked)
        assertEquals(listOf<ServerView?>(ServerView.TWO_LEVEL), api.lists)
        val index = readIndex(dir)
        assertEquals(listOf("1", "11", "25"), index.map { it.sheet })
        assertEquals("Nam Giả 5", index.last().source)
        assertEquals(listOf(3 to "Đồng Thêm Giả"), index.last().parcels)
        val s = MapSheet.read(File(dir, "25.json").readText(), "25")
        assertEquals("25 · Nam Giả 5", s.label)
        val p = s.parcels.single()
        assertEquals("Đồng Thêm Giả", p.owner)
        assertEquals("", p.mapOwner)
        assertEquals("3a", p.otherNumber)
        assertEquals(40.0, p.ring[0], 0.0)
        assertEquals("Chủ Bản Vẽ", MapSheet.read(File(dir, "1.json").readText(), "1").parcels.single().mapOwner)

        // không đổi gì: không tải tờ nào
        assertEquals(0, ServerMapSync(api).download(ServerView.TWO_LEVEL, dir).downloaded)
        assertEquals(1, api.asked.size)
        // tờ 25 đổi (quy chủ), tờ 11 bỏ: tải 25, xóa 11
        api.versions["25"] = "v25b"; api.versions.remove("11")
        val r2 = ServerMapSync(api).download(ServerView.TWO_LEVEL, dir)
        assertEquals(1, r2.downloaded)
        assertEquals(1, r2.removed)
        assertEquals(listOf("25"), api.asked.last())
        assertFalse(File(dir, "11.json").exists())
        assertEquals(listOf("1", "25"), readIndex(dir).map { it.sheet })
    }

    @Test fun downloadsInBatches() {
        val api = FakeApi()
        api.versions.clear()
        for (i in 1..45) api.versions["$i"] = "v$i"
        val r = ServerMapSync(api).download(ServerView.TWO_LEVEL, dir)
        assertEquals(45, r.downloaded)
        assertEquals(listOf(20, 20, 5), api.asked.map { it.size })
    }

    @Test fun networkFailureKeepsOldSheets() {
        val api = FakeApi()
        ServerMapSync(api).download(ServerView.TWO_LEVEL, dir)
        api.versions["25"] = "v25b"
        api.fail = true
        val e = runCatching { ServerMapSync(api).download(ServerView.TWO_LEVEL, dir) }.exceptionOrNull()
        assertTrue(e is IOException)
        assertTrue(File(dir, "25.json").exists())
        // lần sau có mạng: tờ 25 vẫn được tải lại (phiên bản cũ còn trong _tai.json)
        api.fail = false
        assertEquals(1, ServerMapSync(api).download(ServerView.TWO_LEVEL, dir).downloaded)
    }

    @Test fun driveSheetHasNoMergedOwner() {
        val s = MapSheet.read(FakeSheets.sheet("7", FakeSheets.parcel(12, 433000.0, 2345000.0, 20.0, chu = "Nguyễn Văn Mẫu")), "7")
        assertNull(s.parcels.single().mapOwner)
        assertEquals("", s.label)
    }
}
