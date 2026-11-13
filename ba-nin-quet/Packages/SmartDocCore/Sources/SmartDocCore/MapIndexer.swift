import Foundation

/// Dựng và giữ chỉ mục tra cứu của một thư mục bản đồ, có bộ nhớ đệm trên đĩa.
///
/// Mỗi lần `load()`: quét lại danh mục, đọc tờ mới hoặc tờ đã đổi (khác kích thước hay ngày sửa), bỏ tờ đã xoá, đọc lại
/// sổ Excel đã đổi; tờ không đổi lấy từ bộ nhớ đệm. Tờ đọc lỗi ghi vào `failures` và không đọc lại chừng nào file chưa
/// đổi. Các tờ đọc song song, tối đa bằng số nhân CPU.
///
/// Toạ độ trong chỉ mục làm tròn tới 0,1 mm (cách bộ nhớ đệm ghi), cả khi vừa đọc từ file, để kết quả không phụ thuộc
/// việc có bộ nhớ đệm hay không.
public actor MapIndexer {
    public nonisolated let root: URL
    public nonisolated let cacheFolder: URL
    /// Phiên bản của `readSheet`: tăng khi cách đọc tờ cho ra kết quả khác, để bộ nhớ đệm cũ bị bỏ.
    public nonisolated let readerVersion: Int
    /// Khoá của bộ nhớ đệm: mặc định là đường dẫn gốc. iPhone đặt một tên cố định, vì đường dẫn kho trong app đổi sau
    /// lần cài lại, cập nhật (thư mục của app mang mã mới) mà các tờ vẫn y nguyên.
    public nonisolated let cacheKey: String
    private let readSheet: @Sendable (URL) throws -> CadastralSheetIndex

    /// Lần dựng gần nhất: chỉ mục, và kích thước + ngày sửa của từng tờ, từng sổ đã dùng.
    private var current: MapSearchIndex?
    private var sheetStamps: [String: Stamp] = [:]
    private var registerRecords: [String: MapIndexCache.Register] = [:]
    private var running: Task<MapSearchIndex, Never>?

    private struct Stamp {
        var size: Int64
        var modified: Date
        var failure: String?

        func matches(size: Int64, modified: Date) -> Bool {
            self.size == size && MapIndexCache.sameStamp(self.modified, modified)
        }
    }

    public init(root: URL, cacheFolder: URL, readerVersion: Int = 0, cacheKey: String? = nil,
                readSheet: @escaping @Sendable (URL) throws -> CadastralSheetIndex) {
        self.root = root
        self.cacheFolder = cacheFolder
        self.readerVersion = readerVersion
        self.cacheKey = cacheKey ?? MapIndexCache.rootKey(root)
        self.readSheet = readSheet
    }

    /// File bộ nhớ đệm của thư mục gốc này.
    public nonisolated var cacheFile: URL {
        MapIndexCache.file(key: cacheKey, in: cacheFolder)
    }

    public func load() async -> MapSearchIndex {
        await run(progress: nil)
    }

    /// Như `load()`, kèm báo tiến độ: số việc xong trên tổng số tờ và sổ phải đọc (0/0 khi không có gì đổi).
    public func refresh(progress: @escaping @Sendable (_ done: Int, _ total: Int) -> Void) async -> MapSearchIndex {
        await run(progress: progress)
    }

    // MARK: - Nội bộ

    /// Một lần dựng tại một thời điểm: lần gọi đến sau chờ lần trước xong rồi mới quét lại (khi đó thường không còn gì
    /// phải đọc).
    private func run(progress: (@Sendable (Int, Int) -> Void)?) async -> MapSearchIndex {
        // Ai thức dậy trước cũng dọn lần đã xong; không thì vòng chờ quay mãi trên một task đã xong mà không nhường actor.
        while let previous = running {
            _ = await previous.value
            if running == previous { running = nil }
        }
        let task = Task { await self.update(progress: progress) }
        running = task
        // Người gọi huỷ (đóng cửa sổ, đổi thư mục) thì thôi đọc tiếp; tờ đã đọc vẫn vào bộ nhớ đệm.
        let result = await withTaskCancellationHandler {
            await task.value
        } onCancel: {
            task.cancel()
        }
        if running == task { running = nil }
        return result
    }

    private struct Read: Sendable {
        var id: String
        var stamp: (size: Int64, modified: Date)
        var index: CadastralSheetIndex?
        var failure: String?
    }

    private func update(progress: (@Sendable (Int, Int) -> Void)?) async -> MapSearchIndex {
        let rootKey = cacheKey
        let entries: [(file: MapSheetFile, url: URL)]
        do {
            entries = try MapCatalog.scanEntries(root: root)
        } catch {
            return MapSearchIndex(failures: ["": error.localizedDescription])
        }
        // Có gì khác bộ nhớ đệm trên đĩa thì ghi lại.
        var changed = false

        // Lần đầu: nạp bộ nhớ đệm trên đĩa.
        var sheets = current?.sheets ?? [:]
        if current == nil {
            if let stored = MapIndexCache.read(cacheFile, root: rootKey, reader: readerVersion) {
                sheets = await Self.unpack(stored.sheets.filter { $0.value.packed != nil }.mapValues { $0.packed! })
                for (id, record) in stored.sheets where record.failure != nil || sheets[id] != nil {
                    sheetStamps[id] = Stamp(size: record.size, modified: record.modified, failure: record.failure)
                }
                registerRecords = stored.registers
            } else {
                changed = true
            }
        }

        // Tờ đổi, tờ mới, tờ đã xoá.
        let present = Set(entries.map(\.file.id))
        for id in sheetStamps.keys where !present.contains(id) {
            sheetStamps[id] = nil
            sheets[id] = nil
            changed = true
        }
        let pending = entries.filter { entry in
            guard let stamp = sheetStamps[entry.file.id] else { return true }
            return !stamp.matches(size: entry.file.size, modified: entry.file.modified)
        }

        // Sổ Excel đổi, sổ mới, sổ đã xoá.
        let registerFiles = MapCatalog.registers(root: root).map { url -> (name: String, url: URL, size: Int64, modified: Date) in
            let attributes = try? FileManager.default.attributesOfItem(atPath: url.path)
            return (url.lastPathComponent.precomposedStringWithCanonicalMapping, url,
                    (attributes?[.size] as? NSNumber)?.int64Value ?? 0, attributes?[.modificationDate] as? Date ?? .distantPast)
        }
        let registerNames = Set(registerFiles.map(\.name))
        for name in registerRecords.keys where !registerNames.contains(name) {
            registerRecords[name] = nil
            changed = true
        }
        let pendingRegisters = registerFiles.filter { file in
            guard let record = registerRecords[file.name] else { return true }
            return !(record.size == file.size && MapIndexCache.sameStamp(record.modified, file.modified))
        }

        let total = pending.count + pendingRegisters.count
        progress?(0, total)
        var done = 0
        if !pending.isEmpty {
            let reader = readSheet
            let width = max(1, min(ProcessInfo.processInfo.activeProcessorCount, pending.count))
            await withTaskGroup(of: Read?.self) { group in
                var queue = pending.makeIterator()
                func next() -> (file: MapSheetFile, url: URL)? { Task.isCancelled ? nil : queue.next() }
                for _ in 0..<width {
                    guard let entry = next() else { break }
                    group.addTask { Self.read(entry.file, url: entry.url, with: reader) }
                }
                while let result = await group.next() {
                    if let result {
                        sheetStamps[result.id] = Stamp(size: result.stamp.size, modified: result.stamp.modified, failure: result.failure)
                        sheets[result.id] = result.index
                        changed = true
                    }
                    done += 1
                    progress?(done, total)
                    if let entry = next() {
                        group.addTask { Self.read(entry.file, url: entry.url, with: reader) }
                    }
                }
            }
        }
        for file in pendingRegisters where !Task.isCancelled {
            var record = MapIndexCache.Register(size: file.size, modified: file.modified, failure: nil, entries: [])
            do {
                record.entries = try ParcelRegister.read(xlsx: file.url)
            } catch {
                record.failure = error.localizedDescription
            }
            registerRecords[file.name] = record
            changed = true
            done += 1
            progress?(done, total)
        }

        if !changed, let current { return current }
        let mustSave = changed

        var failures: [String: String] = [:]
        for entry in entries {
            if let failure = sheetStamps[entry.file.id]?.failure { failures[entry.file.id] = failure }
        }
        var registers: [ParcelRegisterEntry] = []
        for file in registerFiles {
            guard let record = registerRecords[file.name] else { continue }
            if let failure = record.failure { failures[file.name] = failure }
            registers += record.entries
        }
        let index = MapSearchIndex(files: entries.map(\.file), sheets: sheets.filter { present.contains($0.key) },
                                   failures: failures, registers: registers)
        index.prepareSearch()
        current = index
        if mustSave { save(index, rootKey: rootKey) }
        return index
    }

    /// Đọc một tờ; thửa đi qua cách ghi của bộ nhớ đệm để toạ độ giống hệt lần nạp sau. nil khi bị huỷ giữa chừng.
    private static func read(_ file: MapSheetFile, url: URL, with reader: @Sendable (URL) throws -> CadastralSheetIndex) -> Read? {
        let stamp = (file.size, file.modified)
        do {
            let index = try reader(url)
            return Read(id: file.id, stamp: stamp, index: try MapPackedSheet(index).unpack(), failure: nil)
        } catch is CancellationError {
            return nil
        } catch {
            return Read(id: file.id, stamp: stamp, index: nil, failure: error.localizedDescription)
        }
    }

    /// Giải nén các tờ trong bộ nhớ đệm song song; tờ hỏng thì bỏ (sẽ đọc lại vì không còn dấu kích thước, ngày sửa).
    private static func unpack(_ packed: [String: MapPackedSheet]) async -> [String: CadastralSheetIndex] {
        await withTaskGroup(of: [(String, CadastralSheetIndex)].self) { group in
            let items = Array(packed)
            let width = max(1, ProcessInfo.processInfo.activeProcessorCount)
            let chunk = max(1, (items.count + width - 1) / width)
            for start in stride(from: 0, to: items.count, by: chunk) {
                let slice = Array(items[start..<min(items.count, start + chunk)])
                group.addTask {
                    slice.compactMap { id, sheet in (try? sheet.unpack()).map { (id, $0) } }
                }
            }
            var result: [String: CadastralSheetIndex] = [:]
            for await part in group {
                for (id, sheet) in part { result[id] = sheet }
            }
            return result
        }
    }

    /// Ghi lại bộ nhớ đệm. Ghi lỗi (đầy đĩa, không có quyền) thì thôi: lần sau đọc lại các tờ.
    private func save(_ index: MapSearchIndex, rootKey: String) {
        var cache = MapIndexCache(root: rootKey)
        cache.reader = readerVersion
        for (id, stamp) in sheetStamps {
            let packed = index.sheets[id].map(MapPackedSheet.init)
            guard packed != nil || stamp.failure != nil else { continue }
            cache.sheets[id] = MapIndexCache.Sheet(size: stamp.size, modified: stamp.modified, failure: stamp.failure, packed: packed)
        }
        cache.registers = registerRecords
        try? cache.write(to: cacheFile)
    }
}
