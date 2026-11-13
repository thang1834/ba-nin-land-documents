import CoreGraphics
import CryptoKit
import Foundation

/// PDF của lô đơn dành cho Drive, xếp theo `<thôn>/<mã>/` như bản xuất.
///
/// PDF mang thời điểm tạo, nên dựng lại cùng nội dung ra MD5 khác và Drive sẽ coi là trùng tên khác nội dung. Lô quét
/// giữ byte theo revision (`DriveUploadCache`); lô đơn thì sửa một đơn là lô đổi revision, nên giữ byte theo **nguồn của
/// từng file**: đơn chưa đổi gì gửi lại đúng file cũ và Drive nhận là "đã có", chỉ đơn vừa sửa mới là file mới.
///
/// Nằm trong `drive-cache/forms/` của lô, xóa cùng lô. Mục lục ghi lúc dựng là thứ quyết định: file phải là file thường,
/// đúng cỡ, đúng hash và mở được; sai thì dựng lại. Dựng vào thư mục tạm rồi đổi chỗ nguyên tử, không bao giờ có bản dở.
enum LandFormDriveCache {
    struct Entry: Codable, Equatable {
        /// `<thôn>/<mã>/<tên file>`.
        let path: String
        /// Dấu vân của mọi thứ làm nên file: trang quét và cách dựng, hoặc chữ đã gõ và chữ ký.
        let source: String
        let size: Int64
        let sha256: String
    }

    struct Index: Codable, Equatable {
        let format: Int
        let files: [Entry]
    }

    /// Đổi khi cách tính dấu vân đổi, để mục lục cũ không được dùng nhầm.
    static let format = 1

    /// `exported`: thư mục bản xuất của lô (`Đơn đăng ký/<tên lô>/`) khi lô chưa đổi từ lúc xuất. File nào chưa có trong
    /// bộ nhớ đệm thì lấy đúng file đã xuất thay vì dựng lại: người dùng có thể đã tự chép bản xuất lên Drive, dựng lại sẽ
    /// ra byte khác và Drive báo trùng tên khác nội dung cho cả lô.
    static func files(batch: Batch, store: BatchStore, exported: URL? = nil,
                      progress: (@Sendable (Double) -> Void)?) async throws -> [DriveTreeFile] {
        let fm = FileManager.default
        let root = await store.driveCacheDir(batchID: batch.id).appendingPathComponent("forms", isDirectory: true)
        try prepare(root)
        let current = root.appendingPathComponent("current", isDirectory: true)
        // Thư mục tạm của lượt trước bị dừng giữa chừng.
        for name in (try? fm.contentsOfDirectory(atPath: root.path)) ?? [] where name != "current" {
            try? fm.removeItem(at: root.appendingPathComponent(name))
        }
        let reusable = intact(current)

        let jobs = try LandFormExport.jobs(batch)
        let working = root.appendingPathComponent(".tmp-\(UUID().uuidString)", isDirectory: true)
        defer { try? fm.removeItem(at: working) }
        func place(_ job: LandFormExport.Job, under base: URL) -> URL {
            job.folders.reduce(base.appendingPathComponent("files", isDirectory: true)) {
                $0.appendingPathComponent($1, isDirectory: true)
            }
        }
        var entries: [Entry] = []
        for (index, job) in jobs.enumerated() {
            try Task.checkCancellation()
            let home = place(job, under: working)
            do {
                try fm.createDirectory(at: home, withIntermediateDirectories: true)
            } catch {
                throw ImportLibrary.isOutOfSpace(error) ? SmartDocError.storageFull : SmartDocError.outputNotWritten(job.folderCode)
            }
            let file = home.appendingPathComponent(job.name)
            let source = await fingerprint(job, batch: batch, store: store)
            if let source, let old = reusable[job.path], old.entry.source == source {
                try fm.copyItem(at: old.url, to: file)
            } else if let copy = exportedCopy(job, in: exported) {
                try fm.copyItem(at: copy, to: file)
            } else {
                try await LandFormExport.write(job, batch: batch, store: store, to: file)
            }
            guard let digest = digest(of: file) else { throw SmartDocError.outputNotWritten(job.name) }
            // Không có dấu vân (trang không đọc được) thì ghi rỗng: lượt sau không dùng lại, luôn dựng mới.
            entries.append(Entry(path: job.path, source: source ?? "", size: digest.size, sha256: digest.sha256))
            progress?(Double(index + 1) / Double(max(jobs.count, 1)))
        }
        let index = Index(format: format, files: entries)
        try AtomicFile.write(try JSONEncoder().encode(index), to: working.appendingPathComponent("index.json"))
        if kind(current) == .missing {
            try fm.moveItem(at: working, to: current)
        } else {
            guard renamex_np(working.path, current.path, UInt32(RENAME_SWAP)) == 0 else {
                throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
            }
        }
        // Sau khi đổi chỗ, các file nằm dưới `current`.
        return jobs.map { DriveTreeFile(folders: $0.folders, file: place($0, under: current).appendingPathComponent($0.name)) }
    }

    /// File đã xuất của đúng đơn này, nếu là file thường và mở được.
    private static func exportedCopy(_ job: LandFormExport.Job, in folder: URL?) -> URL? {
        guard let folder else { return nil }
        let url = folder.appendingPathComponent(job.hamlet, isDirectory: true)
            .appendingPathComponent(job.folderCode, isDirectory: true).appendingPathComponent(job.name)
        guard kind(url) == .regular, let document = CGPDFDocument(url as CFURL), document.numberOfPages > 0 else { return nil }
        return url
    }

    // MARK: Dấu vân nguồn

    /// Nil khi không đọc được một trang hay chữ ký: khi đó file luôn được dựng lại, và lỗi đọc trang báo ở bước dựng.
    static func fingerprint(_ job: LandFormExport.Job, batch: Batch, store: BatchStore) async -> String? {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        var hasher = SHA256()
        func add(_ text: String) { hasher.update(data: Data((text + "\n").utf8)) }
        add("v\(format)")
        add(job.path)
        let pages = job.record.pages(job.kind)
        if !pages.isEmpty {
            add("pages")
            for page in pages {
                guard let json = try? encoder.encode(page) else { return nil }
                hasher.update(data: json)
                add("fit=\(page.fitsPaper(in: job.kind))")
                let url = await store.pageURL(batchID: batch.id, page: page)
                guard let file = digest(of: url) else { return nil }
                add(file.sha256)
            }
        } else {
            add("composed")
            guard let form = job.record.form, let json = try? encoder.encode(form) else { return nil }
            hasher.update(data: json)
            if let signature = await store.signatureURL(batchID: batch.id, record: job.record) {
                guard let file = digest(of: signature) else { return nil }
                add("signature=" + file.sha256)
            }
        }
        return hasher.finalize().map { String(format: "%02x", $0) }.joined()
    }

    // MARK: Đĩa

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

    /// Thư mục gốc phải là thư mục thật. Thứ khác ở đó không phải của app: gỡ chính nó, không đi theo.
    private static func prepare(_ root: URL) throws {
        let fm = FileManager.default
        let parent = root.deletingLastPathComponent()
        if kind(parent) != .directory, kind(parent) != .missing { try fm.removeItem(at: parent) }
        switch kind(root) {
        case .directory: return
        case .missing: break
        default: try fm.removeItem(at: root)
        }
        try fm.createDirectory(at: root, withIntermediateDirectories: true)
    }

    /// Cỡ và SHA-256 của chính file này, từ chối symlink.
    static func digest(of url: URL) -> (size: Int64, sha256: String)? {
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
        return (size, hasher.finalize().map { String(format: "%02x", $0) }.joined())
    }

    /// File còn dùng lại được của lượt trước, theo đường dẫn. File nào sai cỡ, sai hash, không mở được thì bỏ.
    private static func intact(_ folder: URL) -> [String: (entry: Entry, url: URL)] {
        let indexURL = folder.appendingPathComponent("index.json")
        guard kind(folder) == .directory, kind(indexURL) == .regular,
              let data = try? Data(contentsOf: indexURL),
              let index = try? JSONDecoder().decode(Index.self, from: data), index.format == format else { return [:] }
        var out: [String: (entry: Entry, url: URL)] = [:]
        let files = folder.appendingPathComponent("files", isDirectory: true)
        for entry in index.files where !entry.source.isEmpty {
            let parts = entry.path.split(separator: "/").map(String.init)
            // Đường dẫn chỉ gồm tên thư mục và tên file, không có ".." hay phần rỗng.
            guard parts.count == 3, !parts.contains(where: { $0.isEmpty || $0 == "." || $0 == ".." }) else { continue }
            let url = parts.reduce(files) { $0.appendingPathComponent($1) }
            guard let now = digest(of: url), now.size == entry.size, now.sha256 == entry.sha256,
                  let document = CGPDFDocument(url as CFURL), document.numberOfPages > 0 else { continue }
            out[entry.path] = (entry, url)
        }
        return out
    }
}

extension BatchExporter {
    /// PDF của lô đơn dành cho Drive, kèm thư mục con của từng file dưới thư mục gốc: `<ngày>/<thôn>_DKDD/<mã>/`, cạnh
    /// thư mục `<ngày>/<thôn>/` của hồ sơ quét. Đơn chưa đổi giữ nguyên byte qua các lần bấm, xem `LandFormDriveCache`.
    /// Chỉ nhận lô đơn; lô quét đi `uploadFiles`.
    /// `exportsTo`: thư mục chứa các lô đơn đã xuất (`<thư mục xuất>/Đơn đăng ký`). Lô chưa đổi từ lúc xuất thì file chưa
    /// có trong bộ nhớ đệm lấy đúng byte của bản xuất.
    public static func formUploadFiles(batch: Batch, store: BatchStore, exportsTo: URL? = nil,
                                       progress: (@Sendable (Double) -> Void)? = nil) async throws -> [DriveTreeFile] {
        guard batch.isLandForm else {
            throw SmartDocError.exportBlocked("Lô \(batch.name) không phải lô đơn.")
        }
        let check = check(batch)
        guard check.canExport else { throw SmartDocError.exportBlocked(check.blockers.joined(separator: " ")) }
        let day = DriveLayout.dayFolderName(for: batch)
        let exported = batch.exportedAt != nil && !batch.changedSinceExport
            ? exportsTo?.appendingPathComponent(Naming.sanitizedBatchName(batch.name), isDirectory: true) : nil
        return try await LandFormDriveCache.files(batch: batch, store: store, exported: exported, progress: progress).map { item in
            guard item.folders.count == 2 else { return item }
            return DriveTreeFile(folders: [day, DriveLayout.formFolderName(hamlet: item.folders[0]), item.folders[1]], file: item.file)
        }
    }
}
