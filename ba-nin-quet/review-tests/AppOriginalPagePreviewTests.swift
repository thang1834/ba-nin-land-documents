import AppKit
import CoreText
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. PDF giả, không camera.
///
/// Xem trước khi căn mép chỉ đổi phần xem của trang đang mở. Khác "Giữ khổ trang gốc", lựa chọn được lưu vào lô
/// và làm tăng revision, nên bật tắt để xem thử từng khiến lô bị coi là đã đổi.
/// Mép đánh dấu màu đỏ sẫm nằm trong dải nền tối: bản căn mép bỏ đi, bản gốc còn thấy.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor private var startupFinished = false

private let scanWidth = 2032, scanHeight = 1427

/// Giấy gần kín khung, dải nền tối ở ba cạnh, mép trái có dấu đỏ sẫm trong dải nền.
private func scan(band: Bool, label: String) -> CGImage {
    let c = CGContext(data: nil, width: scanWidth, height: scanHeight, bitsPerComponent: 8, bytesPerRow: 0,
                      space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    c.setFillColor(gray: band ? 0.05 : 0.96, alpha: 1)
    c.fill(CGRect(x: 0, y: 0, width: scanWidth, height: scanHeight))
    c.setFillColor(gray: 0.96, alpha: 1)
    c.fill(band ? CGRect(x: 18, y: 14, width: scanWidth - 18, height: scanHeight - 28) : CGRect(x: 0, y: 0, width: scanWidth, height: scanHeight))
    if band {
        c.setFillColor(red: 0.24, green: 0.04, blue: 0.04, alpha: 1)
        c.fill(CGRect(x: 2, y: 300, width: 12, height: 800))
    }
    let attrs = [NSAttributedString.Key.font: CTFontCreateWithName("Helvetica" as CFString, 60, nil), .foregroundColor: NSColor.black]
    c.textPosition = CGPoint(x: 300, y: 700)
    CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: label, attributes: attrs)), c)
    return c.makeImage()!
}

private func jpeg(_ image: CGImage) -> Data {
    let out = NSMutableData()
    let d = CGImageDestinationCreateWithData(out, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(d, image, [kCGImageDestinationLossyCompressionQuality: 0.95] as CFDictionary)
    CGImageDestinationFinalize(d)
    return out as Data
}

/// Mỗi ảnh một trang, ảnh phủ kín trang, không có lớp chữ.
private func pdf(_ images: [CGImage]) -> Data {
    let out = NSMutableData()
    var box = CGRect(x: 0, y: 0, width: 842, height: 842.0 * CGFloat(scanHeight) / CGFloat(scanWidth))
    let c = CGContext(consumer: CGDataConsumer(data: out)!, mediaBox: &box, nil)!
    for image in images {
        c.beginPDFPage(nil)
        let data = jpeg(image)
        let embedded = CGImage(jpegDataProviderSource: CGDataProvider(data: data as CFData)!, decode: nil, shouldInterpolate: true, intent: .defaultIntent)!
        c.draw(embedded, in: box)
        c.endPDFPage()
    }
    c.closePDF()
    return out as Data
}

/// Số điểm đỏ sẫm và điểm giữa theo chiều ngang, trên bản dựng thật của trang.
private func marks(on page: PDFPage) -> (count: Int, meanX: Double, width: Int, height: Int) {
    let thumb = page.thumbnail(of: NSSize(width: 1600, height: 1600), for: .mediaBox)
    var rect = NSRect(origin: .zero, size: thumb.size)
    let image = thumb.cgImage(forProposedRect: &rect, context: nil, hints: nil)!
    let w = image.width, h = image.height
    var px = [UInt8](repeating: 0, count: w * h * 4)
    let c = CGContext(data: &px, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                      bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    c.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
    var count = 0, sum = 0
    for y in 0..<h { for x in 0..<w {
        let i = (y * w + x) * 4
        if px[i] > 35, px[i] < 110, Int(px[i]) - Int(px[i + 1]) > 25 { count += 1; sum += x }
    } }
    return (count, count == 0 ? 0 : Double(sum) / Double(count) / Double(w), w, h)
}

@Suite(.serialized) struct AppOriginalPagePreviewTests {
    private static let draft = "XZ 34567891"

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        var settings = UserDefaults.standard.volatileDomain(forName: UserDefaults.argumentDomain)
        settings["exportFolder"] = root + "/Export"
        UserDefaults.standard.setVolatileDomain(settings, forName: UserDefaults.argumentDomain)
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let model = AppModel.shared
        if !startupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            startupFinished = true
        }
        return model
    }

    private struct Fixture {
        let batch: UUID, fitted: UUID, plain: UUID
    }

    /// Hồ sơ đã có tên: `fitted` có hai trang PDF bị căn mép, `plain` là PDF kín trang, không có gì để căn.
    @MainActor private func fixture(_ model: AppModel, name: String) async throws -> Fixture {
        let store = model.store
        let batch = try await store.createBatch(name: name)
        let pages = try ScanImport.payloads(fromPDF: pdf([scan(band: true, label: "TRANG MOT"), scan(band: true, label: "TRANG HAI")]))
        let fitted = try await store.commit(pages: pages, to: .newCase(batchID: batch.id)).caseID
        _ = try await store.setSerial(batchID: batch.id, caseID: fitted, serial: Serial("AB 00000001"), status: .confirmed)
        let flat = try ScanImport.payloads(fromPDF: pdf([scan(band: false, label: "KIN TRANG"), scan(band: false, label: "KIN TRANG HAI")]))
        let plain = try await store.commit(pages: flat, to: .newCase(batchID: batch.id)).caseID
        _ = try await store.setSerial(batchID: batch.id, caseID: plain, serial: Serial("AB 00000002"), status: .confirmed)
        await model.reload()
        model.selection = .batch(batch.id)
        return Fixture(batch: batch.id, fitted: fitted, plain: plain)
    }

    @MainActor private func openWindow(_ model: AppModel) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: 1280, height: 780)
        let window = HiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                  backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await pump(window)
        return window
    }

    @MainActor private func pump(_ window: NSWindow, ticks: Int = 20) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    private func subviews(of view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap { subviews(of: $0) } }

    @MainActor private func visiblePDFView(_ window: NSWindow) -> PDFView? {
        guard let content = window.contentView else { return nil }
        return subviews(of: content).compactMap { $0 as? PDFView }.first
    }

    @MainActor private func pdfView(_ window: NSWindow) throws -> PDFView {
        try #require(visiblePDFView(window), "Không có PDFView")
    }

    @MainActor private func shownIndex(_ window: NSWindow) throws -> Int? {
        let view = try pdfView(window)
        return view.currentPage.flatMap { view.document?.index(for: $0) }
    }

    @MainActor private func shownMarks(_ window: NSWindow) throws -> (count: Int, meanX: Double, width: Int, height: Int) {
        let view = try pdfView(window)
        return marks(on: try #require(view.currentPage))
    }

    /// Đợi tới khi trang đang hiện đúng trạng thái, hoặc hết giờ.
    @MainActor private func settle(_ window: NSWindow, marked: Bool) async throws {
        for _ in 0..<200 {
            try await pump(window, ticks: 2)
            if let page = visiblePDFView(window)?.currentPage, (marks(on: page).count > 100) == marked { break }
        }
        try await pump(window)
        // Trang đổi thì bản xem cũ được gỡ tới khi dựng xong, nên có lúc chưa có PDFView.
        for _ in 0..<100 where visiblePDFView(window) == nil { try await pump(window, ticks: 1) }
        let found = try shownMarks(window)
        #expect((found.count > 100) == marked)
    }

    /// Mở hồ sơ, đợi PDF và kết quả kiểm căn mép.
    @MainActor private func open(_ model: AppModel, _ id: UUID, page: Int = 0, _ window: NSWindow) async throws {
        model.selectedCase = id
        model.viewedKind = .gcn
        let content = try #require(window.contentView)
        for _ in 0..<150 where !subviews(of: content).contains(where: { $0 is PDFView }) { try await pump(window, ticks: 2) }
        try await pump(window)
        if page > 0 {
            let view = try pdfView(window)
            view.go(to: try #require(view.document?.page(at: page)))
            for _ in 0..<100 where try shownIndex(window) != page { try await pump(window, ticks: 1) }
            try await pump(window)
        }
    }

    /// Đợi đúng trang đang hiện: kết quả của trang trước có thể còn đó trong lúc trang này đang được kiểm.
    @MainActor private func awaitFit(_ model: AppModel, _ window: NSWindow) async throws -> UUID {
        for _ in 0..<300 {
            let index = try #require(try shownIndex(window))
            let shown = model.currentCase?.pages(model.viewedKind)[index].id
            if shown != nil, model.autoFittedPage == shown { break }
            try await pump(window, ticks: 1)
        }
        let index = try #require(try shownIndex(window))
        let page = try #require(model.currentCase?.pages(model.viewedKind)[index].id)
        #expect(model.autoFittedPage == page, "Trang có dải nền phải được nhận là bị căn mép")
        return page
    }

    @MainActor private func enter(_ text: String, _ window: NSWindow) async throws {
        let content = try #require(window.contentView)
        let box = try #require(subviews(of: content).compactMap { $0 as? NSTextField }.first { $0.placeholderString?.contains("Số seri") == true })
        box.stringValue = text
        box.delegate?.controlTextDidChange?(Notification(name: NSControl.textDidChangeNotification, object: box))
        try await pump(window)
    }

    @MainActor private func draftText(_ window: NSWindow) throws -> String {
        let content = try #require(window.contentView)
        return try #require(subviews(of: content).compactMap { $0 as? NSTextField }.first { $0.placeholderString?.contains("Số seri") == true }).stringValue
    }

    private func manifest(_ id: UUID) throws -> Data {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        return try Data(contentsOf: URL(fileURLWithPath: root).appendingPathComponent("Batches/\(id.uuidString)/manifest.json"))
    }

    @MainActor private func control(named label: String, in window: NSWindow) throws -> AnyObject? {
        var out: AnyObject?
        func walk(_ node: AnyObject, _ depth: Int) {
            guard out == nil, depth < 40 else { return }
            if let screen = node.accessibilityFrame?() as NSRect?, !screen.isEmpty {
                for attribute in ["accessibilityLabel", "accessibilityTitle", "accessibilityValue"] {
                    let selector = NSSelectorFromString(attribute)
                    guard node.responds(to: selector), let value = node.perform(selector)?.takeUnretainedValue() else { continue }
                    // SwiftUI có thể trả tiêu đề menu dưới dạng chữ có định dạng.
                    if (value as? NSAttributedString)?.string == label || value as? String == label {
                        out = node
                        return
                    }
                }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        let content = try #require(window.contentView)
        for view in subviews(of: content) where String(describing: Swift.type(of: view)).contains("HostingView") { walk(view, 0) }
        return out
    }

    @MainActor private func frame(of label: String, _ window: NSWindow) throws -> CGRect? {
        let node = try control(named: label, in: window)
        return (node?.accessibilityFrame?() as NSRect?)?.offsetBy(dx: -window.frame.minX, dy: -window.frame.minY)
    }

    /// Chọn mục từ menu AppKit thật để bắt lỗi nối nhầm với thao tác lưu khổ trang.
    @MainActor private func openOriginalFromMenu(_ window: NSWindow) async throws {
        let button = try #require(try control(named: "Chuyển", in: window))
        var selected = false
        let observer = NotificationCenter.default.addObserver(forName: NSMenu.didBeginTrackingNotification, object: nil, queue: .main) { note in
            guard let menu = note.object as? NSMenu else { return }
            RunLoop.main.perform(inModes: [.eventTracking, .default]) {
                if let index = menu.items.firstIndex(where: { $0.title == "Xem trước khi căn mép" }) {
                    menu.performActionForItem(at: index)
                    selected = true
                }
                menu.cancelTrackingWithoutAnimation()
            }
        }
        defer { NotificationCenter.default.removeObserver(observer) }
        try #require(button.accessibilityPerformPress?() == true)
        for _ in 0..<100 where !selected { try await pump(window, ticks: 1) }
        try #require(selected, "Không tìm được mục xem trước trong menu Chuyển")
    }

    @MainActor private func click(_ box: CGRect, _ window: NSWindow) throws {
        let point = CGPoint(x: box.midX, y: box.midY)
        for type in [NSEvent.EventType.leftMouseDown, .leftMouseUp] {
            let event = try #require(NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: ProcessInfo.processInfo.systemUptime,
                                                        windowNumber: window.windowNumber, context: nil, eventNumber: 0, clickCount: 1,
                                                        pressure: type == .leftMouseDown ? 1 : 0))
            window.sendEvent(event)
        }
    }

    // MARK: Khi nào có để so

    @MainActor @Test func theFixtureCutsTheMarkedEdgeOnExport() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-mau")
        let record = try #require(model.batches.first { $0.id == data.batch }?.cases.first { $0.id == data.fitted })
        let page = try #require(record.gcnPages.last)
        let url = await model.store.pageURL(batchID: data.batch, page: page)
        #expect(PaperFit.changesPage(at: url), "Mẫu thử phải thật sự bị căn mép")
        let other = try #require(model.batches.first { $0.id == data.batch }?.cases.first { $0.id == data.plain }?.gcnPages.first)
        #expect(!PaperFit.changesPage(at: await model.store.pageURL(batchID: data.batch, page: other)))
        model.selection = nil
    }

    @MainActor @Test func theActionIsOfferedOnlyWhereFittingChangesThePage() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-co-nut")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, window)
        let fitted = try await awaitFit(model, window)
        #expect(model.batches.first { $0.id == data.batch }?.cases.first { $0.id == data.fitted }?.gcnPages.first?.id == fitted)
        try await open(model, data.plain, window)
        for _ in 0..<100 where model.autoFittedPage != nil { try await pump(window, ticks: 1) }
        #expect(model.autoFittedPage == nil, "PDF kín trang không có gì để so")
        // Đã giữ khổ gốc thì không còn căn mép để so.
        try await open(model, data.fitted, window)
        _ = try await awaitFit(model, window)
        let record = try #require(model.currentCase)
        let page = try #require(record.gcnPages.first)
        _ = try await model.store.setKeepsFullPage(true, batchID: data.batch, caseID: record.id, kind: .gcn, pageIDs: [page.id])
        await model.reload()
        for _ in 0..<100 where model.autoFittedPage != nil { try await pump(window, ticks: 1) }
        #expect(model.autoFittedPage == nil)
        model.selection = nil
    }

    // MARK: Chỉ đổi phần xem

    @MainActor @Test func comparingShowsTheCutEdgeAndChangesNothing() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-chi-doc")
        let savedRevision = try await model.store.batch(data.batch).revision
        _ = try await model.store.markExported(data.batch, revision: savedRevision)
        _ = try await model.store.markUploaded(data.batch, revision: savedRevision)
        await model.reload()
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        window.setContentSize(NSSize(width: 1180, height: 620))
        window.appearance = NSAppearance(named: .darkAqua)
        try await open(model, data.fitted, page: 1, window)
        let page = try await awaitFit(model, window)
        #expect(page == model.currentCase?.gcnPages[1].id, "Đúng trang đang xem, trang 2")
        try await enter(Self.draft, window)
        let before = try manifest(data.batch)
        let revision = model.currentBatch?.revision, changed = model.currentBatch?.changedSinceExport
        let normal = try shownMarks(window)
        #expect(normal.count < 40, "Bản xuất đã bỏ mép đánh dấu, còn \(normal.count) điểm")

        try await openOriginalFromMenu(window)
        try await settle(window, marked: true)
        let original = try shownMarks(window)
        #expect(original.count > 400, "Bản trước khi căn mép phải thấy mép đánh dấu, có \(original.count) điểm")
        #expect(original.meanX < 0.05, "Mép đánh dấu nằm sát cạnh trái, thấy ở \(original.meanX)")
        #expect(try shownIndex(window) == 1, "Vẫn ở trang 2")
        #expect(try frame(of: "Về bản đã căn", window) != nil, "Phải có lối về")

        let back = try #require(try frame(of: "Về bản đã căn", window))
        try click(back, window)
        try await settle(window, marked: false)
        #expect(model.originalPreviewPage == nil)
        #expect(try shownMarks(window).count < 40)
        #expect(try shownIndex(window) == 1, "Quay về vẫn ở trang 2")
        #expect(try draftText(window) == Self.draft, "Bản nháp phải còn nguyên")
        #expect(try manifest(data.batch) == before, "Xem thử không được ghi gì vào lô")
        #expect(model.currentBatch?.revision == revision)
        #expect(model.currentBatch?.changedSinceExport == changed)
        #expect(model.currentBatch?.isUploaded == true)
        #expect(model.currentCase?.gcnPages.allSatisfy { $0.keepsFullPage == nil } == true, "Không được đổi lựa chọn lưu trong lô")
        model.selection = nil
    }

    /// Chỉ trang đang xem đổi, trang còn lại vẫn là bản xuất.
    @MainActor @Test func onlyTheComparedPageChanges() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-mot-trang")
        model.selectedCase = data.fitted
        let record = try #require(model.currentCase)
        let second = try #require(record.gcnPages.last)
        let document = try #require(await model.previewDocument(for: record, kind: .gcn, original: second.id))
        #expect(marks(on: try #require(document.page(at: 0))).count < 40, "Trang 1 vẫn phải là bản đã căn")
        #expect(marks(on: try #require(document.page(at: 1))).count > 400, "Trang 2 là bản gốc")
        model.selection = nil
    }

    // MARK: Đặt lại

    @MainActor @Test func goingToAnotherPageRestoresTheNormalPreview() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-doi-trang")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, page: 1, window)
        model.originalPreviewPage = try await awaitFit(model, window)
        try await settle(window, marked: true)
        let view = try pdfView(window)
        view.go(to: try #require(view.document?.page(at: 0)))
        for _ in 0..<150 where model.originalPreviewPage != nil { try await pump(window, ticks: 1) }
        #expect(model.originalPreviewPage == nil, "Đổi trang phải bỏ chế độ so")
        try await settle(window, marked: false)
        #expect(try shownIndex(window) == 0)
        #expect(try shownMarks(window).count < 40, "Trang kia phải về bản xuất")
        model.selection = nil
    }

    @MainActor @Test func changingTabOrCaseRestoresTheNormalPreview() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-doi-tab")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, window)
        model.originalPreviewPage = try await awaitFit(model, window)
        try await settle(window, marked: true)
        model.viewedKind = .gt
        #expect(model.originalPreviewPage == nil, "Đổi tab phải bỏ chế độ so")
        model.viewedKind = .gcn
        try await settle(window, marked: false)
        #expect(try shownMarks(window).count < 40)
        model.originalPreviewPage = try await awaitFit(model, window)
        try await settle(window, marked: true)
        model.selectedCase = data.plain
        #expect(model.originalPreviewPage == nil, "Đổi hồ sơ phải bỏ chế độ so")
        model.selection = nil
        #expect(model.originalPreviewPage == nil)
    }

    /// Lưu Giữ khổ trang gốc thật: file xuất giờ giữ cả trang, nên câu "file xuất vẫn theo bản đã căn" là sai.
    @MainActor @Test func savingKeepOriginalPageEndsTheComparison() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-luu-giu-kho")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, page: 1, window)
        let page = try await awaitFit(model, window)
        model.originalPreviewPage = page
        try await settle(window, marked: true)
        #expect(try frame(of: "Về bản đã căn", window) != nil)
        let record = try #require(model.currentCase)
        let shown = try #require(record.gcnPages.last)
        let revision = try #require(model.currentBatch?.revision)
        model.setKeepsFullPage(true, record: record, kind: .gcn, pages: [shown])
        for _ in 0..<200 where model.originalPreviewPage != nil { try await pump(window, ticks: 1) }
        try await pump(window)
        #expect(model.originalPreviewPage == nil, "Chế độ so phải tự thoát")
        #expect(try frame(of: "Về bản đã căn", window) == nil, "Không còn gì để quay về")
        #expect(model.currentBatch?.revision == revision + 1, "Lựa chọn lưu vào lô đúng một lần")
        #expect(model.currentCase?.gcnPages.last?.keepsFullPage == true)
        try await settle(window, marked: true)
        #expect(try shownMarks(window).count > 400, "Giờ bản xuất giữ cả trang nên vẫn thấy mép đánh dấu")
        #expect(try shownIndex(window) == 1)
        model.selection = nil
    }

    /// Quét lại trang giữ nguyên id, chỉ đổi file: phần so sánh của nguồn cũ không còn nghĩa gì.
    @MainActor @Test func replacingTheSourceAtTheSameIndexEndsTheComparison() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-thay-nguon")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, page: 1, window)
        let page = try await awaitFit(model, window)
        model.originalPreviewPage = page
        try await settle(window, marked: true)
        let fresh = try #require(try ScanImport.payloads(fromPDF: pdf([scan(band: true, label: "TRANG MOI")])).first)
        let batch = try #require(model.currentBatch)
        let target = ScanTarget.recapture(batchID: batch.id, caseID: data.fitted, kind: .gcn, pageID: page)
        _ = try await model.store.commit(pages: [fresh], to: target)
        await model.reload()
        #expect(model.currentCase?.gcnPages.last?.id == page, "Quét lại phải giữ nguyên id, nếu không ca này không kiểm gì")
        for _ in 0..<200 where model.originalPreviewPage != nil { try await pump(window, ticks: 1) }
        #expect(model.originalPreviewPage == nil, "Thay nguồn phải thoát chế độ so")
        try await settle(window, marked: false)
        #expect(try shownMarks(window).count < 40)
        model.selection = nil
    }

    /// Xóa trang làm trang khác trôi lên đúng chỗ: chế độ so không được đi theo vị trí.
    @MainActor @Test func deletingTheComparedPageEndsTheComparison() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-xoa-trang")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, window)
        let page = try await awaitFit(model, window)
        model.originalPreviewPage = page
        try await settle(window, marked: true)
        let record = try #require(model.currentCase)
        model.delete(record, kind: .gcn, page: try #require(record.gcnPages.first))
        for _ in 0..<200 where model.originalPreviewPage != nil { try await pump(window, ticks: 1) }
        #expect(model.originalPreviewPage == nil)
        model.selection = nil
    }

    /// Xoay là chỉnh của người dùng trên chính bản đang so: chế độ so phải còn nguyên.
    @MainActor @Test func rotatingWhileComparingKeepsTheComparison() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-xoay-khi-so")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, window)
        let page = try await awaitFit(model, window)
        model.originalPreviewPage = page
        try await settle(window, marked: true)
        let record = try #require(model.currentCase)
        model.rotate(record, kind: .gcn, page: try #require(record.gcnPages.first))
        for _ in 0..<200 where model.currentCase?.gcnPages.first?.rotation != 90 { try await pump(window, ticks: 1) }
        try await pump(window, ticks: 40)
        #expect(model.originalPreviewPage == page, "Xoay không làm chế độ so sai đi")
        #expect(try frame(of: "Về bản đã căn", window) != nil)
        #expect(try shownMarks(window).count > 400)
        model.selection = nil
    }

    /// Bấm liên tục: bản dựng cũ về sau không được đè lên trạng thái cuối.
    @MainActor @Test func rapidTogglingEndsOnTheLastChoice() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-bam-nhanh")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, window)
        let page = try await awaitFit(model, window)
        for _ in 0..<4 {
            model.originalPreviewPage = page
            try await pump(window, ticks: 1)
            model.originalPreviewPage = nil
            try await pump(window, ticks: 1)
        }
        try await settle(window, marked: false)
        try await pump(window, ticks: 60)
        #expect(try shownMarks(window).count < 40, "Trạng thái cuối là bản xuất")
        model.originalPreviewPage = page
        try await pump(window, ticks: 1)
        model.originalPreviewPage = nil
        try await pump(window, ticks: 1)
        model.originalPreviewPage = page
        try await settle(window, marked: true)
        try await pump(window, ticks: 60)
        #expect(try shownMarks(window).count > 400, "Trạng thái cuối là bản gốc")
        model.selection = nil
    }

    // MARK: Xoay và làm rõ

    @MainActor @Test func comparingKeepsManualRotation() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-xoay")
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try await open(model, data.fitted, window)
        var record = try #require(model.currentCase)
        let page = try #require(record.gcnPages.first)
        _ = try await model.store.rotatePage(batchID: data.batch, caseID: record.id, kind: .gcn, pageID: page.id)
        await model.reload()
        record = try #require(model.currentCase)
        let rotated = try #require(record.gcnPages.first)
        #expect(rotated.rotation == 90)
        let document = await model.previewDocument(for: record, kind: .gcn, original: rotated.id)
        let shown = try #require(document?.page(at: 0))
        let found = marks(on: shown)
        #expect(found.height > found.width, "Xoay 90 độ thì trang phải đứng")
        #expect(found.count > 400, "Bản gốc vẫn thấy mép đánh dấu sau khi xoay")
        model.selection = nil
    }

    @MainActor @Test func comparingKeepsTheEnhancementChoice() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "goc-lam-ro")
        model.selectedCase = data.fitted
        var record = try #require(model.currentCase)
        let page = try #require(record.gcnPages.first)
        _ = try await model.store.setEnhancement(.color1, batchID: data.batch, caseID: record.id, kind: .gcn, pageIDs: [page.id])
        await model.reload()
        record = try #require(model.currentCase)
        let enhanced = await model.previewDocument(for: record, kind: .gcn, enhanced: true, original: page.id)
        let plain = await model.previewDocument(for: record, kind: .gcn, enhanced: false, original: page.id)
        let first = try #require(enhanced?.page(at: 0)).dataRepresentation, second = try #require(plain?.page(at: 0)).dataRepresentation
        #expect(first != nil && first != second, "Bản gốc vẫn phải theo lựa chọn Làm rõ")
        #expect(model.currentCase?.gcnPages.first?.enhancement == .color1)
        model.selection = nil
    }
}
