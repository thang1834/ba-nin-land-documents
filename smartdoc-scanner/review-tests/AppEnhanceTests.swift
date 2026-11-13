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
@Suite(.serialized) struct AppEnhanceTests {
    private func photo() throws -> Data {
        let c = try #require(CGContext(data: nil, width: 900, height: 640, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.92, green: 0.86, blue: 0.87, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 900, height: 640))
        c.setFillColor(red: 0.55, green: 0.55, blue: 0.58, alpha: 1)
        c.fill(CGRect(x: 120, y: 200, width: 660, height: 240))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    private func scannedPDF(_ bytes: Data, visibleText: Bool = false) throws -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 450, height: 320)
        let consumer = try #require(CGDataConsumer(data: data))
        let c = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        c.beginPDFPage(nil)
        let provider = try #require(CGDataProvider(data: bytes as CFData))
        c.draw(try #require(CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent)), in: box)
        if visibleText {
            c.setFillColor(CGColor(gray: 0, alpha: 1))
            c.stroke(CGRect(x: 40, y: 40, width: 100, height: 60))
        }
        c.endPDFPage()
        c.closePDF()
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
        await model.closeDesk()
        model.cancelStep()
        model.alert = nil
        model.autoEnhance = false
        let batch = try await model.store.createBatch(name: name)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = nil
        return (model, batch.id)
    }

    @MainActor private func deliver(_ data: Data, to model: AppModel) async throws {
        let board = NSPasteboard(name: .init("AppEnhance-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(data, forType: .pdf))
        #expect(model.receive(pasteboard: board))
        try await settle { !model.isReceiving }
    }

    @MainActor @Test func offByDefaultAndOldPagesAreLeftAlone() async throws {
        let (model, batch) = try await prepare("off")
        model.noteScanRequested()
        try await deliver(try scannedPDF(try photo()), to: model)
        let before = try await model.store.batch(batch)
        #expect(before.cases[0].gcnPages[0].enhancement == nil)
        model.cancelStep()
        model.autoEnhance = true
        await model.reload()
        #expect(try await model.store.batch(batch).cases[0].gcnPages[0].enhancement == nil, "Turning the mode on must not touch saved pages")
    }

    @MainActor @Test func scanDocumentsPDFFollowsTheModeChosenWhenCameraOpened() async throws {
        let (model, batch) = try await prepare("scan")
        model.autoEnhance = true
        model.noteScanRequested()
        model.autoEnhance = false
        try await deliver(try scannedPDF(try photo()), to: model)
        #expect(try await model.store.batch(batch).cases[0].gcnPages[0].enhancement == .color1)
    }

    @MainActor @Test func unsuitablePDFStaysAsIsAndSaysWhy() async throws {
        let (model, batch) = try await prepare("blocked")
        model.autoEnhance = true
        model.noteScanRequested()
        try await deliver(try scannedPDF(try photo(), visibleText: true), to: model)
        #expect(try await model.store.batch(batch).cases[0].gcnPages[0].enhancement == nil)
        #expect(model.notice?.contains("Giữ nguyên PDF") == true)
    }

    @MainActor @Test func deskPhotoUsesChoiceAtShutter() async throws {
        let (model, batch) = try await prepare("desk")
        let data = try photo()
        var release: CheckedContinuation<Void, Never>?
        let session = try #require(await model.openDesk(first: .gt, capture: {
            await withCheckedContinuation { release = $0 }
            return data
        }))
        model.autoEnhance = true
        #expect(session.shoot())
        try await settle { release != nil }
        model.autoEnhance = false
        release?.resume()
        try await settle { session.phase == .ready }
        #expect(try await model.store.batch(batch).cases[0].gtPages[0].enhancement == .color1)
        release = nil
        #expect(session.shoot())
        try await settle { release != nil }
        release?.resume()
        try await settle { session.phase == .ready }
        #expect(try await model.store.batch(batch).cases[0].gtPages[1].enhancement == nil)
        await model.closeDesk()
    }

    @MainActor @Test func beforeAndAfterDifferButOnlyInPreview() async throws {
        let (model, batch) = try await prepare("preview")
        model.noteScanRequested()
        try await deliver(try scannedPDF(try photo()), to: model)
        let record = try #require(try await model.store.batch(batch).cases.first)
        model.setEnhancement(.color1, record: record, kind: .gcn, pages: record.gcnPages)
        try await settle { model.currentBatch?.cases.first?.gcnPages.first?.enhancement == .color1 }
        let saved = try #require(model.currentBatch?.cases.first)
        let after = try #require(await model.previewDocument(for: saved, kind: .gcn))
        let before = try #require(await model.previewDocument(for: saved, kind: .gcn, enhanced: false))
        func center(_ document: PDFDocument) throws -> CGFloat {
            let page = try #require(document.page(at: 0))
            let tiff = try #require(page.thumbnail(of: CGSize(width: 90, height: 64), for: .mediaBox).tiffRepresentation)
            let rep = try #require(NSBitmapImageRep(data: tiff))
            return try #require(rep.colorAt(x: 45, y: 32)?.usingColorSpace(.sRGB)).greenComponent
        }
        #expect(try center(after) < center(before) - 0.05)
        #expect(model.currentBatch?.cases.first?.gcnPages.first?.enhancement == .color1, "Comparing changes nothing")
    }

    @MainActor private func file(_ model: AppModel) throws -> URL {
        let path = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        let url = URL(fileURLWithPath: path).appendingPathComponent("file-\(UUID()).pdf")
        try scannedPDF(try photo()).write(to: url)
        return url
    }

    @MainActor private func twoBatches(_ name: String) async throws -> (AppModel, UUID, UUID) {
        let (model, batch) = try await prepare(name)
        let other = try await model.store.createBatch(name: name + "-other")
        await model.reload()
        model.selection = .batch(batch)
        return (model, batch, other.id)
    }

    @MainActor @Test func fileArrivingWithoutCameraDoesNotTakeTheNextRequest() async throws {
        let (model, batch, other) = try await twoBatches("file")
        model.receive(files: [try file(model)])
        #expect(!model.awaitingScan)
        model.selection = .batch(other)
        model.noteScanRequested()
        try await settle { !model.isReceiving }
        #expect(model.awaitingScan && model.armed == .newCase(batchID: other), "The open camera keeps its own request")
        #expect(try await model.store.batch(batch).cases.count == 1, "The file stays where it was accepted")
        #expect(try await model.store.batch(other).cases.isEmpty)
        model.cancelStep()
    }

    @MainActor @Test func filesInOneBatchStillPairAsGCNThenGT() async throws {
        let (model, batch, _) = try await twoBatches("pair")
        model.receive(files: [try file(model)])
        model.receive(files: [try file(model)])
        try await settle { !model.isReceiving }
        let cases = try await model.store.batch(batch).cases
        #expect(cases.count == 1 && cases[0].gcnPages.count == 1 && cases[0].gtPages.count == 1)
    }

    @MainActor @Test func filesStillPairAfterTheUserMovesOn() async throws {
        let (model, batch, other) = try await twoBatches("pair-away")
        model.receive(files: [try file(model)])
        model.receive(files: [try file(model)])
        model.selection = .batch(other)
        try await settle { !model.isReceiving }
        let cases = try await model.store.batch(batch).cases
        #expect(cases.count == 1 && cases[0].gcnPages.count == 1 && cases[0].gtPages.count == 1)
        #expect(try await model.store.batch(other).cases.isEmpty)
        #expect(model.selection == .batch(other), "The screen stays on the batch in use")
        #expect(model.step == .idle)
    }

    @MainActor @Test func queuedFileDoesNotPullWorkOnOtherBatchBack() async throws {
        let (model, batch, other) = try await twoBatches("in-use")
        let made = try await model.store.commit(pages: [PagePayload(data: try scannedPDF(try photo()), fileExtension: "pdf", width: 450, height: 320)],
                                                to: .newCase(batchID: other))
        await model.reload()
        model.receive(files: [try file(model)])
        model.selection = .batch(other)
        model.selectedCase = made.caseID
        let record = try #require(model.currentCase)
        model.beginGT(for: record)
        let working = model.step
        try await settle { !model.isReceiving }
        #expect(model.step == working, "Work on the other batch stays in progress")
        #expect(model.selection == .batch(other) && model.selectedCase == made.caseID)
        #expect(try await model.store.batch(batch).cases.first?.gcnPages.count == 1)
        model.cancelStep()
    }

    @MainActor @Test func nextFileAfterCancelledStepKeepsTheStepItWasAcceptedFor() async throws {
        let (model, batch, _) = try await twoBatches("step")
        let made = try await model.store.commit(pages: [PagePayload(data: try scannedPDF(try photo()), fileExtension: "pdf", width: 450, height: 320)],
                                                to: .newCase(batchID: batch))
        await model.reload()
        model.selectedCase = made.caseID
        model.beginGT(for: try #require(model.currentCase))
        model.receive(files: [try file(model)])
        model.cancelStep()
        try await settle { !model.isReceiving }
        let cases = try await model.store.batch(batch).cases
        #expect(cases.count == 1 && cases[0].gtPages.count == 1, "The file was accepted as this person's GT")
    }

    @MainActor @Test func failedScanStaysWithItsRequestAndDoesNotCancelTheNextOne() async throws {
        let (model, batch) = try await prepare("failed")
        await model.store.setFaultInjector { if $0 == "beforeManifest" { throw SmartDocError.storageFull } }
        model.noteScanRequested()
        let board = NSPasteboard(name: .init("AppEnhance-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(try scannedPDF(try photo()), forType: .pdf))
        #expect(model.receive(pasteboard: board))
        model.noteScanRequested(first: .gt)
        try await settle { !model.isReceiving }
        await model.store.setFaultInjector(nil)
        #expect(model.failedScans.count == 1 && model.failedScans.first?.target == .newCase(batchID: batch))
        #expect(model.awaitingScan, "The failure of the first scan must not cancel the second camera")
        model.discardFailedScan()
        model.cancelStep()
    }

    @MainActor @Test func togglingKeepsNameAndDoesNotReadAgain() async throws {
        let (model, batch) = try await prepare("name")
        model.noteScanRequested()
        try await deliver(try scannedPDF(try photo()), to: model)
        var record = try #require(try await model.store.batch(batch).cases.first)
        try await settle { model.currentBatch?.cases.first?.serialStatus != .pending }
        let updated = try await model.store.setSerial(batchID: batch, caseID: record.id, serial: Serial("AB 654321"), status: .auto)
        record = try #require(updated.cases.first)
        await model.reload()
        model.setEnhancement(.color1, record: record, kind: .gcn, pages: record.gcnPages)
        try await settle { model.currentBatch?.cases.first?.gcnPages.first?.enhancement == .color1 }
        let saved = try #require(model.currentBatch?.cases.first)
        #expect(saved.serial == record.serial && saved.serialStatus == .auto)
        #expect(saved.gcnVersion == record.gcnVersion && saved.serialVersion == record.serialVersion)
    }
}
