import Foundation

/// Ghi file bền vững: flush xuống ổ rồi mới đổi tên nguyên tử.
enum AtomicFile {
    /// Cùng thư mục với file đích, để bước đổi tên là nguyên tử.
    static func temporary(for url: URL) -> URL {
        url.deletingLastPathComponent().appendingPathComponent(".\(url.lastPathComponent).\(UUID().uuidString).tmp")
    }

    static func write(_ data: Data, to url: URL) throws {
        let tmp = temporary(for: url)
        do {
            try durableWrite(data, to: tmp)
            guard rename(tmp.path, url.path) == 0 else { throw posixError() }
        } catch {
            try? FileManager.default.removeItem(at: tmp)
            throw error
        }
    }

    static func durableWrite(_ data: Data, to url: URL) throws {
        let fd = open(url.path, O_WRONLY | O_CREAT | O_TRUNC, 0o600)
        guard fd >= 0 else { throw posixError() }
        defer { close(fd) }
        try data.withUnsafeBytes { (buf: UnsafeRawBufferPointer) in
            if let bytes = buf.baseAddress { try writeAll(bytes, count: buf.count, to: fd) }
        }
        try flush(fd)
    }

    /// Hệ thống có thể chỉ nhận một phần mỗi lần, nên phải ghi tới đủ `count` byte hoặc báo lỗi.
    static func writeAll(_ bytes: UnsafeRawPointer, count: Int, to fd: Int32) throws {
        var offset = 0
        while offset < count {
            let n = Darwin.write(fd, bytes + offset, count - offset)
            if n < 0 && errno == EINTR { continue }
            guard n > 0 else { throw posixError() }
            offset += n
        }
    }

    /// Trên hệ Apple, fsync chưa bảo đảm dữ liệu đã xuống ổ; F_FULLFSYNC mới bảo đảm.
    static func flush(_ fd: Int32) throws {
        if fcntl(fd, F_FULLFSYNC) != 0 {
            guard fsync(fd) == 0 else { throw posixError() }
        }
    }

    static func posixError() -> Error {
        if errno == ENOSPC || errno == EDQUOT { return SmartDocError.storageFull }
        return NSError(domain: NSPOSIXErrorDomain, code: Int(errno))
    }
}

public struct StoreLoadResult: Sendable {
    public let batches: [Batch]
    /// Thư mục có manifest hỏng; được giữ nguyên để phục hồi.
    public let damaged: [URL]
}

/// Lưu lô dưới dạng file + `manifest.json`.
///
/// Mọi thay đổi: ghi file mới trước, thay manifest nguyên tử sau, xóa file cũ cuối cùng.
/// Crash ở bất kỳ điểm nào đều để lại một manifest hợp lệ; file thừa được dọn khi mở lại.
public actor BatchStore {
    public typealias Fault = @Sendable (String) throws -> Void

    public let root: URL
    let fm = FileManager.default
    private var fault: Fault?
    /// Tóm tắt đồng bộ theo dấu của file manifest, để Mac trả lời iPhone mỗi lần hỏi mà không đọc lại mọi lô (BatchStore+Sync).
    var syncCache: [UUID: SyncCacheEntry] = [:]
    /// Ảnh toàn khung đang được dùng, không bỏ trong lúc này (BatchStore+Originals).
    var heldOriginals: [String: Int] = [:]

    static let encoder: JSONEncoder = {
        let e = JSONEncoder()
        e.outputFormatting = [.prettyPrinted, .sortedKeys]
        e.dateEncodingStrategy = .iso8601
        return e
    }()

    static let decoder: JSONDecoder = {
        let d = JSONDecoder()
        d.dateDecodingStrategy = .iso8601
        return d
    }()

    public init(root: URL) throws {
        self.root = root
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        var url = root
        var values = URLResourceValues()
        values.isExcludedFromBackup = true
        try url.setResourceValues(values)
    }

    /// Chỉ dùng trong test: mô phỏng app chết tại một điểm.
    public func setFaultInjector(_ fault: Fault?) { self.fault = fault }

    private func inject(_ point: String) throws { try fault?(point) }

    // MARK: Đường dẫn

    func folder(_ id: UUID) -> URL { root.appendingPathComponent(id.uuidString) }
    func manifest(_ id: UUID) -> URL { folder(id).appendingPathComponent("manifest.json") }
    func staging(_ id: UUID) -> URL { folder(id).appendingPathComponent("staging") }
    func pagesDir(_ id: UUID) -> URL { folder(id).appendingPathComponent("pages") }

    public func pageURL(batchID: UUID, page: PageRecord) -> URL {
        pagesDir(batchID).appendingPathComponent(page.file)
    }

    public func exportsDir(batchID: UUID) -> URL { folder(batchID).appendingPathComponent("exports") }

    public func driveCacheDir(batchID: UUID) -> URL { folder(batchID).appendingPathComponent("drive-cache") }

    // MARK: Đọc và khôi phục

    /// Đọc mọi lô, dọn file thừa, hoàn tất các lần xóa dở.
    public func loadAll() -> StoreLoadResult {
        var batches: [Batch] = []
        var damaged: [URL] = []
        let entries = (try? fm.contentsOfDirectory(at: root, includingPropertiesForKeys: nil)) ?? []
        for dir in entries {
            if dir.lastPathComponent.hasPrefix(".trash-") {
                try? fm.removeItem(at: dir)
                continue
            }
            guard UUID(uuidString: dir.lastPathComponent) != nil else { continue }
            do {
                let batch = try read(url: dir.appendingPathComponent("manifest.json"))
                cleanOrphans(batch)
                batches.append(batch)
            } catch {
                damaged.append(dir)
            }
        }
        return StoreLoadResult(batches: batches.sorted { $0.createdAt > $1.createdAt }, damaged: damaged)
    }

    func read(url: URL) throws -> Batch {
        let data = try Data(contentsOf: url)
        var batch = try Self.decoder.decode(Batch.self, from: data)
        guard batch.schemaVersion <= Batch.readableSchema else {
            throw SmartDocError.unsupportedSchema(batch.schemaVersion)
        }
        // Xác thực trước mọi thao tác dọn file: id sai sẽ trỏ việc dọn sang lô khác,
        // tên trang có đường dẫn sẽ thoát khỏi thư mục lô.
        guard batch.id.uuidString == url.deletingLastPathComponent().lastPathComponent else {
            throw SmartDocError.damagedManifest
        }
        let files = batch.cases.flatMap(\.allFiles)
        guard files.allSatisfy(Self.isPlainFileName), Set(files).count == files.count else {
            throw SmartDocError.damagedManifest
        }
        // Lô ghi từ bản trước còn hai đơn cùng mã: đánh số ngay khi đọc để danh sách, xuất và Drive đều thấy mã riêng.
        batch.numberSameParcelForms()
        return batch
    }

    static func isPlainFileName(_ name: String) -> Bool {
        !name.isEmpty && name != "." && name != ".." && !name.contains("/") && !name.contains("\\")
    }

    func load(_ id: UUID) throws -> Batch {
        guard fm.fileExists(atPath: manifest(id).path) else { throw SmartDocError.batchNotFound }
        return try read(url: manifest(id))
    }

    private func cleanOrphans(_ batch: Batch) {
        let stagingDir = staging(batch.id)
        for f in (try? fm.contentsOfDirectory(at: stagingDir, includingPropertiesForKeys: nil)) ?? [] {
            try? fm.removeItem(at: f)
        }
        let known = Set(batch.cases.flatMap(\.allFiles))
        for f in (try? fm.contentsOfDirectory(at: pagesDir(batch.id), includingPropertiesForKeys: nil)) ?? []
        where !known.contains(f.lastPathComponent) {
            try? fm.removeItem(at: f)
        }
    }

    public func batch(_ id: UUID) throws -> Batch { try load(id) }

    // MARK: Ghi

    /// `touch` là false với dấu mốc xuất và tải lên: chúng không phải thay đổi nội dung.
    /// `stamp` là false khi ghi bản nhận từ máy kia qua đồng bộ: hồ sơ giữ mốc sửa của máy đã sửa nó.
    func commit(_ batch: inout Batch, touch: Bool = true, stamp: Bool = true) throws {
        // Nâng ngay trong lần ghi đầu tiên dùng trường mới. Lô chưa dùng tới vẫn mở được bằng bản trước đó.
        batch.schemaVersion = max(batch.schemaVersion, batch.requiredSchema)
        batch.numberSameParcelForms()
        if touch {
            batch.updatedAt = Date()
            batch.revision += 1
            // Chỉ lô đơn: file lô quét phải ghi ra giống hệt bản trước (`aScanLotStaysAtSchema9WithNoNewKeys`).
            if stamp, batch.isLandForm { stampModifiedCases(&batch, at: batch.updatedAt) }
        }
        let data = try Self.encoder.encode(batch)
        try inject("beforeManifest")
        try AtomicFile.write(data, to: manifest(batch.id))
        try inject("afterManifest")
    }

    /// `kind` nil là lô quét GCN; `.landForm` là lô Đơn đăng ký đất đai (tách riêng, xem `Batch.kind`).
    public func createBatch(name: String, date: Date = Date(), kind: BatchKind? = nil) throws -> Batch {
        var batch = Batch(name: Naming.sanitizedBatchName(name), createdAt: date, kind: kind)
        for dir in [folder(batch.id), staging(batch.id), pagesDir(batch.id), exportsDir(batchID: batch.id)] {
            try fm.createDirectory(at: dir, withIntermediateDirectories: true)
        }
        try commit(&batch)
        return batch
    }

    /// Ghi ảnh vào staging rồi chuyển vào `pages`. Trả về danh sách trang chưa commit.
    private func stage(_ images: [PagePayload], batchID: UUID) throws -> [PageRecord] {
        var staged: [URL] = []
        var pages: [PageRecord] = []
        func write(_ data: Data, fileExtension: String) throws -> String {
            let name = "\(UUID().uuidString).\(fileExtension)"
            let url = staging(batchID).appendingPathComponent(name)
            try AtomicFile.durableWrite(data, to: url)
            staged.append(url)
            return name
        }
        for image in images {
            guard !image.data.isEmpty, image.width > 0, image.height > 0 else { throw SmartDocError.invalidImage }
            guard image.fileExtension == "jpg" || image.fileExtension == "pdf" else { throw SmartDocError.invalidImage }
            let name = try write(image.data, fileExtension: image.fileExtension)
            let original = try image.original.map { try write($0, fileExtension: "jpg") }
            pages.append(PageRecord(file: name, width: image.width, height: image.height, rotation: image.rotation, originalFile: original,
                                    enhancement: image.enhancement, cardSide: image.cardSide,
                                    holderSex: image.holderSex))
        }
        try inject("afterStaging")
        for url in staged {
            try fm.moveItem(at: url, to: pagesDir(batchID).appendingPathComponent(url.lastPathComponent))
        }
        try inject("afterMove")
        return pages
    }

    private func removeFiles(of page: PageRecord, batchID: UUID) {
        for name in page.allFiles { try? fm.removeItem(at: pagesDir(batchID).appendingPathComponent(name)) }
    }

    /// Mọi file của một hồ sơ đã rời manifest: trang, ảnh gốc, chữ ký của hồ sơ đơn.
    private func removeFiles(of record: CaseRecord, batchID: UUID) {
        for name in record.allFiles { try? fm.removeItem(at: pagesDir(batchID).appendingPathComponent(name)) }
    }

    // MARK: Hồ sơ đơn

    /// Hồ sơ đơn mới (chưa có trang nào) trong một lô đơn. `form.signature` bị bỏ qua: chữ ký chỉ đặt qua `setSignature`.
    public func addFormCase(batchID: UUID, form: LandFormRecord = LandFormRecord()) throws -> (Batch, UUID) {
        var batch = try load(batchID)
        guard batch.isLandForm else { throw SmartDocError.caseNotFound }
        var record = Self.newCase(in: batch)
        var kept = form
        kept.signature = nil
        record.form = kept
        batch.cases.append(record)
        try commit(&batch)
        return (batch, record.id)
    }

    /// Lưu những gì người dùng vừa gõ. File chữ ký đang có của hồ sơ được giữ nguyên, bất kể `form.signature` truyền vào.
    public func setForm(batchID: UUID, caseID: UUID, form: LandFormRecord) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }), batch.cases[c].form != nil else {
            throw SmartDocError.caseNotFound
        }
        var kept = form
        kept.signature = batch.cases[c].form?.signature
        // Số đơn cùng thửa do kho đánh; bản nháp của ô gõ có thể mang số cũ.
        kept.sameParcelNumber = batch.cases[c].form?.sameParcelNumber
        guard batch.cases[c].form != kept else { return batch }
        batch.cases[c].form = kept
        try commit(&batch)
        return batch
    }

    /// Đặt hoặc bỏ (nil) chữ ký PNG của hồ sơ đơn: ghi file mới trước, thay manifest sau, xóa file cũ cuối cùng.
    public func setSignature(batchID: UUID, caseID: UUID, png: Data?) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }), batch.cases[c].form != nil else {
            throw SmartDocError.caseNotFound
        }
        let old = batch.cases[c].form?.signature
        var name: String?
        if let png {
            guard !png.isEmpty else { throw SmartDocError.invalidImage }
            let fresh = "\(UUID().uuidString).png"
            let staged = staging(batchID).appendingPathComponent(fresh)
            try AtomicFile.durableWrite(png, to: staged)
            try fm.moveItem(at: staged, to: pagesDir(batchID).appendingPathComponent(fresh))
            name = fresh
        }
        guard name != nil || old != nil else { return batch }
        batch.cases[c].form?.signature = name
        try commit(&batch)
        if let old { try? fm.removeItem(at: pagesDir(batchID).appendingPathComponent(old)) }
        return batch
    }

    /// File chữ ký của một hồ sơ đơn; nil khi chưa ký.
    public func signatureURL(batchID: UUID, record: CaseRecord) -> URL? {
        record.form?.signature.map { pagesDir(batchID).appendingPathComponent($0) }
    }

    /// Hồ sơ mới của một lô. Trong lô đơn, mọi hồ sơ là hồ sơ đơn ngay từ lúc tạo (quét thẻ trước khi gõ gì cũng vậy): có
    /// `form` trống và trạng thái tên `confirmed`, nên không đường quét nào đưa nó vào hàng chờ đọc số seri.
    private static func newCase(in batch: Batch) -> CaseRecord {
        var record = CaseRecord()
        if batch.isLandForm {
            record.form = LandFormRecord()
            record.serialStatus = .confirmed
        }
        return record
    }

    /// Tạo hồ sơ mới nếu `caseID` nil. Ảnh được commit trước khi có tên, nên lỗi đọc seri không làm mất ảnh.
    public func addPages(batchID: UUID, caseID: UUID?, kind: DocumentKind, images: [PagePayload]) throws -> (Batch, UUID) {
        var batch = try load(batchID)
        let added = try append(images, kind: kind, caseID: caseID, to: &batch)
        try commit(&batch)
        for page in added.dropped { removeFiles(of: page, batchID: batch.id) }
        return (batch, added.caseID)
    }

    /// Thêm trang vào bản manifest đang sửa, chưa ghi xuống đĩa. Thẻ lỡ chụp mặt sau trước được đặt mặt trước lên trước,
    /// thẻ của vợ chụp trước thẻ của chồng thì đổi chỗ hai thẻ, ngay trong lần ghi này, nên không có lúc nào trang nằm sai
    /// thứ tự trên đĩa.
    private func append(_ images: [PagePayload], kind: DocumentKind, caseID: UUID?,
                        to batch: inout Batch) throws -> Appended {
        let index = try caseID.map { id in
            guard let i = batch.cases.firstIndex(where: { $0.id == id }) else { throw SmartDocError.caseNotFound }
            return i
        }
        let pages = try stage(images, batchID: batch.id)
        var record = index.map { batch.cases[$0] } ?? Self.newCase(in: batch)
        // GT app tự dùng lại (`GTAutoReuse`) chỉ là đoán: giấy tờ thật của chính hồ sơ này thay chỗ nó, không nối thêm vào.
        // File của bản tự chép được xóa sau khi lô đã ghi (`Appended.dropped`).
        var dropped: [PageRecord] = []
        if kind == .gt, record.gtAutoCopied == true {
            dropped = record.gtPages
            record.gtPages = []
            record.gtOrderedByUser = nil
        }
        let hadCover = !record.gcnPages.isEmpty
        let start = record.pages(kind).count
        record.setPages(record.pages(kind) + pages, kind: kind)
        var moved = 0, husbandFirst = false
        if kind == .gcn {
            // Trang đầu của hồ sơ chưa có GCN chính là bìa, nguồn duy nhất của số seri.
            if hadCover { record.gcnVersion += 1 } else { invalidateCover(&record) }
        } else {
            record.gtCopiedFrom = nil
            record.gtAutoCopied = nil
            // Chưa có bìa thì chưa có gì để đọc. Hồ sơ đơn không đọc seri bao giờ.
            if index == nil, record.form == nil { record.serialStatus = .missing }
            moved = record.putCardFrontsFirst(newFrom: start)
            husbandFirst = record.putHusbandFirst()
        }
        if let index { batch.cases[index] = record } else { batch.cases.append(record) }
        return Appended(caseID: record.id, pageIDs: pages.map(\.id), frontsMovedUp: moved, husbandMovedUp: husbandFirst,
                        dropped: dropped)
    }

    private struct Appended {
        let caseID: UUID
        let pageIDs: [UUID]
        let frontsMovedUp: Int
        let husbandMovedUp: Bool
        /// Trang GT tự chép vừa bị thay, xóa file sau khi ghi lô.
        let dropped: [PageRecord]
    }

    /// Chụp lại: file mới và manifest trước, xóa file cũ sau.
    public func replacePage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, image: PagePayload) throws -> Batch {
        try replacePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID, image: image, expectedPage: nil)
    }

    /// Thay trang giữ nguyên UUID, nên phải so cả bản ghi trang. Chỉ so đúng trang này, trước khi ghi bất cứ gì.
    private func replacePage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, image: PagePayload,
                             expectedPage: PageRecord?) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var pages = batch.cases[c].pages(kind)
        guard let p = pages.firstIndex(where: { $0.id == pageID }) else { throw SmartDocError.pageNotFound }
        let old = pages[p]
        if let expectedPage, old != expectedPage { throw SmartDocError.recaptureChanged }
        let fresh = try stage([image], batchID: batchID)[0]
        pages[p] = PageRecord(id: old.id, file: fresh.file, width: fresh.width, height: fresh.height, rotation: fresh.rotation,
                              originalFile: fresh.originalFile, enhancement: fresh.enhancement, cardSide: fresh.cardSide,
                              holderSex: fresh.holderSex)
        batch.cases[c].setPages(pages, kind: kind)
        applyPageChange(&batch.cases[c], kind: kind, coverChanged: p == 0)
        try commit(&batch)
        removeFiles(of: old, batchID: batchID)
        return batch
    }

    public func rotatePage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, degrees: Int = 90) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var pages = batch.cases[c].pages(kind)
        guard let p = pages.firstIndex(where: { $0.id == pageID }) else { throw SmartDocError.pageNotFound }
        pages[p].rotation = ((pages[p].rotation + degrees) % 360 + 360) % 360
        batch.cases[c].setPages(pages, kind: kind)
        try commit(&batch)
        return batch
    }

    public func deletePage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var pages = batch.cases[c].pages(kind)
        guard let p = pages.firstIndex(where: { $0.id == pageID }) else { throw SmartDocError.pageNotFound }
        let old = pages.remove(at: p)
        batch.cases[c].setPages(pages, kind: kind)
        applyPageChange(&batch.cases[c], kind: kind, coverChanged: p == 0)
        if kind == .gt, pages.isEmpty {
            batch.cases[c].gtOrderedByUser = nil
        } else if kind == .gt, CaseRecord.removalShiftsCardPairs(first: p, count: pages.count + 1) {
            batch.cases[c].gtOrderedByUser = true
        }
        try commit(&batch)
        removeFiles(of: old, batchID: batchID)
        return batch
    }

    /// Dùng lại GT của hồ sơ khác, ví dụ một người có nhiều GCN.
    ///
    /// Mỗi trang được chép thành file riêng, nên hồ sơ gốc có xóa hay quét lại cũng không ảnh hưởng.
    /// Nguồn có thể ở lô khác. Hồ sơ đã có GT thì từ chối, không ghi đè giấy tờ đang có.
    ///
    /// `expectedPages` là GT người dùng đã chọn. Chụp lại giữ nguyên UUID trang nên phải so cả bản ghi trang:
    /// lệch thì từ chối trước khi ghi. Chỉ so GT của hồ sơ nguồn, nên đổi hồ sơ khác cùng lô không ảnh hưởng.
    ///
    /// `automatic`: app tự chọn nguồn (`GTAutoReuse`); GT chụp thật về sau thì thay chỗ bản chép này.
    public func copyGT(fromBatch sourceBatchID: UUID, fromCase sourceCaseID: UUID,
                       toBatch batchID: UUID, toCase caseID: UUID,
                       expectedPages: [PageRecord]? = nil, automatic: Bool = false) throws -> Batch {
        guard sourceCaseID != caseID else { throw SmartDocError.sameCase }
        let sourceBatch = try load(sourceBatchID)
        guard let source = sourceBatch.cases.first(where: { $0.id == sourceCaseID }) else { throw SmartDocError.caseNotFound }
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        if let expectedPages, source.gtPages != expectedPages { throw SmartDocError.gtSourceChanged }
        guard !source.gtPages.isEmpty else { throw SmartDocError.noGTToCopy }
        guard batch.cases[c].gtPages.isEmpty else { throw SmartDocError.gtAlreadyExists }
        var images: [PagePayload] = []
        for page in source.gtPages {
            let url = pageURL(batchID: sourceBatchID, page: page)
            guard let data = try? Data(contentsOf: url) else { throw SmartDocError.pageNotFound }
            images.append(PagePayload(data: data, fileExtension: url.pathExtension.lowercased(),
                                      width: page.width, height: page.height))
        }
        var pages = try stage(images, batchID: batchID)
        for i in pages.indices {
            pages[i].rotation = source.gtPages[i].rotation
            pages[i].enhancement = source.gtPages[i].enhancement
        }
        batch.cases[c].gtPages = pages
        batch.cases[c].gtCopiedFrom = sourceCaseID
        batch.cases[c].gtAutoCopied = automatic ? true : nil
        batch.cases[c].gtOrderedByUser = nil
        try commit(&batch)
        return batch
    }

    /// Bỏ toàn bộ GT của hồ sơ, ví dụ khi dùng lại nhầm.
    public func clearGT(batchID: UUID, caseID: UUID) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        let old = batch.cases[c].gtPages
        batch.cases[c].gtPages = []
        batch.cases[c].gtCopiedFrom = nil
        batch.cases[c].gtAutoCopied = nil
        batch.cases[c].gtOrderedByUser = nil
        try commit(&batch)
        for page in old { removeFiles(of: page, batchID: batchID) }
        return batch
    }

    public func deleteCase(batchID: UUID, caseID: UUID) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        let removed = batch.cases.remove(at: c)
        try commit(&batch)
        removeFiles(of: removed, batchID: batchID)
        return batch
    }

    /// Xóa cả vùng chọn trong một lần ghi manifest. Hồ sơ không còn trong lô được bỏ qua; không hồ sơ nào còn thì báo
    /// lỗi như xóa một hồ sơ.
    public func deleteCases(batchID: UUID, caseIDs: Set<UUID>) throws -> Batch {
        var batch = try load(batchID)
        let removed = batch.cases.filter { caseIDs.contains($0.id) }
        guard !removed.isEmpty else { throw SmartDocError.caseNotFound }
        batch.cases.removeAll { caseIDs.contains($0.id) }
        try commit(&batch)
        for record in removed { removeFiles(of: record, batchID: batchID) }
        return batch
    }

    /// Chuyển hồ sơ sang lô khác cùng loại, ví dụ đơn làm nhầm vào lô hôm qua. Hồ sơ giữ nguyên id, ngày tạo, trang, ảnh
    /// gốc và chữ ký; hồ sơ đã có trong lô đích thì bỏ qua. Đơn trùng thửa trong lô đích được đánh số " (2)" khi ghi.
    ///
    /// Thứ tự an toàn như mọi lần ghi: chép file sang lô đích, ghi manifest lô đích, rồi mới bỏ hồ sơ khỏi manifest lô cũ và
    /// xóa file cũ. App chết giữa hai lần ghi manifest thì hồ sơ có ở cả hai lô (mỗi bên đủ file của mình), không mất gì.
    /// Hồ sơ quét có seri trùng một hồ sơ của lô đích thì từ chối trước khi ghi, như lúc đặt seri.
    public func moveCases(fromBatch sourceID: UUID, caseIDs: Set<UUID>, toBatch targetID: UUID) throws -> (source: Batch, target: Batch) {
        guard sourceID != targetID else { throw SmartDocError.moveToSameBatch }
        var source = try load(sourceID)
        var target = try load(targetID)
        guard source.isLandForm == target.isLandForm else { throw SmartDocError.moveToOtherKind(form: source.isLandForm) }
        let present = Set(target.cases.map(\.id))
        let chosen = source.cases.filter { caseIDs.contains($0.id) }
        guard !chosen.isEmpty else { throw SmartDocError.caseNotFound }
        // Hồ sơ đã có ở lô đích (lần chuyển trước dừng giữa hai lần ghi): chỉ còn việc bỏ bản ở lô cũ.
        let moving = chosen.filter { !present.contains($0.id) }
        var taken = Set(target.cases.compactMap { $0.form == nil ? $0.serial : nil })
        for record in moving where record.form == nil {
            guard let serial = record.serial else { continue }
            guard taken.insert(serial).inserted else { throw SmartDocError.duplicateSerial(serial.description) }
        }
        let known = Set(target.cases.flatMap(\.allFiles))
        guard moving.flatMap(\.allFiles).allSatisfy({ !known.contains($0) }) else { throw SmartDocError.damagedManifest }
        // Ảnh toàn khung máy này đã bỏ (Mac giữ) không có gì để chép: tên của nó đi theo sang sổ của lô đích.
        let released = releasedOriginals(batchID: sourceID).intersection(moving.flatMap(\.originalFiles))
        let files = moving.flatMap(\.allFiles).filter {
            !released.contains($0) || fm.fileExists(atPath: pagesDir(sourceID).appendingPathComponent($0).path)
        }
        // Chép qua staging của lô đích (ghi bền rồi mới đổi tên vào pages), như ảnh mới quét.
        try fm.createDirectory(at: staging(targetID), withIntermediateDirectories: true)
        try fm.createDirectory(at: pagesDir(targetID), withIntermediateDirectories: true)
        var staged: [URL] = []
        do {
            for name in files {
                guard let data = try? Data(contentsOf: pagesDir(sourceID).appendingPathComponent(name)) else {
                    throw SmartDocError.pageNotFound
                }
                let url = staging(targetID).appendingPathComponent(name)
                try AtomicFile.durableWrite(data, to: url)
                staged.append(url)
            }
            try inject("afterMoveStaging")
            for url in staged {
                // Cùng tên mà không có trong manifest lô đích: file mồ côi của lần chuyển trước dừng trước khi ghi lô đích.
                let destination = pagesDir(targetID).appendingPathComponent(url.lastPathComponent)
                try? fm.removeItem(at: destination)
                try fm.moveItem(at: url, to: destination)
            }
        } catch {
            for url in staged { try? fm.removeItem(at: url) }
            throw error
        }
        if !moving.isEmpty {
            target.cases.append(contentsOf: moving)
            if !released.isEmpty { try writeReleasedOriginals(releasedOriginals(batchID: targetID).union(released), for: target) }
            try commit(&target)
        }
        try inject("afterMoveTarget")
        let moved = Set(chosen.map(\.id))
        source.cases.removeAll { moved.contains($0.id) }
        try commit(&source)
        for record in chosen { removeFiles(of: record, batchID: sourceID) }
        if !released.isEmpty { try? writeReleasedOriginals(releasedOriginals(batchID: sourceID), for: source) }
        return (source, target)
    }

    /// Đặt seri. Chặn trùng trong lô để không bao giờ có hai hồ sơ cùng tên file. Hồ sơ đơn bị từ chối: tên của nó là
    /// mã của đơn, và trạng thái tên của nó không bao giờ rời `confirmed`.
    public func setSerial(batchID: UUID, caseID: UUID, serial: Serial?, status: SerialStatus, suggestion: Serial? = nil) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        guard batch.cases[c].form == nil else { throw SmartDocError.formHasNoSerial }
        if let serial, batch.cases.contains(where: { $0.id != caseID && $0.serial == serial }) {
            throw SmartDocError.duplicateSerial(serial.description)
        }
        batch.cases[c].serial = serial
        batch.cases[c].serialStatus = status
        batch.cases[c].suggestion = suggestion
        batch.cases[c].serialVersion += 1
        try commit(&batch)
        return batch
    }

    /// Lưu một lượt quét vào đúng đích đã chốt.
    /// Bật hoặc tắt làm rõ. Chỉ đổi lựa chọn trong manifest: file trang, ảnh gốc, độ xoay, vùng cắt và số seri
    /// giữ nguyên. Tắt luôn được; bật thì trang PDF không phù hợp được giữ nguyên và báo lý do.
    public func setEnhancement(_ value: PageEnhancement?, batchID: UUID, caseID: UUID, kind: DocumentKind,
                               pageIDs: [UUID]) throws -> EnhancementChange {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var pages = batch.cases[c].pages(kind)
        var changed = 0
        var blocked: [EnhanceBlock] = []
        for id in pageIDs {
            guard let p = pages.firstIndex(where: { $0.id == id }) else { throw SmartDocError.pageNotFound }
            guard pages[p].enhancement != value else { continue }
            if value != nil, !pages[p].canRecrop,
               case .blocked(let reason) = PDFContentInspector.inspect(url: pageURL(batchID: batchID, page: pages[p])) {
                blocked.append(reason)
                continue
            }
            pages[p].enhancement = value
            changed += 1
        }
        if changed > 0 {
            batch.cases[c].setPages(pages, kind: kind)
            try commit(&batch)
        }
        return EnhancementChange(batch: batch, changed: changed, blocked: blocked)
    }

    /// Đưa mọi trang đang làm rõ bằng công thức giữ màu đời trước sang công thức hiện tại của loại giấy đó, cả lô trong
    /// một lần ghi. Trang chưa bật Làm rõ và trang Trắng nền (người dùng tự chọn) giữ nguyên. Công thức mới không tự áp
    /// lên trang đã lưu, vì lô đã xuất hay đã tải lên sẽ ra PDF khác bản cũ; đây là lệnh người dùng chủ động gọi.
    public func refreshEnhancement(batchID: UUID) throws -> EnhancementChange {
        var batch = try load(batchID)
        var changed = 0
        for c in batch.cases.indices {
            for kind in DocumentKind.allCases {
                var pages = batch.cases[c].pages(kind)
                let wanted = PageEnhancement.standard(for: kind)
                var touched = false
                for p in pages.indices where pages[p].usesOlderEnhancement(in: kind) {
                    pages[p].enhancement = wanted
                    changed += 1
                    touched = true
                }
                if touched { batch.cases[c].setPages(pages, kind: kind) }
            }
        }
        if changed > 0 { try commit(&batch) }
        return EnhancementChange(batch: batch, changed: changed, blocked: [])
    }

    /// Giữ khổ trang gốc thay vì canh theo hình giấy, hoặc quay lại canh. Chỉ đổi lựa chọn trong manifest.
    public func setKeepsFullPage(_ keep: Bool, batchID: UUID, caseID: UUID, kind: DocumentKind, pageIDs: [UUID]) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var pages = batch.cases[c].pages(kind)
        var changed = false
        for id in pageIDs {
            guard let p = pages.firstIndex(where: { $0.id == id }) else { throw SmartDocError.pageNotFound }
            let value: Bool? = keep ? true : nil
            guard pages[p].keepsFullPage != value else { continue }
            pages[p].keepsFullPage = value
            changed = true
        }
        guard changed else { return batch }
        batch.cases[c].setPages(pages, kind: kind)
        try commit(&batch)
        return batch
    }

    /// File gốc của ảnh chụp hiện hành, để cắt lại luôn đi từ ảnh toàn khung. Ảnh toàn khung đã bỏ khỏi máy này (Mac
    /// giữ, xem BatchStore+Originals) thì là chính trang đang có.
    public func baseURL(batchID: UUID, page: PageRecord) -> URL {
        originalURL(batchID: batchID, page: page) ?? pageURL(batchID: batchID, page: page)
    }

    /// Thay ảnh hiển thị bằng bản vừa cắt, giữ ảnh toàn khung. `basedOn` là file lúc mở Cắt lại:
    /// trang đã đổi thì không ghi đè lên thay đổi đó.
    public func recropPage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, basedOn file: String,
                           image: PagePayload) throws -> ScanCommit {
        var batch = try load(batchID)
        let (c, p) = try locate(pageID, kind: kind, caseID: caseID, in: batch)
        var pages = batch.cases[c].pages(kind)
        let old = pages[p]
        guard old.file == file else { throw SmartDocError.pageChanged }
        let fresh = try stage([image], batchID: batchID)[0]
        pages[p].file = fresh.file
        pages[p].width = fresh.width
        pages[p].height = fresh.height
        pages[p].originalFile = old.originalFile ?? old.file
        batch.cases[c].setPages(pages, kind: kind)
        if kind == .gcn { applyPageChange(&batch.cases[c], kind: .gcn, coverChanged: p == 0) }
        try commit(&batch)
        // Ảnh gốc ở lại. Chỉ bản cắt trước đó mới thừa.
        if old.originalFile != nil { try? fm.removeItem(at: pageURL(batchID: batchID, page: old)) }
        return ScanCommit(batch: batch, caseID: caseID, needsReading: kind == .gcn && batch.cases[c].serialStatus == .pending)
    }

    /// Hoàn tác: trang về ảnh toàn khung.
    public func restoreOriginal(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID) throws -> ScanCommit {
        var batch = try load(batchID)
        let (c, p) = try locate(pageID, kind: kind, caseID: caseID, in: batch)
        var pages = batch.cases[c].pages(kind)
        let old = pages[p]
        guard let original = old.originalFile else { throw SmartDocError.noOriginal }
        let url = pagesDir(batchID).appendingPathComponent(original)
        guard fm.fileExists(atPath: url.path) || !releasedOriginals(batchID: batchID).contains(original) else {
            throw SmartDocError.originalOnMac
        }
        guard let size = ImageTools.pixelSize(url: url) else { throw SmartDocError.pageNotFound }
        pages[p].file = original
        pages[p].originalFile = nil
        pages[p].width = size.width
        pages[p].height = size.height
        batch.cases[c].setPages(pages, kind: kind)
        if kind == .gcn { applyPageChange(&batch.cases[c], kind: .gcn, coverChanged: p == 0) }
        try commit(&batch)
        try? fm.removeItem(at: pageURL(batchID: batchID, page: old))
        return ScanCommit(batch: batch, caseID: caseID, needsReading: kind == .gcn && batch.cases[c].serialStatus == .pending)
    }

    private func locate(_ pageID: UUID, kind: DocumentKind, caseID: UUID, in batch: Batch) throws -> (Int, Int) {
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        guard let p = batch.cases[c].pages(kind).firstIndex(where: { $0.id == pageID }) else { throw SmartDocError.pageNotFound }
        return (c, p)
    }

    /// Trang và trạng thái tên của một lượt quét nằm trong đúng một lần ghi manifest.
    /// Ghi hai lần thì lỗi ở lần sau khiến app báo thất bại dù trang đã lưu, và Thử lại sẽ tạo bản trùng.
    public func commit(pages: [PagePayload], to target: ScanTarget) throws -> ScanCommit {
        var batch = try load(target.batchID)
        let id: UUID
        var needsReading = false
        let added: Appended
        switch target {
        case .newCase:
            added = try append(pages, kind: .gcn, caseID: nil, to: &batch)
            needsReading = !batch.isLandForm
        case .newCaseFromGT:
            added = try append(pages, kind: .gt, caseID: nil, to: &batch)
        case .gt(_, let caseID):
            // GT người dùng tự chọn dùng lại: không trộn với bản quét về muộn. Bản quét được giữ để người dùng xử lý. GT app
            // tự dùng lại thì nhường chỗ cho bản quét (`append`).
            if let record = batch.cases.first(where: { $0.id == caseID }), record.gtCopiedFrom != nil,
               record.gtAutoCopied != true {
                throw SmartDocError.gtAlreadyExists
            }
            added = try append(pages, kind: .gt, caseID: caseID, to: &batch)
        case .gcn(_, let caseID):
            added = try append(pages, kind: .gcn, caseID: caseID, to: &batch)
            needsReading = batch.cases.first { $0.id == caseID }?.serialStatus == .pending
        case .recapture(let batchID, let caseID, let kind, let pageID, let expectedPage):
            // Thay đúng chỗ người dùng chọn: không tự sắp lại mặt thẻ.
            guard let page = pages.first else { throw SmartDocError.noScanData }
            let replaced = try replacePage(batchID: batchID, caseID: caseID, kind: kind, pageID: pageID, image: page,
                                           expectedPage: expectedPage)
            // Trang GCN đổi làm kết quả đọc dở bị bỏ, nên còn chờ đọc thì phải đọc lại.
            let pending = replaced.cases.first { $0.id == caseID }?.serialStatus == .pending
            return ScanCommit(batch: replaced, caseID: caseID, needsReading: kind == .gcn && pending, pageIDs: [pageID])
        }
        id = added.caseID
        try commit(&batch)
        for page in added.dropped { removeFiles(of: page, batchID: batch.id) }
        return ScanCommit(batch: batch, caseID: id, needsReading: needsReading, pageIDs: added.pageIDs,
                          frontsMovedUp: added.frontsMovedUp, husbandMovedUp: added.husbandMovedUp)
    }

    private func applyPageChange(_ record: inout CaseRecord, kind: DocumentKind, coverChanged: Bool) {
        guard kind == .gcn else {
            record.gtCopiedFrom = nil
            record.gtAutoCopied = nil
            return
        }
        if coverChanged { invalidateCover(&record) } else { record.gcnVersion += 1 }
    }

    /// Bìa đổi thì tên đọc từ bìa cũ không còn giá trị. Tên người dùng đã xác nhận được giữ.
    private func invalidateCover(_ record: inout CaseRecord) {
        record.gcnVersion += 1
        // Hồ sơ đơn không có bìa và không có số seri: trang ở ô Đơn đổi không bao giờ đưa nó vào hàng chờ đọc.
        guard record.form == nil, record.serialStatus != .confirmed else { return }
        record.serial = nil
        record.suggestion = nil
        record.serialStatus = record.gcnPages.isEmpty ? .missing : .pending
    }

    /// Chuyển trang bị xếp nhầm sang loại kia, nối vào cuối. Chỉ đổi manifest nên file và độ xoay giữ nguyên.
    public func movePages(batchID: UUID, caseID: UUID, pageIDs: [UUID], from source: DocumentKind) throws -> PageMove {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var record = batch.cases[c]
        let wanted = Set(pageIDs)
        let moving = record.pages(source).filter { wanted.contains($0.id) }
        guard !moving.isEmpty, moving.count == wanted.count else { throw SmartDocError.pageNotFound }
        let cover = record.gcnPages.first?.id
        let destination: DocumentKind = source == .gcn ? .gt : .gcn
        // Chuyển đi một trang ở cặp mặt thẻ trước cặp cuối làm lệch các cặp sau. Trang chuyển vào GT nối vào cuối như vừa chụp.
        if source == .gt, let first = record.gtPages.firstIndex(where: { wanted.contains($0.id) }),
           CaseRecord.removalShiftsCardPairs(first: first, count: record.gtPages.count) {
            record.gtOrderedByUser = true
        }
        record.setPages(record.pages(source).filter { !wanted.contains($0.id) }, kind: source)
        record.setPages(record.pages(destination) + moving, kind: destination)
        if record.gtPages.isEmpty { record.gtOrderedByUser = nil }
        record.gtCopiedFrom = nil
        record.gtAutoCopied = nil
        if record.gcnPages.first?.id != cover { invalidateCover(&record) }
        batch.cases[c] = record
        try commit(&batch)
        return PageMove(batch: batch, needsReading: record.serialStatus == .pending && !record.gcnPages.isEmpty)
    }

    /// Đưa một trang tới vị trí `index` trong cùng loại giấy, ví dụ mặt trước chụp sau nhưng phải là trang 1.
    /// Chỉ đổi manifest: file và độ xoay giữ nguyên. Bìa GCN đổi thì tên đọc từ bìa cũ bị bỏ như các thao tác khác.
    public func reorderPage(batchID: UUID, caseID: UUID, kind: DocumentKind, pageID: UUID, to index: Int) throws -> PageMove {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var record = batch.cases[c]
        var pages = record.pages(kind)
        guard let p = pages.firstIndex(where: { $0.id == pageID }) else { throw SmartDocError.pageNotFound }
        let target = min(max(index, 0), pages.count - 1)
        if target != p {
            let page = pages.remove(at: p)
            pages.insert(page, at: target)
            let cover = record.gcnPages.first?.id
            record.setPages(pages, kind: kind)
            // Người dùng đã tự sắp: app thôi tự đặt mặt trước lên trước ở GT này, kể cả với trang chụp sau.
            if kind == .gt { record.gtOrderedByUser = true }
            applyPageChange(&record, kind: kind, coverChanged: record.gcnPages.first?.id != cover)
            batch.cases[c] = record
            try commit(&batch)
        }
        return PageMove(batch: batch, needsReading: kind == .gcn && target != p && record.serialStatus == .pending)
    }

    /// Đưa cả thẻ chứa trang `pageID` (hai mặt: cặp trang 1–2, 3–4…) lên trước hay xuống sau một thẻ, ví dụ thẻ của chồng
    /// lên trước thẻ của vợ. Cặp cuối thiếu một mặt vẫn đi như một thẻ. Chỉ đổi manifest; người dùng đã tự sắp nên app thôi
    /// tự xếp GT này. Thẻ đã ở đầu (hay cuối) thì không đổi gì.
    public func moveCard(batchID: UUID, caseID: UUID, pageID: UUID, forward: Bool) throws -> Batch {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var record = batch.cases[c]
        guard let p = record.gtPages.firstIndex(where: { $0.id == pageID }) else { throw SmartDocError.pageNotFound }
        var cards = record.gtCards.map { Array(record.gtPages[$0]) }
        let card = p / 2, target = forward ? card - 1 : card + 1
        guard cards.indices.contains(target) else { return batch }
        cards.swapAt(card, target)
        record.gtPages = cards.flatMap { $0 }
        record.gtOrderedByUser = true
        applyPageChange(&record, kind: .gt, coverChanged: false)
        batch.cases[c] = record
        try commit(&batch)
        return batch
    }

    /// Đổi chỗ GCN và GT của một hồ sơ, dùng khi quét nhầm thứ tự.
    public func swapDocuments(batchID: UUID, caseID: UUID) throws -> PageMove {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        var record = batch.cases[c]
        let cover = record.gcnPages.first?.id
        (record.gcnPages, record.gtPages) = (record.gtPages, record.gcnPages)
        record.gtCopiedFrom = nil
        record.gtAutoCopied = nil
        record.gtOrderedByUser = record.gtPages.isEmpty ? nil : true
        if record.gcnPages.first?.id != cover { invalidateCover(&record) }
        batch.cases[c] = record
        try commit(&batch)
        return PageMove(batch: batch, needsReading: record.serialStatus == .pending && !record.gcnPages.isEmpty)
    }

    /// Đưa hồ sơ về trạng thái chờ đọc, dùng sau khi bìa GCN đổi. Tên người dùng đã xác nhận được giữ.
    /// Áp kết quả OCR nếu vẫn còn hiệu lực. Trả về nil khi kết quả đã cũ và bị bỏ.
    ///
    /// Job OCR mang phiên bản lúc bắt đầu. Hồ sơ đã xóa, GCN đã đổi, người dùng đã sửa tên
    /// hoặc hồ sơ không còn chờ đọc thì kết quả không được ghi. Hồ sơ đơn không nhận kết quả đọc nào.
    public func applyReading(batchID: UUID, caseID: UUID, gcnVersion: Int, serialVersion: Int,
                             status: SerialStatus, serial: Serial?, suggestion: Serial?) throws -> Batch? {
        guard fm.fileExists(atPath: manifest(batchID).path) else { return nil }
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { return nil }
        let record = batch.cases[c]
        guard record.form == nil, record.serialStatus == .pending, record.gcnVersion == gcnVersion,
              record.serialVersion == serialVersion else { return nil }
        var status = status, serial = serial, suggestion = suggestion
        // Tự đặt trùng hồ sơ khác trong lô: hạ xuống đề xuất để người dùng xử lý.
        if let s = serial, batch.cases.contains(where: { $0.id != caseID && $0.serial == s }) {
            status = .suggested
            suggestion = s
            serial = nil
        }
        batch.cases[c].serial = serial
        batch.cases[c].serialStatus = status
        batch.cases[c].suggestion = suggestion
        try commit(&batch)
        return batch
    }

    /// Người dùng bảo đọc lại bìa đang có: hồ sơ chưa có tên trở về chờ đọc, lượt đọc dở nào còn chạy cũng bị bỏ.
    /// Trả nil khi không có gì để đọc lại: chưa có bìa, đang đọc, tên đã chốt (tự đặt hay người dùng xác nhận), hoặc
    /// đó là hồ sơ đơn (trang ở ô Đơn không có số seri nào để đọc).
    public func requestReading(batchID: UUID, caseID: UUID) throws -> Batch? {
        var batch = try load(batchID)
        guard let c = batch.cases.firstIndex(where: { $0.id == caseID }) else { throw SmartDocError.caseNotFound }
        let record = batch.cases[c]
        guard record.form == nil, !record.gcnPages.isEmpty,
              record.serialStatus == .missing || record.serialStatus == .suggested else { return nil }
        batch.cases[c].serial = nil
        batch.cases[c].suggestion = nil
        batch.cases[c].serialStatus = .pending
        batch.cases[c].serialVersion += 1
        try commit(&batch)
        return batch
    }

    public func renameBatch(_ id: UUID, name: String) throws -> Batch {
        var batch = try load(id)
        batch.name = Naming.sanitizedBatchName(name)
        try commit(&batch)
        return batch
    }

    /// `revision` là revision của bản đã đem đi xuất, không phải bản hiện tại.
    public func markExported(_ id: UUID, revision: Int, at date: Date = Date()) throws -> Batch {
        var batch = try load(id)
        // Xuất lại theo cách dựng mới tạo ra file khác cùng revision: bản trên Drive không còn là bản này.
        if batch.exportUsesOldLayout, batch.uploadedLayout != PaperFit.layoutVersion { batch.uploadedRevision = nil }
        batch.exportedAt = date
        batch.exportedRevision = revision
        batch.exportedLayout = PaperFit.layoutVersion
        try commit(&batch, touch: false)
        return batch
    }

    /// `layout` là cách dựng của đúng các PDF đã gửi; nil khi không biết.
    public func markUploaded(_ id: UUID, revision: Int, layout: Int? = nil, at date: Date = Date()) throws -> Batch {
        var batch = try load(id)
        batch.driveUploadedAt = date
        batch.uploadedRevision = revision
        batch.uploadedLayout = layout
        try commit(&batch, touch: false)
        return batch
    }

    /// Đổi tên thư mục trước để crash giữa chừng không để lại lô dở; lần mở sau dọn tiếp.
    public func deleteBatch(_ id: UUID) throws {
        let trash = root.appendingPathComponent(".trash-\(id.uuidString)")
        try fm.moveItem(at: folder(id), to: trash)
        try? fm.removeItem(at: trash)
    }
}
