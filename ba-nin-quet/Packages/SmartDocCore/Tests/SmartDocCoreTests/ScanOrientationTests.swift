import AppKit
import ImageIO
import UniformTypeIdentifiers
import PDFKit
import Testing
@testable import SmartDocCore

@Suite(.serialized) struct ScanOrientationTests {
    private func photo(_ image: CGImage) throws -> PagePayload {
        let data = try #require(NSBitmapImageRep(cgImage: image).representation(using: .jpeg, properties: [.compressionFactor: 0.9]))
        return PagePayload(jpeg: data, width: image.width, height: image.height)
    }

    @Test(arguments: [0, 90, 180, 270])
    func landscapeCoverReadsUprightAtEveryPhoneAngle(turn: Int) throws {
        let image = try #require(ImageTools.rotated(FakeCover.oldCover(), degrees: turn))
        let payload = try photo(image)
        let oriented = payload.autoOriented()
        #expect(oriented.rotation == (360 - turn) % 360)
        #expect(oriented.enhanced().page.rotation == oriented.rotation)
        #expect(oriented.data == payload.data)
    }

    @Test func keepPortraitAndBlankPages() throws {
        let portrait = try photo(FakeCover.portrait()).autoOriented()
        #expect(portrait.rotation == 0)
        let blank = try photo(FakeCover.page(width: 1200, height: 800, texts: [], qr: false)).autoOriented()
        #expect(blank.rotation == 0)
    }

    /// Dòng trạng thái và nhật ký cần biết trang đã xoay vì đọc chắc, hay giữ nguyên vì không đọc được chữ.
    @Test func measureSaysHowSureTheTurnIs() throws {
        let sideways = try #require(ImageTools.rotated(FakeCover.oldCover(), degrees: 90))
        let turned = try photo(sideways).autoOriented()
        let measure = try #require(turned.orientation)
        #expect(measure.isConfident && measure.rotation == 270 && turned.rotation == 270)
        #expect(measure.strength >= ScanOrientation.minimumVotes && measure.share >= ScanOrientation.minimumShare)

        let blank = try photo(FakeCover.page(width: 1200, height: 800, texts: [], qr: false)).autoOriented()
        let unread = try #require(blank.orientation)
        #expect(!unread.isConfident && unread.rotation == 0 && unread.strength == 0 && unread.share == 0)

        let untouched = try photo(sideways)
        #expect(untouched.orientation == nil, "Trang chưa qua đo thì không có kết quả đo")
    }

    /// Bìa GCN đọc ra cụm từ của GCN; thẻ căn cước thì không, để tự xếp loại không phải dựa vào tỷ lệ cạnh.
    @Test func deedCoverYieldsDeedPhrasesAndCardsDoNot() throws {
        let cover = try photo(FakeCover.oldCover()).autoOriented()
        let measure = try #require(cover.orientation)
        #expect(measure.gcnPhrases >= 1, "bìa có GIẤY CHỨNG NHẬN và QUYỀN SỬ DỤNG ĐẤT")
        var skewed = PagePayload(jpeg: cover.data, width: 2135, height: 1371, crop: .cropped)
        skewed.orientation = measure
        #expect(DocumentKindGuess.guess(skewed) == DocumentKindGuess.Guess(kind: .gcn, reason: "chữ trên GCN"))

        let card = FakeCover.page(width: 1200, height: 750, texts: [
            .init(value: "CĂN CƯỚC CÔNG DÂN", x: 180, y: 540, size: 60, bold: true),
            .init(value: "Họ và tên: NGƯỜI KIỂM THỬ", x: 180, y: 400, size: 42),
            .init(value: "Nơi thường trú: Thôn Hồ Dầu, Xã Cẩm Lý", x: 180, y: 300, size: 36)
        ], qr: false)
        let cardMeasure = try #require(try photo(card).autoOriented().orientation)
        #expect(cardMeasure.gcnPhrases == 0)
    }

    @Test func shortIsolatedMarkDoesNotTurnAnOtherwiseBlankSheet() throws {
        let page = FakeCover.page(width: 900, height: 700,
                                  texts: [.init(value: "GT", x: 250, y: 280, size: 42)], qr: false)
        let sideways = try #require(ImageTools.rotated(page, degrees: 90))
        #expect(try photo(sideways).autoOriented().rotation == 0)
    }

    @Test func cardPhotoHonorsEXIFBeforeMeasuringItsText() throws {
        let upright = FakeCover.page(width: 1200, height: 750, texts: [
            .init(value: "CĂN CƯỚC CÔNG DÂN", x: 180, y: 540, size: 60, bold: true),
            .init(value: "Họ và tên: NGƯỜI KIỂM THỬ", x: 180, y: 400, size: 42),
            .init(value: "Ngày sinh", x: 180, y: 300, size: 42)
        ], qr: false)
        let tilted = try #require(ImageTools.rotated(upright, degrees: 270))
        for (exif, expected) in [(CGImagePropertyOrientation.up, 90), (.right, 0)] {
            let data = NSMutableData()
            let dest = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
            CGImageDestinationAddImage(dest, tilted, [kCGImagePropertyOrientation: exif.rawValue] as CFDictionary)
            #expect(CGImageDestinationFinalize(dest))
            let photo = try ScanImport.payload(fromImage: data as Data, crop: false)
            #expect(photo.autoOriented().rotation == expected)
        }
    }

    @Test func eachPDFPageUsesItsDisplayedOrientationIncludingNativeRotation() throws {
        let left = try #require(ImageTools.rotated(FakeCover.oldCover(), degrees: 270))
        let doc = PDFDocument()
        for native in [0, 90, 180, 270] {
            let page = try #require(PDFPage(image: NSImage(cgImage: left, size: .zero)))
            page.rotation = native
            doc.insert(page, at: doc.pageCount)
        }
        let data = try #require(doc.dataRepresentation())
        let payloads = try ScanImport.payloads(fromPDF: data)
        let corrected = payloads.map { $0.autoOriented() }
        #expect(corrected.map(\.rotation) == [90, 0, 270, 180])
        #expect(corrected.map(\.data) == payloads.map(\.data))
    }

    @Test func saveRetakeManualTurnAndReopen() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root)
        let batch = try await store.createBatch(name: "test-orientation")
        let image = try #require(ImageTools.rotated(FakeCover.portrait(), degrees: 90))
        let payload = try photo(image).autoOriented()
        let created = try await store.commit(pages: [payload], to: .newCaseFromGT(batchID: batch.id))
        let page = try #require(created.batch.cases.first?.gtPages.first)
        #expect(page.rotation == 270)
        let rotated = try await store.rotatePage(batchID: batch.id, caseID: created.caseID, kind: .gt, pageID: page.id)
        #expect(rotated.cases.first?.gtPages.first?.rotation == 0)

        let target = ScanTarget.recapture(batchID: batch.id, caseID: created.caseID, kind: .gt, pageID: page.id)
        _ = try await store.commit(pages: [payload.enhanced().page], to: target)
        let reopened = try BatchStore(root: root)
        let saved = try await reopened.batch(batch.id)
        let retake = try #require(saved.cases.first?.gtPages.first)
        #expect(retake.id == page.id && retake.rotation == 270)
        #expect(retake.enhancement == .current)
    }
}
