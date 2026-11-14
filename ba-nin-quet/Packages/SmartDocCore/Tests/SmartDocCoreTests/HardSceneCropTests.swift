import CoreGraphics
import CoreText
import Foundation
import ImageIO
@testable import SmartDocCore
import Testing
import UniformTypeIdentifiers
import Vision

/// Cảnh khó dựng bằng mã cho bộ cắt: thẻ trên khăn hoa văn, ảnh thẻ đã cắt sẵn, mép bàn, nhiều vật, giấy tờ trên màn hình
/// điện thoại. Mọi chữ, số là hư cấu; không có ảnh hay định danh thật.
enum HardScene {
    static let space = CGColorSpace(name: CGColorSpace.sRGB)!

    static func canvas(_ width: Int, _ height: Int, _ fill: (CGFloat, CGFloat, CGFloat)) -> CGContext {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: space,
                          bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: fill.0, green: fill.1, blue: fill.2, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        return c
    }

    static func write(_ text: String, at point: CGPoint, size: CGFloat, ink: (CGFloat, CGFloat, CGFloat) = (0.1, 0.1, 0.14),
                      bold: Bool = true, on c: CGContext) {
        let font = CTFontCreateWithName((bold ? "Helvetica-Bold" : "Helvetica") as CFString, size, nil)
        let attributes: [NSAttributedString.Key: Any] = [
            NSAttributedString.Key(kCTFontAttributeName as String): font,
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(red: ink.0, green: ink.1, blue: ink.2, alpha: 1),
        ]
        c.textPosition = point
        CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attributes)), c)
    }

    // MARK: Giấy tờ

    /// Mặt trước thẻ khổ ID-1 (1712 × 1080): nền xanh nhạt có hoa văn chìm, tiêu đề đỏ, ô ảnh xám, các dòng chữ.
    static func cardFront() -> CGImage {
        let w = 1712, h = 1080
        let c = canvas(w, h, (0.84, 0.92, 0.9))
        c.setStrokeColor(red: 0.72, green: 0.85, blue: 0.84, alpha: 1)
        c.setLineWidth(3)
        for r in stride(from: 80, to: 700, by: 46) {
            c.strokeEllipse(in: CGRect(x: 1150 - r, y: 420 - r, width: 2 * r, height: 2 * r))
        }
        c.setFillColor(red: 0.85, green: 0.2, blue: 0.15, alpha: 1)
        c.fillEllipse(in: CGRect(x: 70, y: 820, width: 170, height: 170))
        write("CONG HOA MAU THU NGHIEM", at: CGPoint(x: 330, y: 960), size: 46, on: c)
        write("THE CAN CUOC MAU", at: CGPoint(x: 330, y: 860), size: 72, ink: (0.8, 0.12, 0.1), on: c)
        c.setFillColor(red: 0.55, green: 0.57, blue: 0.6, alpha: 1)
        c.fill(CGRect(x: 80, y: 190, width: 380, height: 500))
        c.setFillColor(red: 0.85, green: 0.72, blue: 0.62, alpha: 1)
        c.fillEllipse(in: CGRect(x: 170, y: 380, width: 200, height: 240))
        let lines = ["So: 000123456789", "Ho va ten: NGUYEN VAN MAU", "Ngay sinh: 01/01/1970   Gioi tinh: Nam",
                     "Que quan: Xa Thu Nghiem, Tinh Mau", "Noi thuong tru: Thon Mot, Xa Thu"]
        for (i, line) in lines.enumerated() {
            write(line, at: CGPoint(x: 520, y: 700 - CGFloat(i) * 105), size: i == 0 ? 58 : 46, on: c)
        }
        c.setFillColor(gray: 0.1, alpha: 1)
        qr(in: CGRect(x: 1430, y: 800, width: 210, height: 210), on: c)
        return c.makeImage()!
    }

    /// Mặt sau thẻ: chip vàng, hai ô vân tay có viền, ba dòng mã máy đọc.
    static func cardBack() -> CGImage {
        let w = 1712, h = 1080
        let c = canvas(w, h, (0.88, 0.93, 0.9))
        write("Dac diem nhan dang: not ruoi mau", at: CGPoint(x: 70, y: 960), size: 40, on: c)
        write("Ngay cap 01/01/2021  CUC MAU THU", at: CGPoint(x: 70, y: 890), size: 40, on: c)
        c.setFillColor(red: 0.85, green: 0.7, blue: 0.3, alpha: 1)
        c.addPath(CGPath(roundedRect: CGRect(x: 110, y: 520, width: 230, height: 190), cornerWidth: 26, cornerHeight: 26, transform: nil))
        c.fillPath()
        c.setStrokeColor(red: 0.8, green: 0.1, blue: 0.1, alpha: 1)
        c.setLineWidth(10)
        c.strokeEllipse(in: CGRect(x: 420, y: 480, width: 260, height: 260))
        for box in [CGRect(x: 960, y: 480, width: 330, height: 470), CGRect(x: 1320, y: 480, width: 330, height: 470)] {
            c.setFillColor(gray: 0.97, alpha: 1)
            c.fill(box)
            fingerprint(in: box.insetBy(dx: 30, dy: 30), on: c)
            c.setStrokeColor(gray: 0.25, alpha: 1)
            c.setLineWidth(4)
            c.stroke(box)
        }
        let mrz = ["IDVNM0000000000000000000000<<0", "7001019M3001017VNM<<<<<<<<<<<4", "NGUYEN<<VAN<MAU<<<<<<<<<<<<<<<"]
        for (i, line) in mrz.enumerated() {
            write(line, at: CGPoint(x: 70, y: 320 - CGFloat(i) * 110), size: 70, bold: false, on: c)
        }
        return c.makeImage()!
    }

    /// Trang giấy khổ A4 (1240 × 1754) có tiêu đề và các dòng chữ.
    static func page() -> CGImage {
        let w = 1240, h = 1754
        let c = canvas(w, h, (0.97, 0.96, 0.94))
        write("GIAY TO MAU THU NGHIEM", at: CGPoint(x: 230, y: 1580), size: 56, on: c)
        for row in 0..<13 {
            write("Dong noi dung mau so \(row + 1) cua trang giay", at: CGPoint(x: 110, y: 1430 - CGFloat(row) * 100), size: 40, on: c)
        }
        c.setStrokeColor(red: 0.8, green: 0.1, blue: 0.1, alpha: 1)
        c.setLineWidth(8)
        c.strokeEllipse(in: CGRect(x: 820, y: 80, width: 260, height: 260))
        return c.makeImage()!
    }

    static func fingerprint(in rect: CGRect, on c: CGContext) {
        c.setStrokeColor(gray: 0.15, alpha: 1)
        c.setLineWidth(5)
        let centre = CGPoint(x: rect.midX, y: rect.midY)
        for k in 1...16 {
            let rx = CGFloat(k) * rect.width / 34, ry = CGFloat(k) * rect.height / 34
            c.strokeEllipse(in: CGRect(x: centre.x - rx, y: centre.y - ry, width: 2 * rx, height: 2 * ry))
        }
    }

    static func qr(in rect: CGRect, on c: CGContext) {
        var random = Seeded(seed: 3)
        let n = 21, cell = rect.width / CGFloat(n)
        for y in 0..<n {
            for x in 0..<n where Bool.random(using: &random) || (x < 7 && y < 7) || (x > 13 && y < 7) || (x < 7 && y > 13) {
                c.fill(CGRect(x: rect.minX + CGFloat(x) * cell, y: rect.minY + CGFloat(y) * cell, width: cell, height: cell))
            }
        }
    }

    // MARK: Nền

    /// Khăn đỏ dệt hoa văn chìm: các vòng xoắn và cánh hoa đỏ đậm hơn nền, có vệt sáng của vải.
    static func damask(_ width: Int, _ height: Int, seed: UInt64 = 21) -> CGContext {
        let c = canvas(width, height, (0.62, 0.06, 0.14))
        var random = Seeded(seed: seed)
        for _ in 0..<(width * height / 40000) {
            let x = CGFloat.random(in: 0..<CGFloat(width), using: &random), y = CGFloat.random(in: 0..<CGFloat(height), using: &random)
            let r = CGFloat.random(in: 60..<220, using: &random)
            let tone = CGFloat.random(in: -0.1...0.08, using: &random)
            c.setStrokeColor(red: 0.62 + tone, green: 0.06 + tone * 0.3, blue: 0.14 + tone * 0.4, alpha: 1)
            c.setLineWidth(CGFloat.random(in: 10..<34, using: &random))
            c.addArc(center: CGPoint(x: x, y: y), radius: r, startAngle: CGFloat.random(in: 0..<6.28, using: &random),
                     endAngle: CGFloat.random(in: 0..<6.28, using: &random), clockwise: Bool.random(using: &random))
            c.strokePath()
            c.setFillColor(red: 0.62 + tone, green: 0.06 + tone * 0.3, blue: 0.14 + tone * 0.4, alpha: 1)
            c.fillEllipse(in: CGRect(x: x + r * 0.6, y: y - r * 0.2, width: r * 0.5, height: r * 0.22))
        }
        return c
    }

    /// Mặt bàn gỗ (vân dọc) phía trên `edge`, sàn tối phía dưới: mép bàn chạy ngang khung, hơi xiên.
    static func tableEdge(_ width: Int, _ height: Int, edge: CGFloat, slope: CGFloat = 0.03) -> CGContext {
        let c = canvas(width, height, (0.22, 0.2, 0.2))
        c.saveGState()
        c.beginPath()
        c.move(to: CGPoint(x: 0, y: edge))
        c.addLine(to: CGPoint(x: CGFloat(width), y: edge + slope * CGFloat(width)))
        c.addLine(to: CGPoint(x: CGFloat(width), y: CGFloat(height)))
        c.addLine(to: CGPoint(x: 0, y: CGFloat(height)))
        c.closePath()
        c.clip()
        c.setFillColor(red: 0.45, green: 0.25, blue: 0.13, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        var random = Seeded(seed: 9)
        for _ in 0..<900 {
            let d = CGFloat.random(in: -0.06...0.06, using: &random)
            c.setFillColor(red: 0.45 + d, green: 0.25 + d * 0.7, blue: 0.13 + d * 0.5, alpha: 1)
            c.fill(CGRect(x: CGFloat.random(in: 0..<CGFloat(width), using: &random), y: CGFloat.random(in: 0..<CGFloat(height), using: &random),
                          width: CGFloat.random(in: 2..<6, using: &random), height: CGFloat.random(in: 80..<600, using: &random)))
        }
        c.restoreGState()
        // Cạnh bàn: một dải sáng mỏng ở mép.
        c.setStrokeColor(red: 0.62, green: 0.4, blue: 0.25, alpha: 1)
        c.setLineWidth(10)
        c.move(to: CGPoint(x: 0, y: edge))
        c.addLine(to: CGPoint(x: CGFloat(width), y: edge + slope * CGFloat(width)))
        c.strokePath()
        return c
    }

    /// Đặt `item` rộng `width` pixel, tâm `center`, xoay `angle` độ.
    @discardableResult
    static func place(_ item: CGImage, center: CGPoint, width: CGFloat, angle: CGFloat = 0, corner: CGFloat = 0, on c: CGContext) -> [CGPoint] {
        let height = width * CGFloat(item.height) / CGFloat(item.width)
        let turn = CGAffineTransform(translationX: center.x, y: center.y).rotated(by: angle * .pi / 180)
        defer { c.restoreGState() }
        c.saveGState()
        c.translateBy(x: center.x, y: center.y)
        c.rotate(by: angle * .pi / 180)
        let rect = CGRect(x: -width / 2, y: -height / 2, width: width, height: height)
        if corner > 0 {
            c.addPath(CGPath(roundedRect: rect, cornerWidth: corner, cornerHeight: corner, transform: nil))
            c.clip()
        }
        c.draw(item, in: rect)
        return [CGPoint(x: rect.minX, y: rect.maxY), CGPoint(x: rect.maxX, y: rect.maxY), CGPoint(x: rect.maxX, y: rect.minY),
                CGPoint(x: rect.minX, y: rect.minY)].map { $0.applying(turn) }
    }

    /// Điện thoại nằm trên bàn: thân sẫm bo góc lớn, màn hình `screen` (sáng hay tối) có thanh trạng thái và thanh tiêu đề
    /// của app, và `item` hiện ở giữa màn hình rộng `share` phần bề ngang màn hình.
    @discardableResult
    static func phone(center: CGPoint, height: CGFloat, angle: CGFloat, screen: (CGFloat, CGFloat, CGFloat), item: CGImage,
                      share: CGFloat, on c: CGContext) -> [CGPoint] {
        let width = height * 0.49
        let turn = CGAffineTransform(translationX: center.x, y: center.y).rotated(by: angle * .pi / 180)
        c.saveGState()
        c.translateBy(x: center.x, y: center.y)
        c.rotate(by: angle * .pi / 180)
        let body = CGRect(x: -width / 2, y: -height / 2, width: width, height: height)
        c.setFillColor(red: 0.07, green: 0.07, blue: 0.09, alpha: 1)
        c.addPath(CGPath(roundedRect: body, cornerWidth: width * 0.16, cornerHeight: width * 0.16, transform: nil))
        c.fillPath()
        let glass = body.insetBy(dx: width * 0.04, dy: width * 0.04)
        c.setFillColor(red: screen.0, green: screen.1, blue: screen.2, alpha: 1)
        c.addPath(CGPath(roundedRect: glass, cornerWidth: width * 0.12, cornerHeight: width * 0.12, transform: nil))
        c.fillPath()
        let ink: (CGFloat, CGFloat, CGFloat) = screen.0 > 0.5 ? (0.05, 0.05, 0.05) : (0.95, 0.95, 0.95)
        let size = glass.width * 0.06
        write("Mang 4G", at: CGPoint(x: glass.minX + glass.width * 0.1, y: glass.maxY - size * 1.8), size: size, ink: ink, on: c)
        write("15:03", at: CGPoint(x: glass.midX - size * 1.3, y: glass.maxY - size * 1.8), size: size, ink: ink, on: c)
        write("85%", at: CGPoint(x: glass.maxX - glass.width * 0.22, y: glass.maxY - size * 1.8), size: size, ink: ink, on: c)
        write("< Anh cua ban", at: CGPoint(x: glass.minX + glass.width * 0.06, y: glass.maxY - size * 4), size: size * 1.3, ink: ink, on: c)
        write("2 phut truoc", at: CGPoint(x: glass.minX + glass.width * 0.06, y: glass.maxY - size * 5.4), size: size, ink: ink, on: c)
        let itemWidth = glass.width * share
        let itemHeight = itemWidth * CGFloat(item.height) / CGFloat(item.width)
        let shown = CGRect(x: glass.midX - itemWidth / 2, y: glass.midY - itemHeight / 2 - glass.height * 0.03, width: itemWidth, height: itemHeight)
        c.draw(item, in: shown)
        c.restoreGState()
        return [CGPoint(x: shown.minX, y: shown.maxY), CGPoint(x: shown.maxX, y: shown.maxY), CGPoint(x: shown.maxX, y: shown.minY),
                CGPoint(x: shown.minX, y: shown.minY)].map { $0.applying(turn) }
    }

    /// Đồ trên bàn phía người ngồi đối diện, như ảnh GCN chụp ở mép bàn ngày 14/11/2026: sổ đỏ bìa có chữ vàng lớn, xấp
    /// giấy hồng có chữ, bàn tay. `inside`: nằm trọn trong khung thay vì bị mép trên của khung cắt.
    static func clutter(inside: Bool, on c: CGContext) {
        let top: CGFloat = inside ? 3250 : 3300
        c.saveGState()
        c.translateBy(x: 760, y: inside ? 3420 : top + 560)
        c.rotate(by: -0.06)
        c.setFillColor(red: 0.78, green: 0.08, blue: 0.1, alpha: 1)
        c.fill(CGRect(x: -700, y: -480, width: 1400, height: 960))
        write("GIAY CHUNG NHAN", at: CGPoint(x: -520, y: -80), size: 120, ink: (0.95, 0.8, 0.3), on: c)
        write("QUYEN SU DUNG DAT", at: CGPoint(x: -560, y: -260), size: 104, ink: (0.95, 0.8, 0.3), on: c)
        c.restoreGState()
        let pink = canvas(1240, 1754, (0.96, 0.82, 0.86))
        for row in 0..<14 { write("Dong chu cua to giay hong so \(row + 1)", at: CGPoint(x: 100, y: 1550 - CGFloat(row) * 105), size: 44, on: pink) }
        place(pink.makeImage()!, center: CGPoint(x: 2300, y: inside ? 3200 : top + 900), width: inside ? 1100 : 1300, angle: inside ? 86 : -4, on: c)
        c.setFillColor(red: 0.85, green: 0.65, blue: 0.5, alpha: 1)
        c.fillEllipse(in: CGRect(x: 1350, y: inside ? 3250 : top + 300, width: 380, height: 600))
    }

    /// Đùi người ngồi chụp ở mép dưới khung.
    static func lap(on c: CGContext) {
        c.setFillColor(red: 0.86, green: 0.82, blue: 0.7, alpha: 1)
        c.fillEllipse(in: CGRect(x: 200, y: -500, width: 1300, height: 1500))
        c.fillEllipse(in: CGRect(x: 1500, y: -500, width: 1300, height: 1500))
    }

    /// Bóng đổ của giấy tờ trên bàn, như ảnh chụp dưới đèn.
    static func shadow(on c: CGContext) {
        c.setShadow(offset: CGSize(width: 10, height: -14), blur: 24, color: CGColor(gray: 0, alpha: 0.6))
    }

    /// Cây bút: thân dài sẫm màu, đầu bạc.
    static func pen(from a: CGPoint, to b: CGPoint, on c: CGContext) {
        c.setStrokeColor(red: 0.1, green: 0.15, blue: 0.45, alpha: 1)
        c.setLineWidth(42)
        c.setLineCap(.round)
        c.move(to: a)
        c.addLine(to: b)
        c.strokePath()
        c.setStrokeColor(gray: 0.8, alpha: 1)
        c.setLineWidth(20)
        c.move(to: b)
        c.addLine(to: CGPoint(x: b.x + (b.x - a.x) * 0.08, y: b.y + (b.y - a.y) * 0.08))
        c.strokePath()
    }

    /// Ảnh thẻ đã cắt sẵn (như ảnh gửi qua Zalo, nhập từ Album): thẻ kín khung, góc bo lộ chút nền, cạnh dài `long` pixel.
    static func precut(_ card: CGImage, long: Int, portrait: Bool) -> CGImage {
        let w = long, h = Int((CGFloat(long) / 1.585).rounded())
        let c = canvas(w, h, (0.2, 0.15, 0.12))
        place(card, center: CGPoint(x: CGFloat(w) / 2, y: CGFloat(h) / 2), width: CGFloat(w), corner: CGFloat(w) * 0.035, on: c)
        let image = c.makeImage()!
        guard portrait else { return image }
        let turned = canvas(h, w, (0, 0, 0))
        turned.translateBy(x: CGFloat(h), y: 0)
        turned.rotate(by: .pi / 2)
        turned.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        return turned.makeImage()!
    }

    /// Qua JPEG như ảnh chụp rồi phân tích.
    static func analyze(_ image: CGImage) throws -> (image: CGImage, analysis: CropAnalysis) {
        let decoded = try #require(ImageTools.decode(FakeDesk.jpeg(image), maxEdge: ScanImport.phoneDecodeEdge))
        return (decoded, DocumentCrop.analyze(decoded))
    }

    /// Mỗi góc của `quad` nằm gần một góc của giấy tờ đã vẽ (pixel, gốc dưới trái), trong `tolerance` phần cạnh ngắn của nó.
    static func matches(_ quad: CropQuad?, _ corners: [CGPoint], in image: CGImage, tolerance: CGFloat = 0.04) -> Bool {
        guard let quad else { return false }
        let w = CGFloat(image.width), h = CGFloat(image.height)
        let short = (0..<4).map { hypot(corners[$0].x - corners[($0 + 1) % 4].x, corners[$0].y - corners[($0 + 1) % 4].y) }.min()!
        return quad.corners.allSatisfy { p in
            corners.contains { hypot(p.x * w - $0.x, p.y * h - $0.y) <= tolerance * short }
        }
    }

    struct Seeded: RandomNumberGenerator {
        var state: UInt64
        init(seed: UInt64) { state = seed }
        mutating func next() -> UInt64 {
            state = state &* 6364136223846793005 &+ 1442695040888963407
            var x = state
            x ^= x >> 33
            return x &* 0xff51afd7ed558ccd
        }
    }
}

/// Ca khó gặp trên ảnh thật (14/11/2026), dựng lại bằng mã: không bao giờ cắt theo ô con của ảnh thẻ đã cắt sẵn, theo thân
/// điện thoại hay theo vật khác; thẻ trên khăn hoa văn và giấy tờ sát mép bàn vẫn cắt đúng mép.
@Suite(.serialized) struct HardSceneCropTests {
    private static let front = HardScene.cardFront(), back = HardScene.cardBack(), page = HardScene.page()

    // MARK: Ảnh thẻ đã cắt sẵn

    /// Ảnh căn cước đã cắt sát thẻ: các hình chữ nhật rõ nhất là ô ảnh, ô vân tay, mã QR của chính tấm thẻ. Trước đây ảnh
    /// dọc hay ảnh nhỏ bị cắt theo ô ảnh, ảnh ngang thì gợi ý Cắt lại theo ô vân tay (0CB33EB2, C2A70082…).
    @Test(arguments: [(true, false, 2200), (true, true, 2200), (true, true, 372), (false, false, 2200), (false, true, 2200), (false, true, 372)])
    func precutCardIsNeverCutToAnInnerBox(_ isFront: Bool, _ portrait: Bool, _ long: Int) throws {
        let (_, analysis) = try HardScene.analyze(HardScene.precut(isFront ? Self.front : Self.back, long: long, portrait: portrait))
        #expect(analysis.quad == nil, "\(isFront ? "mặt trước" : "mặt sau") \(portrait ? "dọc" : "ngang") \(long)")
    }

    /// Bộ nhận tài liệu không thấy tờ giấy nào nằm trên nền: giữ cả khung, không gợi ý ô con. Thấy chữ in (kể cả chữ chạy
    /// dọc khung) thì báo giấy đã kín khung; ảnh nhỏ quá không dò được chữ thì báo không thấy mép như trước.
    @Test(arguments: [(true, false, 2200, CropKeepReason.fillsFrame), (true, true, 2200, .fillsFrame), (false, false, 2200, .fillsFrame),
                      (true, true, 372, .noEdges), (false, true, 372, .noEdges)])
    func precutCardKeepsTheFrameWithoutSuggestion(_ isFront: Bool, _ portrait: Bool, _ long: Int, _ reason: CropKeepReason) throws {
        let (_, analysis) = try HardScene.analyze(HardScene.precut(isFront ? Self.front : Self.back, long: long, portrait: portrait))
        #expect(analysis.reason == reason)
        #expect(analysis.suggestion == nil)
    }

    /// Luật ảnh đã cắt sẵn bỏ qua ảnh có khung camera: độ tin của bộ nhận tài liệu tùy máy, ảnh chụp từ camera không được
    /// mất đường cắt vì nó. Ảnh thẻ cắt sẵn (tỉ lệ thẻ), ảnh màn hình điện thoại thì không phải khung camera.
    @Test func cameraFramesAreNotTakenForPrecutImages() {
        func frame(_ w: Int, _ h: Int) -> Bool { DocumentCrop.hasCameraFrame(HardScene.canvas(w, h, (0.5, 0.5, 0.5)).makeImage()!) }
        #expect(frame(3024, 4032) && frame(4032, 3024) && frame(1440, 1920) && frame(1920, 1080))
        #expect(!frame(2200, 1388) && !frame(1388, 2200) && !frame(1170, 2532) && !frame(1280, 896))
    }

    /// Mặt bàn trống, khăn trống: bộ nhận tài liệu cũng không thấy gì, nhưng không có chữ in nên không phải giấy kín khung.
    @Test func emptyClothIsNotADocumentFillingTheFrame() throws {
        let (_, analysis) = try HardScene.analyze(HardScene.damask(3024, 4032).makeImage()!)
        #expect(analysis.quad == nil)
        #expect(analysis.reason != .fillsFrame)
    }

    // MARK: Khăn hoa văn, mép bàn

    private static func cloth(_ item: CGImage, seed: UInt64, center: CGPoint, width: CGFloat, angle: CGFloat, corner: CGFloat) -> (CGImage, [CGPoint]) {
        let c = HardScene.damask(3024, 4032, seed: seed)
        let corners = HardScene.place(item, center: center, width: width, angle: angle, corner: corner, on: c)
        return (c.makeImage()!, corners)
    }

    private static let clothScenes: [(String, () -> (CGImage, [CGPoint]))] = [
        ("thẻ mặt trước", { cloth(front, seed: 21, center: CGPoint(x: 1500, y: 2100), width: 2300, angle: 1.5, corner: 70) }),
        ("thẻ mặt sau", { cloth(back, seed: 5, center: CGPoint(x: 1550, y: 1800), width: 1900, angle: -4, corner: 60) }),
        ("trang giấy", { cloth(page, seed: 8, center: CGPoint(x: 1512, y: 2000), width: 2300, angle: 2, corner: 0) }),
    ]

    /// Thẻ, trang giấy trên khăn đỏ dệt hoa văn chìm: vân khăn không phải chữ ngoài tứ giác.
    @Test(arguments: 0..<3)
    func documentOnPatternedClothIsCut(_ index: Int) throws {
        let (name, make) = Self.clothScenes[index]
        let (image, corners) = make()
        let (decoded, analysis) = try HardScene.analyze(image)
        #expect(HardScene.matches(analysis.quad, corners, in: decoded), "\(name): \(String(describing: analysis.reason))")
    }

    private static func table(edge: CGFloat, slope: CGFloat, _ item: CGImage, center: CGPoint, width: CGFloat, angle: CGFloat, corner: CGFloat) -> (CGImage, [CGPoint]) {
        let c = HardScene.tableEdge(3024, 4032, edge: edge, slope: slope)
        let corners = HardScene.place(item, center: center, width: width, angle: angle, corner: corner, on: c)
        return (c.makeImage()!, corners)
    }

    private static let tableScenes: [(String, () -> (CGImage, [CGPoint]))] = [
        ("thẻ trên bàn, mép bàn phía dưới", { table(edge: 1300, slope: 0.03, front, center: CGPoint(x: 1500, y: 2300), width: 1800, angle: 3, corner: 55) }),
        ("thẻ sát mép bàn", { table(edge: 1300, slope: 0.03, back, center: CGPoint(x: 1500, y: 1900), width: 1800, angle: -2, corner: 55) }),
        ("thẻ chờm qua mép bàn", { table(edge: 1700, slope: 0.03, front, center: CGPoint(x: 1500, y: 1750), width: 1800, angle: 2, corner: 55) }),
        ("trang giấy trên bàn", { table(edge: 1100, slope: -0.02, page, center: CGPoint(x: 1512, y: 2250), width: 2100, angle: 1, corner: 0) }),
        ("trang giấy chờm qua mép bàn", { table(edge: 1500, slope: -0.02, page, center: CGPoint(x: 1512, y: 2000), width: 2000, angle: 1, corner: 0) }),
    ]

    /// Mép bàn (gỗ trên, sàn tối dưới) chạy ngang khung, kể cả cắt ngang giấy tờ: cắt theo giấy tờ, không theo mép bàn.
    @Test(arguments: 0..<5)
    func documentAtTheTableEdgeIsCutToItsOwnEdges(_ index: Int) throws {
        let (name, make) = Self.tableScenes[index]
        let (image, corners) = make()
        let (decoded, analysis) = try HardScene.analyze(image)
        #expect(HardScene.matches(analysis.quad, corners, in: decoded), "\(name): \(String(describing: analysis.reason))")
    }

    // MARK: Nhiều vật

    /// Hai thẻ cùng cỡ, thẻ cạnh trang giấy: không cắt theo vật nào; gợi ý Cắt lại là một trong các giấy tờ.
    @Test func twoDocumentsKeepTheFrame() throws {
        for (name, items) in [("hai thẻ", [(Self.front, CGPoint(x: 1500, y: 2900), CGFloat(1600), CGFloat(3)), (Self.back, CGPoint(x: 1500, y: 1100), 1600, -2)]),
                              ("thẻ và trang giấy", [(Self.front, CGPoint(x: 900, y: 1200), 1300, 3), (Self.page, CGPoint(x: 2050, y: 2700), 1300, -2)])] {
            let c = HardScene.tableEdge(3024, 4032, edge: -10, slope: 0)
            let drawn = items.map { HardScene.place($0.0, center: $0.1, width: $0.2, angle: $0.3, corner: $0.0 === Self.page ? 0 : 50, on: c) }
            let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
            #expect(analysis.quad == nil, "\(name)")
            #expect(analysis.reason == .ambiguous, "\(name)")
            #expect(drawn.contains { HardScene.matches(analysis.suggestion, $0, in: decoded) }, "\(name): gợi ý không phải giấy tờ")
        }
    }

    /// Thẻ trên bàn gỗ, phía trên là laptop bị khung cắt có chữ nổi trên nắp (EF20A3D3, F93A9001): chữ đọc được ngoài thẻ
    /// không còn tự giữ cả khung mà để cổng chữ chính xét như mọi ảnh khác; thẻ là vật duy nhất mép rõ nên được cắt.
    @Test func cardBelowALaptopWithALogoIsCut() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: 900, slope: 0)
        c.setFillColor(red: 0.78, green: 0.79, blue: 0.8, alpha: 1)
        c.fill(CGRect(x: -100, y: 3300, width: 3300, height: 900))
        HardScene.write("MOFT", at: CGPoint(x: 1300, y: 3450), size: 120, ink: (0.7, 0.71, 0.72), on: c)
        let card = HardScene.place(Self.front, center: CGPoint(x: 1500, y: 2000), width: 1400, angle: 1, corner: 45, on: c)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(HardScene.matches(analysis.quad, card, in: decoded), "\(String(describing: analysis.reason))")
    }

    /// Trang giấy chờm qua mép bàn, phía trên là xấp giấy khác bị khung cắt, tách khỏi trang bằng dải bàn: cắt đúng trang.
    @Test func pageAtTheTableEdgeBelowOtherPapersIsCut() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: 1300, slope: 0.01)
        HardScene.place(Self.page, center: CGPoint(x: 800, y: 4650), width: 1500, angle: 8, on: c)
        HardScene.place(Self.page, center: CGPoint(x: 2350, y: 4700), width: 1400, angle: -5, on: c)
        let sheet = HardScene.place(Self.page, center: CGPoint(x: 1512, y: 1950), width: 1900, angle: 1, on: c)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(HardScene.matches(analysis.quad, sheet, in: decoded), "\(String(describing: analysis.reason))")
    }

    /// Trang GCN ở mép bàn, sổ đỏ có chữ lớn, xấp giấy hồng và tay người ngồi đối diện bị mép trên của khung cắt (ảnh thật
    /// 14/11/2026): các vật đó lớn nhưng không nằm trọn trong khung, nên chữ trên chúng không giữ cả khung nữa. Mép dưới
    /// của trang nằm song song, cách mép bàn một dải gỗ hẹp: mép cắt phải theo trang, không trượt ra mép bàn.
    @Test func pageAtTheTableEdgeBelowClutterCutByTheFrameIsCut() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: 1150, slope: 0.01)
        HardScene.lap(on: c)
        HardScene.clutter(inside: false, on: c)
        HardScene.shadow(on: c)
        let sheet = HardScene.place(Self.page, center: CGPoint(x: 1512, y: 2230), width: 1800, angle: 91, on: c)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(HardScene.matches(analysis.quad, sheet, in: decoded), "\(String(describing: analysis.reason))")
    }

    /// Cùng các vật đó mà nằm trọn trong khung, xấp giấy hồng cỡ tương đương trang GCN: vẫn có thể là tài liệu thứ hai.
    @Test func clutterLyingWhollyInTheFrameStillKeepsTheFrame() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: 1150, slope: 0.01)
        HardScene.lap(on: c)
        HardScene.shadow(on: c)
        HardScene.clutter(inside: true, on: c)
        HardScene.place(Self.page, center: CGPoint(x: 1512, y: 2000), width: 1700, angle: 91, on: c)
        let (_, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(analysis.quad == nil)
    }

    /// Hai trang tách rời ở mép bàn, cả hai nằm trọn trong khung: giữ cả khung.
    @Test func twoPagesAtTheTableEdgeKeepTheFrame() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: 1150, slope: 0.01)
        HardScene.lap(on: c)
        HardScene.shadow(on: c)
        HardScene.place(Self.page, center: CGPoint(x: 1512, y: 3150), width: 1100, angle: 90, on: c)
        HardScene.place(Self.page, center: CGPoint(x: 1512, y: 1750), width: 1300, angle: 91, on: c)
        let (_, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(analysis.quad == nil)
    }

    /// Thẻ đặt trên bìa sổ đỏ có chữ vàng lớn: bìa sổ là nền chứa thẻ, không phải tài liệu thứ hai.
    @Test func cardLyingOnABookCoverIsCut() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: -10, slope: 0)
        c.saveGState()
        c.translateBy(x: 1900, y: 2500)
        c.rotate(by: 0.12)
        c.setFillColor(red: 0.8, green: 0.1, blue: 0.08, alpha: 1)
        c.fill(CGRect(x: -1500, y: -1700, width: 3000, height: 3600))
        HardScene.write("GIAY CHUNG NHAN", at: CGPoint(x: -1200, y: 1250), size: 170, ink: (0.95, 0.78, 0.3), on: c)
        HardScene.write("QUYEN SU DUNG DAT", at: CGPoint(x: -1300, y: -1400), size: 150, ink: (0.95, 0.78, 0.3), on: c)
        c.restoreGState()
        c.setShadow(offset: CGSize(width: 14, height: -18), blur: 30, color: CGColor(gray: 0, alpha: 0.55))
        let card = HardScene.place(Self.front, center: CGPoint(x: 1550, y: 2050), width: 1700, angle: -3, corner: 55, on: c)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(HardScene.matches(analysis.quad, card, in: decoded), "\(String(describing: analysis.reason))")
    }

    /// Thẻ cạnh điện thoại tắt màn hình và cây bút: không bao giờ cắt theo điện thoại hay bút. Cắt thì phải đúng tấm thẻ;
    /// giữ cả khung thì gợi ý là tấm thẻ.
    @Test func cardBesideAPhoneAndAPenIsTheOnlyCandidate() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: -10, slope: 0)
        let card = HardScene.place(Self.front, center: CGPoint(x: 1300, y: 2200), width: 1500, angle: 4, corner: 50, on: c)
        HardScene.phone(center: CGPoint(x: 2500, y: 3300), height: 1300, angle: 12, screen: (0.03, 0.03, 0.04), item: Self.back, share: 0.0001, on: c)
        HardScene.pen(from: CGPoint(x: 300, y: 600), to: CGPoint(x: 1600, y: 900), on: c)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        if analysis.quad != nil {
            #expect(HardScene.matches(analysis.quad, card, in: decoded))
        } else {
            #expect(HardScene.matches(analysis.suggestion, card, in: decoded))
        }
    }

    // MARK: Giấy tờ trên màn hình điện thoại

    private static func phoneScene(_ item: CGImage, screen: (CGFloat, CGFloat, CGFloat), share: CGFloat, angle: CGFloat) -> (CGImage, [CGPoint]) {
        let c = HardScene.tableEdge(3024, 4032, edge: -10, slope: 0)
        let shown = HardScene.phone(center: CGPoint(x: 1512, y: 2016), height: 3500, angle: angle, screen: screen, item: item, share: share, on: c)
        return (c.makeImage()!, shown)
    }

    private static let phoneScenes: [(String, () -> (CGImage, [CGPoint]))] = [
        ("ảnh thẻ trên màn hình tối", { phoneScene(front, screen: (0.03, 0.03, 0.04), share: 0.9, angle: 2) }),
        ("ảnh thẻ trên màn hình sáng", { phoneScene(front, screen: (0.96, 0.96, 0.97), share: 0.9, angle: 2) }),
        ("ảnh thẻ gần kín bề ngang màn hình", { phoneScene(back, screen: (0.03, 0.03, 0.04), share: 1, angle: -1) }),
        ("ảnh trang giấy thu nhỏ", { phoneScene(page, screen: (0.03, 0.03, 0.04), share: 0.7, angle: 1) }),
    ]

    /// Ảnh thẻ, ảnh trang giấy nằm gọn trên màn hình có thanh trạng thái, tên app: chữ của app nằm trong máy, ngoài giấy tờ,
    /// nên cắt theo giấy tờ trên màn hình (bản trước giữ cả khung).
    @Test(arguments: [0, 1, 3])
    func documentWithinAPhoneScreenIsCut(_ index: Int) throws {
        let (name, make) = Self.phoneScenes[index]
        let (image, shown) = make()
        let (decoded, analysis) = try HardScene.analyze(image)
        #expect(HardScene.matches(analysis.quad, shown, in: decoded), "\(name): \(String(describing: analysis.reason))")
    }

    /// Người dân đưa điện thoại có ảnh giấy tờ: thân máy là vật mép rõ nhất và mọi dòng chữ nằm trong nó. Không bao giờ cắt
    /// theo thân máy hay cả màn hình có thanh trạng thái: cắt thì đúng giấy tờ trên màn hình, giữ cả khung thì gợi ý nó.
    @Test(arguments: 0..<4)
    func documentShownOnAPhoneIsNeverCutToThePhone(_ index: Int) throws {
        let (name, make) = Self.phoneScenes[index]
        let (image, shown) = make()
        let (decoded, analysis) = try HardScene.analyze(image)
        if analysis.quad != nil {
            #expect(HardScene.matches(analysis.quad, shown, in: decoded), "\(name): cắt sai vật")
        } else {
            #expect(analysis.reason == .ambiguous, "\(name)")
            #expect(HardScene.matches(analysis.suggestion, shown, in: decoded), "\(name): gợi ý không phải giấy tờ trên màn hình")
        }
    }

    /// Thẻ nằm trên mặt kính đen: viền tối nằm ngoài tứ giác chứ không trong nó, nên thẻ không bị coi là điện thoại.
    @Test func cardOnBlackGlassIsNotAPhone() throws {
        let c = HardScene.canvas(3024, 4032, (0.04, 0.04, 0.05))
        let card = HardScene.place(Self.back, center: CGPoint(x: 1500, y: 2000), width: 2000, angle: -3, corner: 60, on: c)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        let map = try #require(ColorMap(decoded, maxEdge: 640))
        let w = CGFloat(decoded.width), h = CGFloat(decoded.height)
        let quad = CropQuad(topLeft: CGPoint(x: card[0].x / w, y: card[0].y / h), topRight: CGPoint(x: card[1].x / w, y: card[1].y / h),
                            bottomRight: CGPoint(x: card[2].x / w, y: card[2].y / h), bottomLeft: CGPoint(x: card[3].x / w, y: card[3].y / h))
        #expect(!DeviceScreen.isDevice(quad, in: map))
        #expect(HardScene.matches(analysis.quad, card, in: decoded))
    }

    // MARK: Vision lỗi

    /// Lỗi chỉ ở lần chạy đầu của mỗi request Vision (máy đang tải): lần thử lại cho đúng kết quả như khi không lỗi. Không
    /// thử lại thì bộ nhận hình chữ nhật, bộ nhận tài liệu, mặt nạ vật thể đều trắng và thẻ bị giữ cả khung.
    @Test func aFailedVisionRequestIsRetried() throws {
        final class Seen: @unchecked Sendable {
            private let lock = NSLock()
            private var requests: Set<ObjectIdentifier> = []
            func first(_ request: VNRequest) -> Bool {
                lock.lock()
                defer { lock.unlock() }
                return requests.insert(ObjectIdentifier(request)).inserted
            }
        }
        let (image, corners) = Self.clothScenes[1].1()
        let decoded = try #require(ImageTools.decode(FakeDesk.jpeg(image), maxEdge: ScanImport.phoneDecodeEdge))
        let seen = Seen()
        let analysis = CropVision.$failing.withValue({ seen.first($0) }) { DocumentCrop.analyze(decoded) }
        #expect(HardScene.matches(analysis.quad, corners, in: decoded))
    }

    /// Bộ đọc chữ chính xác lỗi cả khi thử lại (lỗi nạp mô hình e5rt): đọc bằng mức nhanh và cho biết đã đọc bằng mức nhanh.
    /// Cả hai mức đều lỗi thì không có kết quả, để nơi gọi giữ cách xử lý an toàn.
    @Test func accurateRecognitionFailingFallsBackToFast() throws {
        let c = HardScene.canvas(900, 300, (1, 1, 1))
        HardScene.write("DONG CHU MAU 12345", at: CGPoint(x: 40, y: 120), size: 60, on: c)
        let image = c.makeImage()!
        let accurate = try #require(CropVision.reading(image))
        #expect(!accurate.fast && accurate.lines.contains(where: CropVision.isLegible))
        let fast = try #require(CropVision.$failing.withValue({ ($0 as? VNRecognizeTextRequest)?.recognitionLevel == .accurate }) {
            CropVision.reading(image)
        })
        #expect(fast.fast && fast.lines.contains(where: CropVision.isLegible))
        let none = CropVision.$failing.withValue({ $0 is VNRecognizeTextRequest }) { CropVision.reading(image) }
        #expect(none == nil)
    }

    /// Bộ dò vùng chữ và bộ đọc chữ lỗi cả khi thử lại: không biết có chữ ngoài tờ giấy hay không thì vẫn giữ cả khung.
    @Test func textDetectionStillFailingKeepsTheFrame() throws {
        let (image, _) = Self.clothScenes[0].1()
        let decoded = try #require(ImageTools.decode(FakeDesk.jpeg(image), maxEdge: ScanImport.phoneDecodeEdge))
        let analysis = CropVision.$failing.withValue({ $0 is VNDetectTextRectanglesRequest || $0 is VNRecognizeTextRequest }) {
            DocumentCrop.analyze(decoded)
        }
        #expect(analysis.quad == nil)
    }
}
