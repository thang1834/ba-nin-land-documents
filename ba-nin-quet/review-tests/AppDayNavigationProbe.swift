import AppKit
import PDFKit
import SwiftUI
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Standalone AppModelReview probe using synthetic PDFs and an off-screen window.
@main @MainActor struct AppDayNavigationProbe {
    struct Failure: Error { let message: String }

    static func wait(_ message: String, until ready: () -> Bool) async throws {
        for _ in 0..<250 {
            if ready() { return }
            try await Task.sleep(for: .milliseconds(20))
        }
        throw Failure(message: message)
    }

    static func check(_ success: Bool, _ message: String) throws {
        if !success { throw Failure(message: message) }
    }

    static func main() {
        let app = NSApplication.shared
        app.setActivationPolicy(.prohibited)
        Task {
            do { try await run(); print("PASS day grouping, day navigation, global filename search and exact PDF preview"); exit(0) }
            catch { print("FAIL", error); exit(1) }
        }
        app.run()
    }

    static func run() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexDeskApp-days-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        setenv("SMARTDOC_ROOT", root.path, 1)
        UserDefaults.standard.setVolatileDomain(["exportFolder": root.appendingPathComponent("Export").path], forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        try await wait("Initial batch") { model.currentBatch != nil }

        // The day on an imported folder matters, even though all imports are made today.
        let archive = root.appendingPathComponent("Archive")
        func add(_ name: String, _ file: String, pages: Int) throws {
            let folder = archive.appendingPathComponent(name)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let data = NSMutableData()
            var box = CGRect(x: 0, y: 0, width: 595, height: 842)
            let pdf = CGContext(consumer: CGDataConsumer(data: data)!, mediaBox: &box, nil)!
            for i in 0..<pages {
                pdf.beginPDFPage(nil)
                pdf.fill(CGRect(x: 0, y: 0, width: 15 + i, height: 10))
                pdf.endPDFPage()
            }
            pdf.closePDF()
            try (data as Data).write(to: folder.appendingPathComponent(file))
        }
        try add("30.10.26am", "Bản đồ thửa đất.pdf", pages: 1)
        try add("3.11.26am", "AA 111111-GCN.pdf", pages: 2)
        try add("3.11.26pm", "BB 222222-GT.pdf", pages: 4)
        try add("3.11.26pm", "BB 222222 - GT.pdf", pages: 3)
        let batch = try await model.store.createBatch(name: "3.11.26pm-2")
        await model.reload()
        _ = await model.importOldData(from: archive)
        model.alert = nil
        model.selection = .batch(batch.id)
        func source(_ name: String) -> DaySource {
            DaySource(id: .batch(UUID()), name: name, count: 1, icon: "tray")
        }
        let ordered = DayGroup.group([source("31.12.25am"), source("1.1.26pm-2"), source("1.1.26am"), source("Lô riêng")])
        try check(ordered.map(\.title) == ["01.01.26", "31.12.25", "Lô riêng"], "Year boundary and undated lot")
        let icons = DayGroup.group([
            DaySource(id: .imported(UUID()), name: "2.11.26am", count: 4, icon: "archivebox"),
            DaySource(id: .batch(UUID()), name: "1.11.26am", count: 1, icon: "checkmark.icloud"),
            source("3.11.26am"), source("3.11.26pm"), source("Lô riêng")
        ]).map(\.icon)
        try check(icons == ["calendar", "calendar", "calendar", "tray"], "Day rows share one icon; undated lots keep theirs")
        let legacyDate = Naming.batchDate(from: batch.name)!
        try check(model.defaultBatch(for: legacyDate)?.id == batch.id, "Resume an existing date-named batch")
        let groups = model.dayGroups
        guard let group = groups.first(where: { $0.sources.contains { $0.id == .batch(batch.id) } }),
              let earlier = groups.firstIndex(where: { $0.title == "30/10/2026" }),
              let later = groups.firstIndex(where: { $0.id == group.id })
        else { throw Failure(message: "Missing days") }
        try check(later < earlier && group.title == "03.11.26" && group.sources.count == 3, "Grouped/sorted dates")
        let archived = group.sources.filter { !$0.isBatch }
        try check(archived.reduce(0) { $0 + $1.count } == 3, "Both sessions are included")

        let host = NSHostingController(rootView: ContentView().environmentObject(model)
            .environmentObject(DriveManager.shared).environmentObject(UpdateManager.shared))
        host.sceneBridgingOptions = [.toolbars, .title]
        let window = NSWindow(contentRect: CGRect(x: -4000, y: -4000, width: 1200, height: 720),
                              styleMask: [.titled, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.contentViewController = host
        window.orderBack(nil)
        defer { window.orderOut(nil) }

        func allViews(_ view: NSView) -> [NSView] { [view] + view.subviews.flatMap(allViews) }
        func views<T: NSView>(_ type: T.Type) -> [T] { allViews(window.contentView!.superview!).compactMap { $0 as? T } }
        func tables() -> [NSTableView] { views(NSTableView.self).sorted { $0.convert(.zero, to: nil).x < $1.convert(.zero, to: nil).x } }
        try await wait("Daily table contains the two archive cases") {
            tables().count == 2 && tables()[1].numberOfRows == 2
        }
        try await wait("Day loaded both imported lots") { archived.allSatisfy {
            guard case .imported(let id) = $0.id else { return false }
            return model.importedReports[id] != nil
        } }
        // Sau khi báo cáo về, bảng thay hàng đang tải bằng hồ sơ thật ở lượt cập nhật giao diện kế tiếp.
        try await Task.sleep(for: .milliseconds(180))
        let list = tables()[1]
        var seen: Set<String> = []
        for i in 0..<list.numberOfRows {
            list.selectRowIndexes(IndexSet(integer: i), byExtendingSelection: false)
            try await wait("Day row opens the owning lot") {
                guard let report = model.selectedReportCase, let lot = model.currentLot else { return false }
                return !seen.contains(report) && lot.report.cases.contains(where: { $0.id == report })
            }
            seen.insert(model.selectedReportCase!)
        }
        try check(seen == ["AA111111", "BB222222"], "Both legacy sessions resolve independently")

        try await wait("Visible search field") { views(NSSearchField.self).first != nil }
        let field = views(NSSearchField.self)[0]
        func enter(_ text: String) {
            field.stringValue = text
            field.delegate?.controlTextDidChange?(.init(name: NSControl.textDidChangeNotification, object: field))
        }
        enter("bb222222")
        try await wait("Typing a filename shows both distinct files") {
            model.searchText == "bb222222" && tables().count == 2 && tables()[1] !== list && tables()[1].numberOfRows == 2
        }
        let filenames = model.documentSearchResults(for: model.searchText).map(\.filename)
        for (index, filename) in filenames.enumerated() {
            tables()[1].selectRowIndexes(IndexSet(integer: index), byExtendingSelection: false)
            try await wait("Search must display the exact GT file " + filename) {
                model.reportKind == .gt && views(PDFView.self).first?.document?.documentURL?.lastPathComponent == filename
            }
        }
        enter("ban do thua dat")
        try await wait("Global accent-insensitive loose-file match") {
            model.searchText == "ban do thua dat" && tables()[1].numberOfRows == 1
        }
        tables()[1].selectRowIndexes(IndexSet(integer: 0), byExtendingSelection: false)
        try await wait("PDF on a different day") {
            model.currentLot?.name == "30.10.26am" && views(PDFView.self).first?.document?.documentURL?.lastPathComponent == "Bản đồ thửa đất.pdf"
        }
        enter("missing-file-456")
        try await wait("No-match query clears the previous preview") {
            model.isSearching && tables().count == 1 && views(PDFView.self).isEmpty
        }
        enter("")
        try await wait("Clearing search restores the selected day") {
            !model.isSearching && model.currentLot?.name == "30.10.26am" && tables().count == 2
        }

        // Leave a global search by clicking a different date in the sidebar.
        enter("bb222222")
        try await wait("Re-entering search") { model.isSearching && tables()[1].numberOfRows == 2 }
        let sidebar = tables()[0]
        let dayRow = sidebar.numberOfRows - groups.count + later
        sidebar.selectRowIndexes(IndexSet(integer: dayRow), byExtendingSelection: false)
        try await wait("Selecting the November day exits search and selects its working batch") {
            !model.isSearching && model.currentBatch?.id == batch.id && tables().count == 2
        }
    }
}
