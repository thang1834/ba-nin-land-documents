import CoreGraphics
import CoreText
import Foundation
import ImageIO
@testable import SmartDocCore
import Testing
import UniformTypeIdentifiers

/// Ảnh chụp bằng camera của app iPhone: thẻ đi đường thẻ (nắn bốn góc, bo góc), tờ giấy đi đúng đường cũ.
/// Mọi chữ, số dưới đây là hư cấu.
@Suite(.serialized) struct PhonePayloadTests {
    private static let rgb = CGColorSpaceCreateDeviceRGB()

    private static func canvas(_ width: Int, _ height: Int) -> CGContext {
        CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0, space: rgb,
                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    }

    private static func line(_ context: CGContext, _ text: String, x: CGFloat, y: CGFloat, points: CGFloat) {
        let font = CTFontCreateWithName("Helvetica-Bold" as CFString, points, nil)
        let string = NSAttributedString(string: text, attributes: [
            .init(kCTFontAttributeName as String): font,
            .init(kCTForegroundColorAttributeName as String): CGColor(gray: 0.1, alpha: 1),
        ])
        context.textPosition = CGPoint(x: x, y: y)
        CTLineDraw(CTLineCreateWithAttributedString(string), context)
    }

    /// Thẻ in màu nhạt có chữ, khung ảnh xám.
    private static func card() -> CGImage {
        let context = canvas(1712, 1080)
        context.setFillColor(CGColor(red: 0.86, green: 0.93, blue: 0.9, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 1712, height: 1080))
        context.setFillColor(CGColor(gray: 0.55, alpha: 1))
        context.fill(CGRect(x: 80, y: 260, width: 380, height: 500))
        line(context, "CAN CUOC MAU THU", x: 560, y: 880, points: 64)
        line(context, "So: 000000000000", x: 560, y: 700, points: 44)
        line(context, "Ho ten: NGUYEN VAN MAU", x: 560, y: 580, points: 44)
        return context.makeImage()!
    }

    /// Tờ giấy trắng khổ gần A4 có chữ.
    private static func paper() -> CGImage {
        let context = canvas(1240, 1754)
        context.setFillColor(CGColor(red: 1, green: 0.98, blue: 0.97, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: 1240, height: 1754))
        for row in 0..<12 { line(context, "Dong chu mau so \(row)", x: 120, y: 1550 - CGFloat(row) * 110, points: 40) }
        return context.makeImage()!
    }

    /// Đặt `item` nghiêng trên nền bàn tối 3024 × 4032, như ảnh chụp, trả JPEG.
    private static func photo(of item: CGImage, scale: CGFloat, angle: CGFloat) -> Data {
        let width = 3024, height = 4032
        let context = canvas(width, height)
        context.setFillColor(CGColor(red: 0.36, green: 0.26, blue: 0.18, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.translateBy(x: CGFloat(width) / 2, y: CGFloat(height) / 2)
        context.rotate(by: angle * .pi / 180)
        let w = CGFloat(item.width) * scale, h = CGFloat(item.height) * scale
        context.draw(item, in: CGRect(x: -w / 2, y: -h / 2, width: w, height: h))
        let data = NSMutableData()
        let destination = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(destination, context.makeImage()!, [kCGImageDestinationLossyCompressionQuality: 0.92] as CFDictionary)
        CGImageDestinationFinalize(destination)
        return data as Data
    }

    private static func decode(_ data: Data) -> CGImage {
        ImageTools.decode(data, maxEdge: 8192)!
    }

    /// Độ sáng một điểm (0…255) của ảnh, gốc trên trái.
    private static func brightness(_ image: CGImage, x: Int, y: Int) -> Int {
        let context = canvas(1, 1)
        context.draw(image, in: CGRect(x: -x, y: -(image.height - 1 - y), width: image.width, height: image.height))
        let pixel = context.data!.assumingMemoryBound(to: UInt8.self)
        return (Int(pixel[0]) + Int(pixel[1]) + Int(pixel[2])) / 3
    }

    @Test func cardIsCutStraightWithRoundedWhiteCorners() throws {
        let data = Self.photo(of: Self.card(), scale: 1.1, angle: 4)
        let page = try ScanImport.phonePayload(fromImage: data)
        #expect(page.crop == .cropped)
        #expect(page.original != nil)
        let aspect = Double(max(page.width, page.height)) / Double(min(page.width, page.height))
        #expect(DocumentKindGuess.cardAspect.contains(aspect))
        let image = Self.decode(page.data)
        // Góc ngoài phần bo là trắng như nền trang, không còn nền bàn tối.
        let corners = [(1, 1), (image.width - 2, 1), (1, image.height - 2), (image.width - 2, image.height - 2)]
        for (x, y) in corners { #expect(Self.brightness(image, x: x, y: y) > 245) }
        // Sát bốn mép thẳng là thẻ (màu nhạt nhưng không trắng tinh), không còn dải nền bàn tối, cũng không bị tô trắng.
        let edges = [(image.width / 2, 1), (image.width / 2, image.height - 2), (1, image.height / 2), (image.width - 2, image.height / 2)]
        for (x, y) in edges {
            let value = Self.brightness(image, x: x, y: y)
            #expect(value < 245)
            #expect(value > 180)
        }
    }

    @Test func paperGoesThroughTheExistingPath() throws {
        let data = Self.photo(of: Self.paper(), scale: 2, angle: -3)
        let phone = try ScanImport.phonePayload(fromImage: data)
        let classic = try ScanImport.payload(fromImage: data)
        #expect(phone.crop == .cropped)
        #expect(phone.width == classic.width)
        #expect(phone.height == classic.height)
        #expect(phone.data == classic.data)
    }

    /// Phiếu kê thửa chụp nằm ngang (chữ quay ngang): trang ra đã cắt hết nền bàn và xoay đứng thẳng vào điểm ảnh, vì AI
    /// đọc phiếu chỉ nhận ảnh, không nhận góc xoay đi kèm.
    @Test func slipPageIsCutAndTurnedUprightInPixels() throws {
        let data = Self.photo(of: Self.paper(), scale: 1.4, angle: 92)
        let page = Self.decode(try ScanImport.phonePage(fromImage: data, enhancement: nil))
        #expect(page.height > page.width)
        let aspect = Double(page.height) / Double(page.width)
        #expect(abs(aspect - 1754.0 / 1240.0) < 0.05)
        // Bốn góc là giấy sáng, không còn nền bàn nâu tối.
        let corners = [(4, 4), (page.width - 5, 4), (4, page.height - 5), (page.width - 5, page.height - 5)]
        for (x, y) in corners { #expect(Self.brightness(page, x: x, y: y) > 200) }
        // Đứng đúng chiều: dòng chữ đầu (ảnh mẫu vẽ ở 9–12 % từ mép trên tờ) có ở dải đó; lộn ngược thì dải đó là nền
        // giấy, vì dòng cuối nằm ở 19–22 %.
        let band = stride(from: 9, through: 12, by: 1).flatMap { percent in
            stride(from: 0, to: page.width, by: 2).map { Self.brightness(page, x: $0, y: page.height * percent / 100) }
        }
        #expect(band.min() ?? 255 < 120)
    }

    @Test func slipPageEnhancementGoesIntoPixels() throws {
        let data = Self.photo(of: Self.paper(), scale: 1.8, angle: -2)
        let plain = try ScanImport.phonePage(fromImage: data, enhancement: nil)
        let clear = try ScanImport.phonePage(fromImage: data, enhancement: PageEnhancement.standard(for: .gcn))
        #expect(plain != clear)
        #expect(Self.decode(plain).width == Self.decode(clear).width)
    }

    @Test func roundedCardKeepsSizeAndPaintsOnlyCorners() throws {
        let image = Self.card()
        let rounded = try #require(ScanImport.roundedCard(image))
        #expect(rounded.width == image.width)
        #expect(rounded.height == image.height)
        #expect(Self.brightness(rounded, x: 0, y: 0) == 255)
        let inside = Self.brightness(rounded, x: image.width / 2, y: image.height / 2)
        let original = Self.brightness(image, x: image.width / 2, y: image.height / 2)
        #expect(abs(inside - original) <= 1)
    }

    // MARK: Tự cắt theo gợi ý

    private static func quad(_ points: [(CGFloat, CGFloat)]) -> CropQuad {
        CropQuad(topLeft: CGPoint(x: points[0].0, y: points[0].1), topRight: CGPoint(x: points[1].0, y: points[1].1),
                 bottomRight: CGPoint(x: points[2].0, y: points[2].1), bottomLeft: CGPoint(x: points[3].0, y: points[3].1))
    }

    private static func kept(_ reason: CropKeepReason, _ suggestion: CropQuad?) -> CropAnalysis {
        CropAnalysis(quad: nil, reason: reason, suggestion: suggestion)
    }

    /// Gợi ý chỉ được dùng để tự cắt trên ảnh khung camera, khi giữ cả khung vì không chắc; giấy kín khung, hình quá méo
    /// hay ảnh đã cắt sẵn (tỉ lệ khác camera) thì không.
    @Test func suggestionIsTrustedOnlyOnCameraFramesWhenUnsure() {
        let camera = HardScene.canvas(3024, 4032, (0.4, 0.3, 0.2)).makeImage()!
        let wide = HardScene.canvas(4032, 3024, (0.4, 0.3, 0.2)).makeImage()!
        let precut = HardScene.canvas(2200, 1388, (0.4, 0.3, 0.2)).makeImage()!
        let sheet = Self.quad([(0.2, 0.8), (0.8, 0.82), (0.82, 0.2), (0.18, 0.22)])
        for reason in [CropKeepReason.ambiguous, .touchesFrame, .weakEdges, .noEdges] {
            #expect(DocumentCrop.trustedSuggestion(Self.kept(reason, sheet), in: camera) == sheet, "\(reason)")
            #expect(DocumentCrop.trustedSuggestion(Self.kept(reason, sheet), in: wide) == sheet, "\(reason)")
        }
        for reason in [CropKeepReason.fillsFrame, .irregular, .off] {
            #expect(DocumentCrop.trustedSuggestion(Self.kept(reason, sheet), in: camera) == nil, "\(reason)")
        }
        #expect(DocumentCrop.trustedSuggestion(Self.kept(.ambiguous, sheet), in: precut) == nil)
        #expect(DocumentCrop.trustedSuggestion(Self.kept(.ambiguous, nil), in: camera) == nil)
        #expect(DocumentCrop.trustedSuggestion(CropAnalysis(quad: sheet, reason: nil, suggestion: sheet), in: camera) == nil)
    }

    /// Gợi ý chạy ra ngoài khung (trang GCN ở mép bàn, 8C7342E4: lố mép phải 6,5 %) được kéo về mép khung; gợi ý kín khung,
    /// tí hon hay hình bắt chéo thì không dùng.
    @Test func suggestionOffTheFrameIsPulledInAndBadShapesAreRefused() throws {
        let camera = HardScene.canvas(3024, 4032, (0.4, 0.3, 0.2)).makeImage()!
        let off = Self.quad([(0.122, 0.597), (0.891, 0.656), (1.065, 0.195), (0.012, 0.170)])
        let pulled = try #require(DocumentCrop.trustedSuggestion(Self.kept(.touchesFrame, off), in: camera))
        #expect(pulled.bottomRight == CGPoint(x: 1, y: 0.195))
        #expect(pulled.topLeft == off.topLeft && pulled.topRight == off.topRight && pulled.bottomLeft == off.bottomLeft)
        for bad in [Self.quad([(0.01, 0.99), (0.99, 0.99), (0.99, 0.01), (0.01, 0.01)]),
                    Self.quad([(0.4, 0.5), (0.5, 0.5), (0.5, 0.4), (0.4, 0.4)]),
                    Self.quad([(0.2, 0.8), (0.8, 0.2), (0.8, 0.8), (0.2, 0.2)])] {
            #expect(DocumentCrop.trustedSuggestion(Self.kept(.ambiguous, bad), in: camera) == nil)
        }
    }

    /// Thẻ cạnh trang giấy, cả hai nằm trọn trong khung: hai giấy tờ ngang cỡ (`CropAnalysis.rivals`). Không bao giờ tự cắt
    /// theo một tờ — cắt là mất tờ kia khỏi trang — trên cả đường chụp của iPhone lẫn đường ảnh đơn.
    @Test func twoWholeDocumentsAreNeverCutToOne() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: -10, slope: 0)
        _ = HardScene.place(HardScene.cardFront(), center: CGPoint(x: 900, y: 1200), width: 1300, angle: 3, corner: 50, on: c)
        _ = HardScene.place(HardScene.page(), center: CGPoint(x: 2050, y: 2700), width: 1300, angle: -2, on: c)
        let data = try FakeDesk.jpeg(c.makeImage()!)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(analysis.quad == nil && analysis.reason == .ambiguous && analysis.rivals)
        #expect(DocumentCrop.trustedSuggestion(analysis, in: decoded) == nil)
        #expect(try ScanImport.phonePayload(fromImage: data).crop == .keptWhole(.ambiguous))
        #expect(try ScanImport.payload(fromImage: data).crop == .keptWhole(.ambiguous))
    }

    /// Trang giấy ra ngoài mép phải khung (giữ cả khung vì chạm mép): mọi đường nhận ảnh — chụp lô trên iPhone, mặt thẻ của
    /// Đơn, ảnh iPhone gửi sang Mac, Camera trên bàn, ảnh nhập trên Mac — ra trang đã cắt đúng như ấn Cắt rồi nhận gợi ý,
    /// kể cả khi ảnh được xoay trước khi cắt; ảnh gốc đủ khung đi kèm. Người dùng (15/11/2026): "ấn crop hiện chuẩn rồi
    /// thì sao không auto luôn", "case nào siêu khó mới cần thủ công".
    @Test func everyImagePathCutsBySuggestionLikePressingCrop() throws {
        let c = HardScene.tableEdge(3024, 4032, edge: -10, slope: 0)
        _ = HardScene.place(HardScene.page(), center: CGPoint(x: 2500, y: 2000), width: 1900, angle: 0, on: c)
        let data = try FakeDesk.jpeg(c.makeImage()!)
        let (decoded, analysis) = try HardScene.analyze(c.makeImage()!)
        #expect(analysis.quad == nil && analysis.reason == .touchesFrame, "\(String(describing: analysis.reason))")
        let guess = try #require(DocumentCrop.trustedSuggestion(analysis, in: decoded))
        let pressed = try #require(DocumentCrop.apply(guess, to: decoded))
        for (name, page) in [("iPhone", try ScanImport.phonePayload(fromImage: data)), ("ảnh đơn", try ScanImport.payload(fromImage: data))] {
            #expect(page.crop == .cropped, "\(name)")
            #expect(abs(Double(page.width) / Double(pressed.width) - 1) < 0.03, "\(name): \(page.width) / \(pressed.width)")
            #expect(abs(Double(page.height) / Double(pressed.height) - 1) < 0.03, "\(name): \(page.height) / \(pressed.height)")
            let original = Self.decode(try #require(page.original))
            #expect(original.width == 3024 && original.height == 4032, "\(name)")
        }
        let turned = try ScanImport.payload(fromImage: data, rotation: 90)
        #expect(turned.crop == .cropped)
        // Dò lại trên ảnh đã xoay: góc gợi ý có thể lệch vài điểm ảnh, khổ trang vẫn là khổ đã xoay của lần ấn Cắt.
        #expect(abs(Double(turned.width) / Double(pressed.height) - 1) < 0.03)
        #expect(abs(Double(turned.height) / Double(pressed.width) - 1) < 0.03)
        let turnedOriginal = Self.decode(try #require(turned.original))
        #expect(turnedOriginal.width == 4032 && turnedOriginal.height == 3024)
    }
}
