import CoreGraphics
import Foundation
import Testing
@testable import SmartDocCore
@testable import ReviewedAppModel

/// Run in AppModelReview with SMARTDOC_ROOT=.../CodexDeskApp-..., one suite per process. Dữ liệu giả.
/// Chỉ dùng thư mục tạm. Không xuất, không mở bảng chọn file, không lấy focus.
private func pdf(_ seed: String) throws -> Data {
    let data = NSMutableData()
    var box = CGRect(x: 0, y: 0, width: 595, height: 842)
    let consumer = try #require(CGDataConsumer(data: data))
    let context = try #require(CGContext(consumer: consumer, mediaBox: &box, [kCGPDFContextTitle: seed] as CFDictionary))
    context.beginPDFPage(nil)
    context.endPDFPage()
    context.closePDF()
    return data as Data
}

private func write(_ folder: URL, _ names: String...) throws {
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    for name in names { try pdf(name + UUID().uuidString).write(to: folder.appendingPathComponent(name)) }
}

private func settle(_ condition: @MainActor () -> Bool) async throws {
    let deadline = ContinuousClock.now + .seconds(15)
    while await !condition() {
        try #require(ContinuousClock.now < deadline, "Timed out")
        try await Task.sleep(for: .milliseconds(5))
    }
}

private func record(_ serial: String?, _ status: SerialStatus = .auto, kinds: [DocumentKind] = [.gcn, .gt]) -> CaseRecord {
    var item = CaseRecord()
    item.serial = serial.flatMap { Serial($0) }
    item.serialStatus = status
    let page = PageRecord(file: "trang.jpg", width: 10, height: 10)
    if kinds.contains(.gcn) { item.gcnPages = [page] }
    if kinds.contains(.gt) { item.gtPages = [page] }
    return item
}

private func batch(_ name: String, _ cases: CaseRecord...) -> Batch {
    var item = Batch(name: name)
    item.cases = cases
    return item
}

private func lot(_ name: String, _ files: (stored: String, original: String)...) -> ImportedLot {
    ImportedLot(schema: ImportedLot.currentSchema, id: UUID(), name: name, createdAt: Date(), updatedAt: Date(),
                files: files.map { ImportedFile(name: $0.stored, originalName: $0.original, sha256: "x", size: 1) })
}

private func lot(_ name: String, _ files: String...) -> ImportedLot {
    ImportedLot(schema: ImportedLot.currentSchema, id: UUID(), name: name, createdAt: Date(), updatedAt: Date(),
                files: files.map { ImportedFile(name: $0, originalName: $0, sha256: "x", size: 1) })
}

@MainActor private var startupFinished = false

@Suite(.serialized) struct AppDocumentSearchTests {
    private let base = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-app-search-\(UUID().uuidString)")

    @MainActor private func prepare() async throws -> AppModel {
        let root = try #require(ProcessInfo.processInfo.environment["SMARTDOC_ROOT"])
        try #require(root.contains("CodexDeskApp-"))
        try FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
        let model = AppModel.shared
        try await settle { !model.isReceiving }
        if !startupFinished {
            // `init` tải lô và chọn lô hôm nay bất đồng bộ, sẽ ghi đè dữ liệu của ca test.
            try await settle { model.selection != nil }
            await model.reloadLibrary()
            startupFinished = true
        }
        model.batches = []
        model.lots = []
        model.importedLots = []
        model.selection = nil
        return model
    }

    @MainActor private func names(_ model: AppModel, _ query: String) -> [String] {
        model.documentSearchResults(for: query).map(\.filename)
    }

    // MARK: Lô đang làm

    @MainActor @Test func workingBatchesAreSearchedByTheirExportNames() async throws {
        let model = try await prepare()
        let gtOnly = record("CD 654321", .confirmed, kinds: [.gt])
        let today = batch("6.11.26", record("AB 123456"), gtOnly)
        let older = batch("5.11.26pm", record("EF 111222"))
        model.batches = [today, older]
        model.selection = .batch(today.id)

        #expect(names(model, "123456") == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        let found = try #require(model.documentSearchResults(for: "654321").first)
        #expect(model.documentSearchResults(for: "654321").count == 1)
        #expect(found.filename == "CD 654321-GT.pdf")
        #expect(found.source == .batch(today.id))
        #expect(found.sourceName == "6.11.26")
        #expect(found.caseID == gtOnly.id)
        #expect(found.reportID == nil)
        #expect(found.kind == .gt)
        #expect(model.documentSearchResults(for: "111222").map(\.source) == [.batch(older.id), .batch(older.id)], "Không chỉ lô đang chọn")
    }

    /// Hồ sơ chờ xác nhận tìm được theo số gợi ý, mang tên như trong danh sách: bản chụp lặp bị hạ xuống gợi ý phải hiện
    /// cạnh bản đã có tên (S 086190 lô 17.11.26). Số cũ còn sót trên hồ sơ đang đọc hay chưa có tên thì không.
    @MainActor @Test func suggestedCasesAreFoundByTheirSuggestion() async throws {
        let model = try await prepare()
        var suggested = record(nil, .suggested)
        suggested.suggestion = Serial("AB 999999")
        model.batches = [batch("6.11.26", record("AB 999999", .confirmed), suggested, record("AB 999999", .pending),
                               record("AB 999999", .missing), record(nil, .auto), record("AB 999999", .confirmed, kinds: []))]
        #expect(names(model, "999999") == ["AB 999999-GCN.pdf", "AB 999999-GT.pdf", "AB 999999? · GCN", "AB 999999? · GT"])
        #expect(model.documentSearchResults(for: "AB 999999 GT").contains { $0.caseID == suggested.id && $0.kind == .gt })
    }

    @MainActor @Test func twoCasesWithOneSerialStayApart() async throws {
        let model = try await prepare()
        let first = record("AB 123456", kinds: [.gcn]), second = record("AB 123456", kinds: [.gcn])
        model.batches = [batch("6.11.26", first, second)]
        let results = model.documentSearchResults(for: "AB 123456")
        #expect(results.map(\.caseID) == [first.id, second.id])
        #expect(Set(results.map(\.id)).count == 2)
    }

    // MARK: Dữ liệu đã nhập

    @MainActor @Test func importedLotsAreSearchedWithoutOpeningThem() async throws {
        let model = try await prepare()
        let library = ImportLibrary(root: base.appendingPathComponent("Imported"))
        let source = base.appendingPathComponent("nguon/5.11.26pm")
        // `GH-777888`: mã hồ sơ theo seri, khác `rawKey`. `EF12345`: seri sai dạng, mã theo `rawKey`.
        try write(source, "AB 123456-GCN.pdf", "AB 123456-GT.pdf", "CD 654321 - GCN.pdf", "EF12345-GT.pdf", "GH-777888-GT.pdf", "bang ke tu do.pdf")
        _ = try await library.importFolder(source)
        // Cùng tên khác nội dung: thư viện lưu thành `(bản 2)`, hiện ở PDF rời.
        try write(source, "AB 123456-GCN.pdf")
        _ = try await library.importFolder(source)
        let loaded = await library.loadAll()
        model.importedLots = loaded.lots
        let imported = try #require(loaded.lots.first)
        #expect(imported.files.count == 7)

        let results = model.documentSearchResults(for: "pdf")
        #expect(results.count == 7)
        #expect(Set(results.map(\.source)) == [.imported(imported.id)])
        #expect(results.allSatisfy { $0.sourceName == "5.11.26pm" && $0.caseID == nil })
        #expect(model.importedReports[imported.id] == nil, "Tìm không được mở lô")
        #expect(model.selection == nil)

        // Mã chọn tính từ manifest phải đúng với báo cáo dựng sau khi mở lô.
        let report = try BatchValidator.validate(folder: await library.filesFolder(lotID: imported.id))
        for result in results {
            let id = try #require(result.reportID)
            if let kind = result.kind {
                let item = try #require(report.cases.first { $0.id == id }, "\(result.filename)")
                let info = try #require(kind == .gcn ? item.gcn : item.gt)
                #expect(info.url.lastPathComponent == result.filename)
            } else {
                #expect(report.otherFiles.map { OpenedLot.looseID($0) }.contains(id), "\(result.filename)")
            }
        }

        let renamed = try #require(model.documentSearchResults(for: "bản 2").first)
        #expect(renamed.filename == "AB 123456-GCN (bản 2).pdf")
        #expect(renamed.kind == nil)
        #expect(renamed.reportID == OpenedLot.looseID("AB 123456-GCN (bản 2).pdf"))
        #expect(model.documentSearchResults(for: "bang ke").first?.reportID == OpenedLot.looseID("bang ke tu do.pdf"))
    }

    @MainActor @Test func importedFilesMatchTheStoredAndTheOriginalName() async throws {
        let model = try await prepare()
        model.importedLots = [lot("Kho cu", (stored: "luu lai.pdf", original: "ten goc.pdf"))]
        #expect(names(model, "ten goc") == ["luu lai.pdf"], "filename luôn là tên đang lưu để mở được file")
        #expect(names(model, "luu lai") == ["luu lai.pdf"])
        #expect(names(model, "pdf") == ["luu lai.pdf"], "Khớp cả hai tên vẫn chỉ là một file")
    }

    // MARK: Lô đã mở

    @MainActor @Test func openedFoldersAndZipsAreSearched() async throws {
        let model = try await prepare()
        let folder = base.appendingPathComponent("4.11.26am")
        try write(folder, "AB 123456-GCN.pdf", "AB 123456-GT.pdf", "tu do mot.pdf")
        let packed = base.appendingPathComponent("dong goi/3.11.26pm")
        try write(packed, "CD 654321-GCN.pdf", "tu do hai.pdf")
        let zip = base.appendingPathComponent("3.11.26pm.zip")
        try ZipWriter.write(files: ["CD 654321-GCN.pdf", "tu do hai.pdf"].map { packed.appendingPathComponent($0) }, to: zip)

        model.open([folder, zip])
        try await settle { model.lots.count == 2 && !model.lots.contains(where: \.verifying) }

        let opened = try #require(model.lots.first { $0.folder == folder })
        let fromFolder = try #require(model.documentSearchResults(for: "AB 123456-GT").first)
        #expect(fromFolder.source == .report(opened.folder))
        #expect(fromFolder.sourceName == "4.11.26am")
        #expect(fromFolder.reportID == "AB123456")
        #expect(fromFolder.caseID == nil)
        #expect(fromFolder.kind == .gt)

        let extracted = try #require(model.lots.first { $0.temporary })
        let fromZip = try #require(model.documentSearchResults(for: "654321").first)
        #expect(fromZip.source == .report(extracted.folder))
        #expect(fromZip.sourceName == "3.11.26pm")
        #expect(fromZip.reportID == "CD654321")
        #expect(fromZip.kind == .gcn)

        for (query, name) in [("tu do mot", "tu do mot.pdf"), ("tu do hai", "tu do hai.pdf")] {
            let loose = try #require(model.documentSearchResults(for: query).first)
            #expect(loose.filename == name)
            #expect(loose.reportID == OpenedLot.looseID(name))
            #expect(loose.kind == nil)
        }
    }

    @MainActor @Test func filesHiddenBehindOneCaseKeepTheirNames() async throws {
        let model = try await prepare()
        let folder = base.appendingPathComponent("2.11.26am")
        try write(folder, "AB 123456-GCN.pdf", "AB123456-GCN.pdf", "ab 123456 - GCN.pdf", "AB 123456-GT.pdf", "AB 123456 - GT.pdf",
                  "CD 654321-GCN.pdf")
        // Hỏng và cùng loại với một file đọc được.
        try Data("khong phai pdf".utf8).write(to: folder.appendingPathComponent("CD 654321-GT.pdf"))
        try Data("khong phai pdf".utf8).write(to: folder.appendingPathComponent("CD654321-GCN.pdf"))

        let report = try BatchValidator.validate(folder: folder)
        let item = try #require(report.cases.first { $0.key == "AB123456" })
        #expect(item.gcn?.url.lastPathComponent == "ab 123456 - GCN.pdf")
        #expect(item.gt?.url.lastPathComponent == "AB 123456-GT.pdf")
        #expect(item.duplicateFiles == ["AB 123456 - GT.pdf", "AB 123456-GCN.pdf", "AB123456-GCN.pdf"], "Theo thứ tự đọc")
        #expect(item.issues.filter { $0 == .duplicate(.gcn) }.count == 2, "Vẫn báo trùng như cũ")
        #expect(item.issues.filter { $0 == .duplicate(.gt) }.count == 1)
        let clean = try #require(report.cases.first { $0.key == "CD654321" })
        #expect(clean.duplicateFiles.isEmpty, "File hỏng không vào được `gcn` nên không tính là bị thay")

        model.lots = [OpenedLot(folder: folder, name: "2.11.26am", report: report, temporary: false)]
        let found = model.documentSearchResults(for: "123456")
        #expect(Set(found.map(\.filename)) == ["AB 123456-GCN.pdf", "AB123456-GCN.pdf", "ab 123456 - GCN.pdf", "AB 123456-GT.pdf", "AB 123456 - GT.pdf"])
        #expect(Set(found.map(\.reportID)) == ["AB123456"])
        #expect(found.filter { $0.kind == .gcn }.count == 3)
        #expect(found.filter { $0.kind == .gt }.count == 2)
        #expect(Set(found.map(\.id)).count == 5)

        let broken = model.documentSearchResults(for: "654321")
        #expect(Set(broken.map(\.filename)) == ["CD 654321-GCN.pdf", "CD654321-GCN.pdf", "CD 654321-GT.pdf"], "File hỏng vẫn tìm được")
        #expect(broken.first { $0.filename == "CD 654321-GT.pdf" }?.kind == .gt)
        #expect(Set(broken.map(\.reportID)) == ["CD654321"])
    }

    // MARK: So khớp

    @MainActor @Test(arguments: [
        ("ab123456", "AB 123456-GCN.pdf"), ("AB 123456", "AB 123456-GCN.pdf"), ("ab-123456", "AB 123456-GCN.pdf"),
        ("AB 123456-GCN.pdf", "AB 123456-GCN.pdf"), ("ab 123456 - gcn", "AB 123456-GCN.pdf"), ("GCN 123456", "AB 123456-GCN.pdf"),
        ("  123456\t", "AB 123456-GCN.pdf"), ("AB 123456-GCN.p", "AB 123456-GCN.pdf"),
        ("db 234567", "ĐB 234567-GT.pdf"), ("đb234567", "ĐB 234567-GT.pdf"), ("Đb 234567-gt", "ĐB 234567-GT.pdf"),
        ("hop dong 2", "Hợp đồng số 2.pdf"), ("hợp đồng", "Hợp đồng số 2.pdf"), ("HỢP ĐỒNG".decomposedStringWithCanonicalMapping, "Hợp đồng số 2.pdf"),
        ("thua dat", "Bản đồ thửa đất.pdf"), ("thửa đất", "Bản đồ thửa đất.pdf"),
    ])
    func queriesIgnoreCaseMarksAndSeparators(query: String, expected: String) async throws {
        let model = try await prepare()
        // Tên trong thư mục người dùng có thể ở dạng NFD.
        model.importedLots = [lot("Kho cu", "AB 123456-GCN.pdf", "ĐB 234567-GT.pdf", "Hợp đồng số 2.pdf",
                                  "Bản đồ thửa đất.pdf".decomposedStringWithCanonicalMapping)]
        #expect(names(model, query).map(\.precomposedStringWithCanonicalMapping) == [expected])
    }

    @MainActor @Test(arguments: ["", "   ", "\n", "-", "...", " - ", "xy999", "ab 654321"])
    func queriesWithNothingToFind(query: String) async throws {
        let model = try await prepare()
        model.importedLots = [lot("Kho cu", "AB 123456-GCN.pdf")]
        #expect(model.documentSearchResults(for: query).isEmpty)
    }

    @MainActor @Test func theClosestNameComesFirst() async throws {
        let model = try await prepare()
        model.importedLots = [lot("Kho cu", "AB 123456-GCN.pdf", "BC 123456-GCN.pdf", "B 123456-GCN.pdf")]
        #expect(names(model, "B 123456") == ["B 123456-GCN.pdf", "AB 123456-GCN.pdf", "BC 123456-GCN.pdf"])
    }

    // MARK: Thứ tự

    @MainActor @Test func resultsFollowTheSidebarOrder() async throws {
        let model = try await prepare()
        let files = ["AB 123456-GT.pdf", "AB 123456-GCN.pdf"]
        model.batches = [batch("5.11.26am", record("AB 123456")), batch("6.11.26", record("AB 123456")), batch("5.11.26pm", record("AB 123456"))]
        model.importedLots = [lot("Kho cu", files[0], files[1]), lot("5.11.26pm", files[0], files[1]), lot("7.11.26", files[0], files[1])]
        let report = BatchReport(name: "6.11.26", folder: base, cases: [], otherFiles: ["AB 123456-GCN.pdf"])
        model.lots = [OpenedLot(folder: base, name: "6.11.26", report: report, temporary: false)]

        let results = model.documentSearchResults(for: "123456")
        let order = model.dayGroups.flatMap(\.sources).map(\.id)
        #expect(results.map(\.source).reduce(into: [SidebarItem]()) { if $0.last != $1 { $0.append($1) } } == order)
        #expect(results.first?.sourceName == "7.11.26", "Ngày mới nhất trước")
        #expect(results.last?.sourceName == "Kho cu", "Lô không có ngày cuối cùng")
        #expect(results.prefix(2).map(\.filename) == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"], "Trong một lô theo tên file")
    }

    @MainActor @Test func repeatedSearchesGiveTheSameIdentities() async throws {
        let model = try await prepare()
        model.batches = [batch("6.11.26", record("AB 123456", kinds: [.gcn]), record("AB 123456", kinds: [.gcn]))]
        model.importedLots = [lot("5.11.26pm", "AB 123456-GCN.pdf", "tu do 123456.pdf")]
        let first = model.documentSearchResults(for: "123456")
        let second = model.documentSearchResults(for: "123456")
        #expect(first == second)
        #expect(first.map(\.id) == second.map(\.id))
        #expect(first.map(\.hashValue) == second.map(\.hashValue))
    }
}
