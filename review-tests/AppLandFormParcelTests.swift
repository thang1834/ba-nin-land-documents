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

    /// Gõ một dòng như người dùng: từng ô, Enter ở ô cuối.
    @discardableResult
    private func type(_ draft: LandFormDraft, sheet: String, number: String, area: String, place: String = "") -> ParcelCell {
        let row = draft.rows.last!.id
        if !sheet.isEmpty { draft.setCell(row, .sheet, to: sheet) }
        draft.setCell(row, .number, to: number)
        draft.setCell(row, .area, to: area)
        if !place.isEmpty { draft.setCell(row, .place, to: place) }
        return draft.submit(ParcelCell(row: row, column: place.isEmpty ? .area : .place))
    }

    @Test func aTypedRowTakesTheTemplateRowAndABlankRowIsAlwaysReady() {
        let draft = emptyTable()
        #expect(draft.rows.count == 1)
        #expect(draft.rows[0].isBlank, "dòng chưa gõ gì thì trống hẳn, không in ra đơn")
        let first = draft.rows[0].id
        draft.setCell(first, .sheet, to: "7")
        #expect(draft.rows.count == 2, "vừa gõ vào dòng cuối là có dòng trống kế tiếp để Tab sang")
        #expect(draft.rows[1].isBlank)
        draft.setCell(first, .number, to: "12")
        draft.setCell(first, .area, to: "300,5")
        let row = draft.rows[0]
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
        #expect(draft.rows.count == 1)
        #expect(draft.record.form.filledParcels.isEmpty)
    }

    @Test func enterGoesToTheNextRowAndAnEmptySheetRepeatsTheOneAbove() {
        let draft = emptyTable()
        let first = draft.rows[0].id
        // Enter trên dòng còn trống: ở yên, không sinh dòng.
        #expect(draft.submit(ParcelCell(row: first, column: .sheet)) == ParcelCell(row: first, column: .sheet))
        #expect(draft.rows.count == 1)

        let next = type(draft, sheet: "7", number: "12", area: "300,5")
        #expect(draft.rows.count == 2)
        #expect(next == ParcelCell(row: draft.rows[1].id, column: .sheet), "Enter sang ô Tờ của dòng kế")
        // Dòng kế: ô Tờ còn trống hiện mờ số tờ của dòng trên; bỏ trống rồi gõ tiếp thì dòng đó lấy số tờ ấy.
        #expect(draft.sheetAbove(draft.rows[1].id) == "7")
        let third = type(draft, sheet: "", number: "15", area: "250")
        #expect(draft.rows[1].sheet == "7")
        #expect(draft.rows[1].number == "15")
        #expect(third.row == draft.rows[2].id)
        // Gõ số tờ khác thì dùng số đó, và dòng sau theo số mới.
        type(draft, sheet: "9", number: "3", area: "1.120,4")
        #expect(draft.rows[2].sheet == "9")
        #expect(draft.sheetAbove(draft.rows[3].id) == "9")
        #expect(draft.record.form.filledParcels.count == 3)
        // Dòng đầu không có dòng nào phía trên: không tự điền gì.
        #expect(draft.sheetAbove(draft.rows[0].id) == "")
        // Rời dòng (Tab sang dòng khác) cũng chốt dòng như Enter.
        let last = draft.rows[3].id
        draft.setCell(last, .number, to: "21")
        draft.commitRow(last)
        #expect(draft.rows[3].sheet == "9")
        // Dòng trống cuối bảng không bị điền số tờ: nó chưa phải một thửa.
        draft.commitRow(draft.rows[4].id)
        #expect(draft.rows[4].isBlank)
    }

    @Test func thePlaceColumnKeepsExactlyWhatIsTypedInFrontOfTheSharedAddress() {
        let draft = emptyTable()
        let row = draft.rows[0].id
        draft.setCell(row, .sheet, to: "7")
        // Gõ từng ký tự, kể cả dấu cách cuối: ô đọc lại đúng chữ vừa gõ (không thì con trỏ nhảy, không gõ được dấu cách).
        for typed in ["Đ", "Đồng", "Đồng ", "Đồng Cửa"] {
            draft.setCell(row, .place, to: typed)
            #expect(draft.text(draft.rows[0], .place) == typed)
        }
        #expect(draft.rows[0].address == "Xứ đồng Đồng Cửa, \(Self.base)")
        #expect(!LandFormParcels.isCustom(draft.rows[0], defaults: draft.defaults))
        // Xóa xứ đồng: về lại địa chỉ chung.
        draft.setCell(row, .place, to: "")
        #expect(draft.rows[0].address == Self.base)
        // Gõ kèm chữ "Xứ đồng": rời dòng thì bỏ chữ lặp.
        draft.setCell(row, .place, to: "xứ đồng Bãi Giữa ")
        draft.commitRow(row)
        #expect(draft.rows[0].address == "Xứ đồng Bãi Giữa, \(Self.base)")
        #expect(draft.text(draft.rows[0], .place) == "Bãi Giữa")

        // Địa chỉ viết riêng (sửa ở phần mở rộng của dòng): ô hiện cả địa chỉ và sửa nguyên văn.
        draft.setField(row, \.address, to: "Khu Đồng Trên, Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
        #expect(LandFormParcels.isCustom(draft.rows[0], defaults: draft.defaults))
        #expect(draft.text(draft.rows[0], .place) == "Khu Đồng Trên, Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu")
        draft.setCell(row, .place, to: "Khu Đồng Trên, Thôn Bãi Mẫu")
        #expect(draft.rows[0].address == "Khu Đồng Trên, Thôn Bãi Mẫu")
        draft.followDefaults(row)
        #expect(draft.rows[0].address == Self.base)
        #expect(!LandFormParcels.isCustom(draft.rows[0], defaults: draft.defaults))
    }

    @Test func editingTheTemplateRowUpdatesTheRowsThatFollowIt() {
        let draft = emptyTable()
        type(draft, sheet: "7", number: "12", area: "300,5", place: "Đồng Cửa")
        type(draft, sheet: "7", number: "15", area: "250")
        type(draft, sheet: "9", number: "3", area: "410")
        // Thửa thứ ba sửa riêng loại đất và địa chỉ.
        let odd = draft.rows[2].id
        draft.setField(odd, \.landUse, to: "BHK")
        draft.setField(odd, \.address, to: "Khu Đồng Trên, Thôn Bãi Mẫu")

        // Gõ lại địa chỉ chung từng ký tự (như người dùng): các thửa theo dòng mẫu đổi theo, giữ nguyên xứ đồng.
        let new = "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"
        for end in [4, 9, 20, new.count] { draft.setDefault(\.address, to: String(new.prefix(end))) }
        #expect(draft.rows[0].address == "Xứ đồng Đồng Cửa, \(new)")
        #expect(draft.rows[1].address == new)
        #expect(draft.rows[2].address == "Khu Đồng Trên, Thôn Bãi Mẫu", "địa chỉ sửa riêng được giữ")
        draft.setDefault(\.landUse, to: "CLN")
        #expect(draft.rows.prefix(2).allSatisfy { $0.landUse == "CLN" })
        #expect(draft.rows[2].landUse == "BHK", "loại đất sửa riêng được giữ")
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

    @Test func theTemplateRowIsDerivedFromStoredRowsWhenAFormIsOpened() {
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
        #expect(draft.text(draft.rows[0], .place) == "Cửa Đình")
        #expect(draft.text(draft.rows[1], .place) == "")
        #expect(draft.text(draft.rows[2], .place) == "Khu Đồng Trên, Thôn Bãi Mẫu")
        #expect(!LandFormParcels.isCustom(draft.rows[0], defaults: draft.defaults))
        #expect(LandFormParcels.isCustom(draft.rows[2], defaults: draft.defaults))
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

    @Test func slipRowsAreAppendedOrReplaceTheTableAndTakeTheTemplateRow() {
        let draft = emptyTable()
        type(draft, sheet: "7", number: "12", area: "300,5")
        let slip = [
            ParcelSlipRow(sheet: " 9 ", number: "3", area: "1.120,4", place: "Xứ đồng Bãi Mẫu"),
            ParcelSlipRow(sheet: "9", number: "8", area: "415"),
            ParcelSlipRow(),
            ParcelSlipRow(sheet: "", number: "21", area: "77", place: "", unsure: true),
        ]
        #expect(draft.insert(slip, replacing: false) == 3, "dòng không có gì thì bỏ")
        #expect(draft.record.form.filledParcels.count == 4)
        #expect(draft.rows.last?.isBlank == true)
        let added = draft.rows[1]
        #expect(added.sheet == "9")
        #expect(added.address == "Xứ đồng Bãi Mẫu, \(Self.base)")
        #expect(added.landUse == "LUC")
        #expect(added.term == "50 năm")
        #expect(draft.rows[2].address == Self.base)
        #expect(LandFormParcels.isIncomplete(draft.rows[3]), "dòng thiếu số tờ vẫn vào bảng và được tô để sửa")
        #expect(!LandFormParcels.isIncomplete(draft.rows[1]))

        // Thay các dòng đang có.
        #expect(draft.insert(Array(slip.prefix(2)), replacing: true, placeInAddress: false) == 2)
        #expect(draft.record.form.filledParcels.map(\.number) == ["3", "8"])
        #expect(draft.rows[0].address == Self.base, "không ghi xứ đồng thì mọi thửa dùng địa chỉ chung")
        // Không có dòng nào dùng được: bảng giữ nguyên.
        #expect(draft.insert([ParcelSlipRow()], replacing: true) == 0)
        #expect(draft.record.form.filledParcels.count == 2)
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
    @Test func whatTheEditorSetsUpItselfKeepsTheFormBlank() {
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
        #expect(draft.rows.count == 1)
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
        type(draft, sheet: "7", number: "12", area: "300,5")
        table.form = LandFormDraft.stored(draft.record)
        #expect(!table.isBlankForm)
        #expect(draft.rows[0].address == Self.base)
        #expect(draft.record.hamlet == "Đồng Mẫu")
        // Giữ nguyên mã của từng thửa qua các lần gõ: kho so cả mã, đổi mã là lô bị coi như đã đổi.
        let id = draft.rows[0].id
        draft.setCell(id, .area, to: "301")
        draft.setCell(id, .place, to: "Đồng Cửa")
        draft.commitRow(id)
        draft.setDefault(\.term, to: "Lâu dài")
        #expect(draft.rows[0].id == id)
        #expect(LandFormDraft.stored(draft.record).form.parcels.map(\.id) == [id])
    }

    @Test func hamletNamesThatCannotBeFoldersAreFlaggedAtTheField() {
        #expect(LandFormHeader.hamletProblem("Đồng Mẫu") == nil)
        #expect(LandFormHeader.hamletProblem("Tổ dân phố 3") == nil)
        #expect(LandFormHeader.hamletProblem("Đồng/Mẫu") != nil)
        #expect(LandFormHeader.hamletProblem("Đồng: Mẫu") != nil)
        #expect(LandFormHeader.hamletProblem(".Đồng Mẫu") != nil)
    }

    /// Chạy lại sau khi ghép với gói intake: trong nhánh này `ParcelQuickEntry.parse` của lõi còn là khung (trả rỗng).
    @Test(.enabled(if: !ParcelQuickEntry.parse("7 12 300,5").isEmpty))
    func quickEntryTextGoesThroughTheCoreParserIntoTheTable() {
        let draft = emptyTable()
        let rows = ParcelQuickEntry.parse("7 12 300,5 Đồng Cửa\n7;15;250\n1. 9\t3\t1120.4\tBãi Mẫu\n")
        #expect(rows.count == 3)
        #expect(draft.insert(rows, replacing: false) == 3)
        let parcels = draft.record.form.filledParcels
        #expect(parcels.map(\.sheet) == ["7", "7", "9"])
        #expect(parcels.map(\.number) == ["12", "15", "3"])
        #expect(parcels[0].area == "300,5")
        #expect(parcels[2].area == "1120,4")
        #expect(parcels[0].address == "Xứ đồng Đồng Cửa, \(Self.base)")
        #expect(parcels[1].address == Self.base)
        #expect(parcels.allSatisfy { $0.landUse == "LUC" })
    }
}
