import AppKit
import PDFKit
import SwiftUI
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Mở cửa sổ ẩn với hai lô cũ cùng seri, một lô trống và hai PDF nhập. Chỉ dùng dữ liệu giả.
@main @MainActor struct AppDayHeaderProbe {
    struct Failure: Error { let message: String }

    static func check(_ value: Bool, _ message: String) throws {
        guard value else { throw Failure(message: message) }
    }

    static func wait(_ label: String, _ ready: () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(10)
        while !ready() {
            guard ContinuousClock.now < deadline else { throw Failure(message: label) }
            try await Task.sleep(for: .milliseconds(15))
        }
    }

    static func main() {
        NSApplication.shared.setActivationPolicy(.prohibited)
        Task {
            do { try await run(); print("PASS one date, mixed legacy sources, exact working records and archived PDFs"); exit(0) }
            catch { print("FAIL", error); exit(1) }
        }
        NSApplication.shared.run()
    }

    private static func paper(pages: Int) throws -> Data {
        let bytes = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 220, height: 330)
        guard let sink = CGDataConsumer(data: bytes), let ctx = CGContext(consumer: sink, mediaBox: &box, nil) else {
            throw Failure(message: "Không tạo được PDF giả")
        }
        for i in 1...pages {
            ctx.beginPDFPage(nil)
            ctx.setFillColor(gray: CGFloat(i) / CGFloat(pages + 1), alpha: 1)
            ctx.fill(box)
            ctx.endPDFPage()
        }
        ctx.closePDF()
        return bytes as Data
    }

    private static func run() async throws {
        let fm = FileManager.default
        let root = fm.temporaryDirectory.appendingPathComponent("CodexDeskApp-one-day-" + UUID().uuidString)
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: root) }
        setenv("SMARTDOC_ROOT", root.path, 1)
        UserDefaults.standard.setVolatileDomain(["exportFolder": root.appendingPathComponent("Export").path],
                                               forName: UserDefaults.argumentDomain)
        let model = AppModel.shared
        try await wait("Khởi động") { model.currentBatch != nil }
        await model.reloadLibrary()
        let sheet = try ScanImport.payloads(fromPDF: paper(pages: 1))
        func working(_ name: String) async throws -> (Batch, UUID) {
            let batch = try await model.store.createBatch(name: name)
            let id = try await model.store.commit(pages: sheet, to: .newCase(batchID: batch.id)).caseID
            _ = try await model.store.commit(pages: sheet, to: .gt(batchID: batch.id, caseID: id))
            let ready = try await model.store.setSerial(batchID: batch.id, caseID: id, serial: Serial("XY 110001"), status: .confirmed)
            return (ready, id)
        }
        let (am, amCase) = try await working("3.11.31am")
        let (pm, pmCase) = try await working("03.11.2031PM-2")
        let empty = try await model.store.createBatch(name: "3.11.31-3")
        let custom = try await model.store.createBatch(name: "Nhóm AM thử")
        let next = try await model.store.createBatch(name: "4.11.31")
        await model.reload()
        let source = root.appendingPathComponent("Archive/3.11.31pm")
        try fm.createDirectory(at: source, withIntermediateDirectories: true)
        try paper(pages: 3).write(to: source.appendingPathComponent("XY 110001-GT.pdf"))
        try paper(pages: 2).write(to: source.appendingPathComponent("Giấy rời.pdf"))
        guard let imported = await model.importOldData(from: source)?.lotIDs.first else { throw Failure(message: "Thiếu lô nhập giả") }
        model.alert = nil
        let beforeAM = try await model.store.batch(am.id)
        let beforePM = try await model.store.batch(pm.id)
        model.selection = .batch(pm.id)
        let groups = model.dayGroups
        guard let day = groups.first(where: { $0.title == "03.11.31" }) else { throw Failure(message: "Thiếu ngày") }
        let ids = Set(day.sources.map(\.id))
        try check(groups.filter { $0.title == day.title }.count == 1, "Ngày bị lặp")
        try check(ids == [.batch(am.id), .batch(pm.id), .batch(empty.id), .imported(imported)], "Thiếu hoặc lẫn nguồn khác ngày")
        try check(groups.contains { $0.sources.contains { $0.id == .batch(custom.id) } && !$0.isDated }, "Lô tên riêng bị đổi ngày")
        try check(groups.contains { $0.sources.contains { $0.id == .batch(next.id) } && $0.title == "04.11.31" }, "Lẫn ngày liền sau")
        let calendar = Calendar(identifier: .gregorian)
        let date = Naming.batchDate(from: am.name)!
        let morning = calendar.date(bySettingHour: 9, minute: 0, second: 0, of: date)!
        let afternoon = calendar.date(bySettingHour: 15, minute: 0, second: 0, of: date)!
        try check(Naming.batchName(for: morning) == "03.11.31" && Naming.batchName(for: afternoon) == "03.11.31", "Tên tự động tách buổi")
        try check(model.defaultBatch(for: morning)?.id == model.defaultBatch(for: afternoon)?.id, "Qua trưa đổi lô mặc định")

        let host = NSHostingController(rootView: ContentView().environmentObject(model)
            .environmentObject(DriveManager.shared).environmentObject(UpdateManager.shared))
        host.sceneBridgingOptions = [.toolbars, .title]
        let window = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 1250, height: 760),
                              styleMask: [.titled, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isExcludedFromWindowsMenu = true
        window.contentViewController = host
        window.orderBack(nil)
        defer { window.orderOut(nil) }
        func views(_ v: NSView) -> [NSView] { [v] + v.subviews.flatMap(views) }
        func table() -> NSTableView? {
            let tables = views(host.view).compactMap { $0 as? NSTableView }
            guard tables.count >= 2 else { return nil }
            return tables.max { $0.convert(.zero, to: nil).x < $1.convert(.zero, to: nil).x }
        }
        try await wait("Mở nguồn nhập cùng ngày") { model.importedReports[imported] != nil && table() != nil }
        try await Task.sleep(for: .milliseconds(200))
        guard let list = table() else { throw Failure(message: "Thiếu bảng") }
        let count = list.numberOfRows
        let headers = (0..<count).filter { list.rowView(atRow: $0, makeIfNecessary: true)?.isGroupRowStyle == true }
        try check(count == 4 && headers.isEmpty, "Cần 4 hàng hồ sơ liền nhau, thấy \(count) hàng và \(headers.count) đầu nhóm")
        var visited: Set<DocumentRow> = []
        var reportPages: [String: Int] = [:]
        for i in 0..<count {
            list.selectRowIndexes(IndexSet(integer: i), byExtendingSelection: false)
            try await wait("Chọn hàng \(i)") { model.documentSelection.count == 1 && model.documentSelection.isDisjoint(with: visited) }
            guard let row = model.documentSelection.first else { throw Failure(message: "Mất lựa chọn") }
            visited.insert(row)
            if case .report(_, let rowID) = row {
                let wanted = rowID == "XY110001" ? 3 : 2
                try await wait("PDF hàng \(i)") { views(host.view).compactMap { $0 as? PDFView }.contains { $0.document?.pageCount == wanted } }
                try check(model.selection == .imported(imported), "PDF trỏ sai lô nhập")
                reportPages[rowID] = wanted
            }
        }
        try check(visited.contains(.record(batch: am.id, caseID: amCase)) && visited.contains(.record(batch: pm.id, caseID: pmCase)), "Hai hồ sơ trùng seri bị gộp mất")
        try check(Set(reportPages.values) == [2, 3], "Thiếu PDF rời hoặc GT")
        model.selection = .batch(empty.id)
        try await wait("Lô trống vẫn xem được cả ngày") { model.currentBatch?.id == empty.id && table()?.numberOfRows == 4 }
        let unchangedAM = try await model.store.batch(am.id)
        let unchangedPM = try await model.store.batch(pm.id)
        try check(unchangedAM == beforeAM && unchangedPM == beforePM, "Xem ngày đã sửa lô cũ")
    }
}
