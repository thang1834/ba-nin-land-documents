package com.stephhoang.smartdoc.core.form

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Cấu hình địa bàn của Bá Nin (`config.cau_hinh_app_tat_ca`, dữ liệu hư cấu). */
class AreaConfigTest {
    private val bundled = """{"phien_ban": 1, "tao_luc": "2026-11-14T08:00:00", "dang_lam": "t/a",
      "dia_ban": [
        {"ma": "t/a", "tinh": "Tỉnh Mẫu", "xa": "An Thử", "cap_xa": "Xã", "ma_xa": "99999", "xa_moi": "Xã An Thử",
         "tinh_moi": "Tỉnh Mẫu", "xa_cu": ["Cũ Một", "Cũ Hai"], "thon": ["Đông", "Tây"], "to_ban_do": {"Đông": ["7", "8"]},
         "thon_cu": {"Đông": {"Làng Cũ": ["26"]}}, "thon_doi": {"Làng Cũ": "Đông", "Giữa": ["Đông", "Tây"]}, "quy_doi_to": null},
        {"ma": "t/b", "tinh": "Mẫu", "xa": "Phường Bến", "cap_xa": "", "ma_xa": "", "xa_moi": "", "tinh_moi": "", "xa_cu": [],
         "thon": [], "to_ban_do": {}, "thon_cu": {}, "thon_doi": {}}
      ]}"""

    @Test fun readsAllFields() {
        val c = AreaConfig.read(bundled)
        assertEquals("t/a", c.current)
        val a = c.area("t/a")!!
        assertEquals("99999", a.communeCode)
        assertEquals(listOf("Cũ Một", "Cũ Hai"), a.oldCommunes)
        assertEquals(listOf("Đông", "Tây"), a.hamlets)
        assertEquals(listOf("7", "8"), a.hamletSheets["Đông"])
        assertEquals(mapOf("Làng Cũ" to listOf("26")), a.oldHamlets["Đông"])
        assertEquals(listOf("Đông", "Tây"), a.addressRenames["Giữa"])
        assertEquals(listOf("Đông"), a.addressRenames["Làng Cũ"])
    }

    @Test fun localityForForms() {
        val c = AreaConfig.read(bundled)
        val l = c.area("t/a")!!.locality
        assertEquals("Xã An Thử", l.title)
        assertEquals("Thôn Đông, Xã An Thử, Tỉnh Mẫu", l.address("Đông"))
        assertEquals("99999", l.communeCode)
        assertEquals(c.area("t/a")!!.id, l.id)
        // tên gõ kèm cấp, tỉnh không kèm chữ Tỉnh
        val b = c.area("t/b")!!.locality
        assertEquals(LandLocality.Level.WARD, b.level)
        assertEquals("Bến", b.name)
        assertEquals("Tỉnh Mẫu", b.province)
    }

    @Test fun serverReplacesSameAreaAndKeepsOthers() {
        val server = AreaConfig.read("""{"phien_ban": 1, "tao_luc": "2026-11-14T09:00:00", "dang_lam": "t/a",
            "dia_ban": [{"ma": "t/a", "tinh": "Tỉnh Mẫu", "xa": "An Thử", "ma_xa": "99999", "thon": ["Đông", "Tây", "Nam"]}]}""")
        val m = AreaConfig.read(bundled).mergedWith(server)
        assertEquals(listOf("t/a", "t/b"), m.areas.map { it.code })
        assertEquals(listOf("Đông", "Tây", "Nam"), m.area("t/a")!!.hamlets)
        assertEquals("2026-11-14T09:00:00", m.createdAt)
        assertEquals(AreaConfig.read(bundled), AreaConfig.read(bundled).mergedWith(null))
    }

    @Test fun refusesNewerFormat() {
        val e = runCatching { AreaConfig.read("""{"phien_ban": 2, "dia_ban": []}""") }.exceptionOrNull()
        assertTrue(e is IllegalArgumentException && e.message!!.contains("cập nhật app"))
        assertNull(AreaConfig.EMPTY.area("t/a"))
    }
}
