import CryptoKit
import Foundation

/// Giữ nguyên byte PDF đã gửi cho mỗi revision.
///
/// PDF mang thời điểm tạo và mã ngẫu nhiên, nên dựng lại cùng nội dung ra MD5 khác và Drive sẽ coi là
/// trùng tên khác nội dung. Dùng lại đúng file thì bấm lại và Thử lại vẫn so trùng đúng.
///
/// Nằm trong thư mục riêng của lô, xóa cùng lô, chỉ giữ revision này. Manifest ghi lúc dựng là thứ
/// quyết định: file phải là file thường, đúng cỡ, đúng hash. Sai thì dựng lại, không gửi.
enum DriveUploadCache {
    struct Entry: Codable, Equatable {
        let name: String
        let size: Int64
        let sha256: String
    }

    struct Manifest: Codable, Equatable {
        let revision: Int
        let layout: Int
        let files: [Entry]
    }

    private enum Kind { case missing, directory, regular, other }

    /// Loại của chính đường dẫn, không đi theo symlink.
    private static func kind(_ url: URL) -> Kind {
        var info = stat()
        guard lstat(url.path, &info) == 0 else { return errno == ENOENT ? .missing : .other }
        switch info.st_mode & S_IFMT {
        case S_IFDIR: return .directory
        case S_IFREG: return .regular
        default: return .other
        }
    }

    /// Cỡ và SHA-256 của chính file này, từ chối symlink.
    private static func entry(of url: URL, name: String) -> Entry? {
        let input = open(url.path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK)
        guard input >= 0 else { return nil }
        defer { close(input) }
        var info = stat()
        guard fstat(input, &info) == 0, info.st_mode & S_IFMT == S_IFREG else { return nil }
        var hasher = SHA256()
        var size: Int64 = 0
        var buffer = [UInt8](repeating: 0, count: 1 << 20)
        while true {
            let count = read(input, &buffer, buffer.count)
            if count < 0 { return nil }
            if count == 0 { break }
            hasher.update(data: Data(buffer[0..<count]))
            size += Int64(count)
        }
        return Entry(name: name, size: size, sha256: hasher.finalize().map { String(format: "%02x", $0) }.joined())
    }

    /// Bản đã dựng nếu còn nguyên vẹn, đúng khóa và đúng danh sách file.
    private static func intact(_ folder: URL, revision: Int, layout: Int, expected: [String]) -> [URL]? {
        let manifest = folder.appendingPathComponent("manifest.json")
        let files = folder.appendingPathComponent("files")
        guard kind(folder) == .directory, kind(manifest) == .regular, kind(files) == .directory,
              let data = try? Data(contentsOf: manifest),
              let stored = try? JSONDecoder().decode(Manifest.self, from: data),
              stored.revision == revision, stored.layout == layout,
              stored.files.map(\.name) == expected,
              let present = try? FileManager.default.contentsOfDirectory(atPath: files.path),
              present.sorted() == expected
        else { return nil }
        var urls: [URL] = []
        for item in stored.files {
            let url = files.appendingPathComponent(item.name)
            guard entry(of: url, name: item.name) == item else { return nil }
            urls.append(url)
        }
        return urls
    }

    /// Thư mục gốc phải là thư mục thật. Thứ khác ở đó không phải của app: gỡ chính nó, không đi theo.
    private static func prepare(_ root: URL) throws {
        let fm = FileManager.default
        switch kind(root) {
        case .directory: return
        case .missing: break
        default: try fm.removeItem(at: root)
        }
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
    }

    static func files(batch: Batch, store: BatchStore, progress: (@Sendable (Double) -> Void)?) async throws -> [URL] {
        let fm = FileManager.default
        let root = await store.driveCacheDir(batchID: batch.id)
        try prepare(root)
        let layout = PaperFit.layoutVersion
        let key = "r\(batch.revision)-l\(layout)"
        // Thư mục này chỉ của cache. `removeItem` gỡ symlink, không đi theo.
        for name in (try? fm.contentsOfDirectory(atPath: root.path)) ?? [] where name != key {
            try? fm.removeItem(at: root.appendingPathComponent(name))
        }
        let final = root.appendingPathComponent(key)
        let expected = BatchExporter.fileNames(of: batch)
        if let cached = intact(final, revision: batch.revision, layout: layout, expected: expected) {
            progress?(1)
            return cached
        }
        if kind(final) != .missing { try fm.removeItem(at: final) }

        // Đổi tên sau khi xong nên không bao giờ có cache dở.
        let working = root.appendingPathComponent(".tmp-\(UUID().uuidString)")
        defer { try? fm.removeItem(at: working) }
        let rendered = try await BatchExporter.render(batch: batch, store: store, into: working.appendingPathComponent("files"), progress: progress)
        let entries = try rendered.map { url -> Entry in
            guard let item = entry(of: url, name: url.lastPathComponent) else { throw SmartDocError.invalidImage }
            return item
        }
        let manifest = Manifest(revision: batch.revision, layout: layout, files: entries)
        try AtomicFile.write(try JSONEncoder().encode(manifest), to: working.appendingPathComponent("manifest.json"))
        try fm.moveItem(at: working, to: final)
        return entries.map { final.appendingPathComponent("files").appendingPathComponent($0.name) }
    }
}
