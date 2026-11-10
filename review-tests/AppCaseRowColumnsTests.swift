import AppKit
import CoreGraphics
import ImageIO
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả, không camera.
///
/// Hai cột số trang phải thẳng hàng ở mọi hàng, và hồ sơ GT dùng lại không còn biểu tượng chú thích nào giữa hai cột.
/// Đo trên cửa sổ SwiftUI thật, ẩn và không lấy focus. Vị trí đọc từ cây trợ năng của cột giữa, đổi về gốc trên trái của cửa sổ.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@MainActor private var startupFinished = false

@Suite(.serialized) struct AppCaseRowColumnsTests {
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
        let c = try #require(CGContext(data: nil, width: 600, height: 420, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.93, green: 0.86, blue: 0.84, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 600, height: 420))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    /// Đủ các dạng làm rộng hẹp cột: GT dùng lại, thiếu GT, thiếu GCN, số hai chữ số.
    @MainActor private func fixture(_ model: AppModel, name: String) async throws -> UUID {
        let store = model.store
        let batch = try await store.createBatch(name: name)
        let page = PagePayload(jpeg: try photo(), width: 600, height: 420)
        func make(_ serial: String, gcn: Int, gt: Int) async throws -> UUID {
            let target: ScanTarget = gcn > 0 ? .newCase(batchID: batch.id) : .newCaseFromGT(batchID: batch.id)
            let id = try await store.commit(pages: Array(repeating: page, count: max(gcn, gt)), to: target).caseID
            if gcn > 0, gt > 0 { _ = try await store.commit(pages: Array(repeating: page, count: gt), to: .gt(batchID: batch.id, caseID: id)) }
            _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial(serial), status: .confirmed)
            return id
        }
        let source = try await make("AB 00000001", gcn: 2, gt: 2)
        let copied = try await make("AB 00000002", gcn: 2, gt: 0)
        _ = try await store.copyGT(fromBatch: batch.id, fromCase: source, toBatch: batch.id, toCase: copied)
        _ = try await make("AB 00000003", gcn: 2, gt: 0)
        _ = try await make("AB 00000004", gcn: 12, gt: 10)
        _ = try await make("AB 00000005", gcn: 0, gt: 4)
        await model.reload()
        return batch.id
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
        let frame = NSRect(x: visible.minX + 10, y: visible.minY + 10, width: 1180, height: 780)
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
        try await pump(window, ticks: 40)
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

    /// Mọi nút trợ năng thỏa điều kiện ở cột giữa. Hàng của danh sách nằm trong `CellHostingView`.
    @MainActor private func nodes(_ window: NSWindow, where match: @escaping (_ role: String, _ names: [String]) -> Bool) throws -> [CGRect] {
        let content = try #require(window.contentView)
        let split = try #require(subviews(of: content).compactMap { $0 as? NSSplitView }.first)
        let detail = try #require(split.arrangedSubviews.last)
        let limit = detail.convert(detail.bounds, to: nil).minX
        var seen = Set<String>()
        var out: [CGRect] = []
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            let getter = Selector(("accessibilityValue"))
            let value = node.responds(to: getter) ? node.perform(getter)?.takeUnretainedValue() as? String : nil
            let names = [(node.accessibilityLabel?() as String?), value].compactMap { $0 }
            let role = (node.accessibilityRole?() as NSAccessibility.Role?)?.rawValue ?? ""
            if match(role, names), let screen = node.accessibilityFrame?() as NSRect?, !screen.isEmpty {
                let box = CGRect(x: screen.minX - window.frame.minX, y: window.frame.maxY - screen.maxY, width: screen.width, height: screen.height)
                if box.maxX <= limit, seen.insert("\(box)").inserted { out.append(box) }
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        for view in subviews(of: content) {
            let name = String(describing: type(of: view))
            if name.hasPrefix("NSHostingView") || name.hasPrefix("CellHostingView") { walk(view, 0) }
        }
        return out
    }

    /// Nhãn số trang: `GCN 2`, `GT –`. Cảnh báo "GT có 12 trang" và tab "GCN (2)" không khớp mẫu này.
    @MainActor private func labels(_ window: NSWindow, prefix: String) throws -> [CGRect] {
        try nodes(window) { role, names in
            role == "AXStaticText" && names.contains { $0.range(of: "^\(prefix) (–|[0-9]+)$", options: .regularExpression) != nil }
        }
    }

    /// Biểu tượng nằm trong khoảng giữa hai cột số trang. Chỗ này từng có biểu tượng GT dùng lại, nay phải trống.
    @MainActor private func copyIcons(_ window: NSWindow) throws -> [CGRect] {
        let gcn = try labels(window, prefix: "GCN").map(\.maxX).max() ?? 0
        let gt = try labels(window, prefix: "GT").map(\.minX).min() ?? 0
        return try nodes(window) { role, _ in role == "AXImage" }.filter { $0.minX >= gcn - 1 && $0.maxX <= gt + 30 }
    }

    @MainActor private func save(_ window: NSWindow, _ name: String) throws {
        guard let folder = ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"] else { return }
        let view = try #require(window.contentView?.superview)
        let image = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: image)
        try #require(image.representation(using: .png, properties: [:])).write(to: URL(fileURLWithPath: "\(folder)/\(name).png"))
    }

    private func expectOneColumn(_ boxes: [CGRect], rows: Int, _ note: String) {
        #expect(boxes.count == rows, "\(note): đọc được \(boxes.count) hàng, cần \(rows)")
        let ends = boxes.map(\.maxX)
        #expect((ends.max() ?? 0) - (ends.min() ?? 0) < 1, "\(note): mép phải lệch nhau \(ends.sorted())")
    }

    @MainActor @Test func pageCountsLineUpAndReusedGTShowsNoIcon() async throws {
        let model = try await prepare()
        let batch = try await fixture(model, name: "lo-gia-cot")
        model.selection = .batch(batch)
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try save(window, "cot-mot-lo")
        expectOneColumn(try labels(window, prefix: "GCN"), rows: 5, "Cột GCN")
        expectOneColumn(try labels(window, prefix: "GT"), rows: 5, "Cột GT")
        let icons = try copyIcons(window)
        #expect(icons.isEmpty, "Hồ sơ GT dùng lại không còn biểu tượng chú thích ở hàng")
        model.selection = nil
    }

    /// Ngày có cả lô đang làm và lô đã mở: hai kiểu hàng nằm chung một danh sách.
    @MainActor @Test func aDayMixingBatchesAndOpenedLotsKeepsOneColumn() async throws {
        let model = try await prepare()
        let batch = try await fixture(model, name: "3.3.26")
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let folder = URL(fileURLWithPath: root).appendingPathComponent("3.3.26pm")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        for (name, pages) in [("AB 00000011-GCN.pdf", 2), ("AB 00000011-GT.pdf", 12), ("AB 00000012-GCN.pdf", 2)] {
            var box = CGRect(x: 0, y: 0, width: 595, height: 842)
            let pdf = try #require(CGContext(folder.appendingPathComponent(name) as CFURL, mediaBox: &box, nil))
            for _ in 0..<pages { pdf.beginPDFPage(nil); pdf.endPDFPage() }
            pdf.closePDF()
        }
        model.open([folder])
        for _ in 0..<300 where model.selection != .report(folder) { try await Task.sleep(for: .milliseconds(10)) }
        model.selection = .batch(batch)
        let window = try await openWindow(model)
        defer { window.orderOut(nil) }
        try save(window, "cot-ngay-tron")
        expectOneColumn(try labels(window, prefix: "GCN"), rows: 7, "Cột GCN")
        expectOneColumn(try labels(window, prefix: "GT"), rows: 7, "Cột GT")
        model.selection = nil
    }
}
