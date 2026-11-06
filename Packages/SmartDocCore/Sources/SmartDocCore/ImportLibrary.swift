import CoreGraphics
import CryptoKit
import Foundation

public struct ImportedFile: Codable, Hashable, Sendable {
    /// Tên trong thư viện.
    public let name: String
    /// Tên ở nguồn, NFC. Khác `name` khi trùng tên khác nội dung.
    public let originalName: String
    public let sha256: String
    public let size: Int64
}

public struct ImportedLot: Codable, Identifiable, Hashable, Sendable {
    public static let currentSchema = 1

    public var schema: Int
    public let id: UUID
    public var name: String
    public let createdAt: Date
    public var updatedAt: Date
    public var files: [ImportedFile]
}

public struct ImportLoadResult: Sendable {
    public let lots: [ImportedLot]
    /// Thư mục có manifest không dùng được; được giữ nguyên để phục hồi.
    public let damaged: [URL]
    /// Lý do chưa dùng được cả thư viện. Thử lại bằng cách đọc lại hoặc nhập lại.
    public let problem: String?
}

public struct ImportPlan: Sendable {
    public enum Kind: Sendable { case folder, zip, loose }

    public struct Source: Sendable {
        public let kind: Kind
        public let url: URL
        public let lotName: String
        public let files: [URL]
    }

    public var sources: [Source] = []
    public var skippedFiles = 0
    public var skippedFolders = 0
}

/// Xem một thư mục do người dùng chọn gồm những gì. Chỉ đọc, chỉ xét một cấp con.
public enum ImportScanner {
    private static let keys: [URLResourceKey] = [.isDirectoryKey, .isRegularFileKey, .isSymbolicLinkKey]

    private struct Listing {
        var pdfs: [URL] = []
        var zips: [URL] = []
        var folders: [URL] = []
        var others = 0
    }

    private static func list(_ folder: URL) throws -> Listing {
        let entries = try FileManager.default
            .contentsOfDirectory(at: folder, includingPropertiesForKeys: keys, options: [.skipsHiddenFiles])
            .sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
        var listing = Listing()
        for url in entries {
            let values = try? url.resourceValues(forKeys: Set(keys))
            if values?.isSymbolicLink == true {
                listing.others += 1
            } else if values?.isDirectory == true {
                listing.folders.append(url)
            } else if values?.isRegularFile != true {
                // FIFO, socket, thiết bị: mở ra có thể chờ mãi.
                listing.others += 1
            } else {
                switch url.pathExtension.lowercased() {
                case "pdf": listing.pdfs.append(url)
                case "zip": listing.zips.append(url)
                default: listing.others += 1
                }
            }
        }
        return listing
    }

    public static func plan(folder: URL) throws -> ImportPlan {
        let top = try list(folder)
        var plan = ImportPlan()
        plan.skippedFiles = top.others
        var lots: [ImportPlan.Source] = []
        for sub in top.folders {
            guard let inner = try? list(sub), !inner.pdfs.isEmpty else {
                plan.skippedFolders += 1
                continue
            }
            plan.skippedFiles += inner.others + inner.zips.count
            plan.skippedFolders += inner.folders.count
            lots.append(.init(kind: .folder, url: sub, lotName: Naming.sanitizedBatchName(sub.lastPathComponent), files: inner.pdfs))
        }
        // Thư mục trước ZIP: ZIP thường là bản nén của chính thư mục cùng tên.
        let zips = top.zips.map {
            ImportPlan.Source(kind: .zip, url: $0, lotName: Naming.sanitizedBatchName($0.deletingPathExtension().lastPathComponent), files: [])
        }
        if !top.pdfs.isEmpty {
            if lots.isEmpty, zips.isEmpty {
                lots.append(.init(kind: .folder, url: folder, lotName: Naming.sanitizedBatchName(folder.lastPathComponent), files: top.pdfs))
            } else {
                lots.append(.init(kind: .loose, url: folder, lotName: ImportLibrary.looseLotName, files: top.pdfs))
            }
        }
        plan.sources = lots + zips
        return plan
    }
}

public struct ImportReport: Sendable, Equatable {
    public var lotsAdded = 0
    public var lotsUpdated = 0
    public var filesAdded = 0
    /// Đã có trong thư viện, không chép lại.
    public var duplicates = 0
    /// Trùng tên khác nội dung: giữ cả hai, bản mới có tên khác.
    public var renamed = 0
    /// PDF hỏng, không có trang, có mật khẩu hoặc không đọc được.
    public var unreadable = 0
    public var skippedFiles = 0
    public var skippedFolders = 0
    public var skippedZips = 0
    /// Lô có thêm file, theo thứ tự xử lý.
    public var lotIDs: [UUID] = []
    /// Dừng giữa chừng; các lô trước đó đã chốt và nhập lại không bị nhân bản.
    public var failure: String?
    public var stoppedByStorage = false

    public init() {}
}

/// Bản sao PDF của dữ liệu cũ, độc lập với nguồn sau khi nhập.
///
/// Chốt theo từng lô: chép vào staging, đổi tên vào `files/`, thay `lot.json` nguyên tử sau cùng.
/// Manifest là thứ quyết định: file không có trong manifest được dọn khi mở lại.
///
/// Mọi đường trong thư viện được kiểm bằng `lstat`: không dọn, không ghi qua symlink.
/// Khởi tạo không đụng đĩa, nên thư viện lỗi không làm hỏng phần quét của app.
public actor ImportLibrary {
    public typealias Fault = @Sendable (String) throws -> Void

    public static let looseLotName = "PDF rời"
    /// Chừa lại cho máy và cho lô đang quét.
    public static let minimumFreeBytes: Int64 = 200 * 1024 * 1024

    public let root: URL
    private let fm = FileManager.default
    private var lots: [UUID: ImportedLot] = [:]
    private var damaged: [URL] = []
    private var fault: Fault?
    private var capacity: (@Sendable () -> Int64?)?

    private static let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        e.dateEncodingStrategy = .iso8601
        return e
    }()

    private static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return d
    }()

    public init(root: URL) {
        self.root = root
    }

    /// Chỉ dùng trong test. Điểm: stage, stageZip, beforeMove, beforeManifest, afterManifest.
    public func setFaultInjector(_ fault: Fault?) { self.fault = fault }

    /// Chỉ dùng trong test: thay số dung lượng còn trống.
    public func setAvailableCapacity(_ value: (@Sendable () -> Int64?)?) { capacity = value }

    private func inject(_ point: String) throws { try fault?(point) }

    private var lotsDir: URL { root.appendingPathComponent("lots") }
    private var stagingDir: URL { root.appendingPathComponent(".staging") }
    private func lotDir(_ id: UUID) -> URL { lotsDir.appendingPathComponent(id.uuidString) }
    private func manifest(_ id: UUID) -> URL { lotDir(id).appendingPathComponent("lot.json") }
    public func filesFolder(lotID: UUID) -> URL { lotDir(lotID).appendingPathComponent("files") }

    // MARK: Đọc và khôi phục

    private enum Entry { case missing, directory, regular, other }

    /// Loại của chính đường dẫn, không đi theo symlink.
    private func entry(_ url: URL) -> Entry {
        var info = stat()
        guard lstat(url.path, &info) == 0 else { return errno == ENOENT ? .missing : .other }
        switch info.st_mode & S_IFMT {
        case S_IFDIR: return .directory
        case S_IFREG: return .regular
        default: return .other
        }
    }

    /// Tạo khi cần. Thứ gì khác thư mục thật ở các đường gốc đều bị từ chối, thử lại được.
    private func prepareStore() throws {
        for dir in [root, lotsDir, stagingDir] {
            switch entry(dir) {
            case .directory: continue
            case .missing:
                do {
                    try fm.createDirectory(at: dir, withIntermediateDirectories: true)
                } catch {
                    throw SmartDocError.libraryUnavailable
                }
            default: throw SmartDocError.libraryUnavailable
            }
        }
        var url = root
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? url.setResourceValues(values)
    }

    /// Kiểm ngay trước khi ghi: lô đang giữ trong bộ nhớ có thể đã bị thay trên đĩa.
    private func requireWritable(lot id: UUID, existing: Bool) throws {
        try prepareStore()
        if existing {
            guard entry(lotDir(id)) == .directory, entry(manifest(id)) == .regular,
                  [.directory, .missing].contains(entry(filesFolder(lotID: id))) else { throw SmartDocError.damagedManifest }
        } else {
            guard entry(lotDir(id)) == .missing else { throw SmartDocError.damagedManifest }
        }
    }

    private static func isSafeName(_ name: String) -> Bool {
        !name.isEmpty && !name.hasPrefix(".") && !name.contains("/") && !name.contains("\0")
            && name.lowercased().hasSuffix(".pdf")
    }

    /// Nil nếu manifest không dùng được. Kiểm trước mọi lần dọn file.
    private func decodeLot(_ id: UUID) -> ImportedLot? {
        guard let data = try? Data(contentsOf: manifest(id)),
              let lot = try? Self.decoder.decode(ImportedLot.self, from: data),
              lot.schema <= ImportedLot.currentSchema, lot.id == id,
              lot.files.allSatisfy({ Self.isSafeName($0.name) }),
              Set(lot.files.map { $0.name.lowercased() }).count == lot.files.count
        else { return nil }
        return lot
    }

    private var sortedLots: [ImportedLot] {
        lots.values.sorted { $0.name.localizedStandardCompare($1.name) == .orderedAscending }
    }

    /// Lô có chỗ nào không phải thư mục hay file thật thì không được đụng tới.
    private func isIntact(_ lot: ImportedLot) -> Bool {
        let folder = filesFolder(lotID: lot.id)
        guard [.directory, .missing].contains(entry(folder)) else { return false }
        return lot.files.allSatisfy { [.regular, .missing].contains(entry(folder.appendingPathComponent($0.name))) }
    }

    /// Đọc thư viện, dọn phần dở của lần chạy trước.
    public func loadAll() -> ImportLoadResult {
        lots = [:]
        damaged = []
        do {
            try prepareStore()
        } catch {
            return ImportLoadResult(lots: [], damaged: [], problem: error.localizedDescription)
        }
        for item in (try? fm.contentsOfDirectory(at: stagingDir, includingPropertiesForKeys: nil)) ?? [] {
            try? fm.removeItem(at: item)
        }
        for dir in (try? fm.contentsOfDirectory(at: lotsDir, includingPropertiesForKeys: nil)) ?? [] {
            guard let id = UUID(uuidString: dir.lastPathComponent) else { continue }
            guard entry(dir) == .directory else {
                damaged.append(dir)
                continue
            }
            switch entry(manifest(id)) {
            case .missing:
                // Lần nhập đầu của lô chưa kịp chốt: nguồn vẫn còn, không có gì để giữ.
                try? fm.removeItem(at: dir)
                continue
            case .regular:
                break
            default:
                damaged.append(dir)
                continue
            }
            guard var lot = decodeLot(id), isIntact(lot) else {
                damaged.append(dir)
                continue
            }
            let folder = filesFolder(lotID: id)
            let listed = Set(lot.files.map(\.name))
            for file in (try? fm.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
            where !listed.contains(file.lastPathComponent) {
                try? fm.removeItem(at: file)
            }
            // File đã mất không được giữ trong chỉ mục, nếu không nhập lại sẽ báo là đã có.
            lot.files.removeAll { entry(folder.appendingPathComponent($0.name)) == .missing }
            lots[id] = lot
        }
        return ImportLoadResult(lots: sortedLots, damaged: damaged, problem: nil)
    }

    // MARK: Nhập

    private struct Staged {
        let url: URL
        let originalName: String
        let sha256: String
        let size: Int64
    }

    private static func key(sha256: String, name: String) -> String { sha256 + "|" + name.lowercased() }

    private static func key(_ file: ImportedFile) -> String { key(sha256: file.sha256, name: file.originalName) }

    private static func lotKey(_ name: String) -> String { name.precomposedStringWithCanonicalMapping.lowercased() }

    /// Trùng xét trong từng lô: hai lô khác tên có thể cùng một GT, mỗi lô phải mở được bản của mình.
    private func knownKeys() -> [String: Set<String>] {
        var known: [String: Set<String>] = [:]
        for lot in lots.values { known[Self.lotKey(lot.name), default: []].formUnion(lot.files.map { Self.key($0) }) }
        return known
    }

    /// Thư mục nguồn vừa đổi tên: lô tên mới trùng khít một lô cũ mà lô cũ không còn trong lần chọn này.
    /// Nếu cả hai cùng có mặt ở nguồn thì là hai lô thật, phải giữ cả hai.
    private func isRenamedSource(_ staged: [Staged], lotKey: String, planned: Set<String>) -> Bool {
        guard !lots.values.contains(where: { Self.lotKey($0.name) == lotKey }) else { return false }
        let incoming = Set(staged.map { Self.key(sha256: $0.sha256, name: $0.originalName) })
        return lots.values.contains { lot in
            !planned.contains(Self.lotKey(lot.name)) && Set(lot.files.map { Self.key($0) }) == incoming
        }
    }

    private static func isViewablePDF(_ url: URL) -> Bool {
        guard let document = CGPDFDocument(url as CFURL) else { return false }
        if document.isEncrypted, !document.isUnlocked { return false }
        return document.numberOfPages > 0
    }

    private static func isOutOfSpace(_ error: Error) -> Bool {
        if let error = error as? SmartDocError { return error == .storageFull }
        let ns = error as NSError
        if ns.domain == NSPOSIXErrorDomain, ns.code == Int(ENOSPC) { return true }
        if ns.domain == NSCocoaErrorDomain, ns.code == NSFileWriteOutOfSpaceError { return true }
        if let underlying = ns.userInfo[NSUnderlyingErrorKey] as? Error { return isOutOfSpace(underlying) }
        return false
    }

    private func requireCapacity(_ bytes: Int64) throws {
        let available: Int64?
        if let capacity {
            available = capacity()
        } else {
            let values = try? root.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey])
            available = values?.volumeAvailableCapacityForImportantUsage
        }
        if let available, available < bytes + Self.minimumFreeBytes { throw SmartDocError.storageFull }
    }

    private func size(of url: URL) -> Int64 {
        Int64((try? url.resourceValues(forKeys: [.fileSizeKey]))?.fileSize ?? 0)
    }

    /// Chép và băm chính các byte đã ghi, nên nguồn có đổi giữa chừng cũng không lệch.
    /// Trả nil nếu không đọc được nguồn; lỗi ghi được ném ra.
    private func stage(_ source: URL, to target: URL) throws -> (sha256: String, size: Int64)? {
        // O_NONBLOCK: nguồn có thể bị thay bằng FIFO sau khi quét, mở thường sẽ chờ mãi.
        let input = open(source.path, O_RDONLY | O_NOFOLLOW | O_NONBLOCK)
        guard input >= 0 else { return nil }
        defer { close(input) }
        var info = stat()
        guard fstat(input, &info) == 0, info.st_mode & S_IFMT == S_IFREG else { return nil }
        let output = open(target.path, O_WRONLY | O_CREAT | O_EXCL, 0o600)
        guard output >= 0 else { throw AtomicFile.posixError() }
        defer { close(output) }

        var hasher = SHA256()
        var total: Int64 = 0
        var buffer = [UInt8](repeating: 0, count: 1 << 20)
        while true {
            let count = Darwin.read(input, &buffer, buffer.count)
            if count < 0 {
                try? fm.removeItem(at: target)
                return nil
            }
            if count == 0 { break }
            hasher.update(data: Data(buffer[0..<count]))
            var offset = 0
            while offset < count {
                let written = buffer[offset..<count].withUnsafeBytes { Darwin.write(output, $0.baseAddress, $0.count) }
                guard written > 0 else { throw AtomicFile.posixError() }
                offset += written
            }
            total += Int64(count)
        }
        if fcntl(output, F_FULLFSYNC) != 0 {
            guard fsync(output) == 0 else { throw AtomicFile.posixError() }
        }
        return (hasher.finalize().map { String(format: "%02x", $0) }.joined(), total)
    }

    private func commit(_ staged: [Staged], lotName: String, report: inout ImportReport) throws {
        let key = Self.lotKey(lotName)
        let existing = lots.values.first { Self.lotKey($0.name) == key }
        let now = Date()
        var lot = existing ?? ImportedLot(schema: ImportedLot.currentSchema, id: UUID(), name: lotName, createdAt: now, updatedAt: now, files: [])
        let folder = filesFolder(lotID: lot.id)
        var taken = Set(lot.files.map { $0.name.lowercased() })
        var moved: [URL] = []
        var renamed = 0
        try requireWritable(lot: lot.id, existing: existing != nil)
        do {
            try fm.createDirectory(at: folder, withIntermediateDirectories: true)
            try inject("beforeMove")
            for item in staged {
                var name = item.originalName
                var suffix = 2
                while taken.contains(name.lowercased()) {
                    let plain = item.originalName as NSString
                    name = "\(plain.deletingPathExtension) (bản \(suffix)).\(plain.pathExtension)"
                    suffix += 1
                }
                if name != item.originalName { renamed += 1 }
                taken.insert(name.lowercased())
                let target = folder.appendingPathComponent(name)
                try fm.moveItem(at: item.url, to: target)
                moved.append(target)
                lot.files.append(ImportedFile(name: name, originalName: item.originalName, sha256: item.sha256, size: item.size))
            }
            try inject("beforeManifest")
            lot.updatedAt = now
            try AtomicFile.write(try Self.encoder.encode(lot), to: manifest(lot.id))
        } catch {
            for url in moved { try? fm.removeItem(at: url) }
            if existing == nil { try? fm.removeItem(at: lotDir(lot.id)) }
            throw error
        }
        lots[lot.id] = lot
        report.filesAdded += staged.count
        report.renamed += renamed
        if !report.lotIDs.contains(lot.id) {
            report.lotIDs.append(lot.id)
            if existing == nil { report.lotsAdded += 1 } else { report.lotsUpdated += 1 }
        }
        try inject("afterManifest")
    }

    private func importSource(_ source: ImportPlan.Source, planned: Set<String>, known: inout [String: Set<String>],
                              report: inout ImportReport, progress: (Double) -> Void) throws {
        let lotKey = Self.lotKey(source.lotName)
        let work = stagingDir.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at: work, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: work) }

        var files = source.files
        if source.kind == .zip {
            // Chép ZIP, giải nén, rồi chép từng PDF: cần gấp ba, PDF nén gần như không nhỏ đi.
            // Không đọc thẳng từ nguồn: nguồn có thể đổi hoặc bị rút ra giữa chừng.
            try requireCapacity(size(of: source.url) * 3)
            do {
                let archive = work.appendingPathComponent("source.zip")
                guard try stage(source.url, to: archive) != nil else {
                    report.skippedZips += 1
                    return
                }
                try inject("stageZip")
                let extraction = try ZipReader.extractPDFs(zip: archive, into: work.appendingPathComponent("zip"))
                report.skippedFiles += extraction.ignored
                files = extraction.pdfFiles
            } catch {
                if Self.isOutOfSpace(error) { throw SmartDocError.storageFull }
                report.skippedZips += 1
                return
            }
            guard !files.isEmpty else {
                report.skippedZips += 1
                return
            }
        } else {
            try requireCapacity(files.reduce(0) { $0 + size(of: $1) })
        }

        var staged: [Staged] = []
        for (index, url) in files.enumerated() {
            try autoreleasepool {
                defer { progress(Double(index + 1) / Double(files.count)) }
                let target = work.appendingPathComponent(UUID().uuidString + ".pdf")
                guard let copied = try stage(url, to: target) else {
                    report.unreadable += 1
                    return
                }
                try inject("stage")
                let originalName = url.lastPathComponent.precomposedStringWithCanonicalMapping
                let key = Self.key(sha256: copied.sha256, name: originalName)
                if known[lotKey, default: []].contains(key) {
                    report.duplicates += 1
                    try? fm.removeItem(at: target)
                } else if Self.isViewablePDF(target) {
                    known[lotKey, default: []].insert(key)
                    staged.append(Staged(url: target, originalName: originalName, sha256: copied.sha256, size: copied.size))
                } else {
                    report.unreadable += 1
                    try? fm.removeItem(at: target)
                }
            }
        }
        guard !staged.isEmpty else { return }
        if isRenamedSource(staged, lotKey: lotKey, planned: planned) {
            report.duplicates += staged.count
            return
        }
        do {
            try commit(staged, lotName: source.lotName, report: &report)
        } catch {
            // Chưa chốt thì không tính là đã có.
            staged.forEach { known[lotKey]?.remove(Self.key(sha256: $0.sha256, name: $0.originalName)) }
            throw error
        }
    }

    /// Lỗi thư viện và lỗi đọc thư mục được ném ra. Từ khi bắt đầu chép, lỗi nằm trong `failure`
    /// để giữ số liệu các lô đã chốt.
    public func importFolder(_ folder: URL, progress: (@Sendable (Double) -> Void)? = nil) throws -> ImportReport {
        // Luôn đọc lại đĩa: lô giữ trong bộ nhớ từ lần trước có thể đã bị thay.
        let state = loadAll()
        if state.problem != nil { throw SmartDocError.libraryUnavailable }
        let plan = try ImportScanner.plan(folder: folder)
        var report = ImportReport()
        report.skippedFiles = plan.skippedFiles
        report.skippedFolders = plan.skippedFolders
        var known = knownKeys()
        let planned = Set(plan.sources.map { Self.lotKey($0.lotName) })
        let count = Double(max(plan.sources.count, 1))
        for (index, source) in plan.sources.enumerated() {
            do {
                try importSource(source, planned: planned, known: &known, report: &report) { part in
                    progress?((Double(index) + part) / count)
                }
            } catch {
                report.stoppedByStorage = Self.isOutOfSpace(error)
                report.failure = report.stoppedByStorage ? SmartDocError.storageFull.localizedDescription : error.localizedDescription
                break
            }
        }
        return report
    }

    /// Lô đã biết, không đọc lại đĩa.
    public func currentLots() -> [ImportedLot] { sortedLots }
}
