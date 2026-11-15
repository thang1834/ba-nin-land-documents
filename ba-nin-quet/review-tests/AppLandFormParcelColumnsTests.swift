import AppKit
import Foundation
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Đổi chỗ cột Tờ, Thửa, Diện tích của bảng thửa: thứ tự nhớ cho mọi đơn, ô dựng theo thứ tự đó, Tab và Enter đi theo thứ
/// tự trên màn hình, kéo đầu cột thì cột đi theo chuột. Bảng dựng trong cửa sổ ẩn (trong suốt, không nhận chuột thật), sự
/// kiện chuột đưa thẳng vào cửa sổ đó.
@MainActor
@Suite(.serialized)
struct AppLandFormParcelColumnsTests {
    private typealias Column = ParcelCell.Column

    /// Bản nháp của đơn nhiều thửa có `count` thửa (tờ 7, thửa 10, 11, …), cài đặt mới tinh.
    private func table(_ count: Int) -> LandFormDraft {
        LandFormBed.freshSettings()
        LandFormDrafts.saveDelay = .seconds(3600)
        var record = CaseRecord()
        record.form = LandFormBed.tableForm(count: count)
        return LandFormDraft(batchID: UUID(), record: record)
    }

    /// Các ô của lưới theo dòng từ trên xuống, mỗi dòng từ trái sang phải. Ô của lưới là ô sửa được có tên đọc màn hình Tờ, Thửa hay m².
    private func grid(in window: NSWindow) throws -> [[NSTextField]] {
        let fields = LandFormBed.subviews(of: try #require(window.contentView)).compactMap { $0 as? NSTextField }
            .filter { $0.isEditable && !$0.isHiddenOrHasHiddenAncestor && ["Tờ", "Thửa", "m²"].contains($0.accessibilityLabel() ?? "") }
        func frame(_ field: NSTextField) -> NSRect { field.convert(field.bounds, to: nil) }
        var rows: [CGFloat] = []
        for y in fields.map({ frame($0).midY }).sorted(by: >) where !rows.contains(where: { abs($0 - y) < 2 }) { rows.append(y) }
        return rows.map { y in fields.filter { abs(frame($0).midY - y) < 2 }.sorted { frame($0).minX < frame($1).minX } }
    }

    private func focused(_ window: NSWindow) -> NSTextField? {
        (window.firstResponder as? NSTextView)?.delegate as? NSTextField
    }

    private func press(_ window: NSWindow, _ key: (NSTextView) -> Void) async throws {
        let editor = try #require(window.firstResponder as? NSTextView, "phải có một ô đang nhận chữ")
        key(editor)
        try await LandFormBed.settle(window, ticks: 6)
    }

    private func host(_ draft: LandFormDraft, shot: String? = nil) async throws -> NSWindow {
        let window = try await LandFormBed.host(LandFormParcelTable(draft: draft, addressChoices: []).padding(14),
                                                size: NSSize(width: 520, height: 560))
        try await LandFormBed.settle(window, ticks: 8)
        return window
    }

    private func shoot(_ window: NSWindow, _ name: String) throws {
        guard let folder = ProcessInfo.processInfo.environment["LANDFORM_SHOTS"] else { return }
        try LandFormBed.snapshot(window, to: URL(fileURLWithPath: folder).appendingPathComponent("\(name).png"))
    }

    // MARK: Thứ tự

    @Test func storedOrderIsReadForgivinglyAndMovingKeepsTheOtherColumnsInOrder() {
        #expect(Column.order(stored: nil) == Column.standard)
        #expect(Column.order(stored: "") == Column.standard)
        #expect(Column.order(stored: "number,sheet,area") == [.number, .sheet, .area])
        #expect(Column.order(stored: "area, lạ ,area") == [.area, .sheet, .number], "tên lạ, tên lặp bỏ qua; cột thiếu thêm vào cuối")
        #expect(Column.stored([.area, .number, .sheet]) == "area,number,sheet")

        #expect(Column.moving(.area, to: 0, in: Column.standard) == [.area, .sheet, .number])
        #expect(Column.moving(.sheet, to: 1, in: Column.standard) == [.number, .sheet, .area])
        #expect(Column.moving(.sheet, to: 9, in: Column.standard) == [.number, .area, .sheet], "quá mép phải thì về cuối")
        #expect(Column.moving(.number, to: -3, in: Column.standard) == [.number, .sheet, .area], "quá mép trái thì về đầu")
        #expect(Column.moving(.number, to: 1, in: Column.standard) == Column.standard)
    }

    @Test func theOrderIsRememberedForTheNextLaunchAndTheStandardOrderClearsIt() {
        let defaults = LandFormMemoryDefaults()
        let memory = LandFormMemory(defaults: defaults)
        #expect(memory.parcelColumns == Column.standard)
        memory.arrangeParcelColumns([.number, .sheet, .area])
        #expect(memory.parcelColumns == [.number, .sheet, .area])
        #expect(LandFormMemory(defaults: defaults).parcelColumns == [.number, .sheet, .area], "mở app lần sau vẫn thứ tự đó")
        memory.arrangeParcelColumns(Column.standard)
        #expect(defaults.string(forKey: LandFormMemory.Keys.parcelColumns) == nil, "thứ tự chuẩn thì không giữ khóa")
        #expect(LandFormMemory(defaults: defaults).parcelColumns == Column.standard)
    }

    @Test func enterGoesToTheLeftmostColumnOfTheNextRow() throws {
        let draft = table(2)
        let first = draft.rows[0].id
        let second = draft.rows[1].id
        #expect(draft.submit(ParcelCell(row: first, column: .area)) == ParcelCell(row: second, column: .sheet))
        draft.memory.arrangeParcelColumns([.number, .sheet, .area])
        #expect(draft.submit(ParcelCell(row: first, column: .area)) == ParcelCell(row: second, column: .number),
                "Thửa đứng đầu thì Enter sang ô Thửa của dòng kế")
    }

    // MARK: Bảng dựng thật

    @Test func theGridFollowsTheOrderAndTabAndEnterWalkItLeftToRight() async throws {
        let draft = table(2)
        draft.memory.arrangeParcelColumns([.number, .area, .sheet])
        let window = try await host(draft)
        defer { window.orderOut(nil) }
        try shoot(window, "cot-thua-dien-tich-to")
        var rows = try grid(in: window)
        try #require(rows.count == 3 && rows.allSatisfy { $0.count == 3 }, "ba dòng ba ô, có \(rows.map(\.count))")
        #expect(rows[0].map(\.stringValue) == ["10", "300,5", "7"], "dòng 1 theo thứ tự Thửa, Diện tích, Tờ")

        // Tab đi qua ba ô của dòng theo thứ tự trên màn hình rồi sang ô đầu của dòng kế.
        #expect(window.makeFirstResponder(rows[0][0]))
        for expected in [rows[0][1], rows[0][2], rows[1][0]] {
            try await press(window) { $0.insertTab(nil) }
            #expect(focused(window) === expected)
        }
        // Enter ở ô cuối của dòng 1: sang ô Thửa (cột đầu) của dòng 2.
        #expect(window.makeFirstResponder(rows[0][2]))
        try await press(window) { $0.insertNewline(nil) }
        #expect(focused(window) === rows[1][0])

        // Đổi thứ tự lúc đang gõ: ô đang gõ vẫn giữ con trỏ, các ô dựng lại theo thứ tự mới.
        let typing = try #require(focused(window))
        draft.memory.arrangeParcelColumns(Column.standard)
        try await LandFormBed.settle(window, ticks: 10)
        rows = try grid(in: window)
        #expect(rows[0].map(\.stringValue) == ["7", "10", "300,5"], "về Tờ, Thửa, Diện tích")
        #expect(focused(window) === typing, "đổi cột không làm mất ô đang gõ")
        #expect(rows[1][1] === typing, "ô Thửa của dòng 2 nay ở giữa")
    }

    /// Kéo đầu cột Tờ sang chỗ cột Diện tích: Tờ thành cột cuối, nhớ luôn.
    @Test func draggingAHeaderMovesTheColumnUnderThePointer() async throws {
        let draft = table(2)
        let window = try await host(draft)
        defer { window.orderOut(nil) }
        let rows = try grid(in: window)
        try #require(rows.count == 3 && rows[0].count == 3)
        func frame(_ field: NSTextField) -> NSRect { field.convert(field.bounds, to: nil) }
        // Đầu bảng nằm ngay trên dòng 1: ô cao 30 pt, đầu bảng 24 pt, vạch kẻ 1 pt.
        let top = frame(rows[0][0]).midY + 15
        let y = top + 1 + 12
        let start = NSPoint(x: frame(rows[0][0]).midX, y: y)
        let end = NSPoint(x: frame(rows[0][2]).midX, y: y)
        func mouse(_ type: NSEvent.EventType, _ point: NSPoint) -> NSEvent {
            NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                               windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!
        }
        window.sendEvent(mouse(.leftMouseDown, start))
        try await LandFormBed.settle(window, ticks: 2)
        for step in 1...8 {
            let x = start.x + (end.x - start.x) * CGFloat(step) / 8
            window.sendEvent(mouse(.leftMouseDragged, NSPoint(x: x, y: y)))
            try await LandFormBed.settle(window, ticks: 2)
            if step == 6 { try shoot(window, "dang-keo-cot-to") }
        }
        window.sendEvent(mouse(.leftMouseUp, end))
        try await LandFormBed.settle(window, ticks: 10)
        #expect(draft.memory.parcelColumns == [.number, .area, .sheet], "kéo Tờ sang mép phải: \(draft.memory.parcelColumns)")
        let after = try grid(in: window)
        #expect(after.first?.map(\.stringValue) == ["10", "300,5", "7"])
        #expect(LandFormMemory.shared.defaults.string(forKey: LandFormMemory.Keys.parcelColumns) == "number,area,sheet")
        try shoot(window, "sau-khi-keo")
    }

    /// Bảng xem lại các dòng AI đọc từ phiếu theo cùng thứ tự cột với bảng thửa.
    @Test func theSlipReviewTableUsesTheSameOrder() async throws {
        let draft = table(1)
        draft.memory.arrangeParcelColumns([.area, .sheet, .number])
        let model = LandFormSlipModel()
        // Bảng kết quả đứng cạnh ảnh phiếu: chỉ có khi đã có ảnh (chưa có khóa nên ảnh không được gửi đi).
        #expect(model.load(image: LandFormBed.slipPhoto()))
        model.rows = [ParcelSlipRow(sheet: "73", number: "187", area: "101")]
        let window = try await LandFormBed.host(LandFormSlipSheet(draft: draft, model: model), size: NSSize(width: 900, height: 600),
                                                sheetStyle: true)
        defer { window.orderOut(nil) }
        try await LandFormBed.settle(window, ticks: 8)
        let values = LandFormBed.subviews(of: try #require(window.contentView)).compactMap { $0 as? NSTextField }
            .filter { $0.isEditable && ["73", "187", "101"].contains($0.stringValue) }
            .sorted { $0.convert($0.bounds, to: nil).minX < $1.convert($1.bounds, to: nil).minX }
            .map(\.stringValue)
        #expect(values == ["101", "73", "187"], "Diện tích, Tờ, Thửa như bảng thửa; có \(values)")
    }
}
