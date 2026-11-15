import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

/// Khay nhựa xanh nhạt có vành và góc bo tròn, đặt trên khăn tối, dựng bằng mã. Thẻ và chữ đều là giả.
enum TrayDesk {
    static let width = 1920, height = 1440
    /// Thành khay, từ mép ngoài vào tới sàn.
    static let wall: CGFloat = 96

    /// `tray` là mép ngoài của khay theo pixel khung, có thể vượt ra ngoài khung. `tint` là màu sàn ở phía sáng.
    static func canvas(tray: CGRect, tint: (CGFloat, CGFloat, CGFloat) = (0.7, 0.89, 0.84)) -> CGContext {
        let c = ClothDesk.canvas()
        // Vành sáng trên cùng, thành khay tối, rồi sàn nhạt màu sáng dần sang một phía như ảnh thật.
        c.setFillColor(red: 0.86, green: 0.97, blue: 0.95, alpha: 1)
        c.addPath(CGPath(roundedRect: tray, cornerWidth: 110, cornerHeight: 110, transform: nil))
        c.fillPath()
        c.setFillColor(red: tint.0 * 0.45, green: tint.1 * 0.45, blue: tint.2 * 0.45, alpha: 1)
        c.addPath(CGPath(roundedRect: tray.insetBy(dx: 14, dy: 14), cornerWidth: 98, cornerHeight: 98, transform: nil))
        c.fillPath()
        let floor = tray.insetBy(dx: wall, dy: wall)
        c.saveGState()
        c.addPath(CGPath(roundedRect: floor, cornerWidth: 40, cornerHeight: 40, transform: nil))
        c.clip()
        let dim: CGFloat = 0.8
        let colours = [CGColor(red: tint.0, green: tint.1, blue: tint.2, alpha: 1),
                       CGColor(red: tint.0 * dim, green: tint.1 * dim, blue: tint.2 * dim, alpha: 1)] as CFArray
        let gradient = CGGradient(colorsSpace: CGColorSpace(name: CGColorSpace.sRGB)!, colors: colours, locations: [0, 1])!
        c.drawLinearGradient(gradient, start: CGPoint(x: floor.minX, y: 0), end: CGPoint(x: floor.maxX, y: 0),
                             options: [.drawsBeforeStartLocation, .drawsAfterEndLocation])
        // Đốm li ti trên nhựa.
        var random = SeededGenerator(seed: 23)
        c.setFillColor(red: 0.5, green: 0.52, blue: 0.42, alpha: 0.6)
        for _ in 0..<2400 {
            let side = CGFloat.random(in: 1.5...3.5, using: &random)
            c.fillEllipse(in: CGRect(x: CGFloat.random(in: floor.minX...floor.maxX, using: &random),
                                     y: CGFloat.random(in: floor.minY...floor.maxY, using: &random), width: side, height: side))
        }
        c.restoreGState()
        return c
    }

    /// Mép thẻ theo pixel khung khi đặt thẳng: khổ ID-1, cạnh dài `long`.
    static func cardRect(center: CGPoint, long: CGFloat = 430) -> CGRect {
        CGRect(x: center.x - long / 2, y: center.y - long / 1.586 / 2, width: long, height: long / 1.586)
    }

    /// Thẻ căn cước giả: nền kem xanh, viền đỏ sát mép (mất viền là cắt lẹm), ô ảnh và vài dòng chữ đọc được.
    static func card(center: CGPoint, long: CGFloat = 430, tilt: CGFloat = 0, on c: CGContext) {
        let rect = cardRect(center: .zero, long: long)
        c.saveGState()
        c.translateBy(x: center.x, y: center.y)
        c.rotate(by: tilt * .pi / 180)
        c.setFillColor(red: 0.9, green: 0.93, blue: 0.9, alpha: 1)
        c.addPath(CGPath(roundedRect: rect, cornerWidth: 20, cornerHeight: 20, transform: nil))
        c.fillPath()
        c.setStrokeColor(red: 0.85, green: 0.05, blue: 0.05, alpha: 1)
        c.setLineWidth(8)
        c.addPath(CGPath(roundedRect: rect.insetBy(dx: 10, dy: 10), cornerWidth: 14, cornerHeight: 14, transform: nil))
        c.strokePath()
        c.setFillColor(red: 0.35, green: 0.4, blue: 0.48, alpha: 1)
        c.fill(CGRect(x: rect.minX + 30, y: rect.minY + 40, width: long * 0.24, height: long * 0.32))
        let size = long * 0.052
        for (index, line) in ["THE MAU KIEM THU", "So 000000000000", "Ho ten NGUYEN VAN A", "Que quan Thu Nghiem"].enumerated() {
            ClothDesk.write(line, at: CGPoint(x: rect.minX + long * 0.36, y: rect.maxY - long * (0.14 + 0.1 * CGFloat(index))), size: size, on: c)
        }
        c.restoreGState()
    }

    /// Trang sổ hồng giả: nền hồng có hoa văn chéo mờ, viền in gần mép và vài dòng chữ.
    static func pinkPage(_ rect: CGRect, tilt: CGFloat = 1, on c: CGContext) {
        c.saveGState()
        c.translateBy(x: rect.midX, y: rect.midY)
        c.rotate(by: tilt * .pi / 180)
        let page = CGRect(x: -rect.width / 2, y: -rect.height / 2, width: rect.width, height: rect.height)
        c.setFillColor(red: 0.93, green: 0.76, blue: 0.74, alpha: 1)
        c.fill(page)
        c.saveGState()
        c.clip(to: page)
        c.setStrokeColor(red: 0.86, green: 0.62, blue: 0.62, alpha: 1)
        c.setLineWidth(2)
        for offset in stride(from: -rect.height, to: rect.width, by: 18) {
            c.move(to: CGPoint(x: page.minX + offset, y: page.minY))
            c.addLine(to: CGPoint(x: page.minX + offset + rect.height, y: page.maxY))
        }
        c.strokePath()
        c.restoreGState()
        c.setStrokeColor(red: 0.7, green: 0.25, blue: 0.25, alpha: 1)
        c.setLineWidth(6)
        c.stroke(page.insetBy(dx: 36, dy: 36))
        let size = rect.height * 0.05
        for (index, line) in ["GIAY CHUNG NHAN MAU THU", "Thua dat so 12 to ban do so 3", "Dien tich 120 met vuong", "Hinh thuc su dung rieng"].enumerated() {
            ClothDesk.write(line, at: CGPoint(x: page.minX + rect.width * 0.1, y: page.maxY - rect.height * (0.2 + 0.16 * CGFloat(index))), size: size, on: c)
        }
        c.restoreGState()
    }

    /// Bàn tay giả: một mảng màu da trơn.
    static func hand(_ rect: CGRect, on c: CGContext) {
        c.setFillColor(red: 0.8, green: 0.62, blue: 0.5, alpha: 1)
        c.fillEllipse(in: rect)
    }

    /// Phần diện tích của `inner` nằm trong `quad`, và ngược lại `quad` so với hình chữ nhật `inner` (pixel khung, gốc dưới trái).
    static func covers(_ quad: CropQuad, _ inner: CGRect) -> Bool {
        let w = CGFloat(width), h = CGFloat(height)
        let target = CropQuad(topLeft: CGPoint(x: inner.minX / w, y: inner.maxY / h), topRight: CGPoint(x: inner.maxX / w, y: inner.maxY / h),
                              bottomRight: CGPoint(x: inner.maxX / w, y: inner.minY / h), bottomLeft: CGPoint(x: inner.minX / w, y: inner.minY / h))
        return quad.covers(target) >= 0.9 && quad.area <= 1.5 * target.area
    }
}

@Suite struct ContainerTests {
    /// Khay lớn hơn khung ở hai phía, vành hiện ở hai phía kia.
    private static let cut = CGRect(x: 60, y: -180, width: 2100, height: 1560)
    /// Khay vừa kín khung: bốn vành nằm sát bốn mép khung.
    private static let flush = CGRect(x: 8, y: 8, width: 1904, height: 1424)
    /// Khay nằm trọn trong khung, cách mép khung.
    private static let inside = CGRect(x: 150, y: 110, width: 1620, height: 1220)
    private static let centre = CGPoint(x: 900, y: 700)

    /// Ảnh thật 10/11/2026: thẻ căn cước trong khay nhựa. Khay là hình chữ nhật lớn và rõ nhất nên từng được chọn thay tấm thẻ,
    /// rồi bị từ chối vì chạm mép khung, hoặc bị cắt ra nguyên cả khay.
    @Test(arguments: [0, 90, 180, 270])
    func cardInATrayCutByTheFrameIsTheDocument(rotation: Int) throws {
        for tray in [Self.cut, Self.flush, Self.inside] {
            let c = TrayDesk.canvas(tray: tray)
            TrayDesk.card(center: Self.centre, tilt: -8, on: c)
            let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!), rotation: rotation)
            #expect(page.crop == .cropped, "khay \(tray), xoay \(rotation): \(String(describing: page.crop))")
            let share = Double(page.width * page.height) / Double(TrayDesk.width * TrayDesk.height)
            #expect(share > 0.03 && share < 0.07, "khay \(tray), xoay \(rotation): trang chiếm \(share) khung, thẻ chiếm 0,042")
            #expect(try FakeDesk.redBorderSides(page.data) == 4, "khay \(tray), xoay \(rotation): mất mép thẻ")
        }
    }

    @Test func analyzerReturnsTheCardNotTheTray() {
        let c = TrayDesk.canvas(tray: Self.cut)
        TrayDesk.card(center: Self.centre, on: c)
        let analysis = DocumentCrop.analyze(c.makeImage()!)
        let quad = analysis.quad
        #expect(quad.map { TrayDesk.covers($0, TrayDesk.cardRect(center: Self.centre)) } == true, "\(String(describing: analysis))")
    }

    /// Giấy tờ lớn hơn tấm thẻ nhiều lần (tờ đơn trắng, trang sổ hồng) nằm trong khay có vành: vẫn là giấy tờ đó, không phải cái khay.
    @Test(arguments: [false, true])
    func sheetLyingInARimmedTrayIsTheDocument(pink: Bool) throws {
        let sheet = CGRect(x: 420, y: 330, width: 1000, height: 700)
        let expected = Double(sheet.width * sheet.height) / Double(TrayDesk.width * TrayDesk.height)
        for tray in [Self.cut, Self.flush, Self.inside] {
            let c = TrayDesk.canvas(tray: tray)
            if pink { TrayDesk.pinkPage(sheet, on: c) } else { ClothDesk.form(sheet, tilt: 2, on: c) }
            let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!))
            #expect(page.crop == .cropped, "khay \(tray): \(String(describing: page.crop))")
            let share = Double(page.width * page.height) / Double(TrayDesk.width * TrayDesk.height)
            #expect(abs(share - expected) < 0.03, "khay \(tray): trang chiếm \(share) khung, tờ giấy \(expected)")
        }
    }

    /// Bàn tay che 15–25 % tấm thẻ: hoặc vẫn ra tấm thẻ, hoặc từ chối, nhưng không bao giờ chỉ vào cái khay.
    @Test(arguments: [CGRect(x: 1010, y: 520, width: 250, height: 210), CGRect(x: 840, y: 480, width: 150, height: 300),
                      CGRect(x: 560, y: 560, width: 240, height: 170)])
    func handOverTheCardNeverPointsAtTheTray(hand: CGRect) {
        for tray in [Self.cut, Self.flush, Self.inside] {
            let c = TrayDesk.canvas(tray: tray)
            TrayDesk.card(center: Self.centre, on: c)
            TrayDesk.hand(hand, on: c)
            let analysis = DocumentCrop.analyze(c.makeImage()!)
            for quad in [analysis.quad, analysis.suggestion].compactMap({ $0 }) {
                #expect(quad.area < 0.2, "khay \(tray), tay \(hand): chỉ vào khay, \(String(describing: analysis))")
            }
            #expect(analysis.reason != .touchesFrame && analysis.reason != .fillsFrame, "khay \(tray), tay \(hand): \(String(describing: analysis.reason))")
        }
    }

    /// Khay trống không phải giấy: không cắt gì.
    @Test func emptyTrayIsNotCropped() throws {
        for tray in [Self.cut, Self.flush, Self.inside] {
            let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(TrayDesk.canvas(tray: tray).makeImage()!))
            guard case .keptWhole = page.crop else {
                Issue.record("khay trống \(tray) mà vẫn cắt: \(String(describing: page.crop))")
                continue
            }
        }
    }

    /// Tờ đơn có chữ in bị mép khung cắt vẫn là tờ giấy chạm mép (không đủ chắc), kể cả khi trên trang có một ô đặc trông
    /// như tấm thẻ. Trang ra cắt theo gợi ý như ấn Cắt (15/11/2026): phần tờ đơn còn trong khung, mép phải dừng ở mép khung,
    /// không theo ô đặc; ảnh gốc đủ khung đi kèm.
    @Test(arguments: [false, true])
    func printedSheetRunningOffTheFrameIsCutAtTheFrameEdge(block: Bool) throws {
        let c = ClothDesk.canvas()
        let sheet = CGRect(x: 760, y: 260, width: 1400, height: 900)
        ClothDesk.form(sheet, tilt: 0, on: c)
        if block {
            c.setFillColor(red: 0.35, green: 0.4, blue: 0.48, alpha: 1)
            c.fill(CGRect(x: sheet.minX + 520, y: sheet.minY + 90, width: 260, height: 180))
        }
        let data = try FakeDesk.jpeg(c.makeImage()!)
        #expect(DocumentCrop.analyze(try #require(ImageTools.decode(data, maxEdge: 8192))).reason == .touchesFrame)
        let page = try ScanImport.payload(fromImage: data)
        #expect(page.crop == .cropped)
        #expect(page.original != nil)
        let visible = Double((TrayDesk.width - 760) * 900) / Double(TrayDesk.width * TrayDesk.height)
        let share = Double(page.width * page.height) / Double(TrayDesk.width * TrayDesk.height)
        #expect(abs(share - visible) < 0.06, "trang chiếm \(share) khung, phần tờ đơn trong khung \(visible)")
    }

    /// Tờ đơn gần kín khung, một cạnh bị khung cắt, vẫn được cắt ra nguyên tờ như trước: ô đặc trên trang không kéo khung cắt vào nó.
    @Test func nearlyFullFrameSheetWithABlockIsStillCutWhole() throws {
        let c = ClothDesk.canvas()
        let sheet = CGRect(x: 240, y: 160, width: 1800, height: 1100)
        ClothDesk.form(sheet, tilt: 0, on: c)
        c.setFillColor(red: 0.35, green: 0.4, blue: 0.48, alpha: 1)
        c.fill(CGRect(x: 1300, y: 300, width: 260, height: 180))
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!))
        #expect(page.crop == .cropped)
        #expect(Double(page.width * page.height) > 0.6 * Double(TrayDesk.width * TrayDesk.height), "\(page.width)×\(page.height)")
    }

    /// Thẻ đặt trên tờ đơn có chữ nằm trọn trong khung: tờ đơn có nét in của riêng nó nên không phải nền. Không bao giờ
    /// tự cắt riêng tấm thẻ.
    @Test(arguments: [0.0, 12.0])
    func cardLyingOnAPrintedSheetIsNeverCutOutAlone(tilt: Double) throws {
        let c = ClothDesk.canvas()
        ClothDesk.form(on: c)
        TrayDesk.card(center: CGPoint(x: 1250, y: 420), long: 500, tilt: CGFloat(tilt), on: c)
        let page = try ScanImport.payload(fromImage: FakeDesk.jpeg(c.makeImage()!))
        if page.crop == .cropped {
            #expect(Double(page.width * page.height) > 0.4 * Double(TrayDesk.width * TrayDesk.height), "cắt riêng tấm thẻ: \(page.width)×\(page.height)")
        }
    }

    /// Bản đo màu cho khung vẽ trực tiếp: khay là nền, tờ đơn có chữ và tấm thẻ thì không.
    @Test func backdropCheckSeparatesTheTrayFromPaper() {
        let w = CGFloat(TrayDesk.width), h = CGFloat(TrayDesk.height)
        func quad(_ r: CGRect) -> CropQuad {
            func clamp(_ v: CGFloat) -> CGFloat { min(max(v, 0), 1) }
            return CropQuad(topLeft: CGPoint(x: clamp(r.minX / w), y: clamp(r.maxY / h)), topRight: CGPoint(x: clamp(r.maxX / w), y: clamp(r.maxY / h)),
                            bottomRight: CGPoint(x: clamp(r.maxX / w), y: clamp(r.minY / h)), bottomLeft: CGPoint(x: clamp(r.minX / w), y: clamp(r.minY / h)))
        }
        var c = TrayDesk.canvas(tray: Self.cut)
        TrayDesk.card(center: Self.centre, on: c)
        #expect(DocumentCrop.isBackdrop(quad(Self.cut), in: c.makeImage()!))
        #expect(!DocumentCrop.isBackdrop(quad(TrayDesk.cardRect(center: Self.centre)), in: c.makeImage()!), "tấm thẻ không phải nền")
        // Khay nằm trọn trong khung vẫn là nền nhờ có vành.
        c = TrayDesk.canvas(tray: Self.inside)
        TrayDesk.card(center: Self.centre, on: c)
        #expect(DocumentCrop.isBackdrop(quad(Self.inside), in: c.makeImage()!))
        c = ClothDesk.canvas()
        ClothDesk.form(tilt: 0, on: c)
        #expect(!DocumentCrop.isBackdrop(quad(ClothDesk.sheet), in: c.makeImage()!), "tờ đơn trong khung")
        c = ClothDesk.canvas()
        let sheet = CGRect(x: 240, y: 160, width: 1800, height: 1100)
        ClothDesk.form(sheet, tilt: 0, on: c)
        #expect(!DocumentCrop.isBackdrop(quad(sheet), in: c.makeImage()!), "tờ đơn bị khung cắt")
    }
}
