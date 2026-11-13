import Foundation
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Bảng nhiều thửa nhập bằng bàn phím: dòng mẫu, lưới một thửa một dòng, Enter sang dòng kế, gõ nhanh, cộng diện tích.
/// Chỉ thử phần logic của bản nháp (không cần kho): nhịp ghi đặt rất dài nên không lần ghi nào chạy.
@MainActor
@Suite(.serialized)
struct AppLandFormParcelTests {
    private static let base = LandFormBed.address

    /// Bản nháp của một đơn nhiều thửa chưa có thửa nào, dòng mẫu đã gõ.
    private func emptyTable(defaults: Bool = true) -> LandFormDraft {
        LandFormBed.freshSettings()
        LandFormDrafts.saveDelay = .seconds(3600)
        var record = CaseRecord()
        record.form = LandFormRecord(form: LandForm(template: .farmMulti), locality: LandFormBed.locality)
        let draft = LandFormDraft(batchID: UUID(), record: record)
        if defaults {
            draft.setDefault(\.address, to: Self.base)
            draft.setDefault(\.landUse, to: "LUC")
            draft.setDefault(\.term, to: "50 năm")
            draft.setDefault(\.origin, to: "Nhà nước giao đất không thu tiền sử dụng đất")
        }
        return draft
    }

    private func table(_ parcels: [LandParcel]) -> LandFormDraft {
        LandFormBed.freshSettings()
        LandFormDrafts.saveDelay = .seconds(3600)
        var form = LandForm(template: .farmMulti)
        form.parcels = parcels
        var record = CaseRecord()
        record.form = LandFormRecord(form: form, locality: LandFormBed.locality, hamlet: "Đồng Mẫu")
        return LandFormDraft(batchID: UUID(), record: record)
    }

    /// Dòng thứ `index` của lưới; thiếu dòng thì ca dừng ở đây thay vì làm sập cả tiến trình test.
    private func line(_ draft: LandFormDraft, _ index: Int) throws -> LandParcel {
        try #require(draft.rows.indices.contains(index) ? draft.rows[index] : nil, "lưới không có dòng \(index + 1)")
    }

    /// Gõ một dòng như người dùng: từng ô, Enter ở ô cuối. Dòng gõ là dòng ngay sau thửa cuối (bảng mới có sẵn nhiều
    /// dòng trống).
    @discardableResult
    private func type(_ draft: LandFormDraft, sheet: String, number: String, area: String) throws -> ParcelCell {
        let row = try line(draft, draft.rows.lastIndex { !$0.isBlank }.map { $0 + 1 } ?? 0).id
        if !sheet.isEmpty { draft.setCell(row, .sheet, to: sheet) }
        draft.setCell(row, .number, to: number)
        draft.setCell(row, .area, to: area)
        return draft.submit(ParcelCell(row: row, column: .area))
    }

    @Test func choosingAHamletFillsTheAddressesAndChangingItCarriesThemAlong() throws {
        LandFormBed.freshSettings()
        LandFormDrafts.saveDelay = .seconds(3600)
        let dong = "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"
        let bai = "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"
        var record = CaseRecord()
        record.form = LandFormRecord(form: LandForm(template: .residential), locality: LandFormBed.locality)
        let single = LandFormDraft(batchID: UUID(), record: record)

        // Mẫu một thửa: chọn thôn thì ô Địa chỉ của người kê khai và địa chỉ thửa còn trống điền theo thôn.
        single.chooseHamlet("Đồng Mẫu")
        #expect(single.record.form.address == dong)
        #expect(single.record.form.parcel.address == dong)
        // Đổi thôn: ô vẫn là địa chỉ của thôn trước thì đổi theo.
        single.chooseHamlet("Bãi Mẫu")
        #expect(single.record.form.address == bai)
        #expect(single.record.form.parcel.address == bai)
        // Ô đã gõ địa chỉ khác (người ở nơi khác, thửa ghi xứ đồng) thì giữ nguyên.
        let elsewhere = "Số 5 phố Mẫu, Phường Mẫu Giang, Tỉnh Khác"
        let field = "Xứ đồng Cửa Đình, \(bai)"
        single.record.form.address = elsewhere
        single.record.form.parcel.address = field
        single.chooseHamlet("Đồng Mẫu")
        #expect(single.record.form.address == elsewhere)
        #expect(single.record.form.parcel.address == field)
        // Bỏ chọn thôn không xóa địa chỉ; gõ tên thôn từng chữ (địa bàn chưa có danh sách) không điền.
        single.record.form.address = dong
        single.chooseHamlet("")
        #expect(single.record.form.address == dong)
        single.record.form.address = ""
        single.chooseHamlet("Bãi Mẫu", fillsAddress: false)
        #expect(single.record.form.address == "")

        // Mẫu nhiều thửa: dòng mẫu nhận địa chỉ của thôn, các thửa đã gõ theo dòng mẫu khi đổi thôn.
        let multi = emptyTable(defaults: false)
        multi.chooseHamlet("Đồng Mẫu")
        #expect(multi.record.form.address == dong)
        #expect(multi.defaults.address == dong)
        try type(multi, sheet: "7", number: "12", area: "300")
        #expect((try line(multi, 0)).address == dong)
        multi.chooseHamlet("Bãi Mẫu")
        #expect(multi.record.form.address == bai)
        #expect(multi.defaults.address == bai)
        #expect((try line(multi, 0)).address == bai)
    }

    @Test func aTypedRowTakesTheTemplateRowAndABlankRowIsAlwaysReady() throws {
        let draft = emptyTable()
        #expect(draft.rows.count == LandFormParcels.startingRows, "đơn chưa có thửa: bảng có sẵn các dòng trống để gõ")
        let allBlank = draft.rows.allSatisfy { $0.isBlank }
        #expect(allBlank, "dòng chưa gõ gì thì trống hẳn, không in ra đơn")
        let first = (try line(draft, 0)).id
        draft.setCell(first, .sheet, to: "7")
        #expect(draft.rows.count == LandFormParcels.startingRows, "gõ vào bảng không đổi số dòng")
        #expect((try line(draft, 1)).isBlank)
        draft.setCell(first, .number, to: "12")
        draft.setCell(first, .area, to: "300,5")
        let row = (try line(draft, 0))
        #expect(row.sheet == "7")
        #expect(row.number == "12")
        #expect(row.area == "300,5")
        #expect(row.address == Self.base)
        #expect(row.landUse == "LUC")
        #expect(row.term == "50 năm")
        #expect(row.origin == "Nhà nước giao đất không thu tiền sử dụng đất")
        #expect(draft.record.form.filledParcels.count == 1)
        #expect(draft.record.code == "CHUACOGIAY_01234_7_12")
        // Dạng ghi xuống kho không kèm dòng trống.
        #expect(LandFormDraft.stored(draft.record).form.parcels.count == 1)

        // Xóa hết số liệu của một dòng: nó trở lại trống hẳn, không để lại một dòng chỉ có địa chỉ chung.
        for column in [ParcelCell.Column.sheet, .number, .area] { draft.setCell(first, column, to: "") }
        #expect(draft.rows.filter { !$0.isBlank }.isEmpty)
        #expect(draft.rows.count == LandFormParcels.startingRows)
        #expect(draft.record.form.filledParcels.isEmpty)
    }

    @Test func enterGoesToTheNextRowAndAnEmptySheetRepeatsTheOneAbove() throws {
        let draft = emptyTable()
        let first = (try line(draft, 0)).id
        // Enter trên dòng còn trống: ở yên, không sinh dòng.
        #expect(draft.submit(ParcelCell(row: first, column: .sheet)) == ParcelCell(row: first, column: .sheet))
        #expect(draft.rows.count == LandFormParcels.startingRows)

        let next = try type(draft, sheet: "7", number: "12", area: "300,5")
        #expect(draft.rows.count == LandFormParcels.startingRows)
        #expect(next == ParcelCell(row: (try line(draft, 1)).id, column: .sheet), "Enter sang ô Tờ của dòng kế")
        // Dòng kế: ô Tờ còn trống hiện mờ số tờ của dòng trên; bỏ trống rồi gõ tiếp thì dòng đó lấy số tờ ấy.
        #expect(draft.sheetAbove((try line(draft, 1)).id) == "7")
        let third = try type(draft, sheet: "", number: "15", area: "250")
        #expect((try line(draft, 1)).sheet == "7")
        #expect((try line(draft, 1)).number == "15")
        #expect(third.row == (try line(draft, 2)).id)
        // Gõ số tờ khác thì dùng số đó, và dòng sau theo số mới.
        try type(draft, sheet: "9", number: "3", area: "1.120,4")
        #expect((try line(draft, 2)).sheet == "9")
        #expect(draft.sheetAbove((try line(draft, 3)).id) == "9")
        #expect(draft.record.form.filledParcels.count == 3)
        // Dòng đầu không có dòng nào phía trên: không tự điền gì.
        #expect(draft.sheetAbove((try line(draft, 0)).id) == "")
        // Rời dòng (Tab sang dòng khác) cũng chốt dòng như Enter.
        let last = (try line(draft, 3)).id
        draft.setCell(last, .number, to: "21")
        draft.commitRow(last)
        #expect((try line(draft, 3)).sheet == "9")
        // Dòng trống cuối bảng không bị điền số tờ: nó chưa phải một thửa.
        draft.commitRow((try line(draft, 4)).id)
        #expect((try line(draft, 4)).isBlank)
    }

    @Test func theGridIsSheetNumberAreaAndTheAddressIsTheSharedOne() throws {
        // Lưới chỉ có tờ, thửa, diện tích: xứ đồng là phần địa chỉ, không có ô riêng.
        #expect(ParcelCell.Column.allCases == [.sheet, .number, .area])
        let draft = emptyTable()
        try type(draft, sheet: "7", number: "12", area: "300,5")
        let row = (try line(draft, 0)).id
        #expect([draft.text((try line(draft, 0)), .sheet), draft.text((try line(draft, 0)), .number),
                 draft.text((try line(draft, 0)), .area)] == ["7", "12", "300,5"])
        #expect((try line(draft, 0)).address == Self.base)
        #expect(!LandFormParcels.isCustom((try line(draft, 0)), defaults: draft.defaults))

        // Địa chỉ khác (sửa ở phần mở rộng của dòng) là thửa sửa riêng; "Theo dòng mẫu" đưa về địa chỉ chung.
        draft.setField(row, \.address, to: "Khu Đồng Trên, Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
        #expect(LandFormParcels.isCustom((try line(draft, 0)), defaults: draft.defaults))
        draft.followDefaults(row)
        #expect((try line(draft, 0)).address == Self.base)
        #expect(!LandFormParcels.isCustom((try line(draft, 0)), defaults: draft.defaults))

        // Đơn làm từ bản trước có xứ đồng ghép trước địa chỉ chung: lưới không còn ô để thấy, nên thửa đó hiện là sửa riêng.
        draft.setField(row, \.address, to: "Xứ đồng Đồng Cửa, \(Self.base)")
        #expect(LandFormParcels.isCustom((try line(draft, 0)), defaults: draft.defaults))
        // Bỏ hết số liệu của dòng mà còn địa chỉ riêng: dòng vẫn giữ, không mất chữ đã có.
        for column in ParcelCell.Column.allCases { draft.setCell(row, column, to: "") }
        #expect(!(try line(draft, 0)).isBlank)
    }

    @Test func editingTheTemplateRowUpdatesTheRowsThatFollowIt() throws {
        let draft = emptyTable()
        try type(draft, sheet: "7", number: "12", area: "300,5")
        try type(draft, sheet: "7", number: "15", area: "250")
        try type(draft, sheet: "9", number: "3", area: "410")
        // Thửa đầu có địa chỉ kiểu đơn làm từ bản trước (xứ đồng ghép trước địa chỉ chung).
        draft.setField((try line(draft, 0)).id, \.address, to: "Xứ đồng Đồng Cửa, \(Self.base)")
        // Thửa thứ ba sửa riêng loại đất và địa chỉ.
        let odd = (try line(draft, 2)).id
        draft.setField(odd, \.landUse, to: "BHK")
        draft.setField(odd, \.address, to: "Khu Đồng Trên, Thôn Bãi Mẫu")

        // Gõ lại địa chỉ chung từng ký tự (như người dùng): các thửa theo dòng mẫu đổi theo; địa chỉ có xứ đồng của đơn
        // cũ đổi phần địa chỉ chung, giữ xứ đồng.
        let new = "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"
        for end in [4, 9, 20, new.count] { draft.setDefault(\.address, to: String(new.prefix(end))) }
        #expect((try line(draft, 0)).address == "Xứ đồng Đồng Cửa, \(new)")
        #expect((try line(draft, 1)).address == new)
        #expect((try line(draft, 2)).address == "Khu Đồng Trên, Thôn Bãi Mẫu", "địa chỉ sửa riêng được giữ")
        draft.setDefault(\.landUse, to: "CLN")
        #expect(draft.rows.prefix(2).allSatisfy { $0.landUse == "CLN" })
        #expect((try line(draft, 2)).landUse == "BHK", "loại đất sửa riêng được giữ")
        draft.setDefault(\.term, to: "Lâu dài")
        #expect(draft.rows.prefix(3).allSatisfy { $0.term == "Lâu dài" })
        // Dòng trống không bị dòng mẫu làm thành một thửa.
        #expect(draft.rows.last?.isBlank == true)
        #expect(draft.record.form.filledParcels.count == 3)
        // Loại đất, thời hạn, nguồn gốc vừa dùng được nhớ cho đơn sau; địa chỉ thì không.
        let remembered = LandFormMemory.shared.parcelDefaults
        #expect(remembered.landUse == "CLN")
        #expect(remembered.term == "Lâu dài")
        #expect(remembered.address == "")
    }

    @Test func theTemplateRowIsDerivedFromStoredRowsWhenAFormIsOpened() throws {
        let origin = "Nhà nước giao đất không thu tiền sử dụng đất"
        let draft = table([
            LandParcel(number: "10", sheet: "7", address: "Xứ đồng Cửa Đình, \(Self.base)", area: "300,5", landUse: "LUC", term: "50 năm", origin: origin),
            LandParcel(number: "11", sheet: "7", address: Self.base, area: "120", landUse: "LUC", term: "50 năm", origin: origin),
            LandParcel(number: "12", sheet: "8", address: "Khu Đồng Trên, Thôn Bãi Mẫu", area: "90", landUse: "BHK", term: "50 năm", origin: origin),
        ])
        #expect(draft.defaults.address == Self.base)
        #expect(draft.defaults.landUse == "LUC")
        #expect(draft.defaults.term == "50 năm")
        #expect(draft.defaults.origin == origin)
        // Địa chỉ chung không lấy phần xứ đồng của đơn cũ; thửa còn xứ đồng hiện là sửa riêng để người dùng thấy.
        #expect(LandFormParcels.isCustom((try line(draft, 0)), defaults: draft.defaults))
        #expect(!LandFormParcels.isCustom((try line(draft, 1)), defaults: draft.defaults))
        #expect(LandFormParcels.isCustom((try line(draft, 2)), defaults: draft.defaults))
        #expect(!draft.isDirty, "mở đơn không tính là sửa đơn")
        #expect(LandFormParcels.summary(draft.rows) == "3 thửa · 510,5 m²")

        // Đơn chưa có thửa nào: loại đất, thời hạn, nguồn gốc lấy của đơn trước; địa chỉ theo thôn của hồ sơ.
        LandFormMemory.shared.parcelDefaults = LandParcel(landUse: "CLN", term: "50 năm", origin: origin)
        var record = CaseRecord()
        record.form = LandFormRecord(form: LandForm(template: .farmMulti), locality: LandFormBed.locality, hamlet: "Bãi Mẫu")
        let fresh = LandFormDraft(batchID: UUID(), record: record)
        #expect(fresh.defaults.landUse == "CLN")
        #expect(fresh.defaults.address == "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
    }

    @Test func slipRowsAreAppendedOrReplaceTheTableAndTakeTheTemplateRow() throws {
        let draft = emptyTable()
        try type(draft, sheet: "7", number: "12", area: "300,5")
        let slip = [
            ParcelSlipRow(sheet: " 9 ", number: "3", area: "1.120,4"),
            ParcelSlipRow(sheet: "9", number: "8", area: "415"),
            ParcelSlipRow(),
            ParcelSlipRow(sheet: "", number: "21", area: "77", unsure: true),
        ]
        #expect(draft.insert(slip, replacing: false) == 3, "dòng không có gì thì bỏ")
        #expect(draft.record.form.filledParcels.count == 4)
        #expect(draft.rows.last?.isBlank == true)
        let added = (try line(draft, 1))
        #expect(added.sheet == "9")
        #expect(added.address == Self.base, "địa chỉ thửa là địa chỉ chung")
        #expect(added.landUse == "LUC")
        #expect(added.term == "50 năm")
        #expect((try line(draft, 2)).address == Self.base)
        #expect(LandFormParcels.isIncomplete((try line(draft, 3))), "dòng thiếu số tờ vẫn vào bảng và được tô để sửa")
        #expect(!LandFormParcels.isIncomplete((try line(draft, 1))))

        // Cùng dạng với bộ chuyển của lõi (`LandParcel.init(row:defaults:)`).
        let byCore = LandParcel(row: slip[0], defaults: draft.defaults)
        #expect(byCore.address == added.address && byCore.landUse == added.landUse)

        // Thay các dòng đang có.
        #expect(draft.insert(Array(slip.prefix(2)), replacing: true) == 2)
        #expect(draft.record.form.filledParcels.map(\.number) == ["3", "8"])
        #expect(draft.record.form.filledParcels.allSatisfy { $0.address == Self.base })
        // Không có dòng nào dùng được: bảng giữ nguyên.
        #expect(draft.insert([ParcelSlipRow()], replacing: true) == 0)
        #expect(draft.record.form.filledParcels.count == 2)
    }

    /// Đơn chưa có thửa mở ra bảng 10 dòng, gõ nhiều hơn thì bảng dài thêm; đơn đã có ít thửa thì bảng vừa số thửa.
    @Test func aNewTableStartsWithTenRowsAndAStoredOneFitsItsParcels() throws {
        let draft = emptyTable()
        for number in 1...LandFormParcels.startingRows { try type(draft, sheet: "7", number: "\(number)", area: "100") }
        #expect(draft.rows.count == LandFormParcels.startingRows + 1, "đủ 10 thửa thì có thêm dòng trống để gõ tiếp")
        #expect(draft.rows.last?.isBlank == true)
        // Bỏ bớt thửa lúc đang gõ: bảng không co dưới số dòng lúc mở.
        for id in draft.rows.prefix(8).map(\.id) { draft.removeRow(id) }
        #expect(draft.record.form.filledParcels.count == 2)
        #expect(draft.rows.count == LandFormParcels.startingRows)
        #expect(LandFormDraft.stored(draft.record).form.parcels.count == 2, "dòng trống không ghi xuống kho")

        // Đơn đã có 3 thửa: 3 dòng và một dòng trống. Bỏ hết thửa thì còn một dòng trống, không bung lại 10 dòng.
        let small = table((1...3).map { LandParcel(number: "\($0)", sheet: "7", area: "100") })
        #expect(small.rows.count == 4)
        #expect(!small.isDirty, "dòng trống thêm lúc mở không tính là sửa đơn")
        for id in small.rows.map(\.id) { small.removeRow(id) }
        #expect(small.rows.count == 1)

        #expect(LandFormParcels.withTrailingBlank([], minimum: 10).count == 10)
        let three = (1...3).map { LandParcel(number: "\($0)") }
        #expect(LandFormParcels.withTrailingBlank(three + (1...9).map { _ in LandParcel() }).count == 4)
        #expect(LandFormParcels.withTrailingBlank(three + (1...9).map { _ in LandParcel() }, minimum: 10).count == 10)
        // Dòng trống xen giữa (gõ cách dòng) được giữ.
        let gap = [three[0], LandParcel(), three[1]]
        #expect(LandFormParcels.withTrailingBlank(gap, minimum: 10).count == 10)
        #expect(LandFormParcels.withTrailingBlank(gap).count == 4)
    }

    @Test func areasAreSummedTheVietnameseWay() {
        #expect(LandFormParcels.area("773,4") == 773.4)
        #expect(LandFormParcels.area("773.4") == 773.4)
        #expect(LandFormParcels.area("1.250,5") == 1250.5)
        #expect(LandFormParcels.area("1.250") == 1250)
        #expect(LandFormParcels.area(" 520 ") == 520)
        #expect(LandFormParcels.area("khoảng 500") == nil)
        #expect(LandFormParcels.area("") == nil)
        let rows = [LandParcel(number: "1", sheet: "7", area: "1.250,5"), LandParcel(number: "2", sheet: "7", area: "773,4"), LandParcel()]
        #expect(LandFormParcels.summary(rows) == "2 thửa · 2.023,9 m²")
        // Có diện tích không phải số: chỉ nói số thửa, không đưa ra một tổng sai.
        #expect(LandFormParcels.summary(rows + [LandParcel(number: "3", sheet: "7", area: "chưa đo")]) == "3 thửa")
        #expect(LandFormParcels.summary([LandParcel()]) == "")
    }

    /// Đơn trống theo lõi (`isBlankForm`) quyết định đơn nào bị dọn khi rời đi và đơn nào bị bỏ qua khi xuất. Những gì
    /// cột nhập tự đặt (mẫu, địa bàn, mã chọn sẵn, dòng trống của lưới, dòng mẫu) không được làm đơn hết trống.
    @Test func whatTheEditorSetsUpItselfKeepsTheFormBlank() throws {
        LandFormBed.freshSettings()
        LandFormDrafts.saveDelay = .seconds(3600)
        LandFormMemory.shared.upsert(LandFormBed.locality)
        var record = CaseRecord()
        record.form = LandFormDraft.blank(memory: .shared)
        #expect(record.form?.form.parcel.landUse == "ONT")
        #expect(record.isBlankForm)

        // Mở đơn mới ở mẫu nhiều thửa và gõ cả dòng mẫu: chưa có thửa nào thì đơn vẫn trống, không có gì để ghi.
        LandFormMemory.shared.template = .farmMulti
        var table = CaseRecord()
        table.form = LandFormDraft.blank(memory: .shared)
        let draft = LandFormDraft(batchID: UUID(), record: table)
        draft.setDefault(\.address, to: Self.base)
        draft.setDefault(\.landUse, to: "LUC")
        draft.setDefault(\.term, to: "50 năm")
        draft.setDefault(\.origin, to: "Nhà nước giao đất không thu tiền sử dụng đất")
        #expect(draft.rows.count == LandFormParcels.startingRows)
        #expect(!draft.isDirty, "dòng mẫu là trạng thái của giao diện, không ghi vào đơn khi chưa có thửa")
        #expect(draft.record.hamlet == "", "thôn không được đoán từ dòng mẫu")
        table.form = LandFormDraft.stored(draft.record)
        #expect(table.isBlankForm)
        // Đổi qua lại giữa các mẫu cũng không làm đơn hết trống.
        draft.record.form.template = .residential
        draft.record.form.template = .farmSingle
        draft.record.form.template = .farmMulti
        table.form = LandFormDraft.stored(draft.record)
        #expect(table.isBlankForm)

        // Gõ thửa đầu tiên: hết trống, dòng mẫu vào thửa đó, và thôn đoán được từ địa chỉ của thửa.
        try type(draft, sheet: "7", number: "12", area: "300,5")
        table.form = LandFormDraft.stored(draft.record)
        #expect(!table.isBlankForm)
        #expect((try line(draft, 0)).address == Self.base)
        #expect(draft.record.hamlet == "Đồng Mẫu")
        // Giữ nguyên mã của từng thửa qua các lần gõ: kho so cả mã, đổi mã là lô bị coi như đã đổi.
        let id = (try line(draft, 0)).id
        draft.setCell(id, .area, to: "301")
        draft.setField(id, \.address, to: "Khu Đồng Trên, \(Self.base)")
        draft.commitRow(id)
        draft.setDefault(\.term, to: "Lâu dài")
        #expect((try line(draft, 0)).id == id)
        #expect(LandFormDraft.stored(draft.record).form.parcels.map(\.id) == [id])
    }

    @Test func hamletNamesThatCannotBeFoldersAreFlaggedAtTheField() {
        #expect(LandFormHeader.hamletProblem("Đồng Mẫu") == nil)
        #expect(LandFormHeader.hamletProblem("Tổ dân phố 3") == nil)
        #expect(LandFormHeader.hamletProblem("Đồng/Mẫu") != nil)
        #expect(LandFormHeader.hamletProblem("Đồng: Mẫu") != nil)
        #expect(LandFormHeader.hamletProblem(".Đồng Mẫu") != nil)
    }

    /// Đi qua bộ tách dòng thật của lõi. Tự tắt khi lõi còn là khung (`ParcelQuickEntry.parse` trả rỗng).
    @Test(.enabled(if: !ParcelQuickEntry.parse("7 12 300,5").isEmpty))
    func quickEntryTextGoesThroughTheCoreParserIntoTheTable() throws {
        let draft = emptyTable()
        // Xứ đồng gõ kèm (chép theo phiếu) bị bỏ qua.
        let rows = ParcelQuickEntry.parse("7 12 300,5 Đồng Cửa\n7;15;250\n3. 9 3 1120.4 Bãi Mẫu\n")
        #expect(rows.count == 3)
        #expect(draft.insert(rows, replacing: false) == 3)
        let parcels = draft.record.form.filledParcels
        #expect(parcels.map(\.sheet) == ["7", "7", "9"])
        #expect(parcels.map(\.number) == ["12", "15", "3"])
        #expect(parcels[0].area == "300,5")
        #expect(parcels[2].area == "1.120,4", "Từ 1.0.82 diện tích viết lại kiểu Việt Nam khi vào bảng")
        #expect(parcels.allSatisfy { $0.address == Self.base })
        #expect(parcels.allSatisfy { $0.landUse == "LUC" })
    }
}
