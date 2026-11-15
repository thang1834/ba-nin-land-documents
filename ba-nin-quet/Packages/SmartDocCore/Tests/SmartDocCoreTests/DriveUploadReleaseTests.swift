import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

// PDF dành cho Drive chỉ giữ tới khi gửi xong: gửi đủ thì xóa, giữ lại MD5 để lần gửi lại vẫn so trùng được.
// Dùng FakeDrive trong bộ nhớ: không mạng thật, không dữ liệu thật.

@Suite(.serialized) struct DriveUploadReleaseTests {
    private func jpeg() throws -> Data {
        let c = try #require(CGContext(data: nil, width: 300, height: 200, bitsPerComponent: 8, bytesPerRow: 0,
                                       space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue))
        c.setFillColor(red: 0.9, green: 0.8, blue: 0.7, alpha: 1)
        c.fill(CGRect(x: 0, y: 0, width: 300, height: 200))
        let data = NSMutableData()
        let out = try #require(CGImageDestinationCreateWithData(data, UTType.jpeg.identifier as CFString, 1, nil))
        CGImageDestinationAddImage(out, try #require(c.makeImage()), nil)
        #expect(CGImageDestinationFinalize(out))
        return data as Data
    }

    /// Lô có tên, GCN và GT.
    private func context() async throws -> (BatchStore, Batch, URL, UUID) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-release-\(UUID().uuidString)")
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let batch = try await store.createBatch(name: "6.11.26am")
        let page = PagePayload(jpeg: try jpeg(), width: 300, height: 200)
        let caseID = try await store.commit(pages: [page, page], to: .newCase(batchID: batch.id)).caseID
        _ = try await store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: caseID))
        let named = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("AB 123456"), status: .confirmed)
        return (store, named, root, caseID)
    }

    private func uploader(_ root: String, _ dir: URL) -> DriveUploader {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeProtocol.self]
        let client = DriveClient(session: URLSession(configuration: config), token: { _ in "good" }, maxAttempts: 3, sleeper: { _ in })
        return DriveUploader(client: client, rootFolderID: root, journalURL: dir.appendingPathComponent("journal.json"), sleeper: { _ in })
    }

    private func drive() -> (FakeDrive, String) {
        let server = FakeDrive()
        FakeProtocol.server = server
        return (server, server.add(name: "Gốc", parent: "ROOT", isFolder: true))
    }

    private func names(_ folder: URL) -> [String] {
        ((try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []).sorted()
    }

    private func tree(_ files: [URL], sent: [String: Set<String>] = [:]) -> [DriveTreeFile] {
        files.map { DriveTreeFile(folders: ["6/11", "An Đức"], file: $0, sent: sent[$0.lastPathComponent] ?? []) }
    }

    @Test func aFullyUploadedLotDropsItsFilesAndKeepsTheirChecksums() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let sent = try files.map { try DriveUploader.md5(of: $0) }
        #expect(await BatchExporter.sentUploadChecksums(batch: batch, store: store).isEmpty, "Chưa gửi xong thì chưa có sổ")

        await BatchExporter.releaseUploadFiles(batchID: batch.id, revision: batch.revision, store: store)

        let cache = await store.driveCacheDir(batchID: batch.id)
        #expect(names(cache) == ["sent.json"], "PDF đã gửi không còn trên máy")
        let known = await BatchExporter.sentUploadChecksums(batch: batch, store: store)
        #expect(known == ["AB 123456-GCN.pdf": [sent[0]], "AB 123456-GT.pdf": [sent[1]]])
    }

    /// Bấm gửi lại sau khi PDF đã xóa: dựng lại ra byte khác, nhưng bản trên Drive vẫn là "đã có", không phải trùng tên.
    @Test func sendingAgainAfterTheReleaseStillMatchesTheCopyOnDrive() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let (server, folder) = drive()
        let first = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let report = try await uploader(folder, root).uploadTree(files: tree(first)) { _ in }
        #expect(report.uploaded == 2 && report.isComplete)
        let before = try first.map { try DriveUploader.md5(of: $0) }
        await BatchExporter.releaseUploadFiles(batchID: batch.id, revision: batch.revision, store: store)

        try await Task.sleep(for: .seconds(1.1))
        let rebuilt = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(try rebuilt.map { try DriveUploader.md5(of: $0) } != before, "Dựng lại ra byte khác")
        let started = server.uploadsStarted.count

        // Không có sổ MD5 thì Drive thấy trùng tên khác nội dung.
        let blind = try await uploader(folder, root).uploadTree(files: tree(rebuilt)) { _ in }
        #expect(blind.conflicts == 2)

        let known = await BatchExporter.sentUploadChecksums(batch: batch, store: store)
        let again = try await uploader(folder, root).uploadTree(files: tree(rebuilt, sent: known)) { _ in }
        #expect(again.alreadyThere == 2 && again.isComplete)
        #expect(server.uploadsStarted.count == started, "Không tải lại file nào")

        // Gửi lại xong lại xóa: sổ giữ MD5 của cả hai lần dựng.
        await BatchExporter.releaseUploadFiles(batchID: batch.id, revision: batch.revision, store: store)
        let both = await BatchExporter.sentUploadChecksums(batch: batch, store: store)
        #expect(both.values.allSatisfy { $0.count == 2 })
        #expect(names(await store.driveCacheDir(batchID: batch.id)) == ["sent.json"])
    }

    /// File thật sự khác trên Drive vẫn là trùng tên: sổ chỉ nhận đúng MD5 đã gửi.
    @Test func aDifferentFileOnDriveIsStillAConflict() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let (server, folder) = drive()
        let first = try await BatchExporter.uploadFiles(batch: batch, store: store)
        await BatchExporter.releaseUploadFiles(batchID: batch.id, revision: batch.revision, store: store)
        let day = server.add(name: "6/11", parent: folder, isFolder: true)
        let hamlet = server.add(name: "An Đức", parent: day, isFolder: true)
        _ = server.add(name: first[0].lastPathComponent, parent: hamlet, isFolder: false, data: Data("cua nguoi khac".utf8))

        let rebuilt = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let known = await BatchExporter.sentUploadChecksums(batch: batch, store: store)
        let report = try await uploader(folder, root).uploadTree(files: tree(rebuilt, sent: known)) { _ in }
        #expect(report.conflicts == 1 && report.uploaded == 1)
    }

    @Test func aChangedLotForgetsTheOldChecksums() async throws {
        let (store, batch, root, caseID) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        _ = try await BatchExporter.uploadFiles(batch: batch, store: store)
        await BatchExporter.releaseUploadFiles(batchID: batch.id, revision: batch.revision, store: store)

        let renamed = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("CD 654321"), status: .confirmed)
        #expect(await BatchExporter.sentUploadChecksums(batch: renamed, store: store).isEmpty)
        _ = try await BatchExporter.uploadFiles(batch: renamed, store: store)
        let cache = await store.driveCacheDir(batchID: batch.id)
        #expect(names(cache) == ["r\(renamed.revision)-l\(PaperFit.layoutVersion)"], "Sổ của bản cũ đi cùng PDF của bản cũ")
    }

    @Test func releasingAnotherRevisionTouchesNothing() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        await BatchExporter.releaseUploadFiles(batchID: batch.id, revision: batch.revision - 1, store: store)
        #expect(files.allSatisfy { FileManager.default.fileExists(atPath: $0.path) })
        #expect(await BatchExporter.sentUploadChecksums(batch: batch, store: store).isEmpty)
    }

    /// PDF bị sửa sau khi dựng không phải bản đã gửi: không ghi MD5 của nó.
    @Test func aFileThatNoLongerMatchesItsManifestIsNotRecorded() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        try Data("khac".utf8).write(to: files[0])
        await BatchExporter.releaseUploadFiles(batchID: batch.id, revision: batch.revision, store: store)
        let known = await BatchExporter.sentUploadChecksums(batch: batch, store: store)
        #expect(known.keys.sorted() == ["AB 123456-GT.pdf"])
    }

    // MARK: Dọn lúc mở app

    @Test func openingTheAppReleasesLotsAlreadyOnDrive() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let sent = try files.map { try DriveUploader.md5(of: $0) }
        let uploaded = try await store.markUploaded(batch.id, revision: batch.revision, layout: PaperFit.layoutVersion)

        await BatchExporter.trimUploadFiles([uploaded], store: store)

        #expect(names(await store.driveCacheDir(batchID: batch.id)) == ["sent.json"])
        let known = await BatchExporter.sentUploadChecksums(batch: uploaded, store: store)
        #expect(known == ["AB 123456-GCN.pdf": [sent[0]], "AB 123456-GT.pdf": [sent[1]]])
    }

    /// Dựng rồi mà chưa gửi xong (mất mạng, còn file trùng tên): giữ đúng các byte đó để gửi tiếp.
    @Test func openingTheAppKeepsFilesThatAreNotYetOnDrive() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        await BatchExporter.trimUploadFiles([batch], store: store)
        #expect(files.allSatisfy { FileManager.default.fileExists(atPath: $0.path) })

        // Gửi theo cách dựng cũ không phải bản này.
        let old = try await store.markUploaded(batch.id, revision: batch.revision, layout: PaperFit.layoutVersion - 1)
        await BatchExporter.trimUploadFiles([old], store: store)
        #expect(files.allSatisfy { FileManager.default.fileExists(atPath: $0.path) })
        let unknown = try await store.markUploaded(batch.id, revision: batch.revision)
        await BatchExporter.trimUploadFiles([unknown], store: store)
        #expect(files.allSatisfy { FileManager.default.fileExists(atPath: $0.path) })
    }

    /// Lô đã sửa sau lần gửi: PDF của bản cũ không lượt gửi nào dùng lại được.
    @Test func openingTheAppDropsFilesOfAnOlderRevision() async throws {
        let (store, batch, root, caseID) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        _ = try await store.markUploaded(batch.id, revision: batch.revision, layout: PaperFit.layoutVersion)
        let renamed = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("CD 654321"), status: .confirmed)

        await BatchExporter.trimUploadFiles([renamed], store: store)

        #expect(files.allSatisfy { !FileManager.default.fileExists(atPath: $0.path) })
        #expect(names(await store.driveCacheDir(batchID: batch.id)).isEmpty)
    }

    /// Một lượt dựng có thể đang chạy: thư mục tạm của nó không bị dọn.
    @Test func openingTheAppLeavesARenderInProgressAlone() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let cache = await store.driveCacheDir(batchID: batch.id)
        let working = cache.appendingPathComponent(".tmp-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: working, withIntermediateDirectories: true)
        await BatchExporter.trimUploadFiles([batch], store: store)
        #expect(FileManager.default.fileExists(atPath: working.path))
    }

    /// Lô đơn giữ byte theo nguồn của từng đơn (`LandFormDriveCache`): không đụng tới.
    @Test func openingTheAppLeavesFormLotsAlone() async throws {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-release-\(UUID().uuidString)")
        defer { try? FileManager.default.removeItem(at: root) }
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let lot = try await store.createBatch(name: "6.11.26", kind: .landForm)
        let kept = await store.driveCacheDir(batchID: lot.id).appendingPathComponent("forms/current/a.pdf")
        try FileManager.default.createDirectory(at: kept.deletingLastPathComponent(), withIntermediateDirectories: true)
        try Data("x".utf8).write(to: kept)
        await BatchExporter.trimUploadFiles([lot], store: store)
        #expect(FileManager.default.fileExists(atPath: kept.path))
    }
}
