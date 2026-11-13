import CoreGraphics
import CoreText
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Tờ giấy thưa chữ: một ô xám, bốn chữ đậm sát bốn mép và bốn dấu màu ở giữa mỗi mép. Dựng đúng như cảnh của bài thử cấp
/// app `AppFullFrameCropTests` (khung 3000×1900, tờ 2300×1500), nơi tờ giấy này từng bị coi là cái khay.
enum SparseSheet {
    static let width = 3000, height = 1900
    static let paper = CGRect(x: 350, y: 200, width: 2300, height: 1500)

    private static func line(_ text: String, size: CGFloat, ink: CGFloat) -> CTLine {
        let attrs = [kCTFontAttributeName: CTFontCreateWithName("Helvetica-Bold" as CFString, size, nil),
                     kCTForegroundColorAttributeName: CGColor(gray: ink, alpha: 1)] as CFDictionary
        return CTLineCreateWithAttributedString(CFAttributedStringCreate(nil, text as CFString, attrs)!)
    }

    static func write(_ text: String, at point: CGPoint, size: CGFloat, ink: CGFloat = 0.08, on c: CGContext) {
        c.textPosition = point
        CTLineDraw(line(text, size: size, ink: ink), c)
    }

    /// Vẽ tờ giấy vào `sheet`. Mọi kích thước theo chiều cao tờ giấy, như cảnh gốc.
    static func draw(_ sheet: CGRect, on c: CGContext) {
        let unit = sheet.height / 1500
        c.setFillColor(gray: 0.96, alpha: 1)
        c.fill(sheet)
        c.setFillColor(gray: 0.3, alpha: 1)
        c.fill(CGRect(x: sheet.minX + sheet.width * 0.08, y: sheet.midY - 180 * unit, width: 300 * unit, height: 360 * unit))
        let inset = sheet.height * 0.05, size = sheet.height * 0.05
        write("MEPTREN", at: CGPoint(x: sheet.midX - 200 * unit, y: sheet.maxY - inset - size), size: size, on: c)
        write("MEPDUOI", at: CGPoint(x: sheet.midX - 200 * unit, y: sheet.minY + inset), size: size, on: c)
        write("MEPTRAI", at: CGPoint(x: sheet.minX + inset, y: sheet.maxY - inset * 3 - size), size: size, on: c)
        let right = "MEPPHAI", across = CTLineGetBoundsWithOptions(line(right, size: size, ink: 0.08), []).width
        write(right, at: CGPoint(x: sheet.maxX - inset - across, y: sheet.minY + inset * 3), size: size, on: c)
        let mark = 44 * unit, reach = 40 * unit
        let marks: [(CGPoint, (CGFloat, CGFloat, CGFloat))] = [
            (CGPoint(x: sheet.midX, y: sheet.maxY - reach), (230, 26, 26)), (CGPoint(x: sheet.midX, y: sheet.minY + reach), (26, 166, 51)),
            (CGPoint(x: sheet.minX + reach, y: sheet.midY), (26, 51, 217)), (CGPoint(x: sheet.maxX - reach, y: sheet.midY), (204, 26, 191))]
        for (point, colour) in marks {
            c.setFillColor(red: colour.0 / 255, green: colour.1 / 255, blue: colour.2 / 255, alpha: 1)
            c.fill(CGRect(x: point.x - mark / 2, y: point.y - mark / 2, width: mark, height: mark))
        }
    }

    /// Cảnh gốc: bàn xám tối trơn, tờ giấy ở giữa, có thể thêm nhãn chữ sáng viết lên mặt bàn ở góc dưới trái. Ảnh đi qua JPEG
    /// như ảnh chụp thật.
    static func desk(label: Bool, paper: CGRect = paper) throws -> CGImage {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(gray: 0.14, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        if label { write("NHAN DAN BAN", at: CGPoint(x: 90, y: 40), size: 60, ink: 0.9, on: c) }
        draw(paper, on: c)
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, c.makeImage()!, [kCGImageDestinationLossyCompressionQuality: 0.95] as CFDictionary)
        #expect(CGImageDestinationFinalize(out))
        return try #require(ImageTools.decode(data as Data, maxEdge: 8192))
    }

    static func quad(_ rect: CGRect, width: Int = width, height: Int = height) -> CropQuad {
        let w = CGFloat(width), h = CGFloat(height)
        func clamp(_ v: CGFloat) -> CGFloat { min(max(v, 0), 1) }
        return CropQuad(topLeft: CGPoint(x: clamp(rect.minX / w), y: clamp(rect.maxY / h)), topRight: CGPoint(x: clamp(rect.maxX / w), y: clamp(rect.maxY / h)),
                        bottomRight: CGPoint(x: clamp(rect.maxX / w), y: clamp(rect.minY / h)), bottomLeft: CGPoint(x: clamp(rect.minX / w), y: clamp(rect.minY / h)))
    }

    static let share = Double(paper.width * paper.height) / Double(width * height)
}

@Suite struct SparseSheetTests {
    /// Tứ giác mà bộ nhận hình chữ nhật trả về trong cảnh có nhãn trên bàn: ba góc bám tờ giấy, góc dưới trái bị nhãn kéo
    /// ra tận góc khung, nên hai cạnh kề góc đó chạy vắt qua mặt bàn.
    private static let dragged = CropQuad(topLeft: CGPoint(x: 0.118, y: 0.895), topRight: CGPoint(x: 0.882, y: 0.895),
                                          bottomRight: CGPoint(x: 0.882, y: 0.105), bottomLeft: CGPoint(x: 0.007, y: 0.004))

    /// Ca hồi quy 10/11/2026: chữ trên mặt bàn nằm ngoài tờ giấy thì giữ cả khung, và Cắt lại vẫn bắt đầu từ đúng tờ giấy.
    /// Phép xét vật chứa từng coi tứ giác bị kéo lệch là cái khay có vành và trả về "không thấy mép giấy", không gợi ý gì.
    @Test func labelOnTheDeskKeepsTheFrameAndSuggestsTheSheet() throws {
        let analysis = DocumentCrop.analyze(try SparseSheet.desk(label: true))
        #expect(analysis.quad == nil)
        #expect(analysis.reason == .ambiguous)
        let suggestion = try #require(analysis.suggestion, "\(String(describing: analysis))")
        #expect(abs(Double(suggestion.area) - SparseSheet.share) < 0.08, "gợi ý chiếm \(suggestion.area) khung, tờ giấy \(SparseSheet.share)")
    }

    /// Không có nhãn thì tờ giấy được cắt ra như trước.
    @Test func sparseSheetAloneIsCut() throws {
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(try SparseSheet.desk(label: false)))
        #expect(page.crop == .cropped)
        let share = Double(page.width * page.height) / Double(SparseSheet.width * SparseSheet.height)
        #expect(abs(share - SparseSheet.share) < 0.05, "trang chiếm \(share) khung, tờ giấy \(SparseSheet.share)")
    }

    /// Từng lớp chắn một, mỗi lớp tự nó đủ để tờ giấy này không bao giờ là vật chứa.
    @Test func eachSafeguardAloneKeepsTheSheetFromBeingAContainer() throws {
        let image = try SparseSheet.desk(label: true)
        // 1. Tứ giác có cạnh chạy vắt qua mặt bàn không phải đường bao của bề mặt nào: không xét.
        #expect(PlainContainer(Self.dragged, in: image) == nil, "tứ giác bị kéo lệch một góc")
        // 2. Tứ giác đúng của tờ giấy: chữ đậm là nét in của bề mặt, không phải vật đặt lên; mép giấy không có vành.
        let exact = try #require(PlainContainer(SparseSheet.quad(SparseSheet.paper), in: image))
        #expect(exact.hasPrint, "chữ đậm phải được đếm là nét in")
        #expect(!exact.rimmed, "chữ và dấu sát mép không phải vành")
        #expect(!exact.isBackdrop)
        // 3. Bộ dò vùng chữ thấy chữ nằm ngay trên bề mặt.
        let word = SparseSheet.quad(CGRect(x: SparseSheet.paper.midX - 200, y: SparseSheet.paper.maxY - 150, width: 330, height: 75)).corners
        #expect(exact.carriesText([word]))
        #expect(!exact.carriesText([SparseSheet.quad(CGRect(x: 1700, y: 900, width: 330, height: 75)).corners]), "vùng giấy trắng không có nét")
        #expect(!DocumentCrop.isBackdrop(Self.dragged, in: image))
        #expect(!DocumentCrop.isBackdrop(SparseSheet.quad(SparseSheet.paper), in: image))
    }

    /// Cùng tờ giấy nhưng tràn ra tới sát mép khung: vẫn là trang in, không phải tấm lót.
    @Test func sparseSheetReachingTheFrameIsStillPaper() throws {
        let sheet = CGRect(x: 30, y: 30, width: 2940, height: 1840)
        let image = try SparseSheet.desk(label: false, paper: sheet)
        let container = try #require(PlainContainer(SparseSheet.quad(sheet), in: image))
        #expect(container.runsOffFrame)
        #expect(container.hasPrint && !container.rimmed && !container.isBackdrop)
        #expect(!DocumentCrop.isBackdrop(SparseSheet.quad(sheet), in: image))
        // Bản trước cắt nguyên tờ giấy gần kín khung này, và vẫn phải vậy.
        let analysis = DocumentCrop.analyze(image)
        let quad = try #require(analysis.quad, "\(String(describing: analysis))")
        #expect(quad.area > 0.9)
    }

    /// Cùng tờ giấy đó đặt trong khay: tờ giấy là giấy tờ, cái khay là nền.
    @Test func sameSheetLyingInATrayIsTheDocument() throws {
        let sheet = CGRect(x: 430, y: 340, width: 1000, height: 652)
        let expected = Double(sheet.width * sheet.height) / Double(TrayDesk.width * TrayDesk.height)
        for tray in [CGRect(x: 60, y: -180, width: 2100, height: 1560), CGRect(x: 150, y: 110, width: 1620, height: 1220)] {
            let c = TrayDesk.canvas(tray: tray)
            SparseSheet.draw(sheet, on: c)
            let image = c.makeImage()!
            #expect(DocumentCrop.isBackdrop(SparseSheet.quad(tray, width: TrayDesk.width, height: TrayDesk.height), in: image), "khay \(tray) phải là nền")
            let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(image))
            #expect(page.crop == .cropped, "khay \(tray): \(String(describing: page.crop))")
            let share = Double(page.width * page.height) / Double(TrayDesk.width * TrayDesk.height)
            #expect(abs(share - expected) < 0.03, "khay \(tray): trang chiếm \(share) khung, tờ giấy \(expected)")
        }
    }

    /// Khay trống và khay có thẻ bị tay che: kết quả không bao giờ chỉ vào cái khay, kể cả ở chỗ gợi ý cho Cắt lại.
    @Test func trayItselfIsNeverSuggested() {
        for tray in [CGRect(x: 60, y: -180, width: 2100, height: 1560), CGRect(x: 8, y: 8, width: 1904, height: 1424), CGRect(x: 150, y: 110, width: 1620, height: 1220)] {
            for hand in [nil, CGRect(x: 1010, y: 520, width: 250, height: 210), CGRect(x: 560, y: 560, width: 240, height: 170)] {
                let c = TrayDesk.canvas(tray: tray)
                if let hand {
                    TrayDesk.card(center: CGPoint(x: 900, y: 700), on: c)
                    TrayDesk.hand(hand, on: c)
                }
                let analysis = DocumentCrop.analyze(c.makeImage()!)
                #expect(analysis.quad == nil, "khay \(tray), tay \(String(describing: hand)): \(String(describing: analysis))")
                #expect((analysis.suggestion?.area ?? 0) < 0.2, "khay \(tray), tay \(String(describing: hand)): gợi ý chính cái khay")
            }
        }
    }
}
