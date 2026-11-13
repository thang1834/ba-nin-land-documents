import AppKit
import CoreGraphics
import Foundation
import ImageIO
import PDFKit
import SwiftUI
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Trang GT của đơn nhập từ file ba-nin: một tờ A4 in cả hai mặt thẻ (hai ảnh JPEG, mặt trước ở trên, mặt sau ở dưới). Tờ
/// giữ nguyên là MỘT trang GT; ô Mặt trước / Mặt sau hiện từng mặt của chính tờ đó, xóa ô nào cũng là xóa đúng tờ đó, bản
/// đơn dựng kèm thẻ lấy hai ảnh thẻ trên tờ. Trang chụp cả tờ, trang JPEG, trang người dùng đã xoay hay đã cắt lại thì vẫn như
/// trước: một trang là một mặt. Ảnh thẻ là ảnh trơn tự dựng (đỏ ở trên, xanh ở dưới): màu cho biết mặt nào hiện ở đâu.
/// Chạy trong harness AppModelReview với SMARTDOC_ROOT=.../CodexDeskApp-..., mỗi bộ một tiến trình.
@MainActor
@Suite(.serialized)
struct AppLandFormSheetCardsTests {
    // MARK: Trang thử

    private static let a4 = CGSize(width: 595.28, height: 841.89)
    /// Hai mặt thẻ cỡ thật (85,6 × 54 mm) xếp chồng giữa tờ A4 như bản in của ba-nin.
    private static let top = CGRect(x: 175, y: 560, width: 242.6, height: 153)
    private static let bottom = CGRect(x: 175, y: 380, width: 242.6, height: 153)

    private static func jpeg(width: Int = 1012, height: Int = 638, red: CGFloat, green: CGFloat, blue: CGFloat) -> Data {
        let context = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                                space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        context.setFillColor(CGColor(srgbRed: red, green: green, blue: blue, alpha: 1))
        context.fill(CGRect(x: 0, y: 0, width: width, height: height))
        return LandFormBed.encode(context.makeImage()!, as: .jpeg)
    }

    private static let redCard = jpeg(red: 0.9, green: 0.1, blue: 0.1)
    private static let blueCard = jpeg(red: 0.1, green: 0.1, blue: 0.9)

    /// Tờ PDF một trang A4 vẽ từng ảnh JPEG vào đúng khung của nó.
    private static func sheet(_ images: [(data: Data, frame: CGRect)]) -> Data {
        let output = NSMutableData()
        var box = CGRect(origin: .zero, size: a4)
        let context = CGContext(consumer: CGDataConsumer(data: output as CFMutableData)!, mediaBox: &box, nil)!
        context.beginPDFPage(nil)
        for item in images {
            let image = CGImageSourceCreateImageAtIndex(CGImageSourceCreateWithData(item.data as CFData, nil)!, 0, nil)!
            context.draw(image, in: item.frame)
        }
        context.endPDFPage()
        context.closePDF()
        return output as Data
    }

    /// Tờ in thẻ của ba-nin: mặt trước (đỏ) ở trên, mặt sau (xanh) ở dưới.
    private static func cardSheet() -> Data { sheet([(redCard, top), (blueCard, bottom)]) }

    /// Trang chụp cả tờ: một ảnh khổ A4 phủ hết trang (hai thẻ nằm trong ảnh, không phải hai ảnh riêng).
    private static func photoSheet() -> Data {
        sheet([(jpeg(width: 1240, height: 1754, red: 0.85, green: 0.85, blue: 0.8), CGRect(origin: .zero, size: a4))])
    }

    private static func pdfPage(_ data: Data, original: Data? = nil) -> PagePayload {
        PagePayload(data: data, fileExtension: "pdf", width: 675, height: 955, original: original)
    }

    // MARK: Hồ sơ thử

    /// Hồ sơ đơn mới, đã đủ mã, có đúng các trang GT `pages`, đã vào model như lúc nhập file.
    private func formCase(_ model: AppModel, name: String, gt pages: [PagePayload]) async throws -> (batch: UUID, id: UUID) {
        let batch = try await LandFormBed.formBatch(model, name: name)
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let (updated, _) = try await model.store.addPages(batchID: batch.id, caseID: id, kind: .gt, images: pages)
        LandFormCases.adopt(updated, in: model)
        #expect(try LandFormBed.record(model, batch.id, id).gtPages.count == pages.count)
        // Đơn đang mở sửa (bấm Sửa): điện thoại theo đơn này. Đơn đã xong thì điện thoại chờ người kế tiếp.
        LandFormEditLock.shared.begin(id)
        return (batch.id, id)
    }

    /// Chờ phép đo ngầm của tờ GT xong và hai ô cùng trỏ vào tờ đó.
    private func waitForSheet(_ model: AppModel, _ batch: UUID, _ id: UUID) async throws {
        try await LandFormBed.wait("đo xong tờ in thẻ") {
            guard let record = try? LandFormBed.record(model, batch, id) else { return false }
            return LandFormLink.shared.sharesOneSheet(record)
        }
    }

    /// Chờ phép đo của trang xong (không còn nil), trả số mặt thẻ đo được.
    private func measured(_ model: AppModel, _ batch: UUID, _ page: PageRecord) async throws -> Int? {
        var count: Int?
        try await LandFormBed.wait("đo xong trang \(page.file)") {
            count = LandFormThumbnails.shared.sheetCards(batchID: batch, page: page)
            return count != nil
        }
        return count
    }

    // MARK: Đếm màu

    /// Số điểm đỏ, xanh và khung bao của chúng (gốc trên trái, y đi xuống) trên một ảnh.
    private struct Tally {
        var red = 0, blue = 0, total = 0
        var redBox = CGRect.null, blueBox = CGRect.null
        var redShare: Double { total > 0 ? Double(red) / Double(total) : 0 }
        var blueShare: Double { total > 0 ? Double(blue) / Double(total) : 0 }
    }

    private static func tally(_ image: CGImage) -> Tally {
        let width = image.width, height = image.height
        var pixels = [UInt8](repeating: 0, count: width * height * 4)
        pixels.withUnsafeMutableBytes { buffer in
            let context = CGContext(data: buffer.baseAddress, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                                    space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
            context.setFillColor(CGColor(gray: 1, alpha: 1))
            context.fill(CGRect(x: 0, y: 0, width: width, height: height))
            context.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        }
        var result = Tally(total: width * height)
        // Dòng đầu trong bộ nhớ là mép trên của ảnh.
        for y in 0..<height {
            for x in 0..<width {
                let i = (y * width + x) * 4
                let r = pixels[i], g = pixels[i + 1], b = pixels[i + 2]
                let dot = CGRect(x: x, y: y, width: 1, height: 1)
                if r > 170, g < 90, b < 90 {
                    result.red += 1
                    result.redBox = result.redBox.union(dot)
                } else if b > 170, r < 90, g < 90 {
                    result.blue += 1
                    result.blueBox = result.blueBox.union(dot)
                }
            }
        }
        return result
    }

    private static func tally(_ image: NSImage) throws -> Tally {
        tally(try #require(image.cgImage(forProposedRect: nil, context: nil, hints: nil)))
    }

    private static func image(at url: URL) -> CGImage? {
        CGImageSourceCreateWithURL(url as CFURL, nil).flatMap { CGImageSourceCreateImageAtIndex($0, 0, nil) }
    }

    /// Dựng một trang của PDF ở 1 điểm ảnh mỗi điểm (khung đếm màu tính bằng điểm của trang).
    private static func render(pdf data: Data, page number: Int) throws -> CGImage {
        let provider = try #require(CGDataProvider(data: data as CFData))
        let document = try #require(CGPDFDocument(provider))
        let page = try #require(document.page(at: number))
        let box = page.getBoxRect(.mediaBox)
        let context = try #require(CGContext(data: nil, width: Int(box.width), height: Int(box.height), bitsPerComponent: 8,
                                             bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                                             bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        context.setFillColor(CGColor(gray: 1, alpha: 1))
        context.fill(CGRect(origin: .zero, size: box.size))
        context.translateBy(x: -box.minX, y: -box.minY)
        context.drawPDFPage(page)
        return try #require(context.makeImage())
    }

    // MARK: Tờ in thẻ

    @Test func oneSheetWithTwoCardsFillsBothSlotsAndStaysOnePage() async throws {
        let model = try await LandFormBed.prepare()
        let pdf = Self.cardSheet()
        let (batch, id) = try await formCase(model, name: "to-in-the", gt: [Self.pdfPage(pdf)])
        let page = try #require(try LandFormBed.record(model, batch, id).gtPages.first)
        #expect(page.file.hasSuffix(".pdf"))
        #expect(page.originalFile == nil && page.rotation == 0)

        try await waitForSheet(model, batch, id)
        let record = try LandFormBed.record(model, batch, id)
        let cards = LandFormLink.shared.cards(of: record)
        #expect(cards[.front]?.id == page.id)
        #expect(cards[.back]?.id == page.id, "mặt sau là chính tờ đó, không phải ô trống")
        #expect(LandFormLink.shared.sharesOneSheet(record))
        #expect(LandFormThumbnails.shared.sheetCards(batchID: batch, page: page) == 2)
        #expect(LandFormDocuments.cardPages(of: record).map(\.id) == [page.id, page.id])

        // Không tách, không ghi lại gì: vẫn đúng một trang GT, cùng mã, cùng file, cùng dữ liệu.
        let stored = try await LandFormBed.stored(model, batch, id)
        #expect(stored.gtPages == [page])
        #expect(record.gtPages == [page])
        let onDisk = try Data(contentsOf: await model.store.pageURL(batchID: batch, page: page))
        #expect(onDisk == pdf, "file trang GT giữ nguyên từng byte")
        let pagesFolder = await model.store.pageURL(batchID: batch, page: page).deletingLastPathComponent()
        let files = try FileManager.default.contentsOfDirectory(atPath: pagesFolder.path)
        #expect(files == [page.file], "không có file ảnh thẻ nào được tách ra cạnh tờ: \(files)")

        // Trạng thái cho điện thoại: cả hai mặt đã có.
        let state = LandFormLink.shared.state(for: LandFormLink.Target(batchID: batch, caseID: id))
        #expect(state.items["truoc"] != nil && state.items["sau"] != nil)
    }

    @Test func eachSlotShowsItsOwnCardFromTheSheet() async throws {
        let model = try await LandFormBed.prepare()
        let (batch, id) = try await formCase(model, name: "anh-tung-mat", gt: [Self.pdfPage(Self.cardSheet())])
        try await waitForSheet(model, batch, id)
        let page = try #require(try LandFormBed.record(model, batch, id).gtPages.first)
        let thumbnails = LandFormThumbnails.shared

        var upper: NSImage?, lower: NSImage?, whole: NSImage?
        try await LandFormBed.wait("ảnh mặt trên") {
            upper = thumbnails.card(batchID: batch, page: page, side: 0)
            return upper != nil
        }
        try await LandFormBed.wait("ảnh mặt dưới") {
            lower = thumbnails.card(batchID: batch, page: page, side: 1)
            return lower != nil
        }
        try await LandFormBed.wait("ảnh cả tờ") {
            whole = thumbnails.card(batchID: batch, page: page)
            return whole != nil
        }
        let front = try Self.tally(try #require(upper))
        let back = try Self.tally(try #require(lower))
        let sheet = try Self.tally(try #require(whole))
        #expect(front.redShare > 0.9 && front.blue == 0, "ô Mặt trước là ảnh đỏ ở trên: đỏ \(front.redShare), xanh \(front.blue)")
        #expect(back.blueShare > 0.9 && back.red == 0, "ô Mặt sau là ảnh xanh ở dưới: xanh \(back.blueShare), đỏ \(back.red)")
        // Ảnh cả tờ (cách hiện cũ) chủ yếu là giấy trắng: khác hẳn ảnh từng mặt.
        #expect(sheet.redShare < 0.2 && sheet.blueShare < 0.2)
        #expect(thumbnails.card(batchID: batch, page: page, side: 0) === upper, "ảnh từng mặt được nhớ, không dựng lại")
        // Không có mặt thứ ba trên tờ: hỏi lại sau khi đã đọc xong vẫn không có ảnh.
        #expect(thumbnails.card(batchID: batch, page: page, side: 2) == nil)
        try await Task.sleep(for: .milliseconds(400))
        #expect(thumbnails.card(batchID: batch, page: page, side: 2) == nil)

        // Ô của cột nhập: Mặt trước đỏ ở ô đầu, Mặt sau xanh ở ô thứ hai.
        let record = try LandFormBed.record(model, batch, id)
        // Cửa sổ cao hơn dải ô để dải nằm trọn dưới thanh tiêu đề.
        let window = try await LandFormBed.host(LandFormAttachments(batchID: batch, record: record),
                                                size: NSSize(width: 420, height: 140))
        defer { window.close() }
        let view = try #require(window.contentView)
        let rep = try #require(view.bitmapImageRepForCachingDisplay(in: view.bounds))
        view.cacheDisplay(in: view.bounds, to: rep)
        let shown = Self.tally(try #require(rep.cgImage))
        let scale = CGFloat(rep.pixelsWide) / view.bounds.width
        let slot = LandFormAttachments.slotWidth * scale
        // Hàng ba ô đứng giữa cột: ô Mặt trước bắt đầu từ mép trái của hàng, không phải mép cửa sổ.
        let start = (view.bounds.width - LandFormAttachments.rowWidth) / 2 * scale
        #expect(shown.red > 0 && shown.blue > 0, "hai ô hiện ảnh: đỏ \(shown.red), xanh \(shown.blue)")
        #expect(shown.redBox.midX > start && shown.redBox.midX < start + slot,
                "ảnh đỏ nằm ở ô Mặt trước: \(shown.redBox), ô từ \(start) rộng \(slot)")
        #expect(shown.blueBox.minX > start + slot, "ảnh xanh nằm ở ô Mặt sau: \(shown.blueBox), ô từ \(start) rộng \(slot)")
        #expect(shown.redBox.width > slot * 0.6 && shown.blueBox.width > slot * 0.6,
                "mỗi ô là một mặt thẻ phủ gần hết ô, không phải cả tờ thu nhỏ: \(shown.redBox) \(shown.blueBox)")
    }

    @Test func aWholePagePhotoOrAJPEGPageIsStillOneSide() async throws {
        let model = try await LandFormBed.prepare()
        // Trang chụp cả tờ (một ảnh khổ A4).
        let photo = try await formCase(model, name: "chup-ca-to", gt: [Self.pdfPage(Self.photoSheet())])
        let photoPage = try #require(try LandFormBed.record(model, photo.batch, photo.id).gtPages.first)
        #expect(try await measured(model, photo.batch, photoPage) == 0)
        let photoRecord = try LandFormBed.record(model, photo.batch, photo.id)
        #expect(LandFormLink.shared.cards(of: photoRecord)[.front]?.id == photoPage.id)
        #expect(LandFormLink.shared.cards(of: photoRecord)[.back] == nil)
        #expect(!LandFormLink.shared.sharesOneSheet(photoRecord))

        // Trang JPEG (chụp một mặt thẻ): không đo, không bao giờ là tờ in thẻ.
        let image = try ScanImport.payload(fromImage: LandFormBed.cardPhoto("MAT TRUOC"))
        let jpeg = try await formCase(model, name: "trang-jpeg", gt: [image])
        let jpegPage = try #require(try LandFormBed.record(model, jpeg.batch, jpeg.id).gtPages.first)
        #expect(LandFormThumbnails.shared.sheetCards(batchID: jpeg.batch, page: jpegPage) == 0)
        let jpegRecord = try LandFormBed.record(model, jpeg.batch, jpeg.id)
        #expect(LandFormLink.shared.cards(of: jpegRecord)[.front]?.id == jpegPage.id)
        #expect(LandFormLink.shared.cards(of: jpegRecord)[.back] == nil)
        #expect(!LandFormLink.shared.sharesOneSheet(jpegRecord))

        // Hai trang GT riêng: mặt trước, mặt sau như trước nay, kể cả khi trang đầu là tờ in thẻ.
        let pair = try await formCase(model, name: "hai-trang", gt: [Self.pdfPage(Self.cardSheet()), image])
        let pairRecord = try LandFormBed.record(model, pair.batch, pair.id)
        _ = try await measured(model, pair.batch, pairRecord.gtPages[0])
        let pairCards = LandFormLink.shared.cards(of: pairRecord)
        let front = try #require(pairCards[.front]), back = try #require(pairCards[.back])
        #expect(front.id != back.id)
        #expect(Set([front.id, back.id]) == Set(pairRecord.gtPages.map(\.id)))
        #expect(!LandFormLink.shared.sharesOneSheet(pairRecord))
    }

    @Test func aRotatedOrRecroppedSheetIsNotTreatedAsACardSheet() async throws {
        let model = try await LandFormBed.prepare()
        let (batch, id) = try await formCase(model, name: "to-da-xoay", gt: [Self.pdfPage(Self.cardSheet())])
        try await waitForSheet(model, batch, id)
        let page = try #require(try LandFormBed.record(model, batch, id).gtPages.first)

        // Người dùng xoay tờ: tờ đã sửa, một trang là một mặt như cũ.
        LandFormCases.adopt(try await model.store.rotatePage(batchID: batch, caseID: id, kind: .gt, pageID: page.id), in: model)
        let turned = try LandFormBed.record(model, batch, id)
        #expect(turned.gtPages.first?.rotation == 90)
        #expect(LandFormThumbnails.shared.sheetCards(batchID: batch, page: try #require(turned.gtPages.first)) == 0)
        #expect(LandFormLink.shared.cards(of: turned)[.front]?.id == page.id)
        #expect(LandFormLink.shared.cards(of: turned)[.back] == nil)
        #expect(!LandFormLink.shared.sharesOneSheet(turned))

        // Xoay đủ vòng về như cũ: lại là tờ in thẻ.
        LandFormCases.adopt(try await model.store.rotatePage(batchID: batch, caseID: id, kind: .gt, pageID: page.id, degrees: 270),
                            in: model)
        let back = try LandFormBed.record(model, batch, id)
        #expect(back.gtPages.first?.rotation == 0)
        #expect(LandFormLink.shared.sharesOneSheet(back))

        // Tờ đã cắt lại (có ảnh gốc kèm): cũng không phải tờ in thẻ.
        let cut = try await formCase(model, name: "to-da-cat",
                                     gt: [Self.pdfPage(Self.cardSheet(), original: LandFormBed.cardPhoto("GOC"))])
        let cutPage = try #require(try LandFormBed.record(model, cut.batch, cut.id).gtPages.first)
        #expect(cutPage.originalFile != nil)
        #expect(LandFormThumbnails.shared.sheetCards(batchID: cut.batch, page: cutPage) == 0)
        let cutRecord = try LandFormBed.record(model, cut.batch, cut.id)
        #expect(LandFormLink.shared.cards(of: cutRecord)[.back] == nil)
        #expect(!LandFormLink.shared.sharesOneSheet(cutRecord))
    }

    @Test func removingEitherSideDeletesTheOneSheet() async throws {
        let model = try await LandFormBed.prepare()
        let link = LandFormLink.shared
        for item in [FormLinkItem.back, .front] {
            let (batch, id) = try await formCase(model, name: "xoa-\(item.rawValue)", gt: [Self.pdfPage(Self.cardSheet())])
            try await waitForSheet(model, batch, id)
            let page = try #require(try LandFormBed.record(model, batch, id).gtPages.first)
            let url = await model.store.pageURL(batchID: batch, page: page)
            #expect(FileManager.default.fileExists(atPath: url.path))

            let reply = await link.remove(item, for: LandFormLink.Target(batchID: batch, caseID: id))
            #expect(reply.ok, "\(item.title): \(reply.message)")
            #expect(try await LandFormBed.stored(model, batch, id).gtPages.isEmpty, "xóa \(item.title.lowercased()) là xóa cả tờ")
            let record = try LandFormBed.record(model, batch, id)
            #expect(record.gtPages.isEmpty)
            #expect(link.cards(of: record).isEmpty, "hai ô cùng trống")
            #expect(!link.sharesOneSheet(record))
            #expect(!FileManager.default.fileExists(atPath: url.path), "file tờ bị xóa khỏi kho")
            // Bấm bỏ lần nữa: không còn gì để bỏ, không xóa nhầm gì.
            let again = await link.remove(item == .back ? .front : .back, for: LandFormLink.Target(batchID: batch, caseID: id))
            #expect(!again.ok)
        }
    }

    // MARK: Chụp lại từ điện thoại

    /// Tờ in thẻ đã đo, điện thoại chụp lại mặt `item`: mặt kia lấy từ tờ thành trang riêng, ảnh mới vào chỗ mặt được chụp.
    /// GT thành hai trang mặt trước rồi mặt sau, file tờ cũ không còn, không mất mặt nào.
    private func retake(_ item: FormLinkItem, name: String) async throws {
        let model = try await LandFormBed.prepare()
        let link = LandFormLink.shared
        let (batch, id) = try await formCase(model, name: name, gt: [Self.pdfPage(Self.cardSheet())])
        try await waitForSheet(model, batch, id)
        let sheet = try #require(try LandFormBed.record(model, batch, id).gtPages.first)
        let sheetURL = await model.store.pageURL(batchID: batch, page: sheet)
        LandFormLink.readCardInfo = { _ in nil }
        defer { LandFormLink.readCardInfo = { CitizenCard.read(data: $0) } }

        // Ảnh mới là thẻ sáng trên nền tối: không đỏ, không xanh.
        let reply = await link.receive(item, LandFormBed.cardPhoto("MAT CHUP LAI", tint: 0.85),
                                       for: LandFormLink.Target(batchID: batch, caseID: id))
        #expect(reply.ok, "\(item.title): \(reply.message)")

        let stored = try await LandFormBed.stored(model, batch, id)
        let record = try LandFormBed.record(model, batch, id)
        #expect(record.gtPages == stored.gtPages)
        try #require(stored.gtPages.count == 2, "GT phải là hai trang mặt trước, mặt sau: \(stored.gtPages.map(\.file))")
        let front = stored.gtPages[0], back = stored.gtPages[1]
        #expect(front.id == sheet.id, "mặt trước giữ chỗ (và mã) của tờ cũ")
        #expect(back.id != sheet.id)
        #expect(!front.file.hasSuffix(".pdf") && !back.file.hasSuffix(".pdf"), "hai trang là ảnh từng mặt, không còn tờ")
        let cards = link.cards(of: record)
        #expect(cards[.front]?.id == front.id)
        #expect(cards[.back]?.id == back.id)
        #expect(!link.sharesOneSheet(record))

        // Mặt được giữ là đúng ảnh trên tờ; mặt chụp lại là ảnh mới (qua bước cắt, còn ảnh gốc).
        let kept = item == .back ? front : back, fresh = item == .back ? back : front
        let keptURL = await model.store.pageURL(batchID: batch, page: kept)
        let freshURL = await model.store.pageURL(batchID: batch, page: fresh)
        let keptImage = try #require(Self.image(at: keptURL)), freshImage = try #require(Self.image(at: freshURL))
        let keptTally = Self.tally(keptImage), freshTally = Self.tally(freshImage)
        if item == .back {
            #expect(keptTally.redShare > 0.9, "mặt trước còn là ảnh đỏ ở trên tờ: đỏ \(keptTally.redShare), xanh \(keptTally.blueShare)")
        } else {
            #expect(keptTally.blueShare > 0.9, "mặt sau còn là ảnh xanh ở dưới tờ: xanh \(keptTally.blueShare), đỏ \(keptTally.redShare)")
        }
        #expect(freshTally.redShare < 0.05 && freshTally.blueShare < 0.05, "\(item.title.lowercased()) là ảnh vừa chụp")
        #expect(fresh.originalFile != nil)

        // Điện thoại thấy đủ hai mặt, cả hai đã cắt: không nhắc chụp lại mặt lấy từ tờ.
        let state = link.state(for: LandFormLink.Target(batchID: batch, caseID: id))
        let frontEntry = try #require(state.items["truoc"]), backEntry = try #require(state.items["sau"])
        #expect(frontEntry.cropped && backEntry.cropped, "mặt trước cropped \(frontEntry.cropped), mặt sau cropped \(backEntry.cropped)")
        let keptEntry = item == .back ? frontEntry : backEntry
        #expect(keptEntry.warnings.isEmpty, "mặt lấy từ tờ không có lời nhắc: \(keptEntry.warnings)")

        // Mặt lấy từ tờ đã là ảnh thẻ gọn: ảnh gốc kèm theo chính là nó, nên tính là đã cắt và Cắt lại có ảnh để làm.
        let folder = sheetURL.deletingLastPathComponent()
        let keptOriginal = try #require(kept.originalFile, "mặt giữ lại phải có ảnh gốc kèm theo")
        #expect(try Data(contentsOf: folder.appendingPathComponent(keptOriginal)) == Data(contentsOf: keptURL),
                "ảnh gốc của mặt giữ lại là chính ảnh thẻ trên tờ")

        // File tờ cũ bị xóa; trong kho chỉ còn đúng file của hai trang (ảnh trang và ảnh gốc của từng trang).
        #expect(!FileManager.default.fileExists(atPath: sheetURL.path), "file tờ cũ không được bỏ lại")
        let files = Set(try FileManager.default.contentsOfDirectory(atPath: folder.path))
        #expect(files == Set(stored.gtPages.flatMap(\.allFiles)), "file trong kho: \(files.sorted())")
        #expect(files.count == 4, "hai trang, mỗi trang một ảnh và một ảnh gốc: \(files.sorted())")
    }

    @Test func retakingTheBackOfASheetKeepsItsFront() async throws {
        try await retake(.back, name: "chup-lai-mat-sau")
    }

    @Test func retakingTheFrontOfASheetKeepsItsBack() async throws {
        try await retake(.front, name: "chup-lai-mat-truoc")
    }

    // MARK: Bản dựng

    /// Trang thẻ (trang cuối) của bản dựng có hai ảnh thẻ cỡ thật, mặt trước (đỏ) trên mặt sau (xanh).
    private static func expectTwoCards(in data: Data) throws {
        let document = try #require(PDFDocument(data: data))
        #expect(document.pageCount == 2, "tờ đơn và một trang hai mặt thẻ")
        let cards = tally(try render(pdf: data, page: document.pageCount))
        // Mỗi mặt in đúng cỡ thẻ (85,6 mm ≈ 242,6 điểm). Lỗi cũ in cả tờ A4 thu về bề ngang một thẻ, nên mỗi mảng màu chỉ
        // rộng chừng 35 điểm.
        #expect(cards.redBox.width > 200 && cards.blueBox.width > 200,
                "hai ảnh thẻ cỡ thật: đỏ \(cards.redBox), xanh \(cards.blueBox)")
        #expect(cards.redBox.height > 120 && cards.blueBox.height > 120)
        #expect(cards.redBox.maxY <= cards.blueBox.minY, "mặt trước ở trên mặt sau: đỏ \(cards.redBox), xanh \(cards.blueBox)")
    }

    @Test func thePrintedFormCarriesTheTwoCardImagesOfTheSheet() async throws {
        let model = try await LandFormBed.prepare()
        let (batch, id) = try await formCase(model, name: "in-kem-the", gt: [Self.pdfPage(Self.cardSheet())])
        try await waitForSheet(model, batch, id)
        let record = try LandFormBed.record(model, batch, id)
        let data = try #require(await LandFormDocuments.pdf(batchID: batch, record: record, withCards: true))
        try Self.expectTwoCards(in: data)
        // Bản không kèm thẻ vẫn chỉ là tờ đơn.
        let plain = try #require(await LandFormDocuments.document(batchID: batch, record: record, withCards: false))
        #expect(plain.pageCount == 1)
    }

    @Test func printingAFormWhoseSheetWasNeverShownStillCarriesBothCards() async throws {
        let model = try await LandFormBed.prepare()
        let (batch, id) = try await formCase(model, name: "in-chua-do", gt: [Self.pdfPage(Self.cardSheet())])
        let record = try LandFormBed.record(model, batch, id)
        let page = try #require(record.gtPages.first)
        // Chưa ô nào hiện hồ sơ này, tờ chưa đo: tờ chỉ đứng ở ô Mặt trước lúc dựng.
        #expect(LandFormThumbnails.shared.sheetCards(batchID: batch, page: page) == nil)
        #expect(LandFormDocuments.cardPages(of: record).map(\.id) == [page.id])
        let data = try #require(await LandFormDocuments.pdf(batchID: batch, record: record, withCards: true))
        try Self.expectTwoCards(in: data)
    }
}
