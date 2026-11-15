import CryptoKit
import Foundation
import Network
import Testing
@testable import SmartDocCore

// Máy chủ Drive giả trong bộ nhớ. Không có mạng thật, không có dữ liệu thật.

private func tempDir() throws -> URL {
    let url = FileManager.default.temporaryDirectory.appendingPathComponent("smartdoc-drive-\(UUID().uuidString)")
    try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
    return url
}

final class FakeDrive: @unchecked Sendable {
    struct Stored {
        var id: String
        var name: String
        var parent: String
        var isFolder: Bool
        var data = Data()
        var ownedByMe = true
        var created = "2026-11-06T00:00:00Z"
        var forcedMD5: String?
        /// `properties` công khai của file (dấu nội dung của Bá Nin Quét).
        var properties: [String: String]?
    }

    final class Pending {
        let name: String, parent: String, size: Int
        var properties: [String: String]?
        var data = Data()
        var finished: Stored?
        init(name: String, parent: String, size: Int, properties: [String: String]? = nil) {
            self.name = name
            self.parent = parent
            self.size = size
            self.properties = properties
        }
    }

    let lock = NSRecursiveLock()
    var items: [String: Stored] = [:]
    var pending: [String: Pending] = [:]
    var methods: [String] = []
    var uploadsStarted: [String] = []
    var bodyBytesReceived = 0
    var canAddChildren = true
    var failNext: [(_ path: String, _ method: String) -> (status: Int, body: String)?] = []
    var dropResponseAfterStoring = 0
    var dropBeforeStoring = 0
    /// Sau khi đã nhận đủ số byte này, mọi kết nối tải lên đều rớt.
    var dropOnceStored: Int?
    var corruptMD5 = false
    var expiredSessions = Set<String>()
    var validToken = "good"
    var counter = 0
    var email = "test@example.com"
    /// Mô phỏng Drive đặt file vào chỗ khác với yêu cầu.
    var forcedParent: String?
    /// Giá trị `parents` Drive trả về: mặc định là thật, `.some(nil)` là vắng trường.
    var parentsOverride: [String]??
    var foldersCreated = 0

    static let root = "ROOT"

    func nextID() -> String {
        counter += 1
        return "id\(counter)"
    }

    func add(name: String, parent: String, isFolder: Bool, data: Data = Data(), ownedByMe: Bool = true,
             created: String = "2026-11-06T00:00:00Z") -> String {
        let id = nextID()
        items[id] = Stored(id: id, name: name, parent: parent, isFolder: isFolder, data: data, ownedByMe: ownedByMe, created: created)
        return id
    }

    func json(_ item: Stored) -> [String: Any] {
        var out: [String: Any] = ["id": item.id, "name": item.name, "ownedByMe": item.ownedByMe, "createdTime": item.created,
                                  "mimeType": item.isFolder ? DriveClient.folderType : "application/pdf",
                                  "capabilities": ["canAddChildren": canAddChildren], "parents": [item.parent]]
        if let parentsOverride {
            if let parentsOverride { out["parents"] = parentsOverride } else { out["parents"] = nil }
        }
        if !item.isFolder {
            out["md5Checksum"] = item.forcedMD5 ?? Insecure.MD5.hash(data: item.data).map { String(format: "%02x", $0) }.joined()
            out["size"] = String(item.data.count)
            if let properties = item.properties { out["properties"] = properties }
        }
        return out
    }

    func filesIn(_ parent: String) -> [Stored] { items.values.filter { $0.parent == parent } }
}

final class FakeProtocol: URLProtocol {
    nonisolated(unsafe) static var server: FakeDrive?

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}

    private func body() -> Data {
        if let data = request.httpBody { return data }
        guard let stream = request.httpBodyStream else { return Data() }
        stream.open()
        defer { stream.close() }
        var out = Data()
        var buffer = [UInt8](repeating: 0, count: 65536)
        while stream.hasBytesAvailable {
            let n = stream.read(&buffer, maxLength: buffer.count)
            if n <= 0 { break }
            out.append(buffer, count: n)
        }
        return out
    }

    private func reply(_ status: Int, _ object: Any? = nil, headers: [String: String] = [:]) {
        let data = object.flatMap { try? JSONSerialization.data(withJSONObject: $0) } ?? Data()
        let response = HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: headers)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: data)
        client?.urlProtocolDidFinishLoading(self)
    }

    private func replyRaw(_ status: Int, _ text: String) {
        let response = HTTPURLResponse(url: request.url!, statusCode: status, httpVersion: nil, headerFields: [:])!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(text.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

    override func startLoading() {
        guard let s = Self.server else { return }
        s.lock.lock()
        defer { s.lock.unlock() }
        let url = request.url!, method = request.httpMethod ?? "GET", path = url.path
        s.methods.append(method)
        let auth = request.value(forHTTPHeaderField: "Authorization")
        if path != "/token", auth != "Bearer \(s.validToken)" { return reply(401, ["error": "bad token"]) }
        if !s.failNext.isEmpty, let hit = s.failNext[0](path, method) {
            s.failNext.removeFirst()
            return replyRaw(hit.status, hit.body)
        }
        let query = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
        func q(_ n: String) -> String? { query.first { $0.name == n }?.value }

        if path == "/token" {
            let text = String(decoding: body(), as: UTF8.self)
            s.validToken = "good2"
            return text.contains("grant_type=refresh_token")
                ? reply(200, ["access_token": "good2", "expires_in": 3600])
                : reply(400, ["error": "invalid_grant"])
        }
        if path.hasPrefix("/session/") { return session(s, id: String(path.dropFirst(9)), method: method) }
        if path == "/upload/drive/v3/files", method == "POST" {
            let meta = (try? JSONSerialization.jsonObject(with: body())) as? [String: Any] ?? [:]
            let id = s.nextID()
            let name = meta["name"] as? String ?? ""
            s.uploadsStarted.append(name)
            s.pending[id] = FakeDrive.Pending(name: name, parent: (meta["parents"] as? [String])?.first ?? "",
                                              size: Int(request.value(forHTTPHeaderField: "X-Upload-Content-Length") ?? "0") ?? 0,
                                              properties: meta["properties"] as? [String: String])
            return reply(200, nil, headers: ["Location": "https://fake.test/session/\(id)"])
        }
        if path == "/drive/v3/files", method == "GET" {
            let parent = (q("q") ?? "").split(separator: "'").first.map(String.init) ?? ""
            return reply(200, ["files": s.filesIn(parent).map(s.json)])
        }
        if path == "/drive/v3/files", method == "POST" {
            let meta = (try? JSONSerialization.jsonObject(with: body())) as? [String: Any] ?? [:]
            s.foldersCreated += 1
            let id = s.add(name: meta["name"] as? String ?? "", parent: (meta["parents"] as? [String])?.first ?? "", isFolder: true)
            return reply(200, s.json(s.items[id]!))
        }
        if path.hasPrefix("/drive/v3/files/") {
            let id = String(path.dropFirst("/drive/v3/files/".count))
            if id == FakeDrive.root, s.items[id] == nil {
                s.items[id] = FakeDrive.Stored(id: id, name: "root", parent: "", isFolder: true)
            }
            guard let item = s.items[id] else { return reply(404, ["error": "not found"]) }
            return reply(200, s.json(item))
        }
        if path == "/drive/v3/about" { return reply(200, ["user": ["emailAddress": s.email]]) }
        reply(500)
    }

    private func session(_ s: FakeDrive, id: String, method: String) {
        guard !s.expiredSessions.contains(id), let job = s.pending[id] else { return reply(404) }
        let range = request.value(forHTTPHeaderField: "Content-Range") ?? ""
        if range.hasPrefix("bytes */") {
            if let done = job.finished { return reply(200, s.json(done)) }
            return job.data.isEmpty ? reply(308) : reply(308, nil, headers: ["Range": "bytes=0-\(job.data.count - 1)"])
        }
        let incoming = body()
        if s.dropBeforeStoring > 0 {
            s.dropBeforeStoring -= 1
            return client!.urlProtocol(self, didFailWithError: URLError(.networkConnectionLost)) as Void
        }
        if let limit = s.dropOnceStored, job.data.count >= limit {
            return client!.urlProtocol(self, didFailWithError: URLError(.networkConnectionLost)) as Void
        }
        s.bodyBytesReceived += incoming.count
        job.data.append(incoming)
        let done = job.data.count >= job.size
        var stored: FakeDrive.Stored?
        if done {
            var item = FakeDrive.Stored(id: s.nextID(), name: job.name, parent: s.forcedParent ?? job.parent, isFolder: false, data: job.data)
            item.properties = job.properties
            if s.corruptMD5 { item.forcedMD5 = String(repeating: "0", count: 32) }
            s.items[item.id] = item
            job.finished = item
            stored = item
        }
        if s.dropResponseAfterStoring > 0 {
            s.dropResponseAfterStoring -= 1
            return client!.urlProtocol(self, didFailWithError: URLError(.networkConnectionLost)) as Void
        }
        if let stored { return reply(200, s.json(stored)) }
        reply(308, nil, headers: ["Range": "bytes=0-\(job.data.count - 1)"])
    }
}

private final class MemoryVault: TokenVault, @unchecked Sendable {
    var value: String?
    init(_ value: String?) { self.value = value }
    func load() -> String? { value }
    func save(_ refreshToken: String) throws { value = refreshToken }
    func clear() { value = nil }
}

@Suite(.serialized) struct DriveUploadTests {
    private func context(token: @escaping DriveClient.TokenProvider = { _ in "good" }, attempts: Int = 6) throws -> (FakeDrive, DriveUploader, URL) {
        let server = FakeDrive()
        FakeProtocol.server = server
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeProtocol.self]
        let client = DriveClient(session: URLSession(configuration: config), token: token, maxAttempts: attempts, sleeper: { _ in })
        let dir = try tempDir()
        return (server, DriveUploader(client: client, rootFolderID: FakeDrive.root, journalURL: dir.appendingPathComponent("journal.json"), sleeper: { _ in }), dir)
    }

    private func file(_ dir: URL, _ name: String, bytes: Int = 4000, fill: UInt8 = 7) throws -> URL {
        let url = dir.appendingPathComponent(name)
        try Data(repeating: fill, count: bytes).write(to: url)
        return url
    }

    private func root(_ s: FakeDrive) -> String {
        s.items[FakeDrive.root] = FakeDrive.Stored(id: FakeDrive.root, name: "root", parent: "", isFolder: true)
        return FakeDrive.root
    }

    @Test func createsDayFolderAndUploads() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf"), file(dir, "AB 123456-GT.pdf")], dayName: "6/11") { _ in }
        #expect(report.uploaded == 2 && report.isComplete)
        let day = try #require(s.items.values.first { $0.isFolder && $0.name == "6/11" })
        #expect(day.parent == FakeDrive.root)
        #expect(s.filesIn(day.id).count == 2)
    }

    @Test func reusesExistingDayFolderWrittenWithZero() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        let day = s.add(name: "02/11", parent: FakeDrive.root, isFolder: true)
        _ = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "2/11") { _ in }
        #expect(s.filesIn(day).count == 1)
        #expect(s.items.values.filter(\.isFolder).count == 2)
    }

    @Test func prefersOwnFolderWhenDayIsDuplicated() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        _ = s.add(name: "3/11", parent: FakeDrive.root, isFolder: true, ownedByMe: false, created: "2026-11-01T00:00:00Z")
        let mine = s.add(name: "3/11", parent: FakeDrive.root, isFolder: true, ownedByMe: true, created: "2026-11-03T00:00:00Z")
        _ = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "3/11") { _ in }
        #expect(s.filesIn(mine).count == 1)
    }

    @Test func sameContentIsSkippedEvenInColleagueFolder() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        _ = s.add(name: "3/11", parent: FakeDrive.root, isFolder: true, ownedByMe: true)
        let other = s.add(name: "3/11", parent: FakeDrive.root, isFolder: true, ownedByMe: false)
        let local = try file(dir, "AB 123456-GCN.pdf")
        _ = s.add(name: "AB 123456-GCN.pdf", parent: other, isFolder: false, data: try Data(contentsOf: local), ownedByMe: false)
        let report = try await up.upload(files: [local], dayName: "3/11") { _ in }
        #expect(report.alreadyThere == 1 && report.isComplete)
        #expect(s.uploadsStarted.isEmpty)
    }

    @Test func differentContentIsConflictNeverOverwrite() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        let day = s.add(name: "6/11", parent: FakeDrive.root, isFolder: true)
        let old = s.add(name: "AB 123456-GCN.pdf", parent: day, isFolder: false, data: Data("ban cu".utf8))
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(report.conflicts == 1 && !report.isComplete)
        #expect(s.uploadsStarted.isEmpty)
        #expect(s.items[old]?.data == Data("ban cu".utf8))
    }

    @Test func secondRunUploadsNothing() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        let files = try [file(dir, "AB 123456-GCN.pdf"), file(dir, "AB 123456-GT.pdf")]
        _ = try await up.upload(files: files, dayName: "6/11") { _ in }
        let report = try await up.upload(files: files, dayName: "6/11") { _ in }
        #expect(report.alreadyThere == 2)
        #expect(s.uploadsStarted.count == 2)
    }

    @Test func onlyCreatesNeverDeletesOrPatches() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        _ = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(Set(s.methods).isSubset(of: ["GET", "POST", "PUT"]))
    }

    @Test func localFilesStayIntact() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        let local = try file(dir, "AB 123456-GCN.pdf")
        let before = try Data(contentsOf: local)
        _ = try await up.upload(files: [local], dayName: "6/11") { _ in }
        #expect(try Data(contentsOf: local) == before)
    }

    @Test func retriesTransientServerErrors() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        s.failNext = [{ p, _ in p == "/drive/v3/files" ? (503, "") : nil }, { p, _ in p == "/drive/v3/files" ? (429, "") : nil }]
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(report.uploaded == 1)
    }

    @Test func retriesAreBounded() async throws {
        let (s, up, dir) = try context(attempts: 3)
        _ = root(s)
        s.failNext = Array(repeating: { p, _ in p == "/drive/v3/files/\(FakeDrive.root)" ? (503, "") : nil }, count: 10)
        await #expect(throws: DriveError.server(503)) {
            _ = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        }
        #expect(s.failNext.count == 7)
    }

    @Test func connectionLostMidChunkResumesWithoutRestart() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        s.dropBeforeStoring = 1
        let big = try file(dir, "AB 123456-GCN.pdf", bytes: DriveClient.chunkSize + 1000)
        let report = try await up.upload(files: [big], dayName: "6/11") { _ in }
        #expect(report.uploaded == 1)
        #expect(s.uploadsStarted.count == 1)
        #expect(s.bodyBytesReceived == DriveClient.chunkSize + 1000, "Phần đã nhận không được gửi lại")
    }

    @Test func lostResponseAfterFinishMakesNoDuplicate() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        s.dropResponseAfterStoring = 1
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(report.uploaded == 1)
        #expect(s.items.values.filter { !$0.isFolder }.count == 1)
        #expect(s.uploadsStarted.count == 1)
    }

    @Test func restartContinuesFromJournal() async throws {
        let (s, up, dir) = try context(attempts: 2)
        _ = root(s)
        let big = try file(dir, "AB 123456-GCN.pdf", bytes: DriveClient.chunkSize + 1000)
        // Phần đầu tới nơi, sau đó mọi kết nối đều rớt: tải thất bại nhưng còn nhật ký.
        s.dropOnceStored = DriveClient.chunkSize
        let first = try await up.upload(files: [big], dayName: "6/11") { _ in }
        #expect(first.failed == 1)
        #expect(s.bodyBytesReceived == DriveClient.chunkSize)
        s.dropOnceStored = nil
        let second = try await up.upload(files: [big], dayName: "6/11") { _ in }
        #expect(second.uploaded == 1)
        #expect(s.uploadsStarted.count == 1, "Lần sau phải dùng lại phiên cũ")
        #expect(s.bodyBytesReceived == DriveClient.chunkSize + 1000, "Không gửi lại phần đã có")
    }

    @Test func expiredSessionStartsFresh() async throws {
        let (s, up, dir) = try context(attempts: 2)
        _ = root(s)
        let big = try file(dir, "AB 123456-GCN.pdf", bytes: DriveClient.chunkSize + 1000)
        s.dropOnceStored = DriveClient.chunkSize
        _ = try await up.upload(files: [big], dayName: "6/11") { _ in }
        s.dropOnceStored = nil
        s.expiredSessions = Set(s.pending.keys)
        let report = try await up.upload(files: [big], dayName: "6/11") { _ in }
        #expect(report.uploaded == 1)
        #expect(s.uploadsStarted.count == 2)
    }

    @Test func checksumMismatchIsNotSuccess() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        s.corruptMD5 = true
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(report.failed == 1 && !report.isComplete)
    }

    @Test func noWriteAccessStopsBeforeUploading() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        s.canAddChildren = false
        await #expect(throws: DriveError.noWriteAccess) {
            _ = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        }
        #expect(s.uploadsStarted.isEmpty)
    }

    @Test func missingFolderIsReported() async throws {
        let server = FakeDrive()
        FakeProtocol.server = server
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [FakeProtocol.self]
        let client = DriveClient(session: URLSession(configuration: config), token: { _ in "good" }, sleeper: { _ in })
        await #expect(throws: DriveError.folderNotFound) { _ = try await client.item(id: "khong-co") }
    }

    @Test func quotaIsNotRetried() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        s.failNext = [{ p, m in p == "/upload/drive/v3/files" && m == "POST" ? (403, #"{"error":{"errors":[{"reason":"storageQuotaExceeded"}]}}"#) : nil }]
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(report.outcomes.values.first == .failed(DriveError.storageQuota.localizedDescription))
    }

    @Test func rateLimit403IsRetried() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        s.failNext = [{ p, m in p == "/upload/drive/v3/files" && m == "POST" ? (403, #"{"error":{"errors":[{"reason":"userRateLimitExceeded"}]}}"#) : nil }]
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(report.uploaded == 1)
    }

    @Test func expiredTokenRefreshesOnce() async throws {
        let holder = TokenBox()
        let (s, up, dir) = try context(token: { force in await holder.get(force) })
        _ = root(s)
        s.validToken = "new"
        await holder.setCurrent("old", next: "new")
        let report = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        #expect(report.uploaded == 1)
        #expect(await holder.refreshes == 1)
    }

    @Test func revokedTokenAsksForSignIn() async throws {
        let (s, up, dir) = try context(token: { _ in "het-han" })
        _ = root(s)
        await #expect(throws: DriveError.needsSignIn) {
            _ = try await up.upload(files: [file(dir, "AB 123456-GCN.pdf")], dayName: "6/11") { _ in }
        }
    }

    @Test func progressReachesTotal() async throws {
        let (s, up, dir) = try context()
        _ = root(s)
        let seen = ProgressBox()
        _ = try await up.upload(files: [file(dir, "A.pdf", bytes: 3000), file(dir, "B.pdf", bytes: 1000)], dayName: "6/11") { seen.add($0) }
        #expect(seen.last?.bytesDone == 4000)
        #expect(seen.last?.fraction == 1)
    }
}

/// Máy chủ token riêng, để không dùng chung trạng thái với suite tải lên.
@Suite struct LoopbackTests {
    private func get(_ url: String) async throws -> Int {
        let (_, response) = try await URLSession(configuration: .ephemeral).data(from: URL(string: url)!)
        return (response as? HTTPURLResponse)?.statusCode ?? 0
    }

    @Test func acceptsOnlyTheMatchingState() async throws {
        let server = try await LoopbackServer.start(expectedState: "ST")
        defer { server.stop() }
        #expect(server.redirectURI.hasPrefix("http://127.0.0.1:"))
        #expect(try await get("\(server.redirectURI)/favicon.ico") == 404)
        #expect(try await get("\(server.redirectURI)/?state=KHAC&code=x") == 400)
        async let items = server.waitForCallback(timeout: 5)
        #expect(try await get("\(server.redirectURI)/?state=ST&code=C1&picked_file_ids=F1") == 200)
        let value = Dictionary(uniqueKeysWithValues: try await items.map { ($0.name, $0.value ?? "") })
        #expect(value["code"] == "C1" && value["picked_file_ids"] == "F1")
    }

    @Test func timesOut() async throws {
        let server = try await LoopbackServer.start(expectedState: "ST")
        defer { server.stop() }
        await #expect(throws: DriveError.signInTimedOut) { _ = try await server.waitForCallback(timeout: 0.2) }
    }

    /// Trình duyệt trên iPhone gửi dòng GET thành hai gói: phải đọc đủ mã, không lấy mã cắt cụt ở gói đầu.
    @Test func readsARequestSplitAcrossPackets() async throws {
        let server = try await LoopbackServer.start(expectedState: "ST")
        defer { server.stop() }
        let port = NWEndpoint.Port(rawValue: UInt16(server.redirectURI.split(separator: ":").last!)!)!
        let connection = NWConnection(host: "127.0.0.1", port: port, using: .tcp)
        connection.start(queue: .global())
        defer { connection.cancel() }
        async let items = server.waitForCallback(timeout: 5)
        connection.send(content: Data("GET /?state=ST&code=4%2F0Ab".utf8), completion: .idempotent)
        try await Task.sleep(for: .milliseconds(300))
        connection.send(content: Data("CD&scope=drive HTTP/1.1\r\nHost: 127.0.0.1\r\n\r\n".utf8), completion: .idempotent)
        let value = Dictionary(uniqueKeysWithValues: try await items.map { ($0.name, $0.value ?? "") })
        #expect(value["code"] == "4/0AbCD")
        #expect(value["scope"] == "drive")
    }
}

final class RejectedCodeProtocol: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        let response = HTTPURLResponse(url: request.url!, statusCode: 400, httpVersion: nil, headerFields: [:])!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(#"{"error":"invalid_grant","error_description":"Bad Request"}"#.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }
}

@Suite struct TokenRejectionTests {
    private var oauth: GoogleOAuth {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [RejectedCodeProtocol.self]
        return GoogleOAuth(clientID: "123-abc.apps.googleusercontent.com", clientSecret: "s", session: URLSession(configuration: config))!
    }

    /// Đổi mã lúc đăng nhập bị từ chối: báo lý do Google trả, không phải câu chung "Cần đăng nhập Google".
    @Test func rejectedCodeSaysWhy() async throws {
        await #expect(throws: DriveError.signInFailed("Google từ chối mã đăng nhập (invalid_grant: Bad Request)")) {
            _ = try await oauth.exchange(code: "4/x", verifier: "v", redirectURI: "http://127.0.0.1:1")
        }
    }

    /// Làm mới phiên cũ bị từ chối vẫn là "cần đăng nhập": app tự mở đăng nhập lại.
    @Test func rejectedRefreshStillAsksToSignIn() async throws {
        await #expect(throws: DriveError.needsSignIn) { _ = try await oauth.refresh("r1") }
    }
}

final class TokenOnlyProtocol: URLProtocol {
    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }
    override func stopLoading() {}
    override func startLoading() {
        let response = HTTPURLResponse(url: request.url!, statusCode: 200, httpVersion: nil, headerFields: [:])!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data(#"{"access_token":"token-moi","expires_in":3600}"#.utf8))
        client?.urlProtocolDidFinishLoading(self)
    }
}

actor TokenBox {
    var current = "old", next = "new", refreshes = 0
    func setCurrent(_ c: String, next n: String) { current = c; next = n }
    func get(_ force: Bool) -> String {
        if force {
            refreshes += 1
            current = next
        }
        return current
    }
}

final class ProgressBox: @unchecked Sendable {
    private let lock = NSLock()
    private(set) var last: UploadProgress?
    func add(_ p: UploadProgress) {
        lock.lock()
        last = p
        lock.unlock()
    }
}

@Suite(.serialized) struct DriveAuthTests {
    private let oauth = GoogleOAuth(clientID: "123-abc.apps.googleusercontent.com")!

    @Test func rejectsBadClientID() {
        #expect(GoogleOAuth(clientID: "abc") == nil)
        #expect(GoogleOAuth(clientID: " 123-abc.apps.googleusercontent.com\n") != nil)
    }

    @Test func pkceMatchesRFC7636Vector() {
        #expect(GoogleOAuth.challenge(for: "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM")
    }

    @Test func verifiersAreLongAndUnique() {
        let a = GoogleOAuth.makeVerifier(), b = GoogleOAuth.makeVerifier()
        #expect(a != b && a.count >= 43)
    }

    private func query(_ url: URL) -> [String: String] {
        Dictionary(uniqueKeysWithValues: URLComponents(url: url, resolvingAgainstBaseURL: false)!.queryItems!.map { ($0.name, $0.value ?? "") })
    }

    @Test func defaultAccessIsMinimalWithPicker() {
        let q = query(oauth.authorizationURL(challenge: "CH", state: "ST", redirectURI: "http://127.0.0.1:9004", access: .picked))
        #expect(q["scope"] == "https://www.googleapis.com/auth/drive.file")
        #expect(q["trigger_onepick"] == "true" && q["allow_folder_selection"] == "true" && q["prompt"] == "consent")
        #expect(q["code_challenge"] == "CH" && q["code_challenge_method"] == "S256" && q["state"] == "ST")
        #expect(q["redirect_uri"] == "http://127.0.0.1:9004")
        #expect(q["client_secret"] == nil)
    }

    @Test func fullAccessHasNoPicker() {
        let q = query(oauth.authorizationURL(challenge: "CH", state: "ST", redirectURI: "http://127.0.0.1:9004", access: .full))
        #expect(q["scope"] == "https://www.googleapis.com/auth/drive")
        #expect(q["trigger_onepick"] == nil)
        #expect(q["prompt"] == "consent")
    }

    /// Đổi Gmail: Google phải hỏi chọn tài khoản, không tự lấy tài khoản đang đăng nhập trong trình duyệt.
    @Test func switchAccountAsksGoogleToChooseGmail() {
        let q = query(oauth.authorizationURL(challenge: "CH", state: "ST", redirectURI: "http://127.0.0.1:9004", access: .full,
                                             chooseAccount: true))
        #expect(q["prompt"] == "select_account consent")
        #expect(q["scope"] == "https://www.googleapis.com/auth/drive" && q["access_type"] == "offline")
    }

    @Test func folderLinksBecomeIDs() {
        #expect(DriveFolderPicker.folderID(fromLink: " https://drive.google.com/drive/folders/1j4v_e-Q?usp=sharing ") == "1j4v_e-Q")
        #expect(DriveFolderPicker.folderID(fromLink: "https://drive.google.com/drive/u/0/folders/ABC123") == "ABC123")
        #expect(DriveFolderPicker.folderID(fromLink: "https://drive.google.com/open?id=XYZ_9") == "XYZ_9")
        #expect(DriveFolderPicker.folderID(fromLink: "1j4ve1tBdi3") == "1j4ve1tBdi3")
    }

    @Test func callbackIsValidated() throws {
        func items(_ text: String) -> [URLQueryItem] { URLComponents(string: "http://x/?\(text)")!.queryItems! }
        let ok = try oauth.callback(from: items("code=C1&state=ST&picked_file_ids=A,B"), expectedState: "ST")
        #expect(ok == OAuthCallback(code: "C1", pickedIDs: ["A", "B"]))
        #expect(throws: DriveError.self) { try oauth.callback(from: items("code=C1&state=KHAC"), expectedState: "ST") }
        #expect(throws: DriveError.self) { try oauth.callback(from: items("error=access_denied&state=ST"), expectedState: "ST") }
        #expect(throws: DriveError.self) { try oauth.callback(from: items("state=ST"), expectedState: "ST") }
    }

    @Test func secretIsOptionalAndTrimmed() {
        #expect(GoogleOAuth(clientID: "123-abc.apps.googleusercontent.com", clientSecret: "  ")?.clientSecret == nil)
        #expect(GoogleOAuth(clientID: "123-abc.apps.googleusercontent.com", clientSecret: " s ")?.clientSecret == "s")
    }

    @Test func sessionRefreshesFromVault() async throws {
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [TokenOnlyProtocol.self]
        let auth = GoogleOAuth(clientID: "123-abc.apps.googleusercontent.com", session: URLSession(configuration: config))!
        let session = DriveSession(oauth: auth, vault: MemoryVault("r1"))
        #expect(try await session.token() == "token-moi")
    }

    @Test func noRefreshTokenMeansSignIn() async throws {
        let session = DriveSession(oauth: oauth, vault: MemoryVault(nil))
        await #expect(throws: DriveError.needsSignIn) { _ = try await session.token() }
    }
}

@Suite struct DriveLayoutTests {
    @Test func lotNameMapsToDayFolder() {
        #expect(DriveLayout.dayFolderName(batchName: "5.11.26pm", createdAt: Date()) == "5/11")
        #expect(DriveLayout.dayFolderName(batchName: "30.10.26am-2", createdAt: Date()) == "30/10")
    }

    @Test func customNameFallsBackToCreationDate() {
        var calendar = Calendar(identifier: .gregorian)
        calendar.timeZone = TimeZone(secondsFromGMT: 7 * 3600)!
        let date = calendar.date(from: DateComponents(year: 2026, month: 11, day: 6, hour: 9))!
        #expect(DriveLayout.dayFolderName(batchName: "lo dac biet", createdAt: date, calendar: calendar) == "6/11")
    }

    @Test func lotNameWithHamletMapsToDayFolderAndHamlet() {
        #expect(DriveLayout.dayFolderName(batchName: "06.11.26_TamKieu", createdAt: Date()) == "6/11")
        #expect(DriveLayout.dayFolderName(batchName: "06.11.26_TamKieu-2", createdAt: Date()) == "6/11")
        let hamlets = ["An Đức", "Tam Kiệu", "Trung Tâm", "Đan Hội", "Chợ Sa"]
        #expect(DriveLayout.hamlet(inLotName: "06.11.26_TamKieu", among: hamlets) == "Tam Kiệu")
        #expect(DriveLayout.hamlet(inLotName: "06.11.26_TamKieu-2", among: hamlets) == "Tam Kiệu")
        #expect(DriveLayout.hamlet(inLotName: "11.11.26_DanHoi", among: hamlets) == "Đan Hội")
        #expect(DriveLayout.hamlet(inLotName: "12.11.26_AnDuc", among: hamlets) == "An Đức")
        #expect(DriveLayout.hamlet(inLotName: "6.11.26 Trung Tâm", among: hamlets) == "Trung Tâm")
        #expect(DriveLayout.hamlet(inLotName: "06.11.26", among: hamlets) == nil)
        #expect(DriveLayout.hamlet(inLotName: "06.11.26_TamKieu", among: ["", "Kiệu"]) == "Kiệu")
        #expect(DriveLayout.hamlet(inLotName: "06.11.26_TamKieu", among: ["Kiệu", "Tam Kiệu"]) == "Tam Kiệu")
    }

    @Test func sameDayIgnoresZeroPadding() {
        #expect(DriveLayout.sameDay("02/11", "2/11"))
        #expect(DriveLayout.sameDay(" 5/11 ", "5/11"))
        #expect(!DriveLayout.sameDay("5/11", "6/11"))
        #expect(!DriveLayout.sameDay("ocr", "5/11"))
        #expect(!DriveLayout.sameDay("Scan đơn đăng ký", "5/11"))
    }
}
