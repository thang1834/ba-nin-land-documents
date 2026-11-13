import CoreGraphics
import CoreText
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Trang căn cước của file đơn (cả hai mặt thẻ in trên một tờ A4, mỗi mặt một ảnh) giữ nguyên là một trang GT; các mặt thẻ
/// chỉ được đọc ra từ tờ đó cho ô Mặt trước / Mặt sau, tờ không bị tách hay thay. Mọi ảnh là ảnh trơn tự dựng: màu của từng
/// ảnh cho biết mặt nào ra trước.
@Suite struct LandFormImportCardsTests {
    // MARK: Dựng trang thử

    private static func jpeg(width: Int = 1012, height: Int = 638, red: CGFloat, green: CGFloat, blue: CGFloat) -> Data {
        let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        context.setFillColor(CGColor(srgbRed: red, green: green, blue: blue, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        let data = NSMutableData()
        let destination = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(destination, context.makeImage()!, nil)
        CGImageDestinationFinalize(destination)
        return data as Data
    }

    private static let red = jpeg(red: 0.9, green: 0.1, blue: 0.1)
    private static let blue = jpeg(red: 0.1, green: 0.1, blue: 0.9)

    private static func image(_ data: Data) -> CGImage {
        CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithData(data as CFData, nil)!, 0, nil)!
    }

    /// Một ảnh vẽ lên trang: khung (điểm, gốc dưới trái) và góc xoay quanh tâm khung.
    private struct Drawn {
        var data: Data
        var frame: CGRect
        var turn: CGFloat = 0
    }

    /// Tờ PDF một trang (mặc định A4) vẽ các ảnh theo đúng thứ tự trong mảng, kèm một dòng chữ khi cần.
    private static func sheet(_ images: [Drawn], size: CGSize = CGSize(width: 595.28, height: 841.89), text: String? = nil) -> Data {
        document([images], size: size, text: text)
    }

    /// File PDF nhiều trang, mỗi trang vẽ một nhóm ảnh; dòng chữ (nếu có) in trên mọi trang.
    private static func document(_ pages: [[Drawn]], size: CGSize = CGSize(width: 595.28, height: 841.89),
                                 text: String? = nil) -> Data {
        let output = NSMutableData()
        var box = CGRect(origin: .zero, size: size)
        let context = CGContext(consumer: CGDataConsumer(data: output as CFMutableData)!, mediaBox: &box, nil)!
        for images in pages {
            context.beginPDFPage(nil)
            for item in images {
                context.saveGState()
                if item.turn != 0 {
                    context.translateBy(x: item.frame.midX, y: item.frame.midY)
                    context.rotate(by: item.turn)
                    context.translateBy(x: -item.frame.midX, y: -item.frame.midY)
                }
                context.draw(image(item.data), in: item.frame)
                context.restoreGState()
            }
            if let text {
                let line = CTLineCreateWithAttributedString(NSAttributedString(string: text))
                context.textPosition = CGPoint(x: 72, y: 72)
                CTLineDraw(line, context)
            }
            context.endPDFPage()
        }
        context.closePDF()
        return output as Data
    }

    /// Hai mặt thẻ cỡ thật (85,6 × 54 mm) xếp chồng giữa tờ A4 như bản in của ba-nin.
    private static let top = CGRect(x: 175, y: 560, width: 242.6, height: 153)
    private static let bottom = CGRect(x: 175, y: 380, width: 242.6, height: 153)

    private static func page(_ data: Data) throws -> CGPDFPage {
        try #require(CGPDFDocument(CGDataProvider(data: data as CFData)!)?.page(at: 1))
    }

    /// Màu trung bình (0…1) của ảnh một trang đã tách.
    private static func mean(_ payload: PagePayload) throws -> (red: Double, blue: Double) {
        let decoded = image(payload.data)
        var pixels = [UInt8](repeating: 0, count: 16 * 16 * 4)
        pixels.withUnsafeMutableBytes { buffer in
            let context = CGContext(data: buffer.baseAddress, width: 16, height: 16, bitsPerComponent: 8, bytesPerRow: 64,
                                    space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)
            context?.draw(decoded, in: CGRect(x: 0, y: 0, width: 16, height: 16))
        }
        var red = 0.0, blue = 0.0
        for index in stride(from: 0, to: pixels.count, by: 4) {
            red += Double(pixels[index])
            blue += Double(pixels[index + 2])
        }
        return (red / 256 / 255, blue / 256 / 255)
    }

    // MARK: Đọc được

    @Test func twoStackedCardsComeOutTopFirstEachAsItsOwnJPEG() throws {
        // Mặt dưới vẽ trước: thứ tự ra theo vị trí trên tờ, không theo thứ tự vẽ.
        let data = Self.sheet([Drawn(data: Self.blue, frame: Self.bottom), Drawn(data: Self.red, frame: Self.top)])
        let cards = try #require(LandFormImportCards.cards(on: try Self.page(data)))
        #expect(cards.count == 2)
        for card in cards {
            #expect(card.fileExtension == "jpg")
            #expect(card.original == nil && card.crop == nil)
            // Đúng cỡ ảnh gốc trong file, không thu nhỏ.
            #expect(card.width == 1012 && card.height == 638)
            #expect(Self.image(card.data).width == card.width)
        }
        let first = try Self.mean(cards[0]), second = try Self.mean(cards[1])
        #expect(first.red > 0.7 && first.blue < 0.3, "mặt trên (đỏ) là mặt trước")
        #expect(second.blue > 0.7 && second.red < 0.3)
    }

    @Test func cardsSideBySideReadLeftToRightAndALoneCardIsTakenToo() throws {
        let left = CGRect(x: 40, y: 500, width: 242.6, height: 153), right = CGRect(x: 310, y: 505, width: 242.6, height: 153)
        let pair = Self.sheet([Drawn(data: Self.blue, frame: right), Drawn(data: Self.red, frame: left)])
        let cards = try #require(LandFormImportCards.cards(on: try Self.page(pair)))
        #expect(cards.count == 2)
        #expect(try Self.mean(cards[0]).red > 0.7, "cùng hàng: trái trước")
        // Tờ chỉ in một mặt thẻ (file chỉ có mặt trước): vẫn lấy ra ảnh thẻ.
        let alone = try #require(LandFormImportCards.cards(on: try Self.page(Self.sheet([Drawn(data: Self.red, frame: Self.top)]))))
        #expect(alone.count == 1)
    }

    @Test func aCardDrawnTurnedIsRedrawnFromThePage() throws {
        // Ảnh vẽ xoay một phần tư vòng: không dùng nguyên JPEG được (sẽ nằm ngang sai), nên dựng lại vùng đó của tờ.
        let turned = CGRect(x: 200, y: 300, width: 242.6, height: 153)
        let data = Self.sheet([Drawn(data: Self.red, frame: turned, turn: .pi / 2), Drawn(data: Self.blue, frame: Self.top)])
        let cards = try #require(LandFormImportCards.cards(on: try Self.page(data)))
        #expect(cards.count == 2)
        #expect(try Self.mean(cards[0]).blue > 0.7, "mặt trên trước")
        let redrawn = cards[1]
        #expect(redrawn.fileExtension == "jpg")
        #expect(redrawn.height > redrawn.width, "đứng như trên tờ")
        #expect(try Self.mean(redrawn).red > 0.7)
    }

    // MARK: Giữ nguyên trang

    @Test func pagesThatAreNotCardSheetsAreLeftAlone() throws {
        // Ảnh chụp cả tờ (khổ A4): không phải dáng thẻ.
        let photo = Self.jpeg(width: 1240, height: 1754, red: 0.5, green: 0.5, blue: 0.5)
        let scanned = Self.sheet([Drawn(data: photo, frame: CGRect(x: 0, y: 0, width: 595.28, height: 841.89))])
        #expect(LandFormImportCards.cards(on: try Self.page(scanned)) == nil)
        // Thẻ kèm một ảnh lớn khác dáng thẻ.
        let mixed = Self.sheet([Drawn(data: Self.red, frame: Self.top),
                                Drawn(data: photo, frame: CGRect(x: 100, y: 40, width: 200, height: 283))])
        #expect(LandFormImportCards.cards(on: try Self.page(mixed)) == nil)
        // Hai ảnh chồng lên nhau.
        let stacked = Self.sheet([Drawn(data: Self.red, frame: Self.top),
                                  Drawn(data: Self.blue, frame: Self.top.offsetBy(dx: 30, dy: -40))])
        #expect(LandFormImportCards.cards(on: try Self.page(stacked)) == nil)
        // Chỉ có chữ, không có ảnh.
        #expect(LandFormImportCards.cards(on: try Self.page(Self.sheet([], text: "Không có ảnh"))) == nil)
        // Ảnh nhỏ (logo, dấu) không tính là mặt thẻ.
        let tiny = Self.sheet([Drawn(data: Self.red, frame: CGRect(x: 20, y: 20, width: 40, height: 25))])
        #expect(LandFormImportCards.cards(on: try Self.page(tiny)) == nil)
        // Trang xoay.
        let document = try #require(PDFDocument(data: Self.sheet([Drawn(data: Self.red, frame: Self.top),
                                                                   Drawn(data: Self.blue, frame: Self.bottom)])))
        document.page(at: 0)?.rotation = 90
        let rotated = try #require(document.dataRepresentation())
        #expect(LandFormImportCards.cards(on: try Self.page(rotated)) == nil)
    }

    // MARK: File PDF

    /// Ghi dữ liệu vào một file trong thư mục tạm riêng của lần thử.
    private static func file(_ data: Data, named name: String, in folder: URL) throws -> URL {
        let url = folder.appendingPathComponent(name)
        try data.write(to: url)
        return url
    }

    @Test func aOnePageCardSheetFileGivesItsCardsTopFirst() throws {
        let folder = try LandFormLot.tempDir()
        defer { try? FileManager.default.removeItem(at: folder) }
        // Mặt dưới vẽ trước: thứ tự vẫn theo vị trí trên tờ.
        let url = try Self.file(Self.sheet([Drawn(data: Self.blue, frame: Self.bottom), Drawn(data: Self.red, frame: Self.top)]),
                                named: "GT.pdf", in: folder)
        #expect(LandFormImportCards.cardCount(inPDF: url) == 2)
        let cards = try #require(LandFormImportCards.cards(inPDF: url))
        #expect(cards.count == 2)
        #expect(cards.allSatisfy { $0.fileExtension == "jpg" && $0.width == 1012 && $0.height == 638 })
        let first = try Self.mean(cards[0]), second = try Self.mean(cards[1])
        #expect(first.red > 0.7 && first.blue < 0.3, "mặt trên (đỏ) là mặt trước")
        #expect(second.blue > 0.7 && second.red < 0.3)
    }

    @Test func otherFilesGiveNoCards() throws {
        let folder = try LandFormLot.tempDir()
        defer { try? FileManager.default.removeItem(at: folder) }
        // Hai trang, trang nào cũng là tờ in thẻ: không phải tờ GT một trang, không đoán trang nào.
        let pair = [Drawn(data: Self.red, frame: Self.top), Drawn(data: Self.blue, frame: Self.bottom)]
        let twoPages = Self.document([pair, pair])
        let pages = try #require(CGPDFDocument(CGDataProvider(data: twoPages as CFData)!))
        try #require(pages.numberOfPages == 2)
        for index in 1...2 {
            let page = try #require(pages.page(at: index))
            #expect(LandFormImportCards.cards(on: page)?.count == 2, "từng trang vẫn là tờ in thẻ")
        }
        let twoPageURL = try Self.file(twoPages, named: "hai trang.pdf", in: folder)
        #expect(LandFormImportCards.cardCount(inPDF: twoPageURL) == 0)
        #expect(LandFormImportCards.cards(inPDF: twoPageURL) == nil)
        // File không có.
        let missing = folder.appendingPathComponent("không có.pdf")
        #expect(LandFormImportCards.cardCount(inPDF: missing) == 0)
        #expect(LandFormImportCards.cards(inPDF: missing) == nil)
        // File không phải PDF: ảnh JPEG, và chữ thường mang đuôi .pdf.
        let jpeg = try Self.file(Self.red, named: "the.jpg", in: folder)
        let text = try Self.file(Data("không phải PDF".utf8), named: "chu.pdf", in: folder)
        for url in [jpeg, text] {
            #expect(LandFormImportCards.cardCount(inPDF: url) == 0, "\(url.lastPathComponent)")
            #expect(LandFormImportCards.cards(inPDF: url) == nil, "\(url.lastPathComponent)")
        }
        // Tờ một trang là ảnh chụp cả tờ (khổ A4): không phải tờ in thẻ.
        let photo = Self.jpeg(width: 1240, height: 1754, red: 0.5, green: 0.5, blue: 0.5)
        let scanned = try Self.file(Self.sheet([Drawn(data: photo, frame: CGRect(x: 0, y: 0, width: 595.28, height: 841.89))]),
                                    named: "chup.pdf", in: folder)
        #expect(LandFormImportCards.cardCount(inPDF: scanned) == 0)
        #expect(LandFormImportCards.cards(inPDF: scanned) == nil)
    }
}
