import AppKit
import PDFKit
import SwiftUI
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Real list and click events in a private window, with synthetic working and imported records.
@main @MainActor struct AppFinderSelectionProbe {
    struct Failure: Error { let message: String }

    static func check(_ valid: Bool, _ message: String) throws {
        if !valid { throw Failure(message: message) }
    }

    static func wait(_ message: String, _ predicate: () -> Bool) async throws {
        for _ in 0..<200 {
            if predicate() { return }
            try await Task.sleep(for: .milliseconds(25))
        }
        throw Failure(message: message)
    }

    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        Task {
            do { try await run(); print("PASS session counts and native multiple selection"); exit(0) }
            catch { print("FAIL", error); exit(1) }
        }
        app.run()
    }

    static func run() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-select-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        setenv("SMARTDOC_ROOT", root.path, 1)
        UserDefaults.standard.setVolatileDomain(["exportFolder": root.appendingPathComponent("Export").path], forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        try await wait("startup") { model.currentBatch != nil }
        let bytes = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 280, height: 400)
        let pdf = CGContext(consumer: CGDataConsumer(data: bytes)!, mediaBox: &box, nil)!
        for _ in 0..<2 { pdf.beginPDFPage(nil); pdf.fill(box); pdf.endPDFPage() }
        pdf.closePDF()
        let pages = try ScanImport.payloads(fromPDF: bytes as Data)

        func makeBatch(_ name: String, codes: [String]) async throws -> UUID {
            let batch = try await model.store.createBatch(name: name)
            for code in codes {
                let record = try await model.store.commit(pages: pages, to: .newCase(batchID: batch.id))
                _ = try await model.store.commit(pages: pages, to: .gt(batchID: batch.id, caseID: record.caseID))
                _ = try await model.store.setSerial(batchID: batch.id, caseID: record.caseID, serial: Serial(code), status: .confirmed)
            }
            return batch.id
        }
        let pm = try await makeBatch("3.11.31PM-2", codes: ["AB 100001", "AB 100002", "AB 100003"])
        let am = try await makeBatch("3.11.31am", codes: ["AB 200001", "AB 200002"])
        let single = try await makeBatch("4.11.31", codes: ["AB 300001", "AB 300002"])
        await model.reload()
        let day = model.dayGroups.first { $0.sources.contains { $0.id == .batch(pm) } }!
        try check(day.title == "03.11.31" && Set(day.sources.map(\.id)) == [.batch(am), .batch(pm)],
                  "Morning, afternoon and numbered legacy names form one date")
        try check(day.sources.reduce(0) { $0 + $1.count } == 5, "Five cases across one day")
        let importedDir = root.appendingPathComponent("5.11.31")
        try FileManager.default.createDirectory(at: importedDir, withIntermediateDirectories: true)
        for name in ["CD 400001-GCN.pdf","CD 400001-GT.pdf","Ghi chú.pdf"] {
            try (bytes as Data).write(to: importedDir.appendingPathComponent(name))
        }
        _ = await model.importOldData(from: importedDir)
        model.alert = nil
        let archived = model.importedLots.first { $0.name == "5.11.31" }!
        let source = SidebarItem.imported(archived.id)
        try check(model.dayGroups.first { $0.sources.contains { $0.id == source } }?.title == "05.11.31", "Archive belongs to its date")
        model.selection = .batch(pm)
        let host = NSHostingController(rootView: ContentView().environmentObject(model)
            .environmentObject(DriveManager.shared).environmentObject(UpdateManager.shared))
        host.sceneBridgingOptions = [.toolbars, .title]
        let window = NSWindow(contentRect: CGRect(x: -4000, y: -4000, width: 1200, height: 850),
                              styleMask: [.titled,.resizable,.fullSizeContentView], backing: .buffered, defer: false)
        window.contentViewController = host
        let screen = NSScreen.main!.visibleFrame
        window.setFrame(CGRect(x: screen.minX + 10, y: screen.minY + 10, width: 1200, height: 850), display: false)
        let previousApp = NSWorkspace.shared.frontmostApplication
        window.alphaValue = 0.02
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        defer {
            window.orderOut(nil)
            if NSApp.isActive { previousApp?.activate(options: []) }
        }
        func views(_ view: NSView) -> [NSView] { [view] + view.subviews.flatMap(views) }
        func table() -> NSTableView? {
            let tables = views(host.view).compactMap { $0 as? NSTableView }
            return tables.count == 2 ? tables.max { $0.convert(.zero, to: nil).x < $1.convert(.zero, to: nil).x } : nil
        }
        func click(_ row: Int, flags: NSEvent.ModifierFlags = []) async throws {
            guard let list = table() else { throw Failure(message: "missing list") }
            list.scrollRowToVisible(row)
            let rect = list.rect(ofRow: row)
            let point = list.convert(CGPoint(x: rect.midX, y: rect.midY), to: nil)
            let t = ProcessInfo.processInfo.systemUptime
            for (type, delta) in [(NSEvent.EventType.leftMouseDown, 0.0), (.leftMouseUp, 0.03)] {
                let event = NSEvent.mouseEvent(with: type, location: point, modifierFlags: flags, timestamp: t + delta,
                                               windowNumber: window.windowNumber, context: nil, eventNumber: Int(t * 1000), clickCount: 1, pressure: type == .leftMouseUp ? 0 : 1)!
                NSApp.postEvent(event, atStart: false)
            }
            try await Task.sleep(for: .milliseconds(180))
        }
        try await wait("single day list") { window.isKeyWindow && table()?.numberOfRows == 5 }
        let allRows = Set(model.documentRows(in: .batch(pm)) + model.documentRows(in: .batch(am)))
        var rows: [DocumentRow] = []
        for i in 0..<5 {
            try await click(i)
            guard let row = model.documentSelection.first, allRows.contains(row) else { throw Failure(message: "Missing row at index \(i)") }
            rows.append(row)
        }
        try check(Set(rows) == allRows, "Every AM and PM working case is visible exactly once")
        try await click(1)
        try await click(3, flags: .shift)
        let range = Set(rows[1...3])
        try check(model.multipleRows == range, "Shift range across the daily list")
        try check(model.summary(for: model.multipleRows).footer == "Đã chọn 3 hồ sơ · 6 file", "Mixed source summary")
        try await click(0, flags: .command)
        try check(model.multipleRows == range.union([rows[0]]), "Command preserves range and adds a row")
        try await click(1, flags: .control)
        try check(model.multipleRows == range.subtracting([rows[1]]).union([rows[0]]), "Control removes a row")
        try await click(4, flags: .control)
        try check(model.multipleRows.contains(rows[4]), "Control adds a row")
        try await click(4)
        try check(model.documentSelection == [rows[4]] && model.selection == rows[4].source, "Single click opens the correct owning lot")

        model.selection = .batch(single)
        try await wait("single-source list") { table()?.numberOfRows == 2 }
        try await click(0); try await click(1, flags: .shift)
        try check(model.multipleRows == Set(model.documentRows(in: .batch(single))), "Single-batch range")
        let singleRows = model.documentRows(in: .batch(single))
        if case .record(_, let removed) = singleRows[0] {
            _ = try await model.store.deleteCase(batchID: single, caseID: removed)
            await model.reload()
            try await wait("Removed row drops out of the selection") {
                model.multipleRows.isEmpty && model.documentSelection == [singleRows[1]]
            }
        }
        model.selection = source
        try await wait("imported report") { model.currentLot != nil && table()?.numberOfRows == 3 }
        try await click(0); try await click(2, flags: .command)
        try check(model.summary(for: model.multipleRows).footer == "Đã chọn 2 mục · 3 file", "Report case and loose PDF")

        model.searchText = "AB 100001"
        try await wait("search results") { table()?.numberOfRows == 2 }
        try await click(0); try await click(1, flags: .control)
        try check(model.summary(for: model.multipleRows).footer == "Đã chọn 2 file", "Search file count")
        try await click(1)
        try check(model.searchDocument != nil && model.multipleRows.isEmpty, "Single file preview restored")
        try await click(1, flags: .control)
        try check(model.documentSelection.isEmpty && model.searchDocument == nil, "Toggle the last file off")
        table()!.selectAll(nil)
        try await wait("Select all search results") { model.multipleRows.count == 2 }
        model.searchText = "no-match-file"
        try check(model.documentSelection.isEmpty, "Clear selection on search change")
    }
}
