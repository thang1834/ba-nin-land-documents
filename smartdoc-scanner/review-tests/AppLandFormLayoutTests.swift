import AppKit
import Foundation
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Cột nhập đơn dựng thật trong cửa sổ ẩn (trong suốt, không nhận chuột, không thành cửa sổ chính): bố cục ở cột hẹp 480 pt
/// và đường đi của Tab, Enter trong lưới nhiều thửa. Phím được đưa thẳng vào ô đang nhận chữ của cửa sổ ẩn, không qua bàn
/// phím của máy.
/// Chỗ đứng của cột chi tiết trong test: giữ hồ sơ đang hiện và vẽ lại cột nhập khi hồ sơ đổi, như cửa sổ chính làm.
@MainActor
final class LandFormStage: ObservableObject {
    let batchID: UUID
    @Published var record: CaseRecord

    init(batchID: UUID, record: CaseRecord) {
        self.batchID = batchID
        self.record = record
    }
}

struct LandFormStageView: View {
    @ObservedObject var stage: LandFormStage

    var body: some View { LandFormEditorPanel(batchID: stage.batchID, record: stage.record) }
}

@MainActor
@Suite(.serialized)
struct AppLandFormLayoutTests {
    private func panel(_ model: AppModel, form: LandFormRecord, width: CGFloat, height: CGFloat = 900) async throws
        -> (window: NSWindow, batch: UUID, id: UUID, stage: LandFormStage) {
        let batch = try await LandFormBed.formBatch(model, name: "bo-cuc-\(UUID().uuidString.prefix(6))")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: form)
        model.selectedCase = id
        // Đơn đã có chữ mở ra đang khóa: các ca ở đây gõ vào ô như sau khi bấm Sửa.
        LandFormEditLock.shared.begin(id)
        let stage = LandFormStage(batchID: batch.id, record: try LandFormBed.record(model, batch.id, id))
        let window = try await LandFormBed.host(LandFormStageView(stage: stage), size: NSSize(width: width, height: height))
        return (window, batch.id, id, stage)
    }

    private func controls(in window: NSWindow) throws -> [NSControl] {
        LandFormBed.subviews(of: try #require(window.contentView)).compactMap { $0 as? NSControl }.filter { !$0.isHiddenOrHasHiddenAncestor }
    }

    /// Các ô của lưới thửa theo dòng từ trên xuống, mỗi dòng [Tờ, Thửa, Diện tích]. Ô của lưới không có chữ mờ, trừ ô Tờ
    /// trống của thửa đã có số (hiện số tờ của dòng trên); mọi ô khác của cột nhập đều có chữ mờ là tên ô.
    private func grid(in window: NSWindow) throws -> [[NSTextField]] {
        let fields = try controls(in: window).compactMap { $0 as? NSTextField }.filter(\.isEditable)
            .filter { ($0.placeholderString ?? "").allSatisfy(\.isNumber) }
        func frame(_ field: NSTextField) -> NSRect { field.convert(field.bounds, to: nil) }
        var rows: [CGFloat] = []
        for y in fields.map({ frame($0).midY }).sorted(by: >) where !rows.contains(where: { abs($0 - y) < 2 }) { rows.append(y) }
        return rows.map { y in fields.filter { abs(frame($0).midY - y) < 2 }.sorted { frame($0).minX < frame($1).minX } }
    }

    /// Ô đang nhận chữ của cửa sổ.
    private func focused(_ window: NSWindow) -> NSTextField? {
        (window.firstResponder as? NSTextView)?.delegate as? NSTextField
    }

    private func press(_ window: NSWindow, _ key: (NSTextView) -> Void) async throws {
        let editor = try #require(window.firstResponder as? NSTextView, "phải có một ô đang nhận chữ")
        key(editor)
        try await LandFormBed.settle(window, ticks: 6)
    }

    private func typeText(_ window: NSWindow, _ text: String) async throws {
        try await press(window) { $0.insertText(text, replacementRange: $0.selectedRange()) }
    }

    @Test(arguments: [480, 720])
    func everyControlStaysInsideTheColumn(width: Int) async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        var table = LandFormBed.tableForm(count: 8)
        table.form.parcels[4].address = "Khu Đồng Trên, Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu, một địa chỉ viết riêng rất dài"
        for form in [LandFormBed.filledForm(), table, LandFormDraft.blank(memory: .shared)] {
            let made = try await panel(model, form: form, width: CGFloat(width))
            defer { made.window.orderOut(nil) }
            let all = try controls(in: made.window)
            let fields = all.compactMap { $0 as? NSTextField }.filter(\.isEditable)
            #expect(fields.count >= 10, "\(form.form.template.title): cột nhập phải có các ô của đơn")
            for control in all {
                let frame = control.convert(control.bounds, to: nil)
                #expect(frame.minX >= -0.5 && frame.maxX <= CGFloat(width) + 0.5,
                        "\(form.form.template.title) ở \(width) pt: \(type(of: control)) tràn ngang \(NSStringFromRect(frame))")
            }
            for field in fields {
                let frame = field.convert(field.bounds, to: nil)
                #expect(frame.width >= 44, "\(form.form.template.title) ở \(width) pt: ô \(field.placeholderString ?? "") chỉ rộng \(frame.width)")
            }
            if form.form.template.hasParcelTable {
                let rows = try grid(in: made.window)
                #expect(rows.count == 9, "8 thửa và một dòng trống để gõ tiếp")
                #expect(rows.filter { $0.count == 3 }.count == rows.count, "mỗi thửa một dòng ba ô: tờ, thửa, diện tích")
            }
        }
    }

    @Test func tabAndEnterWalkTheParcelGridAndTypingFillsTheForm() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)
        let made = try await panel(model, form: LandFormBed.tableForm(count: 2), width: 480)
        let window = made.window
        defer { window.orderOut(nil) }
        let draft = try #require(LandFormDrafts.shared.existing(made.id))
        var rows = try grid(in: window)
        try #require(rows.count == 3 && rows.filter { $0.count == 3 }.count == 3, "lưới phải có ba dòng ba ô")

        // Tab đi qua ba ô của dòng rồi sang ô Tờ của dòng kế, không dừng ở nút mở rộng hay nút bỏ dòng.
        #expect(window.makeFirstResponder(rows[0][0]))
        for expected in [rows[0][1], rows[0][2], rows[1][0]] {
            try await press(window) { $0.insertTab(nil) }
            #expect(focused(window) === expected)
        }
        // Enter ở bất kỳ ô nào của một dòng: sang ô Tờ của dòng kế.
        #expect(window.makeFirstResponder(rows[0][1]))
        try await press(window) { $0.insertNewline(nil) }
        #expect(focused(window) === rows[1][0])
        #expect(draft.rows.count == 3, "Enter không sinh dòng thừa")

        // Gõ một thửa mới vào dòng trống cuối bảng, bỏ trống ô Tờ: Thửa, Tab, Diện tích, Enter.
        #expect(window.makeFirstResponder(rows[2][1]))
        try await typeText(window, "21")
        try #require(draft.rows.count == 4, "gõ vào dòng cuối là có ngay dòng trống kế tiếp")
        #expect(draft.rows[2].number == "21")
        try await press(window) { $0.insertTab(nil) }
        try await typeText(window, "415,5")
        try await press(window) { $0.insertNewline(nil) }
        rows = try grid(in: window)
        try #require(rows.count == 4 && rows.filter { $0.count == 3 }.count == 4, "lưới phải có bốn dòng ba ô")
        try #require(draft.rows.count == 4)
        #expect(focused(window) === rows[3][0], "Enter ở dòng vừa gõ: con trỏ sang dòng trống mới")
        let typed = draft.rows[2]
        #expect(typed.sheet == "7", "ô Tờ bỏ trống lấy số tờ của dòng trên")
        #expect(typed.area == "415,5")
        #expect(typed.address == LandFormBed.address, "địa chỉ thửa là địa chỉ chung, không có xứ đồng")
        #expect(typed.landUse == "LUC")
        #expect(rows[2][0].stringValue == "7")
        #expect(draft.record.form.filledParcels.count == 3)

        // Chữ gõ trong cửa sổ nằm trong nháp và xuống kho khi xả.
        await LandFormDrafts.flush()
        let stored = try await LandFormBed.stored(model, made.batch, made.id)
        #expect(stored.form?.form.parcels.count == 3, "dòng trống của lưới không ghi xuống kho")
        #expect(stored.form?.form.parcels.last?.number == "21")
    }

    /// Đơn chưa có thửa nào mở ra bảng 10 dòng trống, không chữ mờ. Gõ không làm bảng co lại; dòng đã có số mới hiện mờ
    /// số tờ sẽ lấy của dòng trên.
    @Test func aNewTableOpensWithTenEmptyRowsWithoutHints() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        LandFormDrafts.saveDelay = .seconds(60)
        let blank = LandFormRecord(form: LandForm(template: .farmMulti), locality: LandFormBed.locality)
        let made = try await panel(model, form: blank, width: 480, height: 1100)
        let window = made.window
        defer { window.orderOut(nil) }
        let draft = try #require(LandFormDrafts.shared.existing(made.id))
        var rows = try grid(in: window)
        try #require(rows.count == LandFormParcels.startingRows && rows.allSatisfy { $0.count == 3 },
                     "đơn mới: \(LandFormParcels.startingRows) dòng ba ô, có \(rows.map(\.count))")
        #expect(rows.joined().allSatisfy { $0.placeholderString == "" }, "dòng chưa điền không có chữ mờ")

        // Dòng 1: Tờ, Tab, Thửa, Tab, Diện tích, Enter.
        #expect(window.makeFirstResponder(rows[0][0]))
        try await typeText(window, "7")
        try await press(window) { $0.insertTab(nil) }
        try await typeText(window, "12")
        try await press(window) { $0.insertTab(nil) }
        try await typeText(window, "300,5")
        try await press(window) { $0.insertNewline(nil) }
        rows = try grid(in: window)
        #expect(rows.count == LandFormParcels.startingRows, "gõ không đổi số dòng của bảng")
        #expect(focused(window) === rows[1][0], "Enter sang ô Tờ của dòng 2")
        #expect(rows[1][0].placeholderString == "", "dòng 2 chưa có số: ô Tờ không hiện mờ số tờ dòng trên")

        // Dòng 2 bỏ trống Tờ, gõ Thửa: ô Tờ hiện mờ số tờ sẽ lấy của dòng trên.
        #expect(window.makeFirstResponder(rows[1][1]))
        try await typeText(window, "15")
        rows = try grid(in: window)
        #expect(rows[1][0].placeholderString == "7")
        #expect(draft.rows.count == LandFormParcels.startingRows)

        // Mở lại đơn có 2 thửa: bảng vừa số thửa, cộng một dòng trống để gõ tiếp.
        try await press(window) { $0.insertNewline(nil) }
        await LandFormDrafts.flush()
        let saved = try await LandFormBed.stored(model, made.batch, made.id)
        let form = try #require(saved.form)
        #expect(form.form.parcels.count == 2)
        let reopened = try await panel(model, form: form, width: 480)
        defer { reopened.window.orderOut(nil) }
        let fitted = try grid(in: reopened.window)
        #expect(fitted.count == 3, "đơn có ít thửa thì bảng vừa số thửa, có \(fitted.count) dòng")
    }

    @Test func typedNameSurvivesAStoreUpdateWhileTheColumnIsShowing() async throws {
        let model = try await LandFormBed.prepare()
        LandFormDrafts.saveDelay = .seconds(60)
        let made = try await panel(model, form: LandFormRecord(), width: 480, height: 700)
        let window = made.window
        defer { window.orderOut(nil) }
        let name = try #require(try controls(in: window).compactMap { $0 as? NSTextField }.first { $0.placeholderString == "Họ và tên" })
        #expect(window.makeFirstResponder(name))
        try await typeText(window, "Nguyễn Văn Mẫu")
        let draft = try #require(LandFormDrafts.shared.existing(made.id))
        #expect(draft.record.form.fullName == "Nguyễn Văn Mẫu")
        // Trang thẻ về trong lúc đang gõ: cột nhập được vẽ lại với bản mới của kho, chữ đang gõ vẫn còn.
        let page = try ScanImport.payload(fromImage: LandFormBed.cardPhoto("MAT TRUOC"))
        model.replace(try await model.store.commit(pages: [page], to: .gt(batchID: made.batch, caseID: made.id)).batch)
        made.stage.record = try LandFormBed.record(model, made.batch, made.id)
        try await LandFormBed.settle(window, ticks: 10)
        #expect(name.stringValue == "Nguyễn Văn Mẫu")
        #expect(draft.record.form.fullName == "Nguyễn Văn Mẫu")
        await LandFormDrafts.flush()
        let stored = try await LandFormBed.stored(model, made.batch, made.id)
        #expect(stored.form?.form.fullName == "Nguyễn Văn Mẫu")
        #expect(stored.gtPages.count == 1)
    }
}
