import CoreGraphics
import CryptoKit
import Foundation
import Testing
@testable import SmartDocCore

// Mọi dữ liệu trong test đều giả.

private func tempDir() throws -> URL {
    let url = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-import-\(UUID().uuidString)")
    try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    return url
}

/// PDF nhúng thời điểm tạo, nên cùng seed phải dùng lại đúng các byte đã dựng.
private final class PDFCache: @unchecked Sendable {
    static let shared = PDFCache()
    private let lock = NSLock()
    private var items: [String: Data] = [:]

    func data(_ key: String, make: () throws -> Data) rethrows -> Data {
        lock.lock()
        defer { lock.unlock() }
        if let item = items[key] { return item }
        let item = try make()
        items[key] = item
        return item
    }
}

private func pdfData(_ seed: String, password: String? = nil) throws -> Data {
    try PDFCache.shared.data(seed + "|" + (password ?? "")) { try makePDF(seed, password: password) }
}

private func makePDF(_ seed: String, password: String?) throws -> Data {
    let data = NSMutableData()
    var box = CGRect(x: 0, y: 0, width: 595, height: 842)
    var info: [CFString: Any] = [kCGPDFContextTitle: seed]
    if let password {
        info[kCGPDFContextUserPassword] = password
        info[kCGPDFContextOwnerPassword] = password
    }
    let consumer = try #require(CGDataConsumer(data: data))
    let context = try #require(CGContext(consumer: consumer, mediaBox: &box, info as CFDictionary))
    context.beginPDFPage(nil)
    context.setFillColor(red: 0.9, green: 0.85, blue: 0.8, alpha: 1)
    context.fill(CGRect(x: 40, y: 40, width: 200, height: 200))
    context.endPDFPage()
    context.closePDF()
    return data as Data
}

@discardableResult
private func writePDF(_ folder: URL, _ name: String, seed: String? = nil) throws -> URL {
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    let url = folder.appendingPathComponent(name)
    try pdfData(seed ?? name).write(to: url)
    return url
}

private func sha(_ url: URL) throws -> String {
    SHA256.hash(data: try Data(contentsOf: url)).map { String(format: "%02x", $0) }.joined()
}

private func library(_ root: URL) -> ImportLibrary { ImportLibrary(root: root.appendingPathComponent("Imported")) }

private func lotNames(_ lots: [ImportedLot]) -> [String] { lots.map(\.name) }

private struct Boom: Error {}

/// Cây giống dữ liệu thật: lô chuẩn, lô tên kiểu cũ, ZIP trùng thư mục, PDF tự do ở gốc, thư mục không có PDF.
private func sampleTree(_ root: URL) throws -> URL {
    let source = root.appendingPathComponent("du-lieu")
    let standard = source.appendingPathComponent("5.11.26pm")
    try writePDF(standard, "AB 123456-GCN.pdf")
    try writePDF(standard, "AB 123456-GT.pdf")
    let old = source.appendingPathComponent("4.11.26am")
    try writePDF(old, "CD 654321 - GCN.pdf")
    try writePDF(old, "CD 654321 - GT.pdf")
    try ZipWriter.write(files: [standard.appendingPathComponent("AB 123456-GCN.pdf"), standard.appendingPathComponent("AB 123456-GT.pdf")],
                        to: source.appendingPathComponent("5.11.26pm.zip"))
    try ZipWriter.write(files: [old.appendingPathComponent("CD 654321 - GCN.pdf"), old.appendingPathComponent("CD 654321 - GT.pdf")],
                        to: source.appendingPathComponent("4.11.26am.zip"))
    try writePDF(source, "bang ke tu do.pdf")
    let map = source.appendingPathComponent("ban do").appendingPathComponent("to 1")
    try FileManager.default.createDirectory(at: map, withIntermediateDirectories: true)
    try Data("khong phai pdf".utf8).write(to: map.appendingPathComponent("thua.dgn"))
    try Data("ghi chu".utf8).write(to: source.appendingPathComponent("ghi chu.txt"))
    return source
}

@Suite struct ImportScannerTests {
    @Test func classifiesLotsZipsLooseFilesAndForeignFolders() throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let plan = try ImportScanner.plan(folder: try sampleTree(root))
        #expect(plan.sources.filter { $0.kind == .folder }.map(\.lotName) == ["4.11.26am", "5.11.26pm"])
        #expect(plan.sources.filter { $0.kind == .zip }.map(\.lotName) == ["4.11.26am", "5.11.26pm"])
        #expect(plan.sources.filter { $0.kind == .loose }.map(\.lotName) == [ImportLibrary.looseLotName])
        #expect(plan.skippedFolders == 1)
        #expect(plan.skippedFiles == 1)
    }

    @Test func aFolderWithOnlyPDFsIsItselfALot() throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("6.11.26am")
        try writePDF(lot, "AB 123456-GCN.pdf")
        try writePDF(lot, "ten bat ky.PDF")
        let plan = try ImportScanner.plan(folder: lot)
        #expect(plan.sources.count == 1)
        #expect(plan.sources[0].kind == .folder)
        #expect(plan.sources[0].lotName == "6.11.26am")
        #expect(plan.sources[0].files.count == 2)
    }

    @Test func doesNotFollowLinksOrHiddenFiles() throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let outside = root.appendingPathComponent("ngoai")
        let secret = try writePDF(outside, "ngoai.pdf")
        let source = root.appendingPathComponent("nguon")
        try writePDF(source.appendingPathComponent("lo"), "AB 123456-GCN.pdf")
        try FileManager.default.createSymbolicLink(at: source.appendingPathComponent("lien-ket"), withDestinationURL: outside)
        try FileManager.default.createSymbolicLink(at: source.appendingPathComponent("lo").appendingPathComponent("gia.pdf"), withDestinationURL: secret)
        try Data().write(to: source.appendingPathComponent(".an.pdf"))
        let plan = try ImportScanner.plan(folder: source)
        #expect(plan.sources.count == 1)
        #expect(plan.sources[0].files.map(\.lastPathComponent) == ["AB 123456-GCN.pdf"])
        #expect(plan.skippedFiles == 2)
    }

    @Test func nestedLotsBelowOneLevelAreNotScanned() throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        try writePDF(source.appendingPathComponent("a").appendingPathComponent("b"), "AB 123456-GCN.pdf")
        let plan = try ImportScanner.plan(folder: source)
        #expect(plan.sources.isEmpty)
        #expect(plan.skippedFolders == 1)
    }

    @Test func missingFolderThrows() {
        #expect(throws: (any Error).self) { try ImportScanner.plan(folder: URL(fileURLWithPath: "/tmp/khong-co-\(UUID().uuidString)")) }
    }
}

@Suite struct ImportLibraryTests {
    @Test func importsTreeOnceAndCountsEverything() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = try sampleTree(root)
        let before = try FileManager.default.subpathsOfDirectory(atPath: source.path).sorted()
        let shaBefore = try sha(source.appendingPathComponent("5.11.26pm/AB 123456-GCN.pdf"))
        let store = library(root)

        let first = try await store.importFolder(source)
        #expect(first.lotsAdded == 3)
        #expect(first.lotsUpdated == 0)
        #expect(first.filesAdded == 5)
        #expect(first.duplicates == 4, "ZIP trùng thư mục cùng tên")
        #expect(first.renamed == 0)
        #expect(first.unreadable == 0)
        #expect(first.skippedFiles == 1)
        #expect(first.skippedFolders == 1)
        #expect(first.skippedZips == 0)
        #expect(first.failure == nil)
        #expect(first.lotIDs.count == 3)

        let again = try await store.importFolder(source)
        #expect(again.filesAdded == 0)
        #expect(again.duplicates == 9)
        #expect(again.lotsAdded == 0 && again.lotsUpdated == 0)
        #expect(again.lotIDs.isEmpty)

        let lots = await store.loadAll().lots
        #expect(lotNames(lots).sorted() == ["4.11.26am", "5.11.26pm", ImportLibrary.looseLotName].sorted())
        #expect(lots.reduce(0) { $0 + $1.files.count } == 5)
        #expect(try FileManager.default.subpathsOfDirectory(atPath: source.path).sorted() == before, "Không được đổi nguồn")
        #expect(try sha(source.appendingPathComponent("5.11.26pm/AB 123456-GCN.pdf")) == shaBefore)
    }

    @Test func libraryIsIndependentOfTheSource() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = try sampleTree(root)
        let first = library(root)
        _ = try await first.importFolder(source)
        try FileManager.default.removeItem(at: source)

        // Mở lại như sau khi khởi động lại.
        let reopened = library(root)
        let result = await reopened.loadAll()
        #expect(result.damaged.isEmpty)
        #expect(result.lots.count == 3)
        for lot in result.lots {
            let folder = await reopened.filesFolder(lotID: lot.id)
            for file in lot.files {
                let url = folder.appendingPathComponent(file.name)
                #expect(try sha(url) == file.sha256)
                #expect(CGPDFDocument(url as CFURL)?.numberOfPages == 1)
            }
        }
    }

    @Test func storedLotWorksWithTheValidator() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        try writePDF(lot, "AB 123456-GT.pdf")
        try writePDF(lot, "CD 654321 - GCN.pdf")
        try writePDF(lot, "phieu tu do.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let stored = try #require(await store.loadAll().lots.first)
        let report = try BatchValidator.validate(folder: await store.filesFolder(lotID: stored.id))
        #expect(report.cases.count == 2)
        #expect(report.otherFiles == ["phieu tu do.pdf"])
        #expect(report.cases.first { $0.key == "AB123456" }?.gcn != nil)
        #expect(report.cases.first { $0.key == "AB123456" }?.gt != nil)
    }

    @Test func renamedSourceFolderDoesNotDuplicate() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("6.11.26am")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let moved = root.appendingPathComponent("doi ten")
        try FileManager.default.moveItem(at: lot, to: moved)
        let report = try await store.importFolder(moved)
        #expect(report.filesAdded == 0)
        #expect(report.duplicates == 1)
        #expect(await store.loadAll().lots.count == 1)
    }

    /// Hai lô khác tên cùng một GT, mỗi lô có GCN riêng: lô nào cũng phải mở được GT của mình.
    @Test func sameFileInTwoLotsStaysInBoth() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        let a = source.appendingPathComponent("a"), b = source.appendingPathComponent("b")
        try writePDF(a, "AB 111111-GCN.pdf")
        try writePDF(a, "AB 111111-GT.pdf", seed: "cung-can-cuoc")
        try writePDF(b, "AB 111111-GCN.pdf", seed: "gcn-khac")
        try writePDF(b, "AB 111111-GT.pdf", seed: "cung-can-cuoc")
        try ZipWriter.write(files: [b.appendingPathComponent("AB 111111-GCN.pdf"), b.appendingPathComponent("AB 111111-GT.pdf")],
                            to: source.appendingPathComponent("b.zip"))
        #expect(try sha(a.appendingPathComponent("AB 111111-GT.pdf")) == sha(b.appendingPathComponent("AB 111111-GT.pdf")))
        #expect(try sha(a.appendingPathComponent("AB 111111-GCN.pdf")) != sha(b.appendingPathComponent("AB 111111-GCN.pdf")))
        let store = library(root)
        let report = try await store.importFolder(source)
        #expect(report.lotsAdded == 2)
        #expect(report.filesAdded == 4)
        #expect(report.duplicates == 2, "ZIP cùng lô b")
        #expect(report.renamed == 0)

        let lots = await store.loadAll().lots
        #expect(lots.map(\.name) == ["a", "b"])
        for lot in lots {
            let checked = try BatchValidator.validate(folder: await store.filesFolder(lotID: lot.id))
            let item = try #require(checked.cases.first)
            #expect(item.gcn != nil && item.gt != nil, "Lô \(lot.name) phải đủ GCN và GT")
        }
        let again = try await store.importFolder(source)
        #expect(again.filesAdded == 0)
        #expect(again.duplicates == 6)
    }

    @Test func identicalLotsThatBothExistAreBothKept() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        for name in ["a", "b"] { try writePDF(source.appendingPathComponent(name), "AB 111111-GCN.pdf", seed: "giong-het") }
        #expect(try sha(source.appendingPathComponent("a/AB 111111-GCN.pdf")) == sha(source.appendingPathComponent("b/AB 111111-GCN.pdf")))
        let store = library(root)
        #expect(try await store.importFolder(source).lotsAdded == 2)
        #expect(await store.loadAll().lots.map(\.name) == ["a", "b"])
        #expect(try await store.importFolder(source).filesAdded == 0)
    }

    @Test func addingALotThatMatchesAPresentLotIsNotARename() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        try writePDF(source.appendingPathComponent("a"), "AB 111111-GCN.pdf", seed: "giong-het")
        let store = library(root)
        _ = try await store.importFolder(source)
        try writePDF(source.appendingPathComponent("b"), "AB 111111-GCN.pdf", seed: "giong-het")
        let report = try await store.importFolder(source)
        #expect(report.lotsAdded == 1)
        #expect(report.duplicates == 1)
        #expect(await store.loadAll().lots.map(\.name) == ["a", "b"])
    }

    @Test func renamedLotInsideAParentDoesNotDuplicate() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = try sampleTree(root)
        let store = library(root)
        _ = try await store.importFolder(source)
        try FileManager.default.removeItem(at: source.appendingPathComponent("4.11.26am.zip"))
        try FileManager.default.moveItem(at: source.appendingPathComponent("4.11.26am"), to: source.appendingPathComponent("lo doi ten"))
        let report = try await store.importFolder(source)
        #expect(report.filesAdded == 0)
        #expect(report.lotsAdded == 0)
        #expect(await store.loadAll().lots.count == 3)
    }

    /// Nguồn còn ZIP tên cũ nghĩa là có hai tên lô ở nguồn: giữ cấu trúc gốc, không đoán, không mất gì.
    @Test func renamedFolderBesideItsOldZipKeepsBothNames() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = try sampleTree(root)
        let store = library(root)
        _ = try await store.importFolder(source)
        try FileManager.default.moveItem(at: source.appendingPathComponent("4.11.26am"), to: source.appendingPathComponent("lo doi ten"))
        let report = try await store.importFolder(source)
        #expect(report.lotsAdded == 1)
        #expect(report.filesAdded == 2)
        let lots = await store.loadAll().lots
        #expect(lots.map(\.name).contains("4.11.26am") && lots.map(\.name).contains("lo doi ten"))
    }

    /// Đổi tên rồi thêm file là một lô khác về nội dung: giữ nguyên cấu trúc nguồn, không gộp đoán.
    @Test func renamedLotWithNewFilesBecomesItsOwnLot() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("a")
        try writePDF(lot, "AB 111111-GCN.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let moved = root.appendingPathComponent("b")
        try FileManager.default.moveItem(at: lot, to: moved)
        try writePDF(moved, "AB 111111-GT.pdf")
        let report = try await store.importFolder(moved)
        #expect(report.lotsAdded == 1)
        #expect(report.filesAdded == 2)
        #expect(await store.loadAll().lots.map(\.name) == ["a", "b"])
    }

    /// GT dùng lại tạo hai file cùng byte khác tên; bỏ một file thì hồ sơ kia báo thiếu GT.
    @Test func sameBytesWithDifferentNamesAreBothKept() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 111111-GT.pdf", seed: "cung-mot-can-cuoc")
        try writePDF(lot, "AB 222222-GT.pdf", seed: "cung-mot-can-cuoc")
        #expect(try sha(lot.appendingPathComponent("AB 111111-GT.pdf")) == sha(lot.appendingPathComponent("AB 222222-GT.pdf")))
        let store = library(root)
        let report = try await store.importFolder(lot)
        #expect(report.filesAdded == 2)
        #expect(report.duplicates == 0)
    }

    @Test func sameNameDifferentContentKeepsBothAndNeverOverwrites() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        let file = try writePDF(lot, "AB 123456-GCN.pdf", seed: "ban-dau")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let stored = try #require(await store.loadAll().lots.first)
        let original = stored.files[0].sha256

        try pdfData("ban-sua").write(to: file)
        let changed = try await store.importFolder(lot)
        #expect(changed.filesAdded == 1)
        #expect(changed.renamed == 1)
        #expect(changed.lotsUpdated == 1)
        let updated = try #require(await store.loadAll().lots.first)
        #expect(updated.files.map(\.name) == ["AB 123456-GCN.pdf", "AB 123456-GCN (bản 2).pdf"])
        let folder = await store.filesFolder(lotID: updated.id)
        #expect(try sha(folder.appendingPathComponent("AB 123456-GCN.pdf")) == original, "Bản cũ phải còn nguyên")

        let repeated = try await store.importFolder(lot)
        #expect(repeated.filesAdded == 0)
        #expect(repeated.duplicates == 1, "Nhập lại không được sinh bản 3")

        let report = try BatchValidator.validate(folder: folder)
        #expect(report.otherFiles == ["AB 123456-GCN (bản 2).pdf"])
    }

    @Test func newFilesJoinTheExistingLot() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        try writePDF(lot, "AB 123456-GT.pdf")
        let report = try await store.importFolder(lot)
        #expect(report.filesAdded == 1)
        #expect(report.duplicates == 1)
        #expect(report.lotsAdded == 0)
        #expect(report.lotsUpdated == 1)
        #expect(await store.loadAll().lots.map { $0.files.count } == [2])
    }

    @Test func unsuitableFilesAreSkippedAndReported() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        let lot = source.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        try Data("khong phai pdf".utf8).write(to: lot.appendingPathComponent("gia mao.pdf"))
        try Data().write(to: lot.appendingPathComponent("rong.pdf"))
        try pdfData("co mat khau", password: "1234").write(to: lot.appendingPathComponent("khoa.pdf"))
        try Data("hong".utf8).write(to: source.appendingPathComponent("hong.zip"))
        let noPDF = root.appendingPathComponent("chi-co-chu.txt")
        try Data("x".utf8).write(to: noPDF)
        try ZipWriter.write(files: [noPDF], to: source.appendingPathComponent("khong-co-pdf.zip"))
        let store = library(root)
        let report = try await store.importFolder(source)
        #expect(report.filesAdded == 1)
        #expect(report.unreadable == 3)
        #expect(report.skippedZips == 2)
        #expect(report.failure == nil)
        let lots = await store.loadAll().lots
        #expect(lots.count == 1)
        #expect(lots[0].files.map(\.name) == ["AB 123456-GCN.pdf"])
    }

    @Test func folderWithNothingUsableCreatesNoLot() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon").appendingPathComponent("ban do")
        try FileManager.default.createDirectory(at: source, withIntermediateDirectories: true)
        let store = library(root)
        let report = try await store.importFolder(source.deletingLastPathComponent())
        #expect(report.filesAdded == 0)
        #expect(report.skippedFolders == 1)
        #expect(await store.loadAll().lots.isEmpty)
    }

    @Test func vietnameseNamesAreStoredInComposedForm() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "Đơn đề nghị".decomposedStringWithCanonicalMapping + ".pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let name = try #require(await store.loadAll().lots.first?.files.first?.name)
        #expect(name == name.precomposedStringWithCanonicalMapping)
    }

    @Test(arguments: ["stage", "beforeMove", "beforeManifest"])
    func failureBeforeCommitLeavesNothingAndCanBeRetried(point: String) async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        try writePDF(lot, "AB 123456-GT.pdf")
        let store = library(root)
        await store.setFaultInjector { if $0 == point { throw Boom() } }
        let failed = try await store.importFolder(lot)
        #expect(failed.failure != nil)
        #expect(failed.filesAdded == 0)
        #expect(!failed.stoppedByStorage)
        #expect(failed.lotIDs.isEmpty)

        await store.setFaultInjector(nil)
        let imported = root.appendingPathComponent("Imported")
        #expect(try FileManager.default.contentsOfDirectory(atPath: imported.appendingPathComponent("lots").path).isEmpty)
        #expect(try FileManager.default.contentsOfDirectory(atPath: imported.appendingPathComponent(".staging").path).isEmpty)
        #expect(await store.loadAll().lots.isEmpty)

        let retried = try await store.importFolder(lot)
        #expect(retried.filesAdded == 2)
        #expect(retried.failure == nil)
    }

    @Test func failureAfterCommitKeepsTheLot() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        await store.setFaultInjector { if $0 == "afterManifest" { throw Boom() } }
        let report = try await store.importFolder(lot)
        #expect(report.filesAdded == 1)
        #expect(report.failure != nil)
        let reopened = library(root)
        #expect(await reopened.loadAll().lots.count == 1)
        #expect(try await reopened.importFolder(lot).duplicates == 1)
    }

    @Test func failureOnALaterLotKeepsEarlierLots() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        try writePDF(source.appendingPathComponent("a"), "AB 111111-GCN.pdf")
        try writePDF(source.appendingPathComponent("b"), "AB 222222-GCN.pdf")
        let store = library(root)
        final class Counter: @unchecked Sendable { var count = 0 }
        let counter = Counter()
        await store.setFaultInjector { point in
            guard point == "beforeManifest" else { return }
            counter.count += 1
            if counter.count == 2 { throw SmartDocError.storageFull }
        }
        let report = try await store.importFolder(source)
        #expect(report.lotsAdded == 1)
        #expect(report.filesAdded == 1)
        #expect(report.stoppedByStorage)
        #expect(report.failure != nil)
        await store.setFaultInjector(nil)
        #expect(await store.loadAll().lots.map(\.name) == ["a"])
        let resumed = try await store.importFolder(source)
        #expect(resumed.filesAdded == 1)
        #expect(resumed.duplicates == 1)
        #expect(await store.loadAll().lots.map(\.name) == ["a", "b"])
    }

    @Test func notEnoughSpaceStopsBeforeCopying() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        await store.setAvailableCapacity { ImportLibrary.minimumFreeBytes - 1 }
        let full = try await store.importFolder(lot)
        #expect(full.stoppedByStorage)
        #expect(full.filesAdded == 0)
        #expect(await store.loadAll().lots.isEmpty)

        await store.setAvailableCapacity { ImportLibrary.minimumFreeBytes * 2 }
        let ok = try await store.importFolder(lot)
        #expect(!ok.stoppedByStorage)
        #expect(ok.filesAdded == 1)
    }

    @Test func outOfSpaceWhileCopyingIsReportedAsStorage() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        await store.setFaultInjector { if $0 == "stage" { throw NSError(domain: NSPOSIXErrorDomain, code: Int(ENOSPC)) } }
        let report = try await store.importFolder(lot)
        #expect(report.stoppedByStorage)
        #expect(report.filesAdded == 0)
    }

    @Test func reopeningCleansLeftoversOfACrash() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let stored = try #require(await store.loadAll().lots.first)
        let folder = await store.filesFolder(lotID: stored.id)
        let imported = root.appendingPathComponent("Imported")

        // File đã chuyển vào nhưng manifest chưa kịp thay, lô mới chưa chốt, staging còn lại.
        try writePDF(folder, "thua.pdf")
        let unfinished = imported.appendingPathComponent("lots/\(UUID().uuidString)/files")
        try writePDF(unfinished, "CD 654321-GCN.pdf")
        try writePDF(imported.appendingPathComponent(".staging/\(UUID().uuidString)"), "dang-do.pdf")

        let reopened = library(root)
        let result = await reopened.loadAll()
        #expect(result.lots.count == 1)
        #expect(result.damaged.isEmpty)
        #expect(try FileManager.default.contentsOfDirectory(atPath: folder.path) == ["AB 123456-GCN.pdf"])
        #expect(try FileManager.default.contentsOfDirectory(atPath: imported.appendingPathComponent("lots").path) == [stored.id.uuidString])
        #expect(try FileManager.default.contentsOfDirectory(atPath: imported.appendingPathComponent(".staging").path).isEmpty)
    }

    @Test func aLostFileComesBackOnTheNextImport() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        try writePDF(lot, "AB 123456-GT.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let stored = try #require(await store.loadAll().lots.first)
        let folder = await store.filesFolder(lotID: stored.id)
        try FileManager.default.removeItem(at: folder.appendingPathComponent("AB 123456-GT.pdf"))
        let reopened = library(root)
        #expect(await reopened.loadAll().lots.first?.files.count == 1)
        let report = try await reopened.importFolder(lot)
        #expect(report.filesAdded == 1)
        #expect(report.duplicates == 1)
        #expect(FileManager.default.fileExists(atPath: folder.appendingPathComponent("AB 123456-GT.pdf").path))
    }

    private func rewrite(_ root: URL, _ edit: (inout [String: Any]) -> Void) async throws -> (UUID, URL) {
        let lot = root.appendingPathComponent("lo")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let stored = try #require(await store.loadAll().lots.first)
        let dir = root.appendingPathComponent("Imported/lots/\(stored.id.uuidString)")
        let url = dir.appendingPathComponent("lot.json")
        var json = try #require(try JSONSerialization.jsonObject(with: Data(contentsOf: url)) as? [String: Any])
        edit(&json)
        try JSONSerialization.data(withJSONObject: json).write(to: url)
        return (stored.id, dir)
    }

    private func expectDamaged(_ root: URL, dir: URL) async throws {
        let extra = try writePDF(dir.appendingPathComponent("files"), "giu-nguyen.pdf")
        let reopened = library(root)
        let result = await reopened.loadAll()
        #expect(result.lots.isEmpty)
        #expect(result.damaged.map(\.lastPathComponent) == [dir.lastPathComponent])
        #expect(FileManager.default.fileExists(atPath: extra.path), "Thư mục hỏng phải được giữ nguyên")
        #expect(FileManager.default.fileExists(atPath: dir.appendingPathComponent("files/AB 123456-GCN.pdf").path))
    }

    @Test func unusableManifestsAreKeptUntouched() async throws {
        for edit in [{ (json: inout [String: Any]) in json["schema"] = ImportedLot.currentSchema + 1 },
                     { (json: inout [String: Any]) in json["id"] = UUID().uuidString },
                     { (json: inout [String: Any]) in json["files"] = "khong dung kieu" }] {
            let root = try tempDir()
            defer { try? FileManager.default.removeItem(at: root) }
            let (_, dir) = try await rewrite(root, edit)
            try await expectDamaged(root, dir: dir)
        }
    }

    @Test func pathsInsideAManifestAreRefused() async throws {
        for name in ["../../thoat.pdf", "/etc/hosts.pdf", ".an.pdf", "khong-phai.txt"] {
            let root = try tempDir()
            defer { try? FileManager.default.removeItem(at: root) }
            let (_, dir) = try await rewrite(root) { json in
                var files = json["files"] as? [[String: Any]] ?? []
                files[0]["name"] = name
                json["files"] = files
            }
            try await expectDamaged(root, dir: dir)
        }
    }

    @Test func corruptManifestIsKept() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let (_, dir) = try await rewrite(root) { _ in }
        try Data("{hong".utf8).write(to: dir.appendingPathComponent("lot.json"))
        try await expectDamaged(root, dir: dir)
    }

    @Test func manifestStoresNoSourcePath() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let lot = root.appendingPathComponent("ten-nguon-rieng-tu")
        try writePDF(lot, "AB 123456-GCN.pdf")
        let store = library(root)
        _ = try await store.importFolder(lot)
        let stored = try #require(await store.loadAll().lots.first)
        let text = try String(contentsOf: root.appendingPathComponent("Imported/lots/\(stored.id.uuidString)/lot.json"), encoding: .utf8)
        #expect(!text.contains(root.path))
    }

    // MARK: Đường dẫn trong thư viện

    /// Lô đã nhập và một thư mục ngoài thư viện có file phải sống sót.
    private func importedLot(_ root: URL) async throws -> (ImportLibrary, ImportedLot, URL, URL) {
        let source = root.appendingPathComponent("lo")
        try writePDF(source, "AB 123456-GCN.pdf")
        let store = library(root)
        _ = try await store.importFolder(source)
        let lot = try #require(await store.loadAll().lots.first)
        let outside = root.appendingPathComponent("ngoai-thu-vien")
        try writePDF(outside.appendingPathComponent("files"), "khong-duoc-mat.pdf")
        return (store, lot, source, outside)
    }

    private func expectUntouched(_ root: URL, outside: URL, damaged: Int = 1) async throws {
        let reopened = library(root)
        let result = await reopened.loadAll()
        #expect(result.damaged.count == damaged)
        #expect(FileManager.default.fileExists(atPath: outside.appendingPathComponent("files/khong-duoc-mat.pdf").path))
    }

    @Test func symlinkedLotFolderIsDamagedAndUntouched() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let (store, lot, _, outside) = try await importedLot(root)
        let dir = await store.filesFolder(lotID: lot.id).deletingLastPathComponent()
        // Manifest và UUID hợp lệ ở bên ngoài, đúng ca dọn file theo link.
        try FileManager.default.copyItem(at: dir.appendingPathComponent("lot.json"), to: outside.appendingPathComponent("lot.json"))
        try FileManager.default.removeItem(at: dir)
        try FileManager.default.createSymbolicLink(at: dir, withDestinationURL: outside)
        try await expectUntouched(root, outside: outside)
        #expect((try? FileManager.default.destinationOfSymbolicLink(atPath: dir.path)) != nil, "Link vẫn phải còn")
    }

    @Test func symlinkedFilesFolderIsDamagedAndUntouched() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let (store, lot, _, outside) = try await importedLot(root)
        let files = await store.filesFolder(lotID: lot.id)
        try FileManager.default.removeItem(at: files)
        try FileManager.default.createSymbolicLink(at: files, withDestinationURL: outside.appendingPathComponent("files"))
        try await expectUntouched(root, outside: outside)
    }

    @Test func symlinkedManifestOrListedFileIsDamaged() async throws {
        for target in ["lot.json", "files/AB 123456-GCN.pdf"] {
            let root = try tempDir()
            defer { try? FileManager.default.removeItem(at: root) }
            let (store, lot, _, outside) = try await importedLot(root)
            let dir = await store.filesFolder(lotID: lot.id).deletingLastPathComponent()
            let path = dir.appendingPathComponent(target)
            let copy = outside.appendingPathComponent("ban-sao")
            try FileManager.default.moveItem(at: path, to: copy)
            try FileManager.default.createSymbolicLink(at: path, withDestinationURL: copy)
            try await expectUntouched(root, outside: outside)
        }
    }

    @Test func aPlainFileWhereALotShouldBeIsLeftAlone() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let store = library(root)
        _ = await store.loadAll()
        let stray = root.appendingPathComponent("Imported/lots/\(UUID().uuidString)")
        try Data("x".utf8).write(to: stray)
        let result = await library(root).loadAll()
        #expect(result.damaged.count == 1)
        #expect(FileManager.default.fileExists(atPath: stray.path))
    }

    @Test func aSwappedLotIsNotWrittenThroughOnRetry() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let (store, lot, source, outside) = try await importedLot(root)
        let dir = await store.filesFolder(lotID: lot.id).deletingLastPathComponent()
        try FileManager.default.copyItem(at: dir.appendingPathComponent("lot.json"), to: outside.appendingPathComponent("lot.json"))
        try FileManager.default.removeItem(at: dir)
        try FileManager.default.createSymbolicLink(at: dir, withDestinationURL: outside)

        // Bản trong bộ nhớ vẫn nghĩ lô này còn tốt.
        try writePDF(source, "AB 123456-GT.pdf")
        _ = try await store.importFolder(source)
        #expect(try FileManager.default.contentsOfDirectory(atPath: outside.appendingPathComponent("files").path) == ["khong-duoc-mat.pdf"])
        let after = await store.loadAll()
        #expect(after.damaged.count == 1)
        #expect(after.lots.map(\.name) == ["lo"])
        #expect(after.lots.first?.id != lot.id)
    }

    @Test func aLotSwappedDuringTheImportStopsBeforeWriting() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let (store, lot, source, outside) = try await importedLot(root)
        let files = await store.filesFolder(lotID: lot.id)
        try writePDF(source, "AB 123456-GT.pdf")
        let target = outside.appendingPathComponent("files")
        await store.setFaultInjector { point in
            guard point == "stage", (try? FileManager.default.destinationOfSymbolicLink(atPath: files.path)) == nil else { return }
            try FileManager.default.removeItem(at: files)
            try FileManager.default.createSymbolicLink(at: files, withDestinationURL: target)
        }
        let report = try await store.importFolder(source)
        #expect(report.failure != nil)
        #expect(report.filesAdded == 0)
        #expect(try FileManager.default.contentsOfDirectory(atPath: target.path) == ["khong-duoc-mat.pdf"])
    }

    @Test(arguments: [".staging", "lots"])
    func symlinkedStoreFoldersAreRefused(name: String) async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let (_, _, source, outside) = try await importedLot(root)
        let path = root.appendingPathComponent("Imported").appendingPathComponent(name)
        try FileManager.default.removeItem(at: path)
        try FileManager.default.createSymbolicLink(at: path, withDestinationURL: outside)
        let store = library(root)
        let result = await store.loadAll()
        #expect(result.problem != nil)
        #expect(result.lots.isEmpty)
        await #expect(throws: SmartDocError.libraryUnavailable) { try await store.importFolder(source) }
        #expect(try FileManager.default.contentsOfDirectory(atPath: outside.path).sorted() == ["files"])
        #expect(FileManager.default.fileExists(atPath: outside.appendingPathComponent("files/khong-duoc-mat.pdf").path))
    }

    @Test func aBrokenLibraryPathIsReportedAndCanBeRetried() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("lo")
        try writePDF(source, "AB 123456-GCN.pdf")
        let blocker = root.appendingPathComponent("Imported")
        try Data("file co san".utf8).write(to: blocker)

        let store = library(root)
        #expect(await store.loadAll().problem != nil)
        await #expect(throws: SmartDocError.libraryUnavailable) { try await store.importFolder(source) }
        #expect(try Data(contentsOf: blocker) == Data("file co san".utf8), "Không xóa thứ mình không tạo")

        try FileManager.default.removeItem(at: blocker)
        #expect(await store.loadAll().problem == nil)
        #expect(try await store.importFolder(source).filesAdded == 1)
    }

    @Test func aDanglingLinkAtTheLibraryPathIsRefused() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        try FileManager.default.createSymbolicLink(at: root.appendingPathComponent("Imported"), withDestinationURL: root.appendingPathComponent("khong-co"))
        #expect(await library(root).loadAll().problem != nil)
        #expect(!FileManager.default.fileExists(atPath: root.appendingPathComponent("khong-co").path))
    }

    // MARK: Nguồn không phải file thường

    @Test func namedPipesAreNotSelected() throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        try writePDF(source.appendingPathComponent("lo"), "AB 123456-GCN.pdf")
        #expect(mkfifo(source.appendingPathComponent("lo/fifo.pdf").path, 0o600) == 0)
        #expect(mkfifo(source.appendingPathComponent("fifo.zip").path, 0o600) == 0)
        #expect(mkfifo(source.appendingPathComponent("fifo.pdf").path, 0o600) == 0)
        let plan = try ImportScanner.plan(folder: source)
        #expect(plan.sources.count == 1)
        #expect(plan.sources[0].files.map(\.lastPathComponent) == ["AB 123456-GCN.pdf"])
        #expect(plan.skippedFiles == 3)
    }

    /// Nguồn bị thay bằng FIFO sau khi đã quét: phải bỏ qua, không được treo.
    @Test func aSourceReplacedByAPipeDoesNotHang() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        let lot = source.appendingPathComponent("lo")
        try writePDF(lot, "AB 111111-GCN.pdf")
        let later = try writePDF(lot, "AB 222222-GCN.pdf")
        let zip = source.appendingPathComponent("lo-khac.zip")
        try ZipWriter.write(files: [later], to: zip)
        let store = library(root)
        await store.setFaultInjector { point in
            guard point == "stage", FileManager.default.fileExists(atPath: zip.path), !FileManager.default.fileExists(atPath: zip.path + ".xong") else { return }
            try Data().write(to: URL(fileURLWithPath: zip.path + ".xong"))
            try FileManager.default.removeItem(at: later)
            try FileManager.default.removeItem(at: zip)
            guard mkfifo(later.path, 0o600) == 0, mkfifo(zip.path, 0o600) == 0 else { throw Boom() }
        }
        let report = try await store.importFolder(source)
        #expect(report.filesAdded == 1)
        #expect(report.unreadable == 1)
        #expect(report.skippedZips == 1)
        #expect(report.failure == nil)
    }

    /// ZIP đọc từ bản chép: nguồn mất sau khi chép, như rút ổ giữa chừng, vẫn nhập đủ.
    @Test func aZipIsReadFromItsCopy() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = root.appendingPathComponent("nguon")
        let file = try writePDF(root.appendingPathComponent("ngoai"), "AB 123456-GCN.pdf")
        try FileManager.default.createDirectory(at: source, withIntermediateDirectories: true)
        let zip = source.appendingPathComponent("lo.zip")
        try ZipWriter.write(files: [file], to: zip)
        let store = library(root)
        await store.setFaultInjector { if $0 == "stageZip" { try FileManager.default.removeItem(at: zip) } }
        let report = try await store.importFolder(source)
        #expect(report.filesAdded == 1)
        #expect(report.skippedZips == 0)
    }

    @Test func progressReachesTheEnd() async throws {
        let root = try tempDir()
        defer { try? FileManager.default.removeItem(at: root) }
        let source = try sampleTree(root)
        final class Box: @unchecked Sendable { let lock = NSLock(); var values: [Double] = [] }
        let box = Box()
        let store = library(root)
        _ = try await store.importFolder(source) { value in
            box.lock.lock()
            box.values.append(value)
            box.lock.unlock()
        }
        #expect(box.values == box.values.sorted())
        #expect(box.values.last == 1)
    }
}
