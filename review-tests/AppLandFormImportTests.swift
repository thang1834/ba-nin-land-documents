import AppKit
import Foundation
import PDFKit
import Testing
@testable import ReviewedAppModel
@testable import SmartDocCore

/// "Nhập đơn từ file PDF" qua `AppModel.importForms(from:)` trên kho tạm. File PDF giả dựng bằng `LandFormComposer` từ dữ
/// liệu hư cấu. Các ca về lô, bỏ trùng, địa bàn dùng bộ đọc giả trả đúng nội dung đã dựng (để ca không phụ thuộc cách đọc
/// lớp chữ); ca cuối đi qua bộ đọc thật của lõi và tự tắt khi lõi còn là khung.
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

    /// Kho của các bộ test dùng chung trong một tiến trình: lô đơn của một ngày có thể đã có hồ sơ của ca khác. Vì vậy
    /// mỗi ca dùng họ tên riêng (kèm một đuôi ngẫu nhiên) và tìm hồ sơ của mình theo họ tên, không theo vị trí trong lô.
    private let tag = String(UUID().uuidString.prefix(6))

    private func day(_ back: Int) throws -> Date {
        try #require(Calendar(identifier: .gregorian).date(byAdding: .day, value: -back, to: Date()))
    }

    /// Hồ sơ đơn mang họ tên này trong mọi lô đơn của model, kèm lô chứa nó.
    private func found(_ model: AppModel, _ name: String) -> [(lot: Batch, record: CaseRecord)] {
        model.batches.filter(\.isLandForm).flatMap { lot in
            lot.cases.filter { $0.form?.form.fullName == name }.map { (lot, $0) }
        }
    }

    private func formCaseCount(_ model: AppModel) -> Int {
        model.batches.filter(\.isLandForm).reduce(0) { $0 + $1.cases.count }
    }

    private func folder() throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("don-gia-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    @Test func eachFileBecomesAFormCaseInTheLotOfItsDayAndDuplicatesAreSkipped() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let folder = try folder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let shelf = Shelf()
        LandFormCases.readForm = { try shelf.read($0) }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }

        let recent = try day(200), earlier = try day(203)
        let singleName = "Nguyễn Văn Mẫu \(tag)", tableName = "Trần Thị Mẫu \(tag)"
        let single = readRecord(LandFormBed.filledForm(), name: singleName, parcel: "123")
        let table = readRecord(LandFormBed.tableForm(count: 7), name: tableName, parcel: "10")
        let files = [
            try write(single, as: "Don_Nguyen_Van_Mau_To45_Thua123.pdf", in: folder, modified: recent, shelf: shelf),
            try write(table, as: "Don_Tran_Thi_Mau_7_thua.pdf", in: folder, modified: earlier, shelf: shelf, card: true),
            // Cùng người, cùng tờ và thửa với file đầu, in lại dưới tên khác.
            try write(single, as: "Don_Nguyen_Van_Mau_ban_2.pdf", in: folder, modified: recent, shelf: shelf),
            // Không phải đơn.
            folder.appendingPathComponent("giay-khac.pdf"),
        ]
        try Data("%PDF-1.4 không phải đơn".utf8).write(to: files[3])
        let scanLots = model.batches.filter { !$0.isLandForm }.map { [$0.id.uuidString, "\($0.revision)"] }
        let before = formCaseCount(model)

        await model.importForms(from: files)

        #expect(formCaseCount(model) == before + 2, "hai đơn vào kho; file trùng và file không phải đơn bị bỏ qua")
        let after = model.batches.filter { !$0.isLandForm }.map { [$0.id.uuidString, "\($0.revision)"] }
        #expect(scanLots.filter { !after.contains($0) }.isEmpty, "lô quét không bị đụng tới")
        let singles = found(model, singleName), tables = found(model, tableName)
        #expect(singles.count == 1, "file tải trùng không thành hồ sơ thứ hai")
        let (recentLot, first) = try #require(singles.first)
        let (earlierLot, second) = try #require(tables.first)
        // Đơn hôm nào về lô đơn của ngày đó (tạo khi chưa có).
        #expect(recentLot.name == Naming.batchName(for: recent))
        #expect(earlierLot.name == Naming.batchName(for: earlier))
        #expect(recentLot.id != earlierLot.id)
        #expect(recentLot.isLandForm && earlierLot.isLandForm)

        #expect(first.gcnPages.count == 1, "trang đơn giữ nguyên làm trang ô Đơn")
        let formPage = try #require(first.gcnPages.first)
        #expect(formPage.file.hasSuffix(".pdf"))
        #expect(formPage.enhancement == nil, "trang đơn có lớp chữ vào kho nguyên trạng, không làm rõ")
        #expect(first.gtPages.isEmpty)
        #expect(first.serial == nil)
        #expect(first.serialStatus == .confirmed)
        // Địa bàn đọc từ file chỉ có tên: lấy mã xã và danh sách thôn của địa bàn đã nhớ cùng tên.
        #expect(first.form?.locality == LandFormBed.locality)
        #expect(first.form?.hamlet == "Đồng Mẫu", "thôn viết theo đúng tên trong danh sách thôn của địa bàn")
        #expect(first.displayName == "CHUACOGIAY_01234_45_123")
        #expect(first.form?.isReady == true)
        #expect(second.form?.form.filledParcels.count == 7)
        #expect(second.gcnPages.count >= 2, "đơn nhiều thửa có trang danh sách thửa")
        #expect(second.gtPages.count == 1, "trang căn cước của file vào GT")
        #expect(second.displayName == "CHUACOGIAY_01234_7_10")
        // Trên đĩa cũng vậy.
        let stored = try await model.store.batch(earlierLot.id)
        let onDisk = try #require(stored.cases.first { $0.id == second.id })
        #expect(onDisk.gcnPages.count == second.gcnPages.count)
        #expect(stored.isLandForm)

        // Một câu báo: số đã nhập, file bị bỏ qua và vì sao.
        let notice = try #require(model.notice)
        #expect(notice.hasPrefix("Đã nhập 2 đơn. Bỏ qua 2 file: "))
        #expect(notice.contains("Don_Nguyen_Van_Mau_ban_2.pdf (đã có trong lô"))
        #expect(notice.contains("giay-khac.pdf (không phải Đơn đăng ký đất đai)"))
        // Đưa người dùng tới đơn đầu tiên vừa nhập, ở khu Đăng ký đất đai.
        #expect(model.mode == .landForm)
        #expect(model.selection == .batch(recentLot.id))
        #expect(model.selectedCase == first.id)
        // Nhập file không đổi địa bàn người dùng đang làm, không thêm địa bàn trùng tên.
        #expect(LandFormMemory.shared.localities == [LandFormBed.locality])

        // Nhập lại đúng các file đó: không thêm hồ sơ nào.
        await model.importForms(from: files)
        #expect(formCaseCount(model) == before + 2)
        #expect(found(model, singleName).count == 1)
        #expect(found(model, tableName).count == 1)
        let again = try #require(model.notice)
        #expect(again.hasPrefix("Chưa nhập được đơn nào. Bỏ qua 4 file: "))
        #expect(again.contains("và 1 file khác"))

        // Cùng người nhưng danh sách thửa khác (nội dung khác): là một đơn khác, được nhập.
        let other = readRecord(LandFormBed.filledForm(), name: singleName, parcel: "124")
        let more = try write(other, as: "Don_Nguyen_Van_Mau_To45_Thua124.pdf", in: folder, modified: recent, shelf: shelf)
        await model.importForms(from: [more])
        #expect(found(model, singleName).count == 2)
    }

    /// Người làm đơn tải lại file sau khi sửa chỗ sai: trình duyệt đặt tên bản sau là "… (1).pdf". Bản tải sau cùng mới
    /// là bản đúng, bản trước không vào kho.
    @Test func aNumberedRedownloadReplacesTheEarlierDownloadOfTheSameForm() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let folder = try folder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let shelf = Shelf()
        LandFormCases.readForm = { try shelf.read($0) }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }
        let when = try day(210)

        // Một đơn tải ba lần, mỗi lần sửa số thửa; số giấy tờ lần cuối sửa một chữ số gõ nhầm.
        let fixedName = "Lý Văn Sửa \(tag)"
        var first = readRecord(LandFormBed.filledForm(), name: fixedName, parcel: "300")
        first.form.idNumber = "001099000011"
        let second = readRecord(LandFormBed.filledForm(), name: fixedName, parcel: "301")
        var third = readRecord(LandFormBed.filledForm(), name: fixedName, parcel: "302")
        third.form.idNumber = "001099000017"
        // Hai người trùng họ tên nên trùng tên file, số giấy tờ khác hẳn: hai đơn riêng, không bản nào thay bản nào.
        let sharedName = "Đỗ Thị Trùng \(tag)"
        var one = readRecord(LandFormBed.filledForm(), name: sharedName, parcel: "310")
        one.form.idNumber = "001185000123"
        var two = readRecord(LandFormBed.filledForm(), name: sharedName, parcel: "311")
        two.form.idNumber = "038299054871"
        // Bản tải sau không đọc được: bản trước vẫn được nhập.
        let keptName = "Hà Văn Giữ \(tag)"
        let kept = readRecord(LandFormBed.filledForm(), name: keptName, parcel: "320")
        let files = [
            try write(first, as: "Don_Ly_Van_Sua_1_thua.pdf", in: folder, modified: when, shelf: shelf),
            try write(one, as: "Don_Do_Thi_Trung_1_thua.pdf", in: folder, modified: when, shelf: shelf),
            try write(third, as: "Don_Ly_Van_Sua_1_thua (2).pdf", in: folder, modified: when, shelf: shelf),
            try write(second, as: "Don_Ly_Van_Sua_1_thua (1).pdf", in: folder, modified: when, shelf: shelf),
            try write(two, as: "Don_Do_Thi_Trung_1_thua (1).pdf", in: folder, modified: when, shelf: shelf),
            try write(kept, as: "Don_Ha_Van_Giu_1_thua.pdf", in: folder, modified: when, shelf: shelf),
            folder.appendingPathComponent("Don_Ha_Van_Giu_1_thua (1).pdf"),
        ]
        try Data("%PDF-1.4 tải hỏng".utf8).write(to: files[6])
        let before = formCaseCount(model)

        await model.importForms(from: files)

        #expect(formCaseCount(model) == before + 4)
        let fixed = found(model, fixedName)
        #expect(fixed.count == 1, "ba bản tải của một đơn chỉ thành một hồ sơ")
        #expect(fixed.first?.record.form?.form.parcel.number == "302", "giữ bản tải sau cùng")
        #expect(fixed.first?.record.form?.form.idNumber == "001099000017")
        #expect(Set(found(model, sharedName).compactMap { $0.record.form?.form.parcel.number }) == ["310", "311"],
                "hai người trùng họ tên là hai đơn")
        #expect(found(model, keptName).count == 1, "bản tải sau hỏng thì bản trước vẫn vào kho")
        let notice = try #require(model.notice)
        #expect(notice.hasPrefix("Đã nhập 4 đơn. Bỏ qua 3 file: "))
        #expect(notice.contains("Don_Ly_Van_Sua_1_thua.pdf (đã có bản tải sau: Don_Ly_Van_Sua_1_thua (2).pdf)"))
        // Bản thay đứng vào chỗ của bản tải đầu: hồ sơ đầu tiên vừa nhập là đơn đã sửa.
        #expect(model.selectedCase == fixed.first?.record.id)

        // Nhập lại cả thư mục: không thêm hồ sơ nào.
        await model.importForms(from: files)
        #expect(formCaseCount(model) == before + 4)
    }

    /// Địa bàn đang làm có mã xã đã biết: đơn nhập từ file (chỉ có tên xã) có mã hồ sơ ngay, không phải khai tay.
    @Test func aCommuneWithAKnownCodeNeedsNoDeclaring() async throws {
        let model = try await LandFormBed.prepare()
        let folder = try folder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let shelf = Shelf()
        LandFormCases.readForm = { try shelf.read($0) }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }
        let name = "Vũ Thị Mã \(tag)"
        var record = readRecord(LandFormBed.filledForm(), name: name, parcel: "330")
        record.locality = LandLocality(level: .commune, name: "Cẩm Lý", province: "Tỉnh Bắc Ninh")
        record.hamlet = "Thôn Thử"
        let file = try write(record, as: "Don_Vu_Thi_Ma_1_thua.pdf", in: folder, modified: try day(220), shelf: shelf)

        await model.importForms(from: [file])

        let made = try #require(found(model, name).first?.record)
        #expect(made.displayName == "CHUACOGIAY_07519_45_330")
        #expect(made.exportFileName(.gcn) == "CHUACOGIAY_07519_45_330_GCN.pdf")
        #expect(made.form?.isReady == true)
        #expect(LandFormMemory.shared.localities.first { $0.name == "Cẩm Lý" }?.communeCode == "07519")
        let notice = try #require(model.notice)
        #expect(!notice.contains("chưa có mã xã"), "\(notice)")
    }

    @Test func aLocalityKnownOnlyByNameIsRememberedSoItsCodeCanBeDeclaredOnce() async throws {
        let model = try await LandFormBed.prepare()
        #expect(LandFormMemory.shared.localities.isEmpty)
        let folder = try folder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let shelf = Shelf()
        LandFormCases.readForm = { try shelf.read($0) }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }
        let date = try day(240)
        let names = (1...3).map { "Người Mẫu \($0) \(tag)" }
        var files: [URL] = []
        for (index, name) in names.enumerated() {
            let record = readRecord(LandFormBed.filledForm(), name: name, parcel: "\(200 + index)")
            files.append(try write(record, as: "Don_Nguoi_Mau_\(index + 1).pdf", in: folder, modified: date, shelf: shelf))
        }
        await model.importForms(from: files)
        func mine() -> [CaseRecord] { names.flatMap { found(model, $0).map(\.record) } }
        #expect(mine().count == 3)
        // Ba đơn cùng một địa bàn mới: nhớ đúng một địa bàn, chưa có mã, và câu báo chỉ cách khai.
        #expect(LandFormMemory.shared.localities.count == 1)
        let remembered = try #require(LandFormMemory.shared.localities.first)
        #expect(remembered.title == "Xã Mẫu Sơn")
        let imported = mine()
        let elsewhere = imported.filter { $0.form?.locality?.id != remembered.id }
        let coded = imported.filter { $0.form?.code != nil }
        #expect(elsewhere.isEmpty, "cả ba đơn dùng chung địa bàn vừa nhớ")
        #expect(coded.isEmpty, "chưa có mã xã thì chưa có mã hồ sơ")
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
        let lot = try await model.store.batch(try #require(found(model, names[0]).first).lot.id)
        let stored = lot.cases.filter { names.contains($0.form?.form.fullName ?? "") }
        #expect(Set(stored.compactMap { $0.form?.code }) == ["CHUACOGIAY_01234_45_200", "CHUACOGIAY_01234_45_201", "CHUACOGIAY_01234_45_202"])
        let unready = stored.filter { $0.form?.isReady != true }
        let misnamed = stored.filter { $0.form?.hamlet != "Đồng Mẫu" }
        #expect(unready.isEmpty)
        #expect(misnamed.isEmpty, "thôn viết theo danh sách thôn vừa khai")
    }

    @Test func aFileThatCannotBeStoredLeavesNoHalfMadeCase() async throws {
        let model = try await LandFormBed.prepare()
        let folder = try folder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let date = try day(280)
        let url = folder.appendingPathComponent("Don_hong_trang.pdf")
        try Data("x".utf8).write(to: url)
        try FileManager.default.setAttributes([.modificationDate: date], ofItemAtPath: url.path)
        // Bộ đọc trả một trang hỏng (rỗng): kho từ chối trang, hồ sơ vừa tạo cho file này phải được gỡ.
        let name = "Người Hỏng Trang \(tag)"
        let record = readRecord(LandFormBed.filledForm(), name: name, parcel: "301")
        LandFormCases.readForm = { _ in
            LandFormImportResult(record: record, formPages: [PagePayload(data: Data(), fileExtension: "pdf", width: 10, height: 10)], cardPages: [])
        }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }
        let lotsBefore = Set(model.batches.map(\.id))
        let casesBefore = formCaseCount(model)
        await model.importForms(from: [url])
        #expect(found(model, name).isEmpty)
        #expect(formCaseCount(model) == casesBefore)
        #expect(Set(model.batches.map(\.id)) == lotsBefore, "lô đơn tạo cho file này không nhận được đơn nào thì không để lại")
        let onDisk = await model.store.loadAll().batches
        #expect(!onDisk.contains { lot in lot.cases.contains { $0.form?.form.fullName == name } })
        #expect(Set(onDisk.map(\.id)).subtracting(lotsBefore).isEmpty)
        let notice = try #require(model.notice)
        #expect(notice.hasPrefix("Chưa nhập được đơn nào. Bỏ qua 1 file: Don_hong_trang.pdf"))
    }

    /// Vừa đổi sang khu Đăng ký (cửa sổ chính tự tạo lô đơn của hôm nay ở một tác vụ riêng) mà nhập ngay một đơn của hôm
    /// nay, như khi mở file đơn từ Finder lúc đang ở khu quét: chỉ được có một lô đơn của hôm nay.
    @Test func importingRightAfterSwitchingAreasDoesNotMakeASecondLotForToday() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let folder = try folder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let shelf = Shelf()
        LandFormCases.readForm = { try shelf.read($0) }
        defer { LandFormCases.readForm = { try LandFormImport.read(pdf: $0) } }
        let name = "Người Hôm Nay \(tag)"
        let file = try write(readRecord(LandFormBed.filledForm(), name: name, parcel: "401"), as: "Don_hom_nay.pdf", in: folder,
                             modified: Date(), shelf: shelf)
        func todayLots() -> [Batch] {
            let day = Naming.batchDate(from: Naming.batchName(for: Date()))
            return model.batches.filter { $0.isLandForm && Naming.batchDate(from: $0.name) == day }
        }
        let had = todayLots().count
        // Về khu quét rồi sang lại khu Đăng ký và nhập ngay, không chờ gì.
        if let scan = model.batches.first(where: { !$0.isLandForm }) { model.selection = .batch(scan.id) }
        if model.mode != .scan { model.setMode(.scan) }
        model.setMode(.landForm)
        await model.importForms(from: [file])
        try await Task.sleep(for: .milliseconds(300))
        #expect(todayLots().count == max(had, 1), "không sinh thêm lô đơn thứ hai cho hôm nay")
        let (lot, record) = try #require(found(model, name).first)
        #expect(Naming.batchDate(from: lot.name) == Naming.batchDate(from: Naming.batchName(for: Date())))
        #expect(model.selectedCase == record.id)
        #expect(model.selection == .batch(lot.id))
        let onDisk = await model.store.loadAll().batches
        let day = Naming.batchDate(from: Naming.batchName(for: Date()))
        #expect(onDisk.filter { $0.isLandForm && Naming.batchDate(from: $0.name) == day }.count == max(had, 1))
    }

    /// Đi qua `LandFormImport.read` thật của lõi trên một đơn do chính app dựng. Tự tắt khi lõi còn là khung.
    @Test(.enabled(if: !ParcelQuickEntry.parse("7 12 300,5").isEmpty))
    func aFormPrintedByThisAppIsImportedThroughTheCoreReader() async throws {
        let model = try await LandFormBed.prepare()
        LandFormMemory.shared.upsert(LandFormBed.locality)
        let folder = try folder()
        defer { try? FileManager.default.removeItem(at: folder) }
        let date = try day(320)
        var printed = LandFormBed.tableForm(count: 7)
        printed.form.fullName = LandForm.tidy("Trần Thị Mẫu \(tag.filter(\.isLetter))")
        let made = try LandFormComposer.compose(printed)
        let url = folder.appendingPathComponent("Don_Tran_Thi_Mau_7_thua.pdf")
        try made.pdf.write(to: url)
        try FileManager.default.setAttributes([.modificationDate: date], ofItemAtPath: url.path)
        #expect(LandFormImport.looksLikeForm(pdf: url))
        let before = formCaseCount(model)
        await model.importForms(from: [url])
        #expect(formCaseCount(model) == before + 1)
        let lot = try #require(model.batches.first { $0.isLandForm && $0.name == Naming.batchName(for: date) })
        // Họ tên trên đơn in hoa; bộ đọc đưa về dạng viết thường có hoa đầu chữ. Tìm đúng đơn của ca này theo họ tên.
        let wanted = printed.form.fullName.lowercased()
        let record = try #require(lot.cases.first { $0.form?.form.fullName.lowercased() == wanted })
        #expect(record.form?.form.template == .farmMulti)
        #expect(record.form?.form.idNumber == "001099000002")
        #expect(record.gcnPages.count == made.pageCount)
        #expect(record.form?.form.filledParcels.count == 7)
        #expect(record.form?.form.filledParcels.first?.sheet == "7")
        #expect(record.form?.form.filledParcels.first?.number == "10")
        #expect(record.form?.locality?.communeCode == "01234", "địa bàn khớp tên với địa bàn đã nhớ")
        #expect(record.form?.hamlet == "Đồng Mẫu")
        #expect(record.displayName == "CHUACOGIAY_01234_7_10")
        let enhanced = record.gcnPages.filter { $0.enhancement != nil }
        #expect(enhanced.isEmpty, "trang đơn có lớp chữ không bị làm rõ")
        // Nhập lại chính file đó: bỏ qua vì đã có.
        await model.importForms(from: [url])
        #expect(formCaseCount(model) == before + 1)
    }
}
