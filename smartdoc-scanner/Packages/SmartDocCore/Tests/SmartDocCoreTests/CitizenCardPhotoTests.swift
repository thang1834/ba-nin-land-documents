import CoreGraphics
import Foundation
import ImageIO
import Testing
import Vision
@testable import SmartDocCore

@Suite struct CitizenCardPhotoRuleTests {
    @Test func remindersFollowTheCrop() {
        let unclear = CitizenCardPhoto.unclearEdgesWarning, small = CitizenCardPhoto.smallCardWarning
        let partial = CitizenCardPhoto.partialCardWarning
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 1012, height: 638).isEmpty)
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 638, height: 1012).isEmpty, "thẻ đứng cũng là thẻ")
        #expect(CitizenCardPhoto.warnings(cropped: false, width: 4032, height: 3024) == [unclear], "chưa cắt được thì chưa đo thẻ")
        #expect(CitizenCardPhoto.warnings(cropped: false, width: 300, height: 300) == [unclear])
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 799, height: 504) == [small])
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 800, height: 505).isEmpty)
        // 85,6 : 54 = 1,585. Lệch quá 12 %: dưới 1,395 hoặc trên 1,775.
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 1000, height: 725) == [partial], "1,38: mất một dải theo chiều dài")
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 1000, height: 710).isEmpty, "1,41: còn trong dung sai")
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 1000, height: 555) == [partial], "1,80: mất một dải theo chiều rộng")
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 1000, height: 570).isEmpty, "1,75")
        #expect(CitizenCardPhoto.warnings(cropped: true, width: 600, height: 600) == [small, partial])
        #expect(unclear == "Chưa thấy rõ mép thẻ — đặt thẻ trên nền tối màu, chụp thẳng từ trên xuống.")
        #expect(small == "Thẻ hơi nhỏ trong ảnh — đưa máy lại gần hơn.")
        #expect(partial == "Ảnh có thể chưa trọn thẻ — chụp lại cho thấy đủ bốn góc.")
    }

    @Test func onlyAStandingCardShapeIsLaidFlat() throws {
        let standing = try #require(ImageTools.rotated(FakeCitizenCard.wordless(), degrees: 90))
        #expect(standing.width == 638 && standing.height == 1012)
        let flat = CitizenCardPhoto.landscape(standing)
        #expect(flat.width == 1012 && flat.height == 638)
        let already = CitizenCardPhoto.landscape(FakeCitizenCard.wordless())
        #expect(already.width == 1012 && already.height == 638)
        // Ảnh giữ toàn khung của điện thoại (3 : 4) không phải tỷ lệ thẻ: không đụng tới.
        let frame = FakeCitizenCard.photo(of: FakeCitizenCard.wordless(), cardWidth: 300, degrees: 0, width: 600, height: 800)
        let kept = CitizenCardPhoto.landscape(frame)
        #expect(kept.width == 600 && kept.height == 800)
    }

    /// Trang đã cắt, đứng, chưa đo được chiều chữ (thẻ ít chữ): chỉ còn tỷ lệ cạnh để đặt thẻ nằm ngang.
    @Test func standingCardWithNoMeasuredTurnComesOutFlat() throws {
        let standing = try #require(ImageTools.rotated(FakeCitizenCard.wordless(), degrees: 90))
        #expect(FakeCitizenCard.redCorner(standing) == "trên phải")
        let page = PagePayload(jpeg: FakeCitizenCard.jpeg(standing), width: standing.width, height: standing.height, crop: .cropped)
        let scan = try CitizenCardPhoto.finished(page)
        #expect(scan.width == 1012 && scan.height == 638)
        #expect(scan.cropped && scan.warnings.isEmpty)
        let image = try #require(ImageTools.decode(scan.jpeg, maxEdge: 8192))
        #expect(image.width == 1012 && image.height == 638)
        #expect(FakeCitizenCard.redCorner(image) == "trên trái", "xoay một phần tư vòng ngược kim đồng hồ")
    }

    @Test func measuredTurnIsApplied() throws {
        let card = FakeCitizenCard.wordless()
        var page = PagePayload(jpeg: FakeCitizenCard.jpeg(card), width: card.width, height: card.height, crop: .cropped)
        page.rotation = 180
        let scan = try CitizenCardPhoto.finished(page)
        let image = try #require(ImageTools.decode(scan.jpeg, maxEdge: 8192))
        #expect(scan.width == 1012 && scan.height == 638)
        #expect(FakeCitizenCard.redCorner(image) == "dưới phải")
        // Thẻ đứng đã đo được chiều chữ: xoay theo số đo, không xoay thêm theo tỷ lệ.
        let standing = try #require(ImageTools.rotated(card, degrees: 270))
        var turned = PagePayload(jpeg: FakeCitizenCard.jpeg(standing), width: standing.width, height: standing.height, crop: .cropped)
        turned.rotation = 90
        let upright = try CitizenCardPhoto.finished(turned)
        #expect(upright.width == 1012 && upright.height == 638)
        let shown = try #require(ImageTools.decode(upright.jpeg, maxEdge: 8192))
        #expect(FakeCitizenCard.redCorner(shown) == "trên trái")
    }

    @Test func pageThatCannotBeDecodedIsAnError() {
        let page = PagePayload(jpeg: Data("không phải ảnh".utf8), width: 1012, height: 638, crop: .cropped)
        #expect(throws: SmartDocError.invalidImage) { try CitizenCardPhoto.finished(page) }
    }
}

/// Đi trọn đường cắt, xoay, làm rõ của app trên ảnh giả. Có Vision: chạy tuần tự.
@Suite(.serialized) struct CitizenCardPhotoTests {
    /// Dải giấy trống dưới dòng chữ cuối của mặt trước giả, tọa độ 0...1 gốc trên trái.
    private let paperStrip = CGRect(x: 0.3, y: 0.86, width: 0.6, height: 0.1)

    private func decoded(_ scan: CitizenCardScan) throws -> CGImage {
        let image = try #require(ImageTools.decode(scan.jpeg, maxEdge: 8192))
        #expect(image.width == scan.width && image.height == scan.height)
        return image
    }

    /// Tâm mã QR trên ảnh, 0...1 gốc dưới trái. Mã in ở góc phải trên: thấy nó ở đó nghĩa là thẻ đã đứng đúng chiều.
    private func codeCenter(_ image: CGImage) throws -> CGPoint {
        let request = VNDetectBarcodesRequest()
        request.symbologies = [.qr]
        try VNImageRequestHandler(cgImage: image, orientation: .up, options: [:]).perform([request])
        let box = try #require(request.results?.first?.boundingBox, "không thấy mã QR trên ảnh thẻ")
        return CGPoint(x: box.midX, y: box.midY)
    }

    /// Thẻ nằm xiên, đứng, lộn ngược trên bàn tối: ra thẻ nằm ngang, đúng chiều, đúng tỷ lệ, đọc lại được.
    @Test(arguments: [8, 98, 188]) func cardLyingAnyWayOnADarkDeskComesOutUpright(degrees: Int) throws {
        let photo = FakeCitizenCard.photo(of: FakeCitizenCard.front(), degrees: CGFloat(degrees))
        let scan = try CitizenCardPhoto.scan(FakeCitizenCard.jpeg(photo))
        #expect(scan.cropped)
        #expect(scan.warnings.isEmpty, "\(scan.warnings)")
        #expect(scan.width > scan.height, "\(scan.width) × \(scan.height)")
        #expect(abs(Double(scan.width) / Double(scan.height) / (85.6 / 54) - 1) < 0.03, "\(scan.width) × \(scan.height)")
        #expect((860...940).contains(scan.width), "thẻ rộng 900 px trong ảnh, không phóng lên: \(scan.width)")
        let image = try decoded(scan)
        let code = try codeCenter(image)
        #expect(code.x > 0.6 && code.y > 0.55, "mã QR phải ở góc phải trên: \(code)")
        #expect(CitizenCard.read(data: [scan.jpeg])?.number == FakeCitizenCard.number)
    }

    /// Ảnh chụp thiếu sáng (giấy xám 169/255): bản in phải ra giấy sáng như bản quét, tức là đã qua bước làm rõ của GT.
    @Test func dimPhotoComesOutClear() throws {
        let card = FakeCitizenCard.dim(FakeCitizenCard.front())
        #expect(FakeCitizenCard.brightness(card, in: paperStrip) < 175)
        let scan = try CitizenCardPhoto.scan(FakeCitizenCard.jpeg(FakeCitizenCard.photo(of: card, degrees: 8)))
        #expect(scan.cropped)
        let paper = FakeCitizenCard.brightness(try decoded(scan), in: paperStrip)
        #expect(paper > 220, "giấy sau làm rõ: \(paper)")
    }

    @Test func smallCardGetsAReminder() throws {
        let photo = FakeCitizenCard.photo(of: FakeCitizenCard.front(), cardWidth: 600, degrees: 6, width: 1280, height: 960)
        let scan = try CitizenCardPhoto.scan(FakeCitizenCard.jpeg(photo))
        #expect(scan.cropped)
        #expect(scan.warnings == [CitizenCardPhoto.smallCardWarning], "\(scan.warnings)")
        #expect((570...630).contains(scan.width) && scan.width > scan.height, "\(scan.width) × \(scan.height)")
    }

    /// Ảnh trơn một màu, lớn hơn cỡ in: không có thẻ để cắt, giữ toàn ảnh, thu về cạnh dài 2000 px, có lời nhắc.
    @Test func plainPhotoIsKeptWholeWithAReminder() throws {
        let c = try #require(CGContext(data: nil, width: 3000, height: 2250, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.55, green: 0.5, blue: 0.45, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 3000, height: 2250))
        let plain = try #require(c.makeImage())
        let scan = try CitizenCardPhoto.scan(FakeCitizenCard.jpeg(plain))
        #expect(!scan.cropped)
        #expect(scan.warnings == [CitizenCardPhoto.unclearEdgesWarning])
        #expect(scan.width == 2000 && scan.height == 1500, "\(scan.width) × \(scan.height)")
        _ = try decoded(scan)
    }

    @Test func brokenDataIsAnError() {
        #expect(throws: SmartDocError.invalidImage) { try CitizenCardPhoto.scan(Data("không phải ảnh".utf8)) }
        #expect(throws: SmartDocError.invalidImage) { try CitizenCardPhoto.scan(Data()) }
    }
}

@Suite struct CitizenCardRenderedTests {
    private let folder = FileManager.default.temporaryDirectory.appendingPathComponent("citizen-card-\(UUID().uuidString)")

    private func file(_ name: String, _ data: Data) throws -> URL {
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let url = folder.appendingPathComponent(name)
        try data.write(to: url)
        return url
    }

    private func image(_ data: Data?) throws -> CGImage {
        let data = try #require(data, "không dựng được ảnh trang")
        return try #require(ImageTools.decode(data, maxEdge: 8192))
    }

    @Test func savedPageIsTurnedAsShown() throws {
        defer { try? FileManager.default.removeItem(at: folder) }
        let url = try file("the.jpg", FakeCitizenCard.jpeg(FakeCitizenCard.wordless()))
        let flat = try image(CitizenCardPhoto.rendered(fileURL: url, rotation: 0, enhancement: nil))
        #expect(flat.width == 1012 && flat.height == 638)
        #expect(FakeCitizenCard.redCorner(flat) == "trên trái")
        let turned = try image(CitizenCardPhoto.rendered(fileURL: url, rotation: 90, enhancement: nil))
        #expect(turned.width == 638 && turned.height == 1012, "xoay 90° đổi rộng và cao")
        #expect(FakeCitizenCard.redCorner(turned) == "trên phải", "theo chiều kim đồng hồ")
        let back = try image(CitizenCardPhoto.rendered(fileURL: url, rotation: 180, enhancement: nil))
        #expect(back.width == 1012 && FakeCitizenCard.redCorner(back) == "dưới phải")
    }

    @Test func enhancementIsOnlyAppliedWhenThePageHasOne() throws {
        defer { try? FileManager.default.removeItem(at: folder) }
        let strip = CGRect(x: 0.3, y: 0.86, width: 0.6, height: 0.1)
        let url = try file("toi.jpg", FakeCitizenCard.jpeg(FakeCitizenCard.dim(FakeCitizenCard.front())))
        let plain = FakeCitizenCard.brightness(try image(CitizenCardPhoto.rendered(fileURL: url, rotation: 0, enhancement: nil)), in: strip)
        let clear = FakeCitizenCard.brightness(try image(CitizenCardPhoto.rendered(fileURL: url, rotation: 0, enhancement: .color5)), in: strip)
        #expect(plain < 175, "không làm rõ thì giữ như file: \(plain)")
        #expect(clear > 220, "làm rõ theo công thức của trang: \(clear)")
    }

    @Test func largePageIsShrunkToPrintSize() throws {
        defer { try? FileManager.default.removeItem(at: folder) }
        let c = try #require(CGContext(data: nil, width: 3036, height: 1914, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.draw(FakeCitizenCard.wordless(), in: CGRect(x: 0, y: 0, width: 3036, height: 1914))
        let large = try #require(c.makeImage())
        let url = try file("lon.jpg", FakeCitizenCard.jpeg(large))
        let shown = try image(CitizenCardPhoto.rendered(fileURL: url, rotation: 90, enhancement: nil))
        #expect(shown.height == 2000 && (1259...1262).contains(shown.width), "\(shown.width) × \(shown.height)")
        let smallURL = try file("nho.jpg", FakeCitizenCard.jpeg(FakeCitizenCard.wordless()))
        let small = try image(CitizenCardPhoto.rendered(fileURL: smallURL, rotation: 0, enhancement: nil))
        #expect(small.width == 1012, "trang nhỏ hơn cỡ in không bị phóng lên")
    }

    /// Trang quét bằng Scan Documents của iPhone được lưu là PDF một trang: vẫn phải lấy được làm mặt thẻ của đơn.
    @Test func scannedPDFPageBecomesACardImage() throws {
        defer { try? FileManager.default.removeItem(at: folder) }
        let bytes = NSMutableData()
        let consumer = try #require(CGDataConsumer(data: bytes))
        let pdf = try #require(CGContext(consumer: consumer, mediaBox: nil, nil))
        var box = CGRect(x: 0, y: 0, width: 506, height: 319)
        pdf.beginPage(mediaBox: &box)
        pdf.draw(FakeCitizenCard.wordless(), in: box)
        pdf.endPage()
        pdf.closePDF()
        let lower = try file("trang.pdf", bytes as Data), upper = try file("trang-hoa.PDF", bytes as Data)
        let flat = try image(CitizenCardPhoto.rendered(fileURL: lower, rotation: 0, enhancement: nil))
        #expect(flat.width > flat.height)
        #expect(abs(Double(flat.width) / Double(flat.height) - 506.0 / 319.0) < 0.02)
        #expect(max(flat.width, flat.height) <= Int(CitizenCardPhoto.maxEdge))
        let turned = try image(CitizenCardPhoto.rendered(fileURL: upper, rotation: 90, enhancement: .color5))
        #expect(turned.height > turned.width, "trang PDF cũng xoay theo độ xoay đã lưu")
    }

    @Test func unreadableFilesGiveNothing() throws {
        defer { try? FileManager.default.removeItem(at: folder) }
        let junk = try file("rac.jpg", Data("không phải ảnh".utf8)), broken = try file("hong.pdf", Data("%PDF-1.4 hỏng".utf8))
        #expect(CitizenCardPhoto.rendered(fileURL: junk, rotation: 0, enhancement: nil) == nil)
        #expect(CitizenCardPhoto.rendered(fileURL: broken, rotation: 0, enhancement: nil) == nil)
        #expect(CitizenCardPhoto.rendered(fileURL: folder.appendingPathComponent("khong-co.jpg"), rotation: 0, enhancement: nil) == nil)
    }
}
