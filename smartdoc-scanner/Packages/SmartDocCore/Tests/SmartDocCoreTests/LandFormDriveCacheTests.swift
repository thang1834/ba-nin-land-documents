import CoreGraphics
import CryptoKit
import Foundation
import Testing
@testable import SmartDocCore

/// PDF lô đơn dành cho Drive (`BatchExporter.formUploadFiles`): cây `<ngày>/<thôn>_DKDD/<mã>/` và giữ nguyên byte của đơn
/// chưa đổi. Dữ liệu hư cấu.
@Suite struct LandFormDriveCacheTests {
    private struct Lot {
        let store: BatchStore
        let id: UUID

        func batch() async throws -> Batch { try await store.batch(id) }

        @discardableResult
        func add(_ record: LandFormRecord, scanned: Int = 0, cards: Int = 0, signed: Bool = false) async throws -> UUID {
            let (_, caseID) = try await store.addFormCase(batchID: id, form: record)
            if scanned > 0 { try await scan(caseID, .gcn, count: scanned) }
            if cards > 0 { try await scan(caseID, .gt, count: cards) }
            if signed { _ = try await store.setSignature(batchID: id, caseID: caseID, png: LandFormLot.signature()) }
            return caseID
        }

        func scan(_ caseID: UUID, _ kind: DocumentKind, count: Int, gray: CGFloat = 0.9) async throws {
            let pages = (0..<count).map { _ in
                kind == .gt ? LandFormLot.page(width: 506, height: 319, gray: 0.8) : LandFormLot.page(width: 600, height: 800, gray: gray)
            }
            _ = try await store.addPages(batchID: id, caseID: caseID, kind: kind, images: pages)
        }

        func files() async throws -> [DriveTreeFile] {
            try await BatchExporter.formUploadFiles(batch: try await batch(), store: store)
        }

        func cache() async -> URL {
            await store.driveCacheDir(batchID: id).appendingPathComponent("forms", isDirectory: true)
        }
    }

    private func lot(name: String = "11.11.26", kind: BatchKind? = .landForm) async throws -> Lot {
        let root = try LandFormLot.tempDir()
        let store = try BatchStore(root: root.appendingPathComponent("store"))
        let batch = try await store.createBatch(name: name, kind: kind)
        return Lot(store: store, id: batch.id)
    }

    private static func sha(_ url: URL) throws -> String {
        SHA256.hash(data: try Data(contentsOf: url)).map { String(format: "%02x", $0) }.joined()
    }

    /// SHA theo đường dẫn `<thư mục…>/<tên file>`, đọc ngay vì lượt sau thay chỗ các file này.
    private static func hashes(_ files: [DriveTreeFile]) throws -> [String: String] {
        var out: [String: String] = [:]
        for item in files {
            out[(item.folders + [item.file.lastPathComponent]).joined(separator: "/").precomposedStringWithCanonicalMapping] = try sha(item.file)
        }
        return out
    }

    private static func opens(_ url: URL) -> Bool {
        guard let document = CGPDFDocument(url as CFURL) else { return false }
        return document.numberOfPages > 0
    }

    private static func key(_ code: String, _ kind: String, hamlet: String = "Đồng Mẫu") -> String {
        "11/11/\(hamlet)_DKDD/\(code)/\(code)_\(kind).pdf".precomposedStringWithCanonicalMapping
    }

    /// PDF ghi kèm giờ tạo theo giây: đợi qua một giây để bản dựng lại chắc chắn khác byte nếu không dùng lại file cũ.
    private static func nextSecond() async throws { try await Task.sleep(for: .milliseconds(1100)) }

    // MARK: Bản đã xuất

    /// Người dùng có thể đã tự chép bản xuất lên Drive: lô chưa đổi từ lúc xuất thì file gửi đi đúng byte của bản xuất,
    /// Drive báo "đã có" thay vì trùng tên khác nội dung. Lô đổi sau khi xuất thì không lấy bản xuất nữa.
    @Test func anUnchangedExportedLotSendsTheExportedBytes() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(number: "10"), cards: 2, signed: true)
        try await lot.add(LandFormLot.record(number: "11"), scanned: 2)
        let exports = try LandFormLot.tempDir().appendingPathComponent("Đơn đăng ký", isDirectory: true)
        let batch = try await lot.batch()
        let result = try await BatchExporter.export(batch: batch, store: lot.store, destination: exports)
        _ = try await lot.store.markExported(lot.id, revision: batch.revision)
        try await Self.nextSecond()

        let sent = try await BatchExporter.formUploadFiles(batch: try await lot.batch(), store: lot.store, exportsTo: exports)
        #expect(sent.count == 3)
        for item in sent {
            let exported = result.folder.appendingPathComponent(item.folders[1].replacingOccurrences(of: "_DKDD", with: ""))
                .appendingPathComponent(item.folders[2]).appendingPathComponent(item.file.lastPathComponent)
            let same = try Self.sha(exported) == Self.sha(item.file)
            #expect(same, "\(item.file.lastPathComponent) phải đúng byte bản xuất")
        }

        // Sửa một đơn sau khi xuất: lô đổi, xóa bộ nhớ đệm để chắc không còn đường nào khác ra byte cũ.
        let first = try #require(try await lot.batch().cases.first { $0.form?.code?.hasSuffix("_10") == true })
        var changed = try #require(first.form)
        changed.form.phone = "0911111111"
        _ = try await lot.store.setForm(batchID: lot.id, caseID: first.id, form: changed)
        try FileManager.default.removeItem(at: await lot.cache())
        try await Self.nextSecond()
        let again = try await BatchExporter.formUploadFiles(batch: try await lot.batch(), store: lot.store, exportsTo: exports)
        let scanned = try #require(again.first { $0.file.lastPathComponent.hasSuffix("_11_GCN.pdf") })
        let exportedScan = result.folder.appendingPathComponent("Đồng Mẫu").appendingPathComponent(scanned.folders[2])
            .appendingPathComponent(scanned.file.lastPathComponent)
        let reused = try Self.sha(exportedScan) == Self.sha(scanned.file)
        #expect(!reused, "Lô đã đổi từ lúc xuất: không lấy bản xuất")
    }

    // MARK: Cây thư mục và giữ byte

    @Test func unchangedLotGivesTheSameBytesUnderDayHamletAndCode() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(number: "10"), cards: 2, signed: true)
        try await lot.add(LandFormLot.record(number: "11"), scanned: 2)
        try await lot.add(LandFormLot.record(number: "12a", hamlet: "An Mẫu"))

        let first = try await lot.files()
        let firstHashes = try Self.hashes(first)
        #expect(first.map(\.folders) == [
            ["11/11", "Đồng Mẫu_DKDD", "CHUACOGIAY_09876_7_10"],
            ["11/11", "Đồng Mẫu_DKDD", "CHUACOGIAY_09876_7_10"],
            ["11/11", "Đồng Mẫu_DKDD", "CHUACOGIAY_09876_7_11"],
            ["11/11", "An Mẫu_DKDD", "CHUACOGIAY_09876_7_12a"],
        ].map { $0.map(\.precomposedStringWithCanonicalMapping) })
        #expect(first.map(\.file.lastPathComponent) == [
            "CHUACOGIAY_09876_7_10_GCN.pdf", "CHUACOGIAY_09876_7_10_GT.pdf",
            "CHUACOGIAY_09876_7_11_GCN.pdf", "CHUACOGIAY_09876_7_12a_GCN.pdf",
        ])
        // File nằm trong bộ đệm của lô, không ở thư mục xuất.
        let current = await lot.cache().appendingPathComponent("current").resolvingSymlinksInPath().path
        for item in first {
            #expect(item.file.resolvingSymlinksInPath().path.hasPrefix(current + "/"))
            #expect(Self.opens(item.file))
        }

        try await Self.nextSecond()
        let second = try await lot.files()
        #expect(second == first)
        #expect(try Self.hashes(second) == firstHashes)
        // Không sót thư mục tạm.
        let cache = await lot.cache()
        #expect(try FileManager.default.contentsOfDirectory(atPath: cache.path) == ["current"])
    }

    @Test func editingOneFormKeepsTheOtherFormsBytes() async throws {
        let lot = try await lot()
        let edited = try await lot.add(LandFormLot.record(number: "10"), signed: true)
        try await lot.add(LandFormLot.record(number: "11"), signed: true)
        let scanned = try await lot.add(LandFormLot.record(number: "12"), scanned: 1)
        let before = try Self.hashes(try await lot.files())
        let revision = try await lot.batch().revision

        // Sửa một ô đã gõ của đơn 10: lô đổi revision.
        let cases = try await lot.batch().cases
        var form = try #require(cases.first(where: { $0.id == edited })?.form)
        form.form.phone = "0911111111"
        _ = try await lot.store.setForm(batchID: lot.id, caseID: edited, form: form)
        let bumped = try await lot.batch().revision
        #expect(bumped > revision)

        try await Self.nextSecond()
        let after = try await lot.files()
        let hashes = try Self.hashes(after)
        #expect(hashes.keys.sorted() == before.keys.sorted())
        #expect(hashes[Self.key("CHUACOGIAY_09876_7_10", "GCN")] != before[Self.key("CHUACOGIAY_09876_7_10", "GCN")])
        #expect(hashes[Self.key("CHUACOGIAY_09876_7_11", "GCN")] == before[Self.key("CHUACOGIAY_09876_7_11", "GCN")])
        #expect(hashes[Self.key("CHUACOGIAY_09876_7_12", "GCN")] == before[Self.key("CHUACOGIAY_09876_7_12", "GCN")])
        for item in after { #expect(Self.opens(item.file)) }

        // Thêm trang: đơn quét có thêm trang thì dựng lại; thẻ mới của đơn 11 là file mới, tờ đơn 11 giữ nguyên.
        try await lot.scan(scanned, .gcn, count: 1, gray: 0.7)
        let latest = try await lot.batch().cases
        let cardCase = try #require(latest.first(where: { $0.form?.code == "CHUACOGIAY_09876_7_11" })?.id)
        try await lot.scan(cardCase, .gt, count: 2)
        try await Self.nextSecond()
        let grown = try Self.hashes(try await lot.files())
        #expect(grown.count == before.count + 1)
        #expect(grown[Self.key("CHUACOGIAY_09876_7_11", "GT")] != nil)
        #expect(grown[Self.key("CHUACOGIAY_09876_7_11", "GCN")] == before[Self.key("CHUACOGIAY_09876_7_11", "GCN")])
        #expect(grown[Self.key("CHUACOGIAY_09876_7_12", "GCN")] != before[Self.key("CHUACOGIAY_09876_7_12", "GCN")])
        #expect(grown[Self.key("CHUACOGIAY_09876_7_10", "GCN")] == hashes[Self.key("CHUACOGIAY_09876_7_10", "GCN")])
    }

    /// Đối chứng: dựng lại cùng đơn sau một giây ra byte khác, nên "giống byte" ở các test trên là nhờ dùng lại file.
    @Test func renderingAgainChangesTheBytes() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(number: "10"), signed: true)
        try await lot.add(LandFormLot.record(number: "11"), scanned: 1)
        let batch = try await lot.batch()
        let dir = try LandFormLot.tempDir()
        for job in try LandFormExport.jobs(batch) {
            let a = dir.appendingPathComponent("a-" + job.name)
            let b = dir.appendingPathComponent("b-" + job.name)
            try await LandFormExport.write(job, batch: batch, store: lot.store, to: a)
            try await Self.nextSecond()
            try await LandFormExport.write(job, batch: batch, store: lot.store, to: b)
            #expect(try Self.sha(a) != Self.sha(b), "\(job.name)")
        }
    }

    // MARK: Bộ đệm hỏng

    @Test func aTamperedCachedFileIsRenderedAgain() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(number: "10"), signed: true)
        try await lot.add(LandFormLot.record(number: "11"), scanned: 1)
        try await lot.add(LandFormLot.record(number: "12"))
        let first = try await lot.files()
        let before = try Self.hashes(first)
        let byName = Dictionary(uniqueKeysWithValues: first.map { ($0.file.lastPathComponent, $0.file) })

        // Đơn 10: cùng cỡ, khác byte. Đơn 11: thay bằng một PDF hợp lệ khác (của đơn 12). Đơn 12: giữ nguyên.
        let composed = try #require(byName["CHUACOGIAY_09876_7_10_GCN.pdf"])
        let size = try Data(contentsOf: composed).count
        try Data(repeating: 0x41, count: size).write(to: composed)
        let tamperedComposed = try Self.sha(composed)
        let scanned = try #require(byName["CHUACOGIAY_09876_7_11_GCN.pdf"])
        let other = try #require(byName["CHUACOGIAY_09876_7_12_GCN.pdf"])
        try FileManager.default.removeItem(at: scanned)
        try FileManager.default.copyItem(at: other, to: scanned)

        try await Self.nextSecond()
        let again = try await lot.files()
        let hashes = try Self.hashes(again)
        #expect(hashes[Self.key("CHUACOGIAY_09876_7_10", "GCN")] != tamperedComposed)
        #expect(hashes[Self.key("CHUACOGIAY_09876_7_11", "GCN")] != before[Self.key("CHUACOGIAY_09876_7_12", "GCN")])
        #expect(hashes[Self.key("CHUACOGIAY_09876_7_12", "GCN")] == before[Self.key("CHUACOGIAY_09876_7_12", "GCN")])
        for item in again { #expect(Self.opens(item.file), "\(item.file.lastPathComponent) phải mở được") }
        // Bản dựng lại được ghi vào mục lục: lượt sau dùng lại nó.
        try await Self.nextSecond()
        let third = try Self.hashes(try await lot.files())
        #expect(third == hashes)
    }

    @Test func aSymlinkOrABrokenIndexIsNeverReused() async throws {
        let lot = try await lot()
        try await lot.add(LandFormLot.record(number: "10"), signed: true)
        try await lot.add(LandFormLot.record(number: "11"))
        let first = try await lot.files()
        let target = try #require(first.first { $0.file.lastPathComponent == "CHUACOGIAY_09876_7_10_GCN.pdf" }).file
        let outside = try LandFormLot.tempDir().appendingPathComponent("ngoai.pdf")
        try FileManager.default.copyItem(at: target, to: outside)
        try FileManager.default.removeItem(at: target)
        try FileManager.default.createSymbolicLink(at: target, withDestinationURL: outside)

        let again = try await lot.files()
        for item in again {
            let values = try item.file.resourceValues(forKeys: [.isSymbolicLinkKey, .isRegularFileKey])
            #expect(values.isSymbolicLink != true && values.isRegularFile == true)
            #expect(Self.opens(item.file))
        }

        // Mục lục hỏng: dựng lại cả lô, vẫn ra đủ file.
        let index = await lot.cache().appendingPathComponent("current/index.json")
        try Data("{".utf8).write(to: index)
        let rebuilt = try await lot.files()
        #expect(rebuilt.count == 2)
        for item in rebuilt { #expect(Self.opens(item.file)) }
    }

    // MARK: Lô không phải lô đơn

    @Test func aScanLotIsRefused() async throws {
        let lot = try await lot(kind: nil)
        let batch = try await lot.batch()
        #expect(!batch.isLandForm)
        await #expect(throws: SmartDocError.exportBlocked("Lô 11.11.26 không phải lô đơn.")) {
            _ = try await BatchExporter.formUploadFiles(batch: batch, store: lot.store)
        }
        let cache = await lot.cache()
        #expect(!FileManager.default.fileExists(atPath: cache.path))
    }
}
