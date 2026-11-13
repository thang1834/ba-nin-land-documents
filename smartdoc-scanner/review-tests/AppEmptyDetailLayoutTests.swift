import AppKit
import CoreGraphics
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả, không camera.
///
/// Tab trống từng làm thanh số seri và hai tab tụt xuống giữa cửa sổ, vì nội dung trống không chiếm hết chiều cao.
/// Đo trên cửa sổ SwiftUI thật, ẩn và không lấy focus. Vị trí đọc từ cây trợ năng, đổi về gốc trên trái của cửa sổ.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor private var startupFinished = false

@Suite(.serialized) struct AppEmptyDetailLayoutTests {
    /// 672 là chiều cao nhỏ nhất thật: `minHeight` 620 của nội dung cộng toolbar 52 pt.
    private static let sizes = [NSSize(width: 1180, height: 672), NSSize(width: 1280, height: 780), NSSize(width: 1600, height: 900)]
    /// Toolbar cao 52 pt. Hàng số seri phải nằm ngay dưới, không phụ thuộc chiều cao cửa sổ.
    private static let headerLimit: CGFloat = 120
    private static let bottomBar: CGFloat = 48
    private static let fullCase = "AB 00000001", gcnOnly = "AB 00000002", gtOnly = "AB 00000003", deleteLabel = "Xóa hồ sơ"

    private struct Fixture {
        let batch: UUID
        let full: UUID, gcnOnly: UUID, gtOnly: UUID
    }

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let model = AppModel.shared
        if !startupFinished {
            for _ in 0..<500 where model.selection == nil { try await Task.sleep(for: .milliseconds(10)) }
            await model.reloadLibrary()
            startupFinished = true
        }
        return model
    }

    private func photo() throws -> Data {
        let c = try #require(CGContext(data: nil, width: 1200, height: 840, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.93, green: 0.86, blue: 0.84, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 1200, height: 840))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    /// Ba hồ sơ: đủ cả hai loại, thiếu GT, thiếu GCN.
    @MainActor private func fixture(_ model: AppModel, name: String) async throws -> Fixture {
        let store = model.store
        let batch = try await store.createBatch(name: name)
        let page = PagePayload(jpeg: try photo(), width: 1200, height: 840)
        let full = try await store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
        _ = try await store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: full))
        _ = try await store.setSerial(batchID: batch.id, caseID: full, serial: Serial(Self.fullCase), status: .confirmed)
        let gcnOnly = try await store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
        _ = try await store.setSerial(batchID: batch.id, caseID: gcnOnly, serial: Serial(Self.gcnOnly), status: .confirmed)
        let gtOnly = try await store.commit(pages: [page, page], to: .newCaseFromGT(batchID: batch.id)).caseID
        _ = try await store.setSerial(batchID: batch.id, caseID: gtOnly, serial: Serial(Self.gtOnly), status: .confirmed)
        await model.reload()
        model.selection = .batch(batch.id)
        return Fixture(batch: batch.id, full: full, gcnOnly: gcnOnly, gtOnly: gtOnly)
    }

    @MainActor private func openWindow(_ model: AppModel, size: NSSize) async throws -> NSWindow {
        let view = ContentView()
            .environmentObject(model)
            .environmentObject(UpdateManager.shared)
            .environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
        let controller = NSHostingController(rootView: view)
        controller.sceneBridgingOptions = [.toolbars, .title]
        let visible = try #require(NSScreen.main).visibleFrame
        let frame = NSRect(origin: CGPoint(x: visible.minX + 10, y: visible.minY + 10), size: size)
        let window = HiddenWindow(contentRect: frame, styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                                  backing: .buffered, defer: false)
        window.alphaValue = 0
        window.ignoresMouseEvents = true
        window.isReleasedWhenClosed = false
        window.isExcludedFromWindowsMenu = true
        window.appearance = NSAppearance(named: .aqua)
        window.contentViewController = controller
        window.setFrame(frame, display: false)
        window.orderBack(nil)
        try await pump(window)
        try #require(window.frame.size == size, "Cửa sổ thử rộng cao \(window.frame.size), không phải \(size)")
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

    @MainActor private func detailColumn(_ window: NSWindow) throws -> CGRect {
        let content = try #require(window.contentView)
        let split = try #require(subviews(of: content).compactMap { $0 as? NSSplitView }.first)
        let view = try #require(split.arrangedSubviews.last)
        return view.convert(view.bounds, to: nil)
    }

    @MainActor private func pdfView(_ window: NSWindow) throws -> PDFView? {
        subviews(of: try #require(window.contentView)).compactMap { $0 as? PDFView }.first
    }

    /// Khung tính từ góc trên trái cửa sổ. Mặc định lọc theo cột chi tiết để tránh nhãn trùng ở cột giữa.
    @MainActor private func frames(_ window: NSWindow, fromMinX: CGFloat? = nil) throws -> [String: CGRect] {
        let leftEdge = try fromMinX ?? detailColumn(window).minX
        var out: [String: CGRect] = [:]
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            let getter = Selector(("accessibilityValue"))
            let value = node.responds(to: getter) ? node.perform(getter)?.takeUnretainedValue() as? String : nil
            if let screen = node.accessibilityFrame?() as NSRect?, !screen.isEmpty {
                let box = CGRect(x: screen.minX - window.frame.minX, y: window.frame.maxY - screen.maxY, width: screen.width, height: screen.height)
                if box.minX >= leftEdge - 1 {
                    for name in [(node.accessibilityLabel?() as String?), value].compactMap({ $0 }) where !name.isEmpty && out[name] == nil {
                        out[name] = box
                    }
                }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        for view in subviews(of: try #require(window.contentView)) where String(describing: type(of: view)).hasPrefix("NSHostingView") { walk(view, 0) }
        return out
    }

    @MainActor @Test func batchFooterSeparatesCoverWaitAndRunningOCR() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "chờ-bìa-và-đọc")
        let window = try await openWindow(model, size: Self.sizes[0])
        defer { window.orderOut(nil); model.selection = nil }
        let content = try #require(window.contentView)
        let split = try #require(subviews(of: content).compactMap { $0 as? NSSplitView }.first)
        try #require(split.arrangedSubviews.count == 3)
        let center = split.arrangedSubviews[1]
        split.setPosition(center.frame.minX + 420, ofDividerAt: 1)
        try await pump(window)
        // macOS đặt một phần khung cột giữa dưới thanh bên. Chỉ tính phần người dùng nhìn thấy.
        let frame = center.convert(center.bounds, to: nil)
        let sidebar = split.arrangedSubviews[0]
        let left = max(frame.minX, sidebar.convert(sidebar.bounds, to: nil).maxX)
        let column = CGRect(x: left, y: frame.minY, width: frame.maxX - left, height: frame.height)
        #expect(abs(column.width - 420) <= 1)
        let initially = try frames(window, fromMinX: column.minX)
        #expect(initially["Chờ GCN: 1"] != nil && initially["Đã có đủ tên"] == nil)

        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.gcnOnly, serial: nil, status: .pending)
        await model.reload()
        try await pump(window)
        let reading = try frames(window, fromMinX: column.minX)
        let cover = try #require(reading["Chờ GCN: 1"])
        let ocr = try #require(reading["Đang đọc: 1"])
        #expect(cover.maxX <= ocr.minX && ocr.maxX <= column.maxX)
        #expect(reading["Cần xử lý tên: 1"] == nil && reading["Đã có đủ tên"] == nil)

        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.gcnOnly, serial: nil, status: .missing)
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.full, serial: nil, status: .pending)
        await model.reload()
        try await pump(window)
        let needsName = try frames(window, fromMinX: column.minX)
        let stillWaiting = try #require(needsName["Chờ GCN: 1"])
        let name = try #require(needsName["Cần xử lý tên: 1"])
        #expect(needsName["Đang đọc: 1"] == nil)
        #expect(stillWaiting.maxX <= name.minX && name.maxX <= column.maxX)
        let font = NSFont.preferredFont(forTextStyle: .callout)
        for (text, frame) in [("Chờ GCN: 1", stillWaiting), ("Đang đọc: 1", ocr), ("Cần xử lý tên: 1", name)] {
            let width = (text as NSString).size(withAttributes: [.font: font]).width
            #expect(frame.width + 1 >= width, "Nhãn bị cắt ở cột hẹp: \(text)")
        }
        model.exportCurrent()
        for _ in 0..<100 where window.attachedSheet == nil { try await pump(window, ticks: 1) }
        let panel = try #require(window.attachedSheet?.contentView)
        let message = ["1 hồ sơ cần bổ sung bìa GCN.", "1 hồ sơ chưa có tên. Đối chiếu bìa và nhập số seri.",
                       "1 hồ sơ đang đọc số seri. Chờ đọc xong rồi thử lại."].joined(separator: "\n")
        let labels = subviews(of: panel).compactMap { ($0 as? NSTextField)?.stringValue }
        #expect(labels.contains(message))
        let close = try #require(subviews(of: panel).compactMap { $0 as? NSButton }.first { $0.title == "Đóng" })
        close.performClick(nil)
    }

    /// Có SMARTDOC_SHOT_DIR thì lưu ảnh để đối chiếu.
    @MainActor private func save(_ window: NSWindow, _ name: String) throws {
        guard let folder = ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"] else { return }
        let view = try #require(window.contentView?.superview)
        let image = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: image)
        try #require(image.representation(using: .png, properties: [:])).write(to: URL(fileURLWithPath: "\(folder)/\(name).png"))
    }

    @MainActor private func show(_ model: AppModel, _ caseID: UUID, _ kind: DocumentKind, _ window: NSWindow) async throws {
        model.selectedCase = caseID
        model.viewedKind = kind
        // Tab có trang: chờ PDF. Tab trống: chờ nút.
        for _ in 0..<150 {
            try await pump(window, ticks: 2)
            let pages = model.currentCase?.pages(kind).count ?? 0
            let actionReady = try frames(window)["Quét \(kind.rawValue)"] != nil
            if pages == 0 ? actionReady : try pdfView(window) != nil { break }
        }
        try await pump(window)
    }

    private struct Header {
        let serial: CGRect, tabs: CGRect, delete: CGRect
    }

    @MainActor private func header(serial: String, tab: String, _ window: NSWindow) throws -> Header {
        let found = try frames(window)
        return Header(serial: try #require(found[serial], "Không thấy ô seri \(serial)"),
                      tabs: try #require(found[tab], "Không thấy tab \(tab)"),
                      delete: try #require(found[Self.deleteLabel], "Không thấy \(Self.deleteLabel)"))
    }

    /// Hàng seri và hai tab sát trên, thông báo và nút ngay dưới tab, thanh công cụ sát đáy.
    @MainActor private func expectEmptyTab(_ kind: DocumentKind, serial: String, tab: String, actions: [String], _ window: NSWindow, _ note: String) throws {
        let found = try frames(window)
        let column = try detailColumn(window)
        let top = try header(serial: serial, tab: tab, window)
        let height = window.frame.height
        #expect(top.serial.minY <= Self.headerLimit, "\(note): ô seri ở \(top.serial.minY), bị tụt xuống")
        #expect(top.tabs.minY - top.serial.maxY <= 40, "\(note): tab cách ô seri \(top.tabs.minY - top.serial.maxY)")
        let label = try #require(found["Chưa có \(kind.rawValue)"], "\(note): thiếu dòng Chưa có \(kind.rawValue)")
        #expect(label.minY >= top.tabs.maxY && label.minY - top.tabs.maxY <= 40, "\(note): dòng trống cách tab \(label.minY - top.tabs.maxY)")
        for action in actions {
            let box = try #require(found[action], "\(note): thiếu nút \(action)")
            #expect(box.minY >= label.maxY - 1 && box.minY - label.maxY <= 60, "\(note): \(action) cách dòng trống \(box.minY - label.maxY)")
            #expect(box.minX >= column.minX && box.maxX <= column.maxX, "\(note): \(action) \(box) ra ngoài cột \(column)")
            #expect(box.maxY <= height - Self.bottomBar, "\(note): \(action) đè lên thanh đáy")
        }
        #expect(abs(height - top.delete.midY - Self.bottomBar / 2) <= 2, "\(note): thanh công cụ ở \(top.delete.midY), cửa sổ cao \(height)")
    }

    @MainActor @Test func emptyGTSitsAtTheTopAtEverySize() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "lo-gia-gt-trong")
        let window = try await openWindow(model, size: Self.sizes[0])
        defer { window.orderOut(nil) }
        for size in Self.sizes {
            window.setFrame(NSRect(origin: window.frame.origin, size: size), display: true)
            try await show(model, data.gcnOnly, .gt, window)
            try save(window, "gt-trong-\(Int(size.width))")
            try expectEmptyTab(.gt, serial: Self.gcnOnly, tab: "GT (0)", actions: ["Quét GT"], window, "GT trống \(size)")
        }
        model.selection = nil
    }

    @MainActor @Test func emptyGCNSitsAtTheTopAtEverySize() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "lo-gia-gcn-trong")
        let window = try await openWindow(model, size: Self.sizes[0])
        defer { window.orderOut(nil) }
        for size in Self.sizes {
            window.setFrame(NSRect(origin: window.frame.origin, size: size), display: true)
            try await show(model, data.gtOnly, .gcn, window)
            try save(window, "gcn-trong-\(Int(size.width))")
            try expectEmptyTab(.gcn, serial: Self.gtOnly, tab: "GCN (0)", actions: ["Quét GCN"], window, "GCN trống \(size)")
        }
        model.selection = nil
    }

    /// Đổi tab không được làm phần đầu nhảy, ở cả hồ sơ thiếu GT và hồ sơ thiếu GCN.
    @MainActor @Test func switchingTabsKeepsTheHeaderStill() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "lo-gia-doi-tab")
        let window = try await openWindow(model, size: Self.sizes[1])
        defer { window.orderOut(nil) }
        let steps: [(UUID, String, DocumentKind, String)] = [
            (data.full, Self.fullCase, .gcn, "GCN (2)"), (data.full, Self.fullCase, .gt, "GT (2)"),
            (data.gcnOnly, Self.gcnOnly, .gcn, "GCN (2)"), (data.gcnOnly, Self.gcnOnly, .gt, "GT (0)"), (data.gcnOnly, Self.gcnOnly, .gcn, "GCN (2)"),
            (data.gtOnly, Self.gtOnly, .gt, "GT (2)"), (data.gtOnly, Self.gtOnly, .gcn, "GCN (0)"), (data.gtOnly, Self.gtOnly, .gt, "GT (2)"),
        ]
        var first: Header?
        for (id, serial, kind, tab) in steps {
            try await show(model, id, kind, window)
            let now = try header(serial: serial, tab: tab, window)
            let base = first ?? now
            first = base
            #expect(abs(now.serial.minY - base.serial.minY) < 1, "\(tab) của \(serial): ô seri nhảy từ \(base.serial.minY) tới \(now.serial.minY)")
            #expect(abs(now.tabs.minY - base.tabs.minY) < 1, "\(tab) của \(serial): tab nhảy từ \(base.tabs.minY) tới \(now.tabs.minY)")
            #expect(abs(now.delete.midY - base.delete.midY) < 1, "\(tab) của \(serial): thanh đáy nhảy từ \(base.delete.midY) tới \(now.delete.midY)")
        }
        model.selection = nil
    }

    /// Tab có trang đang mở PDF không được báo "Chưa có", kể cả ngay sau khi rời tab trống.
    /// Hồ sơ dài để lúc đang mở đủ lâu mà đo được; phải thấy dòng đang mở thì lần đo mới có nghĩa.
    @MainActor @Test func aTabWithPagesNeverSaysItIsEmptyWhileLoading() async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "lo-gia-dang-mo")
        let page = PagePayload(jpeg: try photo(), width: 1200, height: 840)
        let id = try await model.store.commit(pages: Array(repeating: page, count: 60), to: .newCase(batchID: batch.id)).caseID
        await model.reload()
        model.selection = .batch(batch.id)
        let window = try await openWindow(model, size: Self.sizes[1])
        defer { window.orderOut(nil) }
        try await show(model, id, .gt, window)
        let frameView = try #require(window.contentView?.superview)
        var sawLoading = false
        model.viewedKind = .gcn
        for _ in 0..<2000 {
            await Task.yield()
            frameView.layoutSubtreeIfNeeded()
            let found = try frames(window)
            #expect(found["Chưa có GCN"] == nil, "Tab GCN có 60 trang mà báo Chưa có GCN")
            if found["Đang mở GCN…"] != nil { sawLoading = true }
            if try pdfView(window) != nil { break }
            try await Task.sleep(for: .milliseconds(2))
        }
        #expect(sawLoading, "Không đo được lúc đang mở PDF")
        #expect(try pdfView(window) != nil)
        model.selection = nil
    }

    /// Kéo cửa sổ khi đang ở tab trống: phần đầu đứng yên, thanh đáy đi theo mép dưới.
    @MainActor @Test func resizingAnEmptyTabOnlyMovesTheBottomBar() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "lo-gia-keo-cua-so")
        let window = try await openWindow(model, size: Self.sizes[0])
        defer { window.orderOut(nil) }
        try await show(model, data.gcnOnly, .gt, window)
        let small = try header(serial: Self.gcnOnly, tab: "GT (0)", window)
        window.setFrame(NSRect(origin: window.frame.origin, size: Self.sizes[2]), display: true)
        try await pump(window)
        let large = try header(serial: Self.gcnOnly, tab: "GT (0)", window)
        #expect(abs(small.serial.minY - large.serial.minY) < 1, "Ô seri đi từ \(small.serial.minY) tới \(large.serial.minY)")
        #expect(abs(small.tabs.minY - large.tabs.minY) < 1, "Tab đi từ \(small.tabs.minY) tới \(large.tabs.minY)")
        let growth = Self.sizes[2].height - Self.sizes[0].height
        #expect(abs(large.delete.midY - small.delete.midY - growth) <= 1, "Thanh đáy phải đi đúng \(growth) pt")
        model.selection = nil
    }

    /// Tab có tài liệu vẫn dùng hết khung, từ dưới hàng tab tới thanh đáy.
    @MainActor @Test func aDocumentStillFillsTheColumn() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "lo-gia-co-pdf")
        let window = try await openWindow(model, size: Self.sizes[0])
        defer { window.orderOut(nil) }
        for size in Self.sizes {
            window.setFrame(NSRect(origin: window.frame.origin, size: size), display: true)
            try #require(window.frame.size == size)
            for kind in DocumentKind.allCases {
                try await show(model, data.full, kind, window)
                let tab = kind == .gcn ? "GCN (2)" : "GT (2)"
                let top = try header(serial: Self.fullCase, tab: tab, window)
                let pdf = try #require(try pdfView(window), "\(tab): không có PDF")
                let box = pdf.convert(pdf.bounds, to: nil)
                let column = try detailColumn(window)
                #expect(abs((size.height - box.maxY) - top.tabs.maxY) <= 14, "\(tab) \(size): PDF bắt đầu ở \(size.height - box.maxY), tab hết ở \(top.tabs.maxY)")
                #expect(abs(box.minY - Self.bottomBar) <= 2, "\(tab) \(size): PDF cách đáy \(box.minY)")
                #expect(abs(box.width - column.width) <= 1, "\(tab) \(size): PDF rộng \(box.width), cột rộng \(column.width)")
            }
        }
        model.selection = nil
    }

    /// Có hồ sơ khác để dùng lại GT thì nút thứ hai cũng nằm trọn trong cột, kể cả ở cửa sổ nhỏ nhất.
    @MainActor @Test func theReuseMenuFitsBesideTheScanButton() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "lo-gia-dung-lai")
        let window = try await openWindow(model, size: Self.sizes[0])
        defer { window.orderOut(nil) }
        try await show(model, data.gcnOnly, .gt, window)
        let found = try frames(window)
        let reuse = try #require(found.keys.first { $0.hasPrefix("Dùng GT của") }, "Không thấy menu dùng lại GT")
        try save(window, "gt-trong-dung-lai")
        try expectEmptyTab(.gt, serial: Self.gcnOnly, tab: "GT (0)", actions: ["Quét GT", reuse], window, "GT trống có dùng lại")
        model.selection = nil
    }

    /// Thông báo seri dài làm phần đầu cao hơn, nút vẫn không được đè thanh đáy ở chiều cao nhỏ nhất.
    @MainActor @Test func aLongSerialMessageKeepsTheActionsAboveTheBottomBar() async throws {
        let model = try await prepare()
        let data = try await fixture(model, name: "lo-gia-thong-bao-dai")
        _ = try await model.store.setSerial(batchID: data.batch, caseID: data.gcnOnly, serial: nil, status: .missing)
        await model.reload()
        let window = try await openWindow(model, size: Self.sizes[0])
        defer { window.orderOut(nil) }
        model.selectedCase = data.gcnOnly
        model.viewedKind = .gt
        try await pump(window, ticks: 40)
        try save(window, "gt-trong-thieu-seri")
        let found = try frames(window)
        let action = try #require(found["Quét GT"])
        let delete = try #require(found[Self.deleteLabel])
        let height = window.frame.height
        #expect(action.maxY <= height - Self.bottomBar, "Quét GT ở \(action), cửa sổ cao \(height)")
        #expect(abs(height - delete.midY - Self.bottomBar / 2) <= 2, "Thanh đáy ở \(delete.midY)")
        model.selection = nil
    }

    /// Lô mở để kiểm tra cũng có tab trống: tiêu đề và hai tab không được tụt xuống như lô đang làm.
    @MainActor @Test func aMissingFileInAnOpenedLotStaysAtTheTop() async throws {
        let model = try await prepare()
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let folder = URL(fileURLWithPath: root).appendingPathComponent("lo-gia-thieu-gt")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        var box = CGRect(x: 0, y: 0, width: 595, height: 842)
        let pdf = try #require(CGContext(folder.appendingPathComponent("AB 00000009-GCN.pdf") as CFURL, mediaBox: &box, nil))
        for _ in 0..<2 { pdf.beginPDFPage(nil); pdf.endPDFPage() }
        pdf.closePDF()
        model.open([folder])
        for _ in 0..<300 where model.selection != .report(folder) { try await Task.sleep(for: .milliseconds(10)) }
        model.selectedReportCase = try #require(model.currentLot?.report.cases.first?.id)
        let window = try await openWindow(model, size: Self.sizes[2])
        defer { window.orderOut(nil) }
        model.reportKind = .gt
        try await pump(window, ticks: 40)
        try save(window, "lo-da-mo-thieu-gt")
        let found = try frames(window)
        let finder = try #require(found["Hiện trong Finder"] ?? found["GT"], "Không thấy hàng tiêu đề")
        #expect(finder.minY <= Self.headerLimit, "Hàng tiêu đề ở \(finder.minY), bị tụt xuống")
        model.selection = nil
    }
}
