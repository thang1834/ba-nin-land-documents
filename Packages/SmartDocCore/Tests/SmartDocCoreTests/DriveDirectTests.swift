import Foundation
import Testing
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
        var batch = Batch(id: id, name: "6.11.26am")
        batch.exportedRevision = batch.revision
        let files = [URL(fileURLWithPath: "/tmp/a.pdf")]
        let plan = DriveUploadPlan(batchID: id, revision: batch.revision, destination: DriveDestination(id: "F", name: "A", account: "a@b"), files: files)
        #expect(plan.problem(batch: nil, files: files) == .batchGone)
        var other = Batch(id: UUID(), name: "lo khac")
        other.exportedRevision = other.revision
        #expect(other.revision == batch.revision)
        #expect(plan.problem(batch: other, files: files) == .batchGone, "Cùng revision và file nhưng là lô khác")
        #expect(plan.problem(batch: batch, files: []) == .filesChanged)
        var later = batch
        later.exportedRevision = batch.revision + 1
        later.revision = batch.revision + 1
        #expect(plan.problem(batch: later, files: files) == .batchChanged)
        var edited = batch
        edited.revision = batch.revision + 1
        #expect(plan.problem(batch: edited, files: files) == .batchChanged)
    }
}
