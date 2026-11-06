import AppKit
import CoreGraphics
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run alone, one suite per process: mở cửa sổ thứ hai sau khi bật NSApplication + AX làm trình chạy test
/// dừng run loop chính và thoát mã 0 giữa chừng. Dữ liệu giả.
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

@Suite(.serialized) struct AppScanPageTests {
    private let base = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-app-scan-page-\(UUID().uuidString)")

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

    @MainActor private func page(_ window: NSWindow) throws -> Int? {
        let view = try pdfView(window)
        return view.currentPage.flatMap { view.document?.index(for: $0) }
    }

    /// Từng quy tắc của Coordinator, kiểm riêng vì trong ca đổi tài liệu các lớp che cho nhau.
    @MainActor @Test func pageCallbackRules() async throws {
        let document = try #require(PDFDocument(data: try pdf("ba trang", pages: 3)))
        let other = try #require(PDFDocument(data: try pdf("khac", pages: 3)))
        let view = PDFView()
        view.document = document
        view.go(to: try #require(document.page(at: 1)))
        #expect(view.currentPage.flatMap { document.index(for: $0) } == 1)

        final class Box { var value = 0 }
        let box = Box()
        let binding = Binding(get: { box.value }, set: { box.value = $0 })
        let coordinator = PDFKitView.Coordinator(PDFKitView(document: document, pageIndex: binding))
        let note = Notification(name: .PDFViewPageChanged, object: view)
        func drain() async throws { try await Task.sleep(for: .milliseconds(30)) }

        // Người dùng lật trang: state đi theo.
        coordinator.pageChanged(note)
        try await drain()
        #expect(box.value == 1)

        // Thông báo phát ra trong lúc đang áp state: bỏ.
        box.value = 0
        coordinator.isApplying = true
        coordinator.pageChanged(note)
        coordinator.isApplying = false
        try await drain()
        #expect(box.value == 0)

        // Người dùng bấm trong lúc closure đang chờ: lần bấm phải thắng.
        box.value = 0
        coordinator.pageChanged(note)
        box.value = 2
        try await drain()
        #expect(box.value == 2)

        // Tài liệu đổi trong lúc chờ.
        box.value = 0
        coordinator.pageChanged(note)
        coordinator.parent = PDFKitView(document: other, pageIndex: binding)
        try await drain()
        #expect(box.value == 0)
        coordinator.parent = PDFKitView(document: document, pageIndex: binding)

        // Trang đổi trong lúc chờ: giá trị đã chụp không còn đúng.
        box.value = 0
        coordinator.pageChanged(note)
        view.go(to: try #require(document.page(at: 2)))
        try await drain()
        #expect(box.value == 0)
    }

    /// PDFKitView dùng chung: màn hình quét cũng phải về trang 1 khi đổi GCN/GT.
    @MainActor @Test func scanDetailStartsEachDocumentOnItsFirstPage() async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "lo-gia-trang")
        let source = base.appendingPathComponent("quet")
        try write(source, "GCN.pdf", pages: 2)
        try write(source, "GT.pdf", pages: 4)
        func commit(_ name: String, _ target: ScanTarget) async throws -> UUID {
            let pages = try ScanImport.payloads(fromFile: source.appendingPathComponent(name))
            return try await model.store.commit(pages: pages, to: target).caseID
        }
        let caseID = try await commit("GCN.pdf", .newCase(batchID: batch.id))
        _ = try await commit("GT.pdf", .gt(batchID: batch.id, caseID: caseID))
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = caseID
        model.viewedKind = .gcn
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await pump(window)
        let view = try pdfView(window)
        #expect(view.document?.pageCount == 2)
        view.goToNextPage(nil)
        try await pump(window)
        #expect(try page(window) == 1)
        model.viewedKind = .gt
        try await pump(window, ticks: 40)
        #expect(try pdfView(window).document?.pageCount == 4)
        #expect(try page(window) == 0, "GT phải bắt đầu ở trang 1 dù GCN đang ở trang 2")
    }
}
