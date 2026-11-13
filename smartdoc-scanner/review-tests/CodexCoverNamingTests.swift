import CoreGraphics
import CoreText
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

@Suite struct CodexCoverNamingTests {
    private func image(text: String? = nil) throws -> CGImage {
        let context = try #require(CGContext(data: nil, width: 1600, height: 1200,
            bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 1600, height: 1200))
        if let text {
            let attributes: [NSAttributedString.Key: Any] = [
                .init(kCTFontAttributeName as String): CTFontCreateWithName("Helvetica-Bold" as CFString, 120, nil),
                .init(kCTForegroundColorAttributeName as String): CGColor(gray: 0, alpha: 1)
            ]
            context.textPosition = CGPoint(x: 120, y: 500)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attributes)), context)
        }
        return try #require(context.makeImage())
    }

    @Test func blankCoverMustNotTakeSerialFromInnerPage() throws {
        let inner = try image(text: "AB 123456")
        let control = SerialReader().read(image: inner)
        #expect(control.status == .auto, "Positive control: synthetic inner-page code is readable")
        let result = try SerialReader().read(pages: [image(), inner])
        #expect(result.status != .auto, "Only the cover supplies the automatic filename")
        #expect(result.serial == nil)
    }

    @Test func unreadableCoverMustNotPromoteSecondFile() throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("CodexCover-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: root) }
        let badCover = root.appendingPathComponent("cover.jpg")
        try Data("synthetic corrupt image".utf8).write(to: badCover)
        let inner = root.appendingPathComponent("inner.jpg")
        let destination = try #require(CGImageDestinationCreateWithURL(inner as CFURL, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(destination, try image(text: "AB 123456"), nil)
        #expect(CGImageDestinationFinalize(destination))
        let control = SerialReader().read(files: [inner])
        #expect(control.status == .auto, "Positive control: second file is readable")
        let result = SerialReader().read(files: [badCover, inner])
        #expect(result.status != .auto, "A failed cover load must not shift page 2 into page 1")
        #expect(result.serial == nil)
    }
}
