import AppKit
import Foundation
import PDFKit
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run only in an isolated AppModelReview harness with SMARTDOC_ROOT=.../CodexRouting-...
/// Synthetic solid-color PDF pages contain no identity data.
@Suite(.serialized) struct CodexDocumentRoutingTests {
    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        #expect(root.contains("CodexRouting-"))
        UserDefaults.standard.set(root + "/Export", forKey: "exportFolder")
        let model = AppModel.shared
        for _ in 0..<500 {
            if !model.batches.isEmpty && !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(!model.batches.isEmpty)
        model.cancelStep()
        model.alert = nil
        return model
    }

    private func pdf(gray: CGFloat) throws -> Data {
        let data = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let consumer = try #require(CGDataConsumer(data: data))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: gray, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        return data as Data
    }

    // PDFKit rewrites PDF IDs when splitting a pasteboard document. Compare the
    // rendered synthetic color, not byte identity across two independent splits.
    private func gray(_ data: Data) -> CGFloat? {
        guard let document = PDFDocument(data: data), let page = document.page(at: 0) else { return nil }
        return withExtendedLifetime(document) {
            guard let bytes = page.thumbnail(of: CGSize(width: 24, height: 32), for: .mediaBox).tiffRepresentation,
                  let image = NSBitmapImageRep(data: bytes),
                  let color = image.colorAt(x: image.pixelsWide / 2, y: image.pixelsHigh / 2)?.usingColorSpace(.deviceGray) else { return nil }
            return color.whiteComponent
        }
    }

    private func sameSyntheticPage(_ data: Data, _ expected: Data) -> Bool {
        guard let a = gray(data), let b = gray(expected) else { return false }
        return abs(a - b) < 0.01
    }

    @MainActor private func deliver(_ data: Data, to model: AppModel) async throws {
        let board = NSPasteboard(name: .init("CodexDocumentKind-" + UUID().uuidString))
        defer { board.releaseGlobally() }
        board.clearContents()
        #expect(board.setData(data, forType: .pdf))
        #expect(model.receive(pasteboard: board))
        for _ in 0..<500 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        #expect(!model.isReceiving)
    }

    @MainActor @Test func cameraDestinationMustSurviveSidebarChange() async throws {
        let model = try await prepare()
        let first = try await model.store.createBatch(name: "camera-origin")
        let other = try await model.store.createBatch(name: "camera-other")
        await model.reload()
        model.selection = .batch(first.id)
        model.noteScanRequested()
        model.selection = .batch(other.id)
        try await deliver(pdf(gray: 0.2), to: model)
        let origin = try await model.store.batch(first.id)
        let unrelated = try await model.store.batch(other.id)
        #expect(origin.cases.count == 1, "Camera launch must pin the destination batch")
        #expect(unrelated.cases.isEmpty, "Changing the sidebar must not redirect an in-flight scan")
    }

    @MainActor @Test func lateGTCameraMustNotBecomeNewGCNAfterReuse() async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "late-GT-camera")
        let sourcePayload = try ScanImport.payloads(fromPDF: pdf(gray: 0.4))
        let gcnPayload = try ScanImport.payloads(fromPDF: pdf(gray: 0.1))
        let (_, sourceID) = try await model.store.addPages(batchID: batch.id, caseID: nil, kind: .gt, images: sourcePayload)
        let (withTarget, targetID) = try await model.store.addPages(batchID: batch.id, caseID: nil, kind: .gcn, images: gcnPayload)
        await model.reload()
        model.selection = .batch(batch.id)
        model.selectedCase = targetID
        let target = try #require(withTarget.cases.first { $0.id == targetID })
        model.beginGT(for: target)
        model.noteScanRequested()
        let source = GTSource(batchID: batch.id, caseID: sourceID, name: "Synthetic source", pageCount: 1, otherBatch: nil)
        model.reuseGT(from: source, for: targetID, in: batch.id)
        for _ in 0..<500 {
            if !model.isReceiving { break }
            try await Task.sleep(for: .milliseconds(10))
        }
        let incoming = try pdf(gray: 0.8)
        let expectedPage = try #require(ScanImport.payloads(fromPDF: incoming).first)
        #expect(sameSyntheticPage(expectedPage.data, incoming))
        #expect(!sameSyntheticPage(sourcePayload[0].data, incoming), "The visual comparison must distinguish the copied GT from the late scan")
        #expect(!sameSyntheticPage(gcnPayload[0].data, incoming))
        try await deliver(incoming, to: model)
        let saved = try await model.store.batch(batch.id)
        #expect(saved.cases.count == 2, "Late GT must never create another GCN case after reuse changes the step")
        let savedTarget = try #require(saved.cases.first { $0.id == targetID })
        #expect(savedTarget.gcnPages == target.gcnPages)
        var foundInCorrectGT = false
        for page in savedTarget.gtPages {
            let url = await model.store.pageURL(batchID: batch.id, page: page)
            if try sameSyntheticPage(Data(contentsOf: url), expectedPage.data) { foundInCorrectGT = true }
        }
        let retainedForCorrectGT = model.failedScans.contains {
            $0.target == .gt(batchID: batch.id, caseID: targetID) && $0.pages.contains { sameSyntheticPage($0.data, expectedPage.data) }
        }
        #expect(foundInCorrectGT || retainedForCorrectGT, "Accepted GT must be saved to its original case or retained for explicit recovery")
    }

    @MainActor @Test func gtFirstAndLaterGCNStayInOneCase() async throws {
        let model = try await prepare()
        let batch = try await model.store.createBatch(name: "GT-first-full-flow")
        let other = try await model.store.createBatch(name: "unrelated-sidebar")
        await model.reload()
        model.selection = .batch(batch.id)
        model.noteScanRequested(first: .gt)
        try await deliver(pdf(gray: 0.3), to: model)
        let waiting = try await model.store.batch(batch.id)
        let record = try #require(waiting.cases.first)
        #expect(waiting.cases.count == 1 && record.gcnPages.isEmpty && record.gtPages.count == 1)
        #expect(record.serial == nil && record.serialStatus == .missing)
        #expect(!BatchExporter.check(waiting).canExport)
        #expect(model.step == .gcn(batchID: batch.id, caseID: record.id))
        model.noteScanRequested()
        model.selection = .batch(other.id)
        try await deliver(pdf(gray: 0.7), to: model)
        let complete = try await model.store.batch(batch.id)
        let saved = try #require(complete.cases.first)
        #expect(complete.cases.count == 1 && saved.id == record.id)
        #expect(saved.gcnPages.count == 1 && saved.gtPages == record.gtPages)
        #expect(try await model.store.batch(other.id).cases.isEmpty)
        #expect(model.step == .idle)
    }
}
