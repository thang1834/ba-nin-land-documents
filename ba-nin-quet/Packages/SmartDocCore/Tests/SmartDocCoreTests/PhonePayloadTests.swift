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
}
