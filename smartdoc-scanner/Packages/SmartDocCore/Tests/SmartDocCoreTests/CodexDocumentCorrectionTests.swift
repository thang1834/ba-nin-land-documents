import AppKit
import PDFKit
import Testing
@testable import SmartDocCore

@Suite struct CodexDocumentCorrectionTests {
    private func page(_ gray: CGFloat) throws -> PagePayload {
        let bytes = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 100, height: 140)
        let consumer = try #require(CGDataConsumer(data: bytes))
        let context = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        context.setFillColor(CGColor(gray: gray, alpha: 1))
        context.fill(box)
        context.endPDFPage()
        context.closePDF()
        return PagePayload(data: bytes as Data, fileExtension: "pdf", width: 100, height: 140)
    }

    private func renderedGray(_ page: PDFPage) throws -> CGFloat {
        let bytes = try #require(page.thumbnail(of: CGSize(width: 30, height: 40), for: .mediaBox).tiffRepresentation)
        let image = try #require(NSBitmapImageRep(data: bytes))
        let color = try #require(image.colorAt(x: image.pixelsWide / 2, y: image.pixelsHigh / 2)?.usingColorSpace(.deviceGray))
        return color.whiteComponent
    }

    @Test func correctMisfiledGTReopenAppendGCNThenExportWithoutLosingPages() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexCorrection-" + UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let batch = try await store.createBatch(name: "SYNTHETIC-correction")
        let misfiled = try await store.commit(pages: [page(0.35)], to: .newCase(batchID: batch.id))
        let id = misfiled.caseID
        let named = try await store.setSerial(batchID: batch.id, caseID: id, serial: Serial("AB 123456"), status: .auto)
        let before = try #require(named.cases.first)
        let original = try #require(before.gcnPages.first)
        let originalURL = await store.pageURL(batchID: batch.id, page: original)
        let originalBytes = try Data(contentsOf: originalURL)
        _ = try await store.markExported(batch.id, revision: named.revision)
        let moved = try await store.movePages(batchID: batch.id, caseID: id, pageIDs: [original.id], from: .gcn)
        #expect(moved.batch.changedSinceExport)
        #expect(!BatchExporter.check(moved.batch).canExport)
        #expect(!moved.needsReading)
        #expect(try Data(contentsOf: originalURL) == originalBytes)
        let stale = try await store.applyReading(batchID: batch.id, caseID: id,
                                                gcnVersion: before.gcnVersion, serialVersion: before.serialVersion,
                                                status: .auto, serial: Serial("CD 654321"), suggestion: nil)
        #expect(stale == nil, "The old GCN reading cannot name the GT-only case after correction")

        let reopened = try BatchStore(root: root.appendingPathComponent("Batches"))
        let restored = try #require(try await reopened.batch(batch.id).cases.first)
        #expect(restored.id == id && restored.gcnPages.isEmpty && restored.gtPages == [original])
        #expect(restored.serial == nil && restored.displayName == "Chờ GCN")
        let joined = try await reopened.commit(pages: [page(0.15), page(0.75)], to: .gcn(batchID: batch.id, caseID: id))
        let complete = try #require(joined.batch.cases.first)
        #expect(joined.batch.cases.count == 1 && joined.needsReading)
        #expect(complete.gcnPages.count == 2 && complete.gtPages == [original])
        let ready = try #require(try await reopened.applyReading(batchID: batch.id, caseID: id,
                                                               gcnVersion: complete.gcnVersion, serialVersion: complete.serialVersion,
                                                               status: .auto, serial: Serial("EF 765432"), suggestion: nil))
        let exported = try await BatchExporter.export(batch: ready, store: reopened, destination: root.appendingPathComponent("Export"))
        #expect(exported.fileCount == 2)
        let gcn = try #require(PDFDocument(url: exported.folder.appendingPathComponent("EF 765432-GCN.pdf")))
        let gt = try #require(PDFDocument(url: exported.folder.appendingPathComponent("EF 765432-GT.pdf")))
        try withExtendedLifetime((gcn, gt)) {
            #expect(gcn.pageCount == 2 && gt.pageCount == 1)
            let a = try renderedGray(#require(gcn.page(at: 0)))
            let b = try renderedGray(#require(gcn.page(at: 1)))
            let c = try renderedGray(#require(gt.page(at: 0)))
            #expect(a < c && c < b, "Export must preserve the distinct source pages in their corrected groups and order")
            #expect(b - a > 0.3, "The rendering comparison must distinguish the synthetic pages")
        }
        #expect(try Data(contentsOf: originalURL) == originalBytes, "Correction and export must retain the original scan bytes")
    }
}
