import Foundation
import Testing
@testable import SmartDocCore

/// Mô hình Đơn đăng ký đất đai: bảng thay ô, tên file, mã hồ sơ, địa bàn, danh mục mã loại đất.
@Suite struct LandFormTests {
    // MARK: Mẫu

    @Test func templatesKeepThePythonCodesAndShipInTheBundle() throws {
        #expect(LandFormTemplate.allCases.map(\.rawValue) == ["dat_o", "nn1", "nnN"])
        #expect(LandFormTemplate.allCases.map(\.title) == ["Đất ở", "Nông nghiệp 1 thửa", "Nông nghiệp nhiều thửa"])
        #expect(LandFormTemplate.allCases.map(\.resourceName) == ["dat-o", "nn-1-thua", "nn-nhieu-thua"])
        #expect(LandFormTemplate.allCases.map(\.hasParcelTable) == [false, false, true])
        #expect(LandFormTemplate.allCases.map(\.id) == ["dat_o", "nn1", "nnN"])
        for template in LandFormTemplate.allCases {
            let archive = try DocxArchive(data: try template.templateData())
            let body = try #require(archive.text("word/document.xml"))
            #expect(body.contains("{{HO_TEN}}"))
            #expect(body.contains("{{TABLE_DANH_SACH}}") == template.hasParcelTable)
            #expect(body.contains("{{SO_THUA}}") == !template.hasParcelTable)
        }
    }

    @Test func newFormStartsWithTheCardAsFirstPaperAndTheGivenDate() throws {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = try #require(TimeZone(identifier: "Asia/Ho_Chi_Minh"))
        let date = try #require(calendar.date(from: DateComponents(year: 2026, month: 11, day: 11, hour: 0, minute: 30)))
        let form = LandForm(template: .farmSingle, date: date, calendar: calendar)
        #expect(form.template == .farmSingle)
        #expect(form.attachments == ["CCCD", "", ""])
        #expect(form.day == 11 && form.month == 11 && form.year == 2026)
        #expect(form.fullName.isEmpty && form.recipient.isEmpty && form.place.isEmpty && form.since.isEmpty)
        #expect(form.parcel.isBlank && form.parcels.isEmpty)
        #expect(LandForm().template == .residential)
    }

    // MARK: Chữ

    @Test func tidyNormalisesWhatPeopleTypeOrPaste() {
        #expect(LandForm.tidy("  Nguyễn   Văn\tMẫu \n") == "Nguyễn Văn Mẫu")
        #expect(LandForm.tidy("") == "")
        #expect(LandForm.tidy(" \t\n ") == "")
        // Dấu tách rời (gõ trên máy khác, chép từ PDF) về dạng dựng sẵn.
        let decomposed = "Nguyễn Văn Mẫu".decomposedStringWithCanonicalMapping
        #expect(decomposed.unicodeScalars.count > "Nguyễn Văn Mẫu".unicodeScalars.count)
        #expect(Array(LandForm.tidy(decomposed).unicodeScalars) == Array("Nguyễn Văn Mẫu".unicodeScalars))
        // Ký tự điều khiển và ký tự XML không nhận thành dấu cách; dấu cách không ngắt cũng gộp.
        #expect(LandForm.tidy("A\u{0}B\u{1F}C\u{7F}D\u{FFFE}E\u{FFFF}F\u{A0}G\u{3000}H\u{85}I") == "A B C D E F G H I")
        #expect(LandForm.tidy("An\r\nĐức") == "An Đức")
        #expect(LandForm.tidy("250,5 m²") == "250,5 m²")
    }

    @Test func landCodesAreUppercasedAndJoinedLikeOnTheCertificate() {
        #expect(LandForm.landCode("ont") == "ONT")
        #expect(LandForm.landCode("odt + cln") == "ODT+CLN")
        #expect(LandForm.landCode("  Odt+cln +  luc ") == "ODT+CLN+LUC")
        #expect(LandForm.landCode("ONT+CLN") == "ONT+CLN")
        #expect(LandForm.landCode("") == "")
        // Không phải mã thì giữ nguyên chữ người gõ.
        #expect(LandForm.landCode("Đất ở + vườn") == "Đất ở + vườn")
        #expect(LandForm.landCode("đất  ở") == "đất ở")
        #expect(LandForm.landCode("a") == "a")
        #expect(LandForm.landCode("abcde") == "abcde")
        #expect(LandForm.landCode("ont+") == "ont+")
        #expect(LandForm.landCode("ont + 12") == "ont + 12")
        #expect(LandForm.landCode("ơn") == "ơn")
    }

    // MARK: Bảng thay ô

    @Test func placeholdersOfAFilledSingleParcelForm() {
        for template in [LandFormTemplate.residential, .farmSingle] {
            let values = LandFormSample.form(template).placeholders()
            #expect(values == [
                "{{HO_TEN}}": "NGUYỄN VĂN MẪU", "{{SO_CCCD}}": "001099000001", "{{DIA_CHI_CHU}}": LandFormSample.address,
                "{{DIEN_THOAI}}": "0900.000.000", "{{EMAIL}}": LandForm.contactBlank, "{{DIA_DANH}}": "Cẩm Lý",
                "{{NGAY}}": "11", "{{THANG}}": "11", "{{NAM}}": "2026",
                "{{SO_THUA}}": "123", "{{SO_TO}}": "45", "{{DIA_CHI_THUA}}": LandFormSample.address, "{{DIEN_TICH}}": "250,5",
                "{{LOAI_DAT}}": template == .residential ? "ONT" : "ONT+CLN", "{{THOI_DIEM}}": "1993", "{{THOI_HAN}}": "Lâu dài", "{{NGUON_GOC}}": "Nhận chuyển nhượng",
            ])
        }
    }

    @Test func placeholdersOfAFilledMultiParcelForm() {
        var form = LandFormSample.form(.farmMulti)
        // Ô của mẫu một thửa không vào bảng thay của mẫu nhiều thửa, dù còn chữ từ lúc đổi mẫu.
        form.parcel = LandParcel(number: "9", sheet: "9")
        form.parcels.insert(LandParcel(), at: 2)
        #expect(form.placeholders() == [
            "{{HO_TEN}}": "NGUYỄN VĂN MẪU", "{{SO_CCCD}}": "001099000001", "{{DIA_CHI_CHU}}": LandFormSample.address,
            "{{DIEN_THOAI}}": "0900.000.000", "{{EMAIL}}": LandForm.contactBlank, "{{DIA_DANH}}": "Cẩm Lý",
            "{{NGAY}}": "11", "{{THANG}}": "11", "{{NAM}}": "2026", "{{SO_LUONG_THUA}}": "5",
        ])
    }

    @Test func blankFieldsBecomeDots() {
        // Mỗi dòng có ô trống vừa một dòng chữ 13 pt của mẫu (đo bằng bản in ở DocxRendererTests): ô dài sau nhãn "e) Nguồn
        // gốc sử dụng đất (9): ", số CCCD sau nhãn dài của nó, điện thoại và hộp thư chung một dòng, hai ô hẹp một dòng ở
        // diện tích và mục đích + thời điểm; dòng chấm sau "(2)".
        let dots = { (count: Int) in String(repeating: "…", count: count) }
        #expect(LandForm.longBlank == dots(20) && LandForm.shortBlank == dots(8) && LandForm.idBlank == dots(15))
        #expect(LandForm.contactBlank == dots(5) && LandForm.narrowBlank == dots(3))
        #expect(LandForm.dotLine.count == 120 && LandForm.dotLine.allSatisfy { $0 == "." })
        let long = LandForm.longBlank, short = LandForm.shortBlank, id = LandForm.idBlank, contact = LandForm.contactBlank
        let narrow = LandForm.narrowBlank
        let single = LandFormSample.blank(.residential).placeholders()
        #expect(single == [
            "{{HO_TEN}}": long, "{{SO_CCCD}}": id, "{{DIA_CHI_CHU}}": long, "{{DIEN_THOAI}}": contact, "{{EMAIL}}": contact,
            "{{DIA_DANH}}": short, "{{NGAY}}": "11", "{{THANG}}": "11", "{{NAM}}": "2026",
            "{{SO_THUA}}": short, "{{SO_TO}}": short, "{{DIA_CHI_THUA}}": long, "{{DIEN_TICH}}": narrow, "{{LOAI_DAT}}": "ONT",
            "{{THOI_DIEM}}": narrow, "{{THOI_HAN}}": short, "{{NGUON_GOC}}": long,
        ])
        var multi = LandFormSample.blank(.farmMulti)
        multi.parcels = [LandParcel(), LandParcel(address: "  ")]
        #expect(multi.placeholders() == [
            "{{HO_TEN}}": long, "{{SO_CCCD}}": id, "{{DIA_CHI_CHU}}": long, "{{DIEN_THOAI}}": contact, "{{EMAIL}}": contact,
            "{{DIA_DANH}}": short, "{{NGAY}}": "11", "{{THANG}}": "11", "{{NAM}}": "2026", "{{SO_LUONG_THUA}}": short,
        ])
    }

    @Test func dayAndMonthBelowTenGetALeadingZeroLikeAnAdministrativeDate() {
        // Ngày nhỏ hơn 10 và tháng 1, 2 ghi thêm số 0 phía trước; tháng 3 trở đi không.
        var form = LandFormSample.blank(.residential)
        for (day, month, expected) in [(5, 2, ("05", "02")), (9, 1, ("09", "01")), (10, 3, ("10", "3")), (1, 12, ("01", "12")),
                                       (31, 9, ("31", "9"))] {
            form.day = day
            form.month = month
            let values = form.placeholders()
            #expect(values["{{NGAY}}"] == expected.0 && values["{{THANG}}"] == expected.1, "\(day)/\(month)")
        }
    }

    @Test func placeholdersTidyTextAndUppercaseTheName() {
        var form = LandFormSample.blank(.farmSingle)
        form.fullName = "  nguyễn   thị\tmẫu "
        form.place = " Cẩm  Lý "
        form.parcel.landUse = "luc + cln"
        form.parcel.area = " 1.250,5 "
        form.since = "15/10/1993"
        let values = form.placeholders()
        #expect(values["{{HO_TEN}}"] == "NGUYỄN THỊ MẪU")
        #expect(values["{{DIA_DANH}}"] == "Cẩm Lý")
        #expect(values["{{LOAI_DAT}}"] == "LUC+CLN")
        #expect(values["{{DIEN_TICH}}"] == "1.250,5")
        #expect(values["{{THOI_DIEM}}"] == "15/10/1993")
        #expect(values.keys.allSatisfy { $0.hasPrefix("{{") && $0.hasSuffix("}}") })
    }

    @Test func filledParcelsSkipBlankRows() {
        var form = LandFormSample.blank(.farmMulti)
        let kept = LandParcel(term: "50 năm")
        form.parcels = [LandParcel(), kept, LandParcel(number: " \t "), LandParcel(number: "3")]
        #expect(form.filledParcels.map(\.id) == [kept.id, form.parcels[3].id])
        #expect(LandParcel().isBlank)
        #expect(!LandParcel(origin: "x").isBlank)
    }

    // MARK: Tên file, mã hồ sơ

    @Test func fileStemFollowsTheNameSheetAndParcel() {
        #expect(LandFormSample.form(.residential).fileStem == "Don_Nguyễn_Văn_Mẫu_To45_Thua123")
        #expect(LandFormSample.form(.farmSingle).fileStem == "Don_Nguyễn_Văn_Mẫu_To45_Thua123")
        #expect(LandFormSample.form(.farmMulti).fileStem == "Don_Nguyễn_Văn_Mẫu_5_thua")
        #expect(LandFormSample.blank(.residential).fileStem == "Don_dang_ky")
        #expect(LandFormSample.blank(.farmMulti).fileStem == "Don_dang_ky_0_thua")

        var form = LandFormSample.form(.residential)
        form.parcel.sheet = " "
        #expect(form.fileStem == "Don_Nguyễn_Văn_Mẫu")
        form.parcel.sheet = "5/2"
        form.parcel.number = "12 a"
        #expect(form.fileStem == "Don_Nguyễn_Văn_Mẫu_To5_2_Thua12_a")
        // Ký tự Windows cấm trong tên file thành "_", một dãy liền chỉ một dấu.
        form.fullName = "  A/B\\C:*?\"<>|D   E "
        #expect(form.fileStem == "Don_A_B_C_D_E_To5_2_Thua12_a")
        form.fullName = "///"
        #expect(form.fileStem == "Don___To5_2_Thua12_a")
    }

    @Test func caseCodeJoinsCommuneSheetAndParcel() {
        #expect(LandFormSample.form(.residential).caseCode(communeCode: "07519") == "CHUACOGIAY_07519_45_123")
        #expect(LandFormSample.form(.farmSingle).caseCode(communeCode: " 07519 ") == "CHUACOGIAY_07519_45_123")
        // Mẫu nhiều thửa: thửa đầu không trống.
        var multi = LandFormSample.form(.farmMulti)
        #expect(multi.caseCode(communeCode: "07519") == "CHUACOGIAY_07519_7_10")
        multi.parcels.insert(LandParcel(), at: 0)
        #expect(multi.caseCode(communeCode: "07519") == "CHUACOGIAY_07519_7_10")
        multi.parcels.insert(LandParcel(address: "chưa có số"), at: 0)
        #expect(multi.caseCode(communeCode: "07519") == nil)

        var form = LandFormSample.form(.residential)
        form.parcel.sheet = "23a"
        form.parcel.number = "67B"
        #expect(form.caseCode(communeCode: "07519") == "CHUACOGIAY_07519_23a_67B")
        form.parcel.sheet = "12345"
        #expect(form.caseCode(communeCode: "07519") == "CHUACOGIAY_07519_12345_67B")
    }

    @Test func caseCodeRefusesWhatLaterStepsCannotRead() {
        let form = LandFormSample.form(.residential)
        // Thiếu hay sai mã xã.
        for commune in ["", "  ", "7519", "075190", "0751a", "07 519"] { #expect(form.caseCode(communeCode: commune) == nil, "\(commune)") }
        // Thiếu tờ, thiếu thửa.
        var missing = form
        missing.parcel.sheet = ""
        #expect(missing.caseCode(communeCode: "07519") == nil)
        missing = form
        missing.parcel.number = "  "
        #expect(missing.caseCode(communeCode: "07519") == nil)
        #expect(LandFormSample.blank(.farmMulti).caseCode(communeCode: "07519") == nil)
        // Tờ / thửa không phải số gọn.
        for bad in ["5.", "23/1", "123456", "23ab", "a23", "2 3", "-5", "٢٣"] {
            var sheet = form
            sheet.parcel.sheet = bad
            #expect(sheet.caseCode(communeCode: "07519") == nil, "tờ \(bad)")
            var number = form
            number.parcel.number = bad
            #expect(number.caseCode(communeCode: "07519") == nil, "thửa \(bad)")
        }
    }

    @Test func bracesAreFoundInEveryField() {
        #expect(!LandFormSample.form(.residential).containsBraces)
        #expect(!LandFormSample.form(.farmMulti).containsBraces)
        let edits: [(String, (inout LandForm) -> Void)] = [
            ("họ tên", { $0.fullName = "a {{ b" }), ("số", { $0.idNumber = "}}" }), ("địa chỉ", { $0.address = "{{X}}" }),
            ("điện thoại", { $0.phone = "0{{" }), ("hộp thư", { $0.email = "a}}b" }), ("giấy tờ", { $0.attachments = ["", "{{"] }),
            ("thời điểm", { $0.since = "{{" }), ("kính gửi", { $0.recipient = "}}" }), ("địa danh", { $0.place = "{{" }),
            ("thửa", { $0.parcel.number = "{{" }), ("tờ", { $0.parcel.sheet = "{{" }), ("địa chỉ thửa", { $0.parcel.address = "{{" }),
            ("diện tích", { $0.parcel.area = "{{" }), ("loại đất", { $0.parcel.landUse = "{{" }), ("thời hạn", { $0.parcel.term = "{{" }),
            ("nguồn gốc", { $0.parcel.origin = "}}" }),
            ("bảng thửa", { $0.parcels = [LandParcel(), LandParcel(term: "{{")] }),
        ]
        for (label, edit) in edits {
            var form = LandFormSample.form(.residential)
            edit(&form)
            #expect(form.containsBraces, "\(label)")
        }
        var single = LandFormSample.form(.residential)
        single.fullName = "{a} }b{ { {"
        #expect(!single.containsBraces)
    }

    // MARK: Lưu và đọc lại

    @Test func formsSurviveARoundTripAndOlderSavedData() throws {
        let form = LandFormSample.form(.farmMulti)
        let again = try JSONDecoder().decode(LandForm.self, from: try JSONEncoder().encode(form))
        #expect(again == form)

        // Dữ liệu lưu từ bản có ít ô hơn vẫn mở được; ô thiếu lấy giá trị của đơn mới.
        let partial = try JSONDecoder().decode(LandForm.self, from: Data(#"{"template":"nn1","fullName":"Nguyễn Văn Mẫu","day":3}"#.utf8))
        #expect(partial.template == .farmSingle)
        #expect(partial.fullName == "Nguyễn Văn Mẫu")
        #expect(partial.attachments == ["CCCD", "", ""])
        #expect(partial.day == 3 && partial.month >= 1 && partial.year >= 2026)
        let empty = try JSONDecoder().decode(LandForm.self, from: Data("{}".utf8))
        #expect(empty.template == .residential && empty.parcels.isEmpty)
        let parcel = try JSONDecoder().decode(LandParcel.self, from: Data(#"{"number":"12"}"#.utf8))
        #expect(parcel.number == "12" && parcel.sheet.isEmpty)
        #expect(throws: (any Error).self) { _ = try JSONDecoder().decode(LandForm.self, from: Data(#"{"template":"mau_la"}"#.utf8)) }

        let locality = LandLocality(level: .ward, name: "Việt Yên", province: "Tỉnh Bắc Ninh", communeCode: "07519", hamlets: ["1", "2"])
        let sameLocality = try JSONDecoder().decode(LandLocality.self, from: try JSONEncoder().encode(locality))
        #expect(sameLocality == locality)
        let bare = try JSONDecoder().decode(LandLocality.self, from: Data(#"{"name":"Cẩm Lý"}"#.utf8))
        #expect(bare.level == .commune && bare.name == "Cẩm Lý" && bare.hamlets.isEmpty && bare.communeCode.isEmpty)
    }

    // MARK: Địa bàn

    @Test func communeGivesRecipientPlaceAndAddresses() {
        let commune = LandLocality(level: .commune, name: " Cẩm  Lý ", province: "Tỉnh Bắc Ninh", communeCode: "07519",
                                   hamlets: ["An Đức", "Đồng Tâm"])
        #expect(commune.title == "Xã Cẩm Lý")
        #expect(commune.recipient == "Ủy ban nhân dân xã Cẩm Lý")
        #expect(commune.place == "Cẩm Lý")
        #expect(commune.hamletPrefix == "Thôn")
        #expect(commune.address(hamlet: "An Đức") == LandFormSample.address)
        #expect(commune.addresses == ["Thôn An Đức, Xã Cẩm Lý, Tỉnh Bắc Ninh", "Thôn Đồng Tâm, Xã Cẩm Lý, Tỉnh Bắc Ninh"])
        #expect(LandLocality.Level.allCases.map(\.rawValue) == ["Xã", "Phường", "Đặc khu"])
    }

    @Test func wardAndSpecialZone() {
        let ward = LandLocality(level: .ward, name: "Việt Yên", province: "Tỉnh Bắc Ninh", hamlets: ["3"])
        #expect(ward.title == "Phường Việt Yên")
        #expect(ward.recipient == "Ủy ban nhân dân phường Việt Yên")
        #expect(ward.hamletPrefix == "Tổ dân phố")
        #expect(ward.addresses == ["Tổ dân phố 3, Phường Việt Yên, Tỉnh Bắc Ninh"])

        let zone = LandLocality(level: .special, name: "Mẫu Đảo", province: "Thành phố Mẫu")
        #expect(zone.title == "Đặc khu Mẫu Đảo")
        #expect(zone.recipient == "Ủy ban nhân dân đặc khu Mẫu Đảo")
        #expect(zone.hamletPrefix == "Thôn")
        #expect(zone.address(hamlet: "Bãi Trước") == "Thôn Bãi Trước, Đặc khu Mẫu Đảo, Thành phố Mẫu")
    }

    @Test func hamletTypedWithItsOwnPrefixIsNotPrefixedAgain() {
        let commune = LandLocality(level: .commune, name: "Cẩm Lý", province: "Tỉnh Bắc Ninh")
        let ward = LandLocality(level: .ward, name: "Việt Yên", province: "Tỉnh Bắc Ninh")
        for typed in ["TDP 3", "TDP3", "tdp.3", "Thôn An Đức", "thôn An Đức", "THÔN AN ĐỨC", "Tổ dân phố 3", "Khu phố 2", "Xóm Chùa",
                      "Tổ 5", "Khu 2", "Bản Mẫu", "Ấp 3"] {
            #expect(commune.address(hamlet: typed) == "\(typed), Xã Cẩm Lý, Tỉnh Bắc Ninh", "\(typed)")
            #expect(ward.address(hamlet: typed) == "\(typed), Phường Việt Yên, Tỉnh Bắc Ninh", "\(typed)")
        }
        // Tên chỉ bắt đầu giống một tiền tố thì vẫn là tên.
        #expect(commune.address(hamlet: "Khuê Mẫu") == "Thôn Khuê Mẫu, Xã Cẩm Lý, Tỉnh Bắc Ninh")
        #expect(commune.address(hamlet: "Thônh") == "Thôn Thônh, Xã Cẩm Lý, Tỉnh Bắc Ninh")
        #expect(ward.address(hamlet: "Tổng Mẫu") == "Tổ dân phố Tổng Mẫu, Phường Việt Yên, Tỉnh Bắc Ninh")
        #expect(commune.address(hamlet: "  An   Đức ") == LandFormSample.address)
    }

    @Test func emptyPartsOfAnAddressAreLeftOut() {
        var locality = LandLocality(level: .commune, name: "Cẩm Lý", province: "Tỉnh Bắc Ninh", hamlets: ["An Đức", " ", "Đồng Tâm"])
        #expect(locality.address(hamlet: "") == "Xã Cẩm Lý, Tỉnh Bắc Ninh")
        // Mỗi thôn một địa chỉ, cùng thứ tự và số lượng, để ghép lại với danh sách thôn.
        #expect(locality.addresses.count == 3)
        #expect(locality.addresses[1] == "Xã Cẩm Lý, Tỉnh Bắc Ninh")
        locality.province = " "
        #expect(locality.address(hamlet: "An Đức") == "Thôn An Đức, Xã Cẩm Lý")
        locality.name = ""
        #expect(locality.title == "" && locality.recipient == "" && locality.place == "")
        #expect(locality.address(hamlet: "An Đức") == "Thôn An Đức")
        #expect(locality.address(hamlet: "") == "")
    }

    // MARK: Danh mục

    @Test func farmFormsOfferEveryFarmlandCodeInFileOrder() {
        let codes = LandUseCatalog.codes(for: .farmSingle)
        #expect(codes.map(\.code) == ["CHN", "LUA", "LUC", "LUK", "HNK", "CLN", "LNP", "RDD", "RPH", "RSX", "NTS", "CNT", "LMU", "NKH"])
        #expect(codes.first { $0.code == "LUC" }?.name == "Đất chuyên trồng lúa")
        #expect(codes.first { $0.code == "CLN" }?.name == "Đất trồng cây lâu năm")
        #expect(!codes.contains { $0.code == "ONT" || $0.code == "ODT" })
        #expect(LandUseCatalog.codes(for: .farmMulti) == codes)
        #expect(Set(codes.map(\.id)).count == codes.count)
    }

    @Test func residentialFormOffersOnlyRuralHomeLand() {
        // Người dùng 12/11/2026: "đơn đất ở thì loại đất chỉ là ONT thôi". Không ODT, không mã nông nghiệp, không mã ghép.
        #expect(LandUseCatalog.codes(for: .residential) == [LandUseCode(code: "ONT", name: "Đất ở tại nông thôn")])
        #expect(LandFormTemplate.residential.fixedLandCode == "ONT")
        #expect(LandFormTemplate.farmSingle.fixedLandCode == nil && LandFormTemplate.farmMulti.fixedLandCode == nil)
    }

    @Test func residentialFormPrintsONTWhateverTheFieldHolds() {
        // Đơn làm trước khi có luật (đổi từ mẫu nông nghiệp còn "CLN", đơn ba-nin nhập vào ghi "ONT+CLN") vẫn in ONT.
        for typed in ["CLN", "ONT+CLN", "odt", "", "ONT"] {
            var form = LandFormSample.form(.residential)
            form.parcel.landUse = typed
            #expect(form.placeholders()["{{LOAI_DAT}}"] == "ONT", "\(typed)")
        }
        var farm = LandFormSample.form(.farmSingle)
        farm.parcel.landUse = "cln"
        #expect(farm.placeholders()["{{LOAI_DAT}}"] == "CLN")
    }

    @Test func codeTableIsReadInTheOrderOfTheFile() {
        // Khóa cố ý không theo ABC, không theo số: thứ tự phải là thứ tự ghi trong file.
        let json = #"""
        {"landClassificationCodes": {"A": {"categories": {
          "II": {"code": "PNN", "items": {"9": {"code": "ODT", "name": "Đô thị"}, "x": {"code": "TSC", "name": "Trụ sở"},
                                          "1": {"code": "OTC", "name": "Đất ở", "subitems": {"b": {"code": "ONT", "name": "Nông thôn"}}}}},
          "I": {"code": "NNP", "items": {
            "z": {"code": "ZZZ", "name": "Cuối bảng chữ cái", "subitems": {"k": {"code": "KKK", "name": "Con \"k\" đầu"},
                                                                          "a": {"code": "AAA", "name": "Con a"}}},
            "m": {"name": "Thiếu mã"},
            "a": {"code": "BBB", "name": "Đầu bảng chữ cái", "note": 12.5, "flags": [true, false, null]}}}
        }}}}
        """#
        let groups = LandUseCatalog.groups(json: Data(json.utf8))
        #expect(groups.farm.map(\.code) == ["ZZZ", "KKK", "AAA", "BBB"])
        #expect(groups.farm[1].name == "Con \"k\" đầu")
        #expect(groups.residential.map(\.code) == ["ONT"])
    }

    @Test func brokenCodeTableGivesNoSuggestions() {
        for text in ["", "không phải JSON", "{", #"{"landClassificationCodes": []}"#, #"{"landClassificationCodes": {"A": {}}}"#,
                     #"{"landClassificationCodes": {"A": {"categories": {"I": {"code": "NNP", "items": {"1": {"code": "LUC", "name": "x"}}}}}} rác"#] {
            let groups = LandUseCatalog.groups(json: Data(text.utf8))
            #expect(groups.farm.isEmpty && groups.residential.isEmpty, "\(text)")
        }
    }

    @Test func termAndOriginSuggestions() {
        #expect(LandUseCatalog.terms == ["Lâu dài", "50 năm"])
        let origins = LandUseCatalog.origins
        #expect(origins.count == 13 && Set(origins).count == 13)
        #expect(origins[0] == "Công nhận QSDĐ như giao đất không thu tiền sử dụng đất")
        #expect(origins[4] == "Nhà nước giao đất không thu tiền sử dụng đất")
        #expect(origins[6] == "Nhà nước giao đất để quản lý")
        #expect(origins[12] == "Nhận thừa kế đất được Công nhận QSDĐ như giao đất không thu tiền sử dụng đất")
    }

    // MARK: Lỗi

    @Test func errorsSayWhatToDo() {
        #expect(LandFormError.missingTemplate("dat-o.docx").errorDescription?.contains("dat-o.docx") == true)
        #expect(LandFormError.brokenTemplate("nn-1-thua.docx").errorDescription?.contains("nn-1-thua.docx") == true)
        #expect(LandFormError.leftoverPlaceholders(["{{A}}", "{{B}}"]).errorDescription?.contains("{{A}}, {{B}}") == true)
        #expect(LandFormError.bracesInInput.errorDescription?.contains("{{") == true)
        #expect(LandFormError.brokenImage("chữ ký").errorDescription?.contains("chữ ký") == true)
        let all: [LandFormError] = [.missingTemplate("a"), .brokenTemplate("a"), .leftoverPlaceholders(["a"]), .bracesInInput, .brokenImage("a")]
        for error in all { #expect(error.errorDescription?.contains(" — ") == true) }
    }
}
