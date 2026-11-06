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
        try await transfer(files, into: rootFolderID, existing: existing, report: &report, progress: progress)
        return report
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
        try await transfer(files, into: target.id, existing: existing, report: &report, progress: progress)
        return report
    }

    private func transfer(_ files: [URL], into parent: String, existing: [String: [DriveItem]], report: inout UploadReport,
                          progress: @escaping @Sendable (UploadProgress) -> Void) async throws {
        var journal = loadJournal()
        var sizes: [URL: Int64] = [:]
        for file in files {
            sizes[file] = ((try? FileManager.default.attributesOfItem(atPath: file.path))?[.size] as? NSNumber)?.int64Value ?? 0
        }
        let totalBytes = sizes.values.reduce(0, +)
        var doneBytes: Int64 = 0

        for (index, file) in files.enumerated() {
            try Task.checkCancellation()
            let name = file.lastPathComponent.precomposedStringWithCanonicalMapping
            let size = sizes[file] ?? 0
            let base = doneBytes
            let count = files.count
            let emit: @Sendable (Int64) -> Void = { done in
                progress(UploadProgress(fileIndex: index + 1, fileCount: count, bytesDone: base + done, bytesTotal: totalBytes))
            }
            emit(0)
            defer { doneBytes = base + size }
            do {
                let md5 = try Self.md5(of: file)
                if let found = existing[name] {
                    report.outcomes[name] = found.contains { $0.md5Checksum == md5 } ? .alreadyThere : .conflict
                    if report.outcomes[name] == .alreadyThere { journal.entries[name] = nil }
                    save(journal)
                    continue
                }
                let item = try await send(file, name: name, size: size, md5: md5, parent: parent, journal: &journal, onBytes: emit)
                guard item.md5Checksum == md5 else {
                    report.outcomes[name] = .failed(DriveError.checksumMismatch.localizedDescription)
                    continue
                }
                // Không có `parents` là do quyền, chỉ danh sách có mà thiếu đích mới là sai chỗ.
                if let parents = item.parents, !parents.isEmpty, !parents.contains(parent) {
                    report.outcomes[name] = .failed(DriveError.wrongParent.localizedDescription)
                    continue
                }
                report.outcomes[name] = .uploaded
            } catch is CancellationError {
                throw CancellationError()
            } catch DriveError.needsSignIn {
                throw DriveError.needsSignIn
            } catch {
                report.outcomes[name] = .failed(error.localizedDescription)
            }
        }
    }

    private func send(_ file: URL, name: String, size: Int64, md5: String, parent: String, journal: inout UploadJournal,
                      onBytes: @escaping @Sendable (Int64) -> Void) async throws -> DriveItem {
        var start: Int64 = 0
        var sessionURL: URL?
        // Phiên dở từ lần trước, cùng nội dung: đi tiếp thay vì tải lại.
        if let entry = journal.entries[name], entry.md5 == md5, entry.size == size, entry.parent == parent {
            do {
                switch try await client.status(of: entry.session, total: size) {
                case .complete(let item):
                    journal.entries[name] = nil
                    save(journal)
                    return item
                case .incomplete(let offset):
                    start = offset
                    sessionURL = entry.session
                }
            } catch DriveError.sessionExpired {
                journal.entries[name] = nil
            }
        }
        if sessionURL == nil {
            let fresh = try await client.startUpload(name: name, parent: parent, size: size)
            sessionURL = fresh
            journal.entries[name] = UploadJournal.Entry(session: fresh, md5: md5, size: size, parent: parent)
            save(journal)
        }
        let item = try await client.upload(file: file, to: sessionURL!, total: size, from: start, progress: onBytes)
        journal.entries[name] = nil
        save(journal)
        return item
    }
}
