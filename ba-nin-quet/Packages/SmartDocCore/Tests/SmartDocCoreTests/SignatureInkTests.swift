import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Ảnh thử dựng thẳng từ từng điểm ảnh (không vẽ, không khử răng cưa) để kích thước và giá trị sau chuẩn hóa tính được
/// chính xác bằng tay.
private enum InkFixture {
    typealias RGBA = (r: UInt8, g: UInt8, b: UInt8, a: UInt8)
    static let clear: RGBA = (0, 0, 0, 0)
    static let white: RGBA = (255, 255, 255, 255)
    static let black: RGBA = (0, 0, 0, 255)

    /// `alpha: true` → PNG có kênh alpha thẳng (như `canvas.toBlob`); false → PNG RGB đặc, không kênh alpha.
    static func png(width: Int, height: Int, alpha: Bool = true, _ pixel: (Int, Int) -> RGBA) throws -> Data {
        var bytes = [UInt8](repeating: 0, count: width * height * 4)
        for y in 0..<height {
            for x in 0..<width {
                let p = pixel(x, y), i = (y * width + x) * 4
                bytes[i] = p.r
                bytes[i + 1] = p.g
                bytes[i + 2] = p.b
                bytes[i + 3] = p.a
            }
        }
        let info: CGImageAlphaInfo = alpha ? .last : .noneSkipLast
        let provider = try #require(CGDataProvider(data: Data(bytes) as CFData))
        let sRGB = try #require(CGColorSpace(name: CGColorSpace.sRGB))
        let image = try #require(CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
                                         bytesPerRow: width * 4, space: sRGB,
                                         bitmapInfo: CGBitmapInfo(rawValue: info.rawValue), provider: provider, decode: nil,
                                         shouldInterpolate: false, intent: .defaultIntent))
        let data = NSMutableData()
        let dest = try #require(CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(dest, image, nil)
        #expect(CGImageDestinationFinalize(dest))
        return data as Data
    }

    static func inside(_ x: Int, _ y: Int, _ xs: Range<Int>, _ ys: Range<Int>) -> Bool { xs.contains(x) && ys.contains(y) }
}

/// Ảnh đã chuẩn hóa, giải mã lại thành RGBA (nhân sẵn alpha; nét đen nên màu vẫn là 0).
private struct InkResult {
    let width: Int
    let height: Int
    let bytes: [UInt8]

    init(_ data: Data) throws {
        let source = try #require(CGImageSourceCreateWithData(data as CFData, nil))
        let image = try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
        let w = image.width, h = image.height
        var buffer = [UInt8](repeating: 0, count: w * h * 4)
        let sRGB = try #require(CGColorSpace(name: CGColorSpace.sRGB))
        try buffer.withUnsafeMutableBytes { raw in
            let context = try #require(CGContext(data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8,
                                                 bytesPerRow: w * 4, space: sRGB,
                                                 bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
            context.setBlendMode(.copy)
            context.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        }
        width = w
        height = h
        bytes = buffer
    }

    func alpha(_ x: Int, _ y: Int) -> UInt8 { bytes[(y * width + x) * 4 + 3] }
    var maxAlpha: UInt8 { stride(from: 3, to: bytes.count, by: 4).map { bytes[$0] }.max() ?? 0 }
    /// Mọi điểm đều đen: ba kênh màu bằng 0 ở cả điểm đặc lẫn điểm mờ.
    var isBlackOnly: Bool {
        stride(from: 0, to: bytes.count, by: 4).allSatisfy { bytes[$0] == 0 && bytes[$0 + 1] == 0 && bytes[$0 + 2] == 0 }
    }
}

@Suite struct SignatureInkTests {
    private func failure(_ data: Data, maxWidth: Int = 1200) -> SignatureInk.Failure? {
        do {
            _ = try SignatureInk.normalized(data, maxWidth: maxWidth)
            return nil
        } catch {
            return error as? SignatureInk.Failure
        }
    }

    @Test func blackInkOnTransparentIsCroppedWithEightPixelMargin() throws {
        // Nét đặc ở x 100..<300, y 50..<120; thêm một cột mờ (alpha 128) bên trái như viền khử răng cưa của canvas.
        let png = try InkFixture.png(width: 600, height: 240) { x, y in
            if InkFixture.inside(x, y, 100..<300, 50..<120) { return InkFixture.black }
            if x == 99, (50..<120).contains(y) { return (0, 0, 0, 128) }
            return InkFixture.clear
        }
        let out = try InkResult(try SignatureInk.normalized(png))
        // Hộp bao nét 99..<300 × 50..<120, cộng 8 px mỗi phía.
        #expect(out.width == 201 + 16)
        #expect(out.height == 70 + 16)
        #expect(out.alpha(0, 0) == 0)
        #expect(out.alpha(7, 8) == 0)        // lề trái đúng 8 px trong suốt
        #expect(out.alpha(8, 8) == 128)      // viền mờ giữ nguyên độ đậm
        #expect(out.alpha(9, 8) == 255)
        #expect(out.alpha(8, 7) == 0)        // lề trên đúng 8 px
        #expect(out.alpha(out.width - 9, out.height - 9) == 255)
        #expect(out.alpha(out.width - 8, out.height - 9) == 0)
        #expect(out.isBlackOnly)
    }

    @Test func colouredInkWithAlphaBecomesBlackAtTheSameStrength() throws {
        let png = try InkFixture.png(width: 120, height: 80) { x, y in
            InkFixture.inside(x, y, 40..<70, 30..<50) ? (220, 30, 30, 200) : InkFixture.clear
        }
        let out = try InkResult(try SignatureInk.normalized(png))
        #expect(out.width == 46 && out.height == 36)
        #expect(out.alpha(20, 18) == 200)
        #expect(out.isBlackOnly)
    }

    @Test func blueInkOnWhiteWithoutAlphaIsLiftedOffThePaper() throws {
        // Ảnh đặc (không kênh alpha): mực xanh là nét, giấy trắng và đường kẻ xám nhạt thì không.
        let png = try InkFixture.png(width: 400, height: 160, alpha: false) { x, y in
            if InkFixture.inside(x, y, 200..<260, 60..<100) { return (20, 40, 200, 255) }
            if y == 130 { return (200, 200, 200, 255) }
            return InkFixture.white
        }
        let out = try InkResult(try SignatureInk.normalized(png))
        #expect(out.width == 60 + 16)        // đường kẻ nhạt chạy hết bề ngang không kéo rộng hộp bao
        #expect(out.height == 40 + 16)
        #expect(out.alpha(0, 0) == 0)
        #expect(out.alpha(8, 8) == 255)
        #expect(out.alpha(40, 30) == 255)
        #expect(out.maxAlpha == 255)
        #expect(out.isBlackOnly)
    }

    @Test func opaqueImageWithAnAlphaChannelStillUsesBrightness() throws {
        // Canvas bị tô nền trắng vẫn xuất PNG có kênh alpha, nhưng mọi điểm đều 255: không thể coi cả tờ là nét.
        let png = try InkFixture.png(width: 300, height: 120) { x, y in
            InkFixture.inside(x, y, 100..<140, 40..<60) ? (10, 10, 10, 255) : InkFixture.white
        }
        let out = try InkResult(try SignatureInk.normalized(png))
        #expect(out.width == 56 && out.height == 36)
        #expect(out.alpha(0, 0) == 0)
    }

    @Test func brightnessBelow160IsInk() throws {
        // Hai ô xám sát ngưỡng: 159 là nét, 160 là giấy.
        let png = try InkFixture.png(width: 100, height: 40, alpha: false) { x, y in
            if InkFixture.inside(x, y, 10..<20, 10..<20) { return (159, 159, 159, 255) }
            if InkFixture.inside(x, y, 60..<70, 10..<20) { return (160, 160, 160, 255) }
            return InkFixture.white
        }
        let out = try InkResult(try SignatureInk.normalized(png))
        #expect(out.width == 10 + 16)
        #expect(out.height == 10 + 16)
        #expect(out.alpha(12, 12) == 255)
    }

    @Test func blankSheetsHaveNoInk() throws {
        let white = try InkFixture.png(width: 200, height: 80, alpha: false) { _, _ in InkFixture.white }
        let transparent = try InkFixture.png(width: 200, height: 80) { _, _ in InkFixture.clear }
        #expect(failure(white) == .empty)
        #expect(failure(transparent) == .empty)
        // Nền trong suốt chỉ có chữ trắng đặc vẫn là có nét (alpha quyết định), đúng như bản Python.
        let whiteInk = try InkFixture.png(width: 200, height: 80) { x, y in
            InkFixture.inside(x, y, 50..<60, 20..<30) ? InkFixture.white : InkFixture.clear
        }
        #expect(failure(whiteInk) == nil)
    }

    @Test func garbageAndTruncatedFilesAreBroken() throws {
        #expect(failure(Data()) == .broken)
        #expect(failure(Data("đây không phải ảnh".utf8)) == .broken)
        let png = try InkFixture.png(width: 300, height: 300) { x, y in (x + y) % 3 == 0 ? InkFixture.black : InkFixture.clear }
        #expect(failure(png) == nil)
        #expect(failure(png.prefix(png.count / 2)) == .broken)
    }

    @Test func marginIsClampedAtTheSheetEdges() throws {
        let topLeft = try InkFixture.png(width: 600, height: 240) { x, y in
            InkFixture.inside(x, y, 3..<50, 2..<40) ? InkFixture.black : InkFixture.clear
        }
        let first = try InkResult(try SignatureInk.normalized(topLeft))
        #expect(first.width == 50 + 8 && first.height == 40 + 8)
        #expect(first.alpha(3, 2) == 255 && first.alpha(2, 2) == 0)

        let bottomRight = try InkFixture.png(width: 600, height: 240) { x, y in
            InkFixture.inside(x, y, 590..<600, 230..<240) ? InkFixture.black : InkFixture.clear
        }
        let second = try InkResult(try SignatureInk.normalized(bottomRight))
        #expect(second.width == 18 && second.height == 18)
        #expect(second.alpha(17, 17) == 255 && second.alpha(7, 7) == 0 && second.alpha(8, 8) == 255)
    }

    @Test func wideSignatureIsShrunkToTheMaxWidthKeepingItsShape() throws {
        let png = try InkFixture.png(width: 3000, height: 600) { x, y in
            InkFixture.inside(x, y, 100..<2900, 200..<400) ? InkFixture.black : InkFixture.clear
        }
        // Cắt còn 2816 × 216 rồi thu về rộng 1200.
        let out = try InkResult(try SignatureInk.normalized(png))
        #expect(out.width == 1200)
        #expect(out.height == 92)
        #expect(out.alpha(0, 0) == 0)
        #expect(out.alpha(600, 46) == 255)
        #expect(out.isBlackOnly)

        let small = try InkResult(try SignatureInk.normalized(png, maxWidth: 300))
        #expect(small.width == 300 && small.height == 23)
        #expect(small.maxAlpha == 255)
    }

    @Test func narrowSignatureKeepsItsSizeAndTallOneFitsTheSquare() throws {
        let narrow = try InkFixture.png(width: 1500, height: 300) { x, y in
            InkFixture.inside(x, y, 200..<1300, 100..<200) ? InkFixture.black : InkFixture.clear
        }
        let kept = try InkResult(try SignatureInk.normalized(narrow))
        #expect(kept.width == 1116 && kept.height == 116)      // 1116 ≤ 1200: không phóng, không thu

        // Rộng quá mức và còn cao hơn rộng: cả hai cạnh phải nằm trong 1200, như `thumbnail` của Pillow.
        let tall = try InkFixture.png(width: 1400, height: 2700, alpha: false) { x, y in
            InkFixture.inside(x, y, 50..<1350, 50..<2650) ? InkFixture.black : InkFixture.white
        }
        let fitted = try InkResult(try SignatureInk.normalized(tall))
        #expect(fitted.height == 1200)
        #expect(fitted.width == 604)
    }

    @Test func outputIsAnEightBitRGBAPNG() throws {
        let png = try InkFixture.png(width: 200, height: 80, alpha: false) { x, y in
            InkFixture.inside(x, y, 50..<150, 30..<50) ? InkFixture.black : InkFixture.white
        }
        let out = [UInt8](try SignatureInk.normalized(png))
        #expect(Array(out.prefix(8)) == [0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A])
        #expect(Array(out[12..<16]) == Array("IHDR".utf8))
        #expect(out[24] == 8)       // 8 bit mỗi kênh
        #expect(out[25] == 6)       // kiểu màu 6: RGB + alpha
    }

    @Test func absurdlyLargeImageIsRefusedBeforeDecoding() throws {
        // 8000 × 6000 (48 triệu điểm) ở dạng 1 bit: file nhỏ, nhưng bung ra RGBA sẽ là 192 MB.
        let width = 8000, height = 6000
        let provider = try #require(CGDataProvider(data: Data(count: width / 8 * height) as CFData))
        let image = try #require(CGImage(width: width, height: height, bitsPerComponent: 1, bitsPerPixel: 1,
                                         bytesPerRow: width / 8, space: CGColorSpaceCreateDeviceGray(),
                                         bitmapInfo: CGBitmapInfo(rawValue: CGImageAlphaInfo.none.rawValue), provider: provider,
                                         decode: nil, shouldInterpolate: false, intent: .defaultIntent))
        let data = NSMutableData()
        let dest = try #require(CGImageDestinationCreateWithData(data, UTType.png.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(dest, image, nil)
        #expect(CGImageDestinationFinalize(dest))
        #expect(width * height > SignatureInk.maxPixels)
        #expect(failure(data as Data) == .broken)
    }

    @Test func failuresTellThePersonWhatToDo() {
        #expect(SignatureInk.Failure.broken.errorDescription == "Ảnh chữ ký hỏng — ký lại rồi gửi.")
        #expect(SignatureInk.Failure.empty.errorDescription == "Chưa có nét ký — ký vào khung rồi gửi lại.")
    }
}
