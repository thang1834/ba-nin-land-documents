import AppKit
import SwiftUI
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process; cần `AppLandFormSupport.swift`.
///
/// Dòng đơn vừa thêm bằng "Đơn mới" phải cao bằng các dòng khác và ô nội dung khớp dòng. Lỗi cũ (1.0.81): bấm Đơn mới lúc đang
/// mở một đơn thì bảng không đo lại dòng mới, dòng giữ chiều cao mặc định 24 pt trong khi nội dung cao 31,5 pt, nên vùng chọn
/// thấp hơn và chữ lệch xuống. Đo trên cửa sổ chính thật, ẩn và không lấy focus.
@MainActor
@Suite(.serialized)
struct AppNewFormRowTests {
    private func openWindow(_ model: AppModel) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: 1180, height: 780)
        let window = LandFormHiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                          backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.appearance = NSAppearance(named: .aqua)
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await LandFormBed.settle(window, ticks: 40)
        return window
    }

    /// Danh sách hồ sơ ở cột giữa: bảng đầu tiên nằm bên phải thanh bên.
    private func caseTable(_ window: NSWindow) throws -> NSTableView {
        let content = try #require(window.contentView)
        return try #require(LandFormBed.subviews(of: content).compactMap { $0 as? NSTableView }
            .first { $0.convert($0.bounds, to: nil).minX > 100 })
    }

    /// Mọi dòng cao bằng nhau và ô nội dung cao đúng bằng dòng của nó (ô cao hơn dòng là chữ bị đẩy lệch xuống).
    private func expectEvenRows(_ table: NSTableView, count: Int) throws {
        #expect(table.numberOfRows == count)
        let heights = (0..<table.numberOfRows).map { table.rect(ofRow: $0).height }
        let tall = heights.max() ?? 0
        #expect(heights.allSatisfy { abs($0 - tall) < 0.5 }, "chiều cao dòng: \(heights)")
        for row in 0..<table.numberOfRows {
            let view = try #require(table.rowView(atRow: row, makeIfNecessary: false))
            let cells = view.subviews.filter { String(describing: type(of: $0)).contains("CellView") }
            #expect(!cells.isEmpty && cells.allSatisfy { abs($0.frame.height - view.frame.height) < 0.5 },
                    "dòng \(row) cao \(view.frame.height), ô \(cells.map(\.frame.height))")
        }
    }

    /// Một ca mỗi tiến trình: các ca dùng chung `AppModel.shared`, ca sau sẽ có hai lô hôm nay và danh sách thành cả ngày.
    @Test func newFormWhileEditingAnotherKeepsRowsEven() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        // Lô hôm nay để "Đơn mới" dùng đúng lô này, không tạo lô khác.
        let batch = try await LandFormBed.formBatch(model, name: Naming.batchName(for: Date()))
        _ = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        var second = LandFormBed.filledForm()
        second.form.parcel.number = "124"
        let latest = try await LandFormBed.addCase(model, batch: batch.id, form: second)
        model.selection = .batch(batch.id)
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        // Đang gõ một đơn (cột nhập mở, nháp vừa đổi) rồi mới bấm Đơn mới: đúng lúc lỗi cũ xảy ra. Không mở đơn nào thì
        // bảng vẫn đo đúng, ca đó không bắt được lỗi.
        let draft = try LandFormBed.open(model, batch: batch.id, id: latest)
        try await LandFormBed.settle(window, ticks: 20)
        draft.record.form.phone = "0911111111"
        try await LandFormBed.settle(window, ticks: 2)
        try expectEvenRows(try caseTable(window), count: 2)

        let created = await LandFormCases.create(in: model)
        #expect(created != nil)
        try await LandFormBed.settle(window, ticks: 40)
        try expectEvenRows(try caseTable(window), count: 3)
        if let shot = ProcessInfo.processInfo.environment["NEWFORM_SHOT"] {
            try LandFormBed.snapshot(window, to: URL(fileURLWithPath: shot))
        }
    }
}
