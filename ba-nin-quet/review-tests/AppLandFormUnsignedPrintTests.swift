import AppKit
import Foundation
import PDFKit
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// In Đơn không chữ ký: đơn đã thêm chữ ký (bản phác thảo iPhone, file, web QR) vẫn in được tờ đơn trống chỗ ký cho người
/// dân ký tay. Bản in đó dựng như đơn chưa ký, còn chữ ký vẫn ở trong kho cho lần in sau. Dựng thật bằng `LandFormDocuments`
/// (hộp in không mở trong test), so hình trang in.
@MainActor
@Suite(.serialized)
struct AppLandFormUnsignedPrintTests {
    /// Trang đầu của bản in vẽ ra ảnh xám 72 dpi, để so đúng thứ sẽ ra giấy.
    private func pixels(_ data: Data) throws -> [UInt8] {
        let page = try #require(PDFDocument(data: data)?.page(at: 0))
        let box = page.bounds(for: .mediaBox)
        let width = Int(box.width), height = Int(box.height)
        var bytes = [UInt8](repeating: 255, count: width * height)
        try bytes.withUnsafeMutableBytes { raw in
            let context = try #require(CGContext(data: raw.baseAddress, width: width, height: height, bitsPerComponent: 8,
                                                 bytesPerRow: width, space: CGColorSpaceCreateDeviceGray(),
                                                 bitmapInfo: CGImageAlphaInfo.none.rawValue))
            context.setFillColor(gray: 1, alpha: 1)
            context.fill(CGRect(x: 0, y: 0, width: width, height: height))
            page.draw(with: .mediaBox, to: context)
        }
        return bytes
    }

    /// Số điểm ảnh khác nhau rõ (lệch quá 64 mức xám) giữa hai trang.
    private func differing(_ a: [UInt8], _ b: [UInt8]) -> Int {
        zip(a, b).reduce(0) { $0 + (abs(Int($1.0) - Int($1.1)) > 64 ? 1 : 0) }
    }

    @Test func aSignedFormPrintsWithABlankSignatureLineOnRequest() async throws {
        let model = try await LandFormBed.prepare()
        model.composeFormDocument = { batchID, record, withCards in
            await LandFormDocuments.document(batchID: batchID, record: record, withCards: withCards)
        }
        model.alert = nil
        let batch = try await LandFormBed.formBatch(model, name: "in-khong-ky-\(UUID().uuidString.prefix(6))")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let lot = try #require(model.batches.first { $0.id == batch.id })

        // Chưa ký: không có lệnh in không chữ ký, và in "không chữ ký" cũng ra đúng bản thường.
        let blank = try LandFormBed.record(model, batch.id, id)
        #expect(!blank.printsAddedSignature)
        #expect(![(lot, blank)].haveAddedSignature)
        let plain = try #require(await PrintCenter.shared.compose([(lot, blank)], scope: .only(.gcn), model: model))
        let plainAsked = try #require(await PrintCenter.shared.compose([(lot, blank)], scope: .only(.gcn), model: model, signed: false))
        #expect(plainAsked.title == plain.title, "đơn chưa ký thì tên bản in không thêm \"không chữ ký\"")

        // Thêm chữ ký như ô chữ ký của đơn.
        let ink = try SignatureInk.normalized(LandFormBed.signature())
        model.replace(try await model.store.setSignature(batchID: batch.id, caseID: id, png: ink))
        let signed = try LandFormBed.record(model, batch.id, id)
        #expect(signed.printsAddedSignature)
        #expect([(lot, signed)].haveAddedSignature)

        let withInk = try #require(await PrintCenter.shared.compose([(lot, signed)], scope: .only(.gcn), model: model))
        let without = try #require(await PrintCenter.shared.compose([(lot, signed)], scope: .only(.gcn), model: model, signed: false))
        #expect(model.alert == nil, "\(model.alert?.title ?? ""): \(model.alert?.message ?? "")")
        #expect(without.title == withInk.title + " không chữ ký", "tên lệnh in và file PDF nói rõ bản không chữ ký")
        #expect(PDFDocument(data: without.data)?.pageCount == PDFDocument(data: withInk.data)?.pageCount)

        // Bản không chữ ký giống hệt tờ đơn chưa ký; bản thường có nét chữ ký.
        let unsignedPage = try pixels(without.data)
        let plainPage = try pixels(plain.data)
        let signedPage = try pixels(withInk.data)
        #expect(differing(unsignedPage, plainPage) == 0, "bản in không chữ ký phải như đơn chưa ký")
        let strokes = differing(signedPage, unsignedPage)
        #expect(strokes > 200, "bản in thường phải có nét chữ ký (lệch \(strokes) điểm ảnh)")

        // Chữ ký vẫn còn trong đơn và trong kho; in thường lần nữa vẫn có chữ ký.
        let stored = try await LandFormBed.stored(model, batch.id, id)
        #expect(stored.form?.signature == signed.form?.signature)
        #expect(await model.store.signatureURL(batchID: batch.id, record: stored).map { FileManager.default.fileExists(atPath: $0.path) } == true)
        let again = try #require(await PrintCenter.shared.compose([(lot, stored)], scope: .only(.gcn), model: model))
        #expect(differing(try pixels(again.data), signedPage) == 0, "lần in sau vẫn kèm chữ ký")
    }

    /// Các món trong menu mũi tên của nút In, kèm tooltip của nút. Nút tách đôi của SwiftUI là `NSSegmentedControl`, menu
    /// gắn ở ô mũi tên và chỉ có món khi sắp mở: gọi `menuNeedsUpdate` của nó để có món mà không hiện menu lên màn hình.
    private func printMenu(_ model: AppModel, _ lot: Batch, _ record: CaseRecord) async throws -> (titles: [String], help: String) {
        let window = try await LandFormBed.host(PrintButton(batch: lot, record: record, kind: .gcn).environmentObject(model),
                                                size: NSSize(width: 200, height: 60))
        defer { window.close() }
        let views = LandFormBed.subviews(of: try #require(window.contentView))
        let button = try #require(views.compactMap { $0 as? NSSegmentedControl }.first, "không thấy nút In tách đôi")
        let menu = try #require((0..<button.segmentCount).lazy.compactMap { button.menu(forSegment: $0) }.first)
        let coordinator = try #require(menu.delegate as? NSObject)
        _ = coordinator.perform(#selector(NSMenuDelegate.menuNeedsUpdate(_:)), with: menu)
        // Tooltip của SwiftUI đọc qua cây trợ năng, theo nhãn của nút.
        var help = ""
        func walk(_ node: AnyObject, _ depth: Int) {
            guard help.isEmpty, depth < 40 else { return }
            if node.accessibilityLabel?() as String? == "In Đơn" {
                help = (node.accessibilityHelp?() as String?) ?? ""
                return
            }
            for child in (node.accessibilityChildren?() as [Any]?) ?? [] { walk(child as AnyObject, depth + 1) }
        }
        walk(try #require(window.contentView), 0)
        return (menu.items.map(\.title).filter { !$0.isEmpty }, help)
    }

    @Test func thePrintMenuOffersAnUnsignedFormOnlyOnceSigned() async throws {
        let model = try await LandFormBed.prepare()
        NSApplication.shared.accessibilitySetValue(true, forAttribute: NSAccessibility.Attribute(rawValue: "AXEnhancedUserInterface"))
        let batch = try await LandFormBed.formBatch(model, name: "menu-in-\(UUID().uuidString.prefix(6))")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        let lot = try #require(model.batches.first { $0.id == batch.id })

        let before = try await printMenu(model, lot, try LandFormBed.record(model, batch.id, id))
        #expect(!before.titles.contains("In Đơn không chữ ký"), "đơn chưa ký: \(before.titles)")
        #expect(before.help.hasPrefix("In Đơn (⌘P)."), "đọc được tooltip nút In: \(before.help)")
        #expect(!before.help.contains("không chữ ký"))

        let ink = try SignatureInk.normalized(LandFormBed.signature())
        model.replace(try await model.store.setSignature(batchID: batch.id, caseID: id, png: ink))
        let after = try await printMenu(model, lot, try LandFormBed.record(model, batch.id, id))
        #expect(after.titles.contains("In Đơn không chữ ký"), "đơn đã ký: \(after.titles)")
        let all = try #require(after.titles.firstIndex(of: "In cả Đơn và GT"))
        #expect(after.titles.firstIndex(of: "In Đơn không chữ ký") == all + 1, "đứng ngay sau các lệnh in: \(after.titles)")
        #expect(after.help.contains("đơn không chữ ký"), "tooltip nút In nhắc lệnh mới: \(after.help)")
    }

    /// Tờ đơn đã quét (người dân ký trên giấy rồi chụp lại) thì chữ ký nằm trong ảnh: không có lệnh in không chữ ký.
    @Test func aScannedSignedFormHasNoUnsignedPrint() throws {
        var record = CaseRecord()
        record.form = LandFormBed.filledForm()
        record.form?.signature = "chu-ky.png"
        #expect(record.printsAddedSignature, "tờ đơn app dựng có chữ ký thêm vào")
        record.gcnPages = [PageRecord(file: "to-don-da-ky.jpg", width: 1240, height: 1754)]
        #expect(!record.printsAddedSignature, "tờ đơn đã quét không bỏ được chữ ký")
        let lot = Batch(name: "lo")
        #expect(PrintCenter.withoutSignature((lot, record)).record.form?.signature == "chu-ky.png")
    }
}
