import Foundation

public struct ExportResult: Sendable {
    public let folder: URL
    public let zip: URL
    public let fileCount: Int
    /// Bản xuất cũ chưa chuyển được vào Thùng rác; vẫn còn nguyên tại đây.
    public let keptBackup: URL?
}

/// PDF có sẵn của một lô đã nhập hoặc đã mở. Xuất ngày chép nguyên byte, không dựng lại.
public struct ExportArchive: Sendable {
    /// Quyết định thứ tự khi hai nguồn có PDF cùng tên, nên phải giống nhau giữa các lần xuất.
    public let id: String
    public let files: [URL]

    public init(id: String, files: [URL]) {
        self.id = id
        self.files = files
    }
}

/// Trang không đọc được trong một lô của ngày. Giữ mã lô để mở đúng hồ sơ.
public struct UnreadableDayPage: LocalizedError, Sendable {
    public let batchID: UUID
    public let filename: String
    public let number: Int

    public var errorDescription: String? { SmartDocError.unreadableExportPage(filename, number).errorDescription }
}

/// Mọi PDF của ngày nằm phẳng trong một thư mục, kể cả khi chúng đến từ nhiều lô.
private struct FlatFolder {
    let folder: URL
    private var taken: [String: URL] = [:]

    init(folder: URL) { self.folder = folder }

    var files: [URL] { taken.values.sorted { $0.lastPathComponent < $1.lastPathComponent } }

    /// Cùng tên khác nội dung thì thêm ` (bản 2)` như lúc nhập dữ liệu cũ. Cùng cả nội dung thì giữ một bản.
    /// So không phân biệt hoa thường vì ổ đĩa của máy Mac thường coi đó là một tên.
    mutating func add(_ source: URL, moving: Bool = false) throws {
        let original = source.lastPathComponent.precomposedStringWithCanonicalMapping
        // Liên kết có thể trỏ ra nơi khác, nên không đi theo: chỉ xuất đúng file nằm trong lô.
        guard Self.isRegularFile(source), access(source.path, R_OK) == 0 else { throw SmartDocError.exportSourceUnreadable(original) }
        let plain = original as NSString
        var name = original
        var number = 1
        while let existing = taken[name.lowercased()] {
            if FileManager.default.contentsEqual(atPath: existing.path, andPath: source.path) { return }
            number += 1
            name = "\(plain.deletingPathExtension) (bản \(number)).\(plain.pathExtension)"
        }
        let target = folder.appendingPathComponent(name)
        do {
            if moving {
                try FileManager.default.moveItem(at: source, to: target)
            } else {
                try FileManager.default.copyItem(at: source, to: target)
            }
        } catch {
            throw ImportLibrary.isOutOfSpace(error) ? SmartDocError.storageFull : SmartDocError.outputNotWritten(name)
        }
        // Kiểm chính bản đã chép, vì file nguồn có thể đổi ngay trước đó. File dựng từ trang đã được dựng đúng.
        guard moving || (Self.isRegularFile(target) && ImportLibrary.isViewablePDF(target)) else {
            try? FileManager.default.removeItem(at: target)
            throw SmartDocError.exportSourceUnreadable(original)
        }
        taken[name.lowercased()] = target
    }

    private static func isRegularFile(_ url: URL) -> Bool {
        var info = stat()
        return lstat(url.path, &info) == 0 && info.st_mode & S_IFMT == S_IFREG
    }
}

public struct ExportCheck: Sendable {
    /// Lý do không được xuất.
    public var blockers: [String] = []
    /// Hồ sơ có lỗi người dùng có thể xử lý ngay. Chỉ chờ OCR thì chưa cần mở hồ sơ.
    public private(set) var casesToReview: Set<UUID> = []
    public internal(set) var missingCoverCount = 0
    public internal(set) var readingSerialCount = 0
    /// Hồ sơ đã có bìa và cần kiểm tên, kể cả các hồ sơ có seri trùng.
    public var nameReviewCount: Int { casesToReview.count - missingCoverCount }
    /// Cho xuất nhưng phải hỏi lại.
    public var warnings: [String] = []
    public var canExport: Bool { blockers.isEmpty }

    mutating func addReview(_ cases: [CaseRecord], message: (Int) -> String) {
        guard !cases.isEmpty else { return }
        blockers.append(message(cases.count))
        casesToReview.formUnion(cases.map(\.id))
    }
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
    /// Lô đơn có luật riêng (mã, thôn thay cho số seri), xem `LandFormExport.check`.
    public static func check(_ batch: Batch) -> ExportCheck {
        if batch.isLandForm { return LandFormExport.check(batch) }
        var result = ExportCheck()
        if batch.cases.isEmpty { result.blockers.append("Lô chưa có hồ sơ.") }
        // Chỉ `auto` và `confirmed` mới là tên thật; đề xuất chưa xác nhận không được xuất.
        result.addReview(batch.cases.filter(\.gcnPages.isEmpty)) { "\($0) hồ sơ cần bổ sung bìa GCN." }
        result.missingCoverCount = result.casesToReview.count
        let covered = batch.cases.filter { !$0.gcnPages.isEmpty }
        result.addReview(covered.filter { $0.serialStatus == .missing }) { "\($0) hồ sơ chưa có tên. Đối chiếu bìa và nhập số seri." }
        result.addReview(covered.filter { $0.serialStatus == .suggested }) { "\($0) hồ sơ chờ xác nhận tên. Đối chiếu số gợi ý với bìa GCN." }
        result.addReview(covered.filter { $0.serialStatus.isNamed && $0.serial == nil }) { "\($0) hồ sơ thiếu số seri. Hãy nhập lại số." }
        // Nêu luôn số trùng để tìm được hồ sơ ngay cả khi lô dài.
        let duplicates = SerialDuplicates.groups(in: batch)
        result.addReview(duplicates.flatMap { $0 }) { _ in
            "Số seri bị trùng: " + duplicates.compactMap { $0.first.flatMap(SerialDuplicates.serial(of:))?.description }
                .joined(separator: ", ") + "."
        }
        result.readingSerialCount = covered.filter { $0.serialStatus == .pending }.count
        if result.readingSerialCount > 0 { result.blockers.append("\(result.readingSerialCount) hồ sơ đang đọc số seri. Chờ đọc xong rồi thử lại.") }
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
    /// Lô quét ra thư mục phẳng `<seri>-GCN.pdf`, `<seri>-GT.pdf`. Lô đơn ra cây `<thôn>/<mã>/<mã>_GCN.pdf` và ZIP chứa
    /// đúng cây đó (xem `LandFormExport`); app truyền `destination` là thư mục con `LandFormExport.folderName` của thư
    /// mục xuất, nên hai loại lô cùng tên không đụng nhau.
    ///
    /// `publishFault` chỉ dùng trong test để mô phỏng lỗi giữa hai bước công bố.
    public static func export(batch: Batch, store: BatchStore, destination: URL,
                              conflict: ExportConflict = .refuse,
                              publishFault: (@Sendable () throws -> Void)? = nil,
                              progress: (@Sendable (Double) -> Void)? = nil) async throws -> ExportResult {
        let check = check(batch)
        guard check.canExport else { throw SmartDocError.exportBlocked(check.blockers.joined(separator: " ")) }
        if batch.isLandForm {
            return try await assemble(name: batch.name, destination: destination, conflict: conflict, publishFault: publishFault, progress: progress) { staged, _ in
                try await LandFormExport.build(batch: batch, store: store, into: staged) { progress?($0 * 0.9) }
            }
        }
        return try await assemble(name: batch.name, destination: destination, conflict: conflict, publishFault: publishFault, progress: progress) { staged, _ in
            flat(try await render(batch: batch, store: store, into: staged) { progress?($0 * 0.9) })
        }
    }

    /// Một thư mục và một ZIP mang tên ngày, gồm mọi lô còn hồ sơ và mọi PDF có sẵn của ngày đó.
    /// `batches` là bản chụp lúc bấm xuất: hồ sơ sửa sau đó thuộc lần xuất sau. Công bố như `export`,
    /// nên lỗi ở bất kỳ bước nào đều giữ nguyên bản xuất trước. Chỉ nhận lô quét: lô đơn xuất riêng từng lô.
    public static func exportDay(name: String, batches: [Batch], archives: [ExportArchive], store: BatchStore, destination: URL,
                                 conflict: ExportConflict = .refuse,
                                 publishFault: (@Sendable () throws -> Void)? = nil,
                                 progress: (@Sendable (Double) -> Void)? = nil) async throws -> ExportResult {
        try batches.forEach(LandFormExport.refuseFlat)
        let lots = batches.filter { !$0.cases.isEmpty }.sorted { ($0.name, $0.id.uuidString) < ($1.name, $1.id.uuidString) }
        let sources = archives.filter { !$0.files.isEmpty }.sorted { $0.id < $1.id }
        guard !lots.isEmpty || !sources.isEmpty else { throw SmartDocError.emptyBatch }
        try refuseOverlap(name: name, sources: sources, destination: destination)
        for lot in lots {
            let check = check(lot)
            guard check.canExport else { throw SmartDocError.exportBlocked(check.blockers.joined(separator: " ")) }
        }
        let steps = Double(lots.count + sources.count)
        return try await assemble(name: name, destination: destination, conflict: conflict, publishFault: publishFault, progress: progress) { staged, working in
            var folder = FlatFolder(folder: staged)
            for (index, lot) in lots.enumerated() {
                let part = working.appendingPathComponent("lot-\(index)")
                do {
                    let files = try await render(batch: lot, store: store, into: part) { progress?((Double(index) + $0) / steps * 0.9) }
                    for file in files { try folder.add(file, moving: true) }
                } catch SmartDocError.unreadableExportPage(let filename, let number) {
                    throw UnreadableDayPage(batchID: lot.id, filename: filename, number: number)
                }
            }
            for (index, source) in sources.enumerated() {
                try Task.checkCancellation()
                for file in source.files.sorted(by: { $0.lastPathComponent < $1.lastPathComponent }) { try folder.add(file) }
                progress?((Double(lots.count + index) + 1) / steps * 0.9)
            }
            return flat(folder.files)
        }
    }

    /// Thư mục phẳng của lô quét: tên trong ZIP là tên file, không thư mục con.
    private static func flat(_ files: [URL]) -> [(name: String, file: URL)] { files.map { ($0.lastPathComponent, $0) } }

    /// Nguồn không được nằm chung với nơi sắp ghi: bản xuất sẽ lẫn vào nguồn và bị đọc lại ở lần sau,
    /// còn thay bản cũ sẽ đưa cả nguồn vào Thùng rác, kể cả file không phải PDF. Từ chối trước khi đụng tới file nào.
    private static func refuseOverlap(name: String, sources: [ExportArchive], destination: URL) throws {
        let fm = FileManager.default
        let output = destination.appendingPathComponent(Naming.sanitizedBatchName(name))
        // Đích có thể chưa tồn tại, và không được tạo trước khi biết nó không nằm trong nguồn.
        var existing = destination
        while !fm.fileExists(atPath: existing.path), existing.pathComponents.count > 1 { existing.deleteLastPathComponent() }
        func overlaps(_ first: URL, _ second: URL) -> Bool {
            var relation = FileManager.URLRelationship.other
            let (first, second) = (first.resolvingSymlinksInPath(), second.resolvingSymlinksInPath())
            return (try? fm.getRelationship(&relation, ofDirectoryAt: first, toItemAt: second)) != nil && relation != .other
        }
        let folders = Set(sources.flatMap { $0.files.map { $0.deletingLastPathComponent() } })
        for folder in folders.sorted(by: { $0.path < $1.path }) where overlaps(folder, existing) || overlaps(output, folder) {
            throw SmartDocError.exportOverlapsSource(folder.lastPathComponent)
        }
    }

    /// Dựng ở thư mục tạm cạnh đích, nén, rồi mới công bố. `build` nhận thư mục sẽ công bố và thư mục làm việc, trả các
    /// file đã dựng kèm tên của chúng trong ZIP (đường dẫn tương đối trong thư mục công bố).
    private static func assemble(name: String, destination: URL, conflict: ExportConflict,
                                 publishFault: (@Sendable () throws -> Void)?, progress: (@Sendable (Double) -> Void)?,
                                 build: (URL, URL) async throws -> [(name: String, file: URL)]) async throws -> ExportResult {
        let fm = FileManager.default
        try fm.createDirectory(at: destination, withIntermediateDirectories: true)
        let name = Naming.sanitizedBatchName(name)
        let folder = destination.appendingPathComponent(name)
        let zip = destination.appendingPathComponent("\(name).zip")
        if conflict == .refuse { try refuseExisting(folder, zip) }

        let working = destination.appendingPathComponent(".export-\(UUID().uuidString)")
        let staged = working.appendingPathComponent("output")
        try fm.createDirectory(at: staged, withIntermediateDirectories: true)
        defer { try? fm.removeItem(at: working) }

        let files = try await build(staged, working)

        let zipTmp = working.appendingPathComponent("out.zip.part")
        try ZipWriter.write(entries: files, to: zipTmp, outputName: zip.lastPathComponent)
        let kept = try publish(staged: staged, zipTmp: zipTmp, folder: folder, zip: zip, destination: destination,
                               conflict: conflict, fault: publishFault)
        progress?(1)
        return ExportResult(folder: folder, zip: zip, fileCount: files.count, keptBackup: kept)
    }

    /// Dựng PDF của lô vào `folder`, dùng chung cho Xuất lô và Tải lên Drive.
    /// Chỉ ghi vào `folder`: không đổi thư mục xuất, không đánh dấu đã xuất. Hủy Task thì dừng giữa các file.
    /// Chỉ nhận lô quét: lô đơn không bao giờ ra dạng phẳng.
    public static func render(batch: Batch, store: BatchStore, into folder: URL,
                              progress: (@Sendable (Double) -> Void)? = nil) async throws -> [URL] {
        try LandFormExport.refuseFlat(batch)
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
            try PDFComposer.write(sources, to: file) { pageNumber in
                SmartDocError.unreadableExportPage(file.lastPathComponent, pageNumber)
            }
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

    /// PDF dành cho Drive, dựng một lần cho mỗi revision. Xem `DriveUploadCache`. Chỉ nhận lô quét.
    public static func uploadFiles(batch: Batch, store: BatchStore,
                                   progress: (@Sendable (Double) -> Void)? = nil) async throws -> [URL] {
        try LandFormExport.refuseFlat(batch)
        let check = check(batch)
        guard check.canExport else { throw SmartDocError.exportBlocked(check.blockers.joined(separator: " ")) }
        return try await DriveUploadCache.files(batch: batch, store: store, progress: progress)
    }

    /// MD5 các bản đã gửi xong của từng PDF (theo tên file) cho đúng bản hiện tại của lô quét, để đặt vào
    /// `DriveTreeFile.sent`: PDF đã gửi bị xóa khỏi máy sau khi lên Drive đủ, gửi lại là dựng lại ra byte khác.
    public static func sentUploadChecksums(batch: Batch, store: BatchStore) async -> [String: Set<String>] {
        await DriveUploadCache.sentChecksums(batch: batch, store: store)
    }

    /// Lô quét vừa có đủ trên Drive ở `revision`: ghi MD5 các PDF đã gửi rồi xóa PDF khỏi máy.
    public static func releaseUploadFiles(batchID: UUID, revision: Int, store: BatchStore) async {
        await DriveUploadCache.release(batchID: batchID, revision: revision, layout: PaperFit.layoutVersion, store: store)
    }

    /// Dọn PDF dành cho Drive của các lô quét lúc mở app: bản cũ không dùng lại được và bản đã có đủ trên Drive.
    public static func trimUploadFiles(_ batches: [Batch], store: BatchStore) async {
        for batch in batches { await DriveUploadCache.trim(batch, store: store) }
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
