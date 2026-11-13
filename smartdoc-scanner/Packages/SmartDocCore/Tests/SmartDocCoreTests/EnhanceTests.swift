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

    /// Tên công thức là lời hứa: cùng ảnh, `color1` và `color2` phải ra đúng từng byte như trước khi có `color3`, và
    /// `color3` phải ra đúng từng byte như trước khi có `color4` (mã chốt lấy từ bản mã chưa có `color4`).
    @Test(arguments: [
        (PageEnhancement.color1, "481ef41c31f6f5fd2698c504fd220632084ddab146ad7d037162840cd2dda805"),
        (PageEnhancement.color2, "566962da201c99ad9ddcb647d2e520c477a6e75a2613028143af4042c6478409"),
        (PageEnhancement.color3, "bbd30b0d2466eeea44cda56848e49e7a22f7bd1a8b57f60e8f9a2405e9b84a0e"),
    ])
    func olderFormulasAreByteStable(_ formula: PageEnhancement, _ expected: String) throws {
        let image = try run(FakeSheet.image(fade: 0.45), formula)
        let digest = SHA256.hash(data: Data(FakeSheet.pixels(image))).map { String(format: "%02x", $0) }.joined()
        #expect(digest == expected, "\(formula.rawValue) nay là \(digest)")
    }

    /// `color3` trên tờ có đủ khuyết tật (bóng, nếp, chữ hằn, vết ố, ảnh): đi qua mọi nhánh của nền hai mức.
    @Test func color3IsByteStableOnTheDefectSheet() throws {
        let image = try run(FakeDefects.sheet(shadow: true, crease: true, bleed: true, stain: true, photo: true))
        let digest = SHA256.hash(data: Data(FakeSheet.pixels(image))).map { String(format: "%02x", $0) }.joined()
        #expect(digest == "0d545a0a5e7656cc0eb906ca7d543a8edd08b90adf1babc9ff423cdad9034947", "color3 nay là \(digest)")
    }
}

/// Giấy hồng có hoa văn trắng nhạt (vành tròn đồng tâm như mặt trống đồng), chữ đen đứt quãng, hai dấu đỏ (một trong bóng,
/// một ngoài bóng). Bóng đổ phủ bên trái, mép xiên để không trùng đường lưới ô. Tọa độ gốc trên trái. Hoa văn đối xứng
/// qua trục dọc giữa trang, nên vùng trong bóng và vùng soi gương của nó ngoài bóng có cùng tỷ lệ hoa văn và chữ.
enum FakePatterned {
    static let width = 1200, height = 840
    static let ground = (0.97, 0.80, 0.84), figure = (0.97, 0.93, 0.93), ink = (0.12, 0.12, 0.14), seal = (0.82, 0.12, 0.14)

    enum Shadow: Sendable {
        case none
        /// 0,55× ba kênh, mép sắc.
        case hard
        /// 0,55× ba kênh, mép mềm 40 px.
        case soft
        /// Mép sắc, ám màu ấm như bóng thật dưới đèn bàn: đỏ 0,60×, lục 0,52×, lam 0,46×.
        case warm
    }

    /// Hoành độ mép bóng ở hàng `y`.
    static func edge(_ y: Int) -> Double { 430 + 0.21 * Double(y) }

    static func sheet(_ shadow: Shadow) throws -> CGImage {
        var bytes = [UInt8](repeating: 255, count: width * height * 4)
        for y in 0..<height {
            for x in 0..<width {
                var colour = ground
                let ring = (Double(x - 600) * Double(x - 600) + Double(y - 420) * Double(y - 420)).squareRoot()
                if Int(ring) % 34 < 12 { colour = figure }
                if y % 70 >= 30, y % 70 < 35, (60..<1140).contains(x), (x / 9) % 2 == 0 { colour = ink }
                for centre in [250.0, 950.0] {
                    let d = (Double(x) - centre) * (Double(x) - centre) + Double(y - 610) * Double(y - 610)
                    if (55 * 55...66 * 66).contains(Int(d)) || d < 18 * 18 { colour = seal }
                }
                var light = (1.0, 1.0, 1.0)
                let inside = edge(y) - Double(x)
                switch shadow {
                case .none: break
                case .hard: if inside > 0 { light = (0.55, 0.55, 0.55) }
                case .soft:
                    let t = min(max((20 - inside) / 40, 0), 1)
                    light = (0.55 + 0.45 * t, 0.55 + 0.45 * t, 0.55 + 0.45 * t)
                case .warm: if inside > 0 { light = (0.60, 0.52, 0.46) }
                }
                let i = (y * width + x) * 4
                bytes[i] = UInt8(colour.0 * light.0 * 255); bytes[i + 1] = UInt8(colour.1 * light.1 * 255); bytes[i + 2] = UInt8(colour.2 * light.2 * 255)
            }
        }
        return try bytes.withUnsafeMutableBytes { raw in
            let c = try #require(CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                           space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            return try #require(c.makeImage())
        }
    }

    /// Màu trung bình của một hình chữ nhật, gốc trên trái.
    static func mean(_ bytes: [UInt8], x: Range<Int>, y: Range<Int>) -> FakeSheet.Colour {
        var r = 0, g = 0, b = 0
        for yy in y { for xx in x { let i = (yy * width + xx) * 4; r += Int(bytes[i]); g += Int(bytes[i + 1]); b += Int(bytes[i + 2]) } }
        let n = Double(x.count * y.count) * 255
        return FakeSheet.Colour(r: Double(r) / n, g: Double(g) / n, b: Double(b) / n)
    }

    /// Mức nền của từng ô 1/96 cạnh dài: điểm sáng thứ 95 % của kênh sáng nhất, là kênh mà hoa văn in không hiện.
    static func cellLevels(_ bytes: [UInt8]) -> (levels: [Double], columns: Int, rows: Int, cell: Int) {
        let cell = max(max(width, height) / 96, 6), columns = width / cell, rows = height / cell
        var levels = [Double](repeating: 0, count: columns * rows)
        for r in 0..<rows {
            for c in 0..<columns {
                var values: [UInt8] = []
                for y in (r * cell)..<((r + 1) * cell) {
                    for x in (c * cell)..<((c + 1) * cell) { let i = (y * width + x) * 4; values.append(max(bytes[i], bytes[i + 1], bytes[i + 2])) }
                }
                values.sort()
                levels[r * columns + c] = Double(values[values.count * 95 / 100]) / 255
            }
        }
        return (levels, columns, rows, cell)
    }
}

/// Thẻ giả 900×600 có ảnh chân dung vẽ bằng mã (không phải mặt người thật): nền ảnh sáng, mặt màu da, tóc đen, áo sẫm có
/// vân hoặc áo xám trơn; vài dòng vạch thay cho chữ; bóng thật mép sắc đi từ mép phải thẻ vào (x > 620 + y/4, 0,6×).
/// Tọa độ gốc trên trái.
enum FakePortraitCard {
    static let width = 900, height = 600
    /// Ảnh in trên thẻ.
    static let photo = CGRect(x: 60, y: 150, width: 240, height: 350)
    /// Vùng đo trong ảnh: mặt, tóc, áo.
    static let parts: [(String, Range<Int>, Range<Int>)] = [("mặt", 150..<210, 270..<340), ("tóc", 150..<210, 195..<225), ("áo", 100..<260, 420..<480)]
    /// Giấy trong bóng và giấy ngoài bóng cùng hàng.
    static let shadowed = (x: 780..<860, y: 20..<100), open = (x: 400..<500, y: 20..<100)

    /// `backdrop`: màu nền ảnh (sau đầu). Nền ảnh xám nhạt, trơn, cùng sắc giấy là chỗ `color4` nhầm thành giấy trong bóng.
    static func image(plainJacket: FakeSheet.Colour?, shadow: Bool = true, backdrop: (Double, Double, Double) = (0.95, 0.94, 0.96)) throws -> CGImage {
        var bytes = [UInt8](repeating: 255, count: width * height * 4)
        for y in 0..<height {
            for x in 0..<width {
                var colour = (0.93, 0.96, 0.95)
                if (60..<300).contains(x), (150..<500).contains(y) {
                    colour = backdrop
                    let dx = Double(x - 180) / 70, dy = Double(y - 300) / 90
                    if dx * dx + dy * dy <= 1 { colour = (0.82, 0.62, 0.52) }
                    let hy = Double(y - 240) / 60
                    if y < 240, dx * dx + hy * hy <= 1.2 { colour = (0.12, 0.11, 0.13) }
                    if y >= 400 { colour = plainJacket.map { ($0.r, $0.g, $0.b) } ?? ((x / 6 + y / 6) % 2 == 0 ? (0.30, 0.34, 0.26) : (0.42, 0.40, 0.30)) }
                }
                if (360..<840).contains(x), y % 50 < 5, (120..<480).contains(y), (x / 9) % 2 == 0 { colour = (0.1, 0.1, 0.12) }
                let light = shadow && x > 620 + y / 4 ? 0.6 : 1.0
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

    /// Độ sáng trung bình (Rec. 709) của một vùng.
    static func mean(_ b: [UInt8], _ x: Range<Int>, _ y: Range<Int>) -> Double {
        var total = 0.0
        for yy in y { for xx in x { let i = (yy * width + xx) * 4; total += (0.2126 * Double(b[i]) + 0.7152 * Double(b[i + 1]) + 0.0722 * Double(b[i + 2])) / 255 } }
        return total / Double(x.count * y.count)
    }
}

/// `color4`: bỏ bóng trên giấy màu có hoa văn mà không để lại mép hình ô, giữ màu giấy, hoa văn, chữ và dấu.
/// Mỗi ca so với `color3` để chắc là tiến bộ thật trên đúng loại trang mà `color3` để lại vết loang.
@Suite struct EnhancerShadowTests {
    private func run(_ image: CGImage, _ formula: PageEnhancement = .color4) throws -> [UInt8] {
        FakeSheet.pixels(try #require(ImageEnhancer.enhance(image, formula: formula)))
    }

    /// Vùng nằm sâu trong bóng và vùng soi gương của nó ngoài bóng: cùng hoa văn, cùng chữ.
    private let inside = (x: 100..<300, y: 100..<300), outside = (x: 900..<1100, y: 100..<300)

    private func red(_ bytes: [UInt8], _ x: Int, _ y: Int) -> Double { Double(bytes[(y * FakePatterned.width + x) * 4]) / 255 }

    private func luma(_ bytes: [UInt8], _ x: Int, _ y: Int) -> Double {
        let i = (y * FakePatterned.width + x) * 4
        return (0.2126 * Double(bytes[i]) + 0.7152 * Double(bytes[i + 1]) + 0.0722 * Double(bytes[i + 2])) / 255
    }

    /// Ô nằm trong hai con dấu: mực đỏ đặc che kín ô nên mức nền của ô không phải giấy.
    private func onSeal(_ column: Int, _ row: Int, _ cell: Int) -> Bool {
        let x = Double(column * cell + cell / 2), y = Double(row * cell + cell / 2), reach = 70 + Double(cell)
        for centre in [250.0, 950.0] {
            let dx = x - centre, dy = y - 610
            if dx * dx + dy * dy < reach * reach { return true }
        }
        return false
    }

    @Test(arguments: [FakePatterned.Shadow.hard, .soft, .warm])
    func shadowOnPatternedPinkPaperIsFlattenedAndStaysPink(_ shadow: FakePatterned.Shadow) throws {
        let sheet = try FakePatterned.sheet(shadow)
        let new = try run(sheet), old = try run(sheet, .color3)
        let dark = FakePatterned.mean(new, x: inside.x, y: inside.y), lit = FakePatterned.mean(new, x: outside.x, y: outside.y)
        #expect(abs(dark.luma - lit.luma) <= 0.02, "bóng còn \(dark.luma) so với \(lit.luma)")
        let darkOld = FakePatterned.mean(old, x: inside.x, y: inside.y), litOld = FakePatterned.mean(old, x: outside.x, y: outside.y)
        #expect(litOld.luma - darkOld.luma >= 0.25, "color3 để nguyên bóng trên giấy hồng: \(darkOld.luma) so với \(litOld.luma)")
        // Giấy trong bóng cũ phải cùng màu với giấy ngoài bóng, và cả hai còn hồng.
        #expect(abs((dark.r - dark.g) - (lit.r - lit.g)) <= 0.015, "lệch đỏ–lục \((dark.r - dark.g) - (lit.r - lit.g))")
        #expect(abs((dark.r - dark.b) - (lit.r - lit.b)) <= 0.025, "lệch đỏ–lam \((dark.r - dark.b) - (lit.r - lit.b))")
        #expect(dark.r - dark.g > 0.08 && lit.r - lit.g > 0.08, "giấy phải còn hồng")
        let before = FakePatterned.mean(FakeSheet.pixels(sheet), x: outside.x, y: outside.y)
        #expect(abs(lit.hue - before.hue) < 8 || abs(lit.hue - before.hue) > 352)
    }

    /// Nền sau khi làm rõ phải phẳng theo từng ô 1/96, kể cả các ô có mép bóng đi qua: không ô nào lệch ô bên cạnh quá 2 %.
    /// `color3` trên cùng tờ để lại bậc cả chục phần trăm giữa hai ô kề nhau.
    @Test(arguments: [FakePatterned.Shadow.hard, .soft, .warm])
    func noCellIsLeftDarkerThanItsNeighbour(_ shadow: FakePatterned.Shadow) throws {
        let sheet = try FakePatterned.sheet(shadow)
        func worst(_ bytes: [UInt8]) -> Double {
            let cells = FakePatterned.cellLevels(bytes)
            var step = 0.0
            for r in 0..<cells.rows {
                for c in 0..<cells.columns where !onSeal(c, r, cells.cell) {
                    let own = cells.levels[r * cells.columns + c]
                    if c + 1 < cells.columns, !onSeal(c + 1, r, cells.cell) { step = max(step, abs(cells.levels[r * cells.columns + c + 1] - own)) }
                    if r + 1 < cells.rows, !onSeal(c, r + 1, cells.cell) { step = max(step, abs(cells.levels[(r + 1) * cells.columns + c] - own)) }
                }
            }
            return step
        }
        let new = worst(try run(sheet)), old = worst(try run(sheet, .color3))
        #expect(new <= 0.02, "bậc lớn nhất giữa hai ô kề nhau \(new)")
        #expect(old >= 0.1, "color3 phải còn mép bóng để phép so có nghĩa: \(old)")
    }

    /// Kênh đỏ của giấy hồng không đổi theo hoa văn, nên trên hàng không có chữ nó phải phẳng. Bậc của kênh đỏ giữa hai
    /// điểm kề nhau nằm đúng trên đường lưới 1/96 và 1/32 không được lớn hơn bậc ở chỗ khác: công thức không để lại gì
    /// theo lưới ô. Mép bóng sắc chỉ còn một vệt mảnh vài điểm ảnh ngay tại mép.
    @Test(arguments: [FakePatterned.Shadow.hard, .soft, .warm])
    func nothingFollowsTheCellGrid(_ shadow: FakePatterned.Shadow) throws {
        let new = try run(try FakePatterned.sheet(shadow))
        let fine = max(FakePatterned.width / 96, 6), coarse = max(FakePatterned.width / 32, 4)
        var onGrid = 0.0, onCount = 0.0, offGrid = 0.0, offCount = 0.0, worstOnGrid = 0.0, worstOffGrid = 0.0
        var line = 0, widestLine = 0
        for y in stride(from: 4, to: 520, by: 7) where y % 70 < 24 || y % 70 > 40 {
            let edge = Int(FakePatterned.edge(y))
            var run = 0
            for x in 1..<FakePatterned.width {
                let step = abs(red(new, x, y) - red(new, x - 1, y))
                if abs(x - edge) <= 6 {
                    // Ngay tại mép bóng: đếm bề rộng vệt còn lệch quá 4 % so với giấy hai bên.
                    if abs(red(new, x, y) - red(new, edge + 40, y)) > 0.04 { run += 1 }
                    continue
                }
                if x % fine == 0 || x % coarse == 0 {
                    onGrid += step; onCount += 1; worstOnGrid = max(worstOnGrid, step)
                } else {
                    offGrid += step; offCount += 1; worstOffGrid = max(worstOffGrid, step)
                }
            }
            line += 1
            widestLine = max(widestLine, run)
        }
        #expect(line > 30)
        #expect(worstOnGrid <= worstOffGrid + 0.004, "bậc lớn nhất trên đường lưới \(worstOnGrid), ngoài lưới \(worstOffGrid)")
        #expect(onGrid / onCount <= offGrid / offCount + 0.0015, "trên lưới \(onGrid / onCount), ngoài lưới \(offGrid / offCount)")
        #expect(widestLine <= 5, "vệt còn lại ở mép bóng rộng \(widestLine) điểm ảnh")
    }

    /// Chữ trong bóng cũ đậm như chữ ngoài bóng, kể cả chữ nằm sát mép bóng (nơi tỷ lệ bù bám theo từng điểm ảnh).
    @Test(arguments: [FakePatterned.Shadow.hard, .soft, .warm])
    func textKeepsItsContrastInsideAndAtTheEdge(_ shadow: FakePatterned.Shadow) throws {
        let new = try run(try FakePatterned.sheet(shadow))
        // Lõi của nét chữ trên hàng 172 (dòng chữ thứ ba), và giấy ngay trên dòng chữ.
        func contrast(_ columns: Range<Int>) -> Double {
            var ink = 0.0, inkCount = 0.0, paper = 0.0, paperCount = 0.0
            for x in columns {
                if (x / 9) % 2 == 0, (2...6).contains(x % 9) { ink += luma(new, x, 172); inkCount += 1 }
                paper += luma(new, x, 160); paperCount += 1
            }
            return paper / paperCount - ink / inkCount
        }
        let edge = Int(FakePatterned.edge(172))
        let dark = contrast(100..<300), lit = contrast(900..<1100), atEdge = contrast((edge - 27)..<(edge + 27))
        #expect(lit >= 0.6, "chữ ngoài bóng \(lit)")
        #expect(dark >= lit * 0.9, "chữ trong bóng \(dark) so với ngoài \(lit)")
        #expect(atEdge >= lit * 0.8, "chữ sát mép bóng \(atEdge) so với ngoài \(lit)")
    }

    /// Dấu đỏ ngoài bóng không đổi so với `color2`; dấu trong bóng ra cùng màu với dấu ngoài bóng, còn đỏ đậm.
    @Test(arguments: [FakePatterned.Shadow.hard, .soft, .warm])
    func sealsStayRedInAndOutOfTheShadow(_ shadow: FakePatterned.Shadow) throws {
        let sheet = try FakePatterned.sheet(shadow)
        let new = try run(sheet), plain = try run(sheet, .color2)
        func seal(_ bytes: [UInt8], _ centre: Int) -> FakeSheet.Colour { FakePatterned.mean(bytes, x: (centre - 9)..<(centre + 9), y: 601..<619) }
        let lit = seal(new, 950), dark = seal(new, 250), before = seal(FakeSheet.pixels(sheet), 950)
        func apart(_ a: FakeSheet.Colour, _ b: FakeSheet.Colour) -> Double { max(abs(a.r - b.r), abs(a.g - b.g), abs(a.b - b.b)) }
        let untouched = apart(lit, seal(plain, 950)), hueShift = abs(lit.hue - before.hue)
        #expect(untouched <= 0.02, "dấu ngoài bóng lệch color2 \(untouched)")
        #expect(lit.saturation >= before.saturation)
        #expect(hueShift < 8 || hueShift > 352)
        #expect(dark.r - dark.b > 0.45, "dấu trong bóng \(dark)")
        #expect(dark.saturation >= before.saturation * 0.95, "dấu trong bóng \(dark)")
        #expect(apart(dark, lit) <= 0.06, "dấu trong bóng \(dark) so với ngoài \(lit)")
    }

    /// Hoa văn in (vành trắng trên nền hồng) còn rõ trong bóng cũ như ngoài bóng, và không nhạt đi so với `color2`.
    @Test(arguments: [FakePatterned.Shadow.hard, .warm])
    func printedPatternIsKept(_ shadow: FakePatterned.Shadow) throws {
        let sheet = try FakePatterned.sheet(shadow)
        let new = try run(sheet), plain = try run(sheet, .color2)
        // Chênh kênh lục giữa vành trắng và nền hồng trên hàng 420 (qua tâm vành): lõi vành cách tâm 34k + 3…8, nền 34k + 16…30.
        func pattern(_ bytes: [UInt8], _ columns: Range<Int>) -> Double {
            var figure = 0.0, figureCount = 0.0, ground = 0.0, groundCount = 0.0
            for x in columns {
                let phase = abs(x - 600) % 34
                let green = Double(bytes[(420 * FakePatterned.width + x) * 4 + 1]) / 255
                if (3...8).contains(phase) { figure += green; figureCount += 1 }
                if (16...30).contains(phase) { ground += green; groundCount += 1 }
            }
            return figure / figureCount - ground / groundCount
        }
        let dark = pattern(new, 100..<300), lit = pattern(new, 900..<1100), reference = pattern(plain, 900..<1100)
        #expect(lit >= reference * 0.95, "hoa văn ngoài bóng \(lit), color2 \(reference)")
        #expect(dark >= lit * 0.85 && dark <= lit * 1.25, "hoa văn trong bóng \(dark) so với ngoài \(lit)")
    }

    /// Trang không có bóng: `color4` là `color2`, không thêm gì.
    @Test func pageWithoutShadowIsLeftToColor2() throws {
        let sheet = try FakePatterned.sheet(.none)
        let new = try #require(ImageEnhancer.enhance(sheet, formula: .color4)), plain = try #require(ImageEnhancer.enhance(sheet, formula: .color2))
        #expect(FakeSheet.difference(new, plain) < 0.002)
        let pale = FakeSheet.image(fade: 0.45)
        let paleNew = try #require(ImageEnhancer.enhance(pale, formula: .color4)), palePlain = try #require(ImageEnhancer.enhance(pale, formula: .color2))
        #expect(FakeSheet.difference(paleNew, palePlain) < 0.01)
    }

    /// Giấy trắng ngà: bóng sâu mép mềm và nếp gấp được san phẳng như `color3`; ảnh tối trong bóng không bị coi là bóng.
    @Test func ivoryPaperShadowCreaseAndPhoto() throws {
        let shadowed = try FakeDefects.sheet(shadow: true, photo: true)
        let new = try #require(ImageEnhancer.enhance(shadowed, formula: .color4))
        let left = FakeDefects.luma(new, y: 30, from: 60, to: 300), right = FakeDefects.luma(new, y: 30, from: 700, to: 940)
        #expect(abs(left - right) <= 0.04, "bóng còn \(left) so với \(right)")
        #expect(left - FakeDefects.luma(new, y: 62, from: 60, to: 300) >= 0.6, "chữ trong bóng phải còn đậm")
        #expect(FakeDefects.at(new, 690, 630).luma <= FakeDefects.at(shadowed, 690, 630).luma + 0.03, "ảnh tối không phải bóng")
        let crease = try FakeDefects.sheet(crease: true)
        let creased = try #require(ImageEnhancer.enhance(crease, formula: .color4))
        #expect(FakeDefects.luma(creased, y: 280, from: 500, to: 900) - FakeDefects.luma(creased, y: 320, from: 500, to: 900) <= 0.03)
    }

    /// Ảnh chân dung giả trên thẻ: mặt (màu da), tóc đen, áo sẫm có vân hoặc áo xám trơn, nằm trên nền thẻ sáng. Không phần
    /// nào được nâng sáng như bóng, dù cạnh đó có bóng thật mép sắc đi từ mép thẻ vào. Áo xám trơn giống hệt một bóng mép
    /// sắc; cái phân biệt là nó nằm gọn trong thẻ, không chạy ra mép.
    @Test(arguments: [nil, FakeSheet.Colour(r: 0.5, g: 0.5, b: 0.52), FakeSheet.Colour(r: 0.45, g: 0.47, b: 0.55)])
    func portraitIsNotTreatedAsShadow(_ plainJacket: FakeSheet.Colour?) throws {
        let card = try FakePortraitCard.image(plainJacket: plainJacket)
        let enhanced = try #require(ImageEnhancer.enhance(card, formula: .color4)), reference = try #require(ImageEnhancer.enhance(card, formula: .color2))
        let new = FakeSheet.pixels(enhanced), plain = FakeSheet.pixels(reference)
        for (name, x, y) in FakePortraitCard.parts {
            let now = FakePortraitCard.mean(new, x, y), was = FakePortraitCard.mean(plain, x, y)
            #expect(abs(now - was) <= 0.03, "\(name): \(now) so với color2 \(was)")
        }
        let shadowed = FakePortraitCard.mean(new, FakePortraitCard.shadowed.x, FakePortraitCard.shadowed.y)
        let open = FakePortraitCard.mean(new, FakePortraitCard.open.x, FakePortraitCard.open.y)
        #expect(abs(shadowed - open) <= 0.03, "bóng thật cạnh ảnh vẫn phải được bỏ: \(shadowed) so với \(open)")
    }

    @Test func tinyAndOddSizesDoNotBreak() throws {
        for (w, h) in [(1, 1), (5, 3), (17, 9), (64, 40), (249, 373)] {
            let c = try #require(CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                                           space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            c.setFillColor(red: 0.9, green: 0.8, blue: 0.82, alpha: 1)
            c.fill(CGRect(x: 0, y: 0, width: w, height: h))
            c.setFillColor(red: 0.5, green: 0.44, blue: 0.45, alpha: 1)
            c.fill(CGRect(x: 0, y: 0, width: w / 2, height: h))
            let image = try #require(c.makeImage())
            let out = try #require(ImageEnhancer.enhance(image, formula: .color4))
            #expect(out.width == w && out.height == h)
        }
    }

    /// `color4` cũng là một lời hứa từ nay: cùng ảnh ra đúng từng byte, trên trang không bóng (ở đó nó trùng `color2`), trang
    /// hồng có bóng ám màu mép sắc, trang hồng có bóng mép mềm và tờ ngà đủ khuyết tật (bóng, nếp, chữ hằn, vết ố, ảnh).
    @Test func color4IsByteStable() throws {
        func digest(_ image: CGImage) throws -> String { SHA256.hash(data: Data(try run(image))).map { String(format: "%02x", $0) }.joined() }
        let sheet = try digest(FakeSheet.image(fade: 0.45)), warm = try digest(try FakePatterned.sheet(.warm))
        let soft = try digest(try FakePatterned.sheet(.soft))
        let defects = try digest(try FakeDefects.sheet(shadow: true, crease: true, bleed: true, stain: true, photo: true))
        #expect(sheet == "566962da201c99ad9ddcb647d2e520c477a6e75a2613028143af4042c6478409", "color4 nay là \(sheet)")
        #expect(warm == "1aa1d2dcb24dd88c56335a4bcd7ecf5243796cf9f4d6588261bdefe9cb5384cb", "color4 trên tờ có bóng ám màu nay là \(warm)")
        #expect(soft == "0a65f637dc8fb8da33557660ffc8e807dc27a020dea78d5a17ab5dc73385d844", "color4 trên tờ có bóng mép mềm nay là \(soft)")
        #expect(defects == "27e7d7d08c13c646eba683544739320cc4353cda2dd75bbe27c71d758deeae17", "color4 trên tờ đủ khuyết tật nay là \(defects)")
        let again = try digest(try FakePatterned.sheet(.warm))
        #expect(again == warm, "cùng ảnh phải ra cùng kết quả")
    }
}

/// `color5`: `color4` mà ảnh chân dung giữ như `color2`. Mặt vẽ bằng mã không chắc Vision nhận ra (mặt vẽ mờ chỉ được độ
/// tin chừng 0,71, sát ngưỡng 0,7), nên phần giữ ảnh được thử qua lối vào nội bộ nhận thẳng vùng ảnh; phần Vision chỉ được
/// thử ở chỗ nó phải vô hại: trang không có mặt ra đúng từng byte như `color4`.
@Suite struct EnhancerPortraitTests {
    private func run(_ image: CGImage, _ formula: PageEnhancement, portraits: [CGRect]? = nil) throws -> [UInt8] {
        FakeSheet.pixels(try #require(ImageEnhancer.enhance(image, formula: formula, portraits: portraits)))
    }

    /// Ảnh chân dung (mặt, tóc, áo) không lệch `color2` quá 0,01, còn bóng thật cạnh ảnh vẫn bỏ như `color4`.
    @Test(arguments: [nil, FakeSheet.Colour(r: 0.5, g: 0.5, b: 0.52), FakeSheet.Colour(r: 0.45, g: 0.47, b: 0.55)])
    func portraitStaysAsColor2WhileTheShadowBesideIsRemoved(_ plainJacket: FakeSheet.Colour?) throws {
        let card = try FakePortraitCard.image(plainJacket: plainJacket)
        let new = try run(card, .color5, portraits: [FakePortraitCard.photo]), plain = try run(card, .color2)
        for (name, x, y) in FakePortraitCard.parts {
            let now = FakePortraitCard.mean(new, x, y), was = FakePortraitCard.mean(plain, x, y)
            #expect(abs(now - was) <= 0.01, "\(name): \(now) so với color2 \(was)")
        }
        let shadowed = FakePortraitCard.mean(new, FakePortraitCard.shadowed.x, FakePortraitCard.shadowed.y)
        let open = FakePortraitCard.mean(new, FakePortraitCard.open.x, FakePortraitCard.open.y)
        #expect(abs(shadowed - open) <= 0.03, "bóng thật cạnh ảnh vẫn phải được bỏ: \(shadowed) so với \(open)")
        let kept = FakePortraitCard.mean(plain, FakePortraitCard.open.x, FakePortraitCard.open.y)
            - FakePortraitCard.mean(plain, FakePortraitCard.shadowed.x, FakePortraitCard.shadowed.y)
        #expect(kept >= 0.2, "color2 để nguyên bóng, để phép so có nghĩa: \(kept)")
    }

    /// Ảnh có nền xám nhạt trơn, cùng sắc giấy thẻ (ảnh chụp phông xám, in nhạt): `color4` tin nền ảnh là giấy nằm trong
    /// bóng nông, nâng nó lên mức giấy, rồi tóc và mặt lấy tỷ lệ của nền đó nên bị nâng theo (tóc xám, mặt nhạt như trên
    /// ảnh căn cước thật). `color5` không tin ô nào của ảnh nên ảnh giữ như `color2`, còn bóng thật cạnh ảnh vẫn bỏ.
    @Test(arguments: [(0.80, 0.81, 0.82), (0.74, 0.76, 0.78)])
    func greyBackdropIsNotTakenForShadedPaper(_ backdrop: (Double, Double, Double)) throws {
        let card = try FakePortraitCard.image(plainJacket: nil, backdrop: backdrop)
        let new = try run(card, .color5, portraits: [FakePortraitCard.photo]), old = try run(card, .color4), plain = try run(card, .color2)
        var oldWorst = 0.0
        for (name, x, y) in FakePortraitCard.parts + [("nền ảnh", 80..<120, 160..<200)] {
            let was = FakePortraitCard.mean(plain, x, y), now = FakePortraitCard.mean(new, x, y)
            #expect(abs(now - was) <= 0.01, "\(name): \(now) so với color2 \(was)")
            oldWorst = max(oldWorst, FakePortraitCard.mean(old, x, y) - was)
        }
        #expect(oldWorst >= 0.05, "color4 phải còn nâng ảnh để phép so có nghĩa: \(oldWorst)")
        let shadowed = FakePortraitCard.mean(new, FakePortraitCard.shadowed.x, FakePortraitCard.shadowed.y)
        let open = FakePortraitCard.mean(new, FakePortraitCard.open.x, FakePortraitCard.open.y)
        #expect(abs(shadowed - open) <= 0.03, "bóng thật cạnh ảnh vẫn phải được bỏ: \(shadowed) so với \(open)")
    }

    /// Không thấy mặt thì `color5` là `color4`, đúng từng byte: qua Vision (trang giả không có mặt người) và qua lối vào nội
    /// bộ với danh sách vùng rỗng. Tờ hồng có bóng ám màu đi qua mọi nhánh của bước bỏ bóng; thẻ giả có ảnh vẽ (không mắt,
    /// không mũi) mà Vision không coi là mặt.
    @Test func withoutAFaceColor5IsColor4ByteForByte() throws {
        let sheets = [try FakePatterned.sheet(.warm), try FakePortraitCard.image(plainJacket: nil)]
        for sheet in sheets {
            let found = ImageEnhancer.portraitRegions(in: sheet)
            #expect(found.isEmpty, "trang giả không có mặt người: \(found)")
            let old = try run(sheet, .color4)
            let viaVision = FakeSheet.pixels(try #require(ImageEnhancer.enhance(sheet, formula: .color5)))
            let empty = try run(sheet, .color5, portraits: [])
            #expect(viaVision == old, "color5 qua Vision phải là color4")
            #expect(empty == old, "color5 không có vùng ảnh phải là color4")
        }
    }

    /// Ảnh tí hon, cỡ lẻ, vùng ảnh lạ (rỗng, ngoài trang, tràn trang, không hữu hạn, nhỏ hơn một điểm ảnh) không làm hỏng gì.
    @Test func tinyImagesOddSizesAndOddRegionsDoNotBreak() throws {
        for (w, h) in [(1, 1), (2, 7), (5, 3), (17, 9), (64, 40), (249, 373), (373, 13)] {
            let c = try #require(CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                                           space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
            c.setFillColor(red: 0.9, green: 0.8, blue: 0.82, alpha: 1)
            c.fill(CGRect(x: 0, y: 0, width: w, height: h))
            c.setFillColor(red: 0.5, green: 0.44, blue: 0.45, alpha: 1)
            c.fill(CGRect(x: 0, y: 0, width: w / 2, height: h))
            let image = try #require(c.makeImage())
            let out = try #require(ImageEnhancer.enhance(image, formula: .color5))
            #expect(out.width == w && out.height == h)
            let W = CGFloat(w), H = CGFloat(h)
            let odd: [CGRect] = [.zero, .null, .infinite, CGRect(x: -50, y: -50, width: 20, height: 20), CGRect(x: W / 2, y: H / 2, width: 1e6, height: 1e6),
                                 CGRect(x: CGFloat.nan, y: 0, width: 10, height: 10), CGRect(x: 0, y: 0, width: CGFloat.infinity, height: 3),
                                 CGRect(x: 0.4, y: 0.4, width: 0.2, height: 0.2), CGRect(x: W - 0.5, y: H - 0.5, width: 0.5, height: 0.5),
                                 CGRect(x: 0, y: 0, width: W, height: H)]
            let guarded = try #require(ImageEnhancer.enhance(image, formula: .color5, portraits: odd))
            #expect(guarded.width == w && guarded.height == h)
        }
    }

    /// Cả trang là ảnh chân dung: không còn ô giấy nào được tin nên không có gì được nâng, ra đúng như `color2`.
    @Test func wholePageAsPortraitLiftsNothing() throws {
        let sheet = try FakePatterned.sheet(.hard)
        let everything = CGRect(x: 0, y: 0, width: sheet.width, height: sheet.height)
        #expect(try run(sheet, .color5, portraits: [everything]) == (try run(sheet, .color2)))
    }

    /// Vùng ảnh nới từ khung mặt theo hướng của mặt: phía đỉnh đầu nới `above`, phía cằm nới `below`, hai bên nới `side`.
    @Test func portraitRegionFollowsTheFaceDirection() {
        let face = CGRect(x: 400, y: 300, width: 100, height: 100), reach = ImageEnhancer.portraitReach
        func close(_ a: CGFloat, _ b: Double) -> Bool { abs(Double(a) - b) < 1e-6 }
        // Gốc trên trái: đứng thẳng thì đỉnh đầu ở phía y nhỏ; nghiêng 90° ngược kim đồng hồ thì đỉnh đầu ở bên trái.
        let upright = ImageEnhancer.portrait(around: face, quarter: 0)
        #expect(close(upright.minY, 300 - 100 * reach.above) && close(upright.maxY, 400 + 100 * reach.below))
        #expect(close(upright.minX, 400 - 100 * reach.side) && close(upright.maxX, 500 + 100 * reach.side))
        let left = ImageEnhancer.portrait(around: face, quarter: 1)
        #expect(close(left.minX, 400 - 100 * reach.above) && close(left.maxX, 500 + 100 * reach.below))
        #expect(close(left.minY, 300 - 100 * reach.side) && close(left.maxY, 400 + 100 * reach.side))
        let down = ImageEnhancer.portrait(around: face, quarter: 2)
        #expect(close(down.minY, 300 - 100 * reach.below) && close(down.maxY, 400 + 100 * reach.above))
        let right = ImageEnhancer.portrait(around: face, quarter: 3)
        #expect(close(right.minX, 400 - 100 * reach.below) && close(right.maxX, 500 + 100 * reach.above))
        let unknown = ImageEnhancer.portrait(around: face, quarter: nil), most = 100 * max(reach.above, reach.below)
        #expect(close(unknown.minX, 400 - most) && close(unknown.maxY, 400 + most))
        // Mặt nhỏ trên ảnh lớn: mỗi hướng phủ cả bốn phía khung mặt.
        for q in [0, 1, 2, 3, nil] as [Int?] { #expect(ImageEnhancer.portrait(around: face, quarter: q).contains(face)) }
    }

    /// Phần sau khi đã có vùng ảnh là số nguyên trên CPU: cùng ảnh, cùng vùng ra đúng từng byte, và chốt mã để bản sau không
    /// đổi `color5` mà không đổi tên. Phần tìm mặt bằng Vision có thể lệch giữa máy hay bản macOS, nên qua Vision chỉ đòi
    /// ổn định trên chính máy này (như `white1`).
    @Test func color5IsByteStableForGivenRegionsAndStableOnThisMachine() throws {
        func digest(_ bytes: [UInt8]) -> String { SHA256.hash(data: Data(bytes)).map { String(format: "%02x", $0) }.joined() }
        let card = try FakePortraitCard.image(plainJacket: nil)
        let warm = try FakePatterned.sheet(.warm)
        let onCard = try run(card, .color5, portraits: [FakePortraitCard.photo])
        let onWarm = try run(warm, .color5, portraits: [CGRect(x: 520, y: 380, width: 160, height: 200)])
        #expect(onCard == (try run(card, .color5, portraits: [FakePortraitCard.photo])), "cùng ảnh, cùng vùng phải ra cùng kết quả")
        #expect(digest(onCard) == "321113228af61e6f0c5dd713ce369f0ae7708a991cb62fda65c6ec83c22ae8c2", "color5 trên thẻ giả nay là \(digest(onCard))")
        #expect(digest(onWarm) == "476d659c2d0aa5618308948b4692cec0850f22f0cb1e4850bbf4a44b6a8ae0c1", "color5 trên tờ hồng có bóng ám màu nay là \(digest(onWarm))")
        let first = try #require(ImageEnhancer.enhance(card, formula: .color5)), second = try #require(ImageEnhancer.enhance(card, formula: .color5))
        #expect(FakeSheet.difference(first, second) < 0.002)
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

    /// Lô mới sinh ra đã ở schema hiện hành. Để thấy schema tăng theo công thức, hạ manifest về 1 như lô của bản cũ rồi mở lại.
    private func aged(_ root: URL, _ b: UUID) async throws -> BatchStore {
        let url = root.appendingPathComponent(b.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        json["schemaVersion"] = 1
        try JSONSerialization.data(withJSONObject: json).write(to: url, options: .atomic)
        let reopened = try BatchStore(root: root)
        _ = await reopened.loadAll()
        return reopened
    }

    @Test func whiteModeRaisesSchemaToItsOwn() async throws {
        let (_, root, b, c) = try await fixture()
        let store = try await aged(root, b)
        _ = try await store.commit(pages: [try page()], to: .gcn(batchID: b, caseID: c))
        let id = try await record(store, b).gcnPages[0].id
        _ = try await store.setEnhancement(.white1, batchID: b, caseID: c, kind: .gcn, pageIDs: [id])
        #expect(try manifestSchema(root, b) == Batch.whiteSchema)
        #expect(Batch.whiteSchema > Batch.color3Schema && Batch.currentSchema >= Batch.whiteSchema)
    }

    @Test func color4RaisesSchemaToItsOwn() async throws {
        let (_, root, b, c) = try await fixture([try page(), try page()])
        let store = try await aged(root, b)
        let pages = try await record(store, b).gcnPages
        _ = try await store.setEnhancement(.color3, batchID: b, caseID: c, kind: .gcn, pageIDs: [pages[0].id])
        #expect(try manifestSchema(root, b) == Batch.color3Schema, "color3 vẫn đọc được bằng bản cũ")
        _ = try await store.setEnhancement(.color4, batchID: b, caseID: c, kind: .gcn, pageIDs: [pages[1].id])
        #expect(try manifestSchema(root, b) == Batch.color4Schema, "bản chưa biết color4 phải từ chối lô")
        #expect(Batch.color4Schema > Batch.whiteSchema && Batch.currentSchema >= Batch.color4Schema)
        _ = try await store.setEnhancement(.white1, batchID: b, caseID: c, kind: .gcn, pageIDs: [pages[1].id])
        #expect(try manifestSchema(root, b) == Batch.color4Schema, "schema không bao giờ giảm")
        _ = try await store.setEnhancement(.color4, batchID: b, caseID: c, kind: .gcn, pageIDs: [pages[1].id])
        // Tên công thức đi qua manifest nguyên vẹn, và mặc định của GCN là nó.
        let reopened = try BatchStore(root: root)
        _ = await reopened.loadAll()
        let saved = try await record(reopened, b).gcnPages.map(\.enhancement)
        #expect(saved == [.color3, .color4])
        #expect(PageEnhancement.standard(for: .gcn) == .color4 && PageEnhancement.standard(for: .gt) == .color5)
    }

    @Test func color5RaisesSchemaToItsOwn() async throws {
        let (_, root, b, c) = try await fixture([try page(), try page()])
        let store = try await aged(root, b)
        _ = try await store.commit(pages: [try page()], to: .gt(batchID: b, caseID: c))
        let gcn = try await record(store, b).gcnPages, gt = try await record(store, b).gtPages
        _ = try await store.setEnhancement(.color4, batchID: b, caseID: c, kind: .gcn, pageIDs: [gcn[0].id])
        #expect(try manifestSchema(root, b) == Batch.color4Schema, "color4 vẫn đọc được bằng bản 1.0.63")
        _ = try await store.setEnhancement(.color5, batchID: b, caseID: c, kind: .gt, pageIDs: [gt[0].id])
        #expect(try manifestSchema(root, b) == Batch.color5Schema, "bản chưa biết color5 phải từ chối lô")
        #expect(Batch.color5Schema > Batch.color4Schema && Batch.currentSchema == Batch.color5Schema)
        _ = try await store.setEnhancement(.color2, batchID: b, caseID: c, kind: .gt, pageIDs: [gt[0].id])
        #expect(try manifestSchema(root, b) == Batch.color5Schema, "schema không bao giờ giảm")
        _ = try await store.setEnhancement(.color5, batchID: b, caseID: c, kind: .gt, pageIDs: [gt[0].id])
        // Tên công thức đi qua manifest nguyên vẹn, và mặc định của GT là nó.
        let reopened = try BatchStore(root: root)
        _ = await reopened.loadAll()
        let saved = try await record(reopened, b)
        #expect(saved.gcnPages.map(\.enhancement) == [.color4, nil] && saved.gtPages.map(\.enhancement) == [.color5])
        #expect(PageEnhancement.standard(for: .gt) == .color5 && PageEnhancement.standard(for: .gcn) == .color4)
        // Trang GT ở `color5` và trang GCN ở `color4` là công thức hiện tại của loại đó, không bị mời làm rõ lại.
        #expect(saved.gtPages.first?.usesOlderEnhancement(in: .gt) == false && saved.gcnPages.first?.usesOlderEnhancement(in: .gcn) == false)
    }

    @Test func color4PageIsExported() throws {
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("Color4Export-" + UUID().uuidString)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let source = dir.appendingPathComponent("p.jpg"), plain = dir.appendingPathComponent("plain.pdf"), chosen = dir.appendingPathComponent("chosen.pdf")
        try FakeSheet.jpeg(try FakePatterned.sheet(.hard)).write(to: source)
        try PDFComposer.write([.jpeg(url: source, rotation: 0)], to: plain)
        try PDFComposer.write([.jpeg(url: source, rotation: 0, enhancement: .color4)], to: chosen)
        func shadow(_ url: URL) throws -> Double {
            let page = try #require(CGPDFDocument(url as CFURL)?.page(at: 1))
            let image = try #require(ImageTools.render(page: page, maxEdge: 1200))
            let bytes = FakeSheet.pixels(image)
            func at(_ fx: Double, _ fy: Double) -> Double { Double(bytes[(Int(fy * Double(image.height)) * image.width + Int(fx * Double(image.width))) * 4]) / 255 }
            return at(0.9, 0.12) - at(0.1, 0.12)
        }
        let kept = try shadow(plain), removed = try shadow(chosen)
        #expect(kept >= 0.3, "không làm rõ thì bóng còn nguyên: \(kept)")
        #expect(abs(removed) <= 0.04, "PDF xuất phải dùng đúng công thức đã chọn: \(removed)")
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
