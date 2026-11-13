import AppKit
import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Camera input contracts, using only generated color charts. No camera or real documents.
@Suite struct CodexDeskCameraImageTests {
    private func chart(width: Int, height: Int, orientation: Int = 1, uniform: Bool = false) throws -> Data {
        let ctx = try #require(CGContext(data: nil, width: width, height: height,
                                        bitsPerComponent: 8, bytesPerRow: width * 4,
                                        space: CGColorSpaceCreateDeviceRGB(),
                                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        let colors: [(CGFloat, CGFloat, CGFloat)] = uniform
            ? [(0.2, 0.4, 0.7), (0.2, 0.4, 0.7), (0.2, 0.4, 0.7), (0.2, 0.4, 0.7)]
            : [(1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0)]
        for index in 0..<4 {
            let c = colors[index]
            ctx.setFillColor(CGColor(red: c.0, green: c.1, blue: c.2, alpha: 1))
            ctx.fill(CGRect(x: (index % 2) * width / 2, y: (index / 2) * height / 2,
                            width: width / 2, height: height / 2))
        }
        let image = try #require(ctx.makeImage())
        let bytes = NSMutableData()
        let destination = try #require(CGImageDestinationCreateWithData(bytes, UTType.tiff.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(destination, image, [kCGImagePropertyOrientation: orientation] as CFDictionary)
        #expect(CGImageDestinationFinalize(destination))
        return bytes as Data
    }

    @Test func fullFramePhotoKeepsTwelveMegapixelResolutionAndAllFourCorners() throws {
        let original = try chart(width: 4032, height: 3024)
        let payload = try ScanImport.payload(fromImage: original, crop: false)
        #expect(payload.width == 4032 && payload.height == 3024,
                "Still photos must not silently become 1080p preview screenshots")
        let input = try #require(NSBitmapImageRep(data: original))
        let output = try #require(NSBitmapImageRep(data: payload.data))
        #expect(output.pixelsWide == 4032 && output.pixelsHigh == 3024)
        var sampledColors = Set<String>()
        for (x, y) in [(0.1, 0.1), (0.9, 0.1), (0.1, 0.9), (0.9, 0.9)] {
            let expected = try #require(input.colorAt(x: Int(x * 4032), y: Int(y * 3024))?.usingColorSpace(.deviceRGB))
            let actual = try #require(output.colorAt(x: Int(x * 4032), y: Int(y * 3024))?.usingColorSpace(.deviceRGB))
            #expect(abs(expected.redComponent - actual.redComponent) < 0.06)
            #expect(abs(expected.greenComponent - actual.greenComponent) < 0.06)
            #expect(abs(expected.blueComponent - actual.blueComponent) < 0.06)
            sampledColors.insert("\(actual.redComponent > 0.5)-\(actual.greenComponent > 0.5)-\(actual.blueComponent > 0.5)")
        }
        #expect(sampledColors.count == 4, "A constant or duplicated quadrant must not pass the image comparison")
    }

    @Test(arguments: Array(1...8)) func cameraEXIFOrientationIsAppliedBeforeSaving(_ orientation: Int) throws {
        let input = try chart(width: 320, height: 240, orientation: orientation)
        let payload = try ScanImport.payload(fromImage: input, crop: false)
        let swapsAxes = orientation >= 5
        #expect(payload.width == (swapsAxes ? 240 : 320))
        #expect(payload.height == (swapsAxes ? 320 : 240))
        let saved = try #require(CGImageSourceCreateWithData(payload.data as CFData, nil))
        let properties = try #require(CGImageSourceCopyPropertiesAtIndex(saved, 0, nil) as? [CFString: Any])
        let rotation = (properties[kCGImagePropertyOrientation] as? NSNumber)?.intValue ?? 1
        #expect(rotation == 1, "Pixels are already transformed; a retained EXIF rotation would rotate twice")
    }

    @Test func noRectangleFallbackPreservesWholeFrame() throws {
        let input = try chart(width: 1200, height: 900, uniform: true)
        let payload = try ScanImport.payload(fromImage: input, crop: true)
        #expect(payload.width == 1200 && payload.height == 900)
    }

    @Test func damagedCameraPayloadIsRejected() {
        #expect(throws: (any Error).self) {
            _ = try ScanImport.payload(fromImage: Data([0, 1, 2, 3, 4]), crop: false)
        }
    }
}
