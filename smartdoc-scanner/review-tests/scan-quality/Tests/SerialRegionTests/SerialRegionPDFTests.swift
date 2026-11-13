// End-to-end reference for displaying a serial line taken from the OCR source.
// The opposite side of the cover and the inside page carry different fake codes.
import AppKit
import CoreText
import PDFKit
import Testing
@testable import SmartDocCore

@Suite(.serialized) struct SerialRegionPDFTests {
    private let coverText = "AB 01234567"
    private let oppositeText = "CD 89012345"
    private let insideText = "EF 33334444"

    private func writeSource(at url: URL) throws {
        var bounds = CGRect(x: 0, y: 0, width: 1200, height: 1600)
        let context = try #require(CGContext(url as CFURL, mediaBox: &bounds, nil))
        let font = CTFontCreateWithName("Helvetica" as CFString, 45, nil)
        func line(_ string: String, at y: CGFloat) {
            let text = NSAttributedString(string: string, attributes: [.font: font, .foregroundColor: NSColor.black])
            context.textPosition = CGPoint(x: 110, y: y)
            CTLineDraw(CTLineCreateWithAttributedString(text), context)
        }
        for code in [coverText, insideText] {
            context.beginPDFPage(nil)
            context.setFillColor(gray: 1, alpha: 1)
            context.fill(bounds)
            line(code, at: 180)
            line(oppositeText, at: 1380)
            context.endPDFPage()
        }
        context.closePDF()
    }

    /// Deliberately reverse the vertical placement. The rendered pixels must then show the decoy.
    private func mirroredStrip(in image: CGImage, box: CGRect) throws -> CGImage {
        let width = CGFloat(image.width), height = CGFloat(image.height)
        let pixelRect = CGRect(x: box.minX * width, y: box.minY * height,
                               width: box.width * width, height: box.height * height)
            .insetBy(dx: -15, dy: -15).integral
            .intersection(CGRect(x: 0, y: 0, width: width, height: height))
        return try #require(image.cropping(to: pixelRect))
    }

    @Test func zoomReadsTheCoverCodeUnderPDFAndManualRotations() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("SmartDoc-serial-region-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let input = root.appendingPathComponent("two-pages.pdf")
        try writeSource(at: input)
        let reader = SerialReader()
        let target = try #require(Serial(coverText))
        let decoy = try #require(Serial(oppositeText))
        let up = SerialReader.Variant(useRedChannel: false, orientation: .up, region: nil)
        for native in [0, 90, 180, 270] {
            let pdf = try #require(PDFDocument(url: input))
            let cover = try #require(pdf.page(at: 0))
            cover.rotation = native
            let stored = root.appendingPathComponent("source-\(native).pdf")
            try #require(pdf.write(to: stored))
            let decoded = try #require(ImageTools.loadImage(url: stored, maxEdge: 3400))
            for manual in [0, 90, 180, 270] {
                let source = try #require(ImageTools.rotated(decoded, degrees: manual))
                let turns = (native + manual) / 90 % 4
                let reading = reader.read(files: [stored], rotation: manual)
                let selected = try #require(reading.serial ?? reading.suggestion)
                let region = try #require(reading.region)
                #expect(selected == target || selected == decoy)
                #expect(region.file == stored && region.rotation == manual && region.serial == selected)
                let readingImage = try #require(ImageTools.rotated(source, degrees: -90 * turns))
                let zoom = try #require(region.crop(from: source))
                let other = try mirroredStrip(in: readingImage, box: region.box)
                let zoomCodes = try #require(reader.recognize(image: zoom, variant: up)).found
                let otherCodes = try #require(reader.recognize(image: other, variant: up)).found
                #expect(Set(zoomCodes.keys) == [selected], "PDF rotate=\(native), app rotate=\(manual)")
                #expect(Set(otherCodes.keys) == [selected == target ? decoy : target], "Negative control must visibly distinguish the two positions")
            }
        }
    }
}
