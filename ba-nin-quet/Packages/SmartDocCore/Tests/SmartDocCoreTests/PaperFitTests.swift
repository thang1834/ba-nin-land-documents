import CoreGraphics
import CoreText
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Trang Letter giả, ảnh giấy đặt giữa nền trắng như bản quét iPhone. Không có giấy tờ thật.
enum FakeLetter {
    static let page = CGRect(x: 0, y: 0, width: 612, height: 792)
    static let upright = CGRect(x: 39, y: 32, width: 534, height: 728)
    static let flat = CGRect(x: 32, y: 205, width: 548, height: 382)

    static func photo(width: Int, height: Int) throws -> Data {
        let c = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.95, green: 0.85, blue: 0.87, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        c.setFillColor(red: 0.8, green: 0.1, blue: 0.1, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height / 20))
        c.setFillColor(red: 0.1, green: 0.1, blue: 0.7, alpha: 1)
        c.fill(CGRect(x: 0, y: height - height / 20, width: width, height: height / 20))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), [kCGImageDestinationLossyCompressionQuality: 0.92] as CFDictionary)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    enum Extra { case none, text, hiddenText, line, annotation, darkMargin, twoImages, tilted }

    static func pdf(_ frame: CGRect, extra: Extra = .none, media: CGRect = page, pageRotation: Int = 0) throws -> Data {
        let bytes = try photo(width: min(Int(frame.width * 2), 1600), height: min(Int(frame.height * 2), 1600))
        let provider = try #require(CGDataProvider(data: bytes as CFData))
        let image = try #require(CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent))
        let data = NSMutableData()
        var box = media
        let consumer = try #require(CGDataConsumer(data: data))
        let c = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        var info: [String: Any] = [:]
        if pageRotation != 0 { info["Rotate"] = pageRotation }
        c.beginPDFPage(info.isEmpty ? nil : info as CFDictionary)
        if extra == .darkMargin {
            c.setFillColor(CGColor(gray: 0.4, alpha: 1))
            c.fill(media)
        }
        if extra == .tilted {
            c.translateBy(x: frame.midX, y: frame.midY)
            c.rotate(by: 0.05)
            c.draw(image, in: CGRect(x: -frame.width / 2, y: -frame.height / 2, width: frame.width, height: frame.height))
        } else {
            c.draw(image, in: frame)
        }
        if extra == .twoImages { c.draw(image, in: CGRect(x: 40, y: 20, width: 100, height: 60)) }
        if extra == .text || extra == .hiddenText {
            let font = CTFontCreateWithName("Helvetica" as CFString, 24, nil)
            let line = CTLineCreateWithAttributedString(NSAttributedString(string: "CHU THAT", attributes: [.font: font]))
            c.setTextDrawingMode(extra == .text ? .fill : .invisible)
            c.textPosition = CGPoint(x: frame.minX + 40, y: frame.midY)
            CTLineDraw(line, c)
        }
        if extra == .line {
            c.setStrokeColor(CGColor(gray: 0, alpha: 1))
            c.stroke(CGRect(x: frame.minX + 40, y: frame.minY + 40, width: 100, height: 60))
        }
        c.endPDFPage()
        c.closePDF()
        guard extra == .annotation else { return data as Data }
        let document = try #require(PDFDocument(data: data as Data))
        let first = try #require(document.page(at: 0))
        first.addAnnotation(PDFAnnotation(bounds: CGRect(x: 60, y: 60, width: 80, height: 40), forType: .square, withProperties: nil))
        return try #require(document.dataRepresentation())
    }

    static func firstPage(_ data: Data) throws -> CGPDFPage {
        let provider = try #require(CGDataProvider(data: data as CFData))
        return try #require(CGPDFDocument(provider)?.page(at: 1))
    }
}

@Suite struct PaperFitDetectionTests {
    private func frame(_ data: Data) throws -> CGRect? { PaperFit.frame(of: try FakeLetter.firstPage(data)) }

    private func near(_ a: CGRect?, _ b: CGRect) -> Bool {
        guard let a else { return false }
        return abs(a.minX - b.minX) < 1 && abs(a.minY - b.minY) < 1 && abs(a.width - b.width) < 1 && abs(a.height - b.height) < 1
    }

    @Test func uprightScanIsFound() throws { #expect(near(try frame(FakeLetter.pdf(FakeLetter.upright)), FakeLetter.upright)) }
    @Test func flatScanIsFound() throws { #expect(near(try frame(FakeLetter.pdf(FakeLetter.flat)), FakeLetter.flat)) }

    @Test func surviveSplittingIntoPages() throws {
        let pages = try ScanImport.payloads(fromPDF: FakeLetter.pdf(FakeLetter.flat))
        #expect(near(try frame(pages[0].data), FakeLetter.flat))
    }

    @Test func imageFillingThePageHasNothingToFit() throws {
        #expect(try frame(FakeLetter.pdf(FakeLetter.page)) == nil)
    }

    @Test func realTextKeepsThePage() throws { #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .text)) == nil) }
    @Test func hiddenTextKeepsThePage() throws { #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .hiddenText)) == nil) }
    @Test func vectorKeepsThePage() throws { #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .line)) == nil) }
    @Test func annotationKeepsThePage() throws { #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .annotation)) == nil) }
    @Test func coloredMarginKeepsThePage() throws { #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .darkMargin)) == nil) }
    @Test func twoImagesKeepThePage() throws { #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .twoImages)) == nil) }
    @Test func tiltedImageKeepsThePage() throws { #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .tilted)) == nil) }

    /// Dựng trang với lệnh vẽ tùy ý trước và sau ảnh.
    private func page(alpha: Bool = false, before: (CGContext) -> Void = { _ in }, around: ((CGContext, () -> Void) -> Void)? = nil) throws -> Data {
        let data = NSMutableData()
        var box = FakeLetter.page
        let consumer = try #require(CGDataConsumer(data: data))
        let c = try #require(CGContext(consumer: consumer, mediaBox: &box, nil))
        let bytes = try FakeLetter.photo(width: 548, height: 382)
        let provider = try #require(CGDataProvider(data: bytes as CFData))
        var image = try #require(CGImage(jpegDataProviderSource: provider, decode: nil, shouldInterpolate: true, intent: .defaultIntent))
        if alpha {
            let layer = try #require(CGContext(data: nil, width: 300, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
                                               space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
            layer.fillEllipse(in: CGRect(x: 0, y: 0, width: 300, height: 200))
            image = try #require(layer.makeImage())
        }
        c.beginPDFPage(nil)
        before(c)
        let draw = { c.draw(image, in: FakeLetter.flat) }
        if let around { around(c, draw) } else { draw() }
        c.endPDFPage()
        c.closePDF()
        return data as Data
    }

    private func mark(_ c: CGContext, gap: CGFloat) {
        c.setFillColor(CGColor(red: 0.6, green: 0.1, blue: 0.1, alpha: 1))
        c.fill(CGRect(x: 70, y: FakeLetter.flat.maxY + gap, width: 55, height: 8))
    }

    @Test(arguments: [0.5, 1, 4, 30] as [CGFloat])
    func markDrawnBeforeImageNearItsEdgeKeepsThePage(_ gap: CGFloat) throws {
        #expect(try frame(page(before: { mark($0, gap: gap) })) == nil)
    }

    @Test func thinStrokeBeforeImageKeepsThePage() throws {
        let data = try page(before: { c in
            c.setStrokeColor(CGColor(gray: 0.2, alpha: 1))
            c.setLineWidth(0.5)
            c.stroke(CGRect(x: 30, y: 203, width: 552, height: 386))
        })
        #expect(try frame(data) == nil)
    }

    @Test func whiteBackgroundBeforeImageIsFine() throws {
        let data = try page(before: { c in
            c.setFillColor(CGColor(gray: 1, alpha: 1))
            c.fill(FakeLetter.page)
        })
        #expect(near(try frame(data), FakeLetter.flat))
    }

    @Test func whiteRGBBackgroundBeforeImageIsFine() throws {
        let data = try page(before: { c in
            c.setFillColor(CGColor(red: 1, green: 1, blue: 1, alpha: 1))
            c.fill(FakeLetter.page)
        })
        #expect(near(try frame(data), FakeLetter.flat))
    }

    @Test func maskedImageKeepsThePage() throws {
        #expect(try frame(page(alpha: true)) == nil)
    }

    @Test func imageClippedToEllipseKeepsThePage() throws {
        let data = try page(around: { c, draw in
            c.saveGState()
            c.addEllipse(in: FakeLetter.flat)
            c.clip()
            draw()
            c.restoreGState()
        })
        #expect(try frame(data) == nil)
    }

    @Test func imageClippedSmallerThanItsFrameKeepsThePage() throws {
        let data = try page(around: { c, draw in
            c.saveGState()
            c.clip(to: FakeLetter.flat.insetBy(dx: 60, dy: 40))
            draw()
            c.restoreGState()
        })
        #expect(try frame(data) == nil)
    }

    @Test func clipCoveringTheWholePageIsFine() throws {
        let data = try page(around: { c, draw in
            c.saveGState()
            c.clip(to: FakeLetter.page)
            draw()
            c.restoreGState()
        })
        #expect(near(try frame(data), FakeLetter.flat))
    }

    @Test func pageKeptWhenMarkIsOutsideFacts() throws {
        // Lưới cuối vẫn phải thấy nét khi bộ đọc lệnh không biết tới nó: ở đây là ảnh thứ hai, bị chặn bởi đếm ảnh.
        #expect(try frame(FakeLetter.pdf(FakeLetter.flat, extra: .twoImages)) == nil)
    }

    /// Trang khổ lớn, ảnh ở giữa, lề trắng: đúng dạng được canh, chỉ khác kích thước.
    private func largePage(_ side: CGFloat) throws -> Data {
        let media = CGRect(x: 0, y: 0, width: side, height: side)
        return try FakeLetter.pdf(media.insetBy(dx: side * 0.05, dy: side * 0.2), media: media)
    }

    @Test func hugePageIsNotChecked() throws {
        #expect(try frame(largePage(14_400)) == nil, "Over the pixel budget the page stays as it is")
    }

    @Test func pageAtTheBudgetLimitIsStillChecked() throws {
        let side: CGFloat = 1_900 // 3800 × 3800 điểm ảnh, dưới trần.
        #expect(side * 2 * side * 2 <= CGFloat(PaperFit.maximumCheckPixels))
        #expect(try frame(largePage(side)) != nil)
    }

    @Test func pageJustOverTheBudgetIsNotChecked() throws {
        let side: CGFloat = 2_100 // 4200 × 4200 điểm ảnh, vượt trần.
        #expect(side * 2 * side * 2 > CGFloat(PaperFit.maximumCheckPixels))
        #expect(try frame(largePage(side)) == nil)
    }

    @Test func budgetCoversCommonPaperSizes() {
        for (width, height) in [(612.0, 792.0), (595.28, 841.89), (841.89, 1190.55)] {
            #expect(width * 2 * height * 2 <= PaperFit.maximumCheckPixels)
        }
    }

    @Test func tinyImageKeepsThePage() throws {
        #expect(try frame(FakeLetter.pdf(CGRect(x: 200, y: 300, width: 200, height: 150))) == nil)
    }

    @Test func enhancementWorksOnPagesWithMargins() throws {
        #expect(PDFContentInspector.inspect(data: try FakeLetter.pdf(FakeLetter.flat)) == .allowed(hiddenText: false))
    }
}

@Suite struct PaperFitComposeTests {
    private func temp(_ name: String) -> URL {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("Fit-" + UUID().uuidString)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent(name)
    }

    private func save(_ data: Data) throws -> URL {
        let url = temp("a.pdf")
        try data.write(to: url)
        return url
    }

    private func compose(_ sources: [PDFComposer.Source]) throws -> CGPDFDocument {
        let out = temp("out.pdf")
        try PDFComposer.write(sources, to: out)
        return try #require(CGPDFDocument(out as CFURL))
    }

    private func media(_ document: CGPDFDocument, _ index: Int = 1) throws -> CGRect {
        try #require(document.page(at: index)).getBoxRect(.mediaBox)
    }

    /// Hàng màu đầu và cuối của ảnh giả: còn cả hai nghĩa là không mất mép.
    private func edges(_ document: CGPDFDocument, _ index: Int = 1) throws -> (top: Bool, bottom: Bool, whiteShare: Double) {
        let page = try #require(document.page(at: index))
        let image = try #require(ImageTools.render(page: page, maxEdge: 900))
        let bytes = FakeSheet.pixels(image)
        var white = 0, red = false, blue = false
        for i in stride(from: 0, to: bytes.count, by: 4) {
            let r = bytes[i], g = bytes[i + 1], b = bytes[i + 2]
            if r > 248 && g > 248 && b > 248 { white += 1 }
            if r > 150 && g < 80 && b < 90 { red = true }
            if b > 120 && r < 90 && g < 90 { blue = true }
        }
        return (blue, red, Double(white) / Double(image.width * image.height))
    }

    @Test func bothFacesOfOneCertificateCometOutTheSameShape() throws {
        let one = try save(FakeLetter.pdf(FakeLetter.upright))
        let two = try save(FakeLetter.pdf(FakeLetter.flat))
        let document = try compose([.pdf(url: one, rotation: 90, fit: true), .pdf(url: two, rotation: 0, fit: true)])
        let first = try media(document, 1), second = try media(document, 2)
        #expect(first.width > first.height, "A portrait scan turned 90° is a landscape page")
        #expect(second.width > second.height, "A landscape scan must not sit small on a portrait page")
        #expect(first.size == second.size)
    }

    @Test func withoutFitTheOldShapeIsKept() throws {
        let two = try save(FakeLetter.pdf(FakeLetter.flat))
        let box = try media(try compose([.pdf(url: two, rotation: 0)]))
        #expect(box.height > box.width)
    }

    @Test func paperFillsThePageAndEveryEdgeRemains() throws {
        let two = try save(FakeLetter.pdf(FakeLetter.flat))
        let result = try edges(try compose([.pdf(url: two, rotation: 0, fit: true)]))
        #expect(result.top && result.bottom, "Nothing of the paper may be cut")
        #expect(result.whiteShare < 0.1, "\(result.whiteShare)")
    }

    @Test func aspectRatioIsKept() throws {
        let two = try save(FakeLetter.pdf(FakeLetter.flat))
        let (_, frame) = PDFComposer.layout(contentSize: FakeLetter.flat.size)
        #expect(abs(frame.width / frame.height - FakeLetter.flat.width / FakeLetter.flat.height) < 0.001)
        _ = two
    }

    @Test func enhancedPageFitsTheSameWay() throws {
        let two = try save(FakeLetter.pdf(FakeLetter.flat))
        let document = try compose([.pdf(url: two, rotation: 0, enhancement: .color1, fit: true)])
        let box = try media(document)
        #expect(box.width > box.height)
        let result = try edges(document)
        #expect(result.top && result.bottom && result.whiteShare < 0.1)
        let page = try #require(document.page(at: 1))
        #expect(BatchValidator.largestImage(page) > 0.7, "The image stays at its native size, not page-scaled")
    }

    @Test func gtIsNeverFitted() {
        let page = PageRecord(file: "a.pdf", width: 1, height: 1)
        #expect(!page.fitsPaper(in: .gt))
        #expect(page.fitsPaper(in: .gcn))
    }

    @Test func textPDFIsNotCutEvenWhenAsked() throws {
        let two = try save(FakeLetter.pdf(FakeLetter.flat, extra: .text))
        let box = try media(try compose([.pdf(url: two, rotation: 0, fit: true)]))
        #expect(box.height > box.width, "Stays on the full page")
    }

    @Test func pageRotationFlagIsRespected() throws {
        let rotated = try save(FakeLetter.pdf(FakeLetter.flat, pageRotation: 90))
        let box = try media(try compose([.pdf(url: rotated, rotation: 0, fit: true)]))
        #expect(box.height > box.width, "A flat scan on a page turned 90° reads as portrait")
    }
}

@Suite struct PaperFitStoreTests {
    private func scan(_ frame: CGRect) throws -> PagePayload {
        PagePayload(data: try FakeLetter.pdf(frame), fileExtension: "pdf", width: 1000, height: 700)
    }

    private func fixture(kind: DocumentKind = .gcn) async throws -> (BatchStore, URL, UUID, UUID, PageRecord) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("FitStore-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let made = try await store.commit(pages: [try scan(FakeLetter.flat)], to: kind == .gcn ? .newCase(batchID: batch.id) : .newCaseFromGT(batchID: batch.id))
        let page = try #require(made.batch.cases.first?.pages(kind).first)
        return (store, root, batch.id, made.caseID, page)
    }

    @Test func keepingFullPageIsReversibleAndTouchesNothingElse() async throws {
        let (store, _, b, c, page) = try await fixture()
        _ = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        _ = try await store.rotatePage(batchID: b, caseID: c, kind: .gcn, pageID: page.id)
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 01234567"), status: .confirmed)
        let before = try #require(try await store.batch(b).cases.first)
        let url = await store.pageURL(batchID: b, page: page)
        let bytes = try Data(contentsOf: url)
        let kept = try await store.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        let after = try #require(kept.cases.first)
        #expect(after.gcnPages[0].keepsFullPage == true && !after.gcnPages[0].fitsPaper(in: .gcn))
        #expect(after.gcnPages[0].rotation == 90 && after.gcnPages[0].enhancement == .color1 && after.gcnPages[0].file == page.file)
        #expect(after.serial == before.serial && after.serialStatus == .confirmed && after.gcnVersion == before.gcnVersion)
        #expect(try Data(contentsOf: url) == bytes)
        #expect(kept.revision > (try await store.batch(b).revision) - 1)
        let back = try await store.setKeepsFullPage(false, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        #expect(back.cases[0].gcnPages[0].keepsFullPage == nil)
    }

    @Test func oldExportOfPDFGCNMustBeRepeated() async throws {
        let (store, _, b, _, _) = try await fixture()
        var batch = try await store.markExported(b, revision: try await store.batch(b).revision)
        #expect(!batch.changedSinceExport, "A fresh export is current")
        batch.exportedLayout = nil
        #expect(batch.exportUsesOldLayout && batch.changedSinceExport, "Exported before paper fit")
        batch.uploadedRevision = batch.revision
        #expect(!batch.isUploaded, "An old upload no longer counts as current")
        batch.exportedLayout = PaperFit.layoutVersion
        #expect(!batch.changedSinceExport && batch.isUploaded)
    }

    @Test func exportWithOnlyPhotosOrGTStaysCurrent() async throws {
        let (store, _, b, _, _) = try await fixture(kind: .gt)
        var batch = try await store.markExported(b, revision: try await store.batch(b).revision)
        batch.exportedLayout = nil
        #expect(!batch.exportUsesOldLayout, "GT is never fitted, so its files did not change")
    }

    @Test func pageKeptAtFullSizeNeedsNoRepeat() async throws {
        let (store, _, b, c, page) = try await fixture()
        _ = try await store.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        var batch = try await store.markExported(b, revision: try await store.batch(b).revision)
        batch.exportedLayout = nil
        #expect(!batch.exportUsesOldLayout)
    }

    /// Tải bằng PDF dựng mới thì đã đúng, dù bản xuất trên máy còn theo cách cũ.
    @Test func aFreshUploadCountsEvenWithAnOldExport() async throws {
        let (store, root, b, _, _) = try await fixture()
        let revision = try await store.batch(b).revision
        _ = try await store.markExported(b, revision: revision)
        let url = root.appendingPathComponent(b.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        json.removeValue(forKey: "exportedLayout")
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        let reopened = try BatchStore(root: root)
        let old = try await reopened.batch(b)
        #expect(old.exportUsesOldLayout)
        let uploaded = try await reopened.markUploaded(b, revision: revision, layout: PaperFit.layoutVersion)
        #expect(uploaded.isUploaded)
        let again = try await reopened.markExported(b, revision: revision)
        #expect(again.isUploaded, "Xuất lại không làm bản đã tải thành sai")
    }

    @Test func repeatingAnOldExportDoesNotCountAsUploaded() async throws {
        let (store, root, b, _, _) = try await fixture()
        let revision = try await store.batch(b).revision
        _ = try await store.markExported(b, revision: revision)
        _ = try await store.markUploaded(b, revision: revision)
        let url = root.appendingPathComponent(b.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        json.removeValue(forKey: "exportedLayout")
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        let reopened = try BatchStore(root: root)
        let again = try await reopened.markExported(b, revision: revision)
        #expect(!again.changedSinceExport)
        #expect(!again.isUploaded, "Drive still holds the old file")
    }

    // MARK: Bản dựng 3, trước khi sửa lỗi đường viền che mực ở mép giấy

    /// Ghi manifest như app trước bản sửa để lại, rồi mở lại kho. Số 3 ghi cố định, không lấy từ `layoutVersion`,
    /// để lần tăng sau các ca này vẫn nói đúng về bản này.
    private func reopenedAsLayoutThree(root: URL, batch: UUID, exported: Bool = true, uploaded: Bool = true) throws -> BatchStore {
        let url = root.appendingPathComponent(batch.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        if exported { json["exportedLayout"] = 3 }
        if uploaded { json["uploadedLayout"] = 3 }
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        return try BatchStore(root: root)
    }

    /// Đã xuất và đã tải đúng revision hiện tại.
    private func finished(_ store: BatchStore, _ batch: UUID) async throws -> Int {
        let revision = try await store.batch(batch).revision
        _ = try await store.markExported(batch, revision: revision)
        _ = try await store.markUploaded(batch, revision: revision, layout: PaperFit.layoutVersion)
        return revision
    }

    @Test func theMarginFixIsANewLayout() {
        #expect(PaperFit.layoutVersion > 3, "PDF của bản 3 có thể đã che mực sát mép giấy")
    }

    @Test func layoutThreeExportAndUploadOfAPDFGCNBecomeStale() async throws {
        let (store, root, b, _, _) = try await fixture()
        _ = try await finished(store, b)
        let old = try await reopenedAsLayoutThree(root: root, batch: b).batch(b)
        #expect(old.exportedLayout == 3 && old.uploadedLayout == 3)
        #expect(old.exportUsesOldLayout && old.changedSinceExport)
        #expect(!old.isUploaded)
    }

    @Test func eitherLayoutThreeRecordIsEnoughToBeStale() async throws {
        let (store, root, b, _, _) = try await fixture()
        let revision = try await store.batch(b).revision
        _ = try await store.markExported(b, revision: revision)
        let exportOnly = try await reopenedAsLayoutThree(root: root, batch: b, uploaded: false).batch(b)
        #expect(exportOnly.changedSinceExport && !exportOnly.isUploaded)

        let (store2, root2, b2, _, _) = try await fixture()
        _ = try await store2.markUploaded(b2, revision: try await store2.batch(b2).revision, layout: PaperFit.layoutVersion)
        let uploadOnly = try await reopenedAsLayoutThree(root: root2, batch: b2, exported: false).batch(b2)
        #expect(!uploadOnly.isUploaded, "Tải không cần xuất nên phải tự nhận ra bản cũ")
        #expect(!uploadOnly.exportUsesOldLayout, "Chưa xuất thì không có file nào trên máy để báo")

        let (store3, root3, b3, _, _) = try await fixture()
        let revision3 = try await store3.batch(b3).revision
        _ = try await store3.markExported(b3, revision: revision3)
        _ = try await store3.markUploaded(b3, revision: revision3)
        let unknown = try await reopenedAsLayoutThree(root: root3, batch: b3, uploaded: false).batch(b3)
        #expect(!unknown.isUploaded, "Lần tải không ghi cách dựng thì theo cách dựng của bản đã xuất")
    }

    @Test func repeatingALayoutThreeExportLeavesTheDriveCopyStale() async throws {
        let (store, root, b, _, _) = try await fixture()
        let revision = try await finished(store, b)
        let old = try reopenedAsLayoutThree(root: root, batch: b)
        let again = try await old.markExported(b, revision: revision)
        #expect(!again.changedSinceExport && again.exportedLayout == PaperFit.layoutVersion)
        #expect(!again.isUploaded && again.uploadedRevision == nil, "Drive vẫn giữ PDF bản 3")
    }

    @Test func aFreshUploadClearsLayoutThreeWithoutTouchingTheExport() async throws {
        let (store, root, b, _, _) = try await fixture()
        let revision = try await finished(store, b)
        let old = try reopenedAsLayoutThree(root: root, batch: b)
        let uploaded = try await old.markUploaded(b, revision: revision, layout: PaperFit.layoutVersion)
        #expect(uploaded.isUploaded)
        #expect(uploaded.changedSinceExport, "Tải lại không sửa được file đã xuất trên máy")
        #expect(try await old.markExported(b, revision: revision).isUploaded, "Bản trên Drive đã là bản mới")
    }

    @Test func layoutThreeStaysCurrentForAGTOnlyBatch() async throws {
        let (store, root, b, _, _) = try await fixture(kind: .gt)
        let revision = try await finished(store, b)
        let reopened = try reopenedAsLayoutThree(root: root, batch: b)
        let old = try await reopened.batch(b)
        #expect(!old.exportUsesOldLayout && !old.changedSinceExport && old.isUploaded)
        #expect(try await reopened.markExported(b, revision: revision).isUploaded)
    }

    @Test func layoutThreeStaysCurrentWhenThePageKeepsItsFullSize() async throws {
        let (store, root, b, c, page) = try await fixture()
        _ = try await store.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        let revision = try await finished(store, b)
        let reopened = try reopenedAsLayoutThree(root: root, batch: b)
        let old = try await reopened.batch(b)
        #expect(!old.exportUsesOldLayout && !old.changedSinceExport && old.isUploaded)
        #expect(try await reopened.markExported(b, revision: revision).isUploaded)
    }

    @Test func layoutThreeStaysCurrentForGCNPhotos() async throws {
        // Ảnh chụp được cắt lúc nhập rồi lưu lại, bản dựng PDF không đổi gì trên chúng.
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("FitStore-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let b = try await store.createBatch(name: "giả").id
        let photo = PagePayload(jpeg: try FakeLetter.photo(width: 300, height: 200), width: 300, height: 200)
        _ = try await store.commit(pages: [photo], to: .newCase(batchID: b))
        _ = try await finished(store, b)
        let old = try await reopenedAsLayoutThree(root: root, batch: b).batch(b)
        #expect(!old.exportUsesOldLayout && old.isUploaded)
    }

    @Test func oneFittedPageMakesAMixedBatchStale() async throws {
        // Một trang GT và một trang giữ toàn trang không che được trang GCN còn lại.
        let (store, root, b, c, page) = try await fixture()
        _ = try await store.commit(pages: [try scan(FakeLetter.flat)], to: .gt(batchID: b, caseID: c))
        _ = try await store.commit(pages: [try scan(FakeLetter.flat)], to: .gcn(batchID: b, caseID: c))
        _ = try await store.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        _ = try await finished(store, b)
        let old = try await reopenedAsLayoutThree(root: root, batch: b).batch(b)
        #expect(old.exportUsesOldLayout && !old.isUploaded)
    }

    @Test func oldManifestWithoutLayoutOpens() async throws {
        let (store, root, b, _, _) = try await fixture()
        _ = try await store.markExported(b, revision: try await store.batch(b).revision)
        let url = root.appendingPathComponent(b.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        json["exportedLayout"] = nil
        json["schemaVersion"] = 3
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        let reopened = try BatchStore(root: root)
        let loaded = await reopened.loadAll()
        #expect(loaded.damaged.isEmpty)
        #expect(loaded.batches.first?.changedSinceExport == true)
    }

    @Test func schemaRisesOnlyWhenChoiceIsUsed() async throws {
        let (store, root, b, c, page) = try await fixture()
        let url = root.appendingPathComponent(b.uuidString).appendingPathComponent("manifest.json")
        func schema() throws -> Int { try #require((JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])?["schemaVersion"] as? Int) }
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        json["schemaVersion"] = 3
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        let reopened = try BatchStore(root: root)
        _ = await reopened.loadAll()
        _ = try await reopened.rotatePage(batchID: b, caseID: c, kind: .gcn, pageID: page.id)
        #expect(try schema() == 3)
        _ = try await reopened.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        #expect(try schema() == Batch.layoutSchema)
    }

    @Test func failedWriteLeavesChoiceUnchanged() async throws {
        let (store, _, b, c, page) = try await fixture()
        await store.setFaultInjector { if $0 == "beforeManifest" { throw SmartDocError.storageFull } }
        await #expect(throws: SmartDocError.storageFull) {
            _ = try await store.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        }
        await store.setFaultInjector(nil)
        #expect(try await store.batch(b).cases[0].gcnPages[0].keepsFullPage == nil)
    }

    @Test func exportUsesTheFitAndTheChoice() async throws {
        let (store, _, b, c, page) = try await fixture()
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 01234567"), status: .confirmed)
        func exported() async throws -> CGRect {
            let destination = FileManager.default.temporaryDirectory.appendingPathComponent("FitExport-" + UUID().uuidString)
            try FileManager.default.createDirectory(at: destination, withIntermediateDirectories: true)
            let batch = try await store.batch(b)
            let result = try await BatchExporter.export(batch: batch, store: store, destination: destination)
            let serial = try #require(Serial("AB 01234567"))
            let file = result.folder.appendingPathComponent(Naming.fileName(serial: serial, kind: .gcn))
            return try #require(CGPDFDocument(file as CFURL)?.page(at: 1)).getBoxRect(.mediaBox)
        }
        let fitted = try await exported()
        #expect(fitted.width > fitted.height)
        _ = try await store.setKeepsFullPage(true, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        let whole = try await exported()
        #expect(whole.height > whole.width, "Undo gives back the old shape")
    }
}
