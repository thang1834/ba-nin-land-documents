import AppKit
import CoreGraphics
import CoreImage
import CoreText
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Thẻ căn cước giả dựng bằng mã: họ tên, số và dòng mã đều hư cấu.
enum FakeCard {
    static let width = 1012, height = 638

    private static func canvas() -> CGContext {
        let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(red: 0.93, green: 0.95, blue: 0.97, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: width, height: height))
        return c
    }

    private static func text(_ c: CGContext, _ value: String, x: CGFloat, y: CGFloat, size: CGFloat = 26, font: String = "Helvetica") {
        let font = CTFontCreateWithName(font as CFString, size, nil)
        let attributes: [NSAttributedString.Key: Any] = [.font: font, .foregroundColor: CGColor(gray: 0.05, alpha: 1)]
        c.textPosition = CGPoint(x: x, y: y)
        CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: value, attributes: attributes)), c)
    }

    /// Khối chân dung: nền xám xanh, tóc, mặt, mắt, mũi, miệng vẽ mềm. Vision chỉ nhận mặt vẽ này ở độ tin quanh 0,7–0,75
    /// (ngưỡng của app là 0,7), nên ca nào cần chắc "có chân dung" thì dùng số đo gán sẵn, ca Vision chỉ kiểm phần chắc chắn.
    private static func portrait(_ c: CGContext, in r: CGRect) {
        c.setFillColor(red: 0.82, green: 0.86, blue: 0.92, alpha: 1)
        c.fill(r)
        let cx = r.midX, cy = r.minY + r.height * 0.56, fw = r.width * 0.56, fh = fw * 1.32
        c.setFillColor(red: 0.15, green: 0.18, blue: 0.3, alpha: 1)
        c.fillEllipse(in: CGRect(x: r.minX - r.width * 0.1, y: r.minY - r.height * 0.25, width: r.width * 1.2, height: r.height * 0.5))
        c.setFillColor(red: 0.08, green: 0.06, blue: 0.05, alpha: 1)
        c.fillEllipse(in: CGRect(x: cx - fw * 0.58, y: cy - fh * 0.05, width: fw * 1.16, height: fh * 0.66))
        c.setFillColor(red: 0.88, green: 0.72, blue: 0.6, alpha: 1)
        c.fillEllipse(in: CGRect(x: cx - fw / 2, y: cy - fh / 2, width: fw, height: fh))
        for dx in [-0.21, 0.21] {
            c.setFillColor(red: 0.95, green: 0.93, blue: 0.9, alpha: 1)
            c.fillEllipse(in: CGRect(x: cx + fw * dx - fw * 0.1, y: cy + fh * 0.075, width: fw * 0.2, height: fh * 0.055))
            c.setFillColor(red: 0.05, green: 0.03, blue: 0.02, alpha: 1)
            c.fillEllipse(in: CGRect(x: cx + fw * dx - fw * 0.045, y: cy + fh * 0.075, width: fw * 0.09, height: fh * 0.055))
            c.fillEllipse(in: CGRect(x: cx + fw * dx - fw * 0.13, y: cy + fh * 0.16, width: fw * 0.26, height: fh * 0.035))
        }
        c.setFillColor(red: 0.62, green: 0.45, blue: 0.36, alpha: 1)
        c.fillEllipse(in: CGRect(x: cx - fw * 0.09, y: cy - fh * 0.1, width: fw * 0.18, height: fh * 0.04))
        c.setFillColor(red: 0.6, green: 0.3, blue: 0.3, alpha: 1)
        c.fillEllipse(in: CGRect(x: cx - fw * 0.16, y: cy - fh * 0.25, width: fw * 0.32, height: fh * 0.06))
    }

    /// Mặt trước: khối chân dung bên trái, chữ bên phải, không có dòng mã.
    static func front() -> CGImage {
        let c = canvas()
        portrait(c, in: CGRect(x: 40, y: 150, width: 230, height: 300))
        text(c, "CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM", x: 300, y: 570, size: 24)
        text(c, "CĂN CƯỚC", x: 420, y: 510, size: 40)
        text(c, "Số định danh cá nhân: 001099000123", x: 300, y: 430)
        text(c, "Họ, chữ đệm và tên: TRẦN VĂN MẪU", x: 300, y: 380)
        text(c, "Ngày sinh: 01/01/1990  Giới tính: Nam", x: 300, y: 330)
        let image = c.makeImage()!
        // Ảnh chụp thật không sắc như nét vẽ: làm mềm để khối chân dung giống ảnh hơn.
        let soft = CIImage(cgImage: image).clampedToExtent().applyingGaussianBlur(sigma: 3).cropped(to: CGRect(x: 0, y: 0, width: width, height: height))
        return CIContext().createCGImage(soft, from: soft.extent)!
    }

    /// Mặt sau: nơi cư trú, ngày cấp và ba dòng mã máy đọc ở chân thẻ.
    static func back() -> CGImage {
        let c = canvas()
        text(c, "Nơi cư trú: Thôn Mẫu, xã Giả, tỉnh Thử", x: 60, y: 560)
        text(c, "Ngày cấp: 01/07/2024  Ngày hết hạn: 01/01/2040", x: 60, y: 510)
        text(c, "IDVNM0990001234001099000123<<1", x: 60, y: 170, size: 38, font: "Courier")
        text(c, "9001014M4001019VNM<<<<<<<<<<<4", x: 60, y: 110, size: 38, font: "Courier")
        text(c, "TRAN<<VAN<MAU<<<<<<<<<<<<<<<<<", x: 60, y: 50, size: 38, font: "Courier")
        return c.makeImage()!
    }

    static func jpeg(_ image: CGImage) -> Data {
        let data = NSMutableData()
        let out = CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(out, image, [kCGImageDestinationLossyCompressionQuality: 0.9] as CFDictionary)
        CGImageDestinationFinalize(out)
        return data as Data
    }

    /// Trang thẻ đã cắt, chưa đo.
    static func payload(_ image: CGImage) -> PagePayload {
        PagePayload(jpeg: jpeg(image), width: image.width, height: image.height, crop: .cropped)
    }

    // Trang đã đo sẵn, không cần Vision: số đo đúng như `ScanOrientation.measure` trả cho từng loại mặt.
    private static let bytes = Data([0xff, 0xd8, 0xff, 0xd9])

    static func measured(faces: Int = 0, codeLines: Int = 0, gcnPhrases: Int = 0) -> PagePayload {
        var page = PagePayload(jpeg: bytes, width: width, height: height, crop: .cropped)
        page.orientation = OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, faces: faces,
                                              codeLines: codeLines, gcnPhrases: gcnPhrases)
        return page
    }

    static var frontSide: PagePayload { measured(faces: 1) }
    static var backSide: PagePayload { measured(codeLines: 3) }
    /// Thẻ chưa đo được gì: chỉ biết tỷ lệ thẻ.
    static var unsure: PagePayload { PagePayload(jpeg: bytes, width: width, height: height, crop: .cropped) }
}

@Suite struct CardSideRuleTests {
    private func measure(faces: Int = 0, codeLines: Int = 0, gcnPhrases: Int = 0) -> OrientationMeasure {
        OrientationMeasure(rotation: 0, strength: 40, share: 1, isConfident: true, faces: faces, codeLines: codeLines, gcnPhrases: gcnPhrases)
    }

    @Test func eachSideNeedsItsSignAndNotTheOther() {
        #expect(CardSide(measure(faces: 1)) == .front)
        #expect(CardSide(measure(codeLines: 3)) == .back)
        #expect(CardSide(measure(codeLines: 1)) == .back, "một dòng mã đọc chắc là đủ")
        #expect(CardSide(measure(faces: 1, codeLines: 2)) == nil, "trang dữ liệu hộ chiếu có cả hai: không đoán")
        #expect(CardSide(measure()) == nil, "CMND cũ mặt sau chỉ có vân tay: không đoán")
        #expect(CardSide(measure(faces: 1, gcnPhrases: 1)) == nil, "chữ của GCN: không phải thẻ")
        #expect(CardSide(nil) == nil, "trang chưa đo (nhập từ file)")
        #expect(FakeCard.frontSide.cardSide == .front && FakeCard.backSide.cardSide == .back && FakeCard.unsure.cardSide == nil)
    }

    private func record(_ sides: [CardSide?]) -> CaseRecord {
        var record = CaseRecord()
        record.gtPages = sides.enumerated().map { PageRecord(file: "\($0.offset).jpg", width: 1012, height: 638, cardSide: $0.element) }
        return record
    }

    private func order(_ sides: [CardSide?], newFrom start: Int, byHand: Bool = false) -> (swapped: Int, files: [String]) {
        var r = record(sides)
        if byHand { r.gtOrderedByUser = true }
        let swapped = r.putCardFrontsFirst(newFrom: start)
        return (swapped, r.gtPages.map(\.file))
    }

    @Test func onlyAlignedPairsEndingInANewPageAreSwapped() {
        #expect(order([.back, .front], newFrom: 1) == (1, ["1.jpg", "0.jpg"]))
        #expect(order([.back, .front], newFrom: 0) == (1, ["1.jpg", "0.jpg"]), "cả hai mặt trong một lượt quét")
        #expect(order([.back, .front], newFrom: 2).swapped == 0, "không có trang mới: không đụng cặp cũ")
        #expect(order([.front, .back, .front], newFrom: 2).swapped == 0, "mặt trước người sau, sau thẻ đã đúng thứ tự")
        #expect(order([.front, .back, .back, .front], newFrom: 3) == (1, ["0.jpg", "1.jpg", "3.jpg", "2.jpg"]))
        #expect(order([.back, .front, .back, .front], newFrom: 0) == (2, ["1.jpg", "0.jpg", "3.jpg", "2.jpg"]))
        #expect(order([.back, .front, .back, .front], newFrom: 3) == (1, ["0.jpg", "1.jpg", "3.jpg", "2.jpg"]), "cặp đầu đã có từ trước")
        #expect(order([.front, .back], newFrom: 1).swapped == 0)
        #expect(order([.back, nil], newFrom: 1).swapped == 0, "mặt sau rồi một trang không chắc")
        #expect(order([nil, .front], newFrom: 1).swapped == 0, "trang lưu trước khi có số đo rồi mặt trước")
        #expect(order([.back, .back], newFrom: 1).swapped == 0)
        #expect(order([.front, .front], newFrom: 1).swapped == 0)
        #expect(order([.back, .front], newFrom: 1, byHand: true).swapped == 0, "người dùng đã tự sắp GT")
    }

    @Test func removingFromTheLastPairKeepsThePairsAligned() {
        #expect(!CaseRecord.removalShiftsCardPairs(first: 0, count: 1))
        #expect(!CaseRecord.removalShiftsCardPairs(first: 0, count: 2), "bỏ mặt trước vừa được đưa lên: mặt sau chờ chụp lại")
        #expect(!CaseRecord.removalShiftsCardPairs(first: 1, count: 2))
        #expect(!CaseRecord.removalShiftsCardPairs(first: 2, count: 3))
        #expect(!CaseRecord.removalShiftsCardPairs(first: 2, count: 4))
        #expect(!CaseRecord.removalShiftsCardPairs(first: 3, count: 4))
        #expect(CaseRecord.removalShiftsCardPairs(first: 1, count: 3), "bỏ mặt sau thẻ đầu: mặt trước thẻ sau lùi vào cặp đầu")
        #expect(CaseRecord.removalShiftsCardPairs(first: 0, count: 4))
        #expect(CaseRecord.removalShiftsCardPairs(first: 1, count: 4))
    }
}

/// Đổi chỗ đi qua đúng `BatchStore.commit`, trong cùng một lần ghi manifest với trang mới.
@Suite struct CardSideStoreTests {
    private func root() -> URL { FileManager.default.temporaryDirectory.appendingPathComponent("CardSide-" + UUID().uuidString) }

    private func store() throws -> BatchStore { try BatchStore(root: root()) }

    private func gt(_ store: BatchStore, _ batchID: UUID, _ caseID: UUID) async throws -> [PageRecord] {
        try #require(try await store.batch(batchID).cases.first { $0.id == caseID }).gtPages
    }

    @Test func backShotFirstGoesAfterItsFrontAndStaysThere() async throws {
        let root = root()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "mat-sau-truoc")
        let first = try await store.commit(pages: [FakeCard.backSide], to: .newCaseFromGT(batchID: batch.id))
        #expect(first.frontsMovedUp == 0)
        let back = try #require(first.pageIDs.first)
        let second = try await store.commit(pages: [FakeCard.frontSide], to: .gt(batchID: batch.id, caseID: first.caseID))
        let front = try #require(second.pageIDs.first)
        #expect(second.frontsMovedUp == 1)
        #expect(second.pageIDs == [front] && second.caseID == first.caseID)
        let saved = try #require(second.batch.cases.first { $0.id == first.caseID })
        #expect(saved.gtPages.map(\.id) == [front, back])
        #expect(saved.gtPages.map(\.cardSide) == [.front, .back])
        #expect(saved.serialStatus == .missing && saved.gcnPages.isEmpty, "vẫn là hồ sơ chờ GCN")
        // Đã ghi xuống đĩa: mở lại kho thấy đúng thứ tự, và lô không đòi bản mới hơn chỉ vì gợi ý mặt thẻ.
        let reopened = try BatchStore(root: root)
        let again = try await reopened.batch(batch.id)
        #expect(again.cases.first?.gtPages.map(\.id) == [front, back])
        #expect(again.requiredSchema == 1)
    }

    @Test func rightOrderIsLeftAlone() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "dung-thu-tu")
        let first = try await store.commit(pages: [FakeCard.frontSide], to: .newCaseFromGT(batchID: batch.id))
        var moved = 0
        var ids = first.pageIDs
        for page in [FakeCard.backSide, FakeCard.frontSide, FakeCard.backSide] {
            let result = try await store.commit(pages: [page], to: .gt(batchID: batch.id, caseID: first.caseID))
            moved += result.frontsMovedUp
            ids += result.pageIDs
        }
        #expect(moved == 0)
        #expect(try await gt(store, batch.id, first.caseID).map(\.id) == ids, "hai thẻ chụp đúng mặt trước rồi mặt sau")
    }

    @Test func theSecondCardOfACaseIsFixedWithoutTouchingTheFirst() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "hai-the")
        let target = { (id: UUID) in ScanTarget.gt(batchID: batch.id, caseID: id) }
        let f1 = try await store.commit(pages: [FakeCard.frontSide], to: .newCaseFromGT(batchID: batch.id))
        let b1 = try await store.commit(pages: [FakeCard.backSide], to: target(f1.caseID))
        let b2 = try await store.commit(pages: [FakeCard.backSide], to: target(f1.caseID))
        #expect(b2.frontsMovedUp == 0, "mặt sau mở cặp mới, chưa có gì để đổi")
        let f2 = try await store.commit(pages: [FakeCard.frontSide], to: target(f1.caseID))
        #expect(f2.frontsMovedUp == 1)
        let ids = [f1, b1, f2, b2].compactMap(\.pageIDs.first)
        #expect(try await gt(store, batch.id, f1.caseID).map(\.id) == ids)
    }

    @Test func unsurePagesAreNeverSwapped() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "khong-chac")
        let passport = FakeCard.measured(faces: 1, codeLines: 2)
        let deedWithFace = FakeCard.measured(faces: 1, gcnPhrases: 1)
        let pairs: [(PagePayload, PagePayload)] = [(FakeCard.backSide, FakeCard.unsure), (FakeCard.unsure, FakeCard.frontSide),
                                                   (FakeCard.backSide, passport), (passport, FakeCard.frontSide),
                                                   (FakeCard.backSide, deedWithFace), (FakeCard.backSide, FakeCard.backSide)]
        for (first, second) in pairs {
            let a = try await store.commit(pages: [first], to: .newCaseFromGT(batchID: batch.id))
            let b = try await store.commit(pages: [second], to: .gt(batchID: batch.id, caseID: a.caseID))
            #expect(b.frontsMovedUp == 0)
            #expect(try await gt(store, batch.id, a.caseID).map(\.id) == a.pageIDs + b.pageIDs)
        }
    }

    /// Bản quét của iPhone (Continuity, Finder) có thể mang cả hai mặt trong một lượt.
    @Test func bothSidesInOneScanAreOrderedInTheSameWrite() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "mot-luot")
        let result = try await store.commit(pages: [FakeCard.backSide, FakeCard.frontSide, FakeCard.frontSide, FakeCard.backSide],
                                            to: .newCaseFromGT(batchID: batch.id))
        #expect(result.frontsMovedUp == 1)
        #expect(result.pageIDs.count == 4, "theo thứ tự đã gửi")
        let ids = result.pageIDs
        #expect(try await gt(store, batch.id, result.caseID).map(\.id) == [ids[1], ids[0], ids[2], ids[3]])
    }

    @Test func gtSortedByHandIsNeverResorted() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "tu-sap")
        let back = try await store.commit(pages: [FakeCard.backSide], to: .newCaseFromGT(batchID: batch.id))
        let caseID = back.caseID
        let front = try await store.commit(pages: [FakeCard.frontSide], to: .gt(batchID: batch.id, caseID: caseID))
        #expect(front.frontsMovedUp == 1)
        // Đổi thứ tự GCN không tính là tự sắp GT.
        _ = try await store.commit(pages: [FakeCard.unsure, FakeCard.unsure], to: .gcn(batchID: batch.id, caseID: caseID))
        let cover = try #require(try await store.batch(batch.id).cases.first?.gcnPages.last)
        _ = try await store.reorderPage(batchID: batch.id, caseID: caseID, kind: .gcn, pageID: cover.id, to: 0)
        #expect(try await store.batch(batch.id).cases.first?.gtOrderedByUser == nil)
        // Người dùng bấm Xuống sau trên mặt trước: muốn mặt sau đứng trước, app không đổi lại, kể cả thẻ chụp sau.
        let frontID = try #require(front.pageIDs.first)
        let moved = try await store.reorderPage(batchID: batch.id, caseID: caseID, kind: .gt, pageID: frontID, to: 1)
        #expect(moved.batch.cases.first?.gtOrderedByUser == true)
        let b2 = try await store.commit(pages: [FakeCard.backSide], to: .gt(batchID: batch.id, caseID: caseID))
        let f2 = try await store.commit(pages: [FakeCard.frontSide], to: .gt(batchID: batch.id, caseID: caseID))
        #expect(f2.frontsMovedUp == 0)
        let expected = back.pageIDs + front.pageIDs + b2.pageIDs + f2.pageIDs
        #expect(try await gt(store, batch.id, caseID).map(\.id) == expected)
        // Bỏ hết GT là bắt đầu lại: GT mới lại được tự sắp.
        _ = try await store.clearGT(batchID: batch.id, caseID: caseID)
        #expect(try await store.batch(batch.id).cases.first?.gtOrderedByUser == nil)
    }

    @Test func droppingTheLastShotKeepsSortingButDroppingAnEarlierCardStops() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "bo-trang")
        let back = try await store.commit(pages: [FakeCard.backSide], to: .newCaseFromGT(batchID: batch.id))
        let caseID = back.caseID, target = ScanTarget.gt(batchID: batch.id, caseID: back.caseID)
        let blurry = try await store.commit(pages: [FakeCard.frontSide], to: target)
        #expect(blurry.frontsMovedUp == 1)
        // "Bỏ trang vừa gửi" trên iPhone bỏ đúng mặt trước vừa được đưa lên trang 1; chụp lại thì lại được đưa lên.
        _ = try await store.deletePage(batchID: batch.id, caseID: caseID, kind: .gt, pageID: try #require(blurry.pageIDs.first))
        #expect(try await store.batch(batch.id).cases.first?.gtOrderedByUser == nil)
        let sharp = try await store.commit(pages: [FakeCard.frontSide], to: target)
        #expect(sharp.frontsMovedUp == 1)
        #expect(try await gt(store, batch.id, caseID).map(\.id) == sharp.pageIDs + back.pageIDs)
        // Bỏ mặt trước của thẻ đầu khi đã có thẻ sau: các trang sau lệch cặp, app thôi tự sắp.
        let b2 = try await store.commit(pages: [FakeCard.backSide], to: target)
        let f2 = try await store.commit(pages: [FakeCard.frontSide], to: target)
        #expect(f2.frontsMovedUp == 1)
        _ = try await store.deletePage(batchID: batch.id, caseID: caseID, kind: .gt, pageID: try #require(sharp.pageIDs.first))
        #expect(try await store.batch(batch.id).cases.first?.gtOrderedByUser == true)
        let b3 = try await store.commit(pages: [FakeCard.backSide], to: target)
        #expect(b3.frontsMovedUp == 0)
        let f3 = try await store.commit(pages: [FakeCard.frontSide], to: target)
        #expect(f3.frontsMovedUp == 0)
        #expect(try await gt(store, batch.id, caseID).map(\.id) == back.pageIDs + f2.pageIDs + b2.pageIDs + b3.pageIDs + f3.pageIDs)
    }

    @Test func movingPagesBetweenKindsOnlyStopsWhenPairsShift() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "chuyen-trang")
        // Mặt sau lỡ vào GCN rồi được chuyển sang GT: nối vào cuối như vừa chụp, mặt trước chụp sau vẫn được đưa lên.
        let gcn = try await store.commit(pages: [FakeCard.unsure, FakeCard.backSide], to: .newCase(batchID: batch.id))
        let caseID = gcn.caseID
        _ = try await store.movePages(batchID: batch.id, caseID: caseID, pageIDs: [gcn.pageIDs[1]], from: .gcn)
        let front = try await store.commit(pages: [FakeCard.frontSide], to: .gt(batchID: batch.id, caseID: caseID))
        #expect(front.frontsMovedUp == 1)
        // Chuyển đi trang cuối của GT không làm lệch gì; chuyển đi trang ở cặp đầu khi đã có cặp sau thì có.
        let extra = try await store.commit(pages: [FakeCard.unsure], to: .gt(batchID: batch.id, caseID: caseID))
        _ = try await store.movePages(batchID: batch.id, caseID: caseID, pageIDs: extra.pageIDs, from: .gt)
        #expect(try await store.batch(batch.id).cases.first?.gtOrderedByUser == nil)
        _ = try await store.commit(pages: [FakeCard.unsure], to: .gt(batchID: batch.id, caseID: caseID))
        let moved = try await store.movePages(batchID: batch.id, caseID: caseID, pageIDs: front.pageIDs, from: .gt)
        #expect(moved.batch.cases.first?.gtOrderedByUser == true)
    }

    /// Lô lưu bằng bản trước không có `cardSide`: mặt sau cũ không bao giờ bị đổi chỗ với mặt trước chụp thêm.
    @Test func pagesSavedBeforeThisVersionKeepTheirOrder() async throws {
        let root = root()
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "ban-cu")
        let back = try await store.commit(pages: [FakeCard.backSide], to: .newCaseFromGT(batchID: batch.id))
        let manifest = root.appendingPathComponent(batch.id.uuidString).appendingPathComponent("manifest.json")
        var json = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: manifest)) as? [String: Any])
        var cases = try #require(json["cases"] as? [[String: Any]])
        var pages = try #require(cases[0]["gtPages"] as? [[String: Any]])
        #expect(pages[0]["cardSide"] as? String == "back")
        pages[0].removeValue(forKey: "cardSide")
        cases[0]["gtPages"] = pages
        json["cases"] = cases
        try JSONSerialization.data(withJSONObject: json).write(to: manifest)
        let old = try BatchStore(root: root)
        #expect(try await old.batch(batch.id).cases.first?.gtPages.first?.cardSide == nil)
        let front = try await old.commit(pages: [FakeCard.frontSide], to: .gt(batchID: batch.id, caseID: back.caseID))
        #expect(front.frontsMovedUp == 0)
        #expect(try await gt(old, batch.id, back.caseID).map(\.id) == back.pageIDs + front.pageIDs)
    }

    @Test func recaptureReplacesInPlaceWithoutReordering() async throws {
        let store = try store()
        let batch = try await store.createBatch(name: "chup-lai")
        let first = try await store.commit(pages: [FakeCard.backSide], to: .newCaseFromGT(batchID: batch.id))
        let second = try await store.commit(pages: [FakeCard.unsure], to: .gt(batchID: batch.id, caseID: first.caseID))
        let pageID = try #require(second.pageIDs.first)
        let retake = try await store.commit(pages: [FakeCard.frontSide],
                                            to: .recapture(batchID: batch.id, caseID: first.caseID, kind: .gt, pageID: pageID))
        #expect(retake.frontsMovedUp == 0 && retake.pageIDs == [pageID])
        let pages = try await gt(store, batch.id, first.caseID)
        #expect(pages.map(\.id) == first.pageIDs + [pageID])
        #expect(pages.last?.cardSide == .front, "ảnh mới mang số đo mới")
    }
}

/// Ảnh thẻ giả đi qua Vision thật như lúc lưu trang.
@Suite(.serialized) struct CardSideVisionTests {
    @Test func machineReadableLinesMarkTheBack() throws {
        let page = FakeCard.payload(FakeCard.back()).autoOriented()
        let measure = try #require(page.orientation)
        #expect(measure.codeLines >= 2, "\(measure)")
        #expect(measure.faces == 0 && measure.gcnPhrases == 0, "\(measure)")
        #expect(page.cardSide == .back)
    }

    /// Mặt trước không bao giờ bị nhận là mặt sau. Vision có thấy khối chân dung vẽ này hay không (độ tin sát ngưỡng) thì
    /// cũng không có lúc nào ra mặt sau; thấy thì là mặt trước.
    @Test func portraitSideIsNeverTakenForTheBack() throws {
        let page = FakeCard.payload(FakeCard.front()).autoOriented()
        let measure = try #require(page.orientation)
        #expect(measure.codeLines == 0 && measure.gcnPhrases == 0, "\(measure)")
        #expect(page.cardSide != .back)
        if measure.faces > 0 { #expect(page.cardSide == .front) }
    }

    /// Chụp thật trên đĩa: mặt sau đo bằng Vision, rồi mặt trước. Nếu Vision thấy chân dung thì đổi chỗ, không thấy thì để nguyên.
    @Test func realBackThenFrontNeverEndsBackFirstWhenTheFrontIsSure() async throws {
        let store = try BatchStore(root: FileManager.default.temporaryDirectory.appendingPathComponent("CardSideVision-" + UUID().uuidString))
        let batch = try await store.createBatch(name: "vision")
        let back = FakeCard.payload(FakeCard.back()).autoOriented()
        let front = FakeCard.payload(FakeCard.front()).autoOriented()
        let first = try await store.commit(pages: [back], to: .newCaseFromGT(batchID: batch.id))
        let second = try await store.commit(pages: [front], to: .gt(batchID: batch.id, caseID: first.caseID))
        let ids = try #require(try await store.batch(batch.id).cases.first).gtPages.map(\.id)
        if front.cardSide == .front {
            #expect(second.frontsMovedUp == 1 && ids == second.pageIDs + first.pageIDs)
        } else {
            #expect(second.frontsMovedUp == 0 && ids == first.pageIDs + second.pageIDs)
        }
    }
}

/// Camera trên bàn: lỡ chụp mặt sau trước thì GT ra đúng thứ tự, dòng trạng thái nói ra, Cắt lại nhắm đúng trang vừa chụp.
@MainActor @Suite struct DeskCardSideTests {
    private func session(_ payloads: [PagePayload], first: DocumentKind) async throws -> (DeskSession, BatchStore, UUID) {
        let store = try BatchStore(root: FileManager.default.temporaryDirectory.appendingPathComponent("DeskCardSide-" + UUID().uuidString))
        let batch = try await store.createBatch(name: "ban")
        var queue = payloads
        let session = DeskSession(plan: DeskPlan(batchID: batch.id, first: first), capture: { Data([1]) },
                                  process: { _ in queue.removeFirst() },
                                  save: { try await store.commit(pages: [$0], to: $1) }, abandon: { _ in })
        return (session, store, batch.id)
    }

    private func shoot(_ session: DeskSession) async {
        #expect(session.shoot())
        let deadline = ContinuousClock.now + .seconds(10)
        while session.phase == .capturing || session.phase == .saving, ContinuousClock.now < deadline {
            try? await Task.sleep(for: .milliseconds(1))
        }
    }

    @Test func backShotFirstOnTheGCNTabEndsFrontFirst() async throws {
        let (session, store, batchID) = try await session([FakeCard.backSide, FakeCard.frontSide], first: .gcn)
        await shoot(session)
        #expect(session.plan.kind == .gt, "dòng mã thẻ tự xếp vào GT")
        #expect(session.notice?.contains(CardSide.frontMovedNote) == false)
        let back = try #require(session.lastSavedPageID)
        await shoot(session)
        let notice = session.notice ?? ""
        #expect(notice.hasPrefix("Đã lưu trang 2 của GT. Đã đưa mặt trước lên trước."), "\(notice)")
        let record = try #require(try await store.batch(batchID).cases.first)
        let front = try #require(session.lastSavedPageID)
        #expect(record.gtPages.map(\.id) == [front, back], "trang vừa chụp là trang 1, không phải trang cuối")
        #expect(record.gcnPages.isEmpty)
    }

    @Test func rightOrderSaysNothingExtra() async throws {
        let (session, store, batchID) = try await session([FakeCard.frontSide, FakeCard.backSide], first: .gt)
        await shoot(session)
        await shoot(session)
        #expect(session.notice == "Đã lưu trang 2 của GT.")
        let record = try #require(try await store.batch(batchID).cases.first)
        #expect(record.gtPages.map(\.cardSide) == [.front, .back])
        #expect(session.lastSavedPageID == record.gtPages.last?.id)
    }
}

/// iPhone qua mã QR, với kho thật: trang vừa gửi là mặt trước đã lên trang 1, và "Bỏ trang vừa gửi" bỏ đúng nó.
@MainActor @Suite struct PhoneCardSideTests {
    private let token = "cardsidetk"

    @Test func phoneBackThenFrontIsReorderedAndUndoRemovesTheFront() async throws {
        let store = try BatchStore(root: FileManager.default.temporaryDirectory.appendingPathComponent("PhoneCardSide-" + UUID().uuidString))
        let batch = try await store.createBatch(name: "dien-thoai")
        var current = batch
        var queue = [FakeCard.backSide, FakeCard.frontSide, FakeCard.frontSide]
        let hub = PhoneLinkHub(token: token, address: "192.168.1.5", backend: PhoneLinkHub.Backend(
            process: { _ in await MainActor.run { queue.removeFirst() } },
            save: { page, target, _ in
                let result = try await store.commit(pages: [page], to: target)
                current = result.batch
                return result
            },
            delete: { batchID, caseID, kind, pageID in
                current = try await store.deletePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID)
                return current
            },
            pageFile: { batchID, page in await store.pageURL(batchID: batchID, page: page) },
            batch: { batch.id },
            lookup: { _, caseID in current.cases.first { $0.id == caseID } }))
        hub.autoSort = false
        func post(_ path: String, _ query: [String: String], body: Data = Data()) async -> HTTPResponse {
            await hub.handle(HTTPRequest(method: "POST", path: path, query: query.merging(["t": token]) { $1 },
                                         headers: ["content-type": "image/jpeg"], body: body))
        }
        let joined = await post("/join", ["name": "Lan"])
        let lane = try JSONDecoder().decode(PhoneLaneSnapshot.self, from: joined.body).lane
        func upload() async throws -> PhoneLinkReply {
            try JSONDecoder().decode(PhoneLinkReply.self, from: await post("/upload", ["lane": lane, "kind": "GT"], body: Data([1])).body)
        }

        let first = try await upload()
        #expect(first.ok && !first.message.contains(PhoneLinkBoard.frontMovedNote))
        let backID = try #require(first.lane?.page?.id)
        let second = try await upload()
        #expect(second.ok)
        #expect(second.message.hasSuffix(PhoneLinkBoard.frontMovedNote), "\(second.message)")
        let sent = try #require(second.lane?.page)
        #expect(sent.number == 1 && sent.id != backID, "trang vừa gửi là mặt trước, nay là trang 1")
        var gt = try #require(current.cases.first).gtPages.map(\.id)
        #expect(gt == [sent.id, backID])

        // Mặt trước mờ: bỏ trang vừa gửi bỏ đúng mặt trước, không phải trang cuối.
        let removed = await post("/delete", ["lane": lane, "page": sent.id.uuidString])
        #expect(removed.status == 200)
        gt = try #require(current.cases.first).gtPages.map(\.id)
        #expect(gt == [backID])
        let third = try await upload()
        #expect(third.message.hasSuffix(PhoneLinkBoard.frontMovedNote), "\(third.message)")
        let resent = try #require(third.lane?.page)
        gt = try #require(current.cases.first).gtPages.map(\.id)
        #expect(gt == [resent.id, backID] && resent.number == 1)
    }
}
