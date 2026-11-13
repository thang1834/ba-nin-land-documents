// swift test --package-path review-tests/scan-quality --filter SerialRegionTests
import AppKit
import CoreText
import ImageIO
import Testing
@testable import SmartDocCore

/// Coordinates are on the page in OCR reading orientation, with its origin at bottom left.
@Suite(.serialized) struct SerialRegionTests {
    private enum Cover: CaseIterable {
        case portrait, spread

        var size: CGSize { self == .portrait ? CGSize(width: 1200, height: 1600) : CGSize(width: 1800, height: 1200) }
        var baseline: CGPoint { self == .portrait ? CGPoint(x: 110, y: 210) : CGPoint(x: 1220, y: 170) }
        var region: CGRect { self == .portrait ? PortraitCover.foot : CGRect(x: 0.5, y: 0, width: 0.5, height: 0.4) }
    }

    private func image(on cover: Cover) throws -> (image: CGImage, glyphCenter: CGPoint) {
        let size = cover.size
        let context = try #require(CGContext(data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8,
                                             bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                             bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(gray: 0.97, alpha: 1)
        context.fill(CGRect(origin: .zero, size: size))
        let font = CTFontCreateWithName("Helvetica" as CFString, 40, nil)
        let text = NSAttributedString(string: "AB 12345678", attributes: [.font: font, .foregroundColor: NSColor.black])
        let line = CTLineCreateWithAttributedString(text)
        context.textPosition = cover.baseline
        CTLineDraw(line, context)
        let bounds = CTLineGetBoundsWithOptions(line, .useGlyphPathBounds)
            .offsetBy(dx: cover.baseline.x, dy: cover.baseline.y)
        return (try #require(context.makeImage()), CGPoint(x: bounds.midX / size.width, y: bounds.midY / size.height))
    }

    @Test func theProposedZoomContainsThePrintedCodeInReadingOrientation() throws {
        let serial = try #require(Serial("AB 12345678"))
        let reader = SerialReader()
        for cover in Cover.allCases {
            let (source, center) = try image(on: cover)
            let views: [(Int, CGImagePropertyOrientation, CGRect?)] = [
                (0, .up, nil), (0, .up, cover.region), (180, .down, nil),
                (180, .down, cover.region), (90, .left, nil), (270, .right, nil)
            ]
            for (angle, orientation, region) in views {
                let turned = try #require(ImageTools.rotated(source, degrees: angle))
                let variant = SerialReader.Variant(useRedChannel: false, orientation: orientation, region: region)
                let output = try #require(reader.recognize(image: turned, variant: variant))
                let line = try #require(output.lines.first { $0.serials[serial] != nil })
                #expect(line.box.contains(center), "Printed code outside OCR box: \(cover), \(angle), ROI=\(region != nil)")
            }
        }
    }

    /// Both rows are valid and individually localizable. A page-relative margin can put the
    /// second printed number into the confirmation strip even when the selected line is correct.
    @Test(arguments: [(0, 41), (0, 48), (0, 54), (0, 64), (0, 80), (0, 112),
                      (-12, 42), (12, 42), (21, 56), (21, 70)])
    func theDefaultStripKeepsTheTargetReadableWithoutShowingTheNextCode(pose: (angle: Int, rowSpacing: Int)) throws {
        try checkNeighbor(angle: pose.angle, rowSpacing: pose.rowSpacing, shorterNeighbor: false)
    }

    /// Even a zero-margin axis-aligned crop of the long, tilted line can include the short code.
    @Test(arguments: [-12, 21])
    func aShortOffsetNeighborInsideTheTightBoxIsNeverShownAsPartOfTheSelectedLine(angle: Int) throws {
        try checkNeighbor(angle: angle, rowSpacing: 40, shorterNeighbor: true)
    }

    private func checkNeighbor(angle: Int, rowSpacing: Int, shorterNeighbor: Bool) throws {
        let size = CGSize(width: 2000, height: 2800)
        let context = try #require(CGContext(data: nil, width: Int(size.width), height: Int(size.height), bitsPerComponent: 8,
                                             bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
                                             bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(gray: 1, alpha: 1)
        context.fill(CGRect(origin: .zero, size: size))
        context.translateBy(x: shorterNeighbor ? 230 : 160, y: shorterNeighbor ? 320 : 180)
        context.rotate(by: CGFloat(angle) * .pi / 180)
        let codes = ["AB 01234567", shorterNeighbor ? "H 123456" : "CD 89012345"]
        for (index, text) in codes.enumerated() {
            let size: CGFloat = shorterNeighbor ? [42, 26][index] : 36
            let font = CTFontCreateWithName("Helvetica" as CFString, size, nil)
            context.textPosition = CGPoint(x: shorterNeighbor && index == 1 ? 115 : 0, y: rowSpacing * index)
            let label = shorterNeighbor && index == 0 ? "SERI    " + text : text
            let line = NSAttributedString(string: label, attributes: [.font: font, .foregroundColor: NSColor.black])
            CTLineDraw(CTLineCreateWithAttributedString(line), context)
        }
        let image = try #require(context.makeImage())
        let reader = SerialReader()
        let up = SerialReader.Variant(useRedChannel: false, orientation: .up, region: nil)
        let original = try #require(reader.recognize(image: image, variant: up))
        #expect(Set(original.found.keys) == Set(codes.compactMap(Serial.init)))
        let decision = reader.read(image: image)
        let selected = try #require(decision.suggestion ?? decision.serial)
        guard let strip = decision.region?.crop(from: image) else {
            #expect(angle != 0, "The upright, clearly separated lines should be locatable")
            return
        }
        let zoom = try #require(reader.recognize(image: strip, variant: up))
        #expect(Set(zoom.found.keys) == [selected], "Unexpected zoom text at \(angle) degrees, \(rowSpacing) px apart")
    }
}
