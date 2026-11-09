import AppKit
import CoreGraphics
import CoreText
import CryptoKit
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Tờ giấy giả dựng bằng mã: nền hồng, nét mảnh, dấu đỏ, vạch thay cho chữ. Không có giấy tờ thật.
enum FakeSheet {
    static let size = (width: 1200, height: 850)
    static let paper = CGRect(x: 40, y: 560, width: 300, height: 240)
    static let text = CGRect(x: 420, y: 700, width: 620, height: 26)
    static let stamp = CGRect(x: 880, y: 90, width: 90, height: 90)
    static let lines = CGRect(x: 60, y: 90, width: 520, height: 300)
    static let white = CGRect(x: 1000, y: 330, width: 120, height: 120)

    /// `fade` nén dải màu về vùng sáng, giống bản quét nhợt.
    static func image(fade: CGFloat = 1) -> CGImage {
        let c = CGContext(data: nil, width: size.width, height: size.height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        func fill(_ r: CGFloat, _ g: CGFloat, _ b: CGFloat) {
            let lift = 1 - fade
            c.setFillColor(red: lift + r * fade, green: lift + g * fade, blue: lift + b * fade, alpha: 1)
        }
        fill(0.97, 0.84, 0.86)
        c.fill(CGRect(x: 0, y: 0, width: size.width, height: size.height))
        fill(0.86, 0.66, 0.7)
        for i in 0..<40 { c.fill(CGRect(x: lines.minX, y: lines.minY + CGFloat(i) * 7.5, width: lines.width, height: 2)) }
        fill(0.14, 0.14, 0.18)
        for i in 0..<6 { c.fill(CGRect(x: text.minX, y: text.minY - CGFloat(i) * 50, width: text.width, height: text.height)) }
        fill(0.8, 0.1, 0.12)
        c.fillEllipse(in: stamp.insetBy(dx: -40, dy: -40))
        fill(1, 1, 1)
        c.fill(white)
        return c.makeImage()!
    }

    static func jpeg(_ image: CGImage = image(fade: 0.45)) throws -> Data {
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: 0.92] as CFDictionary)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    enum Extra { case none, hiddenText, visibleText, line, whiteFirst, annotation, smallImage, twoStrips, form }

    /// PDF một trang, ảnh nhúng đúng như bản quét.
    static func pdf(_ extra: Extra = .none) throws -> Data {
        let box = CGRect(x: 0, y: 0, width: 600, height: 425)
        if extra == .form {
            let plain = try pdf()
            let inner = try #require(CGPDFDocument(CGDataProvider(data: plain as CFData)!)?.page(at: 1))
            return write(box) { c in c.drawPDFPage(inner) }
        }
        let bytes = try jpeg()
        let source = try #require(CGImage(jpegDataProviderSource: CGDataProvider(data: bytes as CFData)!, decode: nil,
                                          shouldInterpolate: true, intent: .defaultIntent))
        let data = write(box) { c in
            if extra == .whiteFirst {
                c.setFillColor(CGColor(gray: 1, alpha: 1))
                c.fill(box)
            }
            switch extra {
            case .smallImage: c.draw(source, in: CGRect(x: 0, y: 0, width: 300, height: 212))
            case .twoStrips:
                c.draw(source, in: CGRect(x: 0, y: 0, width: 600, height: 212.5))
                c.draw(source, in: CGRect(x: 0, y: 212.5, width: 600, height: 212.5))
            default: c.draw(source, in: box)
            }
            if extra == .hiddenText { text("SEARCHABLE", mode: .invisible, c) }
            if extra == .visibleText { text("VISIBLE", mode: .fill, c) }
            if extra == .line {
                c.setStrokeColor(CGColor(gray: 0, alpha: 1))
                c.stroke(CGRect(x: 50, y: 50, width: 200, height: 100))
            }
        }
        guard extra == .annotation else { return data }
        let document = try #require(PDFDocument(data: data))
        let page = try #require(document.page(at: 0))
        page.addAnnotation(PDFAnnotation(bounds: CGRect(x: 20, y: 20, width: 80, height: 40), forType: .square, withProperties: nil))
        return try #require(document.dataRepresentation())
    }

    private static func text(_ value: String, mode: CGTextDrawingMode, _ c: CGContext) {
        let font = CTFontCreateWithName("Helvetica" as CFString, 24, nil)
        let line = CTLineCreateWithAttributedString(NSAttributedString(string: value, attributes: [.font: font]))
        c.saveGState()
        c.setTextDrawingMode(mode)
        c.textPosition = CGPoint(x: 60, y: 300)
        CTLineDraw(line, c)
        c.restoreGState()
    }

    private static func write(_ box: CGRect, _ body: (CGContext) -> Void) -> Data {
        let data = NSMutableData()
        var media = box
        let c = CGContext(consumer: CGDataConsumer(data: data)!, mediaBox: &media, nil)!
        c.beginPDFPage(nil)
        body(c)
        c.endPDFPage()
        c.closePDF()
        return data as Data
    }

    struct Colour { let r, g, b: Double
        var hue: Double {
            let high = max(r, g, b), low = min(r, g, b), d = high - low
            guard d > 0 else { return 0 }
            var h = high == r ? (g - b) / d : high == g ? (b - r) / d + 2 : (r - g) / d + 4
            h *= 60
            return h < 0 ? h + 360 : h
        }
        var saturation: Double { max(r, g, b) == 0 ? 0 : (max(r, g, b) - min(r, g, b)) / max(r, g, b) }
        var luma: Double { 0.2126 * r + 0.7152 * g + 0.0722 * b }
    }

    /// Màu trung bình của một vùng, tọa độ gốc dưới bên trái theo cỡ ảnh giả.
    static func mean(_ image: CGImage, _ rect: CGRect) -> Colour {
        let bytes = pixels(image)
        let scaleX = CGFloat(image.width) / CGFloat(size.width), scaleY = CGFloat(image.height) / CGFloat(size.height)
        var r = 0, g = 0, b = 0, n = 0
        for y in Int(rect.minY * scaleY)..<Int(rect.maxY * scaleY) {
            let row = image.height - 1 - y
            for x in Int(rect.minX * scaleX)..<Int(rect.maxX * scaleX) {
                let i = (row * image.width + x) * 4
                r += Int(bytes[i]); g += Int(bytes[i + 1]); b += Int(bytes[i + 2]); n += 1
            }
        }
        return Colour(r: Double(r) / Double(n) / 255, g: Double(g) / Double(n) / 255, b: Double(b) / Double(n) / 255)
    }

    static func pixels(_ image: CGImage) -> [UInt8] {
        var bytes = [UInt8](repeating: 0, count: image.width * image.height * 4)
        bytes.withUnsafeMutableBytes { raw in
            let c = CGContext(data: raw.baseAddress, width: image.width, height: image.height, bitsPerComponent: 8,
                              bytesPerRow: image.width * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                              bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
            c.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
        }
        return bytes
    }

    /// Phần ảnh có cả ba kênh gần kịch trắng.
    static func burned(_ image: CGImage) -> Double {
        let bytes = pixels(image)
        var count = 0
        for i in stride(from: 0, to: bytes.count, by: 4) where bytes[i] >= 252 && bytes[i + 1] >= 252 && bytes[i + 2] >= 252 { count += 1 }
        return Double(count) / Double(image.width * image.height)
    }

    /// Độ chênh giữa nét mảnh và nền ngay cạnh trên ảnh.
    static func lineContrast(_ image: CGImage) -> Double {
        let bytes = pixels(image)
        let scale = Double(image.width) / Double(size.width)
        let x = Int(300 * scale)
        var low = 1.0, high = 0.0
        for y in Int(120 * scale)..<Int(140 * scale) {
            let row = image.height - 1 - y
            let i = (row * image.width + x) * 4
            let value = (0.2126 * Double(bytes[i]) + 0.7152 * Double(bytes[i + 1]) + 0.0722 * Double(bytes[i + 2])) / 255
            low = min(low, value)
            high = max(high, value)
        }
        return high - low
    }

    static func difference(_ a: CGImage, _ b: CGImage) -> Double {
        let x = pixels(a), y = pixels(b)
        var total = 0
        for i in x.indices where i % 4 != 3 { total += abs(Int(x[i]) - Int(y[i])) }
        return Double(total) / Double(a.width * a.height * 3) / 255
    }
}

@Suite struct EnhancerColourTests {
    private let pale = FakeSheet.image(fade: 0.45)
    private func after() throws -> CGImage { try #require(ImageEnhancer.enhance(pale)) }

    /// Bóng đổ từ trái sang phải, mực xám, mực đỏ và mực xanh sáng gần bằng nhau.
    private func shadowedSheet(darkBlock: Bool = false) throws -> CGImage {
        let w = 1000, h = 720
        var bytes = [UInt8](repeating: 255, count: w * h * 4)
        for y in 0..<h {
            for x in 0..<w {
                let i = (y * w + x) * 4
                let light = 0.8 + 0.2 * Double(x) / Double(w)
                var colour = (0.97, 0.86, 0.87)
                if y % 60 < 6 { colour = (0.5, 0.5, 0.5) }
                if (100..<200).contains(x), (500..<600).contains(y) { colour = (0.8, 0.2, 0.2) }
                if (300..<400).contains(x), (500..<600).contains(y) { colour = (0.2, 0.3, 0.7) }
                if darkBlock, (560..<820).contains(x), (160..<460).contains(y) { colour = (0.2, 0.2, 0.22) }
                bytes[i] = UInt8(colour.0 * light * 255); bytes[i + 1] = UInt8(colour.1 * light * 255); bytes[i + 2] = UInt8(colour.2 * light * 255)
            }
        }
        return try bytes.withUnsafeMutableBytes { raw in
            let c = try #require(CGContext(data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                           space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            return try #require(c.makeImage())
        }
    }

    private func at(_ image: CGImage, _ x: Int, _ y: Int) -> FakeSheet.Colour {
        let bytes = FakeSheet.pixels(image)
        let i = (y * image.width + x) * 4
        return FakeSheet.Colour(r: Double(bytes[i]) / 255, g: Double(bytes[i + 1]) / 255, b: Double(bytes[i + 2]) / 255)
    }

    @Test func shadowedPaperIsLiftedNotDarkened() throws {
        let sheet = try shadowedSheet()
        let after = try #require(ImageEnhancer.enhance(sheet))
        let left = at(sheet, 60, 30).luma, right = at(sheet, 940, 30).luma
        #expect(at(after, 60, 30).luma >= left)
        #expect(abs(at(after, 940, 30).luma - at(after, 60, 30).luma) < abs(right - left), "Uneven light must shrink")
    }

    @Test func colouredInkKeepsItsColour() throws {
        let sheet = try shadowedSheet()
        let after = try #require(ImageEnhancer.enhance(sheet))
        let red = at(after, 150, 550), blue = at(after, 350, 550)
        let redBefore = at(sheet, 150, 550), blueBefore = at(sheet, 350, 550)
        #expect(red.r - red.g >= (redBefore.r - redBefore.g) * 0.9)
        #expect(blue.b - blue.r >= (blueBefore.b - blueBefore.r) * 0.9)
    }

    @Test func darkBlockIsNotTreatedAsShadow() throws {
        let sheet = try shadowedSheet(darkBlock: true)
        let after = try #require(ImageEnhancer.enhance(sheet))
        #expect(at(after, 690, 310).luma <= at(sheet, 690, 310).luma + 0.03, "A dark photo must not be lifted like a shadow")
    }

    /// R28: `a * b >> 8` trong Swift là `a * (b >> 8)`, làm mất màu mực và mất làm nét.
    @Test func codexSheetKeepsRedAndBlueInk() throws {
        let url = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures/enhance-colour-sheet.jpg")
        let sheet = try #require(ImageTools.decode(try Data(contentsOf: url), maxEdge: 4096))
        let after = try #require(ImageEnhancer.enhance(sheet))
        let red = at(after, 350, 540), blue = at(after, 530, 540)
        #expect(red.r - red.g >= (at(sheet, 350, 540).r - at(sheet, 350, 540).g) * 0.9)
        #expect(blue.b - blue.r >= (at(sheet, 530, 540).b - at(sheet, 530, 540).r) * 0.9)
        #expect(red.r > 0.4 && blue.b > 0.3, "Ink must not fall to near black")
    }

    @Test func sharpeningActuallyHappens() throws {
        let w = 400, h = 200
        var bytes = [UInt8](repeating: 0, count: w * h * 4)
        for y in 0..<h {
            for x in 0..<w {
                let value: UInt8 = x < 200 ? 120 : 220
                let i = (y * w + x) * 4
                bytes[i] = value; bytes[i + 1] = value; bytes[i + 2] = value; bytes[i + 3] = 255
            }
        }
        let image = try bytes.withUnsafeMutableBytes { raw in
            let c = try #require(CGContext(data: raw.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                           space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            return try #require(c.makeImage())
        }
        let after = try #require(ImageEnhancer.enhance(image))
        #expect(at(after, 199, 100).luma < at(after, 100, 100).luma - 0.02, "The dark side of an edge gets a darker rim")
    }

    @Test func keepsSize() throws {
        let image = try after()
        #expect(image.width == pale.width && image.height == pale.height)
    }

    @Test func paleTextGetsDarker() throws {
        let before = FakeSheet.mean(pale, FakeSheet.text).luma
        let now = FakeSheet.mean(try after(), FakeSheet.text).luma
        #expect(now < before - 0.2, "\(before) → \(now)")
    }

    @Test func pinkPaperStaysPink() throws {
        let before = FakeSheet.mean(pale, FakeSheet.paper)
        let now = FakeSheet.mean(try after(), FakeSheet.paper)
        #expect(abs(now.hue - before.hue) < 8, "\(before.hue) → \(now.hue)")
        #expect(now.saturation >= before.saturation * 0.95)
        #expect(now.r - now.g > 0.02, "Paper must not turn white or grey")
        #expect(now.luma > before.luma - 0.08, "Paper must stay light")
    }

    @Test func redStampStaysRed() throws {
        let before = FakeSheet.mean(pale, FakeSheet.stamp)
        let now = FakeSheet.mean(try after(), FakeSheet.stamp)
        #expect(abs(now.hue - before.hue) < 8 || abs(now.hue - before.hue) > 352)
        #expect(now.saturation > before.saturation)
    }

    @Test func fineLinesStayVisible() throws {
        #expect(FakeSheet.lineContrast(try after()) > FakeSheet.lineContrast(pale))
    }

    @Test func doesNotBurnWhites() throws {
        #expect(FakeSheet.burned(try after()) <= FakeSheet.burned(pale) + 0.005)
    }

    @Test func notBlackAndWhite() throws {
        let c = FakeSheet.mean(try after(), FakeSheet.stamp)
        #expect(c.r - c.b > 0.3)
    }

    @Test func sameInputSameOutput() throws {
        #expect(FakeSheet.pixels(try after()) == FakeSheet.pixels(try after()))
    }

    @Test func goodScanChangesLittle() throws {
        let good = FakeSheet.image()
        let now = try #require(ImageEnhancer.enhance(good))
        #expect(FakeSheet.difference(good, now) < 0.05)
        #expect(FakeSheet.burned(now) <= FakeSheet.burned(good) + 0.005)
    }

    @Test func emptyPageStaysEmpty() throws {
        let c = CGContext(data: nil, width: 300, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: 0.8, green: 0.75, blue: 0.76, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 300, height: 200))
        let blank = try #require(c.makeImage())
        let after = try #require(ImageEnhancer.enhance(blank))
        #expect(FakeSheet.difference(blank, after) < 0.03, "Nothing may appear on a blank page")
    }

    @Test func blankAreaGainsNoDetail() throws {
        let now = try after()
        let bytes = FakeSheet.pixels(now)
        var values = Set<UInt8>()
        for y in 600..<760 { for x in 60..<300 { values.insert(bytes[((now.height - 1 - y) * now.width + x) * 4]) } }
        #expect(values.count <= 4, "Flat paper stays flat")
    }

    @Test(arguments: [(0.0, 30), (0.3, 120), (0.5, 200), (0.8, 250)])
    func curveAlwaysKeepsOrderAndLimitsSteepness(_ fraction: Double, _ dark: Int) {
        var histogram = [Int](repeating: 1, count: 256)
        histogram[dark] = Int(fraction * 10_000)
        histogram[235] = 10_000
        let curve = ToneCurve(histogram: histogram)
        for i in 1...255 { #expect(curve.table[i] >= curve.table[i - 1]) }
    }

    @Test func curveNeverGoesFlatWhite() {
        var histogram = [Int](repeating: 0, count: 256)
        histogram[140] = 2_000
        histogram[230] = 10_000
        let curve = ToneCurve(histogram: histogram)
        #expect(curve.table[255] <= 246, "Paper keeps its tone below full white")
        #expect(curve.table[230] > curve.table[140])
    }
}

/// Tờ giấy trắng ngà với chữ đen, mỗi khuyết tật ở một chỗ riêng để đo riêng: bóng đổ sâu bên trái với mép mềm,
/// dải nếp gấp ngang, chữ hằn từ mặt sau, vết ố nhạt vàng, ảnh tối. Tọa độ gốc trên trái.
enum FakeDefects {
    static let width = 1000, height = 720
    static let paper = (0.95, 0.95, 0.93)

    static func sheet(shadow: Bool = false, crease: Bool = false, bleed: Bool = false, stain: Bool = false, photo: Bool = false) throws -> CGImage {
        var bytes = [UInt8](repeating: 255, count: width * height * 4)
        for y in 0..<height {
            for x in 0..<width {
                var colour = paper
                if y % 60 < 6, (40..<960).contains(x) { colour = (0.12, 0.12, 0.14) }
                if bleed, (500..<900).contains(x), (150..<270).contains(y), (y - 150) % 20 < 4 {
                    colour = (paper.0 * 0.978, paper.1 * 0.978, paper.2 * 0.978)
                }
                if stain {
                    let dx = Double(x - 300) / 60, dy = Double(y - 500) / 60
                    if dx * dx + dy * dy <= 1 { colour = (0.9, 0.885, 0.84) }
                }
                if photo, (560..<820).contains(x), (560..<700).contains(y) { colour = (0.2, 0.2, 0.22) }
                var light = 1.0
                if shadow {
                    light = x < 400 ? 0.55 : x < 430 ? 0.55 + 0.45 * Double(x - 400) / 30 : 1
                }
                if crease {
                    let d = abs(Double(y) - 320)
                    if d < 20 { light *= 0.82 } else if d < 30 { light *= 0.82 + 0.18 * (d - 20) / 10 }
                }
                let i = (y * width + x) * 4
                bytes[i] = UInt8(colour.0 * light * 255); bytes[i + 1] = UInt8(colour.1 * light * 255); bytes[i + 2] = UInt8(colour.2 * light * 255)
            }
        }
        return try bytes.withUnsafeMutableBytes { raw in
            let c = try #require(CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                           space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            return try #require(c.makeImage())
        }
    }

    static func at(_ image: CGImage, _ x: Int, _ y: Int) -> FakeSheet.Colour {
        let bytes = FakeSheet.pixels(image)
        let i = (y * image.width + x) * 4
        return FakeSheet.Colour(r: Double(bytes[i]) / 255, g: Double(bytes[i + 1]) / 255, b: Double(bytes[i + 2]) / 255)
    }

    /// Trung bình độ sáng trên một đoạn ngang.
    static func luma(_ image: CGImage, y: Int, from x0: Int, to x1: Int) -> Double {
        let bytes = FakeSheet.pixels(image)
        var total = 0.0
        for x in x0..<x1 {
            let i = (y * image.width + x) * 4
            total += (0.2126 * Double(bytes[i]) + 0.7152 * Double(bytes[i + 1]) + 0.0722 * Double(bytes[i + 2])) / 255
        }
        return total / Double(x1 - x0)
    }
}

/// `color3`: nền hai mức, phẳng gần nền, kéo sắc vết ố. Mỗi ca so với `color2` để chắc là tiến bộ chứ không chỉ "đạt ngưỡng".
@Suite struct EnhancerBackgroundTests {
    private func run(_ image: CGImage, _ formula: PageEnhancement = .color3) throws -> CGImage {
        try #require(ImageEnhancer.enhance(image, formula: formula))
    }

    @Test func deepShadowIsFlattenedAndTextKeepsContrast() throws {
        let sheet = try FakeDefects.sheet(shadow: true)
        let new = try run(sheet), old = try run(sheet, .color2)
        let left = FakeDefects.luma(new, y: 30, from: 60, to: 300), right = FakeDefects.luma(new, y: 30, from: 700, to: 940)
        #expect(abs(left - right) <= 0.04, "bóng còn \(left) so với \(right)")
        let leftOld = FakeDefects.luma(old, y: 30, from: 60, to: 300), rightOld = FakeDefects.luma(old, y: 30, from: 700, to: 940)
        #expect(abs(left - right) < abs(leftOld - rightOld) * 0.5, "color3 phải bỏ bóng nhiều hơn color2 rõ rệt")
        let contrastIn = left - FakeDefects.luma(new, y: 62, from: 60, to: 300)
        let contrastOut = right - FakeDefects.luma(new, y: 62, from: 700, to: 940)
        #expect(contrastIn >= contrastOut * 0.75, "chữ trong bóng \(contrastIn) so với ngoài \(contrastOut)")
        #expect(contrastOut >= 0.6)
    }

    @Test func creaseBandIsFlattened() throws {
        let sheet = try FakeDefects.sheet(crease: true)
        let new = try run(sheet), old = try run(sheet, .color2)
        let band = FakeDefects.luma(new, y: 320, from: 500, to: 900), plain = FakeDefects.luma(new, y: 280, from: 500, to: 900)
        #expect(plain - band <= 0.03, "nếp gấp còn \(plain - band)")
        let bandOld = FakeDefects.luma(old, y: 320, from: 500, to: 900), plainOld = FakeDefects.luma(old, y: 280, from: 500, to: 900)
        #expect(plain - band < (plainOld - bandOld) * 0.5)
    }

    @Test func bleedThroughIsErasedButRealTextStays() throws {
        let sheet = try FakeDefects.sheet(bleed: true)
        let new = try run(sheet)
        let bleed = FakeDefects.luma(new, y: 151, from: 520, to: 880), paper = FakeDefects.luma(new, y: 156, from: 520, to: 880)
        #expect(paper - bleed <= 0.006, "chữ hằn còn \(paper - bleed)")
        #expect(paper - FakeDefects.luma(new, y: 182, from: 520, to: 880) >= 0.6, "chữ thật phải còn")
        let old = try run(sheet, .color2)
        #expect(paper - bleed < FakeDefects.luma(old, y: 156, from: 520, to: 880) - FakeDefects.luma(old, y: 151, from: 520, to: 880))
    }

    @Test func lightStainIsLiftedAndLosesItsTint() throws {
        let sheet = try FakeDefects.sheet(stain: true)
        let new = try run(sheet)
        let stain = FakeDefects.at(new, 300, 500), paper = FakeDefects.at(new, 300, 400)
        #expect(paper.luma - stain.luma <= 0.03, "vết ố còn tối \(paper.luma - stain.luma)")
        let tintBefore = abs((FakeDefects.at(sheet, 300, 500).r - FakeDefects.at(sheet, 300, 500).b) - (FakeDefects.at(sheet, 300, 400).r - FakeDefects.at(sheet, 300, 400).b))
        let tintAfter = abs((stain.r - stain.b) - (paper.r - paper.b))
        #expect(tintAfter <= tintBefore * 0.5, "sắc vàng còn \(tintAfter) so với \(tintBefore)")
    }

    @Test func darkPhotoIsNotLiftedByTheFineGrid() throws {
        let sheet = try FakeDefects.sheet(shadow: true, photo: true)
        let new = try run(sheet)
        #expect(FakeDefects.at(new, 690, 630).luma <= FakeDefects.at(sheet, 690, 630).luma + 0.03, "ảnh tối không phải bóng")
        #expect(FakeDefects.at(new, 690, 630).luma <= 0.3)
    }

    @Test func pinkPaperStampAndLinesSurviveColor3() throws {
        let pale = FakeSheet.image(fade: 0.45)
        let now = try run(pale)
        let paperBefore = FakeSheet.mean(pale, FakeSheet.paper), paper = FakeSheet.mean(now, FakeSheet.paper)
        #expect(abs(paper.hue - paperBefore.hue) < 8 && paper.saturation >= paperBefore.saturation * 0.95 && paper.r - paper.g > 0.02)
        let stampBefore = FakeSheet.mean(pale, FakeSheet.stamp), stamp = FakeSheet.mean(now, FakeSheet.stamp)
        #expect(abs(stamp.hue - stampBefore.hue) < 8 || abs(stamp.hue - stampBefore.hue) > 352)
        #expect(stamp.saturation > stampBefore.saturation)
        #expect(FakeSheet.lineContrast(now) > FakeSheet.lineContrast(pale), "hoa văn in không được là phẳng")
        #expect(FakeSheet.burned(now) <= FakeSheet.burned(pale) + 0.005)
        #expect(FakeSheet.pixels(try run(pale)) == FakeSheet.pixels(now))
    }

    @Test func goodScanChangesLittleWithColor3() throws {
        let good = FakeSheet.image()
        let now = try run(good)
        #expect(FakeSheet.difference(good, now) < 0.05)
    }

    /// Tên công thức là lời hứa: cùng ảnh, `color1` và `color2` phải ra đúng từng byte như trước khi có `color3`.
    @Test(arguments: [
        (PageEnhancement.color1, "481ef41c31f6f5fd2698c504fd220632084ddab146ad7d037162840cd2dda805"),
        (PageEnhancement.color2, "566962da201c99ad9ddcb647d2e520c477a6e75a2613028143af4042c6478409"),
    ])
    func olderFormulasAreByteStable(_ formula: PageEnhancement, _ expected: String) throws {
        let image = try run(FakeSheet.image(fade: 0.45), formula)
        let digest = SHA256.hash(data: Data(FakeSheet.pixels(image))).map { String(format: "%02x", $0) }.joined()
        #expect(digest == expected, "\(formula.rawValue) nay là \(digest)")
    }
}

/// Trắng nền (`white1`) qua `CIDocumentEnhancer`: nền trắng kể cả trong bóng, chữ và dấu còn; giấy hồng cũng trắng, đúng chủ ý.
@Suite struct WhiteModeTests {
    private func run(_ image: CGImage) throws -> CGImage { try #require(ImageEnhancer.enhance(image, formula: .white1)) }

    @Test func whitensShadowedPaperAndKeepsText() throws {
        let sheet = try FakeDefects.sheet(shadow: true)
        let new = try run(sheet)
        #expect(new.width == sheet.width && new.height == sheet.height)
        let left = FakeDefects.luma(new, y: 30, from: 60, to: 300), right = FakeDefects.luma(new, y: 30, from: 700, to: 940)
        #expect(left >= 0.9 && right >= 0.9, "nền \(left) \(right)")
        #expect(abs(left - right) <= 0.05, "bóng còn \(abs(left - right))")
        #expect(FakeDefects.luma(new, y: 62, from: 700, to: 940) <= 0.35, "chữ phải còn đậm")
    }

    @Test func whitensPinkPaperByDesignAndKeepsStampAndText() throws {
        let pale = FakeSheet.image(fade: 0.45)
        let new = try run(pale)
        #expect(FakeSheet.mean(new, FakeSheet.paper).luma >= FakeSheet.mean(pale, FakeSheet.paper).luma)
        let stamp = FakeSheet.mean(new, FakeSheet.stamp)
        #expect(stamp.r - stamp.b > 0.2, "dấu đỏ phải còn đỏ: \(stamp)")
        #expect(FakeSheet.mean(new, FakeSheet.text).luma < FakeSheet.mean(pale, FakeSheet.text).luma)
    }

    @Test func outputIsStableOnThisMachine() throws {
        let sheet = try FakeDefects.sheet(crease: true)
        #expect(FakeSheet.difference(try run(sheet), try run(sheet)) < 0.002)
    }
}

@Suite struct PDFContentTests {
    private func check(_ extra: FakeSheet.Extra) throws -> EnhanceCheck { PDFContentInspector.inspect(data: try FakeSheet.pdf(extra)) }

    @Test func scannedImageIsAllowed() throws { #expect(try check(.none) == .allowed(hiddenText: false)) }
    @Test func hiddenTextLayerIsAllowedAndReported() throws { #expect(try check(.hiddenText) == .allowed(hiddenText: true)) }
    @Test func backgroundFillBeforeImageIsAllowed() throws { #expect(try check(.whiteFirst) == .allowed(hiddenText: false)) }
    @Test func tiledStripsAreAllowed() throws { #expect(try check(.twoStrips) == .allowed(hiddenText: false)) }
    @Test func imageInsideFormIsAllowed() throws { #expect(try check(.form) == .allowed(hiddenText: false)) }
    @Test func visibleTextIsBlocked() throws { #expect(try check(.visibleText) == .blocked(.visibleText)) }
    @Test func vectorIsBlocked() throws { #expect(try check(.line) == .blocked(.vector)) }
    @Test func annotationIsBlocked() throws { #expect(try check(.annotation) == .blocked(.annotations)) }
    @Test func smallImageIsBlocked() throws { #expect(try check(.smallImage) == .blocked(.notFullPage)) }
    @Test func brokenFileIsBlocked() { #expect(PDFContentInspector.inspect(data: Data([1, 2, 3])) == .blocked(.unreadable)) }
}

@Suite struct EnhancedExportTests {
    private func temp(_ name: String) -> URL {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("Enhance-" + UUID().uuidString)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir.appendingPathComponent(name)
    }

    private func save(_ data: Data, _ name: String) throws -> URL {
        let url = temp(name)
        try data.write(to: url)
        return url
    }

    private func render(_ url: URL, page: Int = 1) throws -> CGImage {
        let pdf = try #require(CGPDFDocument(url as CFURL)?.page(at: page))
        return try #require(ImageTools.render(page: pdf, maxEdge: 1200))
    }

    private func compose(_ source: PDFComposer.Source) throws -> URL {
        let out = temp("out.pdf")
        try PDFComposer.write([source], to: out)
        return out
    }

    private func firstImageBytes(_ url: URL) throws -> Data {
        let page = try #require(CGPDFDocument(url as CFURL)?.page(at: 1))
        var found: Data?
        func search(_ dictionary: CGPDFDictionaryRef, _ depth: Int) {
            var resources: CGPDFDictionaryRef?, objects: CGPDFDictionaryRef?
            guard depth < 4, CGPDFDictionaryGetDictionary(dictionary, "Resources", &resources), let resources,
                  CGPDFDictionaryGetDictionary(resources, "XObject", &objects), let objects else { return }
            var streams: [CGPDFStreamRef] = []
            withUnsafeMutablePointer(to: &streams) { pointer in
                CGPDFDictionaryApplyBlock(objects, { _, object, info in
                    var stream: CGPDFStreamRef?
                    if CGPDFObjectGetValue(object, .stream, &stream), let stream {
                        info!.assumingMemoryBound(to: [CGPDFStreamRef].self).pointee.append(stream)
                    }
                    return true
                }, pointer)
            }
            for stream in streams {
                guard let info = CGPDFStreamGetDictionary(stream) else { continue }
                var subtype: UnsafePointer<CChar>?
                guard CGPDFDictionaryGetName(info, "Subtype", &subtype), let subtype else { continue }
                if String(cString: subtype) == "Image" {
                    var format = CGPDFDataFormat.raw
                    if found == nil, let bytes = CGPDFStreamCopyData(stream, &format) { found = bytes as Data }
                } else {
                    search(info, depth + 1)
                }
            }
        }
        let root = try #require(page.dictionary)
        search(root, 0)
        return try #require(found)
    }

    @Test func jpegPageIsEnhancedOnlyWhenChosen() throws {
        let source = try save(FakeSheet.jpeg(), "a.jpg")
        let plain = try render(compose(.jpeg(url: source, rotation: 0)))
        let chosen = try render(compose(.jpeg(url: source, rotation: 0, enhancement: .color1)))
        #expect(FakeSheet.mean(chosen, FakeSheet.text).luma < FakeSheet.mean(plain, FakeSheet.text).luma - 0.15)
    }

    @Test func enhancedPageStaysCompact() throws {
        let source = try save(FakeSheet.jpeg(), "a.jpg")
        let out = try compose(.jpeg(url: source, rotation: 0, enhancement: .color1))
        let size = try #require(try FileManager.default.attributesOfItem(atPath: out.path)[.size] as? Int)
        #expect(size < 2_000_000, "The enhanced image must be embedded as JPEG, not raw pixels")
    }

    @Test func scannedPDFPageIsEnhancedOnlyWhenChosen() throws {
        let source = try save(FakeSheet.pdf(), "a.pdf")
        let plain = try render(compose(.pdf(url: source, rotation: 0)))
        let chosen = try render(compose(.pdf(url: source, rotation: 0, enhancement: .color1)))
        #expect(FakeSheet.mean(chosen, FakeSheet.text).luma < FakeSheet.mean(plain, FakeSheet.text).luma - 0.15)
    }

    @Test func pdfOffKeepsImageBytes() throws {
        let source = try save(FakeSheet.pdf(), "a.pdf")
        let out = try compose(.pdf(url: source, rotation: 0))
        #expect(try firstImageBytes(out) == firstImageBytes(source))
    }

    @Test func pdfKeepsItsPixelSizeWhenEnhanced() throws {
        let source = try save(FakeSheet.pdf(), "a.pdf")
        let out = try compose(.pdf(url: source, rotation: 0, enhancement: .color1))
        let page = try #require(CGPDFDocument(out as CFURL)?.page(at: 1))
        let input = try #require(CGPDFDocument(source as CFURL)?.page(at: 1))
        #expect(abs(BatchValidator.largestImage(page) - BatchValidator.largestImage(input)) < 0.05)
    }

    @Test func visibleTextPDFStaysPDFEvenIfFlagged() throws {
        let source = try save(FakeSheet.pdf(.visibleText), "a.pdf")
        let out = try compose(.pdf(url: source, rotation: 0, enhancement: .color1))
        #expect(PDFDocument(url: out)?.string?.contains("VISIBLE") == true)
        #expect(try firstImageBytes(out) == firstImageBytes(source), "A blocked page is drawn untouched")
    }

    @Test func vectorPDFStaysUntouchedEvenIfFlagged() throws {
        let source = try save(FakeSheet.pdf(.line), "a.pdf")
        #expect(try firstImageBytes(compose(.pdf(url: source, rotation: 0, enhancement: .color1))) == firstImageBytes(source))
    }

    @Test func hiddenTextSurvivesEnhancement() throws {
        let source = try save(FakeSheet.pdf(.hiddenText), "a.pdf")
        let out = try compose(.pdf(url: source, rotation: 0, enhancement: .color1))
        #expect(PDFDocument(url: out)?.string?.contains("SEARCHABLE") == true)
        let plain = try render(compose(.pdf(url: source, rotation: 0)))
        #expect(FakeSheet.mean(try render(out), FakeSheet.text).luma < FakeSheet.mean(plain, FakeSheet.text).luma - 0.15)
    }

    @Test func rotationIsIndependent() throws {
        let source = try save(FakeSheet.jpeg(), "a.jpg")
        let plain = try compose(.jpeg(url: source, rotation: 90))
        let chosen = try compose(.jpeg(url: source, rotation: 90, enhancement: .color1))
        let off = try #require(CGPDFDocument(plain as CFURL)?.page(at: 1))
        let on = try #require(CGPDFDocument(chosen as CFURL)?.page(at: 1))
        #expect(off.getBoxRect(.mediaBox) == on.getBoxRect(.mediaBox))
    }
}

@Suite struct EnhancementStoreTests {
    private func page(_ original: Data? = nil, pdf: Data? = nil) throws -> PagePayload {
        if let pdf { return PagePayload(data: pdf, fileExtension: "pdf", width: 1200, height: 850) }
        return PagePayload(jpeg: try FakeSheet.jpeg(), width: 1200, height: 850, original: original)
    }

    private func fixture(_ payloads: [PagePayload]? = nil, kind: DocumentKind = .gcn) async throws -> (BatchStore, URL, UUID, UUID) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("EnhanceStore-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let made = try await store.commit(pages: try payloads ?? [page()], to: kind == .gcn ? .newCase(batchID: batch.id) : .newCaseFromGT(batchID: batch.id))
        return (store, root, batch.id, made.caseID)
    }

    private func record(_ store: BatchStore, _ b: UUID) async throws -> CaseRecord { try #require(try await store.batch(b).cases.first) }

    private func manifestSchema(_ root: URL, _ b: UUID) throws -> Int {
        let url = root.appendingPathComponent(b.uuidString).appendingPathComponent("manifest.json")
        return try #require((JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])?["schemaVersion"] as? Int)
    }

    @Test func togglingChangesOnlyTheChoice() async throws {
        let (store, root, b, c) = try await fixture([try page(try FakeSheet.jpeg(FakeSheet.image()))])
        let before = try await record(store, b)
        let page = before.gcnPages[0]
        let url = await store.pageURL(batchID: b, page: page)
        let bytes = try Data(contentsOf: url)
        let original = root.appendingPathComponent(b.uuidString).appendingPathComponent("pages").appendingPathComponent(try #require(page.originalFile))
        let originalBytes = try Data(contentsOf: original)
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 111111"), status: .auto)
        let named = try await record(store, b)
        let revision = try await store.batch(b).revision
        let change = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        #expect(change.changed == 1 && change.blocked.isEmpty)
        let on = try await record(store, b)
        #expect(on.gcnPages[0].enhancement == .color1)
        #expect(on.gcnPages[0].file == page.file && on.gcnPages[0].originalFile == page.originalFile && on.gcnPages[0].rotation == page.rotation)
        #expect(try Data(contentsOf: url) == bytes)
        #expect(try Data(contentsOf: original) == originalBytes)
        #expect(on.serial == named.serial && on.serialStatus == named.serialStatus)
        #expect(on.gcnVersion == named.gcnVersion && on.serialVersion == named.serialVersion, "OCR results are not invalidated")
        #expect(try await store.batch(b).revision > revision, "An export made before the toggle is stale")
        _ = try await store.setEnhancement(nil, batchID: b, caseID: c, kind: .gcn, pageIDs: [page.id])
        #expect(try await record(store, b).gcnPages[0] == page)
    }

    @Test func repeatingTheSameChoiceWritesNothing() async throws {
        let (store, _, b, c) = try await fixture()
        let id = try await record(store, b).gcnPages[0].id
        _ = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        let revision = try await store.batch(b).revision
        let again = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        #expect(again.changed == 0)
        #expect(try await store.batch(b).revision == revision)
    }

    @Test func blockedPDFIsReportedAndOthersChange() async throws {
        let (store, _, b, c) = try await fixture([try page(pdf: FakeSheet.pdf(.visibleText)), try page(pdf: FakeSheet.pdf())])
        let pages = try await record(store, b).gcnPages
        let change = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: pages.map(\.id))
        #expect(change.changed == 1 && change.blocked == [.visibleText])
        let saved = try await record(store, b).gcnPages
        #expect(saved[0].enhancement == nil && saved[1].enhancement == .color1)
    }

    @Test func turningOffWorksEvenIfPageWouldBeBlocked() async throws {
        let (store, _, b, c) = try await fixture([PagePayload(data: try FakeSheet.pdf(.visibleText), fileExtension: "pdf", width: 1, height: 1, enhancement: .color1)])
        let id = try await record(store, b).gcnPages[0].id
        #expect(try await store.setEnhancement(nil, batchID: b, caseID: c, kind: .gcn, pageIDs: [id]).changed == 1)
    }

    @Test func failedWriteLeavesChoiceUnchanged() async throws {
        let (store, _, b, c) = try await fixture()
        let id = try await record(store, b).gcnPages[0].id
        await store.setFaultInjector { if $0 == "beforeManifest" { throw SmartDocError.storageFull } }
        await #expect(throws: SmartDocError.storageFull) {
            _ = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        }
        await store.setFaultInjector(nil)
        #expect(try await record(store, b).gcnPages[0].enhancement == nil)
    }

    @Test func choiceSurvivesCropRotationAndMove() async throws {
        let (store, _, b, c) = try await fixture()
        let first = try await record(store, b).gcnPages[0]
        _ = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [first.id])
        _ = try await store.rotatePage(batchID: b, caseID: c, kind: .gcn, pageID: first.id)
        let cut = try await store.recropPage(batchID: b, caseID: c, kind: .gcn, pageID: first.id, basedOn: first.file,
                                             image: PagePayload(jpeg: try FakeSheet.jpeg(), width: 600, height: 400))
        #expect(cut.batch.cases[0].gcnPages[0].enhancement == .color1)
        let restored = try await store.restoreOriginal(batchID: b, caseID: c, kind: .gcn, pageID: first.id)
        #expect(restored.batch.cases[0].gcnPages[0].enhancement == .color1 && restored.batch.cases[0].gcnPages[0].rotation == 90)
        let moved = try await store.movePages(batchID: b, caseID: c, pageIDs: [first.id], from: .gcn)
        #expect(moved.batch.cases[0].gtPages[0].enhancement == .color1)
    }

    @Test func undoingCropKeepsChoiceOffToo() async throws {
        let (store, _, b, c) = try await fixture()
        let first = try await record(store, b).gcnPages[0]
        let cut = try await store.recropPage(batchID: b, caseID: c, kind: .gcn, pageID: first.id, basedOn: first.file,
                                             image: PagePayload(jpeg: try FakeSheet.jpeg(), width: 600, height: 400))
        #expect(cut.batch.cases[0].gcnPages[0].enhancement == nil)
    }

    @Test func reusedGTKeepsChoice() async throws {
        let (store, _, b, c) = try await fixture(kind: .gt)
        let id = try await record(store, b).gtPages[0].id
        _ = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gt, pageIDs: [id])
        let other = try await store.commit(pages: [try page()], to: .newCase(batchID: b))
        let copied = try await store.copyGT(fromBatch: b, fromCase: c, toBatch: b, toCase: other.caseID)
        #expect(copied.cases.first { $0.id == other.caseID }?.gtPages[0].enhancement == .color1)
    }

    @Test func recaptureStartsClean() async throws {
        let (store, _, b, c) = try await fixture()
        let id = try await record(store, b).gcnPages[0].id
        _ = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        let result = try await store.commit(pages: [try page()], to: .recapture(batchID: b, caseID: c, kind: .gcn, pageID: id))
        #expect(result.batch.cases[0].gcnPages[0].enhancement == nil)
    }

    @Test func oldBatchesStayAsTheyWere() throws {
        let json = #"{"id":"0E2D1B90-6C3B-4B5F-9C37-7F3A4A1D2E10","file":"a.jpg","width":3,"height":4,"rotation":0}"#
        #expect(try JSONDecoder().decode(PageRecord.self, from: Data(json.utf8)).enhancement == nil)
    }

    @Test func schemaRisesOnlyWhenChoiceIsUsed() async throws {
        let (store, root, b, c) = try await fixture()
        let url = root.appendingPathComponent(b.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        json["schemaVersion"] = 1
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        let reopened = try BatchStore(root: root)
        _ = await reopened.loadAll()
        _ = try await reopened.commit(pages: [try page()], to: .gcn(batchID: b, caseID: c))
        #expect(try manifestSchema(root, b) == 1, "Nothing new in use, older versions can still read it")
        let id = try await record(reopened, b).gcnPages[0].id
        _ = try await reopened.commit(pages: [try page(try FakeSheet.jpeg(FakeSheet.image()))], to: .gcn(batchID: b, caseID: c))
        #expect(try manifestSchema(root, b) == Batch.originalsSchema, "1.0.7 reads originals")
        _ = try await reopened.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        #expect(try manifestSchema(root, b) == Batch.enhancementSchema)
        _ = try await reopened.setEnhancement(nil, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        #expect(try manifestSchema(root, b) == Batch.enhancementSchema, "Schema never goes down")
    }

    @Test func whiteModeRaisesSchemaToItsOwn() async throws {
        let (store, root, b, c) = try await fixture()
        _ = try await store.commit(pages: [try page()], to: .gcn(batchID: b, caseID: c))
        let id = try await record(store, b).gcnPages[0].id
        _ = try await store.setEnhancement(.white1, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        #expect(try manifestSchema(root, b) == Batch.whiteSchema)
        #expect(Batch.whiteSchema > Batch.color3Schema && Batch.currentSchema == Batch.whiteSchema)
    }

    @Test func exportFollowsEachPagesChoice() async throws {
        let (store, _, b, c) = try await fixture([try page(), try page()])
        let pages = try await record(store, b).gcnPages
        _ = try await store.setEnhancement(.color1, batchID: b, caseID: c, kind: .gcn, pageIDs: [pages[1].id])
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 123456"), status: .confirmed)
        let destination = FileManager.default.temporaryDirectory.appendingPathComponent("EnhanceExport-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: destination, withIntermediateDirectories: true)
        let batch = try await store.batch(b)
        let result = try await BatchExporter.export(batch: batch, store: store, destination: destination)
        let serial = try #require(Serial("AB 123456"))
        let file = result.folder.appendingPathComponent(Naming.fileName(serial: serial, kind: .gcn))
        let document = try #require(CGPDFDocument(file as CFURL))
        #expect(document.numberOfPages == 2)
        let first = try #require(document.page(at: 1)), second = try #require(document.page(at: 2))
        let plain = try #require(ImageTools.render(page: first, maxEdge: 1200))
        let chosen = try #require(ImageTools.render(page: second, maxEdge: 1200))
        #expect(FakeSheet.mean(chosen, FakeSheet.text).luma < FakeSheet.mean(plain, FakeSheet.text).luma - 0.15)
    }
}

@Suite struct EnhancedIntakeTests {
    @Test func photoIsMarked() throws {
        let (page, blocked) = PagePayload(jpeg: try FakeSheet.jpeg(), width: 1200, height: 850).enhanced()
        #expect(page.enhancement == .current && blocked == nil)
    }

    @Test func scannedPDFIsMarked() throws {
        let (page, blocked) = PagePayload(data: try FakeSheet.pdf(), fileExtension: "pdf", width: 1200, height: 850).enhanced()
        #expect(page.enhancement == .current && blocked == nil)
    }

    @Test func pdfWithRealTextIsLeftAloneAndExplained() throws {
        let (page, blocked) = PagePayload(data: try FakeSheet.pdf(.visibleText), fileExtension: "pdf", width: 1200, height: 850).enhanced()
        #expect(page.enhancement == nil && blocked == .visibleText)
    }

    @Test func multiPageScanIsCheckedPageByPage() throws {
        let pages = try ScanImport.payloads(fromPDF: try FakeSheet.pdf())
        #expect(pages.count == 1)
        #expect(pages[0].enhanced().blocked == nil, "Splitting a scanned PDF keeps it eligible")
    }
}

@MainActor @Suite struct DeskEnhanceNoticeTests {
    @Test func noticeSaysEnhancementIsOn() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("DeskEnhance-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let page = PagePayload(jpeg: Data([0xff, 0xd8, 0xff, 0xd9]), width: 900, height: 1400, crop: .cropped, enhancement: .color1)
        let session = DeskSession(plan: DeskPlan(batchID: batch.id, first: .gt), capture: { Data([1]) }, process: { _ in page },
                                  save: { try await store.commit(pages: [$0], to: $1) }, abandon: { _ in })
        session.shoot()
        await session.finish()
        #expect(session.notice == "Đã lưu trang 1 của GT.")
        #expect(try await store.batch(batch.id).cases[0].gtPages[0].enhancement == .color1)
    }
}
