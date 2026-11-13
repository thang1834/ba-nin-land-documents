import AppKit
import CoreGraphics
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Ảnh giả, capture giả, không camera.
/// Thông báo seri dài từng làm chiều cao lý tưởng của gốc gần 1500 pt, đẩy cửa sổ chính ra ngoài khung.
private final class HiddenWindow: NSWindow {
    override func constrainFrameRect(_ frameRect: NSRect, to screen: NSScreen?) -> NSRect { frameRect }
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
}

@Suite(.serialized) struct AppDetailLayoutTests {
    private func photo(_ width: Int, _ height: Int) throws -> Data {
        let c = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.93, green: 0.86, blue: 0.84, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    private func subviews(of view: NSView) -> [NSView] { view.subviews + view.subviews.flatMap { subviews(of: $0) } }

    @MainActor private func pump(_ window: NSWindow, ticks: Int = 30) async throws {
        let frameView = try #require(window.contentView?.superview)
        for _ in 0..<ticks {
            frameView.needsLayout = true
            frameView.layoutSubtreeIfNeeded()
            window.displayIfNeeded()
            try await Task.sleep(for: .milliseconds(20))
        }
    }

    @MainActor @Test(arguments: [(1920, 1440), (1440, 1920)])
    func longSerialMessageKeepsTheWindowInItsFrame(width: Int, height: Int) async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        // Lần tải đầu của model tự chọn lô hôm nay, phải xong trước khi test chọn lô của nó.
        for _ in 0..<500 where model.batches.isEmpty || model.isReceiving { try await Task.sleep(for: .milliseconds(10)) }
        let batch = try await model.store.createBatch(name: "lo-gia-\(width)")
        await model.reload()
        model.selection = .batch(batch.id)

        let view = ContentView().environmentObject(model).environmentObject(UpdateManager.shared).environmentObject(DriveManager.shared)
            .frame(minWidth: 1180, minHeight: 620)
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
        defer { window.orderOut(nil) }
        try await pump(window)

        // Đi đúng đường desk: lưu ảnh đầu rồi đóng camera.
        let data = try photo(width, height)
        let session = try #require(await model.openDesk(first: .gcn, capture: { data }, process: { try ScanImport.payload(fromImage: $0, crop: false) }))
        #expect(session.shoot())
        for _ in 0..<500 where session.savedCount == 0 { try await Task.sleep(for: .milliseconds(10)) }
        #expect(session.savedCount == 1)
        await model.closeDesk()
        let caseID = try #require(model.currentCase?.id)
        _ = try await model.store.setSerial(batchID: batch.id, caseID: caseID, serial: nil, status: .missing)
        await model.reload()

        for size in [NSSize(width: 1280, height: 780), NSSize(width: 1180, height: 672), NSSize(width: 1600, height: 900)] {
            window.setFrame(NSRect(origin: frame.origin, size: size), display: true)
            try await pump(window)
            let content = try #require(window.contentView)
            let pdf = try #require(subviews(of: content).compactMap { $0 as? PDFView }.first)
            let box = pdf.convert(pdf.bounds, to: nil)
            #expect(box.minY >= 0 && box.maxY <= size.height, "PDFView \(box) ra ngoài cửa sổ \(size)")
            #expect(box.height < size.height - 80, "Thanh tên và nút phải còn chỗ trong \(size)")
            #expect(abs(pdf.scaleFactor - pdf.scaleFactorForSizeToFit) < 0.01, "Mặc định phải vừa toàn ảnh")
        }
        model.selection = nil
    }
}
