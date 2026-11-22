package com.stephhoang.smartdoc.core.form

import com.stephhoang.smartdoc.core.Batch
import com.stephhoang.smartdoc.core.CaseRecord
import com.stephhoang.smartdoc.core.ManifestCodec
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Quy tắc đơn, cùng giá trị với test của lõi Swift (LandFormTests, LandFormNumbersTests, ParcelSlipTests, CitizenCardTests). */
class LandFormTest {
    @Test fun tidyAndLandCode() {
        assertEquals("Nguyễn Văn Mẫu", LandForm.tidy("  Nguyễn \tVăn \u0001Mẫu \n"))
        assertEquals("ODT+CLN", LandForm.landCode("odt + cln"))
        assertEquals("LUC", LandForm.landCode(" luc "))
        assertEquals("Đất ở + vườn", LandForm.landCode("Đất ở + vườn"))
    }

    @Test fun areaAndPhoneNumbers() {
        assertEquals("670,1", LandForm.areaText("670.1"))
        assertEquals("1.250,5", LandForm.areaText("1250.5"))
        assertEquals("1.500", LandForm.areaText("1500"))
        assertEquals("1.500", LandForm.areaText("1.500"))
        assertEquals("0,5", LandForm.areaText("0.500".replace("500", "5")))
        assertEquals("12.345.678", LandForm.areaText("12.345.678"))
        assertEquals("1.250,5", LandForm.areaText("1.250,5 m2"))
        assertEquals("1.2.3", LandForm.areaText("1.2.3"))
        assertEquals("khoảng 300", LandForm.areaText("khoảng 300"))
        assertEquals("0912.345.678", LandForm.phoneText("0912 345 678"))
        assertEquals("0912.345.678", LandForm.phoneText("+84 912 345 678"))
        assertEquals("024.3825.1234", LandForm.phoneText("02438251234"))
        assertEquals("0912345", LandForm.phoneText("0912345"))
    }

    @Test fun placeholdersBlankAndDates() {
        val v = LandForm(day = 5, month = 2, year = 2026).placeholders()
        assertEquals(LandForm.LONG_BLANK, v["{{HO_TEN}}"])
        assertEquals(LandForm.ID_BLANK, v["{{SO_CCCD}}"])
        assertEquals(LandForm.CONTACT_BLANK, v["{{DIEN_THOAI}}"])
        assertEquals("ONT", v["{{LOAI_DAT}}"])
        assertEquals("05", v["{{NGAY}}"]); assertEquals("02", v["{{THANG}}"])
        assertEquals("3", LandForm(month = 3).placeholders()["{{THANG}}"])
        val multi = LandForm(template = LandFormTemplate.FARM_MULTI, fullName = "nguyễn văn mẫu").placeholders()
        assertEquals("NGUYỄN VĂN MẪU", multi["{{HO_TEN}}"])
        assertEquals(LandForm.SHORT_BLANK, multi["{{SO_LUONG_THUA}}"])
        assertNull(multi["{{SO_THUA}}"])
    }

    @Test fun caseCodeAndNumbering() {
        val f = LandForm(parcel = LandParcel(number = "12a", sheet = "7"))
        assertEquals("CHUACOGIAY_07519_7_12a", f.caseCode("07519"))
        assertNull(f.caseCode(""))
        assertNull(LandForm(parcel = LandParcel(number = "12/3", sheet = "7")).caseCode("07519"))
        assertTrue(LandForm.isCaseCode("CHUACOGIAY_07519_7_10 (2)"))
        val loc = LandLocality(name = "Cẩm Lý", province = "Tỉnh Bắc Ninh", communeCode = "07519", hamlets = listOf("An Đức"))
        fun rec(number: String, n: Int? = null) = CaseRecord(form = LandFormRecord(LandForm(parcel = LandParcel(number = number, sheet = "7")), loc, "An Đức", sameParcelNumber = n))
        val b = Batch(name = "x", kind = "landForm", cases = listOf(rec("10"), rec("10"), rec("11", 3), rec("10", 2))).numberSameParcelForms()
        assertEquals(listOf(null, 3, null, 2), b.cases.map { it.form!!.sameParcelNumber })
        assertEquals("CHUACOGIAY_07519_7_10 (3)", b.cases[1].form!!.code)
    }

    @Test fun uploadSkipsIncompleteForms() {
        // 19/11/2026: một đơn gõ dở (thiếu tờ, thửa) không chặn tải lên các đơn đủ mã của lô
        val loc = LandLocality(name = "Cẩm Lý", province = "Tỉnh Bắc Ninh", communeCode = "07519", hamlets = listOf("Trung Tâm"))
        fun rec(number: String, sheet: String = "64") =
            CaseRecord(form = LandFormRecord(LandForm(fullName = "A", parcel = LandParcel(number = number, sheet = sheet)), loc, "Trung Tâm"))
        val b = Batch(name = "19.11.26", kind = "landForm", cases = listOf(rec("348"), rec("206", "39"), rec("", "")))
        assertFalse(LandFormExportCheck.check(b).canExport)
        assertEquals(2, LandFormExportCheck.ready(b).size)
        assertTrue(LandFormExportCheck.checkReady(b).canExport)
        // mã trùng giữa các đơn đủ mã vẫn chặn; chưa đơn nào đủ thì câu thiếu mã như trước
        assertFalse(LandFormExportCheck.checkReady(b.copy(cases = listOf(rec("348"), rec("348"), rec("", "")))).canExport)
        val none = LandFormExportCheck.checkReady(b.copy(cases = listOf(rec("", ""))))
        assertTrue(none.blockers.first().contains("chưa đủ mã"))
    }

    @Test fun localityTexts() {
        val l = LandLocality(name = "Cẩm Lý", province = "Tỉnh Bắc Ninh")
        assertEquals("Ủy ban nhân dân xã Cẩm Lý", l.recipient)
        assertEquals("Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh", l.address("An Đức"))
        assertEquals("Xóm Bến, Xã Cẩm Lý, Tỉnh Bắc Ninh", l.address("Xóm Bến"))
        assertEquals("TDP3, Phường Đáp Cầu", LandLocality(level = LandLocality.Level.WARD, name = "Đáp Cầu").address("TDP3"))
        assertEquals("Tổ dân phố 5, Phường Đáp Cầu", LandLocality(level = LandLocality.Level.WARD, name = "Đáp Cầu").address("5"))
        assertEquals("Nguyễn Thị Mẫu", LandForm.personName("NGUYỄN THỊ MẪU"))
    }

    @Test fun blankRecordIgnoresAutoAddress() {
        val loc = LandLocality(name = "Cẩm Lý", province = "Tỉnh Bắc Ninh")
        val r = LandFormRecord(LandForm(address = loc.address("An Đức"), parcel = LandParcel(landUse = "ONT")), loc, "An Đức")
        assertTrue(r.isBlank)
        assertFalse(r.copy(form = r.form.copy(phone = "0912")).isBlank)
    }

    private val camLy = LandLocality(name = "Cẩm Lý", province = "Tỉnh Bắc Ninh", communeCode = "07519", hamlets = listOf("Tam Kiệu", "Trung Tâm"))
    private val tamKieu = camLy.address("Tam Kiệu")
    private val trungTam = camLy.address("Trung Tâm")

    @Test fun hamletAtExactAddressOnly() {
        assertEquals("Trung Tâm", camLy.hamletAt(trungTam))
        assertEquals("Trung Tâm", camLy.hamletAt("  Thôn  Trung Tâm, Xã Cẩm Lý, Tỉnh Bắc Ninh "))
        assertNull(camLy.hamletAt("Xóm 3, $trungTam"))
        assertNull(camLy.hamletAt("Thôn Trung Tâm"))
        assertNull(camLy.hamletAt(""))
        assertNull(camLy.copy(hamlets = emptyList()).hamletAt(trungTam))
    }

    @Test fun singleParcelAddressMovesHamlet() {
        // 22/11/2026: đổi địa chỉ thửa từ Tam Kiệu về Trung Tâm mà đơn vẫn gửi vào phiên Tam Kiệu
        for (t in listOf(LandFormTemplate.RESIDENTIAL, LandFormTemplate.FARM_SINGLE)) {
            val r = LandFormRecord(LandForm(template = t, address = tamKieu, parcel = LandParcel(address = tamKieu)), camLy, "Tam Kiệu")
            fun at(address: String) = r.form.copy(parcel = r.form.parcel.copy(address = address))
            assertEquals("Trung Tâm", r.edited(at(trungTam), camLy).hamlet)
            assertEquals(at(trungTam), r.edited(at(trungTam), camLy).form)
            // gõ tay không khớp thôn nào, hay xóa trống: giữ thôn đang chọn
            for (typed in listOf("Xóm 3, $trungTam", "Thôn Trung Tâm", "")) assertEquals("Tam Kiệu", r.edited(at(typed), camLy).hamlet)
            // địa chỉ của chủ, dòng của bảng thửa không quyết định thôn
            assertEquals("Tam Kiệu", r.edited(r.form.copy(address = trungTam), camLy).hamlet)
            assertEquals("Tam Kiệu", r.edited(r.form.copy(parcels = listOf(LandParcel(number = "1", address = trungTam))), camLy).hamlet)
            // địa bàn chưa khai thôn, chưa có địa bàn
            assertEquals("Tam Kiệu", r.edited(at(trungTam), camLy.copy(hamlets = emptyList())).hamlet)
            assertEquals("Tam Kiệu", r.edited(at(trungTam), null).hamlet)
        }
        // đơn chưa có địa bàn, chưa chọn thôn: nhận cả địa bàn đang làm, như chọn ở ô Thôn
        val fresh = LandFormRecord(LandForm()).edited(LandForm(parcel = LandParcel(address = trungTam)), camLy)
        assertEquals("Trung Tâm", fresh.hamlet)
        assertEquals(camLy, fresh.locality)
    }

    @Test fun firstFilledRowMovesHamlet() {
        fun row(number: String, address: String) = LandParcel(number = number, sheet = "7", address = address)
        val r = LandFormRecord(LandForm(template = LandFormTemplate.FARM_MULTI, address = tamKieu, parcel = LandParcel(address = tamKieu),
            parcels = listOf(LandParcel(), row("10", tamKieu), row("11", tamKieu))), camLy, "Tam Kiệu")
        fun with(vararg rows: LandParcel) = r.edited(r.form.copy(parcels = rows.toList()), camLy).hamlet
        // Địa chỉ chung đổi: mọi dòng đổi theo
        assertEquals("Trung Tâm", with(LandParcel(), row("10", trungTam), row("11", trungTam)))
        // chỉ dòng đầu có dữ liệu quyết định; dòng sau khác thôn thì thôi
        assertEquals("Trung Tâm", with(LandParcel(), row("10", trungTam), row("11", tamKieu)))
        assertEquals("Tam Kiệu", with(LandParcel(), row("10", tamKieu), row("11", trungTam)))
        // bỏ dòng đầu: dòng kế thành dòng đầu
        assertEquals("Trung Tâm", with(row("11", trungTam)))
        assertEquals("Tam Kiệu", with(row("10", "Xứ đồng Cửa, $trungTam")))
        assertEquals("Tam Kiệu", with())
        // ô một thửa không dùng ở mẫu nhiều thửa
        assertEquals("Tam Kiệu", r.edited(r.form.copy(parcel = LandParcel(address = trungTam)), camLy).hamlet)
        // đơn chưa có dòng nào: dòng dán từ bảng mang địa chỉ chung
        val empty = r.copy(form = r.form.copy(parcels = emptyList()))
        assertEquals("Trung Tâm", empty.edited(empty.form.copy(parcels = listOf(row("10", trungTam))), camLy).hamlet)
        // đổi mẫu: theo địa chỉ thửa của mẫu mới
        val mixed = r.copy(form = r.form.copy(parcel = row("5", trungTam)))
        assertEquals("Trung Tâm", mixed.edited(mixed.form.copy(template = LandFormTemplate.FARM_SINGLE), camLy).hamlet)
    }

    @Test fun pickedHamletStaysUntilParcelAddressChanges() {
        // thôn tự chọn khác địa chỉ thửa (địa chỉ thửa đã sửa riêng): sửa ô khác không kéo thôn về
        val r = LandFormRecord(LandForm(address = trungTam, parcel = LandParcel(address = tamKieu)), camLy, "Trung Tâm")
        val f = r.form
        for (next in listOf(f.copy(fullName = "Nguyễn Văn Mẫu"), f.copy(address = tamKieu), f.copy(parcel = f.parcel.copy(number = "10"))))
            assertEquals("Trung Tâm", r.edited(next, camLy).hamlet)
        assertEquals("Tam Kiệu", r.edited(f.copy(parcel = f.parcel.copy(address = trungTam)), camLy)
            .edited(f.copy(parcel = f.parcel.copy(address = tamKieu)), camLy).hamlet)
    }

    @Test fun manifestRoundTripKeepsForm() {
        val loc = LandLocality(name = "Cẩm Lý", province = "Tỉnh Bắc Ninh", communeCode = "07519", hamlets = listOf("An Đức"))
        val form = LandForm(template = LandFormTemplate.FARM_MULTI, fullName = "Nguyễn Văn Mẫu",
            parcels = listOf(LandParcel(number = "10", sheet = "7", area = "300,5", landUse = "LUC")), day = 11, month = 11, year = 2026)
        val batch = Batch(name = "14.11.26", kind = "landForm", schemaVersion = 10,
            cases = listOf(CaseRecord(form = LandFormRecord(form, loc, "An Đức", "SIG.png"))))
        val text = ManifestCodec.encode(batch)
        assertTrue(text.contains("\"template\" : \"nnN\""))
        assertTrue(text.contains("\"kind\" : \"landForm\""))
        assertEquals(batch.cases[0].form, ManifestCodec.decode(text).cases[0].form)
    }

    @Test fun quickEntryParsesPastedRows() {
        val rows = ParcelQuickEntry.parse("STT\tSố tờ\tSố thửa\tXứ đồng\tDiện tích\n1\t7\t10\tĐồng Cửa\t300.5\n2\t7\t11\tĐồng Cửa\t250\nTổng\t\t\t\t550,5")
        assertEquals(listOf("7" to "10", "7" to "11"), rows.map { it.sheet to it.number })
        assertEquals(listOf("300,5", "250"), rows.map { it.area })
        val typed = ParcelQuickEntry.parse("1. 7 12 773,4\n2) 7 13 520 m2\n7 14")
        assertEquals(listOf("12", "13", "14"), typed.map { it.number })
        assertEquals("520", typed[1].area)
        assertTrue(typed[2].unsure)
        assertEquals(listOf("10", "11"), ParcelQuickEntry.parse("1 7 10 300\n2 7 11 250").map { it.number })
    }

    @Test fun citizenCardQr() {
        val info = CitizenCardQr.parse("001099000001|123456789|Nguyễn  Văn Mẫu|01011990|Nam|Thôn An Đức, Cẩm Lý|01012021")!!
        assertEquals("001099000001", info.number)
        assertEquals("Nguyễn Văn Mẫu", info.fullName)
        assertEquals("01/01/1990", info.birthDate)
        assertNull(CitizenCardQr.parse("https://192.168.1.9:8510/?pin=1234"))
        assertNull(CitizenCardQr.parse("12345|x|Tên"))
    }

    @Test fun landUseCatalogReadsCoreCodes() {
        val json = java.io.File("../../../Packages/SmartDocCore/Sources/SmartDocCore/Resources/LandForms/land-classification-codes.json").readText()
        val (farm, residential) = LandUseCatalog.groups(json)
        assertEquals(listOf("ONT"), residential.map { it.code })
        assertTrue(farm.map { it.code }.containsAll(listOf("LUC", "CLN", "HNK")))
        assertEquals("CHN", farm.first().code)
    }
}
