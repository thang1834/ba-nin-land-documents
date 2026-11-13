import AppKit
import CoreGraphics
import ImageIO
import PDFKit
import SwiftUI
import UniformTypeIdentifiers
import SmartDocCore
@testable import ReviewedAppModel

/// SwiftUI Window scene thật, dựng như SmartDocApp. Trong suốt từ lúc gắn vào cửa sổ, bỏ qua chuột,
/// tiến trình không kích hoạt được nên không lấy focus. Dữ liệu ở SMARTDOC_ROOT tạm, ảnh giả, không camera.
final class HideHost: NSView {
    override func viewDidMoveToWindow() {
        guard let window else { return }
        window.alphaValue = 0
        window.ignoresMouseEvents = true
    }
}
struct Hide: NSViewRepresentable {
    func makeNSView(context: Context) -> NSView { HideHost() }
    func updateNSView(_ view: NSView, context: Context) {}
}

final class Delegate: NSObject, NSApplicationDelegate {
    func applicationWillFinishLaunching(_ notification: Notification) { NSApp.setActivationPolicy(.prohibited) }
    func applicationDidFinishLaunching(_ notification: Notification) { Task { @MainActor in await Probe.run() } }
}

/// Lấy openWindow của scene thật.
struct Opener: View {
    @Environment(\.openWindow) private var openWindow
    var body: some View { Color.clear.onAppear { Probe.openDeskWindow = { openWindow(id: "desk") } } }
}

@MainActor enum Probe {
    static var openDeskWindow: (() -> Void)?
    static func all(_ v: NSView) -> [NSView] { v.subviews + v.subviews.flatMap { all($0) } }
    static func split(_ w: NSWindow) -> NSSplitView? { all(w.contentView!).compactMap { $0 as? NSSplitView }.first }
    static func pump(_ w: NSWindow, _ n: Int = 30) async {
        for _ in 0..<n { if let f = w.contentView?.superview { f.needsLayout = true; f.layoutSubtreeIfNeeded() }; w.displayIfNeeded(); try? await Task.sleep(for: .milliseconds(20)) }
    }
    static func r(_ v: CGRect) -> String { "(\(Int(v.minX)),\(Int(v.minY)) \(Int(v.width))x\(Int(v.height)))" }

    /// Khung trợ năng, đổi về toạ độ cửa sổ.
    static func frames(_ w: NSWindow, _ labels: [String]) -> [String: CGRect] {
        var out: [String: CGRect] = [:]
        func walk(_ node: AnyObject, _ depth: Int) {
            guard depth < 40 else { return }
            let getter = Selector(("accessibilityValue"))
            let value = node.responds(to: getter) ? node.perform(getter)?.takeUnretainedValue() as? String : nil
            let label = (node.accessibilityLabel?() as String?) ?? value ?? ""
            let key = label.hasPrefix("Không đọc được") ? "THÔNG BÁO" : label
            if labels.contains(key), out[key] == nil, var f = node.accessibilityFrame?() as NSRect? {
                f.origin.x -= w.frame.minX; f.origin.y -= w.frame.minY
                out[key] = f
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        for v in all(w.contentView!) where String(describing: type(of: v)).hasPrefix("NSHostingView") { walk(v, 0) }
        return out
    }

    static func report(_ tag: String, _ w: NSWindow) {
        let columns = split(w)?.arrangedSubviews.map { Int($0.frame.width) } ?? []
        print("\(tag) window=\(r(w.frame)) contentMin=\(Int(w.contentMinSize.width))x\(Int(w.contentMinSize.height)) columns=\(columns) key=\(w.isKeyWindow)")
        let hosts = all(w.contentView!).filter { String(describing: type(of: $0)).hasPrefix("NSHostingView") }
        print("  host " + hosts.prefix(4).map { "\(Int($0.frame.width))x\(Int($0.frame.height)) cần \(Int($0.fittingSize.width))x\(Int($0.fittingSize.height))" }.joined(separator: " | "))
        if let pdf = all(w.contentView!).compactMap({ $0 as? PDFView }).first {
            let page = pdf.currentPage?.bounds(for: .mediaBox) ?? .zero
            print("  pdf=\(r(pdf.convert(pdf.bounds, to: nil))) intrinsic=\(pdf.intrinsicContentSize) page=\(Int(page.width))x\(Int(page.height)) scale=\(String(format: "%.3f", pdf.scaleFactor)) fit=\(String(format: "%.3f", pdf.scaleFactorForSizeToFit)) auto=\(pdf.autoScales)")
        } else { print("  pdf=none") }
        let labels = ["THÔNG BÁO", "Xoay", "Xóa hồ sơ", "Cập nhật", "Lô mới", "GCN (1)", "Quét GCN", "Camera trên bàn"]
        let found = frames(w, labels)
        let bounds = CGRect(origin: .zero, size: w.frame.size)
        for label in labels {
            guard let f = found[label] else { print("  \(label): KHÔNG THẤY"); continue }
            print("  \(label): \(r(f)) \(bounds.insetBy(dx: -1, dy: -1).contains(f) ? "trong" : "TRÀN")")
        }
    }

    static func model_status() -> String { statusNode ?? "" }
    static var statusNode: String?

    static func photo(_ width: Int, _ height: Int) -> Data {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: 0.93, green: 0.86, blue: 0.84, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        c.setFillColor(red: 0.3, green: 0.3, blue: 0.5, alpha: 1)
        c.fill(CGRect(x: width / 5, y: height / 5, width: width * 3 / 5, height: height * 3 / 5))
        let data = NSMutableData()
        let out = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(out, c.makeImage()!, nil)
        CGImageDestinationFinalize(out)
        return data as Data
    }

    static func sizes(_ w: NSWindow, _ env: [String: String]) async {
        let visible = NSScreen.main!.visibleFrame
        for (width, height) in [(1180, 672), (1280, 780), (1600, 900)] {
            w.setFrame(NSRect(x: Int(visible.minX) + 10, y: Int(visible.minY) + 10, width: width, height: height), display: true)
            await pump(w, 30)
            report("CỬA SỔ \(width)x\(height)", w)
        }
    }

    static func run() async {
        NSApp.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        var window: NSWindow?
        for _ in 0..<250 {
            window = NSApp.windows.first { $0.toolbar != nil }
            if window != nil { break }
            try? await Task.sleep(for: .milliseconds(20))
        }
        guard let w = window else { print("NO WINDOW"); exit(2) }
        let model = AppModel.shared
        let env = ProcessInfo.processInfo.environment
        let size = (env["PHOTO"] ?? "1920x1440").split(separator: "x").map { Int($0)! }
        let batch = try! await model.store.createBatch(name: "lo-gia-desk")
        await model.reload()
        model.selection = .batch(batch.id)
        await pump(w)
        report("TRƯỚC \(env["PHOTO"] ?? "")", w)

        let data = photo(size[0], size[1])
        let session = await model.openDesk(first: .gcn, capture: { data }, process: { try ScanImport.payload(fromImage: $0, crop: true) })!
        openDeskWindow?()
        try? await Task.sleep(for: .milliseconds(600))
        if env["SHOT"] != nil { print("CỬA SỔ", NSApp.windows.count) }
        print("CỬA SỔ", NSApp.windows.filter(\.isVisible).map { "\($0.title)|\(Int($0.frame.width))x\(Int($0.frame.height))|a=\($0.alphaValue)" })
        // Cửa sổ chính không được layout ép trong lúc chụp, như khi nằm sau cửa sổ camera.
        if env["HIDE"] != nil { w.orderOut(nil) }
        session.shoot()
        for _ in 0..<500 where session.savedCount == 0 { try? await Task.sleep(for: .milliseconds(10)) }
        try? await Task.sleep(for: .milliseconds(800))
        if env["HIDE"] == nil {
            await pump(w, 30)
            report("CAMERA CÒN MỞ", w)
        }
        await model.closeDesk()
        try? await Task.sleep(for: .milliseconds(500))
        if env["HIDE"] != nil { w.orderFront(nil) }
        try? await Task.sleep(for: .milliseconds(500))
        print("sau đóng: selectedCase=\(model.selectedCase != nil) step=\(model.step) còn cửa sổ=\(NSApp.windows.filter(\.isVisible).count)")
        // Đợi OCR xong: thông báo dài chỉ có sau khi đọc xong.
        if let batchID = model.currentBatch?.id, let caseID = model.currentCase?.id {
            _ = try? await model.store.setSerial(batchID: batchID, caseID: caseID, serial: nil, status: .missing)
            await model.reload()
        }
        print("trạng thái seri: \(String(describing: model.currentCase?.serialStatus))")
        report("SAU ẢNH ĐẦU, chưa ép layout", w)
        await pump(w, 40)
        report("SAU ẢNH ĐẦU", w)
        w.makeKey()
        await pump(w, 30)
        report("CHÍNH THÀNH KEY", w)
        if let record = model.currentCase {
            model.beginGT(for: record)
            await pump(w, 30)
            report("BANNER BƯỚC GT", w)
            model.cancelStep()
            await pump(w, 20)
        }
        // Nhiều hồ sơ và ảnh dọc xen kẽ, như dùng thật.
        if env["SIZES"] != nil || env["EDGE"] != nil { await sizes(w, env) ; exit(0) }
        let tall = photo(1440, 1920)
        let second = await model.openDesk(first: .gcn, capture: { tall }, process: { try ScanImport.payload(fromImage: $0, crop: true) })
        second?.shoot()
        for _ in 0..<500 where (second?.savedCount ?? 1) == 0 { try? await Task.sleep(for: .milliseconds(10)) }
        await model.closeDesk()
        await pump(w, 40)
        report("ẢNH THỨ HAI", w)

        if env["EDGE"] != nil {
            let visible = NSScreen.main!.visibleFrame
            w.setFrame(NSRect(x: Int(visible.minX) + 10, y: Int(visible.minY) + 10, width: 1180, height: 672), display: true)
            await pump(w, 30)
            for divider in [720, 800, 900] {
                split(w)?.setPosition(CGFloat(divider), ofDividerAt: 1)
                await pump(w, 30)
                report("KÉO CỘT GIỮA tới \(divider)", w)
            }
            split(w)?.setPosition(700, ofDividerAt: 1)
            for (width, height) in [(1180, 560), (1000, 672), (1000, 560)] {
                w.setFrame(NSRect(x: Int(visible.minX) + 10, y: Int(visible.minY) + 10, width: width, height: height), display: true)
                await pump(w, 30)
                report("CỬA SỔ NHỎ HƠN MIN \(width)x\(height)", w)
            }
        }
        if env["SIZES"] != nil {
            let visible = NSScreen.main!.visibleFrame
            for (width, height) in [(1180, 620), (1280, 780), (1600, 900)] {
                w.setFrame(NSRect(x: Int(visible.minX) + 10, y: Int(visible.minY) + 10, width: width, height: height), display: true)
                await pump(w, 30)
                report("CỬA SỔ \(width)x\(height)", w)
            }
        }
        exit(0)
    }
}

@main struct ProbeApp: App {
    @NSApplicationDelegateAdaptor(Delegate.self) private var delegate
    @StateObject private var model: AppModel
    init() {
        UserDefaults.standard.set(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"]! + "/Export", forKey: "exportFolder")
        for key in UserDefaults.standard.dictionaryRepresentation().keys where key.hasPrefix("NSWindow Frame") { UserDefaults.standard.removeObject(forKey: key) }
        _model = StateObject(wrappedValue: AppModel.shared)
    }
    var body: some Scene {
        Window("SmartDoc Scanner", id: "main") {
            ContentView()
                .environmentObject(model)
                .environmentObject(UpdateManager.shared)
                .environmentObject(DriveManager.shared)
                .frame(minWidth: 1180, minHeight: 620)
                .background(Hide())
                .background(Opener())
        }
        .defaultSize(width: 1280, height: 780)

        Window("Camera trên bàn", id: "desk") {
            DeskWindow().environmentObject(model).background(Hide())
        }
        .defaultSize(width: 1120, height: 720)
        .defaultLaunchBehavior(.suppressed)
        .restorationBehavior(.disabled)
    }
}
