import AppKit
import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Thẻ giả và mặt bàn giả dựng bằng mã. Không có ảnh hay định danh thật.
enum FakeDesk {
    struct Card {
        var center = CGPoint(x: 470, y: 720)
        var area = 0.17
        var tilt: CGFloat = 0
        var color: (CGFloat, CGFloat, CGFloat) = (0.9, 0.9, 0.86)
    }

    static func image(desk: (CGFloat, CGFloat, CGFloat) = (0.28, 0.2, 0.14), grain: Bool = true, cards: [Card],
                      phone: Bool = false, width: Int = 1920, height: Int = 1440) -> CGImage {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        c.setFillColor(red: desk.0, green: desk.1, blue: desk.2, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        if grain {
            var random = SeededGenerator(seed: 7)
            for _ in 0..<2600 {
                let d = CGFloat.random(in: -0.07...0.07, using: &random)
                c.setFillColor(red: desk.0 + d, green: desk.1 + d, blue: desk.2 + d, alpha: 1)
                c.fill(CGRect(x: Int.random(in: 0..<width, using: &random), y: Int.random(in: 0..<height, using: &random),
                              width: Int.random(in: 40..<420, using: &random), height: Int.random(in: 2..<7, using: &random)))
            }
        }
        for card in cards { draw(card, on: c, frame: Double(width * height)) }
        if phone {
            c.saveGState()
            c.translateBy(x: 1400, y: 760)
            c.rotate(by: 0.15)
            c.setFillColor(red: 0.08, green: 0.08, blue: 0.1, alpha: 1)
            c.addPath(CGPath(roundedRect: CGRect(x: -170, y: -360, width: 340, height: 720), cornerWidth: 44, cornerHeight: 44, transform: nil))
            c.fillPath()
            c.restoreGState()
        }
        return c.makeImage()!
    }

    private static func draw(_ card: Card, on c: CGContext, frame: Double) {
        let long = (card.area * frame * 1.586).squareRoot(), short = long / 1.586
        c.saveGState()
        c.translateBy(x: card.center.x, y: card.center.y)
        c.rotate(by: card.tilt * .pi / 180)
        let rect = CGRect(x: -short / 2, y: -long / 2, width: short, height: long)
        c.setFillColor(red: card.color.0, green: card.color.1, blue: card.color.2, alpha: 1)
        c.addPath(CGPath(roundedRect: rect, cornerWidth: 26, cornerHeight: 26, transform: nil))
        c.fillPath()
        // Viền đỏ sát mép: mất viền nghĩa là đã cắt lẹm vào thẻ.
        c.setStrokeColor(red: 0.85, green: 0.05, blue: 0.05, alpha: 1)
        c.setLineWidth(10)
        c.addPath(CGPath(roundedRect: rect.insetBy(dx: 12, dy: 12), cornerWidth: 18, cornerHeight: 18, transform: nil))
        c.strokePath()
        c.setFillColor(red: 0.45, green: 0.5, blue: 0.55, alpha: 1)
        c.fill(CGRect(x: -short * 0.32, y: long * 0.1, width: short * 0.34, height: long * 0.28))
        c.setFillColor(red: 0.2, green: 0.2, blue: 0.25, alpha: 1)
        for i in 0..<7 { c.fill(CGRect(x: -short * 0.32, y: -long * 0.4 + CGFloat(i) * long * 0.07, width: short * 0.64, height: 7)) }
        c.restoreGState()
    }

    static func jpeg(_ image: CGImage) throws -> Data {
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    /// Đo phần cạnh ảnh còn viền đỏ, theo từng phía.
    static func redBorderSides(_ data: Data) throws -> Int {
        let rep = try #require(NSBitmapImageRep(data: data))
        let w = rep.pixelsWide, h = rep.pixelsHigh
        func red(_ x: Int, _ y: Int) -> Bool {
            guard let c = rep.colorAt(x: x, y: y)?.usingColorSpace(.sRGB) else { return false }
            return c.redComponent > 0.6 && c.blueComponent < 0.35
        }
        func hit(_ points: [(Int, Int)]) -> Bool { points.contains { red($0.0, $0.1) } }
        let depth = max(min(w, h) / 12, 12)
        var sides = 0
        if hit((0..<depth).map { (w / 2, $0) }) { sides += 1 }
        if hit((0..<depth).map { (w / 2, h - 1 - $0) }) { sides += 1 }
        if hit((0..<depth).map { ($0, h / 2) }) { sides += 1 }
        if hit((0..<depth).map { (w - 1 - $0, h / 2) }) { sides += 1 }
        return sides
    }
}

struct SeededGenerator: RandomNumberGenerator {
    var state: UInt64
    init(seed: UInt64) { state = seed }
    mutating func next() -> UInt64 {
        state = state &* 6364136223846793005 &+ 1442695040888963407
        var x = state
        x ^= x >> 33
        return x &* 0xff51afd7ed558ccd
    }
}

@Suite struct SmallCardCropTests {
    private func assertCropped(_ image: CGImage, _ label: String) throws {
        let payload = try ScanImport.payload(fromImage: FakeDesk.jpeg(image))
        #expect(payload.crop == .cropped, "\(label): \(String(describing: payload.crop))")
        #expect(Double(payload.width * payload.height) < 0.3 * Double(image.width * image.height), "\(label): vẫn còn nhiều nền")
        #expect(try FakeDesk.redBorderSides(payload.data) == 4, "\(label): mất mép thẻ")
        #expect(payload.original != nil, "\(label): phải giữ ảnh gốc để hoàn tác")
    }

    @Test func smallVerticalCardOnLeft() throws {
        try assertCropped(FakeDesk.image(cards: [.init()]), "thẳng")
    }

    @Test(arguments: [4.0, 7.0, 12.0, -9.0])
    func tiltedSmallCard(_ tilt: Double) throws {
        try assertCropped(FakeDesk.image(cards: [.init(tilt: CGFloat(tilt))]), "nghiêng \(tilt)")
    }

    @Test func smallCardOnGreyDesk() throws {
        try assertCropped(FakeDesk.image(desk: (0.5, 0.5, 0.52), grain: false, cards: [.init(tilt: 6)]), "bàn xám")
    }

    @Test func paleCardOnLightDesk() throws {
        // Bộ nhận tài liệu trả tứ giác sai 37% khung ở ca này; kết quả phải theo đúng thẻ.
        try assertCropped(FakeDesk.image(desk: (0.86, 0.85, 0.82), cards: [.init(tilt: 4, color: (0.72, 0.84, 0.78))]), "bàn sáng")
    }

    @Test func darkCardOnLighterDesk() throws {
        let image = FakeDesk.image(desk: (0.62, 0.6, 0.56), cards: [.init(tilt: 5, color: (0.16, 0.2, 0.3))])
        let payload = try ScanImport.payload(fromImage: FakeDesk.jpeg(image))
        #expect(payload.crop == .cropped)
        #expect(Double(payload.width * payload.height) < 0.3 * Double(image.width * image.height))
        #expect(try FakeDesk.redBorderSides(payload.data) == 4)
    }

    @Test func cardBlendingIntoDeskIsCutBySuggestion() throws {
        // Thẻ gần trùng màu bàn: mép không đủ rõ để tự cắt; gợi ý là tấm thẻ nên trang ra cắt theo gợi ý như ấn Cắt.
        let desk: (CGFloat, CGFloat, CGFloat) = (0.3, 0.3, 0.32)
        let ctx = CGContext(data: nil, width: 1920, height: 1440, bitsPerComponent: 8, bytesPerRow: 0,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        ctx.setFillColor(red: desk.0, green: desk.1, blue: desk.2, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: 1920, height: 1440))
        ctx.setFillColor(red: desk.0 + 0.012, green: desk.1 + 0.012, blue: desk.2 + 0.012, alpha: 1)
        ctx.fill(CGRect(x: 250, y: 250, width: 440, height: 700))
        try ClothDesk.expectCutBySuggestion(ctx, reason: .weakEdges, share: Double(440 * 700) / Double(1920 * 1440))
    }

    /// Thẻ cạnh điện thoại: hai vật ngang cỡ nên không đủ chắc, nhưng thân máy dẹt (2,1:1) không phải giấy tờ thứ hai. Gợi ý
    /// là tấm thẻ: trang ra cắt theo tấm thẻ như ấn Cắt, ảnh gốc đi kèm.
    @Test func cardNextToPhoneIsCutBySuggestion() throws {
        let c = CGContext(data: nil, width: 1920, height: 1440, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        c.draw(FakeDesk.image(cards: [.init(tilt: 5)], phone: true), in: CGRect(x: 0, y: 0, width: 1920, height: 1440))
        try ClothDesk.expectCutBySuggestion(c, reason: .ambiguous, share: 0.17)
    }

    @Test func twoCardsKeepWholePhoto() throws {
        let image = FakeDesk.image(cards: [.init(center: CGPoint(x: 470, y: 720)), .init(center: CGPoint(x: 1400, y: 720))])
        #expect(try ScanImport.payload(fromImage: FakeDesk.jpeg(image)).crop == .keptWhole(.ambiguous))
    }

    @Test func cardCutByFrameKeepsWholePhoto() throws {
        let image = FakeDesk.image(cards: [.init(center: CGPoint(x: 120, y: 720))])
        let payload = try ScanImport.payload(fromImage: FakeDesk.jpeg(image))
        #expect(payload.width == 1920 && payload.height == 1440)
        if case .keptWhole = payload.crop {} else { Issue.record("Không được cắt thẻ đã ra ngoài khung") }
    }

    @Test func innerBlockOfPageCutByFrameIsNotCropped() {
        // Tờ giấy ra ngoài khung bên trái, có khối nội dung lớn bên trong: không được cắt lấy khối đó.
        let page = CropQuad(topLeft: CGPoint(x: 0, y: 0.9), topRight: CGPoint(x: 0.6, y: 0.9),
                            bottomRight: CGPoint(x: 0.6, y: 0.1), bottomLeft: CGPoint(x: 0, y: 0.1))
        let block = CropQuad(topLeft: CGPoint(x: 0.15, y: 0.75), topRight: CGPoint(x: 0.5, y: 0.75),
                             bottomRight: CGPoint(x: 0.5, y: 0.25), bottomLeft: CGPoint(x: 0.15, y: 0.25))
        let result = DocumentCrop.decide([block, page], edgesClear: { _ in true })
        #expect(result.quad == nil && result.reason == .touchesFrame)
    }

    @Test func wrongOutlineAroundCardDoesNotHideTheCard() {
        // Tứ giác sai bao trùm thẻ và chạm mép khung: mép của nó không có thật.
        let wrong = CropQuad(topLeft: CGPoint(x: 0.1, y: 0.9), topRight: CGPoint(x: 0.99, y: 0.9),
                             bottomRight: CGPoint(x: 0.99, y: 0.1), bottomLeft: CGPoint(x: 0.1, y: 0.1))
        let card = CropQuad(topLeft: CGPoint(x: 0.12, y: 0.8), topRight: CGPoint(x: 0.38, y: 0.8),
                            bottomRight: CGPoint(x: 0.38, y: 0.2), bottomLeft: CGPoint(x: 0.12, y: 0.2))
        let result = DocumentCrop.decide([wrong, card], edgesClear: { $0 == card })
        #expect(result.reason == nil && result.quad != nil)
    }

    @Test func emptyDeskHasNothingToCrop() throws {
        let payload = try ScanImport.payload(fromImage: FakeDesk.jpeg(FakeDesk.image(cards: [])))
        #expect(payload.crop == .keptWhole(.noEdges))
    }

    @Test func offIsReportedAsOff() throws {
        let payload = try ScanImport.payload(fromImage: FakeDesk.jpeg(FakeDesk.image(cards: [.init()])), crop: false)
        #expect(payload.crop == .keptWhole(.off))
        #expect(payload.width == 1920)
    }

    @Test func gridLinesOnDeskAreNotPaper() {
        // Hình chữ nhật giả từ đường kẻ: hai phía mép giống nhau.
        let ctx = CGContext(data: nil, width: 1920, height: 1440, bitsPerComponent: 8, bytesPerRow: 0,
                            space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        ctx.setFillColor(red: 0.6, green: 0.6, blue: 0.6, alpha: 1)
        ctx.fill(CGRect(x: 0, y: 0, width: 1920, height: 1440))
        ctx.setStrokeColor(red: 0.2, green: 0.2, blue: 0.2, alpha: 1)
        ctx.setLineWidth(6)
        ctx.stroke(CGRect(x: 300, y: 300, width: 900, height: 800))
        let image = ctx.makeImage()!
        let quad = CropQuad(topLeft: CGPoint(x: 0.156, y: 0.764), topRight: CGPoint(x: 0.625, y: 0.764),
                            bottomRight: CGPoint(x: 0.625, y: 0.208), bottomLeft: CGPoint(x: 0.156, y: 0.208))
        #expect(!DocumentCrop.edgesAreClear(quad, in: image))
    }
}

extension FakeDesk {
    /// Sổ học bạ mở phẳng: trang trái ngà, trang phải hồng có khung xanh, con dấu in xiên và chữ; đặt trên bàn trắng,
    /// chỉ có bóng mép mỏng tách giấy khỏi bàn như ảnh Desk View thật.
    static func booklet(desk: (CGFloat, CGFloat, CGFloat) = (0.93, 0.93, 0.915), width: Int = 1920, height: Int = 1440) -> CGImage {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        c.setFillColor(red: desk.0, green: desk.1, blue: desk.2, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        var random = SeededGenerator(seed: 7)
        for _ in 0..<2600 {
            let d = CGFloat.random(in: -0.025...0.025, using: &random)
            c.setFillColor(red: desk.0 + d, green: desk.1 + d, blue: desk.2 + d, alpha: 1)
            c.fill(CGRect(x: Int.random(in: 0..<width, using: &random), y: Int.random(in: 0..<height, using: &random),
                          width: Int.random(in: 40..<420, using: &random), height: Int.random(in: 2..<7, using: &random)))
        }
        let book = CGRect(x: 200, y: 220, width: 1540, height: 1060)
        c.setFillColor(red: 0.85, green: 0.85, blue: 0.84, alpha: 1)
        c.fill(book.offsetBy(dx: 6, dy: -8).insetBy(dx: -4, dy: -4))
        // Đường mép giấy mảnh: đủ ở ba cạnh, cạnh trái chỉ nửa dưới có bóng, như ánh sáng chếch trong ảnh thật.
        c.setFillColor(red: 0.84, green: 0.83, blue: 0.81, alpha: 1)
        let rim = book.insetBy(dx: -2, dy: -2)
        c.fill(CGRect(x: rim.minX, y: rim.maxY - 2, width: rim.width, height: 2))
        c.fill(CGRect(x: rim.maxX - 2, y: rim.minY, width: 2, height: rim.height))
        c.fill(CGRect(x: rim.minX, y: rim.minY, width: rim.width, height: 2))
        c.fill(CGRect(x: rim.minX, y: rim.minY, width: 2, height: rim.height * 0.55))
        c.setFillColor(red: 0.965, green: 0.945, blue: 0.905, alpha: 1)
        c.fill(CGRect(x: book.minX, y: book.minY, width: book.width / 2, height: book.height))
        let pink: (CGFloat, CGFloat, CGFloat) = (0.95, 0.78, 0.82)
        c.setFillColor(red: pink.0, green: pink.1, blue: pink.2, alpha: 1)
        c.fill(CGRect(x: book.midX, y: book.minY, width: book.width / 2, height: book.height))
        c.setFillColor(red: 0.8, green: 0.72, blue: 0.7, alpha: 1)
        c.fill(CGRect(x: book.midX - 3, y: book.minY, width: 6, height: book.height))
        c.setStrokeColor(red: 0.25, green: 0.3, blue: 0.6, alpha: 1)
        c.setLineWidth(6)
        c.stroke(CGRect(x: book.midX + 40, y: book.minY + 40, width: book.width / 2 - 80, height: book.height - 80))
        c.saveGState()
        c.translateBy(x: book.midX + 385, y: book.midY - 60)
        c.rotate(by: 0.35)
        c.setFillColor(red: 0.86, green: 0.5, blue: 0.56, alpha: 1)
        c.fill(CGRect(x: -150, y: -150, width: 300, height: 300))
        c.setFillColor(red: pink.0, green: pink.1, blue: pink.2, alpha: 1)
        c.fillEllipse(in: CGRect(x: -120, y: -120, width: 240, height: 240))
        c.restoreGState()
        c.setFillColor(red: 0.35, green: 0.55, blue: 0.8, alpha: 1)
        c.fillEllipse(in: CGRect(x: book.minX + 300, y: book.midY - 120, width: 200, height: 200))
        c.setFillColor(red: 0.9, green: 0.35, blue: 0.45, alpha: 1)
        c.fillEllipse(in: CGRect(x: book.minX + 360, y: book.midY + 40, width: 90, height: 90))
        label("GIÁO DỤC TIỂU HỌC VIỆT NAM", at: CGPoint(x: book.minX + 110, y: book.midY + 220), size: 36, on: c)
        label("BỘ GIÁO DỤC VÀ ĐÀO TẠO", at: CGPoint(x: book.midX + 120, y: book.maxY - 130), size: 40, on: c)
        label("HỌC BẠ", at: CGPoint(x: book.midX + 200, y: book.midY + 250), size: 110, on: c)
        label("TIỂU HỌC", at: CGPoint(x: book.midX + 260, y: book.midY + 170), size: 60, on: c)
        label("Họ và tên học sinh: NGUYEN VAN A", at: CGPoint(x: book.midX + 90, y: book.minY + 220), size: 30, on: c)
        label("Trường: Tiểu học Đại Đồng Thành 1", at: CGPoint(x: book.midX + 90, y: book.minY + 160), size: 30, on: c)
        label("Tỉnh (Thành phố): Bắc Ninh", at: CGPoint(x: book.midX + 90, y: book.minY + 100), size: 30, on: c)
        return c.makeImage()!
    }

    private static func label(_ string: String, at point: CGPoint, size: CGFloat, on c: CGContext) {
        let font = CTFontCreateWithName("Helvetica-Bold" as CFString, size, nil)
        let attrs: [NSAttributedString.Key: Any] = [
            NSAttributedString.Key(kCTFontAttributeName as String): font,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(red: 0.2, green: 0.2, blue: 0.3, alpha: 1),
        ]
        c.textPosition = point
        CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: string, attributes: attrs)), c)
    }
}

@Suite struct BookletCropTests {
    /// Học bạ bìa hồng, trang trái ngà, trên bàn trắng (Desk View 07/11/2026): mép trang ngà gần cùng màu bàn nên phép đo
    /// màu không thấy mép, và con dấu in trên trang từng bị coi là vật thứ hai. Hai bộ dò cùng chỉ cả cuốn sổ và chữ nằm
    /// trọn bên trong thì phải cắt cả hai trang, không chỉ trang hồng.
    @Test func paleBookletOnWhiteDeskIsCroppedWhole() throws {
        // Qua JPEG như ảnh từ camera: nén làm mép ngà mờ thêm.
        let data = try FakeDesk.jpeg(FakeDesk.booklet())
        let source = try #require(CGImageSourceCreateWithData(data as CFData, nil))
        let image = try #require(CGImageSourceCreateImageAtIndex(source, 0, nil))
        let analysis = DocumentCrop.analyze(image)
        #expect(analysis.reason == nil, "\(String(describing: analysis.reason)) gợi ý \(String(describing: analysis.suggestion))")
        let quad = try #require(analysis.quad)
        #expect(quad.topLeft.x < 0.13 && quad.topRight.x > 0.88 && quad.area > 0.5, "cắt mất trang trái: \(quad)")
        let payload = try ScanImport.payload(fromImage: data)
        #expect(payload.crop == .cropped && payload.width > Int(0.75 * Double(image.width)))
    }

    /// Phép đo màu bác tứ giác vì cạnh trái chỉ nửa dưới tách khỏi bàn; hai bộ dò cùng chỉ nó thì vẫn được xác nhận bằng chữ.
    /// Thiếu bộ dò thứ hai, chạm mép khung, hay một cạnh không có chút bóng nào thì không.
    @Test func faintEdgesAreCorroboratedOnlyByAgreeingDetectors() throws {
        func sheet(leftShadow: CGFloat, at origin: CGPoint = CGPoint(x: 120, y: 90)) -> CGImage {
            let c = CGContext(data: nil, width: 640, height: 480, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
            c.setFillColor(red: 0.93, green: 0.93, blue: 0.915, alpha: 1)
            c.fill(CGRect(x: 0, y: 0, width: 640, height: 480))
            let paper = CGRect(origin: origin, size: CGSize(width: 400, height: 300))
            c.setFillColor(red: 0.6, green: 0.6, blue: 0.58, alpha: 1)
            let rim = paper.insetBy(dx: -10, dy: -10)
            c.fill(CGRect(x: rim.minX, y: rim.maxY - 10, width: rim.width, height: 10))
            c.fill(CGRect(x: rim.maxX - 10, y: rim.minY, width: 10, height: rim.height))
            c.fill(CGRect(x: rim.minX, y: rim.minY, width: rim.width, height: 10))
            c.fill(CGRect(x: rim.minX, y: rim.minY, width: 10, height: rim.height * leftShadow))
            c.setFillColor(red: 0.945, green: 0.935, blue: 0.91, alpha: 1)
            c.fill(paper)
            return c.makeImage()!
        }
        func quad(_ origin: CGPoint = CGPoint(x: 120, y: 90), nudge: CGFloat = 0) -> CropQuad {
            let x0 = (origin.x + nudge) / 640, x1 = (origin.x + 400 + nudge) / 640
            let y0 = (origin.y + nudge) / 480, y1 = (origin.y + 300 + nudge) / 480
            return CropQuad(topLeft: CGPoint(x: x0, y: y1), topRight: CGPoint(x: x1, y: y1),
                            bottomRight: CGPoint(x: x1, y: y0), bottomLeft: CGPoint(x: x0, y: y0))
        }
        let half = sheet(leftShadow: 0.5)
        let map = try #require(ColorMap(half, maxEdge: 640))
        #expect(!DocumentCrop.edgesAreClear(quad(), in: half))
        #expect(DocumentCrop.corroborated(quad(), by: quad(nudge: 4), in: map))
        #expect(!DocumentCrop.corroborated(quad(), by: nil, in: map))
        #expect(!DocumentCrop.corroborated(quad(), by: quad(CGPoint(x: 0, y: 0)), in: map))
        let bare = sheet(leftShadow: 0)
        let bareMap = try #require(ColorMap(bare, maxEdge: 640))
        #expect(!DocumentCrop.corroborated(quad(), by: quad(nudge: 4), in: bareMap))
        let touching = sheet(leftShadow: 0.5, at: CGPoint(x: 0, y: 90))
        let touchingMap = try #require(ColorMap(touching, maxEdge: 640))
        #expect(!DocumentCrop.corroborated(quad(CGPoint(x: 0, y: 90)), by: quad(CGPoint(x: 0, y: 90), nudge: 4), in: touchingMap))
    }
}

@Suite struct CropDecisionTests {
    private func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> CropQuad {
        CropQuad(topLeft: CGPoint(x: x, y: y + h), topRight: CGPoint(x: x + w, y: y + h),
                 bottomRight: CGPoint(x: x + w, y: y), bottomLeft: CGPoint(x: x, y: y))
    }

    @Test func detailsInsideTheCardDoNotCompete() {
        let card = box(0.1, 0.1, 0.3, 0.6), photo = box(0.15, 0.4, 0.12, 0.2)
        #expect(DocumentCrop.decide([photo, card], edgesClear: { _ in true }).quad != nil)
    }

    @Test func tinyStrayMarkDoesNotCompete() {
        let result = DocumentCrop.decide([box(0.1, 0.1, 0.3, 0.6), box(0.7, 0.7, 0.1, 0.1)], edgesClear: { _ in true })
        #expect(result.quad != nil)
    }

    @Test func clearlyLargerObjectWins() {
        let result = DocumentCrop.decide([box(0.05, 0.05, 0.55, 0.9), box(0.7, 0.4, 0.2, 0.3)], edgesClear: { _ in true })
        #expect(result.quad != nil)
    }

    @Test func similarObjectsAreAmbiguousButOfferSuggestion() {
        let bigger = box(0.05, 0.1, 0.4, 0.7)
        let result = DocumentCrop.decide([box(0.55, 0.1, 0.3, 0.6), bigger], edgesClear: { _ in true })
        #expect(result.quad == nil && result.reason == .ambiguous)
        #expect(result.suggestion == bigger)
    }

    @Test func weakEdgesKeepWholePhoto() {
        let result = DocumentCrop.decide([box(0.1, 0.1, 0.3, 0.6)], edgesClear: { _ in false })
        #expect(result.quad == nil && result.reason == .weakEdges && result.suggestion != nil)
    }

    @Test func noCandidatesMeansNoEdges() {
        #expect(DocumentCrop.decide([], edgesClear: { _ in true }).reason == .noEdges)
    }

    @Test func coverageOfNestedAndOverlappingQuads() {
        let page = box(0.5, 0.16, 0.4, 0.73)
        #expect(page.covers(box(0.55, 0.3, 0.1, 0.1)) == 1)
        #expect(page.covers(box(0.05, 0.3, 0.1, 0.1)) == 0)
        let half = page.covers(box(0.4, 0.3, 0.2, 0.2))
        #expect(half > 0.45 && half < 0.55)
    }

    /// Con dấu in trên trang hồng của học bạ, Vision nhận thành hình chữ nhật xiên với một góc lòi 1,5 % khỏi trang:
    /// vẫn là chi tiết của trang, không phải vật thứ hai làm ảnh thành mập mờ.
    @Test func printedSealPokingOutOfThePageDoesNotCompete() {
        let page = box(0.501, 0.164, 0.4, 0.728)
        let seal = CropQuad(topLeft: CGPoint(x: 0.486, y: 0.648), topRight: CGPoint(x: 0.793, y: 0.752),
                            bottomRight: CGPoint(x: 0.841, y: 0.432), bottomLeft: CGPoint(x: 0.634, y: 0.285))
        let result = DocumentCrop.decide([seal, page], edgesClear: { _ in true })
        #expect(result.quad != nil && result.reason == nil)
    }

    @Test func objectHalfOutsideThePageStillCompetes() {
        let page = box(0.5, 0.16, 0.4, 0.73), sheet = box(0.35, 0.3, 0.3, 0.3)
        let result = DocumentCrop.decide([sheet, page], edgesClear: { _ in true })
        #expect(result.quad == nil && result.reason == .ambiguous)
    }

    @Test func cropAllowsSmallMarginOutsideTheEdges() throws {
        let card = box(0.2, 0.2, 0.3, 0.6)
        let quad = try #require(DocumentCrop.decide([card], edgesClear: { _ in true }).quad)
        #expect(quad.area > card.area)
        #expect(quad.topLeft.x < card.topLeft.x && quad.bottomRight.x > card.bottomRight.x)
    }

    @Test func rotationRoundTripKeepsCornersAndLabels() {
        let quad = CropQuad(topLeft: CGPoint(x: 0.1, y: 0.8), topRight: CGPoint(x: 0.5, y: 0.9),
                            bottomRight: CGPoint(x: 0.6, y: 0.3), bottomLeft: CGPoint(x: 0.2, y: 0.2))
        for degrees in [90, 180, 270] {
            let back = quad.rotated(clockwise: degrees).rotated(clockwise: 360 - degrees)
            for (a, b) in zip(back.corners, quad.corners) {
                #expect(abs(a.x - b.x) < 0.0001 && abs(a.y - b.y) < 0.0001)
            }
        }
        let turned = quad.rotated(clockwise: 90)
        #expect(turned.topRight == CGPoint(x: quad.topLeft.y, y: 1 - quad.topLeft.x), "Góc trên trái xoay sang trên phải")
        #expect(quad.rotated(clockwise: 0) == quad)
    }

    @Test func usableQuadMayTouchTheFrameButNotCollapse() {
        #expect(CropQuad.inset(0).isUsable)
        #expect(!box(0.5, 0.5, 0.01, 0.01).isUsable)
        let crossed = CropQuad(topLeft: CGPoint(x: 0.2, y: 0.8), topRight: CGPoint(x: 0.8, y: 0.2),
                               bottomRight: CGPoint(x: 0.8, y: 0.8), bottomLeft: CGPoint(x: 0.2, y: 0.2))
        #expect(!crossed.isUsable)
    }
}

@Suite struct RecropStoreTests {
    enum Crash: Error { case now }

    private func jpeg(_ width: Int = 400, _ height: Int = 300) throws -> Data {
        try FakeDesk.jpeg(FakeDesk.image(grain: false, cards: [], width: width, height: height))
    }

    private func page(_ width: Int = 400, _ height: Int = 300, original: Data? = nil) throws -> PagePayload {
        PagePayload(jpeg: try jpeg(width, height), width: width, height: height, original: original)
    }

    private func fixture(kind: DocumentKind = .gt, original: Data? = nil) async throws -> (BatchStore, URL, UUID, UUID, PageRecord) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("Recrop-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let made = try await store.commit(pages: [page(original: original)], to: kind == .gt ? .newCaseFromGT(batchID: batch.id) : .newCase(batchID: batch.id))
        let record = try #require(made.batch.cases.first?.pages(kind).first)
        return (store, root, batch.id, made.caseID, record)
    }

    private func pageFiles(_ root: URL, _ batch: UUID) -> Set<String> {
        let dir = root.appendingPathComponent(batch.uuidString).appendingPathComponent("pages")
        return Set((try? FileManager.default.contentsOfDirectory(atPath: dir.path)) ?? [])
    }

    @Test func autoCropStoresOriginalNextToPage() async throws {
        let (store, root, b, _, record) = try await fixture(original: try jpeg(1920, 1440))
        #expect(record.originalFile != nil)
        #expect(pageFiles(root, b) == [record.file, record.originalFile!])
        let base = await store.baseURL(batchID: b, page: record)
        #expect(base.lastPathComponent == record.originalFile)
    }

    @Test func recropKeepsOriginalAndReplacesPage() async throws {
        let (store, root, b, c, record) = try await fixture()
        let result = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        let saved = try #require(result.batch.cases.first?.gtPages.first)
        #expect(saved.id == record.id)
        #expect(saved.width == 100 && saved.height == 150)
        #expect(saved.originalFile == record.file)
        #expect(pageFiles(root, b) == [saved.file, record.file])
    }

    @Test func secondRecropStartsFromOriginalAndDropsOldCrop() async throws {
        let (store, root, b, c, record) = try await fixture()
        let first = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        let cropped = try #require(first.batch.cases.first?.gtPages.first)
        let second = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: cropped.file, image: page(120, 170))
        let saved = try #require(second.batch.cases.first?.gtPages.first)
        #expect(saved.originalFile == record.file)
        #expect(pageFiles(root, b) == [saved.file, record.file])
    }

    @Test func restoreBringsBackWholePhotoAndSize() async throws {
        let (store, root, b, c, record) = try await fixture()
        _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        let result = try await store.restoreOriginal(batchID: b, caseID: c, kind: .gt, pageID: record.id)
        let saved = try #require(result.batch.cases.first?.gtPages.first)
        #expect(saved.file == record.file && saved.originalFile == nil)
        #expect(saved.width == 400 && saved.height == 300)
        #expect(pageFiles(root, b) == [record.file])
    }

    @Test func restoreWithoutOriginalIsRefused() async throws {
        let (store, _, b, c, record) = try await fixture()
        await #expect(throws: SmartDocError.noOriginal) {
            _ = try await store.restoreOriginal(batchID: b, caseID: c, kind: .gt, pageID: record.id)
        }
    }

    @Test func staleEditorCannotOverwriteChangedPage() async throws {
        let (store, _, b, c, record) = try await fixture()
        _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        await #expect(throws: SmartDocError.pageChanged) {
            _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(90, 90))
        }
    }

    @Test func failedRecropLeavesPageAndOriginalIntact() async throws {
        let (store, root, b, c, record) = try await fixture()
        await store.setFaultInjector { if $0 == "beforeManifest" { throw Crash.now } }
        await #expect(throws: Crash.self) {
            _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        }
        await store.setFaultInjector(nil)
        let reopened = try BatchStore(root: root)
        let loaded = await reopened.loadAll()
        let saved = try #require(loaded.batches.first?.cases.first?.gtPages.first)
        #expect(saved == record)
        #expect(pageFiles(root, b) == [record.file], "Tệp thừa của lần lỗi được dọn khi mở lại")
    }

    @Test func failedRestoreKeepsCroppedPage() async throws {
        let (store, _, b, c, record) = try await fixture()
        let cropped = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        let before = try #require(cropped.batch.cases.first?.gtPages.first)
        await store.setFaultInjector { if $0 == "beforeManifest" { throw Crash.now } }
        await #expect(throws: Crash.self) {
            _ = try await store.restoreOriginal(batchID: b, caseID: c, kind: .gt, pageID: record.id)
        }
        await store.setFaultInjector(nil)
        let saved = try #require(try await store.batch(b).cases.first?.gtPages.first)
        #expect(saved == before)
        let url = await store.pageURL(batchID: b, page: saved)
        #expect(FileManager.default.fileExists(atPath: url.path))
    }

    @Test func reopeningKeepsOriginalFile() async throws {
        let (_, root, b, _, record) = try await fixture(original: try jpeg(1920, 1440))
        let reopened = try BatchStore(root: root)
        _ = await reopened.loadAll()
        #expect(pageFiles(root, b) == [record.file, record.originalFile!], "Dọn file lạ không được xóa ảnh gốc")
    }

    @Test func oldManifestWithoutOriginalStillOpens() throws {
        let json = #"{"id":"0E2D1B90-6C3B-4B5F-9C37-7F3A4A1D2E10","file":"a.jpg","width":3,"height":4,"rotation":0}"#
        let page = try JSONDecoder().decode(PageRecord.self, from: Data(json.utf8))
        #expect(page.originalFile == nil && page.file == "a.jpg")
    }

    @Test func deletingPageRemovesOriginalToo() async throws {
        let (store, root, b, c, record) = try await fixture(original: try jpeg(1920, 1440))
        _ = try await store.deletePage(batchID: b, caseID: c, kind: .gt, pageID: record.id)
        #expect(pageFiles(root, b).isEmpty)
    }

    @Test func clearingGTAndDeletingCaseRemoveOriginals() async throws {
        let (store, root, b, c, _) = try await fixture(original: try jpeg(1920, 1440))
        _ = try await store.clearGT(batchID: b, caseID: c)
        #expect(pageFiles(root, b).isEmpty)
        let (other, otherRoot, b2, c2, _) = try await fixture(original: try jpeg(1920, 1440))
        _ = try await other.deleteCase(batchID: b2, caseID: c2)
        #expect(pageFiles(otherRoot, b2).isEmpty)
    }

    @Test func recaptureDropsOldOriginal() async throws {
        let (store, root, b, c, record) = try await fixture(original: try jpeg(1920, 1440))
        let result = try await store.commit(pages: [page()], to: .recapture(batchID: b, caseID: c, kind: .gt, pageID: record.id))
        let saved = try #require(result.batch.cases.first?.gtPages.first)
        #expect(saved.originalFile == nil)
        #expect(pageFiles(root, b) == [saved.file])
    }

    @Test func movingPageKeepsOriginal() async throws {
        let (store, root, b, c, record) = try await fixture(kind: .gcn, original: try jpeg(1920, 1440))
        let moved = try await store.movePages(batchID: b, caseID: c, pageIDs: [record.id], from: .gcn)
        #expect(moved.batch.cases.first?.gtPages.first?.originalFile == record.originalFile)
        #expect(pageFiles(root, b).count == 2)
    }

    @Test func recropOfGTNeverReadsSerialAndKeepsReuseNote() async throws {
        let (store, _, b, c, record) = try await fixture()
        let result = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        #expect(!result.needsReading)
        let saved = try #require(result.batch.cases.first)
        #expect(saved.serial == nil && saved.suggestion == nil && saved.awaitsCover)
    }

    @Test func recropOfCoverReadsNameAgain() async throws {
        let (store, _, b, c, record) = try await fixture(kind: .gcn)
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 111111"), status: .auto)
        let result = try await store.recropPage(batchID: b, caseID: c, kind: .gcn, pageID: record.id, basedOn: record.file, image: page(100, 150))
        #expect(result.needsReading)
        #expect(result.batch.cases.first?.serial == nil)
    }

    @Test func recropOfCoverKeepsConfirmedName() async throws {
        let (store, _, b, c, record) = try await fixture(kind: .gcn)
        _ = try await store.setSerial(batchID: b, caseID: c, serial: Serial("AB 222222"), status: .confirmed)
        let result = try await store.recropPage(batchID: b, caseID: c, kind: .gcn, pageID: record.id, basedOn: record.file, image: page(100, 150))
        #expect(result.batch.cases.first?.serial == Serial("AB 222222"))
    }

    @Test func recropMakesPreviousExportStale() async throws {
        let (store, _, b, c, record) = try await fixture()
        let before = try await store.batch(b).revision
        let result = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page(100, 150))
        #expect(result.batch.revision > before)
    }

    @Test func pdfPagesCannotBeRecropped() {
        #expect(!PageRecord(file: "a.pdf", width: 1, height: 1).canRecrop)
        #expect(PageRecord(file: "a.jpg", width: 1, height: 1).canRecrop)
    }

    @Test func recropFromSavedPhotoFollowsCornersGiven() throws {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString + ".jpg")
        defer { try? FileManager.default.removeItem(at: url) }
        try FakeDesk.jpeg(FakeDesk.image(cards: [.init()])).write(to: url)
        let quad = CropQuad(topLeft: CGPoint(x: 0.1, y: 0.8), topRight: CGPoint(x: 0.4, y: 0.8),
                            bottomRight: CGPoint(x: 0.4, y: 0.2), bottomLeft: CGPoint(x: 0.1, y: 0.2))
        let payload = try ScanImport.recropped(base: url, quad: quad)
        #expect(abs(payload.width - 576) <= 3 && abs(payload.height - 864) <= 3)
        #expect(payload.original == nil)
    }
}

/// Bản đọc được tối đa schema 1 sẽ xóa ảnh gốc như file rác nếu đọc được lô.
@Suite struct OriginalSchemaTests {
    private func jpeg() throws -> Data { try FakeDesk.jpeg(FakeDesk.image(grain: false, cards: [], width: 200, height: 150)) }

    private func page(original: Data? = nil) throws -> PagePayload {
        PagePayload(jpeg: try jpeg(), width: 200, height: 150, original: original)
    }

    private func manifest(_ root: URL, _ batch: UUID) -> URL {
        root.appendingPathComponent(batch.uuidString).appendingPathComponent("manifest.json")
    }

    private func schema(_ root: URL, _ batch: UUID) throws -> Int {
        let json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: manifest(root, batch))) as? [String: Any])
        return try #require(json["schemaVersion"] as? Int)
    }

    private func setSchema(_ value: Int, _ root: URL, _ batch: UUID) throws {
        var json = try #require(JSONSerialization.jsonObject(with: Data(contentsOf: manifest(root, batch))) as? [String: Any])
        json["schemaVersion"] = value
        try JSONSerialization.data(withJSONObject: json).write(to: manifest(root, batch), options: .atomic)
    }

    /// Lô đã tồn tại từ trước, đúng như trên đĩa sau khi cập nhật từ bản cũ.
    private func oldBatch() async throws -> (BatchStore, URL, UUID, UUID, PageRecord) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("Schema-" + UUID().uuidString)
        let first = try BatchStore(root: root)
        let batch = try await first.createBatch(name: "giả")
        let made = try await first.commit(pages: [page()], to: .newCaseFromGT(batchID: batch.id))
        try setSchema(1, root, batch.id)
        let store = try BatchStore(root: root)
        let loaded = await store.loadAll()
        #expect(loaded.batches.count == 1 && loaded.damaged.isEmpty, "Lô schema 1 vẫn mở được")
        let record = try #require(made.batch.cases.first?.gtPages.first)
        return (store, root, batch.id, made.caseID, record)
    }

    @Test func newBatchUsesCurrentSchema() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("Schema-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        #expect(try schema(root, batch.id) == Batch.currentSchema)
        #expect(Batch.currentSchema > 1)
    }

    @Test func editingOldBatchWithoutOriginalsKeepsItReadableByOlderVersions() async throws {
        let (store, root, b, c, _) = try await oldBatch()
        _ = try await store.commit(pages: [page()], to: .gt(batchID: b, caseID: c))
        #expect(try schema(root, b) == 1)
    }

    @Test func oldBatchIsRaisedByTheWriteThatAddsAnOriginal() async throws {
        let (store, root, b, c, _) = try await oldBatch()
        _ = try await store.commit(pages: [page(original: try jpeg())], to: .gt(batchID: b, caseID: c))
        #expect(try schema(root, b) == Batch.originalsSchema)
    }

    @Test func oldBatchIsRaisedByRecrop() async throws {
        let (store, root, b, c, record) = try await oldBatch()
        _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page())
        #expect(try schema(root, b) == Batch.originalsSchema)
    }

    @Test func failedWriteLeavesOldBatchUntouched() async throws {
        let (store, root, b, c, record) = try await oldBatch()
        await store.setFaultInjector { if $0 == "beforeManifest" { throw SmartDocError.storageFull } }
        await #expect(throws: SmartDocError.storageFull) {
            _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page())
        }
        await store.setFaultInjector(nil)
        #expect(try schema(root, b) == 1)
    }

    @Test func undoDoesNotLowerSchema() async throws {
        let (store, root, b, c, record) = try await oldBatch()
        _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page())
        _ = try await store.restoreOriginal(batchID: b, caseID: c, kind: .gt, pageID: record.id)
        #expect(try schema(root, b) == Batch.originalsSchema)
    }

    @Test func refusedBatchIsNotCleaned() async throws {
        // Cùng nhánh code mà bản cũ đi qua khi gặp schema mới hơn nó.
        let (store, root, b, c, record) = try await oldBatch()
        _ = try await store.recropPage(batchID: b, caseID: c, kind: .gt, pageID: record.id, basedOn: record.file, image: page())
        try setSchema(Batch.readableSchema + 1, root, b)
        let pages = root.appendingPathComponent(b.uuidString).appendingPathComponent("pages")
        let stray = pages.appendingPathComponent("khong-trong-manifest.jpg")
        try Data([1]).write(to: stray)
        let before = Set(try FileManager.default.contentsOfDirectory(atPath: pages.path))
        let result = await (try BatchStore(root: root)).loadAll()
        #expect(result.batches.isEmpty && result.damaged.count == 1)
        #expect(Set(try FileManager.default.contentsOfDirectory(atPath: pages.path)) == before)
    }
}

@MainActor @Suite struct DeskCropNoticeTests {
    private func run(_ payload: PagePayload, kind: DocumentKind = .gt, deskView: Bool = false) async throws -> DeskSession {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("DeskCrop-" + UUID().uuidString)
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "giả")
        let session = DeskSession(plan: DeskPlan(batchID: batch.id, first: kind), capture: { Data([1]) },
                                  process: { _ in payload },
                                  save: { try await store.commit(pages: [$0], to: $1) }, abandon: { _ in })
        session.usesDeskView = deskView
        session.shoot()
        await session.finish()
        return session
    }

    private func measured(_ payload: PagePayload, rotation: Int, confident: Bool) -> PagePayload {
        var page = payload
        page.orientation = OrientationMeasure(rotation: rotation, strength: confident ? 40 : 3, share: confident ? 1 : 0.5,
                                              isConfident: confident)
        page.rotation = rotation
        return page
    }

    private let bytes = Data([0xff, 0xd8, 0xff, 0xd9])

    @Test func wholePhotoSaysWhyStraightAway() async throws {
        let session = try await run(PagePayload(jpeg: bytes, width: 1920, height: 1440, crop: .keptWhole(.noEdges)))
        #expect(session.notice == "Đã lưu trang 1 của GT. Giữ toàn ảnh: không thấy rõ mép giấy.")
        #expect(session.lastCrop == .keptWhole(.noEdges))
    }

    @Test func offSaysItIsOff() async throws {
        let session = try await run(PagePayload(jpeg: bytes, width: 1920, height: 1440, crop: .keptWhole(.off)))
        #expect(session.notice?.contains("Cắt theo giấy đang tắt") == true)
    }

    @Test func goodCropIsConfirmed() async throws {
        let session = try await run(PagePayload(jpeg: bytes, width: 900, height: 1400, crop: .cropped))
        #expect(session.notice == "Đã lưu trang 1 của GT.")
    }

    @Test func smallCropWarnsAboutSharpness() async throws {
        let session = try await run(PagePayload(jpeg: bytes, width: 500, height: 800, crop: .cropped))
        #expect(session.notice == "Đã lưu trang 1 của GT. Còn 0,4 MP, nên đưa iPhone gần giấy hơn.")
    }

    @Test func deskViewAdviceMovesThePaperNotThePhone() async throws {
        let session = try await run(PagePayload(jpeg: bytes, width: 500, height: 800, crop: .cropped), deskView: true)
        #expect(session.notice == "Đã lưu trang 1 của GT. Còn 0,4 MP, nên đặt giấy gần iPhone hơn.")
        #expect(DeskSession.closerAdvice(deskView: true, sentence: false) == "đặt giấy gần iPhone hơn")
        #expect(DeskSession.closerAdvice(deskView: false, sentence: true) == "Nên đưa iPhone gần giấy hơn.")
    }

    @Test func automaticTurnIsAnnounced() async throws {
        let page = PagePayload(jpeg: bytes, width: 900, height: 1400, crop: .cropped)
        let turned = try await run(measured(page, rotation: 90, confident: true))
        #expect(turned.notice == "Đã lưu trang 1 của GT.", "xoay được là việc bình thường, không nói")
        let upright = try await run(measured(page, rotation: 0, confident: true))
        #expect(upright.notice == "Đã lưu trang 1 của GT.")
        let unreadable = try await run(measured(page, rotation: 0, confident: false))
        #expect(unreadable.notice == "Đã lưu trang 1 của GT. Chưa đọc được chữ để tự xoay.")
    }
}

/// Thẻ căn cước qua Desk View chỉ còn chừng 0,2 MP: mất thêm chi tiết vì nén là mất thật, nên trang nhỏ lưu ở mức cao hơn.
@Suite struct SmallPageQualityTests {
    private func blank(_ width: Int, _ height: Int) throws -> CGImage {
        let ctx = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                         space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        ctx.setFillColor(CGColor(red: 0.9, green: 0.9, blue: 0.9, alpha: 1))
        ctx.fill(CGRect(x: 0, y: 0, width: width, height: height))
        return try #require(ctx.makeImage())
    }

    @Test func cardSizedPagesAreSavedAtHigherQualityThanFullSheets() throws {
        #expect(ScanImport.jpegQuality(for: try blank(526, 333)) == ScanImport.smallPageJpegQuality)
        #expect(ScanImport.jpegQuality(for: try blank(999, 1000)) == ScanImport.smallPageJpegQuality)
        #expect(ScanImport.jpegQuality(for: try blank(1000, 1000)) == 0.88)
        #expect(ScanImport.jpegQuality(for: try blank(1746, 1309)) == 0.88)
    }

    @Test func smallCardKeepsMoreDetailInItsFile() throws {
        let card = FakeDesk.image(cards: [.init(center: CGPoint(x: 260, y: 165), area: 0.5)], width: 520, height: 330)
        let page = try ScanImport.payload(fromImage: try #require(NSBitmapImageRep(cgImage: card).representation(using: .jpeg, properties: [.compressionFactor: 0.95])), crop: false)
        let data = NSMutableData()
        let dest = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(dest, card, [kCGImageDestinationLossyCompressionQuality: 0.88] as CFDictionary)
        #expect(CGImageDestinationFinalize(dest))
        #expect(page.data.count > data.count, "Trang nhỏ phải nặng hơn bản nén 0,88 của cùng ảnh")
    }
}


/// Edge Drawing + EDLines: mép thẻ ra đoạn thẳng dài, ảnh phẳng hay nhiễu không ra đoạn nào, và mép giấy nhạt mà màu
/// không thấy vẫn được đoạn thẳng tựa vào.
@Suite struct EdgeDrawingTests {
    private func truth(_ card: FakeDesk.Card = .init(), width: Int = 1920, height: Int = 1440) -> CropQuad {
        let long = (card.area * Double(width * height) * 1.586).squareRoot(), short = long / 1.586
        let x0 = (card.center.x - short / 2) / CGFloat(width), x1 = (card.center.x + short / 2) / CGFloat(width)
        let y0 = (card.center.y - long / 2) / CGFloat(height), y1 = (card.center.y + long / 2) / CGFloat(height)
        return CropQuad(topLeft: CGPoint(x: x0, y: y1), topRight: CGPoint(x: x1, y: y1),
                        bottomRight: CGPoint(x: x1, y: y0), bottomLeft: CGPoint(x: x0, y: y0))
    }

    private func noise(width: Int, height: Int) throws -> CGImage {
        var random = SeededGenerator(seed: 11)
        var bytes = [UInt8](repeating: 0, count: width * height)
        for i in bytes.indices { bytes[i] = UInt8.random(in: 60...200, using: &random) }
        let image: CGImage? = bytes.withUnsafeMutableBytes { raw in
            CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width,
                      space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue)?.makeImage()
        }
        return try #require(image)
    }

    @Test func cardSidesComeOutAsLongAxisAlignedSegments() throws {
        let image = FakeDesk.image(grain: false, cards: [.init()])
        let lines = try #require(EdgeDrawing.segments(in: image))
        let long = lines.segments.filter { $0.length >= 0.2 * CGFloat(lines.height) }
        #expect(long.count >= 4, "\(lines.segments.count) đoạn, \(long.count) đoạn dài")
        for segment in long {
            let d = segment.direction
            #expect(min(abs(d.x), abs(d.y)) < 0.02, "đoạn lệch trục: \(d)")
        }
        let support = DocumentCrop.lineSupport(of: truth(), lines: lines)
        #expect(support.allSatisfy { ($0 ?? 0) >= 0.7 }, "\(support)")
    }

    @Test func flatAndNoisyImagesGiveNoValidatedSegments() throws {
        let flat = FakeDesk.image(desk: (0.5, 0.5, 0.5), grain: false, cards: [], width: 800, height: 600)
        #expect(try #require(EdgeDrawing.segments(in: flat)).segments.isEmpty)
        let noisy = try #require(EdgeDrawing.segments(in: try noise(width: 640, height: 480)))
        #expect(noisy.segments.count <= 3, "\(noisy.segments.count) đoạn trên ảnh nhiễu")
    }

    /// Tờ giấy trơn (không viền, không chữ) sáng hơn bàn 6 mức xám: dưới ngưỡng 0,03 (7,65 mức) của phép đo màu.
    private func plainSheet(_ card: FakeDesk.Card, desk: CGFloat, paper: CGFloat, width: Int = 1920, height: Int = 1440) throws -> CGImage {
        let c = try #require(CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue))
        c.setFillColor(red: desk, green: desk, blue: desk, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        let long = (card.area * Double(width * height) * 1.586).squareRoot(), short = long / 1.586
        c.setFillColor(red: paper, green: paper, blue: paper, alpha: 1)
        c.addPath(CGPath(roundedRect: CGRect(x: card.center.x - short / 2, y: card.center.y - long / 2, width: short, height: long),
                         cornerWidth: 26, cornerHeight: 26, transform: nil))
        c.fillPath()
        return try #require(c.makeImage())
    }

    @Test func faintSheetOnWhiteDeskIsSupportedByLinesWhereColourFails() throws {
        let card = FakeDesk.Card()
        let image = try plainSheet(card, desk: 0.9, paper: 0.925)
        let map = try #require(ColorMap(image, maxEdge: 640))
        let quad = truth(card)
        #expect(!DocumentCrop.corroborated(quad, by: quad, in: map), "màu không được thấy mép này")
        let lines = try #require(EdgeDrawing.segments(in: image))
        let support = DocumentCrop.lineSupport(of: quad, lines: lines)
        #expect(support.allSatisfy { ($0 ?? 0) >= DocumentCrop.lineSupportShare }, "\(support)")
        #expect(DocumentCrop.corroborated(quad, by: quad, in: map, lines: lines))

        let nudged = quad.expanded(by: 0.012)
        #expect(EdgeRefiner.refine(nudged, in: image) == nil, "màu không được nắn mép này")
        let refined = try #require(EdgeRefiner.refine(nudged, in: image, lines: lines))
        for (got, want) in zip(refined.corners, quad.corners) {
            #expect(abs(got.x - want.x) < 0.005 && abs(got.y - want.y) < 0.005, "\(got) so với \(want)")
        }
    }

    @Test func binomialTailIsSane() {
        #expect(EdgeDrawing.logBinomialTail(n: 10, k: 0, p: 0.125) == 0)
        #expect(abs(EdgeDrawing.logBinomialTail(n: 1, k: 1, p: 0.125) - log10(0.125)) < 1e-9)
        #expect(EdgeDrawing.logBinomialTail(n: 40, k: 40, p: 0.125) < EdgeDrawing.logBinomialTail(n: 40, k: 20, p: 0.125))
        #expect(EdgeDrawing.minimumLength(width: 1000, height: 750) == 13)
    }
}
