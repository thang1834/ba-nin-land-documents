import Foundation

/// Ảnh toàn khung (`PageRecord.originalFile`) mà máy này đã bỏ vì Mac giữ bản y hệt.
///
/// iPhone chỉ là máy chụp: ảnh toàn khung nặng gấp đôi trang đã cắt mà chỉ dùng để cắt lại, nên khi hồ sơ quét đã khớp
/// với Mac thì iPhone xóa file đó (`FormSyncClient`), Mac giữ. Sổ ghi của lô **không đổi** (đổi là đồng bộ coi như iPhone
/// sửa hồ sơ và gỡ ảnh gốc trên Mac); tên các file đã bỏ nằm trong `released-originals.json` của lô, để kho biết file
/// vắng là cố ý: đồng bộ không đòi tải lại, chuyển hồ sơ sang lô khác không báo thiếu file. Mac không bao giờ bỏ, sổ này
/// trên Mac luôn rỗng.
extension BatchStore {
    func releasedOriginalsURL(_ id: UUID) -> URL { folder(id).appendingPathComponent("released-originals.json") }

    /// Tên các ảnh toàn khung của lô mà máy này đã bỏ.
    public func releasedOriginals(batchID: UUID) -> Set<String> {
        guard let data = try? Data(contentsOf: releasedOriginalsURL(batchID)),
              let names = try? JSONDecoder().decode([String].self, from: data) else { return [] }
        return Set(names)
    }

    /// Ghi lại sổ: chỉ giữ tên còn là ảnh toàn khung của một trang trong `batch` và thật sự vắng trên đĩa.
    func writeReleasedOriginals(_ names: Set<String>, for batch: Batch) throws {
        let referenced = Set(batch.cases.flatMap(\.originalFiles))
        let kept = names.filter { referenced.contains($0) && !fm.fileExists(atPath: pagesDir(batch.id).appendingPathComponent($0).path) }
        let url = releasedOriginalsURL(batch.id)
        if kept.isEmpty {
            if fm.fileExists(atPath: url.path) { try fm.removeItem(at: url) }
            return
        }
        try AtomicFile.write(try JSONEncoder().encode(kept.sorted()), to: url)
    }

    /// Ảnh toàn khung của trang nếu còn trên máy này; nil khi trang chưa cắt hay ảnh đã bỏ (Mac giữ).
    public func originalURL(batchID: UUID, page: PageRecord) -> URL? {
        guard let name = page.originalFile else { return nil }
        let url = pagesDir(batchID).appendingPathComponent(name)
        return fm.fileExists(atPath: url.path) ? url : nil
    }

    /// Giữ một ảnh toàn khung lại trong lúc đang dùng (khung Cắt lại đang mở): `releaseOriginals` bỏ qua nó tới khi
    /// `endHold`. Gọi lồng nhau được.
    public func holdOriginal(_ name: String) { heldOriginals[name, default: 0] += 1 }

    public func endHold(_ name: String) {
        guard let count = heldOriginals[name] else { return }
        heldOriginals[name] = count > 1 ? count - 1 : nil
    }

    /// Bỏ ảnh toàn khung của các hồ sơ `cases` trong một lô quét; người gọi bảo đảm Mac đang giữ đúng các hồ sơ đó. Ghi sổ
    /// trước rồi mới xóa: app chết giữa chừng thì sổ thừa tên một file còn đó, không sao. Lô đã đổi từ lúc đọc ra thì ném
    /// `FormSyncError.changedDuringSync` và không đụng gì. Trả số file đã bỏ.
    @discardableResult
    public func releaseOriginals(batchID: UUID, cases: Set<UUID>, expectedRevision: Int) throws -> Int {
        let batch = try load(batchID)
        guard batch.revision == expectedRevision else { throw FormSyncError.changedDuringSync }
        // Lô đơn đồng bộ hai chiều và còn đọc thẻ từ ảnh toàn khung: không bỏ.
        guard !batch.isLandForm else { return 0 }
        // File đang là trang của một hồ sơ thì không bao giờ là thứ bỏ được, dù sổ ghi có sai.
        let primary = Set(batch.cases.flatMap(\.allFiles)).subtracting(batch.cases.flatMap(\.originalFiles))
        var doomed: [String] = []
        for record in batch.cases where cases.contains(record.id) {
            for name in record.originalFiles where !primary.contains(name) && heldOriginals[name] == nil {
                if fm.fileExists(atPath: pagesDir(batchID).appendingPathComponent(name).path) { doomed.append(name) }
            }
        }
        guard !doomed.isEmpty else { return 0 }
        let url = releasedOriginalsURL(batchID)
        try AtomicFile.write(try JSONEncoder().encode(releasedOriginals(batchID: batchID).union(doomed).sorted()), to: url)
        for name in doomed { try? fm.removeItem(at: pagesDir(batchID).appendingPathComponent(name)) }
        try? writeReleasedOriginals(releasedOriginals(batchID: batchID), for: batch)
        return doomed.count
    }
}
