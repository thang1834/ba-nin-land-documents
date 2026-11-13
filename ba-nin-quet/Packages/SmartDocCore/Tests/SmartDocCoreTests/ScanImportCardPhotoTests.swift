import CoreGraphics
import CoreText
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Trang PDF của Scan Documents đi vào ô mặt thẻ của hồ sơ đơn (`ScanImport.cardPhoto`): thành ảnh thẻ đã cắt như ảnh chụp
/// gửi qua mã QR. Ảnh thử là thẻ vẽ giả (`Fixtures/desk-*.jpg`) hay ảnh trơn tự dựng.
@Suite struct ScanImportCardPhotoTests {
    private func fixture(_ name: String) throws -> Data {
        let folder = URL(fileURLWithPath: #filePath).deletingLastPathComponent().appendingPathComponent("Fixtures")
        return try Data(contentsOf: folder.appendingPathComponent(name))
    }

    private static func jpeg(width: Int, height: Int) -> Data {
        let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        context.setFillColor(CGColor(srgbRed: 0.85, green: 0.8, blue: 0.6, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        context.setFillColor(CGColor(srgbRed: 0.2, green: 0.3, blue: 0.5, alpha: 1))
        context.fill(CGRect(x: width / 10, y: height / 5, width: width / 4, height: height / 2))
        let data = NSMutableData()
        let destination = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(destination, context.makeImage()!, nil)
        CGImageDestinationFinalize(destination)
        return data as Data
    }

    /// PDF một trang vẽ các ảnh vào các khung (điểm), kèm một dòng chữ thật khi cần; trang mặc định phủ kín ảnh đầu như
    /// Scan Documents trả về.
    private static func pdf(_ images: [(Data, CGRect)], size: CGSize, text: String? = nil) throws -> Data {
        let output = NSMutableData()
        var box = CGRect(origin: .zero, size: size)
        let context = try #require(CGContext(consumer: CGDataConsumer(data: output as CFMutableData)!, mediaBox: &box, nil))
        context.beginPDFPage(nil)
        for (data, frame) in images {
            context.draw(try #require(ImageTools.decode(data, maxEdge: 8192)), in: frame)
        }
        if let text {
            context.textPosition = CGPoint(x: 20, y: 20)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: text)), context)
        }
        context.endPDFPage()
        context.closePDF()
        return output as Data
    }

    /// Trang Scan Documents: một ảnh phủ kín trang, nửa điểm mỗi điểm ảnh.
    private static func scan(_ jpeg: Data) throws -> PagePayload {
        let image = try #require(ImageTools.decode(jpeg, maxEdge: 8192))
        let size = CGSize(width: CGFloat(image.width) / 2, height: CGFloat(image.height) / 2)
        return try #require(ScanImport.payloads(fromPDF: pdf([(jpeg, CGRect(origin: .zero, size: size))], size: size)).first)
    }

    @Test func aWholeFrameScanIsCutToTheCardLikeAPhotoSentByQR() throws {
        let photo = try fixture("desk-card-left.jpg")
        let page = try Self.scan(photo)
        #expect(page.fileExtension == "pdf")
        let card = ScanImport.cardPhoto(from: page)
        #expect(card.fileExtension == "jpg")
        #expect(card.crop == .cropped)
        // Thẻ trong ảnh là 416 × 654 px, như `CodexCardCropTests`; ảnh toàn khung đi kèm để Cắt lại.
        #expect((380...550).contains(min(card.width, card.height)))
        #expect((609...790).contains(max(card.width, card.height)))
        let original = try #require(card.original.flatMap { ImageTools.decode($0, maxEdge: 8192) })
        #expect(original.width == 1440 && original.height == 1080)
        // Cùng cỡ với đường mã QR trên chính ảnh đó, sai lệch vì dựng lại trang không quá vài điểm ảnh.
        let qr = try ScanImport.payload(fromImage: photo)
        #expect(abs(card.width - qr.width) <= 6 && abs(card.height - qr.height) <= 6)
    }

    @Test func aScanAlreadyCutToTheCardIsOnlyTurnedIntoAnImage() throws {
        let page = try Self.scan(Self.jpeg(width: 1012, height: 638))
        let card = ScanImport.cardPhoto(from: page)
        #expect(card.fileExtension == "jpg")
        #expect(card.width == 1012 && card.height == 638)
        #expect(card.crop == .cropped)
        #expect(card.original == card.data)
    }

    @Test func aSmallScanIsDrawnLargeEnoughToRead() throws {
        // Trang nhỏ hơn mức sàn vẫn dựng ở cạnh dài 1000, không nhỏ hơn.
        let page = try Self.scan(Self.jpeg(width: 404, height: 255))
        let card = ScanImport.cardPhoto(from: page)
        #expect(card.fileExtension == "jpg")
        #expect(max(card.width, card.height) == 1000)
    }

    @Test func twoCardsInTheFrameKeepTheScan() throws {
        let page = try Self.scan(fixture("desk-two-cards.jpg"))
        let card = ScanImport.cardPhoto(from: page)
        #expect(card.fileExtension == "pdf")
        #expect(card.data == page.data)
    }

    @Test func aBaNinCardSheetAndAPageWithRealTextAreLeftAlone() throws {
        let face = Self.jpeg(width: 1012, height: 638)
        let a4 = CGSize(width: 595.28, height: 841.89)
        // Hai mặt cỡ thật như bản in của ba-nin, và một tờ có hai mặt khác cỡ (bộ dò mép dễ chọn mặt lớn): cắt là mất một mặt.
        let layouts = [[CGRect(x: 175, y: 560, width: 242.6, height: 153), CGRect(x: 175, y: 380, width: 242.6, height: 153)],
                       [CGRect(x: 90, y: 420, width: 415, height: 262), CGRect(x: 230, y: 160, width: 140, height: 88)]]
        for frames in layouts {
            let sheet = try Self.pdf(frames.map { (face, $0) }, size: a4)
            let sheetPage = try #require(ScanImport.payloads(fromPDF: sheet).first)
            #expect(ScanImport.cardPhoto(from: sheetPage).data == sheetPage.data)
        }

        let photo = try fixture("desk-card-left.jpg")
        let typed = try Self.pdf([(photo, CGRect(x: 0, y: 0, width: 720, height: 540))], size: CGSize(width: 720, height: 540),
                                 text: "Họ và tên")
        let typedPage = try #require(ScanImport.payloads(fromPDF: typed).first)
        #expect(ScanImport.cardPhoto(from: typedPage).data == typedPage.data)
    }

    @Test func aPhotoIsLeftAsItCame() throws {
        let photo = try ScanImport.payload(fromImage: fixture("desk-card-left.jpg"))
        let card = ScanImport.cardPhoto(from: photo)
        #expect(card.data == photo.data && card.original == photo.original)
    }
}
