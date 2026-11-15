import CryptoKit
import Foundation

public enum UploadOutcome: Equatable, Sendable {
    case uploaded
    /// Trên Drive đã có file cùng tên và cùng nội dung.
    case alreadyThere
    /// Trên Drive có file cùng tên nhưng khác nội dung; không tải, không ghi đè.
    case conflict
    case failed(String)
}

public struct UploadReport: Equatable, Sendable {
    public var outcomes: [String: UploadOutcome] = [:]
    public var dayFolderName = ""
    /// Tên thư mục chứa các file vừa tải.
    public var folderName = ""

    public var names: [String] { outcomes.keys.sorted() }
    public func count(_ matches: (UploadOutcome) -> Bool) -> Int { outcomes.values.filter(matches).count }
    public var uploaded: Int { count { $0 == .uploaded } }
    public var alreadyThere: Int { count { $0 == .alreadyThere } }
    public var conflicts: Int { count { $0 == .conflict } }
    public var failed: Int { count { if case .failed = $0 { return true } else { return false } } }
    /// Mọi file đã có trên Drive đúng nội dung.
    public var isComplete: Bool { conflicts == 0 && failed == 0 }
}

public struct UploadProgress: Equatable, Sendable {
    public let fileIndex: Int
    public let fileCount: Int
    public let bytesDone: Int64
    public let bytesTotal: Int64
    public var fraction: Double { bytesTotal > 0 ? min(Double(bytesDone) / Double(bytesTotal), 1) : 1 }
}

/// Phiên đang dở, ghi ra file để tiếp tục sau khi tắt app.
struct UploadJournal: Codable {
    struct Entry: Codable {
        let session: URL
        let md5: String
        let size: Int64
        let parent: String
    }

    var entries: [String: Entry] = [:]
}

public enum DriveLayout {
    private static let lotName = try! NSRegularExpression(pattern: #"^(\d{1,2})\.(\d{1,2})\."#)

    /// Thư mục ngày trên Drive: lô `5.11.26pm` vào `5/11`.
    public static func dayFolderName(batchName: String, createdAt: Date,
                                     calendar: Calendar = Calendar(identifier: .gregorian)) -> String {
        let ns = batchName as NSString
        if let m = lotName.firstMatch(in: batchName, range: NSRange(location: 0, length: ns.length)),
           let day = Int(ns.substring(with: m.range(at: 1))), let month = Int(ns.substring(with: m.range(at: 2))) {
            return "\(day)/\(month)"
        }
        let c = calendar.dateComponents([.day, .month], from: createdAt)
        return "\(c.day ?? 0)/\(c.month ?? 0)"
    }

    /// Thư mục ngày của một lô: theo tên lô, không thì theo ngày tạo.
    public static func dayFolderName(for batch: Batch) -> String {
        dayFolderName(batchName: batch.name, createdAt: batch.createdAt)
    }

    /// Thư mục đơn đăng ký của một thôn trong thư mục ngày, cạnh thư mục hồ sơ quét của thôn đó: `Trung Tâm_DKDD`.
    public static func formFolderName(hamlet: String) -> String { "\(hamlet)_DKDD" }

    /// Thôn có tên nằm trong tên lô, để lô quét vào đúng thư mục thôn mà khỏi hỏi: `06.11.26_TamKieu`, `6.11.26 Tam Kiệu` đều
    /// là Tam Kiệu. So không phân biệt hoa thường, dấu, chữ đ và dấu cách (tên lô viết liền không dấu); nhiều thôn khớp thì
    /// lấy tên dài nhất. Trả về đúng tên trong `choices` (có dấu) để làm tên thư mục.
    public static func hamlet(inLotName name: String, among choices: [String]) -> String? {
        let lot = matchKey(name)
        return choices
            .filter { let key = matchKey($0); return !key.isEmpty && lot.contains(key) }
            .max { matchKey($0).count < matchKey($1).count }
    }

    /// Chỉ giữ chữ và số, bỏ dấu, `đ` thành `d` (`.diacriticInsensitive` không bỏ được nét gạch của đ), chữ thường.
    static func matchKey(_ text: String) -> String {
        text.precomposedStringWithCanonicalMapping
            .replacingOccurrences(of: "đ", with: "d").replacingOccurrences(of: "Đ", with: "D")
            .folding(options: [.diacriticInsensitive, .caseInsensitive, .widthInsensitive], locale: nil)
            .filter { $0.isLetter || $0.isNumber }
    }

    /// `02/11` và `2/11` là cùng một ngày.
    public static func sameDay(_ a: String, _ b: String) -> Bool {
        func parts(_ s: String) -> [Int]? {
            let p = s.trimmingCharacters(in: .whitespaces).split(separator: "/").map { Int($0) }
            guard p.count == 2, let d = p[0], let m = p[1] else { return nil }
            return [d, m]
        }
        guard let x = parts(a), let y = parts(b) else { return false }
        return x == y
    }
}

/// Tải các PDF đã xuất lên Drive. App dùng `uploadDirect`; `upload` theo thư mục ngày giữ cho caller cũ.
///
/// Thư mục Drive dùng chung nhiều người, nên chống trùng theo tên + MD5 và không bao giờ ghi đè.
/// File trên máy không bị đụng tới.
public struct DriveUploader: Sendable {
    let client: DriveClient
    let rootFolderID: String
    let journalURL: URL
    let sleeper: DriveClient.Sleeper

    public init(client: DriveClient, rootFolderID: String, journalURL: URL,
                sleeper: @escaping DriveClient.Sleeper = { try await Task.sleep(for: .seconds($0)) }) {
        self.client = client
        self.rootFolderID = rootFolderID
        self.journalURL = journalURL
        self.sleeper = sleeper
    }

    public static func md5(of url: URL) throws -> String {
        guard let handle = try? FileHandle(forReadingFrom: url) else { throw DriveError.localFileMissing }
        defer { try? handle.close() }
        var hasher = Insecure.MD5()
        while let part = try handle.read(upToCount: 1 << 20), !part.isEmpty { hasher.update(data: part) }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    private func loadJournal() -> UploadJournal {
        (try? Data(contentsOf: journalURL)).flatMap { try? JSONDecoder().decode(UploadJournal.self, from: $0) } ?? UploadJournal()
    }

    private func save(_ journal: UploadJournal) {
        guard let data = try? JSONEncoder().encode(journal) else { return }
        try? FileManager.default.createDirectory(at: journalURL.deletingLastPathComponent(), withIntermediateDirectories: true)
        // URL phiên tự mang quyền ghi nên file chỉ chủ máy đọc được.
        try? AtomicFile.write(data, to: journalURL)
    }

    /// Kiểm tra trước khi tải: thư mục đích tồn tại và ghi được.
    public func checkAccess() async throws -> DriveItem {
        let root = try await client.item(id: rootFolderID)
        guard root.isFolder, root.id == rootFolderID else { throw DriveError.folderNotFound }
        guard root.capabilities?.canAddChildren == true else { throw DriveError.noWriteAccess }
        return root
    }

    /// Mọi thư mục cùng ngày, ưu tiên thư mục của chính tài khoản rồi tới thư mục cũ nhất.
    private func dayFolders(name: String) async throws -> [DriveItem] {
        try await client.children(of: rootFolderID)
            .filter { $0.isFolder && DriveLayout.sameDay($0.name, name) }
            .sorted { ($0.ownedByMe == true ? 0 : 1, $0.createdTime ?? "") < ($1.ownedByMe == true ? 0 : 1, $1.createdTime ?? "") }
    }

    /// Tìm hoặc tạo thư mục ngày. Tạo mới không lặp lại được an toàn: phản hồi mất thì máy chủ có thể
    /// đã tạo rồi, nên luôn đọc lại trước khi tạo lần nữa.
    private func ensureDayFolder(name: String) async throws -> [DriveItem] {
        var lastError: Error = DriveError.folderNotFound
        for attempt in 0..<3 {
            let found = try await dayFolders(name: name)
            if !found.isEmpty { return found }
            do {
                _ = try await client.createFolder(name: name, parent: rootFolderID)
                // Người khác có thể tạo cùng lúc: đọc lại rồi mới chọn.
                return try await dayFolders(name: name)
            } catch DriveError.network {
                lastError = DriveError.network
            } catch let DriveError.server(code) where code >= 500 || code == 429 {
                lastError = DriveError.server(code)
            }
            try await sleeper(Double(attempt + 1))
        }
        throw lastError
    }

    /// Tải thẳng vào `rootFolderID`: không tạo thư mục, chỉ so trùng trong đúng thư mục này.
    public func uploadDirect(files: [URL], progress: @escaping @Sendable (UploadProgress) -> Void) async throws -> UploadReport {
        let root = try await checkAccess()
        var report = UploadReport()
        report.folderName = root.name
        var existing: [String: [DriveItem]] = [:]
        for item in try await client.children(of: rootFolderID) where !item.isFolder {
            existing[item.name.precomposedStringWithCanonicalMapping, default: []].append(item)
        }
        try await transfer(Self.flat(files, into: rootFolderID), existing: [rootFolderID: existing], report: &report, progress: progress)
        return report
    }

    /// Tải vào cây thư mục con dưới `rootFolderID`, ví dụ `<thôn>/<mã>/` của lô đơn. Thư mục con đã có (cùng tên, không
    /// phân biệt hoa thường) thì dùng lại, chưa có thì tạo; so trùng trong đúng thư mục chứa file. Kết quả ghi theo đường
    /// dẫn `<thôn>/<mã>/<tên file>` để biết file nào ở đâu.
    public func uploadTree(files: [DriveTreeFile], progress: @escaping @Sendable (UploadProgress) -> Void) async throws -> UploadReport {
        let root = try await checkAccess()
        var report = UploadReport()
        report.folderName = root.name
        var listings: [String: [DriveItem]] = [:]
        var resolved: [String: String] = [:]
        var items: [TransferItem] = []
        for entry in files {
            try Task.checkCancellation()
            var parent = rootFolderID
            var path: [String] = []
            for name in entry.folders {
                path.append(Self.folderKey(name))
                let key = path.joined(separator: "/")
                if let id = resolved[key] {
                    parent = id
                    continue
                }
                parent = try await ensureFolder(named: name, in: parent, listings: &listings)
                resolved[key] = parent
            }
            let name = entry.file.lastPathComponent.precomposedStringWithCanonicalMapping
            items.append(TransferItem(file: entry.file, name: name, parent: parent,
                                      key: (entry.folders + [name]).joined(separator: "/").precomposedStringWithCanonicalMapping,
                                      contentKey: entry.contentKey, sent: entry.sent))
        }
        var existing: [String: [String: [DriveItem]]] = [:]
        for parent in Set(items.map(\.parent)) {
            var here: [String: [DriveItem]] = [:]
            for item in try await listing(parent, &listings) where !item.isFolder {
                here[item.name.precomposedStringWithCanonicalMapping, default: []].append(item)
            }
            existing[parent] = here
        }
        try await transfer(items, existing: existing, report: &report, progress: progress)
        return report
    }

    /// Tên thư mục so không phân biệt hoa thường, giữ dấu: "An Đức" và "an đức" là một, "An Duc" là thư mục khác.
    /// Tên ngày so theo giá trị: "02/11" và "2/11" là một thư mục.
    static func folderKey(_ name: String) -> String {
        let tidy = name.trimmingCharacters(in: .whitespaces).precomposedStringWithCanonicalMapping.lowercased()
        let parts = tidy.split(separator: "/", omittingEmptySubsequences: false)
        if parts.count == 2, parts.allSatisfy({ (1...2).contains($0.count) && $0.allSatisfy(\.isASCII) }),
           let day = Int(parts[0]), let month = Int(parts[1]) {
            return "\(day)/\(month)"
        }
        return tidy
    }

    private func listing(_ parent: String, _ listings: inout [String: [DriveItem]]) async throws -> [DriveItem] {
        if let known = listings[parent] { return known }
        let fresh = try await client.children(of: parent)
        listings[parent] = fresh
        return fresh
    }

    /// Thư mục con cùng tên, ưu tiên của chính tài khoản rồi tới cái cũ nhất, như thư mục ngày. Tạo mới không lặp lại được
    /// an toàn: phản hồi mất thì máy chủ có thể đã tạo rồi, nên luôn đọc lại trước khi tạo lần nữa.
    private func ensureFolder(named name: String, in parent: String, listings: inout [String: [DriveItem]]) async throws -> String {
        let wanted = Self.folderKey(name)
        func pick(_ items: [DriveItem]) -> DriveItem? {
            items.filter { $0.isFolder && Self.folderKey($0.name) == wanted }
                .min { ($0.ownedByMe == true ? 0 : 1, $0.createdTime ?? "") < ($1.ownedByMe == true ? 0 : 1, $1.createdTime ?? "") }
        }
        var lastError: Error = DriveError.folderNotFound
        for attempt in 0..<3 {
            if let found = pick(try await listing(parent, &listings)) { return found.id }
            do {
                let made = try await client.createFolder(name: name, parent: parent)
                // Người khác có thể tạo cùng lúc: đọc lại rồi mới chọn.
                listings[parent] = nil
                let again = try await listing(parent, &listings)
                if pick(again) == nil { listings[parent] = again + [made] }
                return pick(again)?.id ?? made.id
            } catch DriveError.network {
                lastError = DriveError.network
            } catch let DriveError.server(code) where code >= 500 || code == 429 {
                lastError = DriveError.server(code)
            }
            listings[parent] = nil
            try await sleeper(Double(attempt + 1))
        }
        throw lastError
    }

    public func upload(files: [URL], dayName: String,
                       progress: @escaping @Sendable (UploadProgress) -> Void) async throws -> UploadReport {
        _ = try await checkAccess()
        var report = UploadReport()
        report.dayFolderName = dayName
        report.folderName = dayName

        let folders = try await ensureDayFolder(name: dayName)
        guard let target = folders.first else { throw DriveError.folderNotFound }

        var existing: [String: [DriveItem]] = [:]
        for folder in folders {
            for item in try await client.children(of: folder.id) where !item.isFolder {
                existing[item.name.precomposedStringWithCanonicalMapping, default: []].append(item)
            }
        }
        try await transfer(Self.flat(files, into: target.id), existing: [target.id: existing], report: &report, progress: progress)
        return report
    }

    /// Một file sẽ gửi: tên trên Drive, thư mục cha, và khóa ghi kết quả (tên file, hoặc đường dẫn khi tải theo cây).
    /// `contentKey`: dấu nội dung (`DriveContent`), ghi lên file mới và dùng để nhận bản máy khác đã tải.
    struct TransferItem {
        let file: URL
        let name: String
        let parent: String
        let key: String
        var contentKey: String? = nil
        /// MD5 các bản đã gửi trước đó của cùng nội dung (`DriveTreeFile.sent`).
        var sent: Set<String> = []
    }

    private static func flat(_ files: [URL], into parent: String) -> [TransferItem] {
        files.map { file in
            let name = file.lastPathComponent.precomposedStringWithCanonicalMapping
            return TransferItem(file: file, name: name, parent: parent, key: name)
        }
    }

    /// File cùng tên trên Drive là đúng bản này: cùng MD5 (chính máy này đã gửi đúng các byte ấy), hoặc cùng dấu nội dung
    /// (máy kia — Mac hay iPhone — dựng PDF từ cùng các trang nên khác MD5 mà vẫn là một bản).
    static func isSame(_ remote: DriveItem, md5: String, contentKey: String?) -> Bool {
        if remote.md5Checksum == md5 { return true }
        guard let contentKey, let theirs = remote.properties?[DriveContent.propertyKey] else { return false }
        return theirs == contentKey
    }

    private func transfer(_ items: [TransferItem], existing: [String: [String: [DriveItem]]], report: inout UploadReport,
                          progress: @escaping @Sendable (UploadProgress) -> Void) async throws {
        var journal = loadJournal()
        var sizes: [URL: Int64] = [:]
        for item in items {
            sizes[item.file] = ((try? FileManager.default.attributesOfItem(atPath: item.file.path))?[.size] as? NSNumber)?.int64Value ?? 0
        }
        let totalBytes = sizes.values.reduce(0, +)
        var doneBytes: Int64 = 0

        for (index, item) in items.enumerated() {
            try Task.checkCancellation()
            let file = item.file
            let name = item.name
            let key = item.key
            let parent = item.parent
            let size = sizes[file] ?? 0
            let base = doneBytes
            let count = items.count
            let emit: @Sendable (Int64) -> Void = { done in
                progress(UploadProgress(fileIndex: index + 1, fileCount: count, bytesDone: base + done, bytesTotal: totalBytes))
            }
            emit(0)
            defer { doneBytes = base + size }
            do {
                let md5 = try Self.md5(of: file)
                if let found = existing[parent]?[name] {
                    // PDF dựng lại sau khi bản đã gửi bị xóa khỏi máy ra byte khác: bản trên Drive mang MD5 đã ghi lúc gửi
                    // vẫn là cùng nội dung.
                    let same = found.contains {
                        Self.isSame($0, md5: md5, contentKey: item.contentKey) || $0.md5Checksum.map(item.sent.contains) == true
                    }
                    report.outcomes[key] = same ? .alreadyThere : .conflict
                    if report.outcomes[key] == .alreadyThere { journal.entries[key] = nil }
                    save(journal)
                    continue
                }
                let properties = item.contentKey.map { [DriveContent.propertyKey: $0] }
                let sent = try await send(file, name: name, key: key, size: size, md5: md5, parent: parent, properties: properties,
                                          journal: &journal, onBytes: emit)
                guard sent.md5Checksum == md5 else {
                    report.outcomes[key] = .failed(DriveError.checksumMismatch.localizedDescription)
                    continue
                }
                // Vắng `parents` là do quyền. Có trả, kể cả rỗng, mà thiếu đích nghĩa là file không ở chỗ đã chọn.
                if let parents = sent.parents, !parents.contains(parent) {
                    report.outcomes[key] = .failed(DriveError.wrongParent.localizedDescription)
                    continue
                }
                report.outcomes[key] = .uploaded
            } catch is CancellationError {
                throw CancellationError()
            } catch DriveError.needsSignIn {
                throw DriveError.needsSignIn
            } catch {
                report.outcomes[key] = .failed(error.localizedDescription)
            }
        }
    }

    /// `key` là khóa trong nhật ký: tên file khi tải thẳng (như các bản trước), đường dẫn khi tải theo cây.
    private func send(_ file: URL, name: String, key: String, size: Int64, md5: String, parent: String,
                      properties: [String: String]? = nil, journal: inout UploadJournal,
                      onBytes: @escaping @Sendable (Int64) -> Void) async throws -> DriveItem {
        var start: Int64 = 0
        var sessionURL: URL?
        // Phiên dở từ lần trước, cùng nội dung: đi tiếp thay vì tải lại.
        if let entry = journal.entries[key], entry.md5 == md5, entry.size == size, entry.parent == parent {
            do {
                switch try await client.status(of: entry.session, total: size) {
                case .complete(let item):
                    journal.entries[key] = nil
                    save(journal)
                    return item
                case .incomplete(let offset):
                    start = offset
                    sessionURL = entry.session
                }
            } catch DriveError.sessionExpired {
                journal.entries[key] = nil
            }
        }
        if sessionURL == nil {
            let fresh = try await client.startUpload(name: name, parent: parent, size: size, properties: properties)
            sessionURL = fresh
            journal.entries[key] = UploadJournal.Entry(session: fresh, md5: md5, size: size, parent: parent)
            save(journal)
        }
        let item = try await client.upload(file: file, to: sessionURL!, total: size, from: start, progress: onBytes)
        journal.entries[key] = nil
        save(journal)
        return item
    }
}
