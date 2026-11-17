import Foundation

/// Dấu của file manifest: rename nguyên tử đổi inode, nên trùng cả ba là manifest chưa được ghi lại.
struct ManifestStamp: Equatable, Sendable {
    let inode: UInt64
    let size: UInt64
    let modified: Date
}

struct SyncCacheEntry: Sendable {
    let stamp: ManifestStamp
    /// Nil khi lô không đồng bộ (lô quét) hay manifest hỏng.
    let summary: FormSyncBatchSummary?
}

/// Phần kho dùng cho đồng bộ lô đơn Mac–iPhone (`FormSync`).
extension BatchStore {
    /// Bản cũ cất lại khi đồng bộ xóa lô hay bỏ hồ sơ, giữ `trashLifetime`. Tên bắt đầu bằng dấu chấm nên `loadAll` bỏ qua.
    public nonisolated var syncTrashRoot: URL { root.appendingPathComponent(".sync-trash", isDirectory: true) }
    nonisolated var syncIncomingRoot: URL { root.appendingPathComponent(".sync-incoming", isDirectory: true) }
    /// File trang nhận từ máy kia, chờ `applySync` chuyển vào lô.
    public nonisolated func syncIncomingDir(batchID: UUID) -> URL {
        syncIncomingRoot.appendingPathComponent(batchID.uuidString, isDirectory: true)
    }

    public static let trashLifetime: TimeInterval = 30 * 24 * 3600

    // MARK: Mốc sửa của hồ sơ

    /// Hồ sơ mới hay có nội dung khác bản trên đĩa thì mang mốc sửa `date`.
    func stampModifiedCases(_ batch: inout Batch, at moment: Date) {
        // Manifest ghi ngày tới giây (ISO 8601): làm tròn ngay, để bản trả về cho app trùng bản đọc lại từ đĩa.
        let date = Date(timeIntervalSince1970: moment.timeIntervalSince1970.rounded(.down))
        let previous = (try? read(url: manifest(batch.id)))?.cases ?? []
        let old = Dictionary(previous.map { ($0.id, $0) }, uniquingKeysWith: { first, _ in first })
        for index in batch.cases.indices {
            var current = batch.cases[index]
            guard let before = old[current.id] else {
                if current.modifiedAt == nil { batch.cases[index].modifiedAt = date }
                continue
            }
            current.modifiedAt = before.modifiedAt
            if current != before { batch.cases[index].modifiedAt = date }
        }
    }

    // MARK: Đọc

    private func manifestStamp(_ id: UUID) -> ManifestStamp? {
        guard let attributes = try? fm.attributesOfItem(atPath: manifest(id).path) else { return nil }
        return ManifestStamp(inode: (attributes[.systemFileNumber] as? NSNumber)?.uint64Value ?? 0,
                             size: (attributes[.size] as? NSNumber)?.uint64Value ?? 0,
                             modified: attributes[.modificationDate] as? Date ?? .distantPast)
    }

    /// Tóm tắt mọi lô trên máy này (người gọi lọc theo `FormSync.inScope`). Chỉ đọc lại manifest đã đổi từ lần hỏi trước.
    public func syncSummaries() -> [FormSyncBatchSummary] {
        let entries = (try? fm.contentsOfDirectory(at: root, includingPropertiesForKeys: nil)) ?? []
        var seen = Set<UUID>()
        var result: [FormSyncBatchSummary] = []
        for dir in entries {
            guard let id = UUID(uuidString: dir.lastPathComponent), let stamp = manifestStamp(id) else { continue }
            seen.insert(id)
            if let cached = syncCache[id], cached.stamp == stamp {
                if let summary = cached.summary { result.append(summary) }
                continue
            }
            let summary = (try? read(url: manifest(id))).map(FormSyncBatchSummary.init(batch:))
            syncCache[id] = SyncCacheEntry(stamp: stamp, summary: summary)
            if let summary { result.append(summary) }
        }
        syncCache = syncCache.filter { seen.contains($0.key) }
        return result.sorted { $0.id.uuidString < $1.id.uuidString }
    }

    /// Một lô kèm tóm tắt của đúng bản đó.
    public func syncBatch(_ id: UUID) throws -> FormSyncBatchReply {
        let batch = try load(id)
        return FormSyncBatchReply(batch: batch, summary: FormSyncBatchSummary(batch: batch))
    }

    /// File trang của lô để gửi cho máy kia; nil khi không có.
    public func syncFileURL(batchID: UUID, name: String) -> URL? {
        guard Self.isPlainFileName(name), !name.hasPrefix(".") else { return nil }
        let url = pagesDir(batchID).appendingPathComponent(name)
        return fm.fileExists(atPath: url.path) ? url : nil
    }

    // MARK: Ghi

    /// Cất một file trang của máy kia, chờ `applySync`.
    public func receiveSyncFile(batchID: UUID, name: String, data: Data) throws {
        guard Self.isPlainFileName(name), !name.hasPrefix(".") else { throw SmartDocError.damagedManifest }
        let dir = syncIncomingDir(batchID: batchID)
        try fm.createDirectory(at: dir, withIntermediateDirectories: true)
        try AtomicFile.write(data, to: dir.appendingPathComponent(name))
    }

    /// File trang đã nhận trọn cho lô `batchID` mà chưa vào lô: tên → số byte. File đang ghi dở (tên tạm bắt đầu bằng dấu
    /// chấm của `AtomicFile`) không tính.
    public func syncIncomingFiles(batchID: UUID) -> [String: Int] {
        let dir = syncIncomingDir(batchID: batchID)
        var files: [String: Int] = [:]
        for url in (try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.fileSizeKey, .isRegularFileKey])) ?? [] {
            let name = url.lastPathComponent
            guard Self.isPlainFileName(name), !name.hasPrefix("."),
                  let values = try? url.resourceValues(forKeys: [.fileSizeKey, .isRegularFileKey]),
                  values.isRegularFile == true, let size = values.fileSize else { continue }
            files[name] = size
        }
        return files
    }

    /// Dọn thư mục nhận của một lô sau khi ghi bản gộp: bỏ file nay đã nằm trong lô (`used`) và file bỏ dở quá một ngày.
    /// File khác ở lại: máy khác có thể đang gửi dở vào cùng lô (hai iPhone cùng chụp một lô), xóa cả thư mục là bắt máy đó
    /// gửi lại từ đầu và bị Mac từ chối vì thiếu file.
    private func tidyIncoming(_ dir: URL, used: Set<String>, now: Date = Date()) {
        let entries = (try? fm.contentsOfDirectory(at: dir, includingPropertiesForKeys: [.contentModificationDateKey])) ?? []
        var left = 0
        for url in entries {
            let modified = (try? url.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
            if used.contains(url.lastPathComponent) || now.timeIntervalSince(modified ?? .distantPast) > 24 * 3600 {
                try? fm.removeItem(at: url)
            } else {
                left += 1
            }
        }
        if left == 0 { try? fm.removeItem(at: dir) }
    }

    /// Ghi bản gộp của một lô (đơn hay quét).
    ///
    /// `expectedRevision`: revision của lô lúc đọc ra để gộp; lô đã đổi từ đó thì ném `FormSyncError.changedDuringSync` và
    /// không ghi gì. Nil nghĩa là lô phải chưa có trên máy này. File trang chưa có trong lô lấy từ thư mục nhận của đồng bộ
    /// rồi tới `sources` (thư mục trang của lô cũ khi gộp hai lô cùng tên); thiếu file nào thì ném lỗi trước khi đụng gì.
    /// Hồ sơ bị bỏ và file trang không còn dùng được cất vào `.sync-trash`.
    ///
    /// `withoutOriginals` (iPhone nhận lô quét của Mac): ảnh toàn khung không có ở đâu trên máy này thì thôi, ghi tên nó
    /// vào sổ ảnh đã bỏ (BatchStore+Originals) thay vì báo thiếu file. Mac giữ file đó.
    @discardableResult
    public func applySync(_ content: FormSyncContent, expectedRevision: Int?, sources: [URL] = [],
                          withoutOriginals: Bool = false) throws -> Batch {
        let exists = fm.fileExists(atPath: manifest(content.id).path)
        var batch: Batch
        if exists {
            batch = try load(content.id)
            // Cùng mã lô mà khác loại (lô quét với lô đơn) là dữ liệu sai, không gộp.
            guard batch.kind == content.kind else { throw SmartDocError.damagedManifest }
            guard let expectedRevision, batch.revision == expectedRevision else { throw FormSyncError.changedDuringSync }
        } else {
            guard expectedRevision == nil else { throw FormSyncError.changedDuringSync }
            batch = Batch(id: content.id, name: Naming.sanitizedBatchName(content.name), createdAt: content.createdAt,
                          kind: content.kind)
        }
        let files = content.files
        guard files.allSatisfy({ Self.isPlainFileName($0) && !$0.hasPrefix(".") }), Set(files).count == files.count,
              Set(content.cases.map(\.id)).count == content.cases.count else { throw SmartDocError.damagedManifest }

        let incoming = syncIncomingDir(batchID: content.id)
        // Ảnh toàn khung máy này đã bỏ (Mac giữ, xem BatchStore+Originals) được phép vắng, miễn nó vẫn chỉ là ảnh toàn khung:
        // Mac vừa đưa trang về ảnh gốc thì file đó thành trang, phải có.
        var released = releasedOriginals(batchID: content.id)
        for source in sources {
            if let id = UUID(uuidString: source.deletingLastPathComponent().lastPathComponent) {
                released.formUnion(releasedOriginals(batchID: id))
            }
        }
        let originals = Set(content.cases.flatMap(\.originalFiles))
        var absent: Set<String> = []
        var bring: [(name: String, source: URL)] = []
        for name in files where !fm.fileExists(atPath: pagesDir(content.id).appendingPathComponent(name).path) {
            let candidates = ([incoming] + sources).map { $0.appendingPathComponent(name) }
            guard let source = candidates.first(where: { fm.fileExists(atPath: $0.path) }) else {
                guard withoutOriginals || released.contains(name), originals.contains(name) else {
                    throw FormSyncError.missingFile(name)
                }
                absent.insert(name)
                continue
            }
            bring.append((name, source))
        }

        // Lô chép tay sang máy khác có thể thiếu thư mục phụ.
        for dir in [folder(content.id), staging(content.id), pagesDir(content.id), exportsDir(batchID: content.id)] {
            try fm.createDirectory(at: dir, withIntermediateDirectories: true)
        }
        for (name, source) in bring {
            let target = pagesDir(content.id).appendingPathComponent(name)
            if source.deletingLastPathComponent().standardizedFileURL == incoming.standardizedFileURL {
                // File nhận đã ghi bền vững (`AtomicFile`), cùng ổ: chỉ chuyển chỗ.
                try fm.moveItem(at: source, to: target)
            } else {
                let staged = staging(content.id).appendingPathComponent(name)
                try AtomicFile.durableWrite(try Data(contentsOf: source), to: staged)
                try fm.moveItem(at: staged, to: target)
            }
        }

        let old = exists ? batch : nil
        batch.name = Naming.sanitizedBatchName(content.name)
        batch.cases = content.cases
        if !released.isEmpty || !absent.isEmpty {
            try writeReleasedOriginals(absent.union(releasedOriginals(batchID: content.id)), for: batch)
        }
        try commit(&batch, stamp: false)
        syncCache[batch.id] = nil

        if let old {
            let kept = Set(batch.cases.flatMap(\.allFiles))
            let now = Set(batch.cases.map(\.id))
            let unused = old.cases.flatMap(\.allFiles).filter { !kept.contains($0) }
            if !unused.isEmpty || old.cases.contains(where: { !now.contains($0.id) }) {
                stash(old, files: unused)
            }
        }
        tidyIncoming(incoming, used: Set(files))
        return batch
    }

    /// Xóa lô theo máy kia: chuyển cả thư mục lô vào `.sync-trash` (còn khôi phục được), không xóa hẳn.
    public func deleteSyncedBatch(_ id: UUID, expectedRevision: Int) throws {
        let batch = try load(id)
        guard batch.revision == expectedRevision else { throw FormSyncError.changedDuringSync }
        try fm.createDirectory(at: syncTrashRoot, withIntermediateDirectories: true)
        try fm.moveItem(at: folder(id), to: trashEntry(for: id))
        syncCache[id] = nil
    }

    /// Bỏ lô quét ngày cũ khỏi iPhone khi Mac đã giữ đủ: xóa hẳn, không cất thùng rác (bản trên Mac là bản chính, cất thêm
    /// chỉ chiếm chỗ trên điện thoại). Lô đã đổi từ lúc đọc ra thì không đụng.
    public func dropSyncedBatch(_ id: UUID, expectedRevision: Int) throws {
        let batch = try load(id)
        guard batch.revision == expectedRevision else { throw FormSyncError.changedDuringSync }
        let trash = root.appendingPathComponent(".trash-\(id.uuidString)")
        try fm.moveItem(at: folder(id), to: trash)
        try? fm.removeItem(at: trash)
        syncCache[id] = nil
    }

    /// Bỏ thùng rác đồng bộ quá `trashLifetime` và file nhận dở quá một ngày.
    public func purgeSyncLeftovers(now: Date = Date()) {
        for entry in (try? fm.contentsOfDirectory(at: syncTrashRoot, includingPropertiesForKeys: nil)) ?? [] {
            let millis = entry.lastPathComponent.split(separator: "-").first.flatMap { Double($0) }
            guard let millis else { continue }
            if now.timeIntervalSince(Date(timeIntervalSince1970: millis / 1000)) > Self.trashLifetime {
                try? fm.removeItem(at: entry)
            }
        }
        for entry in (try? fm.contentsOfDirectory(at: syncIncomingRoot, includingPropertiesForKeys: [.contentModificationDateKey])) ?? [] {
            let modified = (try? entry.resourceValues(forKeys: [.contentModificationDateKey]))?.contentModificationDate
            if now.timeIntervalSince(modified ?? .distantPast) > 24 * 3600 { try? fm.removeItem(at: entry) }
        }
    }

    private func trashEntry(for id: UUID) -> URL {
        let millis = Int64(Date().timeIntervalSince1970 * 1000)
        return syncTrashRoot.appendingPathComponent("\(millis)-\(id.uuidString)", isDirectory: true)
    }

    /// Cất manifest cũ và các file trang bỏ đi; cất không được thì xóa file như mọi thao tác khác của kho.
    private func stash(_ old: Batch, files: [String]) {
        let dir = trashEntry(for: old.id)
        let pages = dir.appendingPathComponent("pages", isDirectory: true)
        do {
            try fm.createDirectory(at: pages, withIntermediateDirectories: true)
            try Self.encoder.encode(old).write(to: dir.appendingPathComponent("manifest.json"))
        } catch {
            for name in files { try? fm.removeItem(at: pagesDir(old.id).appendingPathComponent(name)) }
            return
        }
        for name in files {
            let source = pagesDir(old.id).appendingPathComponent(name)
            if (try? fm.moveItem(at: source, to: pages.appendingPathComponent(name))) == nil {
                try? fm.removeItem(at: source)
            }
        }
    }
}
