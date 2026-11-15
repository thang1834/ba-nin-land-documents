import CryptoKit
import Foundation
import CoreGraphics

/// Giữ nguyên byte PDF đã gửi cho mỗi revision.
///
/// PDF mang thời điểm tạo và mã ngẫu nhiên, nên dựng lại cùng nội dung ra MD5 khác và Drive sẽ coi là
/// trùng tên khác nội dung. Dùng lại đúng file thì bấm lại và Thử lại vẫn so trùng đúng.
///
/// Nằm trong thư mục riêng của lô, xóa cùng lô, chỉ giữ revision này. Manifest ghi lúc dựng là thứ
/// quyết định: file phải là file thường, đúng cỡ, đúng hash. Sai thì dựng lại, không gửi.
/// Khớp manifest vẫn chưa đủ: bản cũ có thể đã ghi nhận một PDF thiếu, nên PDF còn phải mở được và đủ trang.
///
/// Byte chỉ cần giữ tới khi gửi xong. Lô đã có đủ trên Drive thì `release` ghi MD5 của từng PDF vào `sent.json` rồi xóa
/// PDF (một lô vài trăm MB): bấm gửi lại cùng revision thì dựng lại, và file trên Drive mang MD5 đã ghi vẫn được nhận là
/// "đã có" (`sentChecksums`, `DriveTreeFile.sent`).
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
        var jpegChecked: Bool? = nil
    }

    /// MD5 của các PDF đã gửi xong cho đúng revision và cách dựng này. Một tên có thể mang nhiều MD5: gửi lại sau khi đã
    /// xóa PDF là dựng lại, ra byte khác cho cùng nội dung.
    struct Sent: Codable, Equatable {
        let revision: Int
        let layout: Int
        var files: [String: [String]]
    }

    static let sentName = "sent.json"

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
    private static func intact(_ folder: URL, revision: Int, layout: Int, expected: [String]) -> (files: [URL], manifest: Manifest)? {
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
        return (urls, stored)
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

    // Generated JPEG pages draw one raster object. Compare the encoded image rather than the
    // PDF creation timestamp. An unknown structure must be rendered again.
    private static func jpegImageDigest(_ page: CGPDFPage?) -> Data? {
        guard let dictionary = page?.dictionary else { return nil }
        var resources: CGPDFDictionaryRef?, objects: CGPDFDictionaryRef?
        guard CGPDFDictionaryGetDictionary(dictionary, "Resources", &resources), let resources,
              CGPDFDictionaryGetDictionary(resources, "XObject", &objects), let objects else { return nil }
        final class Box { var digests: [Data] = [] }
        let box = Box()
        CGPDFDictionaryApplyBlock(objects, { _, object, _ in
            var stream: CGPDFStreamRef?
            guard CGPDFObjectGetValue(object, .stream, &stream), let stream,
                  let dictionary = CGPDFStreamGetDictionary(stream) else { return true }
            var kind: UnsafePointer<CChar>?
            guard CGPDFDictionaryGetName(dictionary, "Subtype", &kind), let kind, String(cString: kind) == "Image" else { return true }
            var format = CGPDFDataFormat.raw
            guard let bytes = CGPDFStreamCopyData(stream, &format) else { return true }
            var hash = SHA256()
            hash.update(data: Data([UInt8(format.rawValue)]))
            hash.update(data: bytes as Data)
            box.digests.append(Data(hash.finalize()))
            return true
        }, nil)
        return box.digests.count == 1 ? box.digests[0] : nil
    }

    private static func damagedFiles(batch: Batch, files: [URL]) -> Set<String> {
        var pages: [String: Int] = [:]
        for record in batch.cases {
            guard let serial = record.serial else { continue }
            for kind in DocumentKind.allCases { pages[Naming.fileName(serial: serial, kind: kind)] = record.pages(kind).count }
        }
        return Set(files.filter { url in
            guard let bytes = try? Data(contentsOf: url, options: .mappedIfSafe) else { return true }
            return ScanImport.appearsToBeAnIncompletePDF(bytes) || CGPDFDocument(url as CFURL)?.numberOfPages != pages[url.lastPathComponent]
        }.map(\.lastPathComponent))
    }

    private static func changedJPEGFiles(batch: Batch, store: BatchStore, files: [URL], probe: URL) async throws -> Set<String> {
        var changed = Set<String>()
        let byName = Dictionary(uniqueKeysWithValues: files.map { ($0.lastPathComponent, $0) })
        for record in batch.cases {
            guard let serial = record.serial else { continue }
            for kind in DocumentKind.allCases {
                let name = Naming.fileName(serial: serial, kind: kind)
                guard let old = byName[name] else { continue }
                let pages = record.pages(kind)
                let oldPDF = CGPDFDocument(old as CFURL)
                for (index, page) in pages.enumerated() where ["jpg", "jpeg"].contains((page.file as NSString).pathExtension.lowercased()) {
                    let url = await store.pageURL(batchID: batch.id, page: page)
                    let src = PDFComposer.Source.page(url: url, rotation: page.rotation, enhancement: page.enhancement, fit: page.fitsPaper(in: kind))
                    try PDFComposer.write([src], to: probe) { _ in SmartDocError.unreadableExportPage(name, index + 1) }
                    let now = CGPDFDocument(probe as CFURL)
                    let oldDigest = jpegImageDigest(oldPDF?.page(at: index + 1))
                    if oldDigest == nil || oldDigest != jpegImageDigest(now?.page(at: 1)) { changed.insert(name) }
                }
            }
        }
        return changed
    }

    private static func key(revision: Int, layout: Int) -> String { "r\(revision)-l\(layout)" }

    /// Sổ MD5 đã gửi, chỉ khi là file thường và đúng revision, đúng cách dựng.
    private static func sent(in root: URL, revision: Int, layout: Int) -> Sent? {
        let url = root.appendingPathComponent(sentName)
        guard kind(url) == .regular, let data = try? Data(contentsOf: url),
              let stored = try? JSONDecoder().decode(Sent.self, from: data),
              stored.revision == revision, stored.layout == layout else { return nil }
        return stored
    }

    /// Bỏ mọi thứ không thuộc revision và cách dựng này: PDF của bản cũ, sổ MD5 của bản cũ. `removeItem` gỡ symlink,
    /// không đi theo. `keepWorking`: để yên thư mục `.tmp-…` của một lượt dựng có thể đang chạy.
    private static func clearStale(_ root: URL, revision: Int, layout: Int, keepWorking: Bool) {
        let fm = FileManager.default
        let key = key(revision: revision, layout: layout)
        for name in (try? fm.contentsOfDirectory(atPath: root.path)) ?? [] where name != key {
            if name == sentName, sent(in: root, revision: revision, layout: layout) != nil { continue }
            if keepWorking, name.hasPrefix(".tmp-") { continue }
            try? fm.removeItem(at: root.appendingPathComponent(name))
        }
    }

    /// MD5 các bản đã gửi xong của từng PDF (theo tên file) cho đúng bản hiện tại của lô. File cùng tên trên Drive mang một
    /// trong các MD5 này là cùng nội dung, dù PDF vừa dựng lại ra byte khác.
    static func sentChecksums(batch: Batch, store: BatchStore) async -> [String: Set<String>] {
        let root = await store.driveCacheDir(batchID: batch.id)
        guard kind(root) == .directory,
              let stored = sent(in: root, revision: batch.revision, layout: PaperFit.layoutVersion) else { return [:] }
        return stored.files.mapValues(Set.init)
    }

    /// Lô đã có đủ trên Drive ở đúng `revision` và `layout`: ghi MD5 của từng PDF vào sổ rồi xóa PDF. Không ghi được sổ thì
    /// giữ nguyên PDF. PDF không còn khớp manifest lúc dựng thì không ghi MD5 của nó.
    static func release(batchID: UUID, revision: Int, layout: Int, store: BatchStore) async {
        let fm = FileManager.default
        let root = await store.driveCacheDir(batchID: batchID)
        let folder = root.appendingPathComponent(key(revision: revision, layout: layout))
        let files = folder.appendingPathComponent("files")
        guard kind(root) == .directory, kind(folder) == .directory, kind(files) == .directory,
              let data = try? Data(contentsOf: folder.appendingPathComponent("manifest.json")),
              let stored = try? JSONDecoder().decode(Manifest.self, from: data),
              stored.revision == revision, stored.layout == layout else { return }
        var ledger = sent(in: root, revision: revision, layout: layout) ?? Sent(revision: revision, layout: layout, files: [:])
        for item in stored.files {
            let url = files.appendingPathComponent(item.name)
            guard entry(of: url, name: item.name) == item, let md5 = try? DriveUploader.md5(of: url) else { continue }
            if ledger.files[item.name]?.contains(md5) != true { ledger.files[item.name, default: []].append(md5) }
        }
        guard let encoded = try? JSONEncoder().encode(ledger),
              (try? AtomicFile.write(encoded, to: root.appendingPathComponent(sentName))) != nil else { return }
        try? fm.removeItem(at: folder)
    }

    /// Dọn lúc mở app: bỏ PDF của bản cũ (lô đã sửa sau lần gửi, hay cách dựng đã đổi) vì không lượt gửi nào dùng lại được;
    /// PDF của đúng bản đã có đủ trên Drive thì `release`. PDF dựng rồi mà chưa gửi xong thì giữ để gửi tiếp.
    static func trim(_ batch: Batch, store: BatchStore) async {
        guard !batch.isLandForm else { return }
        let root = await store.driveCacheDir(batchID: batch.id)
        guard kind(root) == .directory else { return }
        let layout = PaperFit.layoutVersion
        clearStale(root, revision: batch.revision, layout: layout, keepWorking: true)
        if batch.uploadedRevision == batch.revision, batch.uploadedLayout == layout {
            await release(batchID: batch.id, revision: batch.revision, layout: layout, store: store)
        }
    }

    static func files(batch: Batch, store: BatchStore, progress: (@Sendable (Double) -> Void)?) async throws -> [URL] {
        // Lô đơn chưa tải lên Drive: từ chối trước khi đụng tới thư mục cache.
        try LandFormExport.refuseFlat(batch)
        let fm = FileManager.default
        let root = await store.driveCacheDir(batchID: batch.id)
        try prepare(root)
        let layout = PaperFit.layoutVersion
        let key = key(revision: batch.revision, layout: layout)
        // Thư mục này chỉ của cache.
        clearStale(root, revision: batch.revision, layout: layout, keepWorking: false)
        let final = root.appendingPathComponent(key)
        let expected = BatchExporter.fileNames(of: batch)
        var preserve: [String: URL] = [:]
        var migrating = false
        if let cached = intact(final, revision: batch.revision, layout: layout, expected: expected) {
            var changed = damagedFiles(batch: batch, files: cached.files)
            if cached.manifest.jpegChecked != true {
                let probe = fm.temporaryDirectory.appendingPathComponent("SmartDoc-validate-" + UUID().uuidString + ".pdf")
                defer { try? fm.removeItem(at: probe) }
                changed.formUnion(try await changedJPEGFiles(batch: batch, store: store, files: cached.files, probe: probe))
            }
            if changed.isEmpty {
                if cached.manifest.jpegChecked != true {
                    var checked = cached.manifest
                    checked.jpegChecked = true
                    try? AtomicFile.write(try JSONEncoder().encode(checked), to: final.appendingPathComponent("manifest.json"))
                }
                progress?(1)
                return cached.files
            }
            preserve = Dictionary(uniqueKeysWithValues: cached.files.filter { !changed.contains($0.lastPathComponent) }.map { ($0.lastPathComponent, $0) })
            migrating = true
        } else if kind(final) != .missing { try fm.removeItem(at: final) }

        // Đổi tên sau khi xong nên không bao giờ có cache dở.
        let working = root.appendingPathComponent(".tmp-\(UUID().uuidString)")
        defer { try? fm.removeItem(at: working) }
        let rendered = try await BatchExporter.render(batch: batch, store: store, into: working.appendingPathComponent("files"), progress: progress)
        for url in rendered {
            if let old = preserve[url.lastPathComponent] {
                try fm.removeItem(at: url)
                try fm.copyItem(at: old, to: url)
            }
        }
        let entries = try rendered.map { url -> Entry in
            guard let item = entry(of: url, name: url.lastPathComponent) else { throw SmartDocError.outputNotWritten(url.lastPathComponent) }
            return item
        }
        let manifest = Manifest(revision: batch.revision, layout: layout, files: entries, jpegChecked: true)
        try AtomicFile.write(try JSONEncoder().encode(manifest), to: working.appendingPathComponent("manifest.json"))
        if migrating {
            guard renamex_np(working.path, final.path, UInt32(RENAME_SWAP)) == 0 else {
                throw POSIXError(POSIXErrorCode(rawValue: errno) ?? .EIO)
            }
        } else {
            try fm.moveItem(at: working, to: final)
        }
        return entries.map { final.appendingPathComponent("files").appendingPathComponent($0.name) }
    }
}
