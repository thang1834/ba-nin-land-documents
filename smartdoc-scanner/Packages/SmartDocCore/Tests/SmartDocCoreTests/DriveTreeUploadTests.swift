import Foundation
import Testing
@testable import SmartDocCore

// Tải theo cây thư mục con (`uploadTree`). Dùng FakeDrive trong bộ nhớ: không mạng thật, không dữ liệu thật.

@Suite(.serialized) struct DriveTreeUploadTests {
    private static let code = "CHUACOGIAY_07519_74_405"

    private func tempDir() throws -> URL {
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-tree-\(UUID().uuidString)")
        try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
        return url
    }

    private func client() -> DriveClient {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeProtocol.self]
        return DriveClient(session: URLSession(configuration: config), token: { _ in "good" }, maxAttempts: 3, sleeper: { _ in })
    }

    /// Máy chủ giả, thư mục đích "Gốc" và thư mục tạm cho file trên máy.
    private func context() throws -> (FakeDrive, String, URL) {
        let server = FakeDrive()
        FakeProtocol.server = server
        let root = server.add(name: "Gốc", parent: "ROOT", isFolder: true)
        return (server, root, try tempDir())
    }

    private func uploader(_ root: String, _ dir: URL) -> DriveUploader {
        DriveUploader(client: client(), rootFolderID: root, journalURL: dir.appendingPathComponent("journal.json"), sleeper: { _ in })
    }

    /// File trên máy, trong thư mục con riêng để hai file cùng tên không đè nhau.
    private func file(_ dir: URL, _ name: String, fill: UInt8 = 7, bytes: Int = 4000, sub: String = "a") throws -> URL {
        let folder = dir.appendingPathComponent(sub, isDirectory: true)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let url = folder.appendingPathComponent(name)
        try Data(repeating: fill, count: bytes).write(to: url)
        return url
    }

    private func tree(_ folders: [String], _ file: URL) -> DriveTreeFile { DriveTreeFile(folders: folders, file: file) }

    /// Các thư mục con trực tiếp, theo tên NFC.
    private func folders(_ s: FakeDrive, in parent: String) -> [FakeDrive.Stored] {
        s.filesIn(parent).filter(\.isFolder)
    }

    private func folder(_ s: FakeDrive, _ name: String, in parent: String) throws -> FakeDrive.Stored {
        let wanted = name.precomposedStringWithCanonicalMapping
        let found = folders(s, in: parent).filter { $0.name.precomposedStringWithCanonicalMapping == wanted }
        try #require(found.count == 1, "Cần đúng một thư mục \(name), có \(found.count)")
        return found[0]
    }

    private func pdfs(_ s: FakeDrive, in parent: String) -> [String] {
        s.filesIn(parent).filter { !$0.isFolder }.map(\.name).sorted()
    }

    // MARK: Tạo và dùng lại thư mục

    @Test func createsDayAndHamletFoldersAndPutsFilesInTheLeaf() async throws {
        let (s, root, dir) = try context()
        let scan = try file(dir, "AB 123456-GCN.pdf")
        let form = try file(dir, "\(Self.code)_GCN.pdf", fill: 9)
        let files = [tree(["12/11", "An Đức"], scan), tree(["12/11", "Trung Tâm_DKDD", Self.code], form)]
        let report = try await uploader(root, dir).uploadTree(files: files) { _ in }

        #expect(report.uploaded == 2 && report.isComplete)
        #expect(report.folderName == "Gốc")
        // Khóa kết quả là đường dẫn, không phải tên file trần.
        #expect(report.names == ["12/11/An Đức/AB 123456-GCN.pdf", "12/11/Trung Tâm_DKDD/\(Self.code)/\(Self.code)_GCN.pdf"]
            .map(\.precomposedStringWithCanonicalMapping).sorted())
        #expect(s.foldersCreated == 4)
        let day = try folder(s, "12/11", in: root)
        #expect(folders(s, in: root).count == 1)
        #expect(pdfs(s, in: root).isEmpty && pdfs(s, in: day.id).isEmpty)
        let hamlet = try folder(s, "An Đức", in: day.id)
        #expect(pdfs(s, in: hamlet.id) == ["AB 123456-GCN.pdf"])
        let forms = try folder(s, "Trung Tâm_DKDD", in: day.id)
        #expect(pdfs(s, in: forms.id).isEmpty)
        let leaf = try folder(s, Self.code, in: forms.id)
        #expect(pdfs(s, in: leaf.id) == ["\(Self.code)_GCN.pdf"])
    }

    @Test func aSecondRunCreatesNothingAndReportsAlreadyThere() async throws {
        let (s, root, dir) = try context()
        let files = [
            tree(["12/11", "An Đức"], try file(dir, "AB 123456-GCN.pdf")),
            tree(["12/11", "Trung Tâm_DKDD", Self.code], try file(dir, "\(Self.code)_GCN.pdf", fill: 9)),
            tree(["12/11", "Trung Tâm_DKDD", Self.code], try file(dir, "\(Self.code)_GT.pdf", fill: 3)),
        ]
        let first = try await uploader(root, dir).uploadTree(files: files) { _ in }
        #expect(first.uploaded == 3)
        let created = s.foldersCreated
        let started = s.uploadsStarted.count
        let count = s.items.count

        // Lần sau là một bộ tải mới, không nhớ gì của lần trước.
        let second = try await uploader(root, dir).uploadTree(files: files) { _ in }
        #expect(second.alreadyThere == 3 && second.isComplete)
        #expect(second.names == first.names)
        #expect(s.foldersCreated == created)
        #expect(s.uploadsStarted.count == started)
        #expect(s.items.count == count)
    }

    @Test func anExistingDayFolderWrittenWithZeroIsReused() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "02/11", parent: root, isFolder: true)
        let report = try await uploader(root, dir).uploadTree(files: [tree(["2/11", "An Đức"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.outcomes["2/11/An Đức/AB 1-GCN.pdf".precomposedStringWithCanonicalMapping] == .uploaded)
        #expect(folders(s, in: root).map(\.id) == [day])
        #expect(s.foldersCreated == 1)
        let hamlet = try folder(s, "An Đức", in: day)
        #expect(pdfs(s, in: hamlet.id) == ["AB 1-GCN.pdf"])
    }

    @Test func twoSpellingsOfOneDayInOneRunShareOneFolder() async throws {
        let (s, root, dir) = try context()
        let files = [tree(["2/11", "An Đức"], try file(dir, "AB 1-GCN.pdf")),
                     tree(["02/11", "Bình Minh"], try file(dir, "AB 2-GCN.pdf", fill: 8))]
        let report = try await uploader(root, dir).uploadTree(files: files) { _ in }
        #expect(report.uploaded == 2)
        #expect(folders(s, in: root).count == 1)
        let day = try #require(folders(s, in: root).first)
        #expect(day.name == "2/11")
        #expect(folders(s, in: day.id).map(\.name).sorted() == ["An Đức", "Bình Minh"])
        #expect(s.foldersCreated == 3)
    }

    @Test func hamletMatchIgnoresCaseButKeepsDiacritics() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true)
        let lower = s.add(name: "an đức", parent: day, isFolder: true)
        let report = try await uploader(root, dir).uploadTree(files: [tree(["12/11", "An Đức"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.uploaded == 1)
        #expect(s.foldersCreated == 0)
        #expect(pdfs(s, in: lower) == ["AB 1-GCN.pdf"])
    }

    @Test func aHamletWithoutDiacriticsIsADifferentFolder() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true)
        let plain = s.add(name: "An Duc", parent: day, isFolder: true)
        let report = try await uploader(root, dir).uploadTree(files: [tree(["12/11", "An Đức"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.uploaded == 1)
        #expect(s.foldersCreated == 1)
        #expect(pdfs(s, in: plain).isEmpty)
        let made = try folder(s, "An Đức", in: day)
        #expect(pdfs(s, in: made.id) == ["AB 1-GCN.pdf"])
    }

    @Test func aDecomposedNameOnDriveIsTheSameFolder() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true)
        let nfd = s.add(name: "An Đức".decomposedStringWithCanonicalMapping, parent: day, isFolder: true)
        let report = try await uploader(root, dir).uploadTree(files: [tree(["12/11", "An Đức"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.uploaded == 1)
        #expect(s.foldersCreated == 0)
        #expect(pdfs(s, in: nfd) == ["AB 1-GCN.pdf"])
    }

    // MARK: Thư mục của người khác và thư mục trùng tên

    @Test func theOnlyFolderIsUsedEvenWhenSomeoneElseOwnsIt() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true, ownedByMe: false)
        let hamlet = s.add(name: "An Đức", parent: day, isFolder: true, ownedByMe: false)
        let report = try await uploader(root, dir).uploadTree(files: [tree(["12/11", "An Đức"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.uploaded == 1)
        #expect(s.foldersCreated == 0)
        #expect(pdfs(s, in: hamlet) == ["AB 1-GCN.pdf"])
    }

    @Test func amongSameNameFoldersMineThenTheOldestWins() async throws {
        let (s, root, dir) = try context()
        // Ngày: của người khác dù cũ nhất vẫn thua thư mục của mình; giữa hai thư mục của mình, cái cũ hơn thắng.
        let othersDay = s.add(name: "12/11", parent: root, isFolder: true, ownedByMe: false, created: "2026-11-01T00:00:00Z")
        let newerDay = s.add(name: "12/11", parent: root, isFolder: true, created: "2026-11-05T00:00:00Z")
        let olderDay = s.add(name: "12/11", parent: root, isFolder: true, created: "2026-11-03T00:00:00Z")
        // Thôn: không thư mục nào của mình, cái cũ nhất thắng.
        let newer = s.add(name: "An Đức", parent: olderDay, isFolder: true, ownedByMe: false, created: "2026-11-09T00:00:00Z")
        let older = s.add(name: "AN ĐỨC", parent: olderDay, isFolder: true, ownedByMe: false, created: "2026-11-02T00:00:00Z")
        let report = try await uploader(root, dir).uploadTree(files: [tree(["12/11", "An Đức"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.uploaded == 1)
        #expect(s.foldersCreated == 0)
        #expect(pdfs(s, in: older) == ["AB 1-GCN.pdf"])
        for other in [othersDay, newerDay, olderDay, newer] { #expect(pdfs(s, in: other).isEmpty) }
    }

    // MARK: So trùng

    @Test func duplicatesCountOnlyInTheFilesOwnFolder() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true)
        let anDuc = s.add(name: "An Đức", parent: day, isFolder: true)
        let name = "AB 123456-GCN.pdf"
        let local = try file(dir, name, sub: "an-duc")
        let sameBytes = try Data(contentsOf: local)
        _ = s.add(name: name, parent: anDuc, isFolder: false, data: sameBytes)
        // Cùng tên, cùng nội dung ở thư mục ngày (không phải thư mục lá) cũng không tính.
        _ = s.add(name: name, parent: day, isFolder: false, data: sameBytes)
        let elsewhere = try file(dir, name, sub: "binh-minh")

        let files = [tree(["12/11", "An Đức"], local), tree(["12/11", "Bình Minh"], elsewhere)]
        let report = try await uploader(root, dir).uploadTree(files: files) { _ in }
        #expect(report.outcomes["12/11/An Đức/\(name)".precomposedStringWithCanonicalMapping] == .alreadyThere)
        #expect(report.outcomes["12/11/Bình Minh/\(name)".precomposedStringWithCanonicalMapping] == .uploaded,
                "File cùng tên ở thôn khác không tính là đã có")
        #expect(report.outcomes.count == 2)
        let binhMinh = try folder(s, "Bình Minh", in: day)
        #expect(pdfs(s, in: binhMinh.id) == [name])
        #expect(pdfs(s, in: anDuc) == [name])
    }

    @Test func aScanFolderAndAFormFolderOfOneHamletStaySeparate() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true)
        let scans = s.add(name: "An Đức", parent: day, isFolder: true)
        let scan = try file(dir, "AB 123456-GCN.pdf")
        _ = s.add(name: "AB 123456-GCN.pdf", parent: scans, isFolder: false, data: try Data(contentsOf: scan))

        let form = try file(dir, "\(Self.code)_GCN.pdf", fill: 9)
        let files = [tree(["12/11", "An Đức"], scan), tree(["12/11", "An Đức_DKDD", Self.code], form)]
        let report = try await uploader(root, dir).uploadTree(files: files) { _ in }
        #expect(report.outcomes["12/11/An Đức/AB 123456-GCN.pdf".precomposedStringWithCanonicalMapping] == .alreadyThere)
        #expect(report.outcomes["12/11/An Đức_DKDD/\(Self.code)/\(Self.code)_GCN.pdf".precomposedStringWithCanonicalMapping] == .uploaded)
        #expect(s.foldersCreated == 2)
        #expect(folders(s, in: day).map(\.name).sorted() == ["An Đức", "An Đức_DKDD"].map(\.precomposedStringWithCanonicalMapping))
        #expect(folders(s, in: scans).isEmpty)
        #expect(pdfs(s, in: scans) == ["AB 123456-GCN.pdf"])
        let forms = try folder(s, "An Đức_DKDD", in: day)
        let leaf = try folder(s, Self.code, in: forms.id)
        #expect(pdfs(s, in: leaf.id) == ["\(Self.code)_GCN.pdf"])
    }

    @Test func aSameNameDifferentFileIsAConflictAndIsNotOverwritten() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true)
        let forms = s.add(name: "Trung Tâm_DKDD", parent: day, isFolder: true)
        let leaf = s.add(name: Self.code, parent: forms, isFolder: true)
        let theirs = Data("ban cua nguoi khac".utf8)
        let existing = s.add(name: "\(Self.code)_GCN.pdf", parent: leaf, isFolder: false, data: theirs)
        let gt = try file(dir, "\(Self.code)_GT.pdf", fill: 4)

        let files = [tree(["12/11", "Trung Tâm_DKDD", Self.code], try file(dir, "\(Self.code)_GCN.pdf")),
                     tree(["12/11", "Trung Tâm_DKDD", Self.code], gt)]
        let report = try await uploader(root, dir).uploadTree(files: files) { _ in }
        let prefix = "12/11/Trung Tâm_DKDD/\(Self.code)/".precomposedStringWithCanonicalMapping
        #expect(report.outcomes[prefix + "\(Self.code)_GCN.pdf"] == .conflict)
        #expect(report.outcomes[prefix + "\(Self.code)_GT.pdf"] == .uploaded)
        #expect(report.conflicts == 1 && !report.isComplete)
        #expect(s.uploadsStarted == ["\(Self.code)_GT.pdf"])
        #expect(s.items[existing]?.data == theirs)
        #expect(pdfs(s, in: leaf) == ["\(Self.code)_GCN.pdf", "\(Self.code)_GT.pdf"])
        #expect(s.foldersCreated == 0)
    }

    // MARK: Tạo thư mục lỗi

    @Test func aCreateWhoseAnswerIsLostDoesNotMakeASecondFolder() async throws {
        let (s, root, dir) = try context()
        let day = s.add(name: "12/11", parent: root, isFolder: true)
        // Máy chủ đã tạo thư mục nhưng trả lỗi: phải đọc lại và dùng nó, không tạo lần nữa.
        s.failNext = [{ [unowned s] path, method in
            guard path == "/drive/v3/files", method == "POST" else { return nil }
            _ = s.add(name: "An Đức", parent: day, isFolder: true)
            return (503, "")
        }]
        let report = try await uploader(root, dir).uploadTree(files: [tree(["12/11", "An Đức"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.uploaded == 1)
        #expect(s.foldersCreated == 0)
        let hamlet = try folder(s, "An Đức", in: day)
        #expect(pdfs(s, in: hamlet.id) == ["AB 1-GCN.pdf"])
    }

    @Test func aFailedCreateIsTriedAgainAndThreeFailuresStop() async throws {
        let (s, root, dir) = try context()
        let fail: (String, String) -> (status: Int, body: String)? = { path, method in
            path == "/drive/v3/files" && method == "POST" ? (500, "") : nil
        }
        s.failNext = [fail]
        let report = try await uploader(root, dir).uploadTree(files: [tree(["12/11"], try file(dir, "AB 1-GCN.pdf"))]) { _ in }
        #expect(report.outcomes["12/11/AB 1-GCN.pdf"] == .uploaded)
        #expect(folders(s, in: root).count == 1 && s.foldersCreated == 1)

        let (s2, root2, dir2) = try context()
        s2.failNext = Array(repeating: fail, count: 3)
        await #expect(throws: DriveError.server(500)) {
            _ = try await uploader(root2, dir2).uploadTree(files: [tree(["12/11"], try file(dir2, "AB 1-GCN.pdf"))]) { _ in }
        }
        #expect(s2.foldersCreated == 0 && s2.uploadsStarted.isEmpty)
    }

    // MARK: Tên thư mục

    @Test func layoutNamesForFormFoldersAndDays() async throws {
        #expect(DriveLayout.formFolderName(hamlet: "Trung Tâm") == "Trung Tâm_DKDD")
        #expect(DriveLayout.formFolderName(hamlet: "An Đức") == "An Đức_DKDD")
        #expect(DriveUploader.folderKey("02/11") == DriveUploader.folderKey("2/11"))
        #expect(DriveUploader.folderKey(" 12/11 ") == "12/11")
        #expect(DriveUploader.folderKey("An Đức") == DriveUploader.folderKey("an đức"))
        #expect(DriveUploader.folderKey("An Đức") == DriveUploader.folderKey("An Đức".decomposedStringWithCanonicalMapping))
        #expect(DriveUploader.folderKey("An Đức") != DriveUploader.folderKey("An Duc"))
        #expect(DriveUploader.folderKey("An Đức") != DriveUploader.folderKey("An Đức_DKDD"))

        let root = try tempDir()
        let store = try BatchStore(root: root.appendingPathComponent("store"))
        let named = try await store.createBatch(name: "5.11.26pm", kind: .landForm)
        #expect(DriveLayout.dayFolderName(for: named) == "5/11")
        let date = try #require(Calendar(identifier: .gregorian).date(from: DateComponents(year: 2026, month: 11, day: 9, hour: 12)))
        let plain = try await store.createBatch(name: "Lô sáng", date: date, kind: .landForm)
        #expect(DriveLayout.dayFolderName(for: plain) == "9/11")
    }
}
