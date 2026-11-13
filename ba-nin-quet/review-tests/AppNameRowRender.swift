import AppKit
import ImageIO
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Ảnh hàng tên với hồ sơ giả, dựng ngoài màn hình để đối chiếu. Số seri đều hư cấu.
@Suite(.serialized) struct NameRowRender {
    private func photo() -> Data {
        let c = CGContext(data: nil, width: 600, height: 420, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: 0.95, green: 0.88, blue: 0.9, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 600, height: 420))
        let data = NSMutableData()
        let out = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(out, c.makeImage()!, nil)
        CGImageDestinationFinalize(out)
        return data as Data
    }

    @MainActor private func snapshot<V: View>(_ view: V, size: NSSize, to path: String) async throws {
        let host = NSHostingView(rootView: view.frame(width: size.width, height: size.height, alignment: .top)
            .background(Color(nsColor: .windowBackgroundColor)))
        host.frame = NSRect(origin: .zero, size: size)
        let window = NSWindow(contentRect: NSRect(origin: CGPoint(x: -5000, y: -5000), size: size), styleMask: [.borderless], backing: .buffered, defer: false)
        window.contentView = host
        window.orderBack(nil)
        for _ in 0..<40 { host.layoutSubtreeIfNeeded(); try await Task.sleep(for: .milliseconds(25)) }
        let rep = try #require(host.bitmapImageRepForCachingDisplay(in: host.bounds))
        host.cacheDisplay(in: host.bounds, to: rep)
        try #require(rep.representation(using: .png, properties: [:])).write(to: URL(fileURLWithPath: path))
        window.orderOut(nil)
    }

    @MainActor @Test func render() async throws {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        let out = try #require(ProcessInfo.processInfo.environment["SMARTDOC_SHOT_DIR"])
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        for _ in 0..<300 { if !model.batches.isEmpty && !model.isReceiving { break }; try await Task.sleep(for: .milliseconds(10)) }
        let batch = try await model.store.createBatch(name: "lo-gia")
        let page = PagePayload(jpeg: photo(), width: 600, height: 420)
        var ids: [UUID] = []
        for _ in 0..<4 { ids.append(try await model.store.commit(pages: [page], to: .newCase(batchID: batch.id)).caseID) }
        _ = try await model.store.setSerial(batchID: batch.id, caseID: ids[0], serial: Serial("AB 01234567"), status: .auto)
        _ = try await model.store.setSerial(batchID: batch.id, caseID: ids[1], serial: Serial("CD 76543210"), status: .confirmed)
        _ = try await model.store.setSerial(batchID: batch.id, caseID: ids[2], serial: nil, status: .suggested, suggestion: Serial("EF 11223344"))
        _ = try await model.store.setSerial(batchID: batch.id, caseID: ids[3], serial: nil, status: .missing)
        await model.reload()
        model.selection = .batch(batch.id)
        for (index, name) in ["1-tu-dat", "2-da-xac-nhan", "3-goi-y", "4-chua-doc-duoc"].enumerated() {
            model.selectedCase = ids[index]
            try await snapshot(CaseDetailView().environmentObject(model), size: NSSize(width: 760, height: 150), to: out + "/ten-\(name).png")
        }
        model.selectedCase = ids[3]
        try await snapshot(CaseDetailView().environmentObject(model), size: NSSize(width: 360, height: 170), to: out + "/ten-5-hep-xuong-dong.png")
        try await snapshot(BatchView().environmentObject(model), size: NSSize(width: 520, height: 420), to: out + "/ten-6-danh-sach-chua-du.png")
        _ = try await model.store.setSerial(batchID: batch.id, caseID: ids[2], serial: Serial("EF 11223344"), status: .confirmed)
        _ = try await model.store.setSerial(batchID: batch.id, caseID: ids[3], serial: Serial("GH 00112233"), status: .auto)
        await model.reload()
        try await snapshot(BatchView().environmentObject(model), size: NSSize(width: 520, height: 420), to: out + "/ten-7-danh-sach-du.png")
    }
}
