import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore

@Suite struct StrayTextTests {
    /// Tứ giác theo hình chữ nhật pixel của khung 1920×1440, gốc dưới trái như `CropQuad`.
    private func quad(_ rect: CGRect) -> CropQuad {
        let w = CGFloat(ClothDesk.width), h = CGFloat(ClothDesk.height)
        return CropQuad(topLeft: CGPoint(x: rect.minX / w, y: rect.maxY / h), topRight: CGPoint(x: rect.maxX / w, y: rect.maxY / h),
                        bottomRight: CGPoint(x: rect.maxX / w, y: rect.minY / h), bottomLeft: CGPoint(x: rect.minX / w, y: rect.minY / h))
    }

    private func region(_ rect: CGRect) -> [CGPoint] { quad(rect).corners }

    private func stray(_ c: CGContext, sheet: CGRect = ClothDesk.sheet) throws -> StrayText {
        try #require(StrayText(around: quad(sheet), in: c.makeImage()!, dominance: 4))
    }

    /// Chữ in trên cục sạc: tên hãng "KIEMTHU" cỡ 46 đặt cách góc dưới trái của vật (50, 62).
    private func brand(on gadget: CGRect) -> [CGPoint] {
        region(CGRect(x: gadget.minX + 50, y: gadget.minY + 58, width: 230, height: 42))
    }

    @Test func brandOnAGadgetCutByTheFrameIsHarmless() throws {
        let gadget = CGRect(x: 1080, y: 1250, width: 340, height: 260)
        let c = ClothDesk.canvas()
        ClothDesk.form(tilt: 0, on: c)
        ClothDesk.gadget(gadget, on: c)
        let filter = try stray(c)
        #expect(filter.isOnCutOffObject(brand(on: gadget)))
        #expect(filter.isHarmless(brand(on: gadget), detectedOnly: false))
        #expect(!filter.isBareDesk(brand(on: gadget)))
    }

    @Test func gadgetInsideTheFrameOrTouchingTheSheetIsNotHarmless() throws {
        let inside = CGRect(x: 1080, y: 1215, width: 340, height: 190)
        var c = ClothDesk.canvas()
        ClothDesk.form(tilt: 0, on: c)
        ClothDesk.gadget(inside, on: c)
        let whole = try stray(c).isOnCutOffObject(brand(on: inside))
        #expect(!whole, "vật nằm trọn trong khung")

        let touching = CGRect(x: 1080, y: 1120, width: 340, height: 400)
        c = ClothDesk.canvas()
        ClothDesk.form(tilt: 0, on: c)
        ClothDesk.gadget(touching, on: c)
        let joined = try stray(c).isOnCutOffObject(region(CGRect(x: 1130, y: 1300, width: 230, height: 42)))
        #expect(!joined, "vật dính liền tờ giấy")
    }

    /// Vật bị khung cắt nhưng lớn cỡ một phần ba tờ giấy là tờ giấy thứ hai, không phải vật vụn.
    @Test func largeObjectCutByTheFrameIsNotHarmless() throws {
        let c = ClothDesk.canvas()
        let sheet = CGRect(x: 120, y: 150, width: 1000, height: 1000)
        ClothDesk.form(sheet, tilt: 0, on: c)
        c.setFillColor(red: 0.8, green: 0.79, blue: 0.75, alpha: 1)
        c.fill(CGRect(x: 1400, y: 300, width: 600, height: 700))
        ClothDesk.write("KIEMTHU", at: CGPoint(x: 1500, y: 600), size: 46, ink: (0.42, 0.42, 0.42), on: c)
        let second = try stray(c, sheet: sheet).isOnCutOffObject(region(CGRect(x: 1500, y: 596, width: 230, height: 42)))
        #expect(!second)
    }

    /// Trang kín khung, ô tối bên trong bị nhận là "tờ giấy": dòng chữ của trang chạy ra mép khung chỉ là nét mực trên
    /// giấy, và băng tiêu đề chạy suốt chiều ngang là một phần của trang. Cả hai phải tiếp tục chặn việc cắt vào ô.
    @Test func textOfAPageFillingTheFrameIsNeverHarmless() throws {
        let c = ClothDesk.canvas((0.96, 0.96, 0.96), grain: false)
        let panel = CGRect(x: 200, y: 300, width: 900, height: 700)
        c.setFillColor(red: 0.3, green: 0.3, blue: 0.32, alpha: 1)
        c.fill(panel)
        ClothDesk.write("SO PHIEU 012345 NGAY 01 THANG 01", at: CGPoint(x: 1250, y: 620), size: 60, on: c)
        c.setFillColor(red: 0.2, green: 0.3, blue: 0.6, alpha: 1)
        c.fill(CGRect(x: 0, y: 1200, width: 1920, height: 160))
        ClothDesk.write("TIEU DE CUA TRANG", at: CGPoint(x: 600, y: 1250), size: 70, ink: (0.95, 0.95, 0.95), on: c)
        let filter = try stray(c, sheet: panel)
        let line = region(CGRect(x: 1250, y: 610, width: 670, height: 62))
        #expect(!filter.isOnCutOffObject(line), "dòng chữ bị khung cắt")
        #expect(!filter.isBareDesk(line))
        #expect(!filter.isHarmless(line, detectedOnly: true))
        #expect(!filter.isOnCutOffObject(region(CGRect(x: 600, y: 1240, width: 700, height: 70))), "băng tiêu đề")
    }

    /// Vùng chỉ có vân khăn mà bộ dò vùng chữ tưởng là chữ: không nét nào khác màu nền, bộ đọc chữ không đọc ra gì.
    /// Nhãn viết thật trên mặt bàn thì có nét và đọc được, nên vẫn là chữ.
    @Test func clothTextureIsNotTextButALabelOnTheDeskIs() throws {
        let c = ClothDesk.canvas()
        ClothDesk.form(tilt: 0, on: c)
        ClothDesk.write("NHAN DAN BAN", at: CGPoint(x: 90, y: 40), size: 60, ink: (0.9, 0.9, 0.9), on: c)
        let filter = try stray(c)
        let cloth = region(CGRect(x: 1300, y: 1250, width: 300, height: 60))
        #expect(filter.isBareDesk(cloth))
        #expect(!filter.isLegible(cloth))
        #expect(filter.isHarmless(cloth, detectedOnly: true))
        #expect(!filter.isHarmless(cloth, detectedOnly: false), "dòng đã qua bộ đọc chữ thì không phải vân")
        let label = region(CGRect(x: 90, y: 30, width: 460, height: 64))
        #expect(!filter.isBareDesk(label))
        #expect(filter.isLegible(label))
        #expect(!filter.isHarmless(label, detectedOnly: true))
    }

    /// Nền loang lổ không gọi tên được màu thì không có bộ lọc: chữ ngoài tờ giấy vẫn chặn như trước.
    @Test func patchworkBackgroundOffersNoFilter() {
        let c = ClothDesk.canvas(grain: false)
        var random = SeededGenerator(seed: 5)
        for y in stride(from: 0, to: ClothDesk.height, by: 24) {
            for x in stride(from: 0, to: ClothDesk.width, by: 24) {
                c.setFillColor(red: CGFloat.random(in: 0...1, using: &random), green: CGFloat.random(in: 0...1, using: &random),
                               blue: CGFloat.random(in: 0...1, using: &random), alpha: 1)
                c.fill(CGRect(x: x, y: y, width: 24, height: 24))
            }
        }
        ClothDesk.form(tilt: 0, on: c)
        #expect(StrayText(around: quad(ClothDesk.sheet), in: c.makeImage()!, dominance: 4) == nil)
    }
}
