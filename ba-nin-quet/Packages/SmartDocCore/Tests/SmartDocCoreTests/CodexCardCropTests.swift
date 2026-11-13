import CoreGraphics
import Foundation
import SmartDocCore
import Testing

/// Stand-alone review target. Both JPEG fixtures are drawings of fictional cards.
/// Supply SMARTDOC_CROP_FIXTURES when the review source is copied to another target.
@Suite struct CodexCardCropTests {
    private func fixture(_ name: String) throws -> Data {
        let local = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
            .appendingPathComponent("Fixtures")
        let directory = ProcessInfo.processInfo.environment["SMARTDOC_CROP_FIXTURES"]
            .map { URL(fileURLWithPath: $0) } ?? local
        return try Data(contentsOf: directory.appendingPathComponent(name))
    }

    private func cornerMarks(_ image: CGImage) throws -> [Int] {
        let w = image.width, h = image.height
        var rgba = [UInt8](repeating: 0, count: w * h * 4)
        try rgba.withUnsafeMutableBytes { bytes in
            let ctx = try #require(CGContext(data: bytes.baseAddress, width: w, height: h,
                bitsPerComponent: 8, bytesPerRow: w * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue | CGBitmapInfo.byteOrder32Big.rawValue))
            ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        }
        var n = [0, 0, 0, 0]
        for i in stride(from: 0, to: rgba.count, by: 4) {
            let r = rgba[i], g = rgba[i + 1], b = rgba[i + 2]
            if r > 145 && g < 100 && b < 115 { n[0] += 1 }
            if r < 110 && g > 145 && b < 120 { n[1] += 1 }
            if r < 105 && g < 113 && b > 135 { n[2] += 1 }
            if r > 150 && g > 130 && b < 95 { n[3] += 1 }
        }
        return n
    }

    @Test func cropsSmallCardOnTexturedBackgroundAndKeepsEveryCorner() throws {
        let input = try fixture("desk-card-left.jpg")
        let marks = try cornerMarks(#require(ImageTools.decode(input, maxEdge: 4096)))
        try #require(marks.allSatisfy { $0 > 60 }, "Validate the four coloured marks in the fixture")
        let page = try ScanImport.payload(fromImage: input, crop: true)
        // The source card is 416 × 654 px, plus a small tilt and tolerance for an exterior margin.
        #expect((380...550).contains(min(page.width, page.height)))
        #expect((609...790).contains(max(page.width, page.height)))
        let output = try #require(ImageTools.decode(page.data, maxEdge: 4096))
        #expect(try cornerMarks(output).allSatisfy { $0 > 40 }, "A crop must retain all four corners")
    }

    @Test func twoComparableCardsKeepWholeFrame() throws {
        let input = try fixture("desk-two-cards.jpg")
        let page = try ScanImport.payload(fromImage: input, crop: true)
        #expect(page.width == 1440 && page.height == 1080, "Do not silently choose between separate cards")
    }

    @Test func explicitFullFrameChoiceIsRespected() throws {
        let input = try fixture("desk-card-left.jpg")
        let page = try ScanImport.payload(fromImage: input, crop: false)
        #expect(page.width == 1440 && page.height == 1080)
    }
}
