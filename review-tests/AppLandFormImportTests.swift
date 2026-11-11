import AppKit
import Foundation
import PDFKit
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// "Nhập đơn từ file PDF" qua `AppModel.importForms(from:)` trên kho tạm. File PDF giả dựng bằng `LandFormComposer` từ dữ
/// liệu hư cấu. Trong nhánh này bộ đọc PDF của lõi còn là khung, nên phần đọc được thay bằng bản giả trả đúng nội dung đã
/// dựng; ca cuối đi qua bộ đọc thật và tự bật khi lõi đã có thân thật.
@MainActor
@Suite(.serialized)
struct AppLandFormImportTests {
    /// Những gì "đọc được" từ từng file giả, theo tên file. Bộ đọc giả chạy ngoài luồng chính nên bảng này có khóa.
    final class Shelf: @unchecked Sendable {
        private let lock = NSLock()
        private var forms: [String: LandFormRecord] = [:]
        private var cards: Set<String> = []

        func put(_ name: String, _ record: LandFormRecord, card: Bool) {
            lock.withLock {
                forms[name] = record
                if card { cards.insert(name) }
            }
        }

        func read(_ url: URL) throws -> LandFormImportResult {
            let name = url.lastPathComponent
            let known = lock.withLock { (forms[name], cards.contains(name)) }
            guard let record = known.0 else { throw LandFormImport.Failure.notAForm(name) }
            guard let data = try? Data(contentsOf: url) else { throw LandFormImport.Failure.unreadable(name) }
            var pages = try ScanImport.payloads(fromPDF: data)
            // File có trang căn cước ở cuối: trang đó vào GT.
            let card = known.1 ? [pages.removeLast()] : []
            return LandFormImportResult(record: record, formPages: pages, cardPages: card)
        }
    }

    /// Đơn như bộ đọc trả về: địa bàn chỉ có tên (đọc từ dòng Kính gửi), chưa có mã xã, mã địa bàn mới.
    private func readRecord(_ base: LandFormRecord, name: String, parcel: String) -> LandFormRecord {
        var record = base
        record.form.fullName = name
        if record.form.template.hasParcelTable { record.form.parcels[0].number = parcel } else { record.form.parcel.number = parcel }
        record.locality = LandLocality(level: .commune, name: "Mẫu Sơn", province: "Tỉnh Mẫu")
        record.hamlet = "đồng mẫu"
        return record
    }

    /// Ghi một file PDF đơn giả vào `folder`, đặt ngày sửa file.
    private func write(_ record: LandFormRecord, as name: String, in folder: URL, modified: Date, shelf: Shelf, card: Bool = false) throws -> URL {
        var printed = record
        printed.locality = LandFormBed.locality
        let made = try LandFormComposer.compose(printed, cards: card ? [LandFormBed.cardPhoto("MAT TRUOC")] : [])
        let url = folder.appendingPathComponent(name)
        try made.pdf.write(to: url)
        try FileManager.default.setAttributes([.modificationDate: modified], ofItemAtPath: url.path)
        shelf.put(name, record, card: card)
        return url
    }

    private func formLot(_ model: AppModel, _ date: Date) -> Batch? {
        model.batches.first { $0.isLandForm && $0.name == Naming.batchName(for: date) }
    }

    @Test func eachFileBecomesAFormCaseInTheLotOfItsDayAndDuplicatesAreSkipped() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("don-gia-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let shelf = Shelf()
        LandFormCases.readForm = { try shelf.read($0) }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }

        let today = Date()
        let earlier = try #require(Calendar(identifier: .gregorian).date(byAdding: .day, value: -3, to: today))
        let single = readRecord(LandFormBed.filledForm(), name: "Nguyễn Văn Mẫu", parcel: "123")
        let table = readRecord(LandFormBed.tableForm(count: 7), name: "Trần Thị Mẫu", parcel: "10")
        let files = [
            try write(single, as: "Don_Nguyen_Van_Mau_To45_Thua123.pdf", in: folder, modified: today, shelf: shelf),
            try write(table, as: "Don_Tran_Thi_Mau_7_thua.pdf", in: folder, modified: earlier, shelf: shelf, card: true),
            // Cùng người, cùng tờ và thửa với file đầu, in lại dưới tên khác.
            try write(single, as: "Don_Nguyen_Van_Mau_ban_2.pdf", in: folder, modified: today, shelf: shelf),
            // Không phải đơn.
            folder.appendingPathComponent("giay-khac.pdf"),
        ]
        try Data("%PDF-1.4 không phải đơn".utf8).write(to: files[3])
        let scanLots = model.batches.filter { !$0.isLandForm }
        model.setMode(.scan)

        await model.importForms(from: files)

        #expect(model.batches.filter { !$0.isLandForm } == scanLots, "lô quét không bị đụng tới")
        let todayLot = try #require(formLot(model, today))
        let earlierLot = try #require(formLot(model, earlier), "đơn hôm nào về lô đơn của ngày đó, tạo khi chưa có")
        #expect(todayLot.cases.count == 1)
        #expect(earlierLot.cases.count == 1)
        let first = todayLot.cases[0]
        #expect(first.form?.form.fullName == "Nguyễn Văn Mẫu")
        #expect(first.gcnPages.count == 1, "trang đơn giữ nguyên làm trang ô Đơn")
        #expect(first.gcnPages[0].file.hasSuffix(".pdf"))
        #expect(first.gtPages.isEmpty)
        #expect(first.serial == nil)
        #expect(first.serialStatus == .confirmed)
        // Địa bàn đọc từ file chỉ có tên: lấy mã xã và danh sách thôn của địa bàn đã nhớ cùng tên.
        #expect(first.form?.locality == LandFormBed.locality)
        #expect(first.form?.hamlet == "Đồng Mẫu", "thôn viết theo đúng tên trong danh sách thôn của địa bàn")
        #expect(first.displayName == "CHUACOGIAY_01234_45_123")
        #expect(first.form?.isReady == true)
        let second = earlierLot.cases[0]
        #expect(second.form?.form.filledParcels.count == 7)
        #expect(second.gcnPages.count >= 2, "đơn nhiều thửa có trang danh sách thửa")
        #expect(second.gtPages.count == 1, "trang căn cước của file vào GT")
        #expect(second.displayName == "CHUACOGIAY_01234_7_10")
        // Trên đĩa cũng vậy.
        let stored = try await model.store.batch(earlierLot.id)
        #expect(stored.cases.first?.gcnPages.count == second.gcnPages.count)
        #expect(stored.isLandForm)

        // Một câu báo: số đã nhập, file bị bỏ qua và vì sao.
        let notice = try #require(model.notice)
        #expect(notice.hasPrefix("Đã nhập 2 đơn. Bỏ qua 2 file: "))
        #expect(notice.contains("Don_Nguyen_Van_Mau_ban_2.pdf (đã có trong lô"))
        #expect(notice.contains("giay-khac.pdf (không phải Đơn đăng ký đất đai)"))
        // Đưa người dùng tới đơn đầu tiên vừa nhập, ở khu Đăng ký đất đai.
        #expect(model.mode == .landForm)
        #expect(model.selection == .batch(todayLot.id))
        #expect(model.selectedCase == first.id)
        // Nhập file không đổi địa bàn người dùng đang làm, không thêm địa bàn trùng tên.
        #expect(LandFormMemory.shared.localities == [LandFormBed.locality])

        // Nhập lại đúng các file đó: không thêm hồ sơ nào.
        await model.importForms(from: files)
        #expect(formLot(model, today)?.cases.count == 1)
        #expect(formLot(model, earlier)?.cases.count == 1)
        let again = try #require(model.notice)
        #expect(again.hasPrefix("Chưa nhập được đơn nào. Bỏ qua 4 file: "))
        #expect(again.contains("và 1 file khác"))
    }

    @Test func aLocalityKnownOnlyByNameIsRememberedSoItsCodeCanBeDeclaredOnce() async throws {
        let model = try await LandFormBed.prepare()
        #expect(LandFormMemory.shared.localities.isEmpty)
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("don-gia-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let shelf = Shelf()
        LandFormCases.readForm = { try shelf.read($0) }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }
        // Ngày riêng của ca này, để không lẫn với lô đơn của ca khác trong cùng tiến trình.
        let day = try #require(Calendar(identifier: .gregorian).date(byAdding: .day, value: -40, to: Date()))
        var files: [URL] = []
        for index in 0..<3 {
            let record = readRecord(LandFormBed.filledForm(), name: "Người Mẫu \(index + 1)", parcel: "\(200 + index)")
            files.append(try write(record, as: "Don_Nguoi_Mau_\(index + 1).pdf", in: folder, modified: day, shelf: shelf))
        }
        await model.importForms(from: files)
        var lot = try #require(formLot(model, day))
        #expect(lot.cases.count == 3)
        // Ba đơn cùng một địa bàn mới: nhớ đúng một địa bàn, chưa có mã, và câu báo chỉ cách khai.
        #expect(LandFormMemory.shared.localities.count == 1)
        let remembered = try #require(LandFormMemory.shared.localities.first)
        #expect(remembered.title == "Xã Mẫu Sơn")
        #expect(lot.cases.allSatisfy { $0.form?.locality?.id == remembered.id })
        #expect(lot.cases.allSatisfy { $0.form?.code == nil })
        let notice = try #require(model.notice)
        #expect(notice.hasPrefix("Đã nhập 3 đơn."))
        #expect(notice.contains("Xã Mẫu Sơn chưa có mã xã: bấm bút cạnh ô Địa bàn để khai."))

        // Người dùng khai mã xã một lần: cả ba đơn có mã hồ sơ.
        var declared = remembered
        declared.communeCode = "01234"
        declared.hamlets = ["Đồng Mẫu", "Bãi Mẫu"]
        LandFormMemory.shared.upsert(declared)
        await LandFormCases.spread(declared, in: model)
        await LandFormDrafts.flush()
        lot = try await model.store.batch(lot.id)
        #expect(Set(lot.cases.compactMap { $0.form?.code }) == ["CHUACOGIAY_01234_45_200", "CHUACOGIAY_01234_45_201", "CHUACOGIAY_01234_45_202"])
        #expect(lot.cases.allSatisfy { $0.form?.isReady == true })
        #expect(lot.cases.allSatisfy { $0.form?.hamlet == "Đồng Mẫu" }, "thôn viết theo danh sách thôn vừa khai")
    }

    @Test func aFileThatCannotBeStoredLeavesNoHalfMadeCase() async throws {
        let model = try await LandFormBed.prepare()
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("don-gia-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let day = try #require(Calendar(identifier: .gregorian).date(byAdding: .day, value: -80, to: Date()))
        let url = folder.appendingPathComponent("Don_hong_trang.pdf")
        try Data("x".utf8).write(to: url)
        try FileManager.default.setAttributes([.modificationDate: day], ofItemAtPath: url.path)
        // Bộ đọc trả một trang hỏng (rỗng): kho từ chối trang, hồ sơ vừa tạo cho file này phải được gỡ.
        let record = readRecord(LandFormBed.filledForm(), name: "Người Hỏng Trang", parcel: "301")
        LandFormCases.readForm = { _ in
            LandFormImportResult(record: record, formPages: [PagePayload(data: Data(), fileExtension: "pdf", width: 10, height: 10)], cardPages: [])
        }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }
        let lotsBefore = Set(model.batches.map(\.id))
        await model.importForms(from: [url])
        #expect(formLot(model, day) == nil, "lô đơn tạo cho file này không nhận được đơn nào thì không để lại")
        #expect(Set(model.batches.map(\.id)) == lotsBefore)
        let onDisk = await model.store.loadAll().batches
        #expect(Set(onDisk.map(\.id)) == lotsBefore)
        #expect(!onDisk.contains { lot in lot.cases.contains { $0.form?.form.fullName == "Người Hỏng Trang" } })
        let notice = try #require(model.notice)
        #expect(notice.hasPrefix("Chưa nhập được đơn nào. Bỏ qua 1 file: Don_hong_trang.pdf"))
    }

    /// Chạy lại sau khi ghép với gói intake: trong nhánh này `LandFormImport` của lõi còn là khung (`looksLikeForm` luôn
    /// false, `read` luôn ném lỗi) nên ca này bị bỏ qua.
    @Test(.enabled(if: !ParcelQuickEntry.parse("7 12 300,5").isEmpty))
    func aFormPrintedByThisAppIsImportedThroughTheCoreReader() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let folder = FileManager.default.temporaryDirectory.appendingPathComponent("don-gia-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: folder) }
        let day = try #require(Calendar(identifier: .gregorian).date(byAdding: .day, value: -120, to: Date()))
        let made = try LandFormComposer.compose(LandFormBed.tableForm(count: 7))
        let url = folder.appendingPathComponent("Don_Tran_Thi_Mau_7_thua.pdf")
        try made.pdf.write(to: url)
        try FileManager.default.setAttributes([.modificationDate: day], ofItemAtPath: url.path)
        #expect(LandFormImport.looksLikeForm(pdf: url))
        await model.importForms(from: [url])
        let lot = try #require(formLot(model, day))
        let record = try #require(lot.cases.first)
        #expect(record.form?.form.template == .farmMulti)
        #expect(record.form?.form.fullName == "Trần Thị Mẫu")
        #expect(record.form?.form.idNumber == "001099000002")
        #expect(record.form?.form.filledParcels.count == 7)
        #expect(record.form?.locality?.communeCode == "01234", "địa bàn khớp tên với địa bàn đã nhớ")
        #expect(record.gcnPages.count == made.pageCount)
        #expect(record.displayName == "CHUACOGIAY_01234_7_10")
    }
}
