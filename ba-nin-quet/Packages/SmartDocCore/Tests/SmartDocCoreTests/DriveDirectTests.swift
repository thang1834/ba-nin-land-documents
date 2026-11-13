import CoreGraphics
import Foundation
import ImageIO
import Testing
import UniformTypeIdentifiers
@testable import SmartDocCore

// Dùng FakeDrive trong bộ nhớ. Không mạng thật, không dữ liệu thật.

@Suite(.serialized) struct DriveDirectTests {
    private func tempDir() throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-direct-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    private func client() -> DriveClient {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeProtocol.self]
        return DriveClient(session: URLSession(configuration: config), token: { _ in "good" }, maxAttempts: 3, sleeper: { _ in })
    }

    private func context() throws -> (FakeDrive, DriveClient, URL) {
        let server = FakeDrive()
        FakeProtocol.server = server
        return (server, client(), try tempDir())
    }

    private func uploader(_ c: DriveClient, _ folder: String, _ dir: URL) -> DriveUploader {
        DriveUploader(client: c, rootFolderID: folder, journalURL: dir.appendingPathComponent("journal.json"), sleeper: { _ in })
    }

    private func file(_ dir: URL, _ name: String, fill: UInt8 = 7, bytes: Int = 4000) throws -> URL {
        let url = dir.appendingPathComponent(name)
        try Data(repeating: fill, count: bytes).write(to: url)
        return url
    }

    @Test func filesGoDirectlyIntoTheFolderWithNoSubfolder() async throws {
        let (s, c, dir) = try context()
        let folder = s.add(name: "Hồ sơ", parent: "ROOT", isFolder: true)
        let report = try await uploader(c, folder, dir).uploadDirect(files: [file(dir, "AB 123456-GCN.pdf"), file(dir, "AB 123456-GT.pdf", fill: 8)]) { _ in }
        #expect(report.uploaded == 2 && report.isComplete)
        #expect(report.folderName == "Hồ sơ")
        #expect(s.filesIn(folder).count == 2)
        #expect(s.foldersCreated == 0)
        #expect(!s.items.values.contains { $0.isFolder && $0.parent == folder })
    }

    @Test func duplicatesAreCheckedOnlyInThatFolder() async throws {
        let (s, c, dir) = try context()
        let chosen = s.add(name: "A", parent: "ROOT", isFolder: true)
        let other = s.add(name: "B", parent: "ROOT", isFolder: true)
        let same = try file(dir, "AB 111111-GCN.pdf")
        let different = try file(dir, "AB 222222-GCN.pdf")
        let elsewhere = try file(dir, "AB 333333-GCN.pdf")
        _ = s.add(name: "AB 111111-GCN.pdf", parent: chosen, isFolder: false, data: try Data(contentsOf: same))
        _ = s.add(name: "AB 222222-GCN.pdf", parent: chosen, isFolder: false, data: Data("khac".utf8))
        _ = s.add(name: "AB 333333-GCN.pdf", parent: other, isFolder: false, data: try Data(contentsOf: elsewhere))
        let report = try await uploader(c, chosen, dir).uploadDirect(files: [same, different, elsewhere]) { _ in }
        #expect(report.outcomes["AB 111111-GCN.pdf"] == .alreadyThere)
        #expect(report.outcomes["AB 222222-GCN.pdf"] == .conflict)
        #expect(report.outcomes["AB 333333-GCN.pdf"] == .uploaded, "File ở thư mục khác không tính là đã có")
        #expect(!report.isComplete)
    }

    @Test func aDayFolderInsideIsIgnored() async throws {
        let (s, c, dir) = try context()
        let chosen = s.add(name: "A", parent: "ROOT", isFolder: true)
        let day = s.add(name: "6/11", parent: chosen, isFolder: true)
        let local = try file(dir, "AB 123456-GCN.pdf")
        _ = s.add(name: "AB 123456-GCN.pdf", parent: day, isFolder: false, data: try Data(contentsOf: local))
        let report = try await uploader(c, chosen, dir).uploadDirect(files: [local]) { _ in }
        #expect(report.outcomes["AB 123456-GCN.pdf"] == .uploaded)
        #expect(s.filesIn(chosen).contains { $0.name == "AB 123456-GCN.pdf" })
    }

    @Test func aFileAPlacedElsewhereIsNotReportedAsUploaded() async throws {
        let (s, c, dir) = try context()
        let chosen = s.add(name: "A", parent: "ROOT", isFolder: true)
        s.forcedParent = "NOI_KHAC"
        let report = try await uploader(c, chosen, dir).uploadDirect(files: [file(dir, "AB 123456-GCN.pdf")]) { _ in }
        #expect(report.failed == 1)
        #expect(!report.isComplete)
    }

    @Test func anEmptyParentListIsNotTheChosenFolder() async throws {
        let (s, c, dir) = try context()
        let chosen = s.add(name: "A", parent: "ROOT", isFolder: true)
        s.parentsOverride = .some([])
        let report = try await uploader(c, chosen, dir).uploadDirect(files: [file(dir, "AB 123456-GCN.pdf")]) { _ in }
        #expect(report.failed == 1)
    }

    @Test func aMissingParentListIsAccepted() async throws {
        let (s, c, dir) = try context()
        let chosen = s.add(name: "A", parent: "ROOT", isFolder: true)
        s.parentsOverride = .some(nil)
        let report = try await uploader(c, chosen, dir).uploadDirect(files: [file(dir, "AB 123456-GCN.pdf")]) { _ in }
        #expect(report.uploaded == 1)
    }

    @Test func resumeOnlyUsesASessionForTheSameFolder() async throws {
        let (s, c, dir) = try context()
        let first = s.add(name: "A", parent: "ROOT", isFolder: true)
        let second = s.add(name: "B", parent: "ROOT", isFolder: true)
        let big = try file(dir, "AB 123456-GCN.pdf", bytes: 12 * 1024 * 1024)
        s.dropOnceStored = 5 * 1024 * 1024
        let stopped = try await uploader(c, first, dir).uploadDirect(files: [big]) { _ in }
        #expect(stopped.failed == 1)
        s.dropOnceStored = nil

        // Cùng tên, đổi thư mục: phải mở phiên mới, không tiếp phiên của thư mục cũ.
        let moved = try await uploader(c, second, dir).uploadDirect(files: [big]) { _ in }
        #expect(moved.uploaded == 1)
        #expect(s.filesIn(second).count == 1)
        #expect(s.filesIn(first).isEmpty)
    }

    @Test func aFolderThatCannotBeUsedSendsNothing() async throws {
        let (s, c, dir) = try context()
        let folder = s.add(name: "A", parent: "ROOT", isFolder: true)
        let local = try file(dir, "AB 123456-GCN.pdf")
        s.canAddChildren = false
        await #expect(throws: DriveError.noWriteAccess) { _ = try await uploader(c, folder, dir).uploadDirect(files: [local]) { _ in } }
        s.canAddChildren = true
        await #expect(throws: DriveError.folderNotFound) { _ = try await uploader(c, "KHONG_CO", dir).uploadDirect(files: [local]) { _ in } }
        let aFile = s.add(name: "x.pdf", parent: "ROOT", isFolder: false)
        await #expect(throws: DriveError.folderNotFound) { _ = try await uploader(c, aFile, dir).uploadDirect(files: [local]) { _ in } }
        #expect(s.uploadsStarted.isEmpty)
    }

    @Test func pickingAFolderWithTheSameAccount() async throws {
        let (s, c, _) = try context()
        let folder = s.add(name: "Hồ sơ", parent: "ROOT", isFolder: true)
        let picked = try await DriveFolderPicker.resolve(OAuthCallback(code: "c", pickedIDs: [folder]), expectedAccount: "TEST@example.com", client: c)
        #expect(picked == DriveDestination(id: folder, name: "Hồ sơ", account: "test@example.com"))
    }

    @Test func pickingRejectsAnythingElse() async throws {
        let (s, c, _) = try context()
        let folder = s.add(name: "A", parent: "ROOT", isFolder: true)
        let aFile = s.add(name: "x.pdf", parent: "ROOT", isFolder: false)
        func pick(_ ids: [String], expected: String? = "test@example.com") async throws -> DriveDestination {
            try await DriveFolderPicker.resolve(OAuthCallback(code: "c", pickedIDs: ids), expectedAccount: expected, client: c)
        }
        await #expect(throws: DriveError.pickerEmpty) { _ = try await pick([]) }
        await #expect(throws: DriveError.pickerEmpty) { _ = try await pick([folder, folder]) }
        await #expect(throws: DriveError.notAFolder) { _ = try await pick([aFile]) }
        await #expect(throws: DriveError.folderNotFound) { _ = try await pick(["KHONG_CO"]) }
        await #expect(throws: DriveError.accountMismatch("test@example.com")) { _ = try await pick([folder], expected: "nguoi-khac@example.com") }
        s.canAddChildren = false
        await #expect(throws: DriveError.noWriteAccess) { _ = try await pick([folder]) }
    }

    @Test func oddFolderIDsDoNotCrash() async throws {
        let (_, c, _) = try context()
        for id in ["co khoang trang", "a/b", "", "đ", "../files"] {
            await #expect(throws: DriveError.folderNotFound) { _ = try await c.item(id: id) }
        }
    }

    @Test func pickerAlwaysAsksForTheNarrowScopeAndAFolder() throws {
        let oauth = try #require(GoogleOAuth(clientID: "abc.apps.googleusercontent.com"))
        let url = oauth.pickerURL(challenge: "c", state: "s", redirectURI: "http://127.0.0.1:1", loginHint: "test@example.com")
        let items = Dictionary(uniqueKeysWithValues: (URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []).map { ($0.name, $0.value ?? "") })
        #expect(items["scope"] == DriveAccess.picked.scope)
        #expect(items["trigger_onepick"] == "true")
        #expect(items["allow_folder_selection"] == "true")
        #expect(items["prompt"] == "consent")
        #expect(items["mimetypes"] == DriveClient.folderType)
        #expect(items["login_hint"] == "test@example.com")
        #expect(items["allow_multiple"] == nil)
    }

    @Test func cancellingInGoogleIsNotAnError() throws {
        let oauth = try #require(GoogleOAuth(clientID: "abc.apps.googleusercontent.com"))
        #expect(throws: DriveError.pickerCancelled) {
            _ = try oauth.callback(from: [.init(name: "state", value: "s"), .init(name: "error", value: "access_denied")], expectedState: "s")
        }
    }

    @Test func waitingForTheBrowserCanBeCancelled() async throws {
        let server = try await LoopbackServer.start(expectedState: "ST")
        defer { server.stop() }
        let started = ContinuousClock.now
        let wait = Task { try await server.waitForCallback(timeout: 30) }
        try await Task.sleep(for: .milliseconds(50))
        wait.cancel()
        await #expect(throws: CancellationError.self) { _ = try await wait.value }
        #expect(ContinuousClock.now - started < .seconds(5))
    }

    @Test func aPlanNoticesEveryChange() {
        let id = UUID()
        let batch = Batch(id: id, name: "6.11.26am")
        let plan = DriveUploadPlan(batchID: id, revision: batch.revision, destination: DriveDestination(id: "F", name: "A", account: "a@b"), files: [])
        #expect(plan.problem(batch: batch) == nil, "Không cần xuất trước")
        #expect(plan.problem(batch: nil) == .batchGone)
        let other = Batch(id: UUID(), name: "lo khac")
        #expect(other.revision == batch.revision)
        #expect(plan.problem(batch: other) == .batchGone, "Cùng revision nhưng là lô khác")
        var edited = batch
        edited.revision = batch.revision + 1
        #expect(plan.problem(batch: edited) == .batchChanged)
    }
}

/// Cùng revision phải ra đúng các byte đã gửi, nếu không Drive coi là trùng tên khác nội dung.
@Suite(.serialized) struct DriveUploadFilesTests {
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
    private func context(pages: Int = 2) async throws -> (BatchStore, Batch, URL, UUID) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-upload-\(UUID().uuidString)")
        let store = try BatchStore(root: root.appendingPathComponent("Batches"))
        let batch = try await store.createBatch(name: "6.11.26am")
        let page = PagePayload(jpeg: try jpeg(), width: 300, height: 200)
        let caseID = try await store.commit(pages: Array(repeating: page, count: pages), to: .newCase(batchID: batch.id)).caseID
        _ = try await store.commit(pages: [page, page], to: .gt(batchID: batch.id, caseID: caseID))
        let named = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("AB 123456"), status: .confirmed)
        return (store, named, root, caseID)
    }

    private func hashes(_ files: [URL]) throws -> [String] { try files.map { try DriveUploader.md5(of: $0) } }

    @Test func aPlainRenderIsNotStableWhichIsWhyTheBytesAreKept() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let first = try await BatchExporter.render(batch: batch, store: store, into: root.appendingPathComponent("a"))
        try await Task.sleep(for: .seconds(1.1))
        let second = try await BatchExporter.render(batch: batch, store: store, into: root.appendingPathComponent("b"))
        #expect(try hashes(first) != hashes(second), "Nếu đổi, cache có thể không còn cần")
    }

    @Test(arguments: [2, 40])
    func theSameRevisionKeepsItsExactBytes(pages: Int) async throws {
        let (store, batch, root, _) = try await context(pages: pages)
        defer { try? FileManager.default.removeItem(at: root) }
        let first = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(first.map(\.lastPathComponent) == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        let before = try hashes(first)
        try await Task.sleep(for: .seconds(1.1))
        let second = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(try hashes(second) == before)
    }

    @Test func aNewRevisionGetsNewFilesAndDropsTheOld() async throws {
        let (store, batch, root, caseID) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let old = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let renamed = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: Serial("CD 654321"), status: .confirmed)
        let fresh = try await BatchExporter.uploadFiles(batch: renamed, store: store)
        #expect(fresh.map(\.lastPathComponent) == ["CD 654321-GCN.pdf", "CD 654321-GT.pdf"])
        #expect(!FileManager.default.fileExists(atPath: old[0].path), "Chỉ giữ revision hiện tại")
        let dir = await store.driveCacheDir(batchID: batch.id)
        #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path).count == 1)
    }

    @Test func nothingOutsideTheCacheIsCleaned() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let exports = await store.exportsDir(batchID: batch.id)
        let other = exports.appendingPathComponent("preexisting.pdf")
        try Data("x".utf8).write(to: other)
        _ = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(FileManager.default.fileExists(atPath: other.path))
    }

    /// Tên đúng chưa đủ: sai cỡ, sai nội dung hay thiếu file đều phải dựng lại.
    @Test(arguments: ["thieu", "rong", "sua", "thua", "manifest"])
    func aDamagedCacheIsRebuilt(damage: String) async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let good = try Data(contentsOf: files[1])
        switch damage {
        case "thieu": try FileManager.default.removeItem(at: files[1])
        case "rong": try Data().write(to: files[1])
        case "sua":
            var bent = good
            bent[bent.count / 2] ^= 0xFF
            try bent.write(to: files[1])
        case "thua": try Data("x".utf8).write(to: files[0].deletingLastPathComponent().appendingPathComponent("thua.pdf"))
        default: try Data("{hong".utf8).write(to: files[0].deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("manifest.json"))
        }
        let again = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(again.map(\.lastPathComponent) == ["AB 123456-GCN.pdf", "AB 123456-GT.pdf"])
        for file in again { #expect(CGPDFDocument(file as CFURL)?.numberOfPages ?? 0 > 0) }
    }

    /// File ngoài lô không bao giờ được gửi, và không dọn qua link.
    @Test func linksInTheCacheAreNeverFollowed() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let outside = root.appendingPathComponent("ngoai")
        try FileManager.default.createDirectory(at: outside, withIntermediateDirectories: true)
        let secret = outside.appendingPathComponent("giay-to-khac.pdf")
        try Data("ngoai lo".utf8).write(to: secret)

        // File trong cache bị thay bằng link, cùng cỡ và hash không thể khớp nhưng phải dừng từ `lstat`.
        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        try FileManager.default.removeItem(at: files[0])
        try FileManager.default.createSymbolicLink(at: files[0], withDestinationURL: secret)
        let rebuilt = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect((try? FileManager.default.destinationOfSymbolicLink(atPath: rebuilt[0].path)) == nil)
        #expect(try Data(contentsOf: rebuilt[0]) != Data("ngoai lo".utf8))

        // Cả thư mục khóa và thư mục gốc của cache bị thay bằng link.
        let key = rebuilt[0].deletingLastPathComponent().deletingLastPathComponent()
        try FileManager.default.removeItem(at: key)
        try FileManager.default.createSymbolicLink(at: key, withDestinationURL: outside)
        let again = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(FileManager.default.fileExists(atPath: secret.path))
        #expect(again[0].path.hasPrefix(key.path))
        #expect((try? FileManager.default.destinationOfSymbolicLink(atPath: key.path)) == nil)

        let cache = await store.driveCacheDir(batchID: batch.id)
        try FileManager.default.removeItem(at: cache)
        try FileManager.default.createSymbolicLink(at: cache, withDestinationURL: outside)
        _ = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(FileManager.default.fileExists(atPath: secret.path), "Không dọn qua link")
        #expect((try? FileManager.default.destinationOfSymbolicLink(atPath: cache.path)) == nil)
    }

    @Test func leftoversOfACrashAreCleaned() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let dir = await store.driveCacheDir(batchID: batch.id)
        try FileManager.default.createDirectory(at: dir.appendingPathComponent(".tmp-do-dang"), withIntermediateDirectories: true)
        _ = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path).count == 1)
    }

    @Test func blockersStopAndNothingIsMarkedExported() async throws {
        let (store, batch, root, caseID) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        _ = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(batch.exportedAt == nil)
        let missing = try await store.setSerial(batchID: batch.id, caseID: caseID, serial: nil, status: .missing)
        await #expect(throws: (any Error).self) { _ = try await BatchExporter.uploadFiles(batch: missing, store: store) }
    }

    @Test func cancellingLeavesNoCache() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let task = Task { () -> [URL] in
            withUnsafeCurrentTask { $0?.cancel() }
            return try await BatchExporter.uploadFiles(batch: batch, store: store)
        }
        await #expect(throws: CancellationError.self) { _ = try await task.value }
        let dir = await store.driveCacheDir(batchID: batch.id)
        #expect(try FileManager.default.contentsOfDirectory(atPath: dir.path).isEmpty)
    }

    /// Đường đầy đủ với Drive giả: lỗi giữa chừng rồi thử lại, bấm lại lần nữa.
    @Test func retryAndRepeatAreDuplicatesNotConflicts() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let server = FakeDrive()
        FakeProtocol.server = server
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeProtocol.self]
        let client = DriveClient(session: URLSession(configuration: config), token: { _ in "good" }, maxAttempts: 3, sleeper: { _ in })
        let folder = server.add(name: "A", parent: "ROOT", isFolder: true)
        let uploader = DriveUploader(client: client, rootFolderID: folder, journalURL: root.appendingPathComponent("journal.json"), sleeper: { _ in })

        let files = try await BatchExporter.uploadFiles(batch: batch, store: store)
        // File đầu lên xong, file sau rớt.
        let first = try await uploader.uploadDirect(files: [files[0]]) { _ in }
        #expect(first.uploaded == 1)
        try await Task.sleep(for: .seconds(1.1))

        let again = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let retry = try await uploader.uploadDirect(files: again) { _ in }
        #expect(retry.outcomes["AB 123456-GCN.pdf"] == .alreadyThere)
        #expect(retry.outcomes["AB 123456-GT.pdf"] == .uploaded)
        #expect(retry.isComplete)

        let repeated = try await uploader.uploadDirect(files: try await BatchExporter.uploadFiles(batch: batch, store: store)) { _ in }
        #expect(repeated.alreadyThere == 2)
        #expect(server.foldersCreated == 0)
    }

    /// Biến cache hiện tại thành cache do bản dựng 3 để lại: manifest và hash vẫn hợp lệ, chỉ khác cách dựng.
    private func ageCache(of batch: Batch, store: BatchStore, intoKey key: String) async throws -> URL {
        let cache = await store.driveCacheDir(batchID: batch.id)
        let current = cache.appendingPathComponent("r\(batch.revision)-l\(PaperFit.layoutVersion)")
        let aged = cache.appendingPathComponent(key)
        if aged != current { try FileManager.default.moveItem(at: current, to: aged) }
        let url = aged.appendingPathComponent("manifest.json")
        let manifest = try JSONDecoder().decode(DriveUploadCache.Manifest.self, from: Data(contentsOf: url))
        let old = DriveUploadCache.Manifest(revision: manifest.revision, layout: 3, files: manifest.files)
        try JSONEncoder().encode(old).write(to: url, options: .atomic)
        return aged
    }

    @Test func layoutThreeCacheIsRebuiltInsteadOfResent() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let first = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let before = try hashes(first)
        let aged = try await ageCache(of: batch, store: store, intoKey: "r\(batch.revision)-l3")
        try await Task.sleep(for: .seconds(1.1))

        let rebuilt = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let key = "r\(batch.revision)-l\(PaperFit.layoutVersion)"
        #expect(rebuilt.allSatisfy { $0.path.contains("/\(key)/") })
        #expect(try hashes(rebuilt) != before, "PDF bản 3 không được gửi lại")
        #expect(!FileManager.default.fileExists(atPath: aged.path), "Cache cũ phải được dọn")

        let manifest = try JSONDecoder().decode(DriveUploadCache.Manifest.self, from: Data(contentsOf:
            rebuilt[0].deletingLastPathComponent().deletingLastPathComponent().appendingPathComponent("manifest.json")))
        #expect(manifest.layout == PaperFit.layoutVersion)
        let again = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(try hashes(again) == hashes(rebuilt), "Bản mới vẫn giữ nguyên byte giữa các lần gửi")
    }

    @Test func aLayoutThreeManifestUnderTheCurrentKeyIsNotTrusted() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let first = try await BatchExporter.uploadFiles(batch: batch, store: store)
        let before = try hashes(first)
        _ = try await ageCache(of: batch, store: store, intoKey: "r\(batch.revision)-l\(PaperFit.layoutVersion)")
        try await Task.sleep(for: .seconds(1.1))
        let rebuilt = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(try hashes(rebuilt) != before)
    }

    @Test func manualExportIsUntouchedByUploadFiles() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let destination = root.appendingPathComponent("Export")
        let exported = try await BatchExporter.export(batch: batch, store: store, destination: destination)
        let before = try hashes([exported.folder.appendingPathComponent("AB 123456-GCN.pdf")])
        _ = try await BatchExporter.uploadFiles(batch: batch, store: store)
        #expect(try hashes([exported.folder.appendingPathComponent("AB 123456-GCN.pdf")]) == before)
    }

    @Test func uploadStateDoesNotDependOnAnExport() async throws {
        let (store, batch, root, _) = try await context()
        defer { try? FileManager.default.removeItem(at: root) }
        let uploaded = try await store.markUploaded(batch.id, revision: batch.revision, layout: PaperFit.layoutVersion)
        #expect(uploaded.isUploaded)
        #expect(uploaded.exportedAt == nil && uploaded.exportedRevision == nil)
    }
}
