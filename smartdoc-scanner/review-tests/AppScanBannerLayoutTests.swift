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
/// Ở bước GT, hàng "Camera trên bàn · Quét GT · Dùng GT của … · Bỏ qua GT" từng rộng 598 pt trong cột 517 pt: SwiftUI căn
/// giữa cả cột rồi cắt hai mép (tiêu đề mất "Bước", cột GT của danh sách mất chữ cuối). Khung quét không được rộng hơn chỗ
/// được chia; hẹp thì nút phụ xuống hàng dưới.
@MainActor private var startupFinished = false

@Suite(.serialized) struct AppScanBannerLayoutTests {
    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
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

    /// Hồ sơ đích chờ GT, và một hồ sơ khác đã có GT để nút "Dùng GT của …" xuất hiện.
    @MainActor private func fixture(_ model: AppModel) async throws -> (batch: UUID, target: UUID) {
        let store = model.store
        let batch = try await store.createBatch(name: "lo-khung-quet")
        let page = PagePayload(jpeg: try photo(), width: 600, height: 420)
        func make(_ serial: String, gt: Int) async throws -> UUID {
            let id = try await store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
            if gt > 0 { _ = try await store.commit(pages: Array(repeating: page, count: gt), to: .gt(batchID: batch.id, caseID: id)) }
            _ = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial(serial), status: .confirmed)
            return id
        }
        _ = try await make("Q 616490", gt: 2)
        let target = try await make("Q 616504", gt: 0)
        await model.reload()
        model.selection = .batch(batch.id)
        return (batch.id, target)
    }

    @MainActor private func size(_ model: AppModel, width: CGFloat) -> NSSize {
        NSHostingController(rootView: ScanBanner().environmentObject(model)).sizeThatFits(in: NSSize(width: width, height: 1000))
    }

    @MainActor @Test func gtStepNeverOutgrowsTheColumn() async throws {
        let model = try await prepare()
        let (batch, target) = try await fixture(model)
        #expect(!model.gtSources(for: target, in: batch).isEmpty)
        model.step = .gt(batchID: batch, caseID: target)
        defer { model.step = .idle; model.selection = nil }

        let wide = size(model, width: 1000)
        #expect(wide.width <= 1000)
        // 517 là cột giữa trong ảnh chụp lỗi, 420 là bề rộng tối thiểu của cột.
        for width: CGFloat in [517, 420] {
            let fitted = size(model, width: width)
            #expect(fitted.width <= width, "Khung quét rộng \(fitted.width) trong cột \(width)")
            #expect(fitted.height > wide.height + 20, "Cột \(width) phải xếp nút phụ xuống hàng dưới (cao \(fitted.height) so với \(wide.height) khi rộng)")
        }
    }
}
