import CoreGraphics
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

/// Đường đi trọn vẹn của app: điền mẫu rồi dựng PDF từ chính file Word vừa điền. Dữ liệu hư cấu.
@Suite struct LandFormComposerTests {
    private static func encode(_ image: CGImage, as type: UTType) -> Data {
        let data = NSMutableData()
        let dest = CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(dest, image, nil)
        CGImageDestinationFinalize(dest)
        return data as Data
    }

    private static func signature() -> Data {
        let c = CGContext(data: nil, width: 600, height: 240, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
        c.setStrokeColor(CGColor(gray: 0, alpha: 1))
        c.setLineWidth(6)
        c.move(to: CGPoint(x: 30, y: 60))
        for point in [CGPoint(x: 120, y: 200), CGPoint(x: 200, y: 50), CGPoint(x: 300, y: 180), CGPoint(x: 560, y: 160)] { c.addLine(to: point) }
        c.strokePath()
        return encode(c.makeImage()!, as: .png)
    }

    private static func card(_ gray: CGFloat) -> Data {
        let c = CGContext(data: nil, width: 1012, height: 638, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(CGColor(gray: gray, alpha: 1))
        c.fill(CGRect(x: 0, y: 0, width: 1012, height: 638))
        return encode(c.makeImage()!, as: .jpeg)
    }

    private static func person(_ template: LandFormTemplate) -> LandForm {
        var form = LandForm(template: template)
        form.fullName = "Trần Thị Mẫu"
        form.idNumber = "001099000001"
        form.address = "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"
        form.phone = "0900000000"
        form.recipient = "Ủy ban nhân dân xã Mẫu Sơn"
        form.place = "Mẫu Sơn"
        form.day = 11
        form.month = 11
        form.year = 2026
        form.parcel = LandParcel(number: "123", sheet: "45", address: "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu", area: "250,5",
                                 landUse: "ONT+CLN", term: "Lâu dài", origin: "Nhận chuyển nhượng")
        form.since = "1993"
        return form
    }

    @Test func aPlainFormIsOnePageWithTheTypedValues() throws {
        for template in [LandFormTemplate.residential, .farmSingle] {
            let made = try LandFormComposer.compose(Self.person(template))
            #expect(made.pageCount == 1)
            #expect(made.formPageCount == 1)
            #expect(made.cardPDF() == nil)
            let text = try #require(PDFDocument(data: made.pdf)?.string)
            #expect(text.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI"))
            // Họ tên in hoa đậm có chữ "Ị": chép và tìm trong PDF phải ra đúng chữ.
            #expect(text.contains("TRẦN THỊ MẪU"))
            #expect(text.contains("Kính gửi: Ủy ban nhân dân xã Mẫu Sơn"))
            #expect(text.contains("001099000001"))
            #expect(text.contains("250,5"))
            // File Word của cùng lần dựng mở lại được.
            let again = try DocxArchive(data: made.docx)
            #expect(again.text("word/document.xml")?.contains("TRẦN THỊ MẪU") == true)
        }
    }

    @Test func aSignedFormStaysOnOnePageAndTheCardSheetFollows() throws {
        for template in [LandFormTemplate.residential, .farmSingle] {
            let made = try LandFormComposer.compose(Self.person(template), signature: Self.signature(), cards: [Self.card(0.9), Self.card(0.8)])
            #expect(made.pageCount == 2)
            #expect(made.formPageCount == 1)
            let form = try #require(made.formPDF())
            let cards = try #require(made.cardPDF())
            let formDocument = try #require(PDFDocument(data: form))
            let cardDocument = try #require(PDFDocument(data: cards))
            #expect(formDocument.pageCount == 1)
            #expect(cardDocument.pageCount == 1)
            #expect(formDocument.string?.contains("TRẦN THỊ MẪU") == true)
            // Trang căn cước chỉ có ảnh.
            #expect((cardDocument.string ?? "").trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
            // Tách trang giữ nguyên khổ A4.
            let box = try #require(formDocument.page(at: 0)?.bounds(for: .mediaBox))
            #expect(abs(box.width - 595.28) < 0.5)
            #expect(abs(box.height - 841.89) < 0.5)
        }
    }

    @Test func aParcelListSpreadsOverPagesAndCardsStayLast() throws {
        var form = Self.person(.farmMulti)
        form.parcels = (0..<45).map {
            LandParcel(number: "\(100 + $0)", sheet: "7", address: "Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu", area: "30\($0 % 10),0",
                       landUse: "LUC", term: "50 năm", origin: "Nhà nước giao đất không thu tiền sử dụng đất")
        } + [LandParcel()]
        let made = try LandFormComposer.compose(form, signature: Self.signature(), cards: [Self.card(0.9), Self.card(0.8)])
        #expect(made.pageCount >= 4)
        #expect(made.formPageCount == made.pageCount - 1)
        let text = try #require(PDFDocument(data: made.pdf)?.string)
        #expect(text.contains("Tổng số thửa đất: 45"))
        #expect(text.contains("DANH SÁCH CÁC THỬA ĐẤT"))
        #expect(text.contains("144"))
        let cards = try #require(made.cardPDF())
        #expect(PDFDocument(data: cards)?.pageCount == 1)
        // File đơn của hồ sơ gồm cả trang đơn lẫn các trang danh sách thửa, chữ chép ra vẫn đúng ("ĐỊNH CƯ" đậm).
        let formFile = try #require(made.formPDF())
        let formDocument = try #require(PDFDocument(data: formFile))
        #expect(formDocument.pageCount == made.formPageCount)
        #expect(formDocument.string?.contains("ĐỊNH CƯ Ở NƯỚC NGOÀI") == true)
    }

    @Test func oneCardFaceStillMakesACardSheet() throws {
        let made = try LandFormComposer.compose(Self.person(.residential), cards: [Self.card(0.9)])
        #expect(made.pageCount == 2)
        #expect(made.formPageCount == 1)
    }

    @Test func emptyFieldsPrintDotsToWriteByHand() throws {
        let made = try LandFormComposer.compose(LandForm(template: .residential))
        #expect(made.pageCount == 1)
        let text = try #require(PDFDocument(data: made.pdf)?.string)
        #expect(text.contains("Kính gửi: " + LandForm.longBlank))
        #expect(!text.contains("{{"))
        #expect(!text.contains("Việt Yên"))
    }

    @Test func bracesInTypedTextAreRefused() {
        var form = Self.person(.residential)
        form.address = "Thôn {{HO_TEN}}"
        #expect(throws: LandFormError.bracesInInput) { _ = try LandFormComposer.compose(form) }
    }
}
