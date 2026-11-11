import AppKit
import CoreGraphics
import Foundation
import ImageIO
import PDFKit
import Testing
import UniformTypeIdentifiers
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Cửa sổ Đơn đăng ký đất đai qua `LandFormModel` thật: địa bàn, dựng bản xem trước, ảnh thẻ và chữ ký, lưu hồ sơ đơn.
/// Mọi tên, số và ảnh đều hư cấu, dựng bằng mã.
@MainActor
@Suite(.serialized)
struct AppLandFormTests {
    private static func defaults() -> UserDefaults {
        let name = "landform-test-\(UUID().uuidString)"
        let made = UserDefaults(suiteName: name)!
        made.removePersistentDomain(forName: name)
        return made
    }

    private static let sample = LandLocality(level: .commune, name: "Mẫu Sơn", province: "Tỉnh Mẫu", communeCode: "01234",
                                             hamlets: ["Đồng Mẫu", "Bãi Mẫu"])

    private static func encode(_ image: CGImage, as type: UTType) -> Data {
        let data = NSMutableData()
        let dest = CGImageDestinationCreateWithData(data, type.identifier as CFString, 1, nil)!
        CGImageDestinationAddImage(dest, image, nil)
        CGImageDestinationFinalize(dest)
        return data as Data
    }

    /// Chữ ký giả: một nét gấp khúc đen trên nền trong suốt.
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

    /// Ảnh chụp giả một mặt thẻ: thẻ sáng có vài dòng chữ, nằm trên nền tối.
    private static func cardPhoto(_ caption: String) -> Data {
        let c = CGContext(data: nil, width: 1600, height: 1200, bitsPerComponent: 8, bytesPerRow: 0,
                          space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
        c.setFillColor(CGColor(red: 0.16, green: 0.17, blue: 0.2, alpha: 1))
        c.fill(CGRect(x: 0, y: 0, width: 1600, height: 1200))
        c.setFillColor(CGColor(red: 0.93, green: 0.95, blue: 0.97, alpha: 1))
        c.fill(CGRect(x: 294, y: 281, width: 1012, height: 638))
        let font = CTFontCreateWithName("Helvetica" as CFString, 40, nil)
        for (index, line) in [caption, "CAN CUOC MAU", "Du lieu hu cau"].enumerated() {
            c.textPosition = CGPoint(x: 340, y: 820 - CGFloat(index) * 90)
            CTLineDraw(CTLineCreateWithAttributedString(NSAttributedString(string: line, attributes: [
                .font: font, .foregroundColor: CGColor(gray: 0.1, alpha: 1),
            ])), c)
        }
        return encode(c.makeImage()!, as: .jpeg)
    }

    private static func pdfText(_ model: LandFormModel) async -> String {
        guard let made = await model.currentOutput() else { return "" }
        return PDFDocument(data: made.pdf)?.string ?? ""
    }

    @Test func recipientPlaceAndTodayComeFromTheLocality() async throws {
        let model = LandFormModel(defaults: Self.defaults())
        // Chưa khai địa bàn: không in tên xã nào, để dòng chấm cho người viết tay.
        let empty = await Self.pdfText(model)
        #expect(empty.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI"))
        #expect(!empty.contains("Việt Yên"))

        model.upsert(Self.sample)
        #expect(model.localityID == Self.sample.id)
        #expect(model.form.parcel.landUse == "ONT")
        model.form.fullName = "Nguyễn Văn Mẫu"
        let text = await Self.pdfText(model)
        #expect(text.contains("Kính gửi: Ủy ban nhân dân xã Mẫu Sơn"))
        #expect(text.contains("NGUYỄN VĂN MẪU"))
        let today = Calendar(identifier: .gregorian).dateComponents([.day, .month, .year], from: Date())
        #expect(text.contains("Mẫu Sơn, ngày \(today.day!) tháng \(today.month!) năm \(today.year!)"))
        #expect(model.addressChoices == ["Thôn Đồng Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu", "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"])
    }

    @Test func localitiesSurviveReopeningTheApp() {
        let store = Self.defaults()
        let first = LandFormModel(defaults: store)
        first.upsert(Self.sample)
        first.form.template = .farmSingle
        let again = LandFormModel(defaults: store)
        #expect(again.localities == [Self.sample])
        #expect(again.localityID == Self.sample.id)
        #expect(again.form.template == .farmSingle)
        // Đơn của người trước không được giữ qua lần mở sau.
        #expect(again.form.fullName.isEmpty)
    }

    @Test func switchingTemplatesKeepsTypedFieldsAndDropsThePresetCode() {
        let model = LandFormModel(defaults: Self.defaults())
        model.upsert(Self.sample)
        model.form.fullName = "Trần Thị Mẫu"
        model.form.parcel.number = "12"
        model.form.template = .farmSingle
        #expect(model.form.fullName == "Trần Thị Mẫu")
        #expect(model.form.parcel.number == "12")
        #expect(model.form.parcel.landUse.isEmpty)
        model.form.template = .farmMulti
        #expect(model.form.parcels.count == 2)
        model.form.template = .residential
        #expect(model.form.parcel.landUse == "ONT")
    }

    @Test func aNewFormDropsThePersonButKeepsTemplateAndLocality() async {
        let model = LandFormModel(defaults: Self.defaults())
        model.upsert(Self.sample)
        model.form.template = .farmSingle
        model.form.fullName = "Lê Văn Mẫu"
        model.form.attachments = ["CCCD", "Giấy viết tay", ""]
        let signed = await model.receive(.signature, Self.signature())
        #expect(signed.ok)
        let before = model.linkState
        #expect(before.items["chu_ky"] != nil)
        #expect(model.hasContent)

        model.startNew()
        #expect(model.form.fullName.isEmpty)
        #expect(model.form.attachments == ["CCCD", "", ""])
        #expect(model.form.template == .farmSingle)
        #expect(model.localityID == Self.sample.id)
        #expect(model.signature == nil)
        #expect(!model.hasContent)
        // Điện thoại nhận ra Mac đã sang người kế tiếp.
        #expect(model.linkState.form != before.form)
        #expect(model.linkState.items.isEmpty)
    }

    @Test func signatureAndCardsReachThePrintedForm() async throws {
        let model = LandFormModel(defaults: Self.defaults())
        model.upsert(Self.sample)
        model.form.fullName = "Nguyễn Văn Mẫu"
        let first = await model.currentOutput()
        let plain = try #require(first)
        #expect(plain.pageCount == 1)
        #expect(plain.cardPDF() == nil)

        let bad = await model.receive(.signature, Data("không phải ảnh".utf8))
        #expect(!bad.ok)
        #expect(model.signature == nil)

        let reply1 = await model.receive(.signature, Self.signature())
        #expect(reply1.ok)
        let reply2 = await model.receive(.front, Self.cardPhoto("MAT TRUOC"))
        #expect(reply2.ok)
        let reply3 = await model.receive(.back, Self.cardPhoto("MAT SAU"))
        #expect(reply3.ok)
        #expect(model.isSigned)
        let state = model.linkState
        #expect(Set(state.items.keys) == ["truoc", "sau", "chu_ky"])
        #expect(state.revision == 3)

        let second = await model.currentOutput()
        let made = try #require(second)
        // Đơn một thửa có chữ ký vẫn một trang; trang căn cước theo sau.
        #expect(made.pageCount == 2)
        #expect(made.formPageCount == 1)
        let cards = try #require(made.cardPDF())
        #expect(PDFDocument(data: cards)?.pageCount == 1)

        let removed = model.remove(.back)
        #expect(removed.ok)
        #expect(!model.isSigned)
        #expect(model.linkState.items["sau"] == nil)
    }

    @Test func savingWritesTheCaseFolderOnceAndRefusesToOverwrite() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("landform-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: root) }
        let model = LandFormModel(defaults: Self.defaults())
        model.upsert(Self.sample)
        model.form.fullName = "Nguyễn Văn Mẫu"
        model.form.parcel.address = "Thôn Bãi Mẫu, Xã Mẫu Sơn, Tỉnh Mẫu"

        // Thiếu tờ, thửa, chữ ký, hai mặt thẻ: hộp hỏi chỉ liệt kê, không lưu gì.
        model.askToSave()
        let lacking = try #require(model.savePrompt)
        #expect(lacking.missing.count == 4)
        await model.save(lacking, root: root)
        #expect(!FileManager.default.fileExists(atPath: root.path))

        model.form.parcel.sheet = "45"
        model.form.parcel.number = "123"
        let reply4 = await model.receive(.signature, Self.signature())
        #expect(reply4.ok)
        let reply5 = await model.receive(.front, Self.cardPhoto("MAT TRUOC"))
        #expect(reply5.ok)
        let reply6 = await model.receive(.back, Self.cardPhoto("MAT SAU"))
        #expect(reply6.ok)
        model.askToSave()
        let ready = try #require(model.savePrompt)
        #expect(ready.missing.isEmpty)
        #expect(ready.code == "CHUACOGIAY_01234_45_123")
        // Thôn mặc định lấy theo địa chỉ thửa.
        #expect(ready.hamlet == "Bãi Mẫu")

        await model.save(ready, root: root)
        #expect(model.savePrompt == nil)
        #expect(model.alert == nil)
        let folder = root.appendingPathComponent("Bãi Mẫu/CHUACOGIAY_01234_45_123")
        let form = folder.appendingPathComponent("CHUACOGIAY_01234_45_123 - GCN.pdf")
        let card = folder.appendingPathComponent("CHUACOGIAY_01234_45_123 - GT.pdf")
        #expect(PDFDocument(url: form)?.pageCount == 1)
        #expect(PDFDocument(url: card)?.pageCount == 1)
        #expect(PDFDocument(url: form)?.string?.contains("NGUYỄN VĂN MẪU") == true)
        let saved = try Data(contentsOf: form)

        // Lưu lần nữa: báo trùng, file cũ còn nguyên.
        model.askToSave()
        let repeated = try #require(model.savePrompt)
        await model.save(repeated, root: root)
        #expect(model.alert != nil)
        let kept = try Data(contentsOf: form)
        #expect(kept == saved)
    }

    /// Căn cước lấy từ GT của một hồ sơ đã quét: hai trang đầu, đặt đúng ô theo mặt đã đo, kể cả trang PDF của Scan Documents.
    @Test func cardsComeFromTheScannedPagesOfACase() async throws {
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("landform-pages-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        func flat(_ gray: CGFloat) -> CGImage {
            let c = CGContext(data: nil, width: 1012, height: 638, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
            c.setFillColor(CGColor(gray: gray, alpha: 1))
            c.fill(CGRect(x: 0, y: 0, width: 1012, height: 638))
            return c.makeImage()!
        }
        // Mặt sau (tối hơn) chụp trước, là ảnh JPEG; mặt trước chụp sau, là PDF một trang.
        try Self.encode(flat(0.3), as: .jpeg).write(to: folder.appendingPathComponent("sau.jpg"))
        let bytes = NSMutableData()
        var box = CGRect(x: 0, y: 0, width: 506, height: 319)
        let pdf = CGContext(consumer: CGDataConsumer(data: bytes)!, mediaBox: &box, nil)!
        pdf.beginPDFPage(nil)
        pdf.draw(flat(0.9), in: box)
        pdf.endPDFPage()
        pdf.closePDF()
        try (bytes as Data).write(to: folder.appendingPathComponent("truoc.pdf"))

        var record = CaseRecord()
        record.gtPages = [PageRecord(file: "sau.jpg", width: 1012, height: 638, cardSide: .back),
                          PageRecord(file: "truoc.pdf", width: 506, height: 319, cardSide: .front),
                          PageRecord(file: "thua.jpg", width: 10, height: 10)]
        let model = LandFormModel(defaults: Self.defaults())
        await model.useCards(of: record) { folder.appendingPathComponent($0.file) }
        #expect(model.alert == nil)
        #expect(Set(model.cards.keys) == [.front, .back])
        func brightness(_ item: FormLinkItem) throws -> CGFloat {
            let data = try #require(model.cards[item]?.jpeg)
            let image = try #require(NSBitmapImageRep(data: data))
            return try #require(image.colorAt(x: image.pixelsWide / 2, y: image.pixelsHigh / 2)?.usingColorSpace(.deviceGray)).whiteComponent
        }
        let front = try brightness(.front), back = try brightness(.back)
        // Mặt trước là tờ sáng, mặt sau là tờ tối: sai ô thì hai số này đảo nhau.
        #expect(front > back + 0.3)
        let made = await model.currentOutput()
        #expect(made?.pageCount == 2)

        // Hồ sơ có GT không đọc được: báo, thẻ đang có giữ nguyên.
        var broken = CaseRecord()
        broken.gtPages = [PageRecord(file: "khong-co.jpg", width: 10, height: 10)]
        await model.useCards(of: broken) { folder.appendingPathComponent($0.file) }
        #expect(model.alert != nil)
        #expect(model.cards.count == 2)
    }

    /// Ảnh thẻ còn đang cắt (vài giây) mà Mac bấm Đơn mới: ảnh về muộn bị bỏ, điện thoại được báo, đơn mới vẫn trống.
    @Test func aPhotoStillBeingProcessedDoesNotLandInTheNextForm() async throws {
        let model = LandFormModel(defaults: Self.defaults())
        let photo = Self.cardPhoto("MAT TRUOC")
        let sending = Task { @MainActor in await model.receive(.front, photo) }
        for _ in 0..<500 where model.receiving == 0 { try await Task.sleep(for: .milliseconds(2)) }
        #expect(model.receiving == 1)
        #expect(model.cards.isEmpty, "ảnh phải còn đang xử lý lúc bấm Đơn mới, nếu không ca này không kiểm gì")
        model.startNew()
        let reply = await sending.value
        #expect(!reply.ok)
        #expect(reply.message == LandFormModel.movedOn)
        #expect(model.cards.isEmpty)
        #expect(model.receiving == 0)
        #expect(model.linkState.items.isEmpty)
    }
}
