import Foundation

public struct ExportResult: Sendable {
    public let folder: URL
    public let zip: URL
    public let fileCount: Int
    /// Bản xuất cũ chưa chuyển được vào Thùng rác; vẫn còn nguyên tại đây.
    public let keptBackup: URL?
}

public struct ExportCheck: Sendable {
    /// Lý do không được xuất.
    public var blockers: [String] = []
    /// Cho xuất nhưng phải hỏi lại.
    public var warnings: [String] = []
    public var canExport: Bool { blockers.isEmpty }
}

/// Xử lý khi thư mục đích đã có lô cùng tên.
public enum ExportConflict: Sendable {
    /// Mặc định: từ chối, không đụng vào bản cũ.
    case refuse
    /// Người dùng đã xác nhận: bản cũ giữ làm đường khôi phục, xong việc mới vào Thùng rác.
    case replace
}

public enum BatchExporter {
    /// Hồ sơ chưa có tên chặn xuất; thiếu GT chỉ cảnh báo vì `cds_bn` cũng có trường hợp này.
    public static func check(_ batch: Batch) -> ExportCheck {
        var result = ExportCheck()
        if batch.cases.isEmpty { result.blockers.append("Lô chưa có hồ sơ.") }
        // Chỉ `auto` và `confirmed` mới là tên thật; đề xuất chưa xác nhận không được xuất.
        let pending = batch.cases.filter { $0.serialStatus == .pending }.count
        if pending > 0 { result.blockers.append("Còn \(pending) hồ sơ đang đọc số seri.") }
        let suggested = batch.cases.filter { $0.serialStatus == .suggested }.count
        if suggested > 0 { result.blockers.append("Còn \(suggested) hồ sơ chờ xác nhận tên.") }
        let missing = batch.cases.filter { $0.serialStatus == .missing }.count
        if missing > 0 { result.blockers.append("Còn \(missing) hồ sơ chưa có tên.") }
        let broken = batch.cases.filter { $0.serialStatus.isNamed && $0.serial == nil }.count
        if broken > 0 { result.blockers.append("Còn \(broken) hồ sơ thiếu số seri.") }
        let serials = batch.cases.compactMap(\.serial)
        if Set(serials).count != serials.count { result.blockers.append("Có số seri bị trùng.") }
        let noGCN = batch.cases.filter(\.gcnPages.isEmpty).count
        if noGCN > 0 { result.blockers.append("\(noGCN) hồ sơ chưa có GCN.") }
        let noGT = batch.cases.filter(\.gtPages.isEmpty).count
        if noGT > 0 { result.warnings.append("\(noGT) hồ sơ chưa có GT.") }
        let oddGCN = batch.cases.filter { !$0.gcnPages.isEmpty && $0.gcnPages.count != 2 }.count
        if oddGCN > 0 { result.warnings.append("\(oddGCN) hồ sơ có GCN khác 2 trang.") }
        let oddGT = batch.cases.filter { !$0.gtPages.isEmpty && $0.gtPages.count % 2 != 0 }.count
        if oddGT > 0 { result.warnings.append("\(oddGT) hồ sơ có GT số trang lẻ.") }
        return result
    }

    /// Dựng thư mục và ZIP cùng tên lô trong `destination`. Dựng ở thư mục tạm, xong mới công bố.
    ///
    /// `publishFault` chỉ dùng trong test để mô phỏng lỗi giữa hai bước công bố.
    public static func export(batch: Batch, store: BatchStore, destination: URL,
                              conflict: ExportConflict = .refuse,
                              publishFault: (@Sendable () throws -> Void)? = nil,
                              progress: (@Sendable (Double) -> Void)? = nil) async throws -> ExportResult {
        let check = check(batch)
        guard check.canExport else { throw SmartDocError.exportBlocked(check.blockers.joined(separator: " ")) }
        let fm = FileManager.default
        try fm.createDirectory(at: destination, withIntermediateDirectories: true)
        let name = Naming.sanitizedBatchName(batch.name)
        let folder = destination.appendingPathComponent(name)
        let zip = destination.appendingPathComponent("\(name).zip")
        if conflict == .refuse { try refuseExisting(folder, zip) }

        let working = destination.appendingPathComponent(".export-\(UUID().uuidString)")
        let staged = working.appendingPathComponent("output")
        try fm.createDirectory(at: staged, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: working) }

        let files = try await render(batch: batch, store: store, into: staged) { progress?($0 * 0.9) }

        let zipTmp = working.appendingPathComponent("out.zip.part")
        try ZipWriter.write(files: files, to: zipTmp)
        let kept = try publish(staged: staged, zipTmp: zipTmp, folder: folder, zip: zip, destination: destination,
                               conflict: conflict, fault: publishFault)
        progress?(1)
        return ExportResult(folder: folder, zip: zip, fileCount: files.count, keptBackup: kept)
    }

    /// Dựng PDF của lô vào `folder`, dùng chung cho Xuất lô và Tải lên Drive.
    /// Chỉ ghi vào `folder`: không đổi thư mục xuất, không đánh dấu đã xuất. Hủy Task thì dừng giữa các file.
    public static func render(batch: Batch, store: BatchStore, into folder: URL,
                              progress: (@Sendable (Double) -> Void)? = nil) async throws -> [URL] {
        let check = check(batch)
        guard check.canExport else { throw SmartDocError.exportBlocked(check.blockers.joined(separator: " ")) }
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        var files: [URL] = []
        let jobs = jobs(of: batch)
        for (index, job) in jobs.enumerated() {
            try Task.checkCancellation()
            let (record, kind) = job
            guard let serial = record.serial else { continue }
            var sources: [PDFComposer.Source] = []
            for page in record.pages(kind) {
                let url = await store.pageURL(batchID: batch.id, page: page)
                sources.append(.page(url: url, rotation: page.rotation, enhancement: page.enhancement, fit: page.fitsPaper(in: kind)))
            }
            let file = folder.appendingPathComponent(Naming.fileName(serial: serial, kind: kind))
            try PDFComposer.write(sources, to: file)
            files.append(file)
            progress?(Double(index + 1) / Double(jobs.count))
        }
        return files.sorted { $0.lastPathComponent < $1.lastPathComponent }
    }

    private static func jobs(of batch: Batch) -> [(CaseRecord, DocumentKind)] {
        batch.cases.flatMap { c in DocumentKind.allCases.map { (c, $0) } }.filter { !$0.0.pages($0.1).isEmpty }
    }

    /// Tên các PDF của lô, đã sắp xếp.
    static func fileNames(of batch: Batch) -> [String] {
        jobs(of: batch).compactMap { job in job.0.serial.map { Naming.fileName(serial: $0, kind: job.1) } }.sorted()
    }

    /// PDF dành cho Drive, dựng một lần cho mỗi revision. Xem `DriveUploadCache`.
    public static func uploadFiles(batch: Batch, store: BatchStore,
                                   progress: (@Sendable (Double) -> Void)? = nil) async throws -> [URL] {
        let check = check(batch)
        guard check.canExport else { throw SmartDocError.exportBlocked(check.blockers.joined(separator: " ")) }
        return try await DriveUploadCache.files(batch: batch, store: store, progress: progress)
    }

    private static func refuseExisting(_ folder: URL, _ zip: URL) throws {
        for target in [folder, zip] where FileManager.default.fileExists(atPath: target.path) {
            throw SmartDocError.destinationExists(target.lastPathComponent)
        }
    }

    /// Công bố thư mục rồi ZIP. `moveItem` không ghi đè nên vẫn an toàn nếu đích vừa xuất hiện.
    /// Lỗi ở bất kỳ bước nào: gỡ phần mới đã đặt và trả bản cũ về chỗ.
    /// Bản cũ chỉ bị bỏ khi đã biết chắc nó ở nơi an toàn; không thì giữ thư mục sao lưu và báo đường dẫn.
    private static func publish(staged: URL, zipTmp: URL, folder: URL, zip: URL, destination: URL,
                                conflict: ExportConflict, fault: (@Sendable () throws -> Void)?) throws -> URL? {
        let fm = FileManager.default
        var moved: [(from: URL, backup: URL)] = []
        var placed: [URL] = []
        let holding = destination.appendingPathComponent(".old-\(UUID().uuidString)")
        do {
            if conflict == .refuse {
                try refuseExisting(folder, zip)
            } else {
                for target in [folder, zip] where fm.fileExists(atPath: target.path) {
                    try fm.createDirectory(at: holding, withIntermediateDirectories: true)
                    let backup = holding.appendingPathComponent(target.lastPathComponent)
                    try fm.moveItem(at: target, to: backup)
                    moved.append((target, backup))
                }
            }
            try fm.moveItem(at: staged, to: folder)
            placed.append(folder)
            try fault?()
            try fm.moveItem(at: zipTmp, to: zip)
            placed.append(zip)
        } catch {
            for url in placed { try? fm.removeItem(at: url) }
            var restored = true
            for item in moved.reversed() {
                do { try fm.moveItem(at: item.backup, to: item.from) } catch { restored = false }
            }
            guard restored else { throw SmartDocError.exportRollbackIncomplete(holding.path) }
            if !moved.isEmpty { try? fm.removeItem(at: holding) }
            throw error
        }
        guard !moved.isEmpty else { return nil }
        var trashed = true
        for item in moved {
            do { try fm.trashItem(at: item.backup, resultingItemURL: nil) } catch { trashed = false }
        }
        guard trashed else { return holding }
        try? fm.removeItem(at: holding)
        return nil
    }
}
