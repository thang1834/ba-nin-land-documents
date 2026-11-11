import AppKit
import Foundation
import PDFKit
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// Đơn đi ra khỏi cột nhập: xuất lô và in ngay sau khi gõ phải có chữ vừa gõ (bản nháp được xả vào kho trước), và trang
/// đơn nhập từ file PDF phải qua khâu xuất mà không bị cắt, đổi khổ hay mất lớp chữ. Lệnh xuất là lệnh thật của lõi, dừng
/// lại trước bước mở Finder để không chiếm màn hình.
@MainActor
@Suite(.serialized)
struct AppLandFormOutputTests {
    /// Giữ kết quả của lần xuất thật.
    final class Exported: @unchecked Sendable {
        private let lock = NSLock()
        private var results: [ExportResult] = []

        func add(_ result: ExportResult) { lock.withLock { results.append(result) } }
        var last: ExportResult? { lock.withLock { results.last } }
    }

    /// Các bộ test khác trong cùng tiến trình có thể đã thay lệnh xuất và lệnh dựng tờ đơn bằng bản giả: đặt lại bản thật.
    /// Lệnh xuất chạy trọn rồi báo "đã có ở đích" để cửa sổ chính dừng ở hộp hỏi thay vì mở Finder.
    private func useRealOutput(_ model: AppModel) -> Exported {
        let exported = Exported()
        model.composeFormDocument = { batchID, record, withCards in
            await LandFormDocuments.document(batchID: batchID, record: record, withCards: withCards)
        }
        model.exportRunner = { batch, store, destination, _, progress in
            exported.add(try await BatchExporter.export(batch: batch, store: store, destination: destination, conflict: .replace,
                                                        progress: progress))
            throw SmartDocError.destinationExists(batch.name)
        }
        model.alert = nil
        model.prompt = nil
        return exported
    }

    /// Bấm Xuất ở khu Đăng ký rồi đi hết các hộp hỏi tới khi lõi xuất xong.
    private func export(_ model: AppModel, _ exported: Exported) async throws -> ExportResult {
        let before = exported.last?.zip
        model.exportCurrent()
        try await LandFormBed.wait("xuất lô đơn", seconds: 20) {
            // Lô có cảnh báo (chưa có GT, chưa ký): hộp hỏi "Vẫn xuất".
            if let prompt = model.prompt, prompt.confirm == "Vẫn xuất" {
                model.prompt = nil
                prompt.action()
            }
            return model.alert != nil || (exported.last != nil && exported.last?.zip != before && !model.isExporting)
        }
        #expect(model.alert == nil, "\(model.alert?.title ?? ""): \(model.alert?.message ?? "")")
        model.prompt = nil
        return try #require(exported.last)
    }

    /// File `<mã> - <loại>.pdf` của một hồ sơ trong bản xuất của một lô.
    private func file(_ code: String, _ kind: DocumentKind, in result: ExportResult) throws -> URL {
        let name = LandFormCase.fileName(code: code, kind: kind)
        let found = FileManager.default.enumerator(at: result.folder, includingPropertiesForKeys: nil)?
            .compactMap { $0 as? URL }.first { $0.lastPathComponent == name }
        return try #require(found, "bản xuất không có \(name)")
    }

    private func words(_ text: String?) -> [String] {
        (text ?? "").precomposedStringWithCanonicalMapping.split(whereSeparator: \.isWhitespace).map(String.init)
    }

    @Test func exportingRightAfterTypingExportsWhatWasTyped() async throws {
        let model = try await LandFormBed.prepare()
        let exported = useRealOutput(model)
        let batch = try await LandFormBed.formBatch(model, name: "xuat-ngay-\(UUID().uuidString.prefix(6))")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        LandFormDrafts.saveDelay = .seconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        draft.record.form.fullName = "Phạm Thị Gõ Vội"
        draft.record.form.parcel.number = "777"
        #expect(draft.isDirty, "chữ còn nằm trong nháp lúc bấm Xuất")
        #expect(model.mode == .landForm)

        let result = try await export(model, exported)
        // Mã của đơn theo số thửa vừa gõ, và tờ đơn trong bản xuất mang họ tên vừa gõ.
        let form = try file("CHUACOGIAY_01234_45_777", .gcn, in: result)
        #expect(form.deletingLastPathComponent().deletingLastPathComponent().lastPathComponent == "Đồng Mẫu")
        let text = PDFDocument(url: form)?.string ?? ""
        #expect(text.contains("PHẠM THỊ GÕ VỘI"))
        #expect(!text.contains("NGUYỄN VĂN MẪU"))
        #expect(!draft.isDirty)
        let stored = try await LandFormBed.stored(model, batch.id, id)
        #expect(stored.form?.form.fullName == "Phạm Thị Gõ Vội")
    }

    @Test func printingRightAfterTypingPrintsWhatWasTyped() async throws {
        let model = try await LandFormBed.prepare()
        _ = useRealOutput(model)
        let batch = try await LandFormBed.formBatch(model, name: "in-ngay-\(UUID().uuidString.prefix(6))")
        let id = try await LandFormBed.addCase(model, batch: batch.id, form: LandFormBed.filledForm())
        LandFormDrafts.saveDelay = .seconds(60)
        let draft = try LandFormBed.open(model, batch: batch.id, id: id)
        let stale = try #require(model.printItems.first, "hồ sơ đang xem là hồ sơ đem in")
        #expect(stale.record.id == id)
        draft.record.form.fullName = "Phạm Văn In Ngay"
        // Đúng các bước của lệnh In trước khi mở hộp in (hộp in không mở trong test): xả nháp, lấy bản mới của hồ sơ, dựng.
        await LandFormDrafts.flush()
        let fresh = model.freshPrintItem(stale)
        #expect(fresh.record.form?.form.fullName == "Phạm Văn In Ngay")
        let prepared = try #require(await PrintCenter.shared.compose([fresh], scope: .only(.gcn), model: model))
        let printed = try #require(PDFDocument(data: prepared.data))
        // Bản in ghép qua PDFKit nên chữ "Ị" đậm chép ra không còn đúng (giới hạn đã biết, hình chữ vẫn đúng): tên dùng
        // ở đây không có chữ đó.
        #expect(printed.string?.contains("PHẠM VĂN IN NGAY") == true)
        #expect(printed.pageCount == 1, "chưa có thẻ thì bản in riêng tờ đơn chỉ có tờ đơn")
    }

    /// File trong thư mục Fixtures của test lõi (hai bản in bằng Chrome của trang Nhập đơn, dữ liệu hư cấu). Harness của
    /// app trỏ tới gói lõi bằng đường dẫn trong `Package.swift`; chạy kiểu khác không thấy file thì trả nil.
    private static func coreFixture(_ name: String) -> URL? {
        let package = URL(fileURLWithPath: #filePath).deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("Package.swift")
        guard let text = try? String(contentsOf: package, encoding: .utf8),
              let found = text.range(of: #"\.package\(path: "[^"]+"\)"#, options: .regularExpression) else { return nil }
        let path = text[found].dropFirst(#".package(path: ""#.count).dropLast(2)
        let url = URL(fileURLWithPath: String(path)).appendingPathComponent("Tests/SmartDocCoreTests/Fixtures/LandForms/\(name)")
        return FileManager.default.fileExists(atPath: url.path) ? url : nil
    }

    /// Nhập một file đơn, xuất lô chứa nó, rồi so từng trang của `<mã> - GCN.pdf` với trang đơn của file nguồn: cùng khổ,
    /// cùng chữ. Bản in tab Đơn cũng phải giữ khổ và chữ. `sameGlyphs` false cho đơn do chính app dựng: tách trang phải vẽ
    /// lại bằng Core Graphics, và chữ "Ị" đậm của phông app dùng chép ra thành "N" (giới hạn đã biết của lõi, hình chữ vẫn
    /// đúng); bản in của Chrome thì không bị.
    private func roundTrip(_ url: URL, formPages: Int, sameGlyphs: Bool, model: AppModel, exported: Exported) async throws {
        let source = try #require(PDFDocument(url: url))
        let read = try LandFormImport.read(pdf: url)
        #expect(read.formPages.count == formPages)
        await model.importForms(from: [url])
        // Lần chạy trước trên cùng kho có thể đã nhập file này (lượt này bị bỏ qua vì trùng): tìm theo họ tên trong lô của ngày.
        let modified = try #require(try url.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate)
        let lot = try #require(model.batches.first { $0.isLandForm && $0.name == Naming.batchName(for: modified) })
        let name = read.record.form.fullName
        var record = try #require(lot.cases.first { $0.form?.form.fullName == name && $0.gcnPages.count == formPages })
        let kept = record.gcnPages.filter { $0.enhancement != nil }
        #expect(kept.isEmpty, "trang đơn có lớp chữ không bị làm rõ")
        // Đủ mã để xuất: địa bàn có mã xã và thôn của hồ sơ.
        var form = try #require(record.form)
        form.locality = LandFormBed.locality
        form.hamlet = "Đồng Mẫu"
        model.replace(try await model.store.setForm(batchID: lot.id, caseID: record.id, form: form))
        record = try LandFormBed.record(model, lot.id, record.id)
        let code = try #require(record.form?.code, "đơn phải đủ mã sau khi có mã xã")
        model.selection = .batch(lot.id)
        model.selectedCase = record.id

        func same(_ a: String?, _ b: String?) -> Bool {
            let fold: (String) -> String = { sameGlyphs ? $0 : $0.replacingOccurrences(of: "Ị", with: "N") }
            return words(a).map(fold) == words(b).map(fold)
        }
        let result = try await export(model, exported)
        let out = try #require(PDFDocument(url: try file(code, .gcn, in: result)))
        try #require(out.pageCount == formPages, "bản xuất phải đủ số trang đơn của file nguồn")
        let prepared = try #require(await PrintCenter.shared.compose([(lot, record)], scope: .only(.gcn), model: model))
        let print = try #require(PDFDocument(data: prepared.data))
        try #require(print.pageCount == formPages, "bản in tab Đơn phải đủ số trang đơn")
        for index in 0..<formPages {
            let before = try #require(source.page(at: index))
            let wanted = before.bounds(for: .mediaBox).size
            for (what, document) in [("xuất", out), ("in", print)] {
                let after = try #require(document.page(at: index))
                let size = after.bounds(for: .mediaBox).size
                #expect(abs(size.width - wanted.width) < 1 && abs(size.height - wanted.height) < 1,
                        "bản \(what), trang \(index + 1) đổi khổ: \(wanted.width)×\(wanted.height) thành \(size.width)×\(size.height)")
                #expect(same(after.string, before.string), "bản \(what), trang \(index + 1): chữ chép ra phải như file nguồn")
            }
        }
        #expect(out.string?.contains("ĐƠN ĐĂNG KÝ ĐẤT ĐAI") == true)
    }

    /// Trang ô Đơn đi qua bước canh theo hình giấy như trang GCN (`fitsPaper(in: .gcn)`). Trang đơn nhập từ file là PDF khổ
    /// A4 có lớp chữ: xem, in, xuất không được cắt, đổi khổ hay làm mất chữ của nó.
    @Test func importedFormPagesLeaveExportAndPrintUncroppedWithTheirText() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let exported = useRealOutput(model)
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("don-gia-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let calendar = Calendar(identifier: .gregorian)

        // Đơn do chính app dựng (một trang đơn, hai trang danh sách thửa hoặc hơn).
        var printed = LandFormBed.tableForm(count: 7)
        printed.form.fullName = "Trần Thị Mẫu \(String(UUID().uuidString.prefix(6)).filter(\.isLetter))"
        printed.form.fullName = LandForm.tidy(printed.form.fullName)
        let made = try LandFormComposer.compose(printed)
        let own = folder.appendingPathComponent("Don_Tran_Thi_Mau_7_thua.pdf")
        try made.pdf.write(to: own)
        let ownDay = try #require(calendar.date(byAdding: .day, value: -400, to: Date()))
        try FileManager.default.setAttributes([.modificationDate: ownDay], ofItemAtPath: own.path)
        try await roundTrip(own, formPages: made.pageCount, sameGlyphs: false, model: model, exported: exported)
        let page = try #require(model.currentCase?.gcnPages.first)
        #expect(page.fitsPaper(in: .gcn), "trang ô Đơn theo cùng luật canh giấy với trang GCN")

        // Bản in của Chrome từ trang Nhập đơn (như 25 đơn thật): chữ phải y nguyên, kể cả "THỊ" đậm.
        guard let chrome = Self.coreFixture("chrome_nnN.pdf") else {
            print("BỎ QUA: không thấy chrome_nnN.pdf của test lõi, chỉ so được đơn do app dựng")
            return
        }
        let copy = folder.appendingPathComponent("Don_Nguyen_Thi_Mau_nhieu_thua.pdf")
        try FileManager.default.copyItem(at: chrome, to: copy)
        let chromeDay = try #require(calendar.date(byAdding: .day, value: -401, to: Date()))
        try FileManager.default.setAttributes([.modificationDate: chromeDay], ofItemAtPath: copy.path)
        let pages = try LandFormImport.read(pdf: copy).formPages.count
        try await roundTrip(copy, formPages: pages, sameGlyphs: true, model: model, exported: exported)
        let text = PDFDocument(url: copy)?.string ?? ""
        #expect(text.contains("NGUYỄN THỊ MẪU"), "file mẫu của Chrome có họ tên in đậm chứa chữ THỊ")
        print("ĐÃ SO bản in Chrome \(pages) trang đơn: khổ và chữ của bản xuất, bản in khớp file nguồn")
    }
}
