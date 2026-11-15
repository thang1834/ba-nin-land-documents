import CoreGraphics
import CoreText
import Foundation
import Testing
@testable import SmartDocCore

/// Cảnh giả cho các lần giữ toàn ảnh nhầm đo được trên khung hình thật ngày 11/11/2026: ảnh iPhone qua mã QR chụp tờ giấy
/// trên bàn gỗ có vài vật ở mép khung, cuốn sổ mở trên Camera trên bàn, và tờ giấy đặt sát mép khung. Mọi chữ là chữ giả.
enum WoodDesk {
    static let width = ClothDesk.width, height = ClothDesk.height
    static let sheet = CGRect(x: 200, y: 170, width: 1380, height: 1000)
    static let sheetShare = Double(sheet.width * sheet.height) / Double(width * height)

    /// Mặt bàn gỗ có vân, một mảng vải xanh và một hộp vàng thò vào từ mép khung, không chạm tờ giấy.
    static func canvas(clutter: Bool = true) -> CGContext {
        let c = ClothDesk.canvas((0.36, 0.22, 0.13))
        guard clutter else { return c }
        c.setFillColor(red: 0.35, green: 0.45, blue: 0.6, alpha: 1)
        c.fillEllipse(in: CGRect(x: 1700, y: 300, width: 500, height: 900))
        c.setFillColor(red: 0.9, green: 0.75, blue: 0.1, alpha: 1)
        c.fill(CGRect(x: 1750, y: -40, width: 300, height: 260))
        return c
    }

    /// Vết xước sáng trên mặt gỗ: vài cụm nét ngắn xếp thành hàng, thứ bộ dò vùng chữ coi là chữ mà bộ đọc không đọc ra.
    static func scratch(at origin: CGPoint, seed: UInt64, clusters: Int = 4, on c: CGContext) {
        var random = SeededGenerator(seed: seed)
        c.setStrokeColor(red: 0.88, green: 0.84, blue: 0.75, alpha: 1)
        c.setLineWidth(3)
        for cluster in 0..<clusters {
            let x = origin.x + CGFloat(cluster) * 26
            for _ in 0..<4 {
                c.move(to: CGPoint(x: x + CGFloat.random(in: 0...18, using: &random), y: origin.y + CGFloat.random(in: 0...28, using: &random)))
                c.addLine(to: CGPoint(x: x + CGFloat.random(in: 0...18, using: &random), y: origin.y + CGFloat.random(in: 0...28, using: &random)))
            }
        }
        c.strokePath()
    }

    /// Cuốn sổ đang mở: trang trắng có chữ bên trái, bìa đỏ chữ vàng bên phải, mép ngoài của bìa vênh vào trong `bow` pixel.
    static func booklet(bow: CGFloat, on c: CGContext) {
        let left = CGRect(x: 150, y: 200, width: 800, height: 1040)
        ClothDesk.form(left, tilt: 0, on: c)
        let right = CGRect(x: left.maxX, y: left.minY - 6, width: left.width, height: left.height + 10)
        c.setFillColor(red: 0.82, green: 0.1, blue: 0.12, alpha: 1)
        c.beginPath()
        c.move(to: CGPoint(x: right.minX, y: right.minY))
        c.addLine(to: CGPoint(x: right.maxX, y: right.minY))
        c.addQuadCurve(to: CGPoint(x: right.maxX, y: right.maxY), control: CGPoint(x: right.maxX - 2 * bow, y: right.midY))
        c.addLine(to: CGPoint(x: right.minX, y: right.maxY))
        c.closePath()
        c.fillPath()
        ClothDesk.write("GIAY KIEM THU", at: CGPoint(x: right.minX + 150, y: right.midY + 40), size: 46, ink: (0.95, 0.8, 0.2), on: c)
        ClothDesk.write("MAU THU NGHIEM", at: CGPoint(x: right.minX + 90, y: right.midY - 40), size: 64, ink: (0.95, 0.8, 0.2), on: c)
    }

    static let bookletShare = Double(1600 * 1045) / Double(width * height)

    static func decoded(_ c: CGContext) throws -> CGImage {
        try #require(ImageTools.decode(try FakeDesk.jpeg(c.makeImage()!), maxEdge: 8192))
    }

    static func box(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat) -> CropQuad {
        CropQuad(topLeft: CGPoint(x: x, y: y + h), topRight: CGPoint(x: x + w, y: y + h),
                 bottomRight: CGPoint(x: x + w, y: y), bottomLeft: CGPoint(x: x, y: y))
    }
}

@Suite struct ScratchOnTheDeskTests {
    /// Ảnh iPhone qua mã QR, 11/11/2026: vết xước và vân gỗ sát mép tờ giấy bị bộ dò vùng chữ coi là chữ ngoài tờ giấy,
    /// và app giữ toàn ảnh với lý do "nhiều vật giống giấy" dù bốn cạnh giấy tách rõ khỏi bàn.
    @Test(arguments: [1, 3] as [UInt64])
    func sheetIsCutDespiteAScratchNextToItsEdge(seed: UInt64) throws {
        let c = WoodDesk.canvas()
        ClothDesk.form(WoodDesk.sheet, tilt: 2, on: c)
        WoodDesk.scratch(at: CGPoint(x: 600, y: 1178), seed: seed, on: c)
        let image = try WoodDesk.decoded(c)
        // Cảnh này chỉ có nghĩa khi bộ dò vùng chữ thật sự coi vết xước là chữ.
        let regions = try DocumentCrop.detectedTextRegions(in: image)
        let mark = try #require(regions.first { $0.allSatisfy { $0.y > 0.8 && $0.x > 0.25 && $0.x < 0.45 } }, "bộ dò không thấy vết xước: \(regions.count) vùng")
        #expect(!StrayText.reads(mark, in: image), "vết xước không được đọc ra chữ")
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!))
        #expect(page.crop == .cropped, "seed \(seed): \(String(describing: page.crop))")
        let share = Double(page.width * page.height) / Double(WoodDesk.width * WoodDesk.height)
        #expect(abs(share - WoodDesk.sheetShare) < 0.05, "trang chiếm \(share) khung, tờ giấy \(WoodDesk.sheetShare)")
    }

    /// Chữ đọc được nằm sát mép tờ giấy vẫn có thể là chữ của trang lớn hơn: bộ dò không đủ chắc. Chữ in ngược gương hay
    /// xoay ngang cũng vậy, vì ảnh được phân tích trước khi app xoay theo chiều chữ. Trang ra cắt theo gợi ý (tờ giấy) như
    /// ấn Cắt, ảnh gốc đi kèm để Về ảnh gốc nếu chữ đó đúng là của trang lớn hơn.
    @Test(arguments: [false, true])
    func legibleWordNextToTheEdgeLeavesTheSheetUnsure(mirrored: Bool) throws {
        let c = WoodDesk.canvas()
        ClothDesk.form(WoodDesk.sheet, tilt: 2, on: c)
        c.saveGState()
        if mirrored {
            c.translateBy(x: 1360, y: 0)
            c.scaleBy(x: -1, y: 1)
        }
        ClothDesk.write(mirrored ? "FRGS" : "KIEM", at: CGPoint(x: 600, y: 1178), size: 30, ink: (0.85, 0.8, 0.7), on: c)
        c.restoreGState()
        try ClothDesk.expectCutBySuggestion(c, reason: .ambiguous, share: WoodDesk.sheetShare)
    }

    @Test(arguments: [0, 90, 180, 270])
    func readerFindsRealTextInEveryTurn(rotation: Int) throws {
        let c = WoodDesk.canvas(clutter: false)
        ClothDesk.write("KIEM THU 2026", at: CGPoint(x: 700, y: 700), size: 44, ink: (0.9, 0.88, 0.8), on: c)
        let image = try #require(ImageTools.rotated(try WoodDesk.decoded(c), degrees: rotation))
        let word = WoodDesk.box(700.0 / 1920, 690.0 / 1440, 330.0 / 1920, 56.0 / 1440).rotated(clockwise: rotation).corners
        #expect(StrayText.reads(word, in: image), "xoay \(rotation)")
        // Mặt gỗ trống ở góc khung không có chữ nào.
        #expect(!StrayText.reads(WoodDesk.box(0.05, 0.05, 0.12, 0.04).corners, in: image), "xoay \(rotation): vân gỗ")
    }

    // Cổng chữ với vùng chữ và bộ đọc tiêm vào: không phụ thuộc Vision.
    private static let quad = WoodDesk.box(0.2, 0.2, 0.6, 0.6)
    /// Vùng nhỏ ngay trên mép trên của tứ giác, diện tích 0,0006 khung.
    private static func mark(_ x: CGFloat = 0.4) -> [CGPoint] { WoodDesk.box(x, 0.81, 0.03, 0.02).corners }

    @Test func aFewUnreadableMarksNearATrustedSheetDoNotBlock() {
        #expect(!DocumentCrop.textLeaves(Self.quad, trusted: true, unreadable: { _ in true }, lines: { [Self.mark()] }))
        #expect(!DocumentCrop.textLeaves(Self.quad, trusted: true, unreadable: { _ in true }, lines: { [Self.mark(0.3), Self.mark(0.5), Self.mark(0.7)] }))
        // Vùng bị tứ giác cắt ngang (vết sờn ở mép bìa) cũng là vết khi không đọc ra chữ.
        let straddling = WoodDesk.box(0.4, 0.79, 0.03, 0.02).corners
        #expect(!DocumentCrop.textLeaves(Self.quad, trusted: true, unreadable: { _ in true }, lines: { [straddling] }))
    }

    @Test func marksStillBlockWhenReadableUntrustedTooManyOrLarge() {
        #expect(DocumentCrop.textLeaves(Self.quad, trusted: true, unreadable: { _ in false }, lines: { [Self.mark()] }), "đọc được")
        #expect(DocumentCrop.textLeaves(Self.quad, trusted: true, lines: { [Self.mark()] }), "không có bộ đọc thì như trước")
        #expect(DocumentCrop.textLeaves(Self.quad, trusted: false, unreadable: { _ in true }, lines: { [Self.mark()] }), "tứ giác chưa chắc")
        #expect(DocumentCrop.textLeaves(Self.quad, trusted: true, unreadable: { _ in true },
                                        lines: { [Self.mark(0.25), Self.mark(0.4), Self.mark(0.55), Self.mark(0.7)] }), "quá nhiều vết")
        // Một trong các vùng đọc được thì cả cụm vẫn chặn.
        #expect(DocumentCrop.textLeaves(Self.quad, trusted: true, unreadable: { $0[0].x < 0.45 }, lines: { [Self.mark(0.3), Self.mark(0.5)] }))
        let line = WoodDesk.box(0.3, 0.81, 0.2, 0.02).corners
        #expect(DocumentCrop.textLeaves(Self.quad, trusted: true, unreadable: { _ in true }, lines: { [line] }), "cả một dòng chữ")
    }
}

@Suite struct OpenBookletTests {
    /// Khung Camera trên bàn 09/11/2026, chỉ là tọa độ: bộ nhận hình chữ nhật thấy từng trang của cuốn sổ mở, bộ nhận tài
    /// liệu thấy cả cuốn nhưng bìa vênh nên cạnh thẳng của nó không bám mép giấy. Hai trang từng tranh nhau thành "nhiều vật".
    private static let left = CropQuad(topLeft: CGPoint(x: 0.026, y: 0.941), topRight: CGPoint(x: 0.486, y: 0.924),
                                       bottomRight: CGPoint(x: 0.483, y: 0.123), bottomLeft: CGPoint(x: 0.034, y: 0.115))
    private static let right = CropQuad(topLeft: CGPoint(x: 0.495, y: 0.926), topRight: CGPoint(x: 0.940, y: 0.928),
                                        bottomRight: CGPoint(x: 0.936, y: 0.114), bottomLeft: CGPoint(x: 0.495, y: 0.124))
    private static let whole = CropQuad(topLeft: CGPoint(x: 0.035, y: 0.941), topRight: CGPoint(x: 0.965, y: 0.938),
                                        bottomRight: CGPoint(x: 0.958, y: 0.102), bottomLeft: CGPoint(x: 0.035, y: 0.113))

    @Test func pagesOfAnOpenBookletTileTheWholeDocument() {
        #expect(DocumentCrop.isTiled(Self.whole, by: [Self.left, Self.right]))
        // Như bản trước: cả cuốn không qua được phép đo mép thì hai trang tranh nhau.
        let before = DocumentCrop.decide([Self.left, Self.right, Self.whole], edgesClear: { $0 != Self.whole })
        #expect(before.quad == nil && before.reason == .ambiguous)
        // Cả cuốn được tính là mép rõ thì hai trang chỉ là chi tiết của nó.
        let after = DocumentCrop.decide([Self.left, Self.right, Self.whole], edgesClear: { _ in true })
        #expect(after.quad != nil && after.suggestion == Self.whole)
    }

    @Test func partsThatDoNotFillTheWholeAreNotPages() {
        #expect(!DocumentCrop.isTiled(Self.whole, by: [Self.left]), "chỉ một trang")
        #expect(!DocumentCrop.isTiled(Self.whole, by: []))
        // Hai tấm thẻ nằm cách nhau trong một vùng lớn: không lát kín.
        let big = WoodDesk.box(0.05, 0.1, 0.9, 0.8)
        #expect(!DocumentCrop.isTiled(big, by: [WoodDesk.box(0.08, 0.2, 0.3, 0.6), WoodDesk.box(0.62, 0.2, 0.3, 0.6)]))
        // Hai ô kề nhau giữa một trang lớn (hai cột của một bảng in) chung một cạnh nhưng không lát kín trang.
        #expect(!DocumentCrop.isTiled(big, by: [WoodDesk.box(0.3, 0.3, 0.15, 0.3), WoodDesk.box(0.45, 0.3, 0.15, 0.3)]), "hai ô kề nhau")
        // Hai tờ giấy rời đặt cạnh nhau, cách nhau một dải bàn: lát đủ diện tích nhưng không chung nếp gấp.
        #expect(!DocumentCrop.isTiled(big, by: [WoodDesk.box(0.05, 0.1, 0.42, 0.8), WoodDesk.box(0.53, 0.1, 0.42, 0.8)]), "cách nhau 6 % khung")
        // Sát nhau nhưng lệch cỡ: chỉ một góc gần nhau, không phải một cạnh chung.
        #expect(!DocumentCrop.isTiled(big, by: [WoodDesk.box(0.05, 0.1, 0.45, 0.8), WoodDesk.box(0.51, 0.1, 0.44, 0.66)]), "lệch cỡ")
        // Trang nằm phần lớn ngoài vùng của bộ nhận tài liệu không phải trang của nó.
        #expect(!DocumentCrop.isTiled(Self.left, by: [Self.left, Self.right]))
        // Ảnh chân dung và ô chữ trong một tấm thẻ không lát kín tấm thẻ.
        let card = WoodDesk.box(0.2, 0.2, 0.6, 0.5)
        #expect(!DocumentCrop.isTiled(card, by: [WoodDesk.box(0.23, 0.3, 0.15, 0.3), WoodDesk.box(0.45, 0.3, 0.3, 0.1)]))
    }

    /// Cả cảnh qua Vision: cuốn sổ mở có bìa vênh được cắt thành một trang gồm cả hai nửa.
    @Test(arguments: [0, 30, 50] as [CGFloat])
    func openBookletIsCutAsOnePage(bow: CGFloat) throws {
        let c = ClothDesk.canvas((0.2, 0.1, 0.08))
        WoodDesk.booklet(bow: bow, on: c)
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!))
        #expect(page.crop == .cropped, "vênh \(bow): \(String(describing: page.crop))")
        let share = Double(page.width * page.height) / Double(WoodDesk.width * WoodDesk.height)
        #expect(abs(share - WoodDesk.bookletShare) < 0.05, "vênh \(bow): trang chiếm \(share) khung, cuốn sổ \(WoodDesk.bookletShare)")
    }
}

@Suite struct SheetNearTheFrameTests {
    private static func scene(gap: CGFloat, tilt: CGFloat = 0) -> CGContext {
        let c = WoodDesk.canvas(clutter: false)
        ClothDesk.form(CGRect(x: gap, y: 200, width: 1380, height: 1000), tilt: tilt, on: c)
        return c
    }

    private static let share = Double(1380 * 1000) / Double(WoodDesk.width * WoodDesk.height)

    /// Tờ giấy nằm trọn trong khung, mép trái cách mép khung 10–15 pixel (0,5–0,8 % chiều rộng): từng bị báo "giấy chạm
    /// mép khung, có thể bị thiếu" dù dải mặt bàn giữa giấy và mép khung thấy rõ.
    @Test(arguments: [(15, 0), (10, 0), (15, 0.5)] as [(CGFloat, CGFloat)])
    func sheetLyingJustInsideTheFrameIsCut(gap: CGFloat, tilt: CGFloat) throws {
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(Self.scene(gap: gap, tilt: tilt).makeImage()!))
        #expect(page.crop == .cropped, "cách \(gap), xiên \(tilt): \(String(describing: page.crop))")
        let share = Double(page.width * page.height) / Double(WoodDesk.width * WoodDesk.height)
        #expect(abs(share - Self.share) < 0.04, "cách \(gap): trang chiếm \(share) khung, tờ giấy \(Self.share)")
    }

    /// Giấy chạm đúng mép khung, chỉ cách một hai pixel, hay đã ra ngoài khung thì vẫn báo chạm mép (không đủ chắc). Trang
    /// ra cắt theo gợi ý như ấn Cắt (15/11/2026): đúng phần tờ giấy còn trong khung, ảnh gốc đủ khung đi kèm.
    @Test(arguments: [2, 0, -60] as [CGFloat])
    func sheetReachingOrLeavingTheFrameIsCutAtTheFrameEdge(gap: CGFloat) throws {
        let data = try FakeDesk.jpeg(Self.scene(gap: gap).makeImage()!)
        let analysis = DocumentCrop.analyze(try #require(ImageTools.decode(data, maxEdge: 8192)))
        #expect(analysis.quad == nil && analysis.reason == .touchesFrame, "cách \(gap): \(String(describing: analysis.reason))")
        let page = try ScanImport.payload(fromImage: data)
        #expect(page.crop == .cropped, "cách \(gap): \(String(describing: page.crop))")
        #expect(page.original != nil)
        let visible = Double((1380 + min(gap, 0)) * 1000) / Double(WoodDesk.width * WoodDesk.height)
        let share = Double(page.width * page.height) / Double(WoodDesk.width * WoodDesk.height)
        #expect(abs(share - visible) < 0.05, "cách \(gap): trang chiếm \(share) khung, phần tờ giấy trong khung \(visible)")
    }

    @Test func marginMeasuresTheStripOfDeskAtTheFrame() throws {
        let image = try WoodDesk.decoded(Self.scene(gap: 15))
        // Tứ giác như bộ nhận tài liệu trả về: cạnh trái dán vào mép khung.
        let clamped = WoodDesk.box(0.007, 200.0 / 1440, 1388.0 / 1920, 1000.0 / 1440)
        let settled = try #require(FrameMargin.settled(clamped, in: image))
        for corner in [settled.topLeft, settled.bottomLeft] {
            #expect(abs(corner.x * 1920 - 15) <= 2.5, "góc trái ở \(corner.x * 1920) px, mép giấy ở 15 px")
        }
        // Các góc không sát mép khung giữ nguyên.
        #expect(settled.topRight == clamped.topRight && settled.bottomRight == clamped.bottomRight)
        // Tứ giác không sát mép nào thì không có gì để đo.
        #expect(FrameMargin.settled(WoodDesk.box(0.2, 0.2, 0.5, 0.5), in: image) == nil)
    }

    @Test func marginRejectsPaperThatReachesTheFrame() throws {
        // Giấy ra ngoài khung bên trái: tại mép khung là màu giấy, không phải màu bàn.
        let cut = try WoodDesk.decoded(Self.scene(gap: -60))
        #expect(FrameMargin.settled(WoodDesk.box(0.004, 200.0 / 1440, 1316.0 / 1920, 1000.0 / 1440), in: cut) == nil)
        // Trang bị khung cắt có đường kẻ in cách mép khung 20 pixel: lề trắng trước đường kẻ trông như một dải nền, nhưng
        // không giống mặt bàn ở các cạnh khác.
        let c = Self.scene(gap: -60)
        c.setFillColor(red: 0.1, green: 0.1, blue: 0.12, alpha: 1)
        c.fill(CGRect(x: 20, y: 200, width: 6, height: 1000))
        let ruled = try WoodDesk.decoded(c)
        #expect(FrameMargin.settled(WoodDesk.box(0.004, 200.0 / 1440, 1316.0 / 1920, 1000.0 / 1440), in: ruled) == nil)
        // Giấy kín khung: không còn cạnh nào có nền để biết màu bàn.
        let full = ClothDesk.canvas((0.93, 0.93, 0.91), grain: false)
        #expect(FrameMargin.settled(WoodDesk.box(0.004, 0.004, 0.992, 0.88), in: try WoodDesk.decoded(full)) == nil)
    }
}
