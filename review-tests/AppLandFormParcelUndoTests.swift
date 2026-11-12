import AppKit
import Foundation
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Hoàn tác ở bảng nhiều thửa: bỏ nhầm một thửa, dán nhầm cả bảng ("Thay các dòng đang có" hay "Thêm vào cuối"). Nút
/// Hoàn tác dưới bảng và ⌘Z của cửa sổ cùng một việc, không làm hai lần. Số liệu hư cấu.
@MainActor
@Suite(.serialized)
struct AppLandFormParcelUndoTests {
    private func figures(_ draft: LandFormDraft) -> [String] {
        draft.rows.filter { !$0.isBlank }.map { "\($0.sheet)/\($0.number)/\($0.area)" }
    }

    private func bed() async throws -> (AppModel, LandFormDraft) {
        let model = try await LandFormBed.prepare()
        let batch = try await LandFormBed.formBatch(model, name: "hoan-tac-\(UUID().uuidString.prefix(6))")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.tableForm(count: 4))
        return (model, try LandFormBed.open(model, batch: batch.id, id: id))
    }

    /// Bộ hoàn tác như của cửa sổ, mỗi việc một nhóm.
    private func manager() -> UndoManager {
        let undo = UndoManager()
        undo.groupsByEvent = false
        return undo
    }

    private func grouped(_ undo: UndoManager, _ work: () -> Void) {
        undo.beginUndoGrouping()
        work()
        undo.endUndoGrouping()
    }

    @Test func undoButtonPutsTheRemovedParcelBackInPlace() async throws {
        let (_, draft) = try await bed()
        let before = figures(draft)
        let second = draft.rows[1]
        draft.removeRow(second.id)
        #expect(figures(draft) == [before[0]] + before[2...])
        #expect(draft.parcelUndo?.title == "Đã bỏ thửa \(second.number) tờ \(second.sheet)")
        draft.undoParcelChange()
        #expect(figures(draft) == before)
        #expect(draft.rows[1] == second, "Trả lại đúng dòng cũ, cả địa chỉ, loại đất của nó")
        #expect(draft.parcelUndo == nil)
        #expect(draft.rows.last?.isBlank == true, "Vẫn còn dòng trống cuối bảng để gõ")
    }

    @Test func laterEditsSurviveUndoingARemoval() async throws {
        let (_, draft) = try await bed()
        let first = draft.rows[0]
        draft.removeRow(first.id)
        draft.setCell(draft.rows[1].id, .area, to: "999")
        draft.undoParcelChange()
        #expect(draft.rows[0] == first)
        #expect(draft.rows[2].area == "999", "Sửa sau lần bỏ vẫn giữ")
    }

    @Test func commandZUndoesAndRedoesARemoval() async throws {
        let (_, draft) = try await bed()
        let undo = manager()
        draft.undoManager = undo
        let before = figures(draft)
        let third = draft.rows[2]
        grouped(undo) { draft.removeRow(third.id) }
        #expect(undo.canUndo && undo.undoActionName == draft.parcelUndo?.title)
        undo.undo()
        #expect(figures(draft) == before)
        #expect(draft.parcelUndo == nil, "Hoàn tác bằng ⌘Z thì dòng Hoàn tác dưới bảng cũng ẩn")
        #expect(undo.canRedo)
        undo.redo()
        #expect(!draft.rows.contains { $0.id == third.id })
        undo.undo()
        #expect(figures(draft) == before)
    }

    @Test func buttonAndCommandZDoNotUndoTwice() async throws {
        let (_, draft) = try await bed()
        let undo = manager()
        draft.undoManager = undo
        let before = figures(draft)
        grouped(undo) { draft.removeRow(draft.rows[0].id) }
        draft.undoParcelChange()
        #expect(figures(draft) == before)
        #expect(!undo.canUndo, "Nút đã dùng đúng việc trên cùng của ⌘Z")
        #expect(undo.canRedo)
    }

    @Test func pastingOverTheTableCanBeUndone() async throws {
        let (_, draft) = try await bed()
        let undo = manager()
        draft.undoManager = undo
        let before = figures(draft)
        let pasted = ParcelQuickEntry.parse("73 226 1205.4\n73 396 1106.8")
        var count = 0
        grouped(undo) { count = draft.insert(pasted, replacing: true) }
        #expect(count == 2)
        #expect(figures(draft) == ["73/226/1.205,4", "73/396/1.106,8"])
        #expect(draft.parcelUndo?.title == "Đã thay \(before.count) thửa bằng 2 thửa dán vào")
        draft.undoParcelChange()
        #expect(figures(draft) == before)
        undo.redo()
        #expect(figures(draft) == ["73/226/1.205,4", "73/396/1.106,8"], "Làm lại thì dán lại")
    }

    @Test func appendingCanBeUndoneToo() async throws {
        let (_, draft) = try await bed()
        let before = figures(draft)
        draft.insert(ParcelQuickEntry.parse("9 1 10"), replacing: false)
        #expect(figures(draft).count == before.count + 1)
        #expect(draft.parcelUndo?.title == "Đã thêm 1 thửa")
        draft.undoParcelChange()
        #expect(figures(draft) == before)
    }

    @Test func blankRowRemovalOffersNothing() async throws {
        let (_, draft) = try await bed()
        let blank = try #require(draft.rows.last)
        #expect(blank.isBlank)
        draft.removeRow(blank.id)
        #expect(draft.parcelUndo == nil)
    }

    @Test func undoLineExpires() async throws {
        let (_, draft) = try await bed()
        draft.removeRow(draft.rows[0].id)
        let undo = try #require(draft.parcelUndo)
        draft.dismissParcelUndo(undo)
        #expect(draft.parcelUndo == nil)
    }

    @Test func undoIsSaved() async throws {
        let (model, draft) = try await bed()
        let before = figures(draft)
        draft.removeRow(draft.rows[0].id)
        draft.undoParcelChange()
        try await LandFormBed.wait("ghi xuống kho") {
            let stored = try? await LandFormBed.stored(model, draft.batchID, draft.caseID)
            return stored?.form?.form.filledParcels.map { "\($0.sheet)/\($0.number)/\($0.area)" } == before
        }
    }

    /// Bảng hiện dòng "Đã bỏ thửa … · Hoàn tác" ngay dưới, trong cửa sổ ẩn.
    @Test func undoLineShowsUnderTheTable() async throws {
        let (_, draft) = try await bed()
        draft.removeRow(draft.rows[0].id)
        let window = try await LandFormBed.host(LandFormParcelTable(draft: draft, addressChoices: []).padding(14),
                                                size: NSSize(width: 480, height: 520))
        defer { window.orderOut(nil) }
        try await LandFormBed.settle(window, ticks: 8)
        if let folder = ProcessInfo.processInfo.environment["LANDFORM_SHOTS"] {
            try LandFormBed.snapshot(window, to: URL(fileURLWithPath: folder).appendingPathComponent("hoan-tac-480.png"))
        }
        // Nút kiểu liên kết do SwiftUI tự vẽ, không phải NSButton: đo bằng chiều cao, dòng Hoàn tác làm bảng cao thêm.
        let with = NSHostingController(rootView: LandFormParcelTable(draft: draft, addressChoices: []))
            .sizeThatFits(in: NSSize(width: 480, height: 2000)).height
        let undo = try #require(draft.parcelUndo)
        draft.dismissParcelUndo(undo)
        let without = NSHostingController(rootView: LandFormParcelTable(draft: draft, addressChoices: []))
            .sizeThatFits(in: NSSize(width: 480, height: 2000)).height
        #expect(with > without + 10, "Cao \(with) khi có dòng Hoàn tác, \(without) khi không")
    }
}
