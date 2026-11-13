import CoreGraphics
import CoreText
import Foundation
import PDFKit
import SmartDocCore
import Testing

/// Only artificial coloured sheets are drawn here. No document text or images come from a real case.
@Suite(.serialized) struct CodexGCNSizeTests {
    enum Wrapper { case picture, outsideInk, priorEdgeMark, twoPictures, annotation }
    private let letter = CGRect(x: 0, y: 0, width: 612, height: 792)
    private let first = CGRect(x: 39, y: 32, width: 534, height: 728)
    private let second = CGRect(x: 32, y: 205, width: 548, height: 382)
    private let serial = Serial("XZ 00123456")!

    private func fakePaper(width: Int, height: Int) throws -> CGImage {
        let context = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(CGColor(gray: 0.84, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        // Four printed registration marks near the physical paper edges, not outside the scanned image.
        for (index, rgb) in [[0.85,0.1,0.08],[0.1,0.65,0.15],[0.1,0.2,0.85],[0.69,0.12,0.70]].enumerated() {
            let w = CGFloat(width), h = CGFloat(height)
            context.setFillColor(CGColor(red: rgb[0], green: rgb[1], blue: rgb[2], alpha: 1))
            context.fill(CGRect(x: w * (index % 2 == 0 ? 0.013 : 0.937),
                                y: h * (index < 2 ? 0.013 : 0.937), width: w * 0.05, height: h * 0.05))
        }
        return try #require(context.makeImage())
    }

    private func page(_ frame: CGRect, _ mode: Wrapper = .picture) throws -> PagePayload {
        var media = letter
        let bytes = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: bytes))
        let ctx = try #require(CGContext(consumer: consumer, mediaBox: &media, nil))
        ctx.beginPDFPage(nil)
        let image = try fakePaper(width: Int(frame.width)*2, height: Int(frame.height)*2)
        if mode == .priorEdgeMark {
            ctx.setFillColor(CGColor(red: 0.65, green: 0.12, blue: 0.12, alpha: 1))
            ctx.fill(CGRect(x: 70, y: frame.maxY + 4, width: 55, height: 8))
        }
        ctx.draw(image, in: frame)
        if mode == .outsideInk {
            ctx.setFillColor(CGColor(gray: 0.15, alpha: 1))
            ctx.fill(CGRect(x: 35, y: 710, width: 75, height: 25))
        }
        if mode == .twoPictures { ctx.draw(image, in: CGRect(x: 75, y: 690, width: 100, height: 65)) }
        ctx.endPDFPage(); ctx.closePDF()
        var source = bytes as Data
        if mode == .annotation {
            let doc = try #require(PDFDocument(data: source))
            let note = PDFAnnotation(bounds: CGRect(x: 32, y: 703, width: 22, height: 26), forType: .text, withProperties: nil)
            note.contents = "Synthetic note"
            doc.page(at: 0)?.addAnnotation(note)
            source = try #require(doc.dataRepresentation())
        }
        return try #require(ScanImport.payloads(fromPDF: source).first)
    }

    private func export(_ pages: [PagePayload], to root: URL, turnFirst: Bool = false, gt: PagePayload? = nil) async throws -> ExportResult {
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let initial = try await store.createBatch(name: "SYNTHETIC")
        let (batch, caseID) = try await store.addPages(batchID: initial.id, caseID: nil, kind: .gcn, images: pages)
        if turnFirst {
            let id = try #require(batch.cases.first?.gcnPages.first?.id)
            _ = try await store.rotatePage(batchID: batch.id, caseID: caseID, kind: .gcn, pageID: id)
        }
        if let gt { _ = try await store.addPages(batchID: batch.id, caseID: caseID, kind: .gt, images: [gt]) }
        let ready = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: serial, status: .confirmed)
        let saved = try #require(ready.cases.first)
        let result = try await BatchExporter.export(batch: ready, store: store, destination: root.appendingPathComponent("out"))
        for (i, record) in saved.gcnPages.enumerated() {
            let file = await store.pageURL(batchID: ready.id, page: record)
            #expect(try Data(contentsOf: file) == pages[i].data)
        }
        #expect(saved.serial == serial && saved.serialStatus == .confirmed)
        return result
    }

    private func document(_ result: ExportResult, kind: DocumentKind) throws -> CGPDFDocument {
        try #require(CGPDFDocument(result.folder.appendingPathComponent(Naming.fileName(serial: serial, kind: kind)) as CFURL))
    }

    private func root() throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("Codex-GCN-Geometry-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    /// Occupied width on the exported A4 sheet and survival of each coloured corner mark.
    private func extent(_ page: CGPDFPage) throws -> (width: Double, markers: [Int]) {
        let img = try #require(ImageTools.render(page: page, maxEdge: 840))
        let w = img.width, h = img.height
        var pixels = [UInt8](repeating: 0, count: w*h*4)
        try pixels.withUnsafeMutableBytes { p in
            let ctx = try #require(CGContext(data: p.baseAddress, width: w, height: h, bitsPerComponent: 8,
                bytesPerRow: w*4, space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
        }
        var xmin = w, xmax = 0, count = [0,0,0,0]
        for i in stride(from: 0, to: pixels.count, by: 4) {
            let r = Int(pixels[i]), g = Int(pixels[i+1]), b = Int(pixels[i+2])
            if min(r,g,b) < 235 { xmin = min(xmin,(i/4)%w); xmax = max(xmax,(i/4)%w) }
            if r > g+70 && r > b+70 { count[0] += 1 }
            if g > r+60 && g > b+55 { count[1] += 1 }
            if b > r+75 && b > g+75 { count[2] += 1 }
            if r > g+55 && b > g+55 { count[3] += 1 }
        }
        return (Double(xmax-xmin+1)/Double(w),count)
    }

    @Test func bothSpreadsFillLandscapeA4WithEveryPrintedCorner() async throws {
        let temp = try root(); defer { try? FileManager.default.removeItem(at: temp) }
        let result = try await export([page(first),page(second)], to: temp, turnFirst: true)
        let doc = try document(result, kind: .gcn)
        #expect(doc.numberOfPages == 2)
        var fractions: [Double] = []
        for index in 1...2 {
            let p = try #require(doc.page(at: index))
            let rect = p.getBoxRect(.mediaBox)
            #expect(abs(rect.width - PDFComposer.a4Long) < 1 && abs(rect.height - PDFComposer.a4Short) < 1,
                    "Both sides of the open booklet belong on landscape A4")
            let ink = try extent(p)
            #expect(ink.width > 0.915, "The full booklet must occupy most of the sheet width")
            #expect(ink.markers.allSatisfy { $0 > 120 }, "All four marks near the edges must remain visible")
            fractions.append(ink.width)
        }
        #expect(abs(fractions[0]-fractions[1]) < 0.065)
    }

    @Test func reexportingAnOldLayoutDoesNotMarkTheNewPDFUploaded() async throws {
        let temp = try root(); defer { try? FileManager.default.removeItem(at: temp) }
        let files = temp.appendingPathComponent("Batches")
        let store = try BatchStore(root: files)
        let initial = try await store.createBatch(name: "SYNTHETIC")
        let (_, caseID) = try await store.addPages(batchID: initial.id, caseID: nil, kind: .gcn, images: [page(second)])
        let named = try await store.setSerial(batchID: initial.id, caseID: caseID, serial: serial, status: .confirmed)
        _ = try await store.markExported(initial.id, revision: named.revision)
        _ = try await store.markUploaded(initial.id, revision: named.revision)
        let manifest = files.appendingPathComponent(initial.id.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: manifest)) as? [String: Any])
        json.removeValue(forKey: "exportedLayout")
        try JSONSerialization.data(withJSONObject: json).write(to: manifest, options: .atomic)
        let reopened = try BatchStore(root: files)
        let legacy = try await reopened.batch(initial.id)
        #expect(legacy.changedSinceExport)
        #expect(!legacy.isUploaded, "The old local export must not count as a Drive copy of the new PDF")
        let current = try await reopened.markExported(initial.id, revision: legacy.revision)
        #expect(!current.changedSinceExport)
        #expect(!current.isUploaded, "A local re-export does not upload those new bytes to Drive")
        let sent = try await reopened.markUploaded(initial.id, revision: current.revision)
        #expect(sent.isUploaded)
    }

    @Test func uncertifiedLayoutAndSupportingDocumentsKeepTheirCanvas() async throws {
        let temp = try root(); defer { try? FileManager.default.removeItem(at: temp) }
        let input = try [page(second,.outsideInk),page(second,.twoPictures),page(second,.annotation),page(second,.priorEdgeMark)]
        let result = try await export(input, to: temp, gt: page(second))
        let gcn = try document(result, kind: .gcn)
        #expect(gcn.numberOfPages == 4)
        for index in 1...4 {
            let rect = try #require(gcn.page(at: index)).getBoxRect(.mediaBox)
            #expect(rect.height > rect.width, "Preserve original page for protected fixture at index \(index)")
        }
        let gt = try document(result, kind: .gt)
        let rect = try #require(gt.page(at: 1)).getBoxRect(.mediaBox)
        #expect(rect.height > rect.width)
    }
}
