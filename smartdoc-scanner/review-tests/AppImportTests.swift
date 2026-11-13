import AppKit
import CoreGraphics
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Dữ liệu giả.
/// Cửa sổ trong suốt, không lấy focus. Không mở NSOpenPanel: gọi thẳng `importOldData`.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

private func pdf(_ seed: String, pages: Int = 1) throws -> Data {
    let data = NSMutableData()
    var box = CGRect(x: 0, y: 0, width: 595, height: 842)
    let consumer = try #require(CGDataConsumer(data: data))
    let context = try #require(CGContext(consumer: consumer, mediaBox: &box, [kCGPDFContextTitle: seed] as CFDictionary))
    for _ in 0..<pages {
        context.beginPDFPage(nil)
        context.setFillColor(red: 0.9, green: 0.85, blue: 0.8, alpha: 1)
        context.fill(CGRect(x: 40, y: 40, width: 200, height: 200))
        context.endPDFPage()
    }
    context.closePDF()
    return data as Data
}

private func write(_ folder: URL, _ name: String, pages: Int = 1) throws {
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    try pdf(name, pages: pages).write(to: folder.appendingPathComponent(name))
}

private func settle(_ condition: @MainActor () -> Bool) async throws {
    let deadline = ContinuousClock.now + .seconds(15)
    while await !condition() {
        try #require(ContinuousClock.now < deadline, "Timed out")
        try await Task.sleep(for: .milliseconds(5))
    }
}

/// Cây giả: một lô hai mặt, một lô tên kiểu cũ, PDF tự do ở gốc, thư mục không có PDF.
private func tree(_ base: URL) throws -> URL {
    let source = base.appendingPathComponent("Kho cu \(UUID().uuidString)")
    try write(source.appendingPathComponent("5.11.26pm"), "AB 123456-GCN.pdf", pages: 2)
    try write(source.appendingPathComponent("5.11.26pm"), "AB 123456-GT.pdf", pages: 4)
    try write(source.appendingPathComponent("4.11.26am"), "CD 654321 - GCN.pdf", pages: 2)
    try write(source, "bang ke tu do.pdf", pages: 3)
    let map = source.appendingPathComponent("ban do/to 1")
    try FileManager.default.createDirectory(at: map, withIntermediateDirectories: true)
    try Data("x".utf8).write(to: map.appendingPathComponent("thua.dgn"))
    return source
}

@Suite(.serialized) struct AppImportTests {
    private let base = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-app-import-\(UUID().uuidString)")

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        try FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        let model = AppModel.shared
        try await settle { !model.isReceiving }
        return model
    }

    @MainActor private func openWindow(_ model: AppModel) async throws -> NSWindow {
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let view = ContentView().environmentObject(model).environmentObject(UpdateManager.shared).environmentObject(DriveManager.shared)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: 1280, height: 780)
        let window = HiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await pump(window)
        return window
    }

    @MainActor private func pump(_ window: NSWindow, ticks: Int = 25) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func subviews(of view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap { subviews(of: $0) } }

    @MainActor private func pdfView(_ window: NSWindow) throws -> PDFView {
        let content = try #require(window.contentView)
        return try #require(subviews(of: content).compactMap { $0 as? PDFView }.first, "Không có PDFView")
    }

    /// Phần tử trợ năng có nhãn đúng, đọc động vì node của SwiftUI không luôn nhận protocol.
    @MainActor private func element(_ label: String, role: String, in window: NSWindow) throws -> AnyObject? {
        var found: AnyObject?
        func walk(_ node: AnyObject, _ depth: Int) {
            guard found == nil, depth < 40 else { return }
            let name = (node.accessibilityRole?() as NSAccessibility.Role?)?.rawValue
            // Chữ tĩnh nằm ở value, nút nằm ở label.
            let getter = Selector(("accessibilityValue"))
            let value = node.responds(to: getter) ? node.perform(getter)?.takeUnretainedValue() as? String : nil
            if name == role, (node.accessibilityLabel?() as String?) == label || value == label { found = node; return }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        let content = try #require(window.contentView)
        for view in subviews(of: content) where String(describing: type(of: view)).hasPrefix("NSHostingView") { walk(view, 0) }
        return found
    }

    /// Trang đang hiện, tính từ 0.
    @MainActor private func page(_ window: NSWindow) throws -> Int? {
        let view = try pdfView(window)
        return view.currentPage.flatMap { view.document?.index(for: $0) }
    }

    /// Nhãn trang app đang hiện. Phải khớp trang PDFView, không chỉ khớp trang cuối.
    @MainActor private func pagerText(_ window: NSWindow, count: Int) throws -> String? {
        for index in 1...count where try element("Trang \(index)/\(count)", role: "AXStaticText", in: window) != nil {
            return "Trang \(index)/\(count)"
        }
        return nil
    }

    @MainActor private func press(_ label: String, role: String, in window: NSWindow) async throws {
        let node = try #require(try element(label, role: role, in: window), "Không có \(label)")
        // Giá trị trả về không đáng tin với nút chọn của SwiftUI; người gọi kiểm hiệu ứng thật.
        _ = node.accessibilityPerformPress?()
        try await pump(window)
    }

    @MainActor @Test func importThenViewEveryKindOfDocument() async throws {
        let model = try await prepare()
        let source = try tree(base)
        let report = try #require(await model.importOldData(from: source))
        #expect(report.lotsAdded == 3)
        #expect(report.filesAdded == 4)
        #expect(report.skippedFolders == 1)
        #expect(model.importedLots.map(\.name) == ["4.11.26am", "5.11.26pm", ImportLibrary.looseLotName])
        #expect(model.alert?.title == "Đã nhập dữ liệu cũ")
        #expect(model.alert?.message.contains("Nhập mới 4 PDF vào 3 lô.") == true)
        #expect(model.alert?.message.contains("1 thư mục không có PDF, đã bỏ qua.") == true)
        model.alert = nil
        #expect(!model.isImporting)
        #expect(model.currentBatch == nil, "Đang xem dữ liệu đã nhập thì không có lô để xuất")

        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        let lot = try #require(model.importedLots.first { $0.name == "5.11.26pm" })
        model.selection = .imported(lot.id)
        try await settle { model.currentLot?.name == "5.11.26pm" }
        let opened = try #require(model.currentLot)
        #expect(opened.isImported && !opened.temporary)
        #expect(opened.report.cases.map(\.key) == ["AB123456"])
        #expect(!opened.verifying, "Không chạy OCR trên dữ liệu đã nhập")

        model.selectedReportCase = "AB123456"
        try await pump(window)
        #expect(try pdfView(window).document?.pageCount == 2)
        #expect(try page(window) == 0, "GCN phải bắt đầu ở trang 1")
        #expect(try pagerText(window, count: 2) == "Trang 1/2")
        try await press("Trang sau", role: "AXButton", in: window)
        #expect(try page(window) == 1, "Một lần bấm tăng đúng một trang")
        #expect(try pagerText(window, count: 2) == "Trang 2/2")
        try await press("GT", role: "AXRadioButton", in: window)
        #expect(try pdfView(window).document?.pageCount == 4)
        #expect(try page(window) == 0, "GT phải bắt đầu ở trang 1 dù GCN đang ở trang 2")
        #expect(try pagerText(window, count: 4) == "Trang 1/4")
        try await press("Trang sau", role: "AXButton", in: window)
        #expect(try page(window) == 1)
        try await press("Trang sau", role: "AXButton", in: window)
        #expect(try page(window) == 2, "GT đang ở trang 3 để thử chuyển sang tài liệu khác")

        let loose = try #require(model.importedLots.first { $0.name == ImportLibrary.looseLotName })
        model.selection = .imported(loose.id)
        try await settle { model.currentLot?.name == ImportLibrary.looseLotName }
        let name = "bang ke tu do.pdf"
        #expect(model.currentLot?.report.otherFiles == [name])
        model.selectedReportCase = OpenedLot.looseID(name)
        try await pump(window)
        #expect(try pdfView(window).document?.pageCount == 3)
        #expect(try element("GT", role: "AXRadioButton", in: window) == nil, "PDF rời không có GCN/GT")
        #expect(try page(window) == 0, "PDF rời phải bắt đầu ở trang 1 dù tài liệu trước đang ở trang 3")
        #expect(try pagerText(window, count: 3) == "Trang 1/3")
        try await press("Trang sau", role: "AXButton", in: window)
        #expect(try page(window) == 1, "Một lần bấm tăng đúng một trang")
        #expect(try pagerText(window, count: 3) == "Trang 2/3")
        try await press("Trang trước", role: "AXButton", in: window)
        #expect(try page(window) == 0)
        // Người dùng tự lật trong PDFView: nhãn phải đi theo.
        try pdfView(window).goToNextPage(nil)
        try await pump(window)
        #expect(try pagerText(window, count: 3) == "Trang 2/3")

        // Nguồn biến mất như khi rút ổ, thư viện đọc lại vẫn đủ.
        try FileManager.default.removeItem(at: source)
        await model.reloadLibrary()
        #expect(model.importedLots.count == 3)
        model.selection = nil
        model.selection = .imported(lot.id)
        try await settle { model.currentLot?.name == "5.11.26pm" }
        model.selectedReportCase = "AB123456"
        try await pump(window)
        #expect(try pdfView(window).document?.pageCount != nil)
    }

    @MainActor @Test func importingAgainAddsNothing() async throws {
        let model = try await prepare()
        let source = base.appendingPathComponent("lap-lai")
        try write(source, "EF 111111-GCN.pdf", pages: 2)
        let first = try #require(await model.importOldData(from: source))
        #expect(first.filesAdded == 1)
        let count = model.importedLots.count
        let selected = model.selection
        let second = try #require(await model.importOldData(from: source))
        #expect(second.filesAdded == 0 && second.duplicates == 1)
        #expect(model.alert?.title == "Không có dữ liệu mới")
        #expect(model.importedLots.count == count)
        #expect(model.selection == selected)
        model.alert = nil
    }

    @MainActor @Test func newFilesRefreshTheOpenLot() async throws {
        let model = try await prepare()
        let source = base.appendingPathComponent("them-file")
        try write(source, "GH 111111-GCN.pdf", pages: 2)
        _ = await model.importOldData(from: source)
        try await settle { model.currentLot?.report.cases.count == 1 }
        try write(source, "GH 222222-GCN.pdf", pages: 2)
        _ = await model.importOldData(from: source)
        try await settle { model.currentLot?.report.cases.count == 2 }
        model.alert = nil
    }

    @MainActor @Test func importsDoNotOverlapOrRunDuringAnUpdate() async throws {
        let model = try await prepare()
        let source = base.appendingPathComponent("chan")
        try write(source, "HK 111111-GCN.pdf")
        model.isImporting = true
        #expect(model.isBusy, "Không được thay app khi đang nhập")
        #expect(await model.importOldData(from: source) == nil)
        model.isImporting = false
        model.updateInProgress = true
        #expect(await model.importOldData(from: source) == nil)
        model.updateInProgress = false
        #expect(!model.isImporting)
    }

    @MainActor @Test func openedLotShowsLoosePDFsInPlaceAndReturnsToScanning() async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "lo-gia-dang-quet")
        await model.reload()
        let imported = model.importedLots.count

        let source = base.appendingPathComponent("6.11.26am")
        try write(source, "LM 111111-GCN.pdf", pages: 2)
        try write(source, "tu do.pdf")
        model.open([source])
        try await settle { model.currentLotIndex != nil }
        let lot = try #require(model.currentLot)
        #expect(lot.temporary == false && !lot.isImported)
        #expect(lot.folder == source, "Mở lô đọc tại chỗ, không chép vào thư viện")
        let hit = try #require(model.documentSearchResults(for: "tu do.pdf").first { $0.source == .report(source) })
        model.selectSearchResult(hit)
        #expect(lot.looseFile(model.selectedReportCase) == source.appendingPathComponent("tu do.pdf"))
        #expect(model.importedLots.count == imported)
        #expect(FileManager.default.fileExists(atPath: source.appendingPathComponent("tu do.pdf").path))
        model.close(lot: lot)

        model.selection = .batch(batch.id)
        #expect(model.currentBatch?.id == batch.id)
        #expect(model.currentLot == nil)
    }

    @MainActor @Test func summaryNamesEveryOutcome() {
        var report = ImportReport()
        report.filesAdded = 2
        report.lotsAdded = 1
        report.duplicates = 3
        report.renamed = 1
        report.unreadable = 4
        report.skippedZips = 5
        report.skippedFiles = 6
        report.skippedFolders = 7
        report.stoppedByStorage = true
        report.failure = "x"
        let text = AppModel.importSummary(report)
        for part in ["2 PDF", "3 PDF đã có", "1 PDF trùng tên", "4 PDF không mở được", "5 ZIP", "6 file", "7 thư mục", "dung lượng"] {
            #expect(text.contains(part), "\(part)")
        }
        #expect(AppModel.importTitle(report) == "Nhập dữ liệu dừng giữa chừng")
    }
}

extension OpenedLot: Equatable {
    public static func == (a: OpenedLot, b: OpenedLot) -> Bool { a.folder == b.folder }
}
