import Foundation

/// Chép bản đồ từ app Tệp vào kho bản đồ của app, giữ đúng cách xếp thư mục mà danh mục bản đồ hiểu (như bản Mac):
/// `<gốc>/<xã>/…/*.dgn` và sổ cấp giấy `<gốc>/<xã>.xlsx`.
///
/// - Thư mục có file .dgn nằm thẳng bên trong (và không có sổ .xlsx) là thư mục một xã: chép thành `<gốc>/<tên thư mục>`.
/// - Thư mục khác là thư mục bản đồ gốc (các thư mục xã, sổ .xlsx): chép từng thứ bên trong vào gốc.
/// - File .dgn, .xlsx chọn lẻ vào thẳng gốc.
///
/// Chỉ chép file .dgn (mọi tầng) và .xlsx (tầng gốc); ảnh nền, bản sao lưu và file khác bỏ qua. File trùng tên thì thay
/// bằng bản mới: chỉ mục thấy kích thước, ngày sửa khác nên đọc lại tờ đó. File trên iCloud chưa tải về thì tải qua
/// `NSFileCoordinator`.
enum MapImport {
    struct Outcome: Sendable {
        var copied = 0
        var failed = 0
        var firstError: String?
    }

    /// Kho bản đồ: Application Support/SmartDoc/Maps, cạnh kho lô của `PhoneModel`. Chỉ mục nằm ở MapIndex bên cạnh.
    static let root: URL = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("SmartDoc/Maps", isDirectory: true)
    static let cacheFolder: URL = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        .appendingPathComponent("SmartDoc/MapIndex", isDirectory: true)

    /// Tạo thư mục gốc, không sao lưu lên iCloud.
    static func prepareRoot() {
        var root = Self.root
        try? FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try? root.setResourceValues(values)
        var cache = Self.cacheFolder
        try? FileManager.default.createDirectory(at: cache, withIntermediateDirectories: true)
        try? cache.setResourceValues(values)
    }

    static func copy(_ picked: [URL], progress: @escaping @Sendable (_ done: Int, _ total: Int) -> Void) -> Outcome {
        prepareRoot()
        let root = Self.root
        // Gom việc trước để báo tiến độ theo số file.
        var jobs: [(source: URL, target: URL)] = []
        var scoped: [URL] = []
        defer { scoped.forEach { $0.stopAccessingSecurityScopedResource() } }
        for url in picked {
            if url.startAccessingSecurityScopedResource() { scoped.append(url) }
            if isFolder(url) {
                let children = entries(of: url)
                let hasSheets = children.contains { !isFolder($0) && isSheet($0) }
                let hasRegisters = children.contains { !isFolder($0) && isRegister($0) }
                if hasSheets && !hasRegisters {
                    jobs += sheets(under: url, into: root.appendingPathComponent(name(of: url), isDirectory: true))
                } else {
                    for child in children {
                        if isFolder(child) {
                            jobs += sheets(under: child, into: root.appendingPathComponent(name(of: child), isDirectory: true))
                        } else if isSheet(child) || isRegister(child) {
                            jobs.append((child, root.appendingPathComponent(name(of: child))))
                        }
                    }
                }
            } else if isSheet(url) || isRegister(url) {
                jobs.append((url, root.appendingPathComponent(name(of: url))))
            }
        }

        var outcome = Outcome()
        progress(0, jobs.count)
        let coordinator = NSFileCoordinator()
        for (done, job) in jobs.enumerated() {
            var coordinationError: NSError?
            var copyError: Error?
            coordinator.coordinate(readingItemAt: job.source, options: [.withoutChanges], error: &coordinationError) { source in
                do {
                    try FileManager.default.createDirectory(at: job.target.deletingLastPathComponent(), withIntermediateDirectories: true)
                    if FileManager.default.fileExists(atPath: job.target.path) {
                        try FileManager.default.removeItem(at: job.target)
                    }
                    try FileManager.default.copyItem(at: source, to: job.target)
                } catch {
                    copyError = error
                }
            }
            if let error = coordinationError ?? copyError {
                outcome.failed += 1
                if outcome.firstError == nil { outcome.firstError = "\(name(of: job.source)): \(error.localizedDescription)" }
            } else {
                outcome.copied += 1
            }
            progress(done + 1, jobs.count)
        }
        return outcome
    }

    /// Xoá một tờ, và các thư mục cha thành trống (trừ gốc).
    static func remove(relativePath: String) {
        let root = Self.root.standardizedFileURL
        var url = root.appendingPathComponent(relativePath)
        try? FileManager.default.removeItem(at: url)
        url = url.deletingLastPathComponent().standardizedFileURL
        while url.path.count > root.path.count, url.path.hasPrefix(root.path),
              let left = try? FileManager.default.contentsOfDirectory(atPath: url.path),
              left.allSatisfy({ $0.hasPrefix(".") }) {
            try? FileManager.default.removeItem(at: url)
            url = url.deletingLastPathComponent().standardizedFileURL
        }
    }

    static func removeAll() {
        try? FileManager.default.removeItem(at: root)
        try? FileManager.default.removeItem(at: cacheFolder)
        prepareRoot()
    }

    // MARK: Nội bộ

    /// Mọi file .dgn dưới `folder` (đệ quy), kèm chỗ chép tới dưới `target`.
    private static func sheets(under folder: URL, into target: URL) -> [(URL, URL)] {
        var result: [(URL, URL)] = []
        for child in entries(of: folder) {
            if isFolder(child) {
                result += sheets(under: child, into: target.appendingPathComponent(name(of: child), isDirectory: true))
            } else if isSheet(child) {
                result.append((child, target.appendingPathComponent(name(of: child))))
            }
        }
        return result
    }

    /// Các mục trong thư mục, bỏ mục ẩn. File trên iCloud chưa tải về hiện dưới dạng ".<tên>.icloud": trả về tên thật
    /// để `NSFileCoordinator` tải về khi chép.
    private static func entries(of folder: URL) -> [URL] {
        let names = (try? FileManager.default.contentsOfDirectory(atPath: folder.path)) ?? []
        return names.compactMap { name -> URL? in
            if name.hasPrefix("."), name.hasSuffix(".icloud") {
                let real = String(name.dropFirst().dropLast(".icloud".count))
                return real.isEmpty || real.hasPrefix(".") ? nil : folder.appendingPathComponent(real)
            }
            guard !name.hasPrefix("."), !name.hasPrefix("~$") else { return nil }
            return folder.appendingPathComponent(name)
        }
        .sorted { $0.lastPathComponent.localizedStandardCompare($1.lastPathComponent) == .orderedAscending }
    }

    private static func isFolder(_ url: URL) -> Bool {
        var folder: ObjCBool = false
        return FileManager.default.fileExists(atPath: url.path, isDirectory: &folder) && folder.boolValue
    }

    private static func isSheet(_ url: URL) -> Bool { url.pathExtension.lowercased() == "dgn" }
    private static func isRegister(_ url: URL) -> Bool { url.pathExtension.lowercased() == "xlsx" }

    /// Tên mục, NFC (tên trên iCloud và ổ ngoài có thể là NFD).
    private static func name(of url: URL) -> String { url.lastPathComponent.precomposedStringWithCanonicalMapping }
}
