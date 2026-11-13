import AppKit
import CoreGraphics
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Synthetic pages only.
@Suite(.serialized) struct AppPaperFitTests {
    private func letter(_ frame: CGRect) throws -> Data {
        let c = try #require(CGContext(data: nil, width: Int(frame.width), height: Int(frame.height), bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.93, green: 0.84, blue: 0.86, alpha: 1)
        c.fill(CGRect(origin: .zero, size: frame.size))
        let bytes = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(bytes, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        let provider = try #require(CGDataProvider(data: bytes))
        let image = try #require(CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent))
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 612, height: 792)
        let consumer = try #require(CGDataConsumer(data: data))
        let pdf = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        pdf.beginPDFPage(nil)
        pdf.draw(image, in: frame)
        pdf.endPDFPage()
        pdf.closePDF()
        return data as Data
    }

    @MainActor private func settle(_ condition: @MainActor () -> Bool) async throws {
        let deadline = ContinuousClock.now + .seconds(15)
        while !condition() {
            try #require(ContinuousClock.now < deadline, "Timed out")
            try await Task.sleep(for: .milliseconds(5))
        }
    }

    @MainActor private func prepare(_ name: String) async throws -> (AppModel, UUID) {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(path.contains("CodexDeskApp-"))
        UserDefaults.standard.set(path + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        try await settle { !model.batches.isEmpty && !model.isReceiving }
        model.cancelStep()
        model.alert = nil
        model.autoEnhance = false
        let batch = try await model.store.createBatch(name: name)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = nil
        return (model, batch.id)
    }

    @MainActor private func scan(_ data: Data, to model: AppModel, first: DocumentKind = .gcn) async throws {
        model.noteScanRequested(first: first)
        let board = NSPasteboard(name: .init("AppPaperFit-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(data, forType: .pdf))
        #expect(model.receive(pasteboard: board))
        try await settle { !model.isReceiving }
    }

    private func flat() -> CGRect { CGRect(x: 32, y: 205, width: 548, height: 382) }

    @MainActor @Test func savedGCNPreviewsByItsPaperShapeAndCanGoBack() async throws {
        let (model, batch) = try await prepare("fit")
        try await scan(try letter(flat()), to: model)
        let record = try #require(try await model.store.batch(batch).cases.first)
        let shown = try #require(await model.previewDocument(for: record, kind: .gcn))
        let box = try #require(shown.page(at: 0)).bounds(for: .mediaBox)
        #expect(box.width > box.height, "A landscape scan fills a landscape page")
        model.setKeepsFullPage(true, record: record, kind: .gcn, pages: record.gcnPages)
        try await settle { model.currentBatch?.cases.first?.gcnPages.first?.keepsFullPage == true }
        let saved = try #require(model.currentBatch?.cases.first)
        let whole = try #require(await model.previewDocument(for: saved, kind: .gcn))
        let back = try #require(whole.page(at: 0)).bounds(for: .mediaBox)
        #expect(back.height > back.width, "Undo shows the original page shape")
        model.cancelStep()
    }

    @MainActor @Test func gtIsLeftOnItsPage() async throws {
        let (model, batch) = try await prepare("gt")
        try await scan(try letter(flat()), to: model, first: .gt)
        let record = try #require(try await model.store.batch(batch).cases.first)
        let shown = try #require(await model.previewDocument(for: record, kind: .gt))
        let box = try #require(shown.page(at: 0)).bounds(for: .mediaBox)
        #expect(box.height > box.width)
        model.cancelStep()
    }

    @MainActor @Test func clarityReachesScannedPagesWithMargins() async throws {
        let (model, batch) = try await prepare("clarity")
        model.autoEnhance = true
        try await scan(try letter(flat()), to: model)
        #expect(try await model.store.batch(batch).cases.first?.gcnPages.first?.enhancement == .color1)
        model.autoEnhance = false
        model.cancelStep()
    }
}
