import CoreGraphics
import CoreText
import Foundation
import PDFKit
import Testing
@testable import SmartDocCore

@Suite struct ScanPaperOutputTests {
    /// Synthetic open spread: corner fiducials close to the paper edge and a printed frame and fold inside.
    private func spread(tilted: Bool, bowed: Bool = false) throws -> CGImage {
        let w = 1440, h = 960
        let ctx = try #require(CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                                         space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        ctx.setFillColor(gray: 0.05, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
        let corners: [CGPoint] = tilted
            ? [.init(x: 38,y: 927), .init(x: 1424,y: 953), .init(x: 1438,y: 10), .init(x: 6,y: 29)]
            : [.init(x: 7,y: 953), .init(x: 1440,y: 953), .init(x: 1440,y: 6), .init(x: 7,y: 6)]
        ctx.move(to: corners[0])
        if bowed {
            ctx.addQuadCurve(to: corners[1], control: CGPoint(x: 720, y: 935))
            ctx.addLine(to: corners[2])
            ctx.addQuadCurve(to: corners[3], control: CGPoint(x: 720, y: 21))
            ctx.addQuadCurve(to: corners[0], control: CGPoint(x: 27, y: 480))
        } else {
            for pt in corners.dropFirst() { ctx.addLine(to: pt) }
        }
        ctx.closePath()
        ctx.setFillColor(gray: 0.98, alpha: 1); ctx.fillPath()
        ctx.setStrokeColor(red: 0.82, green: 0.55, blue: 0.45, alpha: 1)
        ctx.setLineWidth(3)
        ctx.stroke(CGRect(x: 48, y: 40, width: 1348, height: 875))
        ctx.setFillColor(gray: 0.6, alpha: 1); ctx.fill(CGRect(x: 718, y: 40, width: 3, height: 875))
        let colors: [(CGFloat, CGFloat, CGFloat)] = [(0.9,0.1,0.1), (0.05,0.75,0.1), (0.1,0.1,0.9), (0.8,0.08,0.75)]
        for (corner, color) in zip(corners, colors) {
            let x = corner.x + (corner.x < 720 ? 6 : -20)
            let y = corner.y + (corner.y < 480 ? 6 : -20)
            ctx.setFillColor(red: color.0, green: color.1, blue: color.2, alpha: 1)
            ctx.fill(CGRect(x: x, y: y, width: 14, height: 14))
        }
        return try #require(ctx.makeImage())
    }

    private func pdf(_ image: CGImage, annotation: Bool = false, hiddenText: Bool = false) throws -> Data {
        let bytes = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 612, height: 792)
        let ctx = try #require(CGContext(consumer: CGDataConsumer(data: bytes)!, mediaBox: &box, nil))
        ctx.beginPDFPage(nil)
        ctx.draw(image, in: CGRect(x: 26, y: 209, width: 560, height: 373.333))
        if hiddenText {
            let text = NSAttributedString(string: "ORIGINAL OCR", attributes: [
                .font: CTFontCreateWithName("Helvetica" as CFString, 18, nil)])
            ctx.setTextDrawingMode(.invisible)
            ctx.textPosition = CGPoint(x: 95, y: 440)
            CTLineDraw(CTLineCreateWithAttributedString(text), ctx)
        }
        ctx.endPDFPage(); ctx.closePDF()
        let doc = try #require(PDFDocument(data: bytes as Data))
        if annotation {
            let page = try #require(doc.page(at: 0))
            page.addAnnotation(PDFAnnotation(bounds: CGRect(x: 0, y: 180, width: 30, height: 20), forType: .text, withProperties: nil))
            return try #require(doc.dataRepresentation())
        }
        return bytes as Data
    }

    private func render(_ data: Data, fit: Bool, enhance: Bool = false, rotation: Int = 0) throws -> Data {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let input = root.appendingPathComponent("input.pdf"), out = root.appendingPathComponent("out.pdf")
        try data.write(to: input)
        try PDFComposer.write([.pdf(url: input, rotation: rotation, enhancement: enhance ? .color1 : nil, fit: fit)], to: out)
        #expect(try Data(contentsOf: input) == data)
        return try Data(contentsOf: out)
    }

    private func pixels(_ pdf: Data) throws -> (dark: Int, markers: [Int], size: CGSize) {
        let page = try #require(CGPDFDocument(CGDataProvider(data: pdf as CFData)!)?.page(at: 1))
        let image = try #require(ImageTools.render(page: page, maxEdge: 1400))
        let bytes = FakeSheet.pixels(image)
        var markers = [Int](repeating: 0, count: 4), dark = 0
        for i in stride(from: 0, to: bytes.count, by: 4) {
            let r = Int(bytes[i]), g = Int(bytes[i+1]), b = Int(bytes[i+2])
            if max(r,g,b) < 70 { dark += 1 }
            if r > g+70 && r > b+70 { markers[0] += 1 }
            if g > r+70 && g > b+70 { markers[1] += 1 }
            if b > g+70 && b > r+70 { markers[2] += 1 }
            if r > g+70 && b > g+70 { markers[3] += 1 }
        }
        return (dark, markers, ImageTools.displaySize(page))
    }

    @Test(arguments: [false,true]) func removeOuterBackgroundAndKeepAllCorners(tilted: Bool) throws {
        let source = try pdf(spread(tilted: tilted))
        let original = try pixels(render(source, fit: false))
        #expect(original.dark > 500)
        for enhanced in [false,true] {
            let corrected = try pixels(render(source, fit: true, enhance: enhanced))
            #expect(corrected.size.width > corrected.size.height)
            #expect(corrected.dark * 4 < original.dark, "Outer background on the spread: \(original.dark) -> \(corrected.dark)")
            #expect(corrected.markers.allSatisfy { $0 > 20 }, "All four edge marks survive: \(corrected.markers)")
        }
    }

    @Test func annotatedPageAndFullPageOptOutKeepTheOriginalBox() throws {
        let source = try pdf(spread(tilted: false), annotation: true)
        let original = try pixels(render(source, fit: false)), guarded = try pixels(render(source, fit: true))
        #expect(original.size == guarded.size && original.dark == guarded.dark)
        #expect(guarded.size.width < guarded.size.height)
    }

    @Test func bowedEdgesAreCleanedOnBothImageAndPDFImport() throws {
        let image = try spread(tilted: false, bowed: true)
        let original = try pixels(pdf(image))
        let correction = try #require(DocumentCrop.crop(image))
        let photo = try pixels(pdf(correction))
        #expect(photo.dark * 4 < original.dark)
        #expect(photo.markers.allSatisfy { $0 > 20 })

        let source = try pdf(image, hiddenText: true)
        for enhance in [false, true] {
            let fitted = try render(source, fit: true, enhance: enhance)
            let result = try pixels(fitted)
            #expect(result.dark * 4 < original.dark)
            #expect(result.markers.allSatisfy { $0 > 20 })
            #expect(PDFDocument(data: fitted)?.string?.contains("ORIGINAL OCR") == true)
        }
    }

    @Test func hiddenTextSurvivesTheCropWithOrWithoutEnhancement() throws {
        let source = try pdf(spread(tilted: false), hiddenText: true)
        let before = try pixels(render(source, fit: false))
        for enhanced in [false,true] {
            let corrected = try render(source, fit: true, enhance: enhanced)
            #expect(PDFDocument(data: corrected)?.string?.contains("ORIGINAL OCR") == true)
            #expect(try pixels(corrected).dark * 4 < before.dark)
        }
    }

    @Test func previousDriveLayoutIsStaleEvenWhenNeverExportedLocally() {
        var batch = Batch(name: "test")
        var record = CaseRecord()
        record.gcnPages = [PageRecord(file: "a.pdf", width: 128, height: 100)]
        batch.cases = [record]; batch.uploadedRevision = batch.revision; batch.uploadedLayout = 2
        #expect(!batch.isUploaded)
        batch.uploadedLayout = PaperFit.layoutVersion
        #expect(batch.isUploaded)
    }
}
