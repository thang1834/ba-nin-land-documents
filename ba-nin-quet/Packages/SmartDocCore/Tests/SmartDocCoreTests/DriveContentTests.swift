import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

// Dấu nội dung PDF lô quét (`DriveContent`): Mac và iPhone dựng PDF riêng nên MD5 khác, dấu giúp máy tải sau nhận ra
// bản máy kia đã tải. FakeDrive trong bộ nhớ, ảnh tổng hợp: không mạng thật, không dữ liệu thật.

@Suite(.serialized) struct DriveContentTests {
    private let hamlet = ["15/11", "Tam Kiệu"]

    private func jpeg(_ shade: CGFloat = 0.8) throws -> Data {
        let c = try #require(CGContext(data: nil, width: 300, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.9, green: shade, blue: 0.7, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 300, height: 200))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    private func client() -> DriveClient {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeProtocol.self]
        return DriveClient(session: URLSession(configuration: config), token: { _ in "good" }, maxAttempts: 3, sleeper: { _ in })
    }

    private func drive() -> (FakeDrive, String) {
        let server = FakeDrive()
        FakeProtocol.server = server
        return (server, server.add(name: "Gốc", parent: "ROOT", isFolder: true))
    }

    private func uploader(_ root: String, _ dir: URL) -> DriveUploader {
        DriveUploader(client: client(), rootFolderID: root, journalURL: dir.appendingPathComponent("journal-\(UUID().uuidString).json"),
                      sleeper: { _ in })
    }

    /// Một "máy": kho lô với một hồ sơ có tên, GCN hai trang, GT hai trang.
    private func device() async throws -> (BatchStore, Batch, URL, UUID) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-content-\(UUID().uuidString)")
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let batch = try await store.createBatch(name: "15.11.26_TamKieu")
        let gcn = PagePayload(jpeg: try jpeg(0.8), width: 300, height: 200)
        let gt = PagePayload(jpeg: try jpeg(0.5), width: 300, height: 200)
        let caseID = try await store.commit(pages: [gcn, gcn], to: .newCase(batchID: batch.id)).caseID
        _ = try await store.commit(pages: [gt, gt], to: .gt(batchID: batch.id, caseID: caseID))
        let named = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("AB 123456"), status: .confirmed)
        return (store, named, root, caseID)
    }

    /// Máy thứ hai có đúng các trang của máy thứ nhất (đồng bộ chép nguyên file trang, giữ tên) nhưng tự dựng PDF.
    private func otherDevice(copying root: URL, batchID: UUID) async throws -> (BatchStore, Batch, URL) {
        let copy = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-content-\(UUID().uuidString)")
        try FileManager.default.copyItem(at: root, to: copy)
        let store = try BatchStore(root: copy.appendingPathComponent("Batches"))
        try? FileManager.default.removeItem(at: await store.driveCacheDir(batchID: batchID))
        let batch = try #require(await store.loadAll().batches.first { $0.id == batchID })
        return (store, batch, copy)
    }

    private func tree(_ batch: Batch, _ store: BatchStore) async throws -> [DriveTreeFile] {
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        return await DriveContent.tree(files, folders: hamlet, batch: batch, store: store)
    }

    // MARK: Hai máy

    @Test func whatTheOtherDeviceUploadedIsAlreadyThereAndNothingIsSentAgain() async throws {
        let (s, root) = drive()
        let (macStore, macBatch, macRoot, _) = try await device()
        defer { try? FileManager.default.removeItem(at: macRoot) }
        let macTree = try await tree(macBatch, macStore)
        #expect(macTree.allSatisfy { $0.contentKey != nil })
        let first = try await uploader(root, macRoot).uploadTree(files: macTree) { _ in }
        #expect(first.uploaded == 2 && first.isComplete)
        let stored = s.items.values.filter { !$0.isFolder }
        #expect(stored.count == 2)
        #expect(stored.allSatisfy { $0.properties?[DriveContent.propertyKey]?.count == 64 })

        try await Task.sleep(for: .seconds(1.1))
        let (phoneStore, phoneBatch, phoneRoot) = try await otherDevice(copying: macRoot, batchID: macBatch.id)
        defer { try? FileManager.default.removeItem(at: phoneRoot) }
        let phoneTree = try await tree(phoneBatch, phoneStore)
        // Cùng trang mà PDF dựng lại khác byte: chỉ so MD5 thì là "cùng tên khác nội dung".
        #expect(try phoneTree.map { try DriveUploader.md5(of: $0.file) } != macTree.map { try DriveUploader.md5(of: $0.file) })
        #expect(phoneTree.map(\.contentKey) == macTree.map(\.contentKey))

        let started = s.uploadsStarted.count
        let second = try await uploader(root, phoneRoot).uploadTree(files: phoneTree) { _ in }
        #expect(second.alreadyThere == 2 && second.isComplete)
        #expect(s.uploadsStarted.count == started)
        #expect(s.items.values.filter { !$0.isFolder }.count == 2)
    }

    @Test func aPageChangedOnTheOtherDeviceIsAConflictAndTheRestIsAlreadyThere() async throws {
        let (s, root) = drive()
        let (macStore, macBatch, macRoot, caseID) = try await device()
        defer { try? FileManager.default.removeItem(at: macRoot) }
        _ = try await uploader(root, macRoot).uploadTree(files: try await tree(macBatch, macStore)) { _ in }

        let (phoneStore, phoneBatch, phoneRoot) = try await otherDevice(copying: macRoot, batchID: macBatch.id)
        defer { try? FileManager.default.removeItem(at: phoneRoot) }
        let page = try #require(phoneBatch.cases.first?.gcnPages.first)
        let rotated = try await phoneStore.rotatePage(batchID: phoneBatch.id, caseID: caseID, kind: .gcn, pageID: page.id)
        let before = s.items.values.filter { !$0.isFolder }.map(\.data)

        let report = try await uploader(root, phoneRoot).uploadTree(files: try await tree(rotated, phoneStore)) { _ in }
        let prefix = "15/11/Tam Kiệu/".precomposedStringWithCanonicalMapping
        #expect(report.outcomes[prefix + "AB 123456-GCN.pdf"] == .conflict)
        #expect(report.outcomes[prefix + "AB 123456-GT.pdf"] == .alreadyThere)
        // Không ghi đè, không thêm bản thứ hai.
        #expect(s.items.values.filter { !$0.isFolder }.map(\.data).sorted { $0.count < $1.count } == before.sorted { $0.count < $1.count })
    }

    @Test func aFileWithoutAKeyStillComparesByMD5() async throws {
        let (s, root) = drive()
        let dir = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-content-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        defer { try? FileManager.default.removeItem(at: dir) }
        let day = s.add(name: "15/11", parent: root, isFolder: true)
        let folder = s.add(name: "Tam Kiệu", parent: day, isFolder: true)
        // Bản cũ trên Drive, tải từ bản app chưa ghi dấu.
        _ = s.add(name: "AB 123456-GCN.pdf", parent: folder, isFolder: false, data: Data("ban cu".utf8))
        let same = dir.appendingPathComponent("AB 123456-GT.pdf")
        try Data("giong het".utf8).write(to: same)
        _ = s.add(name: "AB 123456-GT.pdf", parent: folder, isFolder: false, data: Data("giong het".utf8))
        let gcn = dir.appendingPathComponent("AB 123456-GCN.pdf")
        try Data("ban moi".utf8).write(to: gcn)

        let report = try await uploader(root, dir).uploadTree(files: [
            DriveTreeFile(folders: hamlet, file: gcn, contentKey: String(repeating: "a", count: 64)),
            DriveTreeFile(folders: hamlet, file: same, contentKey: String(repeating: "b", count: 64)),
        ]) { _ in }
        #expect(report.conflicts == 1 && report.alreadyThere == 1)
        #expect(s.uploadsStarted.isEmpty)
    }

    @Test func aDifferentKeyOnTheSameNameIsAConflict() async throws {
        let item = try JSONDecoder().decode(DriveItem.self, from: Data("""
            {"id":"x","name":"AB 123456-GCN.pdf","md5Checksum":"00","properties":{"\(DriveContent.propertyKey)":"khac"}}
            """.utf8))
        #expect(!DriveUploader.isSame(item, md5: "11", contentKey: "dau"))
        #expect(DriveUploader.isSame(item, md5: "11", contentKey: "khac"))
        #expect(DriveUploader.isSame(item, md5: "00", contentKey: nil))
        #expect(!DriveUploader.isSame(item, md5: "11", contentKey: nil))
    }

    // MARK: Cách tính dấu

    @Test func theKeyFollowsWhatShapesThePDF() {
        let a = PageRecord(file: "A.jpg", width: 300, height: 200)
        let b = PageRecord(file: "B.jpg", width: 300, height: 200)
        func key(_ pages: [(PageRecord, Int64)], _ kind: DocumentKind = .gcn, layout: Int = 4) -> String {
            DriveContent.key(kind: kind, pages: pages.map { DriveContent.PageInput(page: $0.0, fileSize: $0.1) }, layout: layout)
        }
        let base = key([(a, 10), (b, 20)])
        #expect(base == key([(a, 10), (b, 20)]))
        #expect(base.count == 64)
        #expect(base != key([(b, 20), (a, 10)]), "thứ tự trang")
        #expect(base != key([(a, 10)]), "số trang")
        #expect(base != key([(a, 11), (b, 20)]), "cỡ file trang")
        #expect(base != key([(a, 10), (b, 20)], .gt), "loại giấy")
        #expect(base != key([(a, 10), (b, 20)], layout: 5), "khổ trang")
        var turned = a
        turned.rotation = 90
        #expect(base != key([(turned, 10), (b, 20)]), "xoay")
        var enhanced = a
        enhanced.enhancement = .color1
        #expect(base != key([(enhanced, 10), (b, 20)]), "làm rõ")
        var full = a
        full.keepsFullPage = true
        #expect(base != key([(full, 10), (b, 20)]), "giữ cả trang")
        // Đường dẫn trên mỗi máy khác nhau: chỉ tên file trang tính.
        #expect(base == key([(PageRecord(id: a.id, file: "pages/A.jpg", width: 300, height: 200), 10), (b, 20)]))
        #expect((DriveContent.propertyKey + base).utf8.count <= 124)
    }

    @Test func keysCoverEveryPDFOfTheLotByFileName() async throws {
        let (store, batch, root, _) = try await device()
        defer { try? FileManager.default.removeItem(at: root) }
        let keys = await DriveContent.keys(batch: batch, store: store)
        #expect(Set(keys.keys) == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        #expect(keys["AB 123456-GCN.pdf"] != keys["AB 123456-GT.pdf"])
    }
}
