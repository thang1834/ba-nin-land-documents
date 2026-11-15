import CoreGraphics
import CoreText
import Foundation
import Testing
@testable import SmartDocCore

/// Tờ giấy trắng trên khăn tối có vân, dựng bằng mã. Chữ là chữ giả, không có ảnh hay định danh thật.
enum ClothDesk {
    static let width = 1920, height = 1440
    static let sheet = CGRect(x: 180, y: 150, width: 1500, height: 1000)

    static func canvas(_ fill: (CGFloat, CGFloat, CGFloat) = (0.1, 0.12, 0.2), grain: Bool = true) -> CGContext {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: fill.0, green: fill.1, blue: fill.2, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        guard grain else { return c }
        var random = SeededGenerator(seed: 11)
        for _ in 0..<2600 {
            let d = CGFloat.random(in: -0.04...0.04, using: &random)
            c.setFillColor(red: fill.0 + d, green: fill.1 + d, blue: fill.2 + d, alpha: 1)
            c.fill(CGRect(x: Int.random(in: 0..<width, using: &random), y: Int.random(in: 0..<height, using: &random),
                          width: Int.random(in: 40..<420, using: &random), height: Int.random(in: 2..<7, using: &random)))
        }
        return c
    }

    static func write(_ text: String, at point: CGPoint, size: CGFloat, ink: (CGFloat, CGFloat, CGFloat) = (0.08, 0.08, 0.1), on c: CGContext) {
        let attrs: [NSAttributedString.Key: Any] = [
            NSAttributedString.Key(kCTFontAttributeName as String): CTFontCreateWithName("Helvetica-Bold" as CFString, size, nil),
            NSAttributedString.Key(kCTForegroundColorAttributeName as String): CGColor(red: ink.0, green: ink.1, blue: ink.2, alpha: 1),
        ]
        c.textPosition = point
        CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: text, attributes: attrs)), c)
    }

    /// Tờ đơn trắng có vài dòng chữ in, hơi lệch như giấy đặt bằng tay. `dogEar` là cạnh của góc trên trái bị gập mất,
    /// thứ làm bộ nhận tài liệu đặt lệch một góc so với bộ nhận hình chữ nhật.
    static func form(_ rect: CGRect = sheet, tilt: CGFloat = 1, dogEar: CGFloat = 0, on c: CGContext) {
        c.saveGState()
        c.translateBy(x: rect.midX, y: rect.midY)
        c.rotate(by: tilt * .pi / 180)
        let paper = CGRect(x: -rect.width / 2, y: -rect.height / 2, width: rect.width, height: rect.height)
        c.setFillColor(red: 0.93, green: 0.93, blue: 0.91, alpha: 1)
        c.beginPath()
        c.addLines(between: [CGPoint(x: paper.minX + dogEar, y: paper.maxY), CGPoint(x: paper.maxX, y: paper.maxY), CGPoint(x: paper.maxX, y: paper.minY),
                             CGPoint(x: paper.minX, y: paper.minY), CGPoint(x: paper.minX, y: paper.maxY - dogEar)])
        c.closePath()
        c.fillPath()
        let size = rect.height * 0.045
        let lines = ["DON DANG KY MAU THU", "Kinh gui Uy ban nhan dan xa Kiem Thu", "Ho va ten nguoi dung thu NGUYEN VAN A",
                     "Dia chi thuong tru so 1 duong Thu Nghiem", "Tong so thua dat 4"]
        for (index, line) in lines.enumerated() {
            write(line, at: CGPoint(x: paper.minX + rect.width * 0.08, y: paper.maxY - rect.height * (0.16 + 0.15 * CGFloat(index))), size: size, on: c)
        }
        c.restoreGState()
    }

    /// Cục sạc trắng có tên hãng in xám. `rect` có thể vượt ra ngoài khung.
    static func gadget(_ rect: CGRect, label: String = "KIEMTHU", on c: CGContext) {
        c.setFillColor(red: 0.8, green: 0.79, blue: 0.75, alpha: 1)
        c.addPath(CGPath(roundedRect: rect, cornerWidth: 36, cornerHeight: 36, transform: nil))
        c.fillPath()
        write(label, at: CGPoint(x: rect.minX + 50, y: rect.minY + 62), size: 46, ink: (0.42, 0.42, 0.42), on: c)
    }

    static func crop(_ c: CGContext) throws -> CropResult? {
        try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!)).crop
    }

    /// Bộ dò không đủ chắc (`reason`, nil là lý do nào cũng được) mà gợi ý là giấy tờ: trang ra cắt theo gợi ý như ấn Cắt,
    /// chiếm cỡ `share` của khung (giấy tờ), ảnh gốc đủ khung đi kèm.
    static func expectCutBySuggestion(_ c: CGContext, reason: CropKeepReason?, share: Double,
                                      sourceLocation: SourceLocation = #_sourceLocation) throws {
        let data = try FakeDesk.jpeg(c.makeImage()!)
        let analysis = DocumentCrop.analyze(try #require(ImageTools.decode(data, maxEdge: 8192), sourceLocation: sourceLocation))
        #expect(analysis.quad == nil && analysis.reason != nil && (reason == nil || analysis.reason == reason),
                "\(String(describing: analysis.reason))", sourceLocation: sourceLocation)
        let page = try ScanImport.payload(fromImage: data)
        #expect(page.crop == .cropped, "\(String(describing: page.crop))", sourceLocation: sourceLocation)
        #expect(page.original != nil, sourceLocation: sourceLocation)
        let cut = Double(page.width * page.height) / Double(width * height)
        #expect(abs(cut - share) < 0.05, "trang chiếm \(cut) khung, tờ giấy \(share)", sourceLocation: sourceLocation)
    }
}

@Suite struct DominantSheetTests {
    private static let sheetShare = Double(ClothDesk.sheet.width * ClothDesk.sheet.height) / Double(ClothDesk.width * ClothDesk.height)

    /// Tờ A4 gập một góc trên khăn tối, cục sạc trắng có tên hãng bị mép khung cắt (ảnh Camera trên bàn 09/11/2026):
    /// cổng chữ từng coi tên hãng là chữ của một trang khác và giữ cả khung với lý do "nhiều vật giống giấy".
    @Test(arguments: [0, 90, 180, 270])
    func sheetIsCutDespiteBrandedGadgetAtTheFrameEdge(rotation: Int) throws {
        let c = ClothDesk.canvas()
        ClothDesk.form(dogEar: 170, on: c)
        ClothDesk.gadget(CGRect(x: 1080, y: 1250, width: 340, height: 260), on: c)
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!), rotation: rotation)
        #expect(page.crop == .cropped, "xoay \(rotation): \(String(describing: page.crop))")
        let share = Double(page.width * page.height) / Double(ClothDesk.width * ClothDesk.height)
        #expect(abs(share - Self.sheetShare) < 0.05, "xoay \(rotation): trang chiếm \(share) khung, tờ giấy \(Self.sheetShare)")
    }

    /// Vật có chữ nằm trọn trong khung có thể là tấm thẻ đặt cạnh tờ giấy: bộ dò không đủ chắc. Vật nhỏ hơn hẳn tờ giấy
    /// nên không phải giấy tờ ngang cỡ: trang ra cắt theo gợi ý (tờ giấy) như ấn Cắt, ảnh gốc đi kèm.
    @Test func gadgetLyingWhollyInsideTheFrameLeavesTheSheetUnsure() throws {
        let c = ClothDesk.canvas()
        ClothDesk.form(dogEar: 170, on: c)
        ClothDesk.gadget(CGRect(x: 1080, y: 1215, width: 340, height: 190), on: c)
        try ClothDesk.expectCutBySuggestion(c, reason: .ambiguous, share: Self.sheetShare)
    }

    /// Vật bị khung cắt nhưng dính liền tờ giấy có thể là phần giấy bị nhận thiếu: bộ dò không đủ chắc. Trang ra cắt theo
    /// gợi ý (tờ giấy) như ấn Cắt, ảnh gốc đủ khung đi kèm để Cắt lại nếu vật đó đúng là một phần tờ giấy.
    @Test func gadgetTouchingTheSheetLeavesTheSheetUnsure() throws {
        let c = ClothDesk.canvas()
        ClothDesk.form(dogEar: 170, on: c)
        ClothDesk.gadget(CGRect(x: 1080, y: 1120, width: 340, height: 400), on: c)
        try ClothDesk.expectCutBySuggestion(c, reason: nil, share: Self.sheetShare)
    }

    /// Chữ viết thẳng lên mặt bàn, nằm trọn trong khung: không có vật nào bị khung cắt để bỏ qua, bộ dò không đủ chắc.
    /// Trang ra cắt theo gợi ý (tờ giấy) như ấn Cắt, ảnh gốc đi kèm.
    @Test func labelWrittenOnTheDeskLeavesTheSheetUnsure() throws {
        let c = ClothDesk.canvas()
        ClothDesk.form(on: c)
        ClothDesk.write("NHAN DAN BAN", at: CGPoint(x: 90, y: 40), size: 60, ink: (0.9, 0.9, 0.9), on: c)
        try ClothDesk.expectCutBySuggestion(c, reason: .ambiguous, share: Self.sheetShare)
    }

    @Test func twoComparableSheetsStillKeepTheWholePhoto() throws {
        let c = ClothDesk.canvas()
        ClothDesk.form(CGRect(x: 90, y: 220, width: 900, height: 1000), tilt: 1, on: c)
        ClothDesk.form(CGRect(x: 1080, y: 320, width: 760, height: 800), tilt: -2, on: c)
        #expect(try ClothDesk.crop(c) == .keptWhole(.ambiguous))
    }
}
