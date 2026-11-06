import CoreGraphics
import CoreImage
import CoreText
import Foundation
import SmartDocCore
import Testing

/// All text and codes below are fictional. The form reproduces positions, not a resident's paperwork.
@Suite(.serialized) struct CodexPortraitCoverTests {
    private let serial = "XZ 00123456"

    private func fixture(isCover: Bool, footer: String?, conflictingFooter: String? = nil) throws -> CGImage {
        let size = CGSize(width: 1200, height: 1700)
        let context = try #require(CGContext(data: nil, width: Int(size.width), height: Int(size.height),
            bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(CGColor(red: 1, green: 0.97, blue: 0.97, alpha: 1))
        context.fill(CGRect(origin: .zero, size: size))
        func line(_ text: String, x: CGFloat, y: CGFloat, points: CGFloat, heading: Bool = false) {
            let color = heading ? CGColor(red: 0.65, green: 0.12, blue: 0.14, alpha: 1) : CGColor(gray: 0.12, alpha: 1)
            let attributes: [NSAttributedString.Key: Any] = [
                .init(kCTFontAttributeName as String): CTFontCreateWithName((heading ? "Helvetica-Bold" : "TimesNewRomanPSMT") as CFString, points, nil),
                .init(kCTForegroundColorAttributeName as String): color
            ]
            context.textPosition = CGPoint(x: x, y: y)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attributes)), context)
        }
        if isCover {
            line("CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", x: 330, y: 1550, points: 26)
            line("Độc lập - Tự do - Hạnh phúc", x: 405, y: 1494, points: 24)
            line("GIẤY CHỨNG NHẬN", x: 337, y: 1400, points: 52, heading: true)
            line("QUYỀN SỬ DỤNG ĐẤT, QUYỀN SỞ HỮU TÀI SẢN GẮN LIỀN VỚI ĐẤT", x: 78, y: 1340, points: 27, heading: true)
            let qr = try #require(CIFilter(name: "CIQRCodeGenerator"))
            qr.setValue(Data("FICTIONAL-SMARTDOC-TEST".utf8), forKey: "inputMessage")
            let qrImage = try #require(qr.outputImage)
            let bitmap = try #require(CIContext().createCGImage(qrImage, from: qrImage.extent))
            context.interpolationQuality = .none
            context.draw(bitmap, in: CGRect(x: 934, y: 1454, width: 109, height: 109))
            line("Người sử dụng đất, chủ sở hữu tài sản gắn liền với đất", x: 106, y: 1150, points: 30)
            line("Thông tin chi tiết được thể hiện tại mã QR.", x: 375, y: 58, points: 24)
        } else {
            line("IV. NHỮNG THAY ĐỔI SAU KHI CẤP GIẤY CHỨNG NHẬN", x: 70, y: 1480, points: 32)
            line("Nội dung thay đổi và cơ sở pháp lý", x: 100, y: 1320, points: 32)
            line("Số vào sổ cấp giấy chứng nhận", x: 100, y: 440, points: 30)
        }
        line("Thửa đất số 11, tờ bản đồ số 22", x: 110, y: 1020, points: 33)
        line("Diện tích 123 m²; mục đích sử dụng ghi trên giấy.", x: 110, y: 930, points: 30)
        if let footer { line(footer, x: 76, y: 158, points: 38) }
        if let conflictingFooter { line(conflictingFooter, x: 300, y: 215, points: 38) }
        return try #require(context.makeImage())
    }

    @Test func portraitCoverWithBodyMarkersCanAutomaticallyUseTheLeftFooter() throws {
        let page = try fixture(isCover: true, footer: serial)
        let result = SerialReader().read(image: page)
        #expect(result.status == .auto)
        #expect(result.serial == Serial(serial))
        #expect(result.serial?.digits == "00123456")
    }

    @Test func rotatedPortraitCoverKeepsItsLeadingZeros() throws {
        let original = try fixture(isCover: true, footer: serial)
        let page = try #require(ImageTools.rotated(original, degrees: 90))
        let result = SerialReader().read(image: page)
        #expect(result.status == .auto)
        #expect(result.serial == Serial(serial))
    }

    @Test func contentPageMentioningTheCertificateCannotSupplyAName() throws {
        let page = try fixture(isCover: false, footer: serial)
        let result = SerialReader().read(image: page)
        #expect(result.serial == nil && result.suggestion == nil)
    }

    @Test func conflictingFooterCodesDoNotBecomeAnAutomaticName() throws {
        let page = try fixture(isCover: true, footer: serial, conflictingFooter: "XZ 00888888")
        #expect(SerialReader().read(image: page).status != .auto)
    }

    @Test func missingCoverCodeCannotBeBorrowedFromPageTwo() throws {
        let pages = [try fixture(isCover: true, footer: nil), try fixture(isCover: false, footer: serial)]
        let result = SerialReader().read(pages: pages)
        #expect(result.serial == nil && result.suggestion == nil)
    }
}
